"""Web entry point. The existing authenticators remain responsible for sessions."""
import hashlib
import json
import re
import time
from http.client import HTTPException
from http.cookiejar import CookieJar
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPCookieProcessor, ProxyHandler, Request, build_opener

import bcrypt
from django.conf import settings
from django.core.cache import cache
from django.db import DatabaseError
from django.http import HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from . import views
from .models import SharedUser

SCHOOL_ROLES = {'ALUMNO': 'Alumno', 'DOCENTE': 'Docente', 'FAMILIAR': 'Familiar'}
OPERATOR_ROLES = frozenset(('ADMIN', 'REVIEWER'))
FORM_FIELDS = frozenset(('csrfmiddlewaretoken', 'username', 'password'))
SPRING_COOKIE = 'JSESSIONID'
COOKIE_VALUE = re.compile(r'[A-Za-z0-9._-]{16,128}')
REQUEST_LIMIT = 4096
FAILURE_FLOOR = 0.8
UPSTREAM_BUDGET = 0.65
ATTEMPT_WINDOW = 300
ATTEMPT_LIMIT = 10


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _request(opener, deadline, path, data=None):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError()
    request = Request(settings.WEB_ACCESS_SPRING + path, data=data, headers={'Accept': 'application/json'})
    return opener.open(request, timeout=remaining)


def _json(response):
    payload = response.read(4097)
    if len(payload) > 4096:
        raise ValueError('Respuesta de autenticación demasiado grande')
    result = json.loads(payload)
    if not isinstance(result, dict):
        raise ValueError('Respuesta de autenticación inválida')
    return result


def _school_session(jar):
    cookies = [c.value for c in jar if c.name == SPRING_COOKIE and c.path == '/' and not c.is_expired()]
    if len(cookies) == 1 and COOKIE_VALUE.fullmatch(cookies[0]):
        return cookies[0]
    return None


def _school(username, password, identity):
    deadline = time.monotonic() + UPSTREAM_BUDGET
    jar = CookieJar()
    opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(jar), NoRedirect())
    try:
        with _request(opener, deadline, '/login-token') as response:
            csrf = _json(response)
        token = csrf.get('token')
        if csrf.get('parameterName') != '_csrf' or not isinstance(token, str) or not token:
            return None
        anonymous = _school_session(jar)
        if not anonymous:
            return None
        fields = urlencode({'username': username, 'password': password, '_csrf': token}).encode()
        try:
            with _request(opener, deadline, '/login', fields):
                return None
        except HTTPError as response:
            with response:
                location = response.headers.get('Location', '')
                if response.code != 302 or location not in ('/', settings.WEB_ACCESS_SPRING + '/'):
                    return None
        authenticated = _school_session(jar)
        if not authenticated or authenticated == anonymous:
            return None
        with _request(opener, deadline, '/api/perfil') as response:
            profile = _json(response)
        if profile.get('usuario') == identity[0] and profile.get('rol') == SCHOOL_ROLES[identity[1]]:
            return authenticated
    except (URLError, OSError, HTTPException, ValueError):
        pass
    return None


def _identity(username):
    return SharedUser.objects.filter(username=username).values_list('username', 'role', 'enabled', 'archived').first()


def _limited(request, username):
    key = hashlib.sha256(username.casefold().encode()).hexdigest()
    key = 'web-access:' + request.META.get('REMOTE_ADDR', '') + ':' + key
    cache.add(key, 0, ATTEMPT_WINDOW)
    try:
        return cache.incr(key) > ATTEMPT_LIMIT
    except ValueError:
        return True


def _origin(request):
    return request.get_host().lower() == urlsplit(settings.WEB_ACCESS_ADMIN_ORIGIN).netloc


def _redirect(target):
    return HttpResponse(status=303, headers={'Location': target, 'Referrer-Policy': 'no-referrer'})


def _failure(started):
    time.sleep(max(0, FAILURE_FLOOR - (time.monotonic() - started)))
    return _redirect('/acceso?error=1')


@never_cache
@require_GET
def csrf(request):
    if not _origin(request):
        return views.error(403, 'ACCESS_REJECTED')
    school = settings.WEB_ACCESS_SCHOOL_ORIGIN + '/login.html?access='
    return JsonResponse({
        'parameterName': 'csrfmiddlewaretoken',
        'token': get_token(request),
        'links': {mode: school + mode for mode in ('activate', 'family', 'reset')},
    })


@never_cache
@require_POST
def login(request):
    started = time.monotonic()
    if not _origin(request) or request.headers.get('Origin') != settings.WEB_ACCESS_ADMIN_ORIGIN:
        return views.error(403, 'ACCESS_REJECTED')
    length = request.META.get('CONTENT_LENGTH', '')
    if request.content_type != 'application/x-www-form-urlencoded' or not length.isdecimal() or int(length) > REQUEST_LIMIT:
        return views.error(400, 'ACCESS_REJECTED')
    fields = request.POST
    if set(fields) != FORM_FIELDS or any(len(fields.getlist(field)) != 1 for field in FORM_FIELDS):
        return views.error(400, 'ACCESS_REJECTED')
    username, password = fields['username'], fields['password']
    if not 0 < len(username) <= 60 or not 0 < len(password.encode()) <= 72:
        return _failure(started)
    if _limited(request, username):
        return _failure(started)

    issued_operator_session = False
    try:
        identity = _identity(username)
        if not identity or not identity[2] or identity[3] or identity[1] not in (SCHOOL_ROLES.keys() | OPERATOR_ROLES):
            bcrypt.checkpw(password.encode(), views.DUMMY_HASH)
            return _failure(started)

        if identity[1] in OPERATOR_ROLES:
            response = views.login(request)
            if response.status_code == 200:
                issued_operator_session = True
                account = json.loads(response.content)
                if (account['usuario'], account['rol']) == identity[:2] and _identity(username) == identity:
                    return _redirect('/admin.html')
        else:
            cookie = _school(username, password, identity)
            if cookie and _identity(username) == identity:
                response = _redirect(settings.WEB_ACCESS_SCHOOL_ORIGIN + '/')
                response.set_cookie(
                    SPRING_COOKIE, cookie, path='/', httponly=True, samesite='Lax',
                    secure=settings.SESSION_COOKIE_SECURE,
                )
                return response
    except DatabaseError:
        pass
    if issued_operator_session:
        request.session.flush()
    return _failure(started)
