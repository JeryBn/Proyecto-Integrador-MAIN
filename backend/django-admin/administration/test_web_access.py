import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch
from urllib.parse import parse_qs

import bcrypt
from django.core.cache import cache
from django.db import connection
from django.test import Client, TransactionTestCase, override_settings
from django.urls import path

from . import views, web_access
from .models import SharedUser

ADMIN = 'http://localhost:15174'
SCHOOL = 'http://localhost:15173'
PASSWORD = 'synthetic-password-for-tests'
COOKIE = 'authenticated-session-id'
urlpatterns = [
    path('api/acceso/csrf', web_access.csrf),
    path('api/acceso/login', web_access.login),
    path('api/admin/login', views.login),
    path('api/admin/logout', views.logout),
    path('api/admin/perfil', views.profile),
    path('api/admin/cursos', views.courses),
]


@override_settings(ROOT_URLCONF=__name__, WEB_ACCESS_ADMIN_ORIGIN=ADMIN, WEB_ACCESS_SCHOOL_ORIGIN=SCHOOL)
class UnifiedAccessTests(TransactionTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with connection.schema_editor() as editor:
            editor.create_model(SharedUser)
        cls.password_hash = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(rounds=4)).decode()

    @classmethod
    def tearDownClass(cls):
        with connection.schema_editor() as editor:
            editor.delete_model(SharedUser)
        super().tearDownClass()

    def setUp(self):
        cache.clear()
        SharedUser.objects.all().delete()
        duration = patch.object(web_access, 'FAILURE_FLOOR', 0)
        duration.start()
        self.addCleanup(duration.stop)
        self.client = Client(enforce_csrf_checks=True, HTTP_HOST='localhost:15174')
        for role in ('ALUMNO', 'DOCENTE', 'FAMILIAR', 'ADMIN', 'REVIEWER'):
            SharedUser.objects.create(username=role.lower(), role=role, display_name=role,
                                      password_hash=self.password_hash, enabled=True,
                                      password_change_required=role == 'REVIEWER')
        SharedUser.objects.create(username='disabled', role='ALUMNO', display_name='disabled',
                                  password_hash=self.password_hash, enabled=False)
        SharedUser.objects.create(username='archived', role='ADMIN', display_name='archived',
                                  password_hash=self.password_hash, enabled=True, archived=True)

    def csrf(self):
        return self.client.get('/api/acceso/csrf').json()['token']

    def login(self, username='admin', password=PASSWORD, *, token=True, origin=ADMIN, **extra):
        data = {'username': username, 'password': password, **extra}
        if token:
            data['csrfmiddlewaretoken'] = self.csrf()
        from urllib.parse import urlencode
        return self.client.post('/api/acceso/login', urlencode(data), HTTP_ORIGIN=origin,
                                content_type='application/x-www-form-urlencoded')

    def assert_denied(self, response):
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response['Location'], '/acceso?error=1')
        self.assertNotIn('JSESSIONID', response.cookies)
        self.assertNotIn('main_admin', self.client.session)

    def test_only_authenticator_for_each_school_role(self):
        for role in ('alumno', 'docente', 'familiar'):
            with self.subTest(role=role), patch.object(web_access, '_school', return_value=COOKIE) as spring, \
                    patch.object(views, 'login') as django:
                response = self.login(role)
                self.assertEqual((response.status_code, response['Location']), (303, SCHOOL + '/'))
                spring.assert_called_once_with(role, PASSWORD, (role, role.upper(), True, False))
                django.assert_not_called()
                cookie = response.cookies['JSESSIONID']
                self.assertEqual(cookie.value, COOKIE)
                self.assertEqual((cookie['path'], cookie['domain'], cookie['samesite']), ('/', '', 'Lax'))
                self.assertTrue(cookie['httponly'])
                self.assertFalse(cookie['secure'])

    @override_settings(SESSION_COOKIE_SECURE=True)
    def test_school_cookie_secure_when_enabled(self):
        with patch.object(web_access, '_school', return_value=COOKIE):
            self.assertTrue(self.login('alumno').cookies['JSESSIONID']['secure'])

    def test_operator_rotation_logout_and_django_permissions(self):
        self.csrf()
        prior_session = self.client.session.session_key
        with patch.object(web_access, '_school') as spring:
            response = self.login()
            spring.assert_not_called()
        self.assertEqual((response.status_code, response['Location']), (303, '/admin.html'))
        self.assertNotIn('JSESSIONID', response.cookies)
        self.assertNotEqual(prior_session, self.client.session.session_key)
        self.assertEqual(self.client.get('/api/admin/perfil').json()['rol'], 'ADMIN')
        old = Client(HTTP_HOST='localhost:15174')
        old.cookies['MAIN_ADMIN_SESSION'] = prior_session
        self.assertEqual(old.get('/api/admin/perfil').status_code, 401)
        response = self.client.post('/api/admin/logout', HTTP_X_CSRFTOKEN=self.csrf(), HTTP_ORIGIN=ADMIN)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get('/api/admin/perfil').status_code, 401)

    def test_reviewer_first_password_remains_required(self):
        self.assertEqual(self.login('reviewer')['Location'], '/admin.html')
        profile = self.client.get('/api/admin/perfil').json()
        self.assertEqual(profile['rol'], 'REVIEWER')
        self.assertIs(profile['mustChangePassword'], True)
        self.assertEqual(self.client.get('/api/admin/cursos').status_code, 403)

    def test_errors_do_not_route_unknown_disabled_or_archived_accounts(self):
        with patch.object(web_access, '_school') as spring, patch.object(views, 'login') as django:
            for username in ('unknown', 'disabled', 'archived'):
                self.assert_denied(self.login(username))
            spring.assert_not_called()
            django.assert_not_called()
        self.assert_denied(self.login(password='bad-password'))

    def test_origin_csrf_body_and_role_are_validated_before_classification(self):
        with patch.object(web_access, '_identity') as identity:
            self.assertEqual(self.login(token=False).status_code, 403)
            self.assertEqual(self.login(origin=SCHOOL).status_code, 403)
            self.assertEqual(self.login(role='ADMIN').status_code, 400)
            self.assertEqual(self.login(next='https://other.invalid').status_code, 400)
            self.assertEqual(self.login(password='x' * 4096).status_code, 400)
            identity.assert_not_called()
        self.assertEqual(self.client.get('/api/acceso/login').status_code, 405)
        self.assertEqual(self.client.get('/api/acceso/role').status_code, 404)

    def test_token_nostore_and_fixed_school_links(self):
        response = self.client.get('/api/acceso/csrf')
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(response.json()['links'], {
            name: SCHOOL + '/login.html?access=' + name for name in ('activate', 'family', 'reset')
        })
        self.assertEqual(self.client.get('/api/acceso/csrf', HTTP_HOST='127.0.0.1:15174').status_code, 403)

    def test_school_role_or_state_changed_between_authentication_and_handoff(self):
        for role, enabled in [('DOCENTE', True), ('ALUMNO', False)]:
            with self.subTest(role=role), patch.object(web_access, '_identity', side_effect=[
                ('alumno', 'ALUMNO', True, False), ('alumno', role, enabled, False)
            ]), patch.object(web_access, '_school', return_value=COOKIE):
                self.assert_denied(self.login('alumno'))

    def test_django_role_changed_between_authentication_and_handoff(self):
        with patch.object(web_access, '_identity', side_effect=[
            ('admin', 'ADMIN', True, False), ('admin', 'REVIEWER', True, False)
        ]):
            self.assert_denied(self.login())

    def test_admin_role_change_revokes_existing_session(self):
        self.assertEqual(self.login()['Location'], '/admin.html')
        SharedUser.objects.filter(pk='admin').update(role='ALUMNO')
        self.assertEqual(self.client.get('/api/admin/perfil').status_code, 401)

    def test_shared_attempt_limit_and_school_failure_do_not_fallback(self):
        with patch.object(web_access, 'ATTEMPT_LIMIT', 2), patch.object(web_access, '_school', return_value=None) as spring, \
                patch.object(views, 'login') as django:
            for _ in range(3):
                self.assert_denied(self.login('alumno', 'incorrecta'))
            self.assertEqual(spring.call_count, 2)
            django.assert_not_called()


class SpringHandoffTests(TransactionTestCase):
    def test_real_http_conversation_rejects_redirects_fixed_session_and_wrong_profile(self):
        state = {'scenario': '', 'requests': []}

        class Upstream(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send(self, status, body=None, **headers):
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name.replace('_', '-'), value)
                self.end_headers()
                if body:
                    self.wfile.write(json.dumps(body).encode())

            def do_GET(self):
                state['requests'].append(('GET', self.path, self.headers.get('Cookie')))
                if self.path == '/login-token':
                    self.send(200, {'parameterName': '_csrf', 'token': 'spring-csrf'},
                              Set_Cookie='JSESSIONID=anonymous-session-id; Path=/; HttpOnly')
                elif self.path == '/api/perfil':
                    self.send(200, {'usuario': 'alumno', 'rol': 'Docente' if state['scenario'] == 'profile' else 'Alumno'})
                else:
                    self.send(404)

            def do_POST(self):
                fields = parse_qs(self.rfile.read(int(self.headers['Content-Length'])).decode())
                state['requests'].append(('POST', self.path, self.headers.get('Cookie'), fields))
                location = 'http://127.0.0.1:%s/' % self.server.server_port
                if state['scenario'] == 'redirect':
                    location += 'other'
                if state['scenario'] == 'fixed':
                    self.send(302, Location=location)
                else:
                    self.send(302, Location=location, Set_Cookie='JSESSIONID=' + COOKIE + '; Path=/; HttpOnly')

        with ThreadingHTTPServer(('127.0.0.1', 0), Upstream) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with override_settings(WEB_ACCESS_SPRING='http://127.0.0.1:%s' % server.server_port):
                    for scenario in ('success', 'redirect', 'fixed', 'profile'):
                        with self.subTest(scenario=scenario):
                            state.update(scenario=scenario, requests=[])
                            result = web_access._school('alumno', PASSWORD, ('alumno', 'ALUMNO', True, False))
                            self.assertEqual(result, COOKIE if scenario == 'success' else None)
                            self.assertEqual(state['requests'][:2], [
                                ('GET', '/login-token', None),
                                ('POST', '/login', 'JSESSIONID=anonymous-session-id',
                                 {'username': ['alumno'], 'password': [PASSWORD], '_csrf': ['spring-csrf']}),
                            ])
                            self.assertEqual(state['requests'][2:], [] if scenario in ('redirect', 'fixed') else [
                                ('GET', '/api/perfil', 'JSESSIONID=' + COOKIE),
                            ])
            finally:
                server.shutdown()
                thread.join()
