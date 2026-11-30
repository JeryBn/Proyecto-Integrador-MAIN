import json
import hashlib
import os
from datetime import datetime,timedelta
from io import StringIO
from pathlib import Path
from unittest.mock import patch
import bcrypt
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, IntegrityError
from django.test import Client, TransactionTestCase
from .models import Activity, Audit, Course, SharedUser, Teacher

PASSWORD = 'SyntheticDjangoTest2026!'
HASH = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(rounds=4)).decode()

class AdministrationTests(TransactionTestCase):
    moderation_tables=('moderation_appeal','moderation_retention_hold','automatic_assessment','notification','message_attachment_chunk','message_attachment','message_revision','message',
                       'conversation_member','conversation','status_view','status_recipient','status_media_chunk','status_update','contact_preference')
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Únicamente la BD desechable de pruebas. En ejecución real crea Flyway.
        with connection.schema_editor() as editor:
            for model in (Teacher, Course, Activity, SharedUser, Audit):
                editor.create_model(model)
        with connection.cursor() as cursor:
            cursor.execute('CREATE TABLE alumno(id BIGINT PRIMARY KEY, usuario VARCHAR(60) UNIQUE NOT NULL, nombre VARCHAR(100) NOT NULL)')
            cursor.execute('CREATE TABLE matricula(alumno_id BIGINT NOT NULL REFERENCES alumno(id), curso_id BIGINT NOT NULL REFERENCES curso(id), PRIMARY KEY(alumno_id,curso_id))')
            cursor.execute('CREATE TABLE timetable(id VARCHAR(36) PRIMARY KEY, curso_id BIGINT NOT NULL REFERENCES curso(id),day_of_week INTEGER,starts_at TIME,ends_at TIME,classroom VARCHAR(100))')
            cursor.execute('CREATE TABLE course_grade(id VARCHAR(36) PRIMARY KEY,course_id BIGINT,student_id BIGINT,assessment VARCHAR(120),score DECIMAL(8,2),maximum DECIMAL(8,2),recorded_by VARCHAR(100),recorded_at TIMESTAMP,version BIGINT NOT NULL DEFAULT 0 CHECK(version BETWEEN 0 AND 9007199254740991),UNIQUE(course_id,student_id,assessment))')
            cursor.execute('CREATE TABLE guardian_link(guardian VARCHAR(60), alumno_id BIGINT, verified_by VARCHAR(60), verified_at TIMESTAMP, PRIMARY KEY(guardian,alumno_id))')
            cursor.execute('CREATE TABLE contact_link(user_a VARCHAR(60), user_b VARCHAR(60), approved_by VARCHAR(60), PRIMARY KEY(user_a,user_b))')
            cursor.execute('CREATE TABLE contact_report(id VARCHAR(36), reporter VARCHAR(60), subject VARCHAR(60), reason VARCHAR(1000), created_at TIMESTAMP)')
            cursor.execute('CREATE TABLE contact_preference(owner VARCHAR(60),subject VARCHAR(60),muted BOOLEAN,blocked BOOLEAN,PRIMARY KEY(owner,subject))')
            migrations=Path(__file__).resolve().parents[2]/'springboot/src/main/resources/db/migration'
            for prefix in ('V3__','V5__','V7__','V9__','V11__','V14__','V15__','V16__','V18__','V19__','V21__','V22__','V25__'):
                source=next(migrations.glob(prefix+'*.sql')).read_text(encoding='utf-8')
                for sql in source.split(';'):
                    if sql.strip():
                        cursor.execute(sql)

    @classmethod
    def tearDownClass(cls):
        with connection.cursor() as cursor:
            cursor.execute('DROP TABLE account_access_token')
            cursor.execute('DROP TABLE account_contact')
            cursor.execute('UPDATE school_year SET active_period_id=NULL')
            for table in ('school_publication_read','school_publication','school_recovery','school_attendance','school_mark','school_course','school_enrollment','school_classroom','school_period','school_year'):
                cursor.execute('DROP TABLE '+table)
            for table in cls.moderation_tables:
                cursor.execute('DROP TABLE '+table)
            for table in ('course_grade','guardian_link','contact_link','contact_report','timetable', 'matricula', 'alumno'):
                cursor.execute('DROP TABLE ' + table)
        with connection.schema_editor() as editor:
            for model in (Audit, SharedUser, Activity, Course, Teacher):
                editor.delete_model(model)
        super().tearDownClass()

    def setUp(self):
        cache.clear()
        with connection.cursor() as cursor:
            cursor.execute('DELETE FROM account_access_token')
            cursor.execute('DELETE FROM account_contact')
            cursor.execute('UPDATE school_year SET active_period_id=NULL')
            for table in ('school_publication_read','school_publication','school_recovery','school_attendance','school_mark','school_course','school_enrollment','school_classroom','school_period','school_year'):
                cursor.execute('DELETE FROM '+table)
            for table in self.moderation_tables:
                cursor.execute('DELETE FROM '+table)
            for table in ('course_grade','guardian_link','contact_link','contact_report','timetable', 'matricula', 'alumno'):
                cursor.execute('DELETE FROM ' + table)
        for model in (Audit, Activity, SharedUser, Course, Teacher):
            model.objects.all().delete()
        Teacher.objects.create(id=1, nombre='Docente sintético')
        Course.objects.create(id=1, nombre='Curso sintético', docente_id=1)
        for name, role in [('admin_test', 'ADMIN'), ('alumno', 'ALUMNO')]:
            SharedUser.objects.create(username=name, display_name=name, role=role, password_hash=HASH, enabled=True)
        self.client = Client(enforce_csrf_checks=True)

    def token(self):
        return self.client.get('/api/admin/csrf').json()['token']

    def test_public_design_assets_do_not_grant_private_access(self):
        image = self.client.get('/diseno/logo-colegia.png')
        self.assertEqual(image.status_code, 200)
        image.close()
        self.assertEqual(self.client.get('/diseno/settings.py').status_code, 404)
        self.assertEqual(self.client.get('/api/admin/perfil').status_code, 401)

    def login(self, username='admin_test', password=PASSWORD):
        return self.client.post('/api/admin/login', {'username':username, 'password':password}, HTTP_X_CSRFTOKEN=self.token())

    def payload(self):
        return dict(id=100, cursoId=1, titulo='Actividad sintética', descripcion='Instrucciones', fechaLimite='2026-11-20T15:30:00')

    def create(self, body=None):
        return self.client.post('/api/admin/actividades', json.dumps(self.payload() if body is None else body),
                                content_type='application/json', HTTP_X_CSRFTOKEN=self.token())

    def school_post(self, path, value):
        return self.client.post('/api/admin/school/'+path, json.dumps(value),
                                content_type='application/json', HTTP_X_CSRFTOKEN=self.token())

    def school_fixture(self, mode='NUMERIC'):
        from .school import execute, rows
        self.login()
        execute("INSERT INTO alumno VALUES(1,'alumno','Alumno sintético')")
        SharedUser.objects.filter(username='alumno').update(alumno_id=1)
        SharedUser.objects.create(username='teacher_test', display_name='Docente', role='DOCENTE',
                                  password_hash=HASH, enabled=True, docente_id=1)
        self.assertEqual(self.school_post('years',dict(year=2026,periodCount=3)).status_code,201)
        self.period=rows('SELECT id FROM school_period ORDER BY position')[0]['id']
        response=self.school_post('classrooms',dict(yearId=2026,level='PRIMARIA',grade=1,
            section='A',gradingMode=mode,maximum=20,passingScore=11,passingAchievement='A'))
        self.assertEqual(response.status_code,201,response.content)
        self.room=response.json()['id']
        self.assignment=self.school_post('assignments',dict(classroomId=self.room,courseId=1,
                                                          teacherUsername='teacher_test')).json()['id']
        self.enrollment=self.school_post('enrollments',dict(classroomId=self.room,username='alumno')).json()['id']

    def school_overview(self):
        return self.client.get('/api/admin/school/overview',dict(classroomId=self.room,periodId=self.period)).json()

    def test_school_classrooms_use_real_grades_and_safe_empty_edits(self):
        self.school_fixture()
        config = dict(yearId=2026, level='SECUNDARIA', section='a', gradingMode='NUMERIC',
                      maximum=20, passingScore=11, passingAchievement='A')
        for grade in range(1, 6):
            self.assertEqual(self.school_post('classrooms', dict(config, grade=grade)).status_code, 201)
        self.assertEqual(self.school_post('classrooms', dict(config, grade=6)).status_code, 400)
        self.assertEqual(self.school_post('classrooms', dict(config, grade=5)).status_code, 409)
        def put(room, **changes):
            return self.client.put('/api/admin/school/classrooms/'+room['id'],
                json.dumps(dict(config, grade=room['grade'], expectedRevision=room['revision'], **changes)),
                content_type='application/json', HTTP_X_CSRFTOKEN=self.token())
        catalog = self.client.get('/api/admin/school/catalog').json()['classrooms']
        empty = next(room for room in catalog if room['level']=='SECUNDARIA' and room['grade']==5)
        occupied = next(room for room in catalog if room['id']==self.room)
        self.assertEqual(put(empty).status_code, 200)
        self.assertEqual(put(occupied).json()['error']['code'], 'CLASSROOM_IN_USE')
        fresh = self.client.get('/api/admin/school/catalog').json()['classrooms']
        empty = next(room for room in fresh if room['id']==empty['id'])
        request = dict(config, grade=5, expectedRevision=empty['revision'])
        request['section']='B'
        url='/api/admin/school/classrooms/'+empty['id']
        self.assertEqual(self.client.put(url, json.dumps(request), content_type='application/json',
                         HTTP_X_CSRFTOKEN=self.token()).status_code, 200)
        self.assertEqual(self.client.put(url, json.dumps(request), content_type='application/json',
                         HTTP_X_CSRFTOKEN=self.token()).status_code, 409)
        self.assertEqual(Audit.objects.filter(action='CLASSROOM_UPDATED', subject=empty['id']).count(), 2)

    def test_enrollment_candidate_search_is_global_active_and_year_scoped(self):
        self.school_fixture()
        for i in range(40,64):
            response=self.academic_call('users', dict(username=f'lab_{i}', name=f'Alumno Prado {i}', role='ALUMNO',
                                      password=PASSWORD, alumnoId=i, activationRequired=i==62))
            self.assertEqual(response.status_code,201)
        SharedUser.objects.create(username='no_perfil', display_name='Sin perfil Prado', role='ALUMNO',
                                  password_hash=HASH, enabled=True)
        path='/api/admin/school/enrollments'
        def search(term='', **args):
            return self.client.get(path, dict(classroomId=self.room,candidateQuery=term,**args)).json()
        self.assertTrue(search('Prado',limit=20)['hasNext'])
        self.assertEqual(search('PRADO 63')['items'], [{'username':'lab_63','name':'Alumno Prado 63','studentId':63}])
        self.assertEqual(search('lab_62')['items'],[])
        self.assertEqual(search('no_perfil')['items'],[])
        self.assertEqual(search('alumno')['items'][0]['username'],'lab_40')
        self.assertEqual(self.school_post('enrollments',dict(classroomId=self.room,username='lab_63')).status_code,201)
        self.assertEqual(search('lab_63')['items'],[])
        self.assertEqual(self.school_post('enrollments',dict(classroomId=self.room,username='lab_63')).status_code,200)
        self.assertEqual(Audit.objects.filter(action='SCHOOL_ENROLLMENT_CREATED').count(),2)

    def test_course_search_retains_legacy_shape_and_rejects_invalid_queries(self):
        self.login()
        Course.objects.bulk_create([Course(id=i,nombre=f'Opcional {i}',docente_id=1) for i in range(10,35)])
        path='/api/admin/v1/courses'
        legacy=self.client.get(path).json()
        self.assertIsInstance(legacy,list)
        self.assertEqual(len(legacy),20)
        self.assertEqual(self.client.get(path,{'q':'opcional 34'}).json()[0]['id'],34)
        self.assertEqual(self.client.get(path,{'q':'34'}).json()[0]['id'],34)
        self.assertEqual(self.client.get(path,{'q':'%_'}).json(),[])
        self.assertEqual(self.client.get(path+'?q=3&q=4').status_code,400)

    def school_mark(self, **changes):
        value=dict(enrollmentId=self.enrollment,assignmentId=self.assignment,periodId=self.period,
                   assessment='Evaluación sintética',score=8,expectedVersion=-1)
        value.update(changes)
        return self.school_post('marks',value)

    def test_school_numeric_support_missing_grades_and_stale_edits(self):
        self.school_fixture()
        overview=self.school_overview()
        self.assertEqual(overview['evaluatedStudents'],0)
        self.assertEqual(overview['supportStudents'],0)
        self.assertIsNone(overview['courses'][0]['average'])
        self.assertEqual(self.school_mark().status_code,201)
        protected=self.client.put('/api/admin/v1/courses/1/grades',json.dumps(dict(studentId=1,
            assessment='2026/1 - Evaluación sintética',score=18,maximum=20)),
            content_type='application/json',HTTP_X_CSRFTOKEN=self.token())
        self.assertEqual(protected.status_code,409)
        self.assertEqual(self.school_mark().status_code,409)
        self.assertEqual(self.school_overview()['supportStudents'],1)
        self.assertEqual(self.school_mark(score=16,assessment='Segunda evaluación').status_code,201)
        overview=self.school_overview()
        self.assertEqual(overview['courses'][0]['average'],12)
        self.assertEqual(overview['supportStudents'],0)
        self.assertEqual(self.school_mark(score=21,expectedVersion=0).status_code,400)
        self.assertEqual(self.school_mark(score=14,expectedVersion=0).status_code,200)
        self.assertEqual(self.school_mark(score=9,expectedVersion=0).status_code,409)

    def quick_school_mark(self, **changes):
        value = dict(enrollmentId=self.enrollment, assignmentId=self.assignment, periodId=self.period,
                     score=12.75, expectedVersion=-1, entryMode='QUICK')
        value.update(changes)
        return self.school_post('marks', value)

    def test_quick_school_marks_are_period_evaluations_with_atomic_revisions(self):
        from .school import QUICK_MARK_EVENT, rows
        self.school_fixture()
        second_period = rows('SELECT id FROM school_period WHERE position=2')[0]['id']
        for score in (-0.01, 20.01):
            self.assertEqual(self.quick_school_mark(score=score).status_code, 400)
        first = self.quick_school_mark(score=0)
        second = self.quick_school_mark(periodId=second_period, score=20)
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(second.status_code, 201, second.content)
        item = first.json()['id']
        self.assertNotEqual(item, second.json()['id'])
        self.assertEqual(self.quick_school_mark().status_code, 409)
        self.assertEqual(self.quick_school_mark(quickMarkId=item, expectedVersion=1).status_code, 409)
        update = self.quick_school_mark(quickMarkId=item, expectedVersion=0)
        self.assertEqual(update.status_code, 200, update.content)
        self.assertEqual(update.json(), {'id': item, 'version': 1})
        self.assertEqual(self.quick_school_mark(quickMarkId=item, expectedVersion=0).status_code, 409)
        projected = rows('SELECT id,assessment,score,version FROM course_grade ORDER BY assessment')
        self.assertEqual([(g['id'], g['assessment'], float(g['score']), g['version']) for g in projected], [
            (item, '2026/1 - Registro de periodo', 12.75, 1),
            (second.json()['id'], '2026/2 - Registro de periodo', 20, 0),
        ])
        self.assertCountEqual(rows('SELECT action FROM administrative_audit WHERE subject=%s', [item]),
                              [{'action': a} for a in ('SCHOOL_MARK_CREATED', QUICK_MARK_EVENT, 'SCHOOL_MARK_UPDATED')])
        query = dict(classroomId=self.room, periodId=self.period)
        endpoint = '/api/admin/school/marks'
        self.assertNotIn('quick_entry', self.client.get(endpoint, query).json()[0])
        self.assertTrue(self.client.get(endpoint, dict(query, includeQuick=1)).json()[0]['quick_entry'])
        self.assertEqual(self.school_mark(score=7.25, assessment='Otra evaluación').status_code, 201)
        self.assertEqual(self.quick_school_mark(quickMarkId=item, expectedVersion=1).status_code, 409)
        self.assertEqual(self.school_overview()['courses'][0]['average'], 10)

    def test_quick_school_mark_does_not_claim_detailed_or_direct_grades(self):
        from .school import rows
        self.school_fixture()
        detailed = self.school_mark(assessment='Registro de periodo')
        self.assertEqual(detailed.status_code, 201)
        item = detailed.json()['id']
        self.assertEqual(self.quick_school_mark().status_code, 409)
        self.assertEqual(self.quick_school_mark(quickMarkId=item, expectedVersion=0).status_code, 409)
        second_period = rows('SELECT id FROM school_period WHERE position=2')[0]['id']
        direct = self.client.put('/api/admin/v1/courses/1/grades', json.dumps(dict(
            studentId=1, assessment='2026/2 - Registro de periodo', score=18, maximum=20, expectedVersion=-1)),
            content_type='application/json', HTTP_X_CSRFTOKEN=self.token())
        self.assertIn(direct.status_code, (200, 201), direct.content)
        before = rows('SELECT * FROM course_grade ORDER BY assessment')
        self.assertEqual(self.quick_school_mark(periodId=second_period).status_code, 409)
        self.assertEqual(rows('SELECT * FROM course_grade ORDER BY assessment'), before)
        self.assertEqual(rows('SELECT id FROM school_mark'), [{'id': item}])

    def test_quick_school_mark_scope_and_audited_transaction(self):
        from django.db import IntegrityError
        from unittest.mock import patch
        from .school import rows
        self.school_fixture()
        self.assertEqual(self.quick_school_mark(assignmentId='otra-aula').status_code, 400)
        self.assertEqual(self.quick_school_mark(assessment='Manual').status_code, 400)
        self.assertEqual(self.quick_school_mark(entryMode='UNKNOWN').status_code, 400)
        with patch('administration.school.record', side_effect=IntegrityError('sin auditoría')):
            self.assertEqual(self.quick_school_mark().status_code, 409)
        self.assertEqual(rows('SELECT id FROM school_mark'), [])
        self.assertEqual(rows('SELECT id FROM course_grade'), [])
        self.login('alumno')
        self.assertIn(self.quick_school_mark().status_code, (401, 403))

    def test_quick_school_mark_rejects_literal_classrooms(self):
        self.school_fixture('LITERAL')
        self.assertEqual(self.quick_school_mark().status_code, 400)

    def test_school_literal_uses_latest_and_recovery_preserves_original(self):
        from .school import rows
        self.school_fixture('LITERAL')
        self.assertEqual(self.school_mark(score=None,achievement='B').status_code,201)
        self.assertEqual(self.school_overview()['supportStudents'],1)
        result=self.school_post('recovery',dict(enrollmentId=self.enrollment,assignmentId=self.assignment,
            periodId=self.period,plan='Lectura acompañada',dueDate='2026-12-01',status='COMPLETED',
            achievement='A',expectedVersion=-1))
        self.assertEqual(result.status_code,201,result.content)
        self.assertEqual(rows('SELECT achievement FROM school_mark')[0]['achievement'],'B')
        self.assertEqual(self.school_overview()['supportStudents'],1)
        self.assertEqual(self.school_mark(score=None,achievement='AD',expectedVersion=0).status_code,200)
        self.assertEqual(self.school_overview()['supportStudents'],0)
        self.assertEqual(self.school_overview()['courses'][0]['distribution']['AD'],1)

    def test_school_rejects_cross_year_and_duplicate_enrollment(self):
        from .school import rows
        self.school_fixture()
        repeated=self.school_post('enrollments',dict(classroomId=self.room,username='alumno'))
        self.assertEqual(repeated.json()['id'],self.enrollment)
        self.school_post('years',dict(year=2027,periodCount=4))
        foreign=rows('SELECT id FROM school_period WHERE year_id=2027')[0]['id']
        self.assertEqual(self.school_mark(periodId=foreign).status_code,400)
        self.assertEqual(rows('SELECT COUNT(*) AS n FROM school_mark')[0]['n'],0)
        response=self.school_post('attendance',dict(enrollmentId=self.enrollment,date='2027-01-01',
                                                    status='PRESENT',note='',expectedVersion=-1))
        self.assertEqual(response.status_code,400)

    def test_school_attendance_versions_and_access(self):
        self.assertEqual(self.client.get('/api/admin/school/catalog').status_code,401)
        self.school_fixture()
        value=dict(enrollmentId=self.enrollment,date='2026-11-25',status='ABSENT',note='',expectedVersion=-1)
        self.assertEqual(self.school_post('attendance',value).status_code,201)
        self.assertEqual(self.school_post('attendance',value).status_code,409)
        self.login('alumno')
        self.assertIn(self.client.get('/api/admin/school/catalog').status_code,(401,403))

    def test_school_active_period_and_competency_are_explicit(self):
        from .school import rows
        self.school_fixture()
        self.assertEqual(self.school_post('active-period',dict(yearId=2026,periodId=self.period)).status_code,200)
        self.assertEqual(rows('SELECT active_period_id FROM school_year WHERE id=2026')[0]['active_period_id'],self.period)
        self.assertEqual(self.school_mark(competency='Resuelve problemas').status_code,201)
        self.assertEqual(rows('SELECT competency FROM school_mark')[0]['competency'],'Resuelve problemas')
        self.assertEqual(self.school_post('active-period',dict(yearId=2026,periodId='not-a-period')).status_code,400)

    def test_anonymous_cannot_read_or_create(self):
        self.assertEqual(self.client.get('/api/admin/actividades').status_code, 401)
        self.assertEqual(self.create().status_code, 401)

    def test_archive_preserves_school_history_and_restore_requires_enable(self):
        from .school import rows
        self.school_fixture()
        self.assertEqual(self.school_mark().status_code,201)
        self.assertEqual(self.academic_call('users/alumno/archive',{}).status_code,200)
        user=SharedUser.objects.get(username='alumno')
        self.assertTrue(user.archived)
        self.assertFalse(user.enabled)
        self.assertEqual(rows('SELECT COUNT(*) AS n FROM school_enrollment')[0]['n'],1)
        self.assertEqual(rows('SELECT COUNT(*) AS n FROM school_mark')[0]['n'],1)
        self.assertEqual(rows('SELECT COUNT(*) AS n FROM course_grade')[0]['n'],1)
        current=self.client.get('/api/admin/v1/users').json()
        self.assertNotIn('alumno',[u['username'] for u in current])
        archived=self.client.get('/api/admin/v1/users?archived=true').json()
        self.assertEqual([u['username'] for u in archived],['alumno'])
        self.assertNotIn('password_hash',archived[0])
        self.assertNotIn('password',archived[0])
        self.assertEqual(self.academic_call('users/alumno/enable',{}).status_code,409)
        self.assertEqual(self.academic_call('users/alumno/restore',{}).status_code,200)
        self.assertFalse(SharedUser.objects.get(username='alumno').enabled)
        self.assertEqual(self.academic_call('users/alumno/enable',{}).status_code,200)
        self.assertTrue(SharedUser.objects.get(username='alumno').enabled)
        self.assertTrue(Audit.objects.filter(action='ACCOUNT_ARCHIVED',subject='alumno').exists())
        self.assertTrue(Audit.objects.filter(action='ACCOUNT_RESTORED',subject='alumno').exists())

    def test_archive_and_restore_protect_admin_and_require_authentication(self):
        self.assertEqual(self.academic_call('users/alumno/archive',{}).status_code,401)
        self.login()
        self.assertEqual(self.academic_call('users/admin_test/archive',{}).status_code,403)
        self.assertEqual(self.academic_call('users/admin_test/restore',{}).status_code,403)

    def test_unknown_api_and_server_failure_keep_json_error_contract(self):
        response = self.client.get('/api/admin/ruta-inexistente')
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()['error']['code'], 'NOT_FOUND')
        from django.test import RequestFactory
        from .views import api_server_error
        response = api_server_error(RequestFactory().get('/api/admin/falla-sintetica'))
        self.assertEqual(response.status_code, 500)
        self.assertEqual(json.loads(response.content)['error']['code'], 'INTERNAL_ERROR')

    def test_csrf_required_even_for_login(self):
        self.assertEqual(self.client.post('/api/admin/login', {'username':'admin_test','password':PASSWORD}).status_code, 403)
        self.login()
        self.assertEqual(self.client.post('/api/admin/actividades', '{}', content_type='application/json').status_code, 403)

    def test_student_never_gets_admin_session(self):
        self.assertEqual(self.login('alumno').status_code, 403)
        self.assertEqual(self.client.get('/api/admin/perfil').status_code, 401)

    def test_wrong_disabled_and_unknown_accounts(self):
        self.assertEqual(self.login(password='incorrecta').status_code, 401)
        self.assertEqual(self.login(username='inexistente').status_code, 401)
        SharedUser.objects.filter(pk='admin_test').update(enabled=False)
        self.assertEqual(self.login().status_code, 401)

    def test_initial_admin_provisioning_is_idempotent_and_never_overwrites(self):
        with patch.dict(os.environ, {'MAIN_ADMIN_INITIAL_PASSWORD': 'InitialAdminPassword2026!'}):
            call_command('provision_admin', username='jery.admin', name='Jery Becerra Ninaquispe')
        created = SharedUser.objects.get(pk='jery.admin')
        self.assertEqual(created.role, 'ADMIN')
        self.assertTrue(created.password_change_required)
        self.assertTrue(bcrypt.checkpw(b'InitialAdminPassword2026!', created.password_hash.encode()))
        self.assertEqual(self.login(username=created.username, password='InitialAdminPassword2026!').status_code, 200)
        original_hash = created.password_hash

        with patch.dict(os.environ, {'MAIN_ADMIN_INITIAL_PASSWORD': 'DifferentPassword2026!'}):
            call_command('provision_admin', username='jery.admin', name='Jery Becerra Ninaquispe')
        created.refresh_from_db()
        self.assertEqual(created.password_hash, original_hash)

        with patch.dict(os.environ, {'MAIN_ADMIN_INITIAL_PASSWORD': 'DifferentPassword2026!'}):
            with self.assertRaises(CommandError):
                call_command('provision_admin', username='jery.admin', name='Otro nombre')

    def test_initial_admin_provisioning_rejects_missing_secret(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('MAIN_ADMIN_INITIAL_PASSWORD', None)
            with self.assertRaises(CommandError):
                call_command('provision_admin', username='new.admin', name='Administrador')
        self.assertFalse(SharedUser.objects.filter(pk='new.admin').exists())

    def test_provisioning_rejects_weak_and_precomputed_credentials(self):
        for secret in ('short', 'á' * 37):
            with self.subTest(), patch.dict(os.environ, {'MAIN_ADMIN_INITIAL_PASSWORD': secret}):
                with self.assertRaises(CommandError):
                    call_command('provision_admin', username='new.admin', name='Administrador')
        with self.assertRaises(TypeError):
            call_command('provision_admin', username='new.admin', name='Administrador', password_hash='not-bcrypt')
        self.assertFalse(SharedUser.objects.filter(pk='new.admin').exists())
        self.assertFalse(Audit.objects.filter(action='ADMIN_PROVISIONED', subject='new.admin').exists())

    def test_provisioning_preserves_reserved_school_identities(self):
        with patch.dict(os.environ, {'MAIN_ADMIN_INITIAL_PASSWORD': 'SyntheticAdmin2026!'}):
            for username in ('alumno', 'otro', 'vacio'):
                with self.subTest(username=username):
                    before = SharedUser.objects.filter(pk=username).values().first()
                    with self.assertRaises(CommandError):
                        call_command('provision_admin', username=username, name='Administrador')
                    self.assertEqual(SharedUser.objects.filter(pk=username).values().first(), before)

    def test_provisioning_preserves_existing_disabled_admin_without_secret(self):
        user = SharedUser.objects.get(pk='admin_test')
        original_hash = user.password_hash
        SharedUser.objects.filter(pk=user.pk).update(enabled=False)
        with patch.dict(os.environ, {'MAIN_ADMIN_INITIAL_PASSWORD': ''}):
            call_command('provision_admin', username=user.pk, stdout=StringIO())
        user.refresh_from_db()
        self.assertFalse(user.enabled)
        self.assertEqual(user.password_hash, original_hash)
        self.assertEqual(user.role, 'ADMIN')

    def test_recovery_is_explicit_audited_and_preserves_disabled_admin(self):
        user = SharedUser.objects.get(pk='admin_test')
        old_hash = user.password_hash
        SharedUser.objects.filter(pk=user.pk).update(enabled=False)
        with patch.dict(os.environ, {'MAIN_ADMIN_RECOVERY_PASSWORD': 'SyntheticRecovery2026!'}):
            with self.assertRaises(CommandError):
                call_command('recover_admin_password', username=user.pk, confirm='other', stdout=StringIO())
            with self.assertRaises(CommandError):
                call_command('recover_admin_password', username='alumno', confirm='alumno', stdout=StringIO())
            call_command('recover_admin_password', username=user.pk, confirm=user.pk, stdout=StringIO())
        user.refresh_from_db()
        self.assertFalse(user.enabled)
        self.assertTrue(user.password_change_required)
        self.assertEqual(user.role, 'ADMIN')
        self.assertNotEqual(user.password_hash, old_hash)
        self.assertTrue(bcrypt.checkpw(b'SyntheticRecovery2026!', user.password_hash.encode()))
        self.assertEqual(Audit.objects.filter(action='ADMIN_PASSWORD_RECOVERED', subject=user.pk).count(), 1)

    def test_deployment_verification_requires_tls_and_expected_admin(self):
        SharedUser.objects.filter(pk='admin_test').update(password_change_required=True)
        output = StringIO()
        with patch('administration.management.commands.verify_deployment.connection') as deployed_connection:
            deployed_connection.vendor = 'mysql'
            deployed_connection.cursor.return_value.__enter__.return_value.fetchone.return_value = (
                'Ssl_cipher', 'TLS_AES_256_GCM_SHA384'
            )
            call_command('verify_deployment', username='admin_test', stdout=output)
            deployed_connection.cursor.return_value.__enter__.return_value.fetchone.return_value = (
                'Ssl_cipher', ''
            )
            with self.assertRaises(CommandError):
                call_command('verify_deployment', username='admin_test')
        self.assertTrue(json.loads(output.getvalue())['tls'])

    def test_login_rotates_csrf_and_session_and_logout_invalidates_cookie(self):
        before = self.token()
        previous_cookie = self.client.cookies['MAIN_ADMIN_SESSION'].value
        self.assertEqual(self.login().status_code, 200)
        self.assertNotEqual(previous_cookie, self.client.cookies['MAIN_ADMIN_SESSION'].value)
        self.assertEqual(self.client.post('/api/admin/logout', HTTP_X_CSRFTOKEN=before).status_code, 403)
        saved_cookie = self.client.cookies['MAIN_ADMIN_SESSION'].value
        self.assertEqual(self.client.post('/api/admin/logout', HTTP_X_CSRFTOKEN=self.token()).status_code, 200)
        self.client.cookies['MAIN_ADMIN_SESSION'] = saved_cookie
        self.assertEqual(self.client.get('/api/admin/perfil').status_code, 401)

    def test_revoked_account_or_role_invalidates_session(self):
        self.login()
        SharedUser.objects.filter(pk='admin_test').update(role='ALUMNO')
        self.assertEqual(self.client.get('/api/admin/actividades').status_code, 401)

    def test_password_change_invalidates_session(self):
        self.login()
        SharedUser.objects.filter(pk='admin_test').update(password_hash=bcrypt.hashpw(b'AnotherSynthetic2026!',bcrypt.gensalt(rounds=4)).decode())
        self.assertEqual(self.client.get('/api/admin/perfil').status_code, 401)

    def test_create_contract_audit_and_duplicate_do_not_overwrite(self):
        self.login()
        response = self.create()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response['Location'], '/api/admin/actividades/100')
        self.assertEqual(response.json()['fechaLimite'], '2026-11-20T15:30:00')
        self.assertEqual(response.json()['docente'], 'Docente sintético')
        self.assertEqual(self.create().status_code, 409)
        self.assertEqual(Activity.objects.count(), 1)
        self.assertEqual(Audit.objects.count(), 1)
        self.assertEqual(Audit.objects.get().action, 'ACTIVITY_CREATED')

    def test_generated_activity_can_be_filtered_and_edited(self):
        self.login()
        payload = self.payload()
        del payload['id']
        response = self.create(payload)
        self.assertEqual(response.status_code, 201)
        activity_id = response.json()['id']
        self.assertTrue(0 < activity_id <= 2**53 - 1)

        payload['titulo'] = 'Actividad editada para prueba'
        response = self.client.put(f'/api/admin/actividades/{activity_id}', json.dumps(payload),
                                   content_type='application/json', HTTP_X_CSRFTOKEN=self.token())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['id'], activity_id)
        results = self.client.get('/api/admin/actividades', {'q': 'editada', 'cursoId': payload['cursoId']}).json()
        self.assertEqual([item['id'] for item in results['items']], [activity_id])
        self.assertTrue(Audit.objects.filter(action='ACTIVITY_UPDATED', subject=str(activity_id)).exists())

    def test_invalid_numbers_strings_unknown_fields_and_dates(self):
        self.login()
        for key, value in [('id',True),('id',1.5),('id','100'),('id',-1),('id',9007199254740992),
                           ('cursoId',0),('titulo',' '),('descripcion','x'*2001),('rol','ADMIN'),
                           ('fechaLimite','2026-02-30T15:30:00'),('fechaLimite','2026-11-20T15:30:00Z')]:
            body = self.payload(); body[key] = value
            with self.subTest(key=key, value=str(value)[:40]):
                self.assertEqual(self.create(body).status_code, 400)
        self.assertEqual(Activity.objects.count(), 0)

    def test_unknown_course_and_missing_fields(self):
        self.login()
        self.assertEqual(self.create({}).status_code, 400)
        body = self.payload(); body['cursoId']=999
        self.assertEqual(self.create(body).status_code, 400)

    def test_malformed_json_and_non_object(self):
        self.login()
        for body in ('{','[]','null'):
            self.assertEqual(self.client.post('/api/admin/actividades', body, content_type='application/json',
                                             HTTP_X_CSRFTOKEN=self.token()).status_code, 400)

    def test_pagination_order_and_detail(self):
        self.login(); self.create()
        body = self.payload(); body.update(id=101,fechaLimite='2026-11-19T15:30:00'); self.create(body)
        response = self.client.get('/api/admin/actividades?limit=1&offset=0').json()
        self.assertEqual(response['total'],2); self.assertEqual(response['items'][0]['id'],101)
        self.assertEqual(self.client.get('/api/admin/actividades/100').status_code,200)
        self.assertEqual(self.client.get('/api/admin/actividades/999').status_code,404)
        for query in ('limit=0','limit=101','offset=-1','offset=bad'):
            self.assertEqual(self.client.get('/api/admin/actividades?'+query).status_code,400)
        self.assertEqual(self.client.get('/api/admin/cursos').json()['items'][0]['id'],1)

    def test_audit_failure_rolls_back_creation(self):
        self.login()
        with patch('administration.views.Audit.objects.create', side_effect=IntegrityError('synthetic audit failure')):
            self.assertEqual(self.create().status_code,409)
        self.assertEqual(Activity.objects.count(),0)

    def test_login_throttle(self):
        for _ in range(10):
            self.assertEqual(self.login(password='incorrecta').status_code,401)
        self.assertEqual(self.login().status_code,429)

    def test_react_assets_and_unsupported_operations(self):
        self.assertContains(self.client.get('/admin.html'), '<html lang="es">')
        self.assertEqual(self.client.get('/favicon.ico').status_code,200)
        self.assertEqual(self.client.get('/favicon.svg').status_code,200)
        self.assertEqual(self.client.get('/assets/admin.js').status_code,200)
        self.assertEqual(self.client.get('/assets/../settings.py').status_code,404)
        self.assertEqual(self.client.delete('/api/admin/actividades/100', HTTP_X_CSRFTOKEN=self.token()).status_code,405)

    def academic_call(self, path, value, method='post'):
        return getattr(self.client, method)('/api/admin/v1/' + path, json.dumps(value),
                     content_type='application/json', HTTP_X_CSRFTOKEN=self.token())

    def prepare_academic(self):
        self.login()
        SharedUser.objects.create(username='teacher', display_name='Teacher', role='DOCENTE', password_hash=HASH,
                                  enabled=True, docente_id=1)

    def test_course_create_edit_and_stale_version(self):
        self.prepare_academic()
        value = dict(id=2, name='Nuevo', teacherUsername='teacher', expectedVersion=None)
        self.assertEqual(self.academic_call('courses', value).status_code, 201)
        self.assertEqual(self.academic_call('courses', value).status_code, 409)
        value.update(name='Editado', expectedVersion=0)
        self.assertEqual(self.academic_call('courses/2', value, 'put').json()['version'], 1)
        self.assertEqual(self.academic_call('courses/2', value, 'put').status_code, 409)
        self.assertEqual(Course.objects.get(pk=2).nombre, 'Editado')
        self.assertEqual(Audit.objects.count(), 2)
        self.assertEqual(self.client.get('/api/admin/v1/courses').json()[1]['teacherId'], 1)

    def test_course_deletion_requires_known_empty_history_and_reserves_the_id(self):
        self.prepare_academic()
        old = self.academic_call('courses/1', {'expectedVersion': 0}, 'delete')
        self.assertEqual(old.status_code, 409)
        self.assertEqual(old.json()['error']['code'], 'COURSE_HISTORY_NOT_EMPTY')
        payload = dict(id=2, name='Curso descartable', teacherUsername='teacher')
        self.assertEqual(self.academic_call('courses', payload).status_code, 201)
        self.assertEqual(self.academic_call('courses/2', {'expectedVersion': 1}, 'delete').status_code, 409)
        with connection.cursor() as cursor:
            cursor.execute("INSERT INTO timetable(id,curso_id) VALUES('slot',2)")
        blocked = self.academic_call('courses/2', {'expectedVersion': 0}, 'delete')
        self.assertEqual(blocked.status_code, 409)
        self.assertEqual(blocked.json()['error']['code'], 'COURSE_HAS_DEPENDENCIES')
        self.assertIn('horarios', blocked.json()['error']['message'])
        payload['id'] = 3
        self.assertEqual(self.academic_call('courses', payload).status_code, 201)
        with patch('administration.academic.record', side_effect=IntegrityError('synthetic')):
            self.assertEqual(self.academic_call('courses/3', {'expectedVersion': 0}, 'delete').status_code, 409)
        self.assertTrue(Course.objects.filter(pk=3).exists())
        self.assertEqual(self.academic_call('courses/3', {'expectedVersion': 0}, 'delete').status_code, 200)
        self.assertFalse(Course.objects.filter(pk=3).exists())
        self.assertEqual(self.academic_call('courses', payload).status_code, 409)
        self.assertCountEqual(Audit.objects.filter(subject='3').values_list('action', flat=True),
                              ['COURSE_CREATED', 'COURSE_DELETED'])

    def test_course_archive_preserves_assignments_and_excludes_new_enrollments(self):
        from .school import execute
        self.school_fixture()
        execute("INSERT INTO alumno VALUES(2,'segundo','Segundo alumno')")
        SharedUser.objects.create(username='segundo', display_name='Segundo', role='ALUMNO',
                                  password_hash=HASH, enabled=True, alumno_id=2)
        self.assertEqual(self.school_mark().status_code, 201)
        change = dict(archived=True, expectedVersion=0)
        archived = self.academic_call('courses/1', change, 'patch')
        self.assertEqual(archived.status_code, 200)
        self.assertTrue(archived.json()['archived'])
        self.assertEqual(archived.json()['version'], 1)
        self.assertEqual(self.academic_call('courses/1', change, 'patch').status_code, 409)
        self.assertEqual(self.client.get('/api/admin/v1/courses?status=ACTIVE').json(), [])
        self.assertEqual(self.client.get('/api/admin/v1/courses?status=ARCHIVED').json()[0]['id'], 1)
        self.assertEqual(self.client.get('/api/admin/school/catalog?assignableCourses=1').json()['courses'], [])
        self.assertEqual(self.client.get('/api/admin/school/catalog').json()['courses'][0]['id'], 1)
        apply = dict(classroomId=self.room, username='segundo')
        self.assertEqual(self.school_post('enrollments', apply).status_code, 409)
        self.assertEqual(self.school_post('enrollments', dict(apply, username='alumno')).status_code, 200)
        self.assertEqual(self.school_post('assignments', dict(classroomId=self.room, courseId=1,
                                                             teacherUsername='teacher_test')).status_code, 409)
        self.assertEqual(self.academic_call('courses/1/students', dict(username='segundo', enrolled=True),
                                            'put').status_code, 409)
        self.assertEqual(self.academic_call('courses/1/students', dict(username='alumno', enrolled=True),
                                            'put').status_code, 200)
        self.assertEqual(self.school_overview()['courses'][0]['average'], 8)
        active = self.academic_call('courses/1', dict(archived=False, expectedVersion=1), 'patch')
        self.assertEqual(active.status_code, 200)
        self.assertFalse(active.json()['archived'])
        self.assertEqual(active.json()['version'], 2)
        self.assertEqual(self.school_post('enrollments', apply).status_code, 201)
        self.assertCountEqual(Audit.objects.filter(subject='1', action__startswith='COURSE_')
                              .values_list('action', flat=True), ['COURSE_ARCHIVED', 'COURSE_REACTIVATED'])

    def test_course_lifecycle_rejects_school_session(self):
        self.login('alumno')
        self.assertIn(self.academic_call('courses/1', dict(archived=True, expectedVersion=0), 'patch').status_code,
                      (401, 403))
        self.assertIn(self.academic_call('courses/1', dict(expectedVersion=0), 'delete').status_code, (401, 403))

    def test_course_validation_teacher_and_timetable(self):
        self.prepare_academic()
        Teacher.objects.create(id=2, nombre='Otro docente')
        SharedUser.objects.create(username='teacher2', display_name='Teacher2', role='DOCENTE', password_hash=HASH,
                                  enabled=True, docente_id=2)
        value = dict(id=1, name='Cambio', teacherUsername='teacher2', expectedVersion=0)
        with connection.cursor() as cursor:
            cursor.execute("INSERT INTO timetable(id,curso_id) VALUES('slot',1)")
        self.assertEqual(self.academic_call('courses/1', value, 'put').status_code, 400)
        for field, invalid in [('id',True), ('name',' '), ('teacherUsername','alumno'), ('expectedVersion',True)]:
            candidate = dict(value); candidate[field] = invalid
            self.assertEqual(self.academic_call('courses/1', candidate, 'put').status_code, 400)
        self.assertEqual(Course.objects.get(pk=1).admin_version, 0)
        self.assertEqual(Audit.objects.count(), 0)

    def test_enrollment_idempotent_and_revoke_disabled_student(self):
        self.prepare_academic()
        with connection.cursor() as cursor:
            cursor.execute("INSERT INTO alumno VALUES(1,'alumno','Alumno sintético')")
        SharedUser.objects.filter(pk='alumno').update(alumno_id=1)
        value = dict(username='alumno', enrolled=True)
        for _ in range(2):
            self.assertEqual(self.academic_call('courses/1/students', value, 'put').status_code, 200)
        self.assertEqual(Audit.objects.count(), 1)
        self.assertEqual(self.client.get('/api/admin/v1/courses/1/students').json()[0]['studentId'], 1)
        SharedUser.objects.filter(pk='alumno').update(enabled=False)
        self.assertEqual(self.academic_call('courses/1/students', value, 'put').status_code, 400)
        value['enrolled'] = False
        for _ in range(2):
            self.assertEqual(self.academic_call('courses/1/students', value, 'put').status_code, 200)
        self.assertEqual(Audit.objects.count(), 2)
        self.assertEqual(self.client.get('/api/admin/v1/courses/1/students').json(), [])

    def test_academic_access_pagination_and_audit_read_only(self):
        for path in ('courses', 'courses/1/students', 'audit'):
            self.assertEqual(self.client.get('/api/admin/v1/'+path).status_code, 401)
        self.prepare_academic()
        for path in ('courses', 'courses/1/students', 'audit'):
            self.assertEqual(self.client.get('/api/admin/v1/'+path+'?limit=101').status_code, 400)
        self.assertEqual(self.academic_call('audit', {}).status_code, 405)
        self.assertEqual(self.academic_call('courses/1/students', {'username':'alumno','enrolled':'false'}, 'put').status_code, 400)

    def test_admin_v1_malformed_json_has_safe_error_contract(self):
        self.login()
        for payload in ('{"id":', b'{"name":"\xff"}'):
            response = self.client.post('/api/admin/v1/courses', payload, content_type='application/json',
                                        HTTP_X_CSRFTOKEN=self.token())
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json()['error'], {
                'code': 'VALIDATION_ERROR',
                'message': 'JSON inválido. Revisa el contenido e inténtalo nuevamente.',
            })

    def test_academic_audit_failure_rolls_back_course(self):
        self.prepare_academic()
        with patch('administration.academic.record', side_effect=IntegrityError('synthetic')):
            self.assertEqual(self.academic_call('courses', dict(id=2,name='Nuevo',teacherUsername='teacher')).status_code, 409)
        self.assertFalse(Course.objects.filter(pk=2).exists())

    def test_identity_creation_hashes_and_atomic_conflicts(self):
        self.login()
        value = dict(username='new_student', name='Sintético', role='ALUMNO', password=PASSWORD, alumnoId=77)
        response = self.academic_call('users', value)
        self.assertEqual(response.status_code, 201)
        self.assertNotIn('password', str(response.json()))
        self.assertTrue(bcrypt.checkpw(PASSWORD.encode(), SharedUser.objects.get(pk='new_student').password_hash.encode()))
        self.assertEqual(self.academic_call('users', value).status_code, 409)
        value.update(username='other_student')
        self.assertEqual(self.academic_call('users', value).status_code, 400)
        value.update(username='admin_injected', role='ADMIN')
        self.assertEqual(self.academic_call('users', value).status_code, 400)
        self.assertEqual(Audit.objects.count(), 1)

    def test_directory_searches_before_pagination_and_preserves_legacy(self):
        self.login()
        SharedUser.objects.bulk_create([
            SharedUser(username=f'qa_{i:02}', display_name='Caso de control', role='ALUMNO',
                       password_hash=HASH, enabled=True) for i in range(25)
        ])
        SharedUser.objects.create(username='zeta_docente', display_name='María López Torres', role='DOCENTE',
                                  password_hash=HASH, enabled=True)
        url = '/api/admin/v1/user-directory'
        first = self.client.get(url).json()
        last = self.client.get(url, {'offset': 20}).json()
        self.assertEqual((first['total'], first['pageCount'], last['offset'], last['hasNext']), (28, 2, 20, False))
        usernames = [u['username'] for u in first['items'] + last['items']]
        self.assertEqual(usernames, sorted(set(usernames)))
        self.assertNotIn('zeta_docente', usernames[:20])
        for term in ('lópez TORRES', '  torres  maría ', 'ETA_DOC'):
            with self.subTest(term=term):
                result = self.client.get(url, {'q': term, 'role': 'DOCENTE', 'offset': 20}).json()
                self.assertEqual((result['total'], result['offset'], result['pageCount']), (1, 0, 1))
                self.assertEqual(result['items'][0]['username'], 'zeta_docente')
                self.assertEqual(result['summary'], {'total':28, 'active':28, 'inactive':0, 'archived':0})
        self.assertEqual(self.client.get(url, {'q':'torres', 'role':'ALUMNO'}).json()['items'], [])
        self.assertIsInstance(self.client.get('/api/admin/v1/users', {'limit':100}).json(), list)

    def test_directory_preserves_state_and_reports_activation_evidence(self):
        self.login()
        url = '/api/admin/v1/user-directory'
        response = self.academic_call('users', dict(username='z_pending', name='Familia sintética',
                                      role='FAMILIAR', password=PASSWORD, activationRequired=True))
        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.json()['enabled'])
        self.assertTrue(Audit.objects.filter(subject='z_pending', action='ACCOUNT_ACTIVATION_REQUIRED').exists())
        self.assertEqual(self.client.get(url, {'status':'PENDING'}).json()['items'][0]['status'], 'PENDING')
        self.assertEqual(self.academic_call('users/z_pending/enable', {}).status_code, 200)
        self.assertEqual(self.client.get(url).json()['summary']['active'], 3)
        self.assertEqual(self.academic_call('users/z_pending/disable', {}).status_code, 200)
        self.assertEqual(self.client.get(url, {'status':'DISABLED'}).json()['items'][0]['status'], 'DISABLED')
        self.assertEqual(self.academic_call('users/z_pending/invitation', {'delivery':'SCHOOL'}).status_code, 201)
        self.assertEqual(self.client.get(url, {'status':'PENDING'}).json()['total'], 1)
        self.assertEqual(self.academic_call('users/z_pending/archive', {}).status_code, 200)
        archived = self.client.get(url, {'archived':'true'}).json()
        self.assertEqual(archived['items'][0]['status'], 'ARCHIVED')
        self.assertEqual(archived['summary'], {'total':3, 'active':2, 'inactive':0, 'archived':1})
        self.assertEqual(self.client.get(url, {'q':'z_pending'}).json()['total'], 0)
        self.assertNotIn('password', str(archived))

    def test_directory_rejects_invalid_parameters_and_unauthorized_users(self):
        url = '/api/admin/v1/user-directory'
        self.assertEqual(self.client.get(url).status_code, 401)
        self.reviewer_fixture()
        self.assertEqual(self.client.get(url).status_code, 403)
        self.login()
        for args in ('?role=FORGED','?limit=101','?offset=-1','?archived=1','?q=a&q=b',
                     '?status=ARCHIVED','?archived=true&status=ACTIVE','?extra=x','?q='+'a'*101):
            with self.subTest(args=args):
                self.assertEqual(self.client.get(url+args).status_code, 400)
        self.assertEqual(self.client.get(url, {'q': '%_'}).json()['total'], 0)

    def test_admin_can_reenable_regular_account(self):
        self.login()
        self.assertEqual(self.academic_call('users/alumno/disable', {}).status_code, 200)
        self.assertEqual(self.academic_call('users/alumno/enable', {}).status_code, 200)
        self.assertTrue(SharedUser.objects.get(pk='alumno').enabled)
        self.assertEqual(self.academic_call('users/alumno/enable', {}).status_code, 200)
        self.assertEqual(Audit.objects.filter(action='ACCOUNT_ENABLED', subject='alumno').count(), 1)
        self.assertEqual(self.academic_call('users/admin_test/enable', {}).status_code, 403)

    def test_identity_reset_disable_and_admin_protection(self):
        self.login()
        self.assertEqual(self.academic_call('users/admin_test/disable', {}).status_code, 403)
        self.assertEqual(self.academic_call('users/admin_test/reset-password', {'password':PASSWORD}).status_code, 403)
        self.assertEqual(self.academic_call('users/alumno/reset-password', {'password':'short'}).status_code, 400)
        self.assertEqual(self.academic_call('users/alumno/reset-password', {'password':'ReplacementSynthetic2026!'}).status_code, 200)
        self.assertEqual(self.academic_call('users/alumno/disable', {}).status_code, 200)
        self.assertFalse(SharedUser.objects.get(pk='alumno').enabled)

    def test_guardian_contact_idempotency_and_revocation(self):
        self.login()
        self.academic_call('users', dict(username='family_test',name='Familia',role='FAMILIAR',password=PASSWORD))
        with connection.cursor() as cursor:
            cursor.execute("INSERT INTO alumno VALUES(1,'alumno','Alumno')")
        for _ in range(2):
            self.assertEqual(self.academic_call('guardians', dict(guardian='family_test',studentId=1)).status_code, 200)
            self.assertEqual(self.academic_call('contacts', dict(first='alumno',second='family_test')).status_code, 200)
        self.assertEqual(Audit.objects.count(), 3)
        self.assertEqual(self.academic_call('guardians/family_test/1', {}, 'delete').status_code, 200)
        self.assertEqual(self.academic_call('contacts', dict(first='admin_test',second='family_test')).status_code, 400)
        self.assertEqual(self.academic_call('contacts', dict(first='alumno',second='alumno')).status_code, 400)

    def test_identity_creation_rolls_back_academic_row_when_audit_fails(self):
        self.login()
        with patch('administration.identity.record', side_effect=IntegrityError('synthetic')):
            response = self.academic_call('users', dict(username='rollback_student',name='Prueba',role='ALUMNO',password=PASSWORD,alumnoId=99))
        self.assertEqual(response.status_code, 409)
        self.assertFalse(SharedUser.objects.filter(pk='rollback_student').exists())
        with connection.cursor() as cursor:
            cursor.execute('SELECT COUNT(*) FROM alumno WHERE id=99')
            self.assertEqual(cursor.fetchone()[0], 0)

    def test_timetable_overlap_and_removal(self):
        self.login()
        value = dict(courseId=1,dayOfWeek=1,startsAt='08:00',endsAt='09:00',classroom='A1')
        response = self.academic_call('timetable',value)
        self.assertEqual(response.status_code,201)
        self.assertEqual(self.academic_call('timetable',value).status_code,400)
        value.update(startsAt='09:00',endsAt='10:00')
        self.assertEqual(self.academic_call('timetable',value).status_code,201)
        self.assertEqual(self.academic_call('timetable/'+response.json()['id'],{},'delete').status_code,200)
        self.assertEqual(self.academic_call('timetable/'+response.json()['id'],{},'delete').status_code,404)
        for field,invalid in [('dayOfWeek',True),('startsAt','08:00:00.1'),('endsAt','07:00')]:
            candidate=dict(value);candidate[field]=invalid
            self.assertEqual(self.academic_call('timetable',candidate).status_code,400)
        value.update(startsAt='99:99',endsAt='10:00')
        response=self.academic_call('timetable',value)
        self.assertEqual(response.status_code,400)
        self.assertEqual(response.json()['error']['message'],'Ingresa horas válidas entre 00:00 y 23:59.')

    def test_grade_contract_conflict_and_revoked_enrollment(self):
        self.login()
        with connection.cursor() as cursor:
            cursor.execute("INSERT INTO alumno VALUES(1,'alumno','Alumno')")
            cursor.execute('INSERT INTO matricula VALUES(1,1)')
        value=dict(studentId=1,assessment='Evaluación',score=18.5,maximum=20,expectedVersion=-1)
        response=self.academic_call('courses/1/grades',value,'put')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['score'],18.5)
        self.assertEqual(self.academic_call('courses/1/grades',value,'put').status_code,409)
        value.update(score=19,expectedVersion=response.json()['version'])
        self.assertEqual(self.academic_call('courses/1/grades',value,'put').status_code,200)
        with connection.cursor() as cursor:
            cursor.execute('DELETE FROM matricula')
        self.assertEqual(self.academic_call('courses/1/grades',value,'put').status_code,404)

    def test_grade_echoes_the_persisted_lima_version_across_new_year(self):
        self.login()
        with connection.cursor() as cursor:
            cursor.execute("INSERT INTO alumno VALUES(1,'alumno','Alumno')")
            cursor.execute('INSERT INTO matricula VALUES(1,1)')
        payload = dict(studentId=1, assessment='Cambio de año', score=12, maximum=20,
                       expectedVersion=-1)
        with patch('administration.grades.datetime') as clock:
            clock.now.return_value = datetime(2026, 12, 31, 23, 59, 59, 123456)
            response = self.academic_call('courses/1/grades', payload, 'put')
            self.assertEqual(response.status_code, 200)
            first = response.json()
            self.assertEqual(first['recordedAt'], '2026-12-31 23:59:59.123456')
            payload.update(score=16, expectedVersion=first['version'])
            clock.now.return_value = datetime(2027, 1, 1, 0, 0)
            response = self.academic_call('courses/1/grades', payload, 'put')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['id'], first['id'])
            self.assertEqual(response.json()['recordedAt'], '2027-01-01 00:00:00.0')
            self.assertEqual(self.academic_call('courses/1/grades', payload, 'put').status_code, 409)

    def test_grade_rejects_invalid_numbers_and_rolls_back_audit_failure(self):
        self.login()
        with connection.cursor() as cursor:
            cursor.execute("INSERT INTO alumno VALUES(1,'alumno','Alumno')")
            cursor.execute('INSERT INTO matricula VALUES(1,1)')
        value=dict(studentId=1,assessment='Evaluación',score=18,maximum=20,expectedVersion=-1)
        for field,invalid in [('score',True),('score',20.001),('score',-1),('maximum',0),('maximum',1001),('score','18')]:
            candidate=dict(value);candidate[field]=invalid
            self.assertEqual(self.academic_call('courses/1/grades',candidate,'put').status_code,400)
        with patch('administration.grades.record',side_effect=IntegrityError('synthetic')):
            self.assertEqual(self.academic_call('courses/1/grades',value,'put').status_code,409)
        with connection.cursor() as cursor:
            cursor.execute('SELECT COUNT(*) FROM course_grade')
            self.assertEqual(cursor.fetchone()[0],0)

    def test_grade_refresh_and_legacy_request_without_revision(self):
        self.login()
        with connection.cursor() as cursor:
            cursor.execute("INSERT INTO alumno VALUES(1,'alumno','Alumno')")
            cursor.execute('INSERT INTO matricula VALUES(1,1)')
        value = dict(studentId=1, assessment='Revisión', score=12, maximum=20)
        path = 'courses/1/grades'
        old = self.academic_call(path, {**value, 'expectedRecordedAt': 'NEW'}, 'put')
        self.assertEqual(old.status_code, 409)
        self.assertEqual(old.json()['error']['code'], 'VERSION_REQUIRED')
        for invalid in [True, '0', 0.0, -2, 9007199254740992]:
            self.assertEqual(self.academic_call(path, {**value, 'expectedVersion': invalid}, 'put').status_code, 400)
        first = self.academic_call(path, {**value, 'expectedVersion': -1}, 'put')
        self.assertEqual(first.status_code, 200)
        current = self.client.get('/api/admin/v1/' + path, dict(studentId=1, assessment=value['assessment']))
        self.assertEqual(current.json(), first.json())
        self.assertEqual(current.json()['version'], 0)

    def moderation_fixture(self, media=False):
        from .moderation import execute,now
        self.login()
        SharedUser.objects.create(username='recipient',display_name='Destinatario',role='ALUMNO',password_hash=HASH,enabled=True)
        execute("INSERT INTO conversation VALUES('conv','DIRECT','Sintética','alumno',%s,'alumno:recipient')",[now()])
        for name in ('alumno','recipient'):
            execute("INSERT INTO conversation_member(conversation_id,username,state,administrator,joined_at) VALUES('conv',%s,'ACTIVE',FALSE,%s)",[name,now()-timedelta(minutes=1)])
        execute("INSERT INTO contact_link VALUES('alumno','recipient','admin_test')")
        execute("INSERT INTO message(id,conversation_id,sender,client_key,created_at) VALUES('msg','conv','alumno','key',%s)",[now()])
        digest=hashlib.sha256(b'hola').hexdigest()
        if media:
            content=hashlib.sha256(b'archivo').hexdigest()
            execute("INSERT INTO message_attachment VALUES('msg','FILE','text/plain','documento.txt',7,%s,%s)",[content,content])
            execute("INSERT INTO message_attachment_chunk VALUES('msg',0,%s)",[b'archivo'])
            digest=hashlib.sha256(('MAIN-ATTACHMENT\nhola\x00'+content).encode()).hexdigest()
        execute("INSERT INTO message_revision(message_id,revision,body,state,content_hash) VALUES('msg',1,'hola','PENDING',%s)",[digest])
        return dict(revision=1,contentHash=digest,approved=True,attachmentReviewed=False)

    def test_moderation_message_contract_publish_and_notification_once(self):
        from .moderation import rows
        value=self.moderation_fixture()
        self.assertEqual(self.client.get('/api/admin/v1/moderation/messages').json()[0]['senderName'],'alumno')
        self.assertEqual(self.academic_call('moderation/messages/msg/review',value).status_code,200)
        self.assertEqual(self.academic_call('moderation/messages/msg/review',value).status_code,409)
        self.assertEqual(rows("SELECT published_revision FROM message WHERE id='msg'")[0]['published_revision'],1)
        self.assertEqual(len(rows('SELECT id FROM notification')),1)
        self.assertEqual(self.client.get('/api/admin/v1/moderation/messages').json(),[])

    def test_moderation_does_not_notify_message_from_before_membership_boundary(self):
        from .moderation import execute,rows
        value=self.moderation_fixture()
        execute("UPDATE conversation_member SET joined_at=(SELECT created_at FROM message WHERE id='msg'),joined_after_sequence=0 WHERE conversation_id='conv' AND username='recipient'")
        self.assertEqual(self.academic_call('moderation/messages/msg/review',value).status_code,200)
        self.assertEqual(rows('SELECT id FROM notification'),[])

    def test_moderation_attachment_requires_review_and_integrity(self):
        from .moderation import execute
        value=self.moderation_fixture(media=True)
        path='/api/admin/v1/moderation/messages/msg/attachment?revision=1'
        response=self.client.get(path)
        self.assertEqual(response.content,b'archivo')
        self.assertIn('no-store',response['Cache-Control'])
        self.assertEqual(response['X-Content-Type-Options'],'nosniff')
        self.assertEqual(self.academic_call('moderation/messages/msg/review',value).status_code,400)
        value['attachmentReviewed']=True
        execute("UPDATE message_attachment_chunk SET payload=%s WHERE message_id='msg'",[b'corrupto'])
        self.assertEqual(self.client.get(path).status_code,409)
        self.assertEqual(self.academic_call('moderation/messages/msg/review',value).status_code,400)

    def test_moderation_blocked_sender_stale_revision_and_audit_rollback(self):
        from .moderation import execute,rows
        value=self.moderation_fixture()
        stale=dict(value,revision=2)
        self.assertEqual(self.academic_call('moderation/messages/msg/review',stale).status_code,409)
        execute("INSERT INTO contact_preference VALUES('recipient','alumno',FALSE,TRUE)")
        self.assertEqual(self.academic_call('moderation/messages/msg/review',value).status_code,403)
        value.update(approved=False,reason='Categoría sintética')
        with patch('administration.moderation.record',side_effect=IntegrityError('synthetic')):
            self.assertEqual(self.academic_call('moderation/messages/msg/review',value).status_code,409)
        self.assertEqual(rows('SELECT state FROM message_revision')[0]['state'],'PENDING')

    def status_fixture(self, kind='TEXT'):
        from .moderation import execute,now
        self.login()
        raw=b'' if kind=='TEXT' else b'imagen'
        digest=hashlib.sha256((kind+'\nhola\n#008800\nCONTACTS\n').encode()+raw).hexdigest()
        execute("INSERT INTO status_update(id,owner,client_key,body,background,audience,kind,state,content_hash,created_at,expires_at) VALUES('status','alumno','key','hola','#008800','CONTACTS',%s,'PENDING',%s,%s,%s)",[kind,digest,now(),now()+timedelta(hours=1)])
        if raw:
            execute("INSERT INTO status_media_chunk VALUES('status',0,%s)",[raw])
        return dict(contentHash=digest,approved=True)

    def test_status_review_expiry_hash_and_explicit_attachment(self):
        from .moderation import execute,now
        value=self.status_fixture('IMAGE')
        self.assertEqual(self.client.get('/api/admin/v1/moderation/statuses').json()[0]['kind'],'IMAGE')
        self.assertEqual(self.client.get('/api/admin/v1/moderation/statuses/status/media').content,b'imagen')
        self.assertEqual(self.academic_call('moderation/statuses/status/review',value).status_code,400)
        value['attachmentReviewed']=True
        self.assertEqual(self.academic_call('moderation/statuses/status/review',dict(value,contentHash='stale')).status_code,409)
        self.assertEqual(self.academic_call('moderation/statuses/status/review',value).status_code,200)
        self.assertEqual(self.client.get('/api/admin/v1/moderation/statuses/status/media').status_code,404)
        execute("UPDATE status_update SET state='PENDING',expires_at=%s WHERE id='status'",[now()-timedelta(seconds=1)])
        self.assertEqual(self.academic_call('moderation/statuses/status/review',value).status_code,409)

    def test_moderation_authentication_csrf_and_page_assets(self):
        self.assertEqual(self.client.get('/moderation.html').status_code,401)
        self.assertEqual(self.client.get('/api/admin/v1/moderation/messages/msg/attachment?revision=1').status_code,401)
        self.login()
        for path in ('/moderation.html','/moderation.js','/moderation.css'):
            self.assertEqual(self.client.get(path).status_code,200)
        self.assertEqual(self.client.post('/api/admin/v1/moderation/messages/msg/review','{}',content_type='application/json').status_code,403)

    def test_automatic_clear_shadow_never_publishes_and_is_cached(self):
        from .automatic_moderation import process,Assessment
        from .moderation import rows
        from unittest.mock import Mock
        self.moderation_fixture();provider=Mock();provider.assess.return_value=Assessment('CLEAR','synthetic')
        self.assertEqual(process('messages','msg',provider),'CLEAR_SHADOW')
        self.assertEqual(process('messages','msg',provider),'CACHED_SHADOW')
        self.assertIsNone(rows("SELECT published_revision FROM message WHERE id='msg'")[0]['published_revision'])
        self.assertEqual(len(rows('SELECT id FROM notification')),0);self.assertEqual(provider.assess.call_count,1)

    def test_automatic_apply_uses_shared_review_and_notifies_once(self):
        from .automatic_moderation import process,Assessment
        from .moderation import rows
        from unittest.mock import Mock
        self.moderation_fixture();provider=Mock();provider.assess.return_value=Assessment('CLEAR','synthetic')
        self.assertEqual(process('messages','msg',provider,True),'APPROVED')
        self.assertEqual(process('messages','msg',provider,True),'STALE')
        self.assertEqual(rows("SELECT published_revision FROM message WHERE id='msg'")[0]['published_revision'],1)
        self.assertEqual(len(rows('SELECT id FROM notification')),1)
        self.assertEqual(rows("SELECT reviewed_by FROM message_revision WHERE message_id='msg'")[0]['reviewed_by'],'MAIN_AUTOMATION')

    def test_automatic_flagged_content_remains_private_for_human(self):
        from .automatic_moderation import process,Assessment
        from .moderation import rows
        from unittest.mock import Mock
        self.moderation_fixture();provider=Mock();provider.assess.return_value=Assessment('HUMAN_REQUIRED','synthetic',('harassment',))
        self.assertEqual(process('messages','msg',provider,True),'HUMAN_REQUIRED')
        self.assertEqual(rows("SELECT state FROM message_revision WHERE message_id='msg'")[0]['state'],'PENDING')
        self.assertEqual(len(rows('SELECT id FROM notification')),0)

    def test_automatic_provider_outage_is_bounded_and_fail_closed(self):
        from .automatic_moderation import process,ProviderUnavailable
        from unittest.mock import Mock
        self.moderation_fixture();provider=Mock();provider.assess.side_effect=ProviderUnavailable('QUOTA')
        self.assertEqual(process('messages','msg',provider,True),'PROVIDER_UNAVAILABLE')
        self.assertEqual(process('messages','msg',provider,True),'WAITING_OR_LIMITED')
        self.assertEqual(provider.assess.call_count,1)

    def test_automatic_video_audio_are_never_partially_approved(self):
        from .automatic_moderation import process
        from unittest.mock import Mock
        self.status_fixture('VIDEO');provider=Mock()
        self.assertEqual(process('statuses','status',provider,True),'HUMAN_REQUIRED');provider.assess.assert_not_called()

    def test_enabled_multimedia_even_clear_stays_private_and_cached(self):
        from .automatic_moderation import process,Assessment
        from .moderation import rows
        from unittest.mock import Mock
        self.status_fixture('VIDEO');provider=Mock();provider.assess_media.return_value=Assessment('CLEAR','controlled')
        with patch.dict('os.environ',{'MAIN_MODERATION_MEDIA_ENABLED':'true'}):
            self.assertEqual(process('statuses','status',provider,True),'HUMAN_REQUIRED')
            self.assertEqual(process('statuses','status',provider,True),'HUMAN_REQUIRED')
        self.assertEqual(provider.assess_media.call_count,1)
        self.assertEqual(rows("SELECT state FROM status_update WHERE id='status'")[0]['state'],'PENDING')
        self.assertEqual(len(rows('SELECT id FROM notification')),0)

    def test_automatic_changed_revision_cannot_be_published(self):
        from .automatic_moderation import process,Assessment
        from .moderation import execute,rows
        from unittest.mock import Mock
        self.moderation_fixture();provider=Mock()
        def changed(*args):
            execute("UPDATE message_revision SET content_hash='changed' WHERE message_id='msg'")
            return Assessment('CLEAR','synthetic')
        provider.assess.side_effect=changed
        self.assertEqual(process('messages','msg',provider,True),'STALE_OR_FORBIDDEN')
        self.assertIsNone(rows("SELECT published_revision FROM message WHERE id='msg'")[0]['published_revision'])

    def test_automatic_requires_approved_policy_and_authorized_reviewer(self):
        from .automatic_moderation import run_batch
        from unittest.mock import Mock
        provider=Mock()
        with self.assertRaisesMessage(ValueError,'POLICY_NOT_APPROVED'):run_batch(provider,env={})
        env=dict(MAIN_MODERATION_POLICY_APPROVED='true',MAIN_MODERATION_POLICY_VERSION='test',MAIN_MODERATION_REVIEWER='alumno',MAIN_MODERATION_RETENTION_DAYS='30')
        with self.assertRaisesMessage(ValueError,'REVIEWER_NOT_AUTHORIZED'):run_batch(provider,env=env)
        provider.assess.assert_not_called()

    def test_automatic_parser_rejects_incomplete_provider_response(self):
        from .automatic_moderation import parse_assessment,ProviderUnavailable
        with self.assertRaises(ProviderUnavailable):parse_assessment({'results':[{'flagged':False,'categories':{}}]},'TEXT')

    def test_automatic_shadow_can_be_applied_without_second_provider_call(self):
        from .automatic_moderation import process,Assessment
        from unittest.mock import Mock
        self.moderation_fixture();provider=Mock();provider.assess.return_value=Assessment('CLEAR','synthetic')
        self.assertEqual(process('messages','msg',provider),'CLEAR_SHADOW')
        self.assertEqual(process('messages','msg',provider,True),'APPROVED')
        self.assertEqual(provider.assess.call_count,1)

    def test_automatic_completed_assessment_does_not_starve_other_queue_items(self):
        from .automatic_moderation import process,pending,Assessment
        from unittest.mock import Mock
        self.moderation_fixture();provider=Mock();provider.assess.return_value=Assessment('HUMAN_REQUIRED','synthetic')
        process('messages','msg',provider)
        self.status_fixture()
        self.assertEqual(pending(1,'test-only',False),[('statuses','status')])

    def test_automatic_image_never_releases_with_partial_modality_coverage(self):
        from .automatic_moderation import process,Assessment
        from .moderation import rows
        from unittest.mock import Mock
        self.status_fixture('IMAGE');provider=Mock();provider.assess.return_value=Assessment('CLEAR','synthetic')
        self.assertEqual(process('statuses','status',provider,True),'HUMAN_REQUIRED')
        self.assertEqual(rows("SELECT state FROM status_update WHERE id='status'")[0]['state'],'PENDING')

    def test_admin_summary_is_current_hash_only_and_contains_no_transcript(self):
        from .automatic_moderation import process,Assessment
        from .moderation import execute
        from unittest.mock import Mock
        self.moderation_fixture();provider=Mock();provider.assess.return_value=Assessment('HUMAN_REQUIRED','controlled',('harassment','unknown-provider-field'))
        process('messages','msg',provider)
        summary=self.client.get('/api/admin/v1/moderation/messages').json()[0]['automaticReview']
        self.assertEqual(summary['categories'],['harassment']);self.assertEqual(summary['coverage'],'TEXT')
        self.assertTrue(summary['humanRequired']);self.assertNotIn('transcript',summary);self.assertNotIn('model',summary)
        execute("UPDATE message_revision SET content_hash='new-version' WHERE message_id='msg'")
        self.assertIsNone(self.client.get('/api/admin/v1/moderation/messages').json()[0]['automaticReview'])
        self.assertEqual(Client().get('/api/admin/v1/moderation/messages').status_code,401)

    def test_video_summary_has_partial_coverage_without_automatic_release(self):
        from .automatic_moderation import process,Assessment
        from .moderation import rows
        from unittest.mock import Mock
        self.status_fixture('VIDEO');provider=Mock()
        provider.assess_media.return_value=Assessment('CLEAR','controlled',('violence',),'VIDEO_SAMPLED_PARTIAL',2,7.25)
        with patch.dict('os.environ',{'MAIN_MODERATION_MEDIA_ENABLED':'true'}):process('statuses','status',provider,True)
        summary=self.client.get('/api/admin/v1/moderation/statuses').json()[0]['automaticReview']
        self.assertEqual(summary['outcome'],'HUMAN_REQUIRED');self.assertEqual(summary['coverage'],'VIDEO_SAMPLED_PARTIAL')
        self.assertEqual(summary['sampledFrames'],2);self.assertEqual(summary['durationSeconds'],7.25)
        self.assertEqual(rows("SELECT state FROM status_update WHERE id='status'")[0]['state'],'PENDING')
        self.assertEqual(len(rows('SELECT id FROM notification')),0)

    def test_retention_preview_boundary_apply_and_idempotency(self):
        from .retention import batch
        from .moderation import execute, rows, now
        self.moderation_fixture(media=True); instant=now()
        execute('UPDATE message_revision SET submitted_at=%s',[instant-timedelta(days=7)+timedelta(seconds=1)])
        self.assertEqual(batch(instant=instant)['counts']['eligible'],0)
        execute('UPDATE message_revision SET submitted_at=%s',[instant-timedelta(days=7)])
        self.assertEqual(batch(instant=instant)['counts']['eligible'],1)
        self.assertEqual(rows('SELECT body FROM message_revision')[0]['body'],'hola')
        self.assertEqual(batch(apply=True,instant=instant)['counts']['purged'],1)
        self.assertEqual(rows('SELECT body,state FROM message_revision')[0],{'body':'','state':'REJECTED'})
        self.assertFalse(rows('SELECT * FROM message_attachment_chunk'))
        self.assertFalse(rows('SELECT * FROM message_attachment'))
        self.assertFalse(rows('SELECT * FROM notification'))
        self.assertEqual(batch(apply=True,instant=instant)['counts']['purged'],0)
        self.assertEqual(len(rows("SELECT id FROM administrative_audit WHERE action='RETENTION_CONTENT_PURGED'")),1)

    def test_retention_keeps_published_attachment_and_fresh_edit(self):
        from .retention import batch
        from .moderation import execute, rows, now
        self.moderation_fixture(media=True); instant=now()
        execute("UPDATE message_revision SET state='APPROVED',submitted_at=%s",[instant-timedelta(days=100)])
        execute('UPDATE message SET published_revision=1,created_at=%s',[instant-timedelta(days=100)])
        execute("INSERT INTO message_revision(message_id,revision,body,state,content_hash,submitted_at) VALUES('msg',2,'edición','PENDING','new',%s)",[instant])
        self.assertEqual(batch(apply=True,instant=instant)['counts']['purged'],0)
        execute('UPDATE message_revision SET submitted_at=%s WHERE revision=2',[instant-timedelta(days=8)])
        self.assertEqual(batch(apply=True,instant=instant)['counts']['purged'],1)
        self.assertEqual(rows('SELECT body FROM message_revision WHERE revision=1')[0]['body'],'hola')
        self.assertEqual(len(rows('SELECT * FROM message_attachment_chunk')),1)
        self.assertEqual(rows('SELECT published_revision FROM message')[0]['published_revision'],1)

    def test_retention_rejected_uses_decision_and_migration_floor(self):
        from .retention import batch
        from .moderation import execute, now
        self.moderation_fixture(); instant=now()
        execute("UPDATE message_revision SET state='REJECTED',submitted_at=%s,reviewed_at=%s",[instant,instant-timedelta(days=100)])
        self.assertEqual(batch(apply=True,instant=instant)['counts']['purged'],0)
        execute('UPDATE message_revision SET submitted_at=%s,reviewed_at=%s',[instant-timedelta(days=100),instant-timedelta(days=29)])
        self.assertEqual(batch(apply=True,instant=instant)['counts']['purged'],0)
        execute('UPDATE message_revision SET reviewed_at=%s',[instant-timedelta(days=30)])
        self.assertEqual(batch(apply=True,instant=instant)['counts']['purged'],1)

    def test_retention_hold_auth_csrf_audit_and_release_grace(self):
        from .retention import batch
        from .moderation import execute, rows, now
        self.moderation_fixture(); instant=now()
        path='/api/admin/v1/moderation/messages/msg/retention-hold'
        value={'active':True,'reason':'Apelación sintética abierta'}
        self.assertEqual(Client().get(path).status_code,401)
        self.assertEqual(self.client.post(path,json.dumps(value),content_type='application/json').status_code,403)
        self.assertEqual(self.academic_call('moderation/messages/msg/retention-hold',value).status_code,200)
        execute('UPDATE message_revision SET submitted_at=%s',[instant-timedelta(days=100)])
        execute('UPDATE administrative_audit SET occurred_at=%s',[instant-timedelta(days=100)])
        self.assertEqual(batch(apply=True,instant=instant)['counts']['purged'],0)
        self.assertTrue(rows('SELECT id FROM administrative_audit'))
        self.assertEqual(self.academic_call('moderation/messages/msg/retention-hold',dict(value,active=False)).status_code,200)
        self.assertEqual(batch(apply=True,instant=instant)['counts']['purged'],0)
        self.login('alumno')
        self.assertEqual(self.academic_call('moderation/messages/msg/retention-hold',value).status_code,401)

    def test_retention_status_media_audit_scope_and_rollback(self):
        from .retention import batch, event
        from .moderation import execute, rows, now
        self.status_fixture('VIDEO'); instant=now()
        execute('UPDATE status_update SET retention_started_at=%s',[instant-timedelta(days=8)])
        with patch('administration.retention.event',side_effect=IntegrityError('synthetic')):
            with self.assertRaises(IntegrityError): batch(apply=True,instant=instant)
        self.assertEqual(rows('SELECT body FROM status_update')[0]['body'],'hola')
        self.assertTrue(rows('SELECT * FROM status_media_chunk'))
        event('STATUS_REJECTED','status',instant-timedelta(days=90))
        event('COURSE_CREATED','1',instant-timedelta(days=100))
        result=batch(apply=True,instant=instant)['counts']
        self.assertEqual(result['purged'],1); self.assertEqual(result['auditPurged'],1)
        self.assertFalse(rows('SELECT * FROM status_media_chunk'))
        self.assertEqual(rows('SELECT body,state FROM status_update')[0],{'body':'','state':'DELETED'})
        self.assertTrue(rows("SELECT id FROM administrative_audit WHERE action='COURSE_CREATED'"))

    def test_retention_rechecks_stale_hash_and_command_gate(self):
        from .retention import minimize
        from .moderation import execute, rows, now
        from django.core.management import call_command
        from django.core.management.base import CommandError
        from io import StringIO
        self.moderation_fixture(); instant=now()
        execute('UPDATE message_revision SET submitted_at=%s',[instant-timedelta(days=8)])
        selected=rows('SELECT * FROM message_revision')[0]
        execute("UPDATE message_revision SET content_hash='changed'")
        self.assertEqual(minimize('messages',selected,instant,True),'changed')
        with patch.dict('os.environ',{'MAIN_RETENTION_APPLY':''}):
            with self.assertRaises(CommandError): call_command('retain_content',apply=True,stdout=StringIO())
        with self.assertRaises(CommandError): call_command('retain_content',limit=501,stdout=StringIO())

    def test_retention_hold_listing_is_admin_only_and_paginated(self):
        self.moderation_fixture()
        self.assertEqual(Client().get('/api/admin/v1/retention-holds').status_code,401)
        self.assertEqual(self.client.get('/api/admin/v1/retention-holds?limit=1000').status_code,400)
        self.assertEqual(self.academic_call('moderation/messages/msg/retention-hold',{'active':True,'reason':'Apelación de prueba'}).status_code,200)
        self.assertEqual(self.client.get('/api/admin/v1/retention-holds').json()[0]['id'],'msg')
        self.assertEqual(self.client.get('/api/admin/v1/retention-holds?offset=1').json(),[])

    def test_retention_old_assessments_and_closed_holds_expire(self):
        from .retention import batch
        from .moderation import execute, rows, now
        self.moderation_fixture(); instant=now(); old=instant-timedelta(days=90)
        execute("UPDATE message_revision SET state='APPROVED'")
        execute("INSERT INTO automatic_assessment(id,policy_version,subject_kind,subject_id,content_hash,outcome,attempts,lease_until,updated_at) VALUES('assessment','synthetic','messages','msg','hash','HUMAN_REQUIRED',1,%s,%s)",[old,old])
        execute("INSERT INTO moderation_retention_hold VALUES('messages','msg',TRUE,'Apelación','admin_test',%s,NULL,NULL)",[old])
        self.assertEqual(batch(apply=True,instant=instant)['counts']['assessmentsPurged'],0)
        execute("UPDATE moderation_retention_hold SET active=FALSE,closed_at=%s",[old])
        preview=batch(instant=instant)['counts']
        self.assertEqual(preview['assessmentsEligible'],1);self.assertEqual(preview['closedHoldsEligible'],1)
        self.assertTrue(rows('SELECT * FROM automatic_assessment'))
        result=batch(apply=True,instant=instant)['counts']
        self.assertEqual(result['assessmentsPurged'],1);self.assertEqual(result['closedHoldsPurged'],1)
        self.assertFalse(rows('SELECT * FROM moderation_retention_hold'))

    def appeal_fixture(self, status=False):
        from .moderation import execute,now
        value=self.status_fixture('IMAGE') if status else self.moderation_fixture(media=True)
        kind,item,revision=('statuses','status',0) if status else ('messages','msg',1)
        table,col=('status_update','id') if status else ('message_revision','message_id')
        execute(f"UPDATE {table} SET state='REJECTED',reviewed_by='admin_test',reviewed_at=%s WHERE {col}=%s",[now(),item])
        execute("INSERT INTO moderation_appeal(id,owner,subject_kind,subject_id,revision,content_hash,request_reason,state,created_at) VALUES('appeal','alumno',%s,%s,%s,%s,'Contexto educativo','OPEN',%s)",[kind,item,revision,value['contentHash'],now()])
        SharedUser.objects.create(username='reviewer_test',display_name='Revisor sintético',role='ADMIN',password_hash=HASH,enabled=True)
        return dict(outcome='RETURNED',reason='Requiere una segunda revisión del contexto.',contentHash=value['contentHash'])

    def test_appeal_independent_resolution_returns_to_review_without_publication(self):
        from .moderation import rows
        value=self.appeal_fixture()
        self.assertEqual(self.academic_call('appeals/appeal/resolve',value).status_code,403)
        self.login('reviewer_test')
        response=self.academic_call('appeals/appeal/resolve',value)
        self.assertEqual(response.status_code,200);self.assertFalse(response.json()['published'])
        self.assertEqual(rows('SELECT state FROM message_revision')[0]['state'],'PENDING')
        self.assertIsNone(rows('SELECT published_revision FROM message')[0]['published_revision'])
        self.assertFalse(rows('SELECT * FROM notification'))
        self.assertEqual(self.academic_call('appeals/appeal/resolve',value).status_code,409)

    def test_open_appeal_protects_content_audit_and_cannot_be_removed_as_manual_hold(self):
        from .moderation import execute,rows,now
        from .retention import batch
        self.appeal_fixture();instant=now()
        execute('UPDATE message_revision SET submitted_at=%s,reviewed_at=%s',[instant-timedelta(days=100)]*2)
        execute("INSERT INTO administrative_audit VALUES('audit','admin_test','APPEAL_OPENED','msg',%s)",[instant-timedelta(days=100)])
        self.assertEqual(batch(apply=True,instant=instant)['counts']['purged'],0)
        self.assertTrue(rows("SELECT id FROM administrative_audit WHERE id='audit'"))
        self.assertEqual(self.academic_call('moderation/messages/msg/retention-hold',{'active':False,'reason':'No puede cerrar apelación'}).status_code,409)

    def test_appeal_detail_media_auth_csrf_and_hash_integrity(self):
        from .moderation import execute
        value=self.appeal_fixture()
        self.assertEqual(Client().get('/api/admin/v1/appeals').status_code,401)
        self.assertEqual(self.client.get('/api/admin/v1/appeals').json()[0]['reason'],'Contexto educativo')
        self.assertEqual(self.client.get('/api/admin/v1/appeals/appeal').json()['text'],'hola')
        self.assertEqual(self.client.get('/api/admin/v1/appeals/appeal/media').content,b'archivo')
        self.assertEqual(self.client.post('/api/admin/v1/appeals/appeal/resolve',json.dumps(value),content_type='application/json').status_code,403)
        execute("UPDATE message_attachment_chunk SET payload=%s",[b'bad'])
        self.assertEqual(self.client.get('/api/admin/v1/appeals/appeal/media').status_code,409)

    def test_appeal_stale_revision_cannot_return_and_closes_as_superseded(self):
        from .moderation import execute,rows,now
        value=self.appeal_fixture();self.login('reviewer_test')
        execute("INSERT INTO message_revision(message_id,revision,body,state,content_hash) VALUES('msg',2,'nuevo','PENDING','new')")
        self.assertEqual(self.academic_call('appeals/appeal/resolve',value).status_code,409)
        self.assertEqual(self.academic_call('appeals/appeal/resolve',dict(value,outcome='SUPERSEDED')).status_code,200)
        self.assertEqual(rows('SELECT state FROM message_revision WHERE revision=2')[0]['state'],'PENDING')

    def test_expired_status_appeal_can_close_without_extending_lifetime(self):
        from .moderation import execute,rows,now
        value=self.appeal_fixture(status=True);self.login('reviewer_test')
        expired=now()-timedelta(days=1);execute('UPDATE status_update SET expires_at=%s',[expired])
        self.assertEqual(self.academic_call('appeals/appeal/resolve',value).status_code,409)
        self.assertEqual(self.academic_call('appeals/appeal/resolve',dict(value,outcome='SUPERSEDED')).status_code,200)
        self.assertEqual(rows('SELECT expires_at,state FROM status_update')[0],{'expires_at':expired,'state':'REJECTED'})

    def test_appeal_resolution_rolls_back_and_resolved_history_expires(self):
        from .moderation import rows,execute,now
        from .retention import batch
        value=self.appeal_fixture();self.login('reviewer_test')
        with patch('administration.retention.event',side_effect=IntegrityError('synthetic')):
            self.assertEqual(self.academic_call('appeals/appeal/resolve',value).status_code,409)
        self.assertEqual(rows('SELECT state FROM moderation_appeal')[0]['state'],'OPEN')
        self.assertEqual(rows('SELECT state FROM message_revision')[0]['state'],'REJECTED')
        self.assertEqual(self.academic_call('appeals/appeal/resolve',dict(value,outcome='UPHELD')).status_code,200)
        old=now()-timedelta(days=90);execute('UPDATE moderation_appeal SET decided_at=%s',[old])
        self.assertEqual(batch(apply=True)['counts']['appealsPurged'],1)

    def reviewer_fixture(self,initial=False):
        SharedUser.objects.create(username='limited_reviewer',display_name='Revisor sintético',role='REVIEWER',password_hash=HASH,enabled=True,password_change_required=initial)
        return self.login('limited_reviewer')

    def test_reviewer_can_access_review_but_never_academic_identity_or_audit_modules(self):
        self.assertEqual(self.reviewer_fixture().status_code,200)
        for path in ('moderation/messages','moderation/statuses','appeals','retention-holds'):
            self.assertEqual(self.client.get('/api/admin/v1/'+path).status_code,200,path)
        for path in ('users','courses','audit'):
            self.assertEqual(self.client.get('/api/admin/v1/'+path).status_code,403,path)
        self.assertEqual(self.client.get('/api/admin/actividades').status_code,403)
        self.assertEqual(self.academic_call('timetable',{}).status_code,403)
        self.assertEqual(self.academic_call('courses/1/grades',{},'put').status_code,403)
        self.assertEqual(self.client.get('/api/admin/perfil').json()['rol'],'REVIEWER')
        self.assertEqual(self.academic_call('users',{'username':'escalation','role':'ADMIN'}).status_code,403)

    def test_initial_reviewer_must_set_password_before_reading_any_content(self):
        self.assertTrue(self.reviewer_fixture(initial=True).json()['mustChangePassword'])
        response=self.client.get('/api/admin/v1/moderation/messages')
        self.assertEqual(response.status_code,403);self.assertEqual(response.json()['error']['code'],'PASSWORD_CHANGE_REQUIRED')
        self.assertEqual(self.client.get('/moderation.html').status_code,403)
        self.assertEqual(self.client.get('/api/admin/perfil').status_code,200)
        self.assertEqual(self.client.post('/api/admin/logout',HTTP_X_CSRFTOKEN=self.token()).status_code,200)

    def change_own_password(self,current=PASSWORD,new='SyntheticPersonalReview2026!'):
        return self.client.post('/api/admin/reviewer/password',json.dumps({'currentPassword':current,'newPassword':new}),content_type='application/json',HTTP_X_CSRFTOKEN=self.token())

    def test_reviewer_password_change_revokes_other_sessions_and_old_credentials(self):
        self.reviewer_fixture(initial=True)
        other=Client(enforce_csrf_checks=True);csrf=other.get('/api/admin/csrf').json()['token']
        self.assertEqual(other.post('/api/admin/login',{'username':'limited_reviewer','password':PASSWORD},HTTP_X_CSRFTOKEN=csrf).status_code,200)
        self.assertEqual(self.change_own_password().status_code,200)
        self.assertFalse(self.client.get('/api/admin/perfil').json()['mustChangePassword'])
        self.assertEqual(self.client.get('/api/admin/v1/moderation/messages').status_code,200)
        self.assertEqual(other.get('/api/admin/perfil').status_code,401)
        self.assertEqual(self.login('limited_reviewer').status_code,401)
        self.assertEqual(self.login('limited_reviewer','SyntheticPersonalReview2026!').status_code,200)

    def test_reviewer_password_requires_current_secret_csrf_and_atomic_audit(self):
        self.reviewer_fixture(initial=True)
        self.assertEqual(self.change_own_password(current='incorrect').status_code,400)
        self.assertEqual(self.change_own_password(new=PASSWORD).status_code,400)
        self.assertEqual(self.change_own_password(new='short').status_code,400)
        self.assertEqual(self.client.post('/api/admin/reviewer/password','{}',content_type='application/json').status_code,403)
        with patch('administration.review_accounts.record',side_effect=IntegrityError('synthetic')):
            self.assertEqual(self.change_own_password().status_code,409)
        self.assertTrue(SharedUser.objects.get(username='limited_reviewer').password_change_required)
        self.assertEqual(self.login('limited_reviewer').status_code,200)

    def test_reviewer_provision_is_cli_only_and_never_overwrites_existing_identity(self):
        from django.core.management import call_command
        from django.core.management.base import CommandError
        from io import StringIO
        with patch.dict('os.environ',{'MAIN_REVIEWER_INITIAL_PASSWORD':'SyntheticInitialReview2026!'}):
            call_command('provision_reviewer',username='new.reviewer',name='Revisor sintético',stdout=StringIO())
        user=SharedUser.objects.get(username='new.reviewer');digest=user.password_hash
        self.assertEqual(user.role,'REVIEWER');self.assertTrue(user.password_change_required)
        with self.assertRaises(CommandError):call_command('provision_reviewer',username='new.reviewer',name='Otro',stdout=StringIO())
        self.assertEqual(SharedUser.objects.get(username='new.reviewer').password_hash,digest)
        self.login()
        self.assertEqual(self.academic_call('users',dict(username='escalation',name='No autorizado',role='REVIEWER',password=PASSWORD)).status_code,400)
        self.assertEqual(self.academic_call('users/new.reviewer/disable',{}).status_code,403)

    def test_disabled_reviewer_is_immediately_revoked_and_cannot_be_a_contact(self):
        self.reviewer_fixture();SharedUser.objects.filter(username='limited_reviewer').update(enabled=False)
        self.assertEqual(self.client.get('/api/admin/v1/moderation/messages').status_code,401)
        SharedUser.objects.filter(username='limited_reviewer').update(enabled=True)
        self.login();self.assertEqual(self.academic_call('contacts',dict(first='alumno',second='limited_reviewer')).status_code,400)

    def test_limited_reviewer_can_resolve_appeal_independently(self):
        value=self.appeal_fixture();self.reviewer_fixture()
        self.assertEqual(self.academic_call('appeals/appeal/resolve',value).status_code,200)
        self.assertEqual(self.client.get('/api/admin/v1/users').status_code,403)

    def test_reviewer_password_limits_repeated_wrong_current_secret(self):
        self.reviewer_fixture(initial=True)
        for attempt in range(8):self.assertEqual(self.change_own_password(current='incorrect').status_code,400)
        self.assertEqual(self.change_own_password().status_code,429)

    def test_unactivated_reviewer_cannot_enable_automatic_processing(self):
        from .automatic_moderation import run_batch
        from unittest.mock import Mock
        self.reviewer_fixture(initial=True);provider=Mock()
        env=dict(MAIN_MODERATION_POLICY_APPROVED='true',MAIN_MODERATION_POLICY_VERSION='synthetic-reviewer-test',MAIN_MODERATION_REVIEWER='limited_reviewer',MAIN_MODERATION_RETENTION_DAYS='30')
        with self.assertRaisesRegex(ValueError,'REVIEWER_NOT_AUTHORIZED'):run_batch(provider,env=env)
        SharedUser.objects.filter(username='limited_reviewer').update(password_change_required=False)
        self.assertEqual(run_batch(provider,env=env),{})
        provider.assess.assert_not_called()


    def test_school_activation_invitation_stores_only_secret_hash(self):
        self.login()
        response=self.academic_call('users/alumno/invitation',{'delivery':'SCHOOL'})
        self.assertEqual(response.status_code,201)
        code=response.json()['code'];self.assertEqual(len(code),32)
        with connection.cursor() as cursor:
            cursor.execute('SELECT token_hash,credential_version,purpose,delivery FROM account_access_token WHERE username=%s',['alumno'])
            token=cursor.fetchone()
        self.assertEqual(token[0],hashlib.sha256(code.encode()).hexdigest())
        from .views import fingerprint
        self.assertEqual(token[1],fingerprint(SharedUser.objects.get(pk='alumno')))
        self.assertEqual(token[2:],('ACTIVATE','SCHOOL'))

    def test_invitation_lifetime_is_thirty_minutes_across_new_year(self):
        self.login()
        self.assertEqual(self.academic_call('users/alumno/contact', {
            'email': 'family@example.test', 'verified': False,
        }).status_code, 200)
        created = datetime(2026, 12, 31, 23, 50)
        expires = datetime(2027, 1, 1, 0, 20)
        with self.settings(EMAIL_HOST='smtp.example.test', DEFAULT_FROM_EMAIL='school@example.test'):
            for delivery in ('SCHOOL', 'EMAIL'):
                with self.subTest(delivery=delivery):
                    with patch('administration.account_access.now', return_value=created), \
                            patch('administration.account_access.send_mail') as send:
                        response = self.academic_call('users/alumno/invitation', {'delivery': delivery})
                    self.assertEqual(response.status_code, 201)
                    self.assertEqual(response.json()['expiresAt'], expires.isoformat())
                    if delivery == 'EMAIL':
                        send.assert_called_once()
                        self.assertNotIn('code', response.json())
                    else:
                        send.assert_not_called()
                        self.assertIn('code', response.json())
                    with connection.cursor() as cursor:
                        cursor.execute('SELECT created_at, expires_at FROM account_access_token '
                                       'WHERE username=%s AND delivery=%s AND used_at IS NULL', ['alumno', delivery])
                        issued, deadline = (datetime.fromisoformat(str(value)) for value in cursor.fetchone())
                    self.assertEqual((issued, deadline), (created, expires))
                    self.assertEqual(deadline - issued, timedelta(minutes=30))

    def test_account_contacts_are_admin_only_and_unique(self):
        self.assertEqual(self.client.get('/api/admin/v1/users/alumno/contact').status_code,401)
        self.login()
        value={'email':'family@example.test','verified':True}
        self.assertEqual(self.academic_call('users/alumno/contact',value).status_code,200)
        response=self.client.get('/api/admin/v1/users/alumno/contact')
        self.assertEqual(response.json()['email'],'family@example.test');self.assertTrue(response.json()['verified'])
        self.assertEqual(self.academic_call('users/admin_test/contact',value).status_code,409)

    def test_disabled_or_archived_account_revokes_invitation(self):
        self.login();self.academic_call('users/alumno/invitation',{'delivery':'SCHOOL'})
        self.assertEqual(self.academic_call('users/alumno/disable',{}).status_code,200)
        with connection.cursor() as cursor:
            cursor.execute('SELECT COUNT(*) FROM account_access_token WHERE username=%s AND used_at IS NULL',['alumno'])
            self.assertEqual(cursor.fetchone()[0],0)
        self.academic_call('users/alumno/archive',{})
        self.assertEqual(self.academic_call('users/alumno/invitation',{'delivery':'SCHOOL'}).status_code,404)

    def test_admin_roles_are_not_public_activation_targets(self):
        self.login()
        self.assertEqual(self.academic_call('users/admin_test/invitation',{'delivery':'SCHOOL'}).status_code,403)

    def test_changed_contact_revokes_previous_invitation(self):
        self.login();self.academic_call('users/alumno/invitation',{'delivery':'SCHOOL'})
        self.assertEqual(self.academic_call('users/alumno/contact',{'email':'new@example.test','verified':False}).status_code,200)
        with connection.cursor() as cursor:
            cursor.execute('SELECT COUNT(*) FROM account_access_token WHERE used_at IS NULL')
            self.assertEqual(cursor.fetchone()[0],0)

    def test_failed_email_delivery_rolls_back_secret(self):
        self.login();self.academic_call('users/alumno/contact',{'email':'family@example.test','verified':False})
        with self.settings(EMAIL_HOST='smtp.example.test',DEFAULT_FROM_EMAIL='school@example.test'):
            with patch('administration.account_access.send_mail',side_effect=RuntimeError('unavailable')):
                self.assertEqual(self.academic_call('users/alumno/invitation',{'delivery':'EMAIL'}).status_code,503)
        with connection.cursor() as cursor:
            cursor.execute('SELECT COUNT(*) FROM account_access_token')
            self.assertEqual(cursor.fetchone()[0],0)


    def test_new_school_account_can_require_personal_activation(self):
        self.login()
        response=self.academic_call('users',{'username':'pending_family','name':'Familia pendiente','role':'FAMILIAR','password':PASSWORD,'activationRequired':True})
        self.assertEqual(response.status_code,201)
        self.assertFalse(SharedUser.objects.get(pk='pending_family').enabled)
        self.assertEqual(self.academic_call('users/pending_family/invitation',{'delivery':'SCHOOL'}).status_code,201)


    def test_pending_family_requests_require_admin_and_do_not_activate_on_review(self):
        self.assertEqual(self.client.get('/api/admin/access/requests').status_code,401)
        SharedUser.objects.create(username='request_family',display_name='Familia solicitante',role='FAMILIAR',password_hash=HASH,enabled=False)
        with connection.cursor() as cursor:
            cursor.execute('INSERT INTO account_contact(username,email,created_at,updated_at) VALUES(%s,%s,%s,%s)', ['request_family','request@example.test',datetime.now(),datetime.now()])
        self.login()
        response=self.client.get('/api/admin/access/requests?offset=0&limit=20')
        self.assertEqual(response.status_code,200)
        self.assertEqual([row['username'] for row in response.json()],['request_family'])
        self.assertIn('no-store',response.headers['Cache-Control'])
        result=self.academic_call('users/request_family/invitation',{'delivery':'SCHOOL'})
        self.assertEqual(result.status_code,201)
        self.assertEqual(self.client.get('/api/admin/access/requests').json(),[])
        self.assertFalse(SharedUser.objects.get(pk='request_family').enabled)
        with connection.cursor() as cursor:
            cursor.execute('SELECT approved_by,verified_at FROM account_contact WHERE username=%s',['request_family'])
            row=cursor.fetchone()
        self.assertEqual(row[0],'admin_test');self.assertIsNone(row[1])

    def test_pending_family_requests_validate_pagination(self):
        self.login()
        self.assertEqual(self.client.get('/api/admin/access/requests?offset=-1').status_code,400)
        self.assertEqual(self.client.get('/api/admin/access/requests?limit=1000').status_code,400)
