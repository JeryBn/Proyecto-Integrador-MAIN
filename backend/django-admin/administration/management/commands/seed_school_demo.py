"""Explicit, repeatable seed for a new local demonstration database."""

from datetime import date
import sys

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from administration.academic import ValidationError
from administration.identity import password
from administration.models import Audit, SharedUser
from administration.moderation import now
from administration.retention import event
from .provision_admin import private_password


SEED_MARK = 'colegia-school-demo-v1'


class Command(BaseCommand):
    help = 'Carga datos ficticios de los cuatro roles únicamente en un esquema escolar vacío.'

    def add_arguments(self, parser):
        parser.add_argument('--yes-local-demo', action='store_true')
        parser.add_argument('--password-stdin', action='store_true', help='Lee la clave por stdin, sin mostrarla.')

    def handle(self, *args, **options):
        if not options['yes_local_demo']:
            raise CommandError('Confirma que la base es local y desechable con --yes-local-demo.')
        if connection.vendor != 'mysql':
            raise CommandError('Este seed requiere un esquema MySQL V27.')
        with connection.cursor() as cursor:
            cursor.execute("SELECT GET_LOCK('colegia:demo:seed', 0)")
            if cursor.fetchone()[0] != 1:
                raise CommandError('Otra carga ficticia está en curso.')
            try:
                if Audit.objects.filter(action='DEMO_SEEDED', subject=SEED_MARK).exists():
                    self.stdout.write('La demostración ya existe. Se conservaron las cuentas y los registros.')
                    return
                if options['password_stdin']:
                    secret = sys.stdin.readline().rstrip('\r\n')
                else:
                    secret = private_password('COLEGIA_DEMO_PASSWORD', True)
                self.seed(cursor, secret)
            finally:
                cursor.execute("SELECT RELEASE_LOCK('colegia:demo:seed')")
        self.stdout.write(self.style.SUCCESS('Datos ficticios creados. demo_admin debe cambiar su clave al ingresar.'))

    @transaction.atomic
    def seed(self, cursor, secret):
        for table in ('main_user', 'alumno', 'docente', 'curso', 'school_year', 'school_classroom'):
            cursor.execute(f'SELECT 1 FROM {table} LIMIT 1')
            if cursor.fetchone() is not None:
                raise CommandError('La base ya contiene registros escolares. No se modificó.')
        try:
            credentials = [password(secret) for _ in range(4)]
        except ValidationError as exc:
            raise CommandError(str(exc)) from None

        cursor.execute("INSERT INTO alumno(id,usuario,nombre) VALUES(1,'demo_alumno','Alumno Demo')")
        cursor.execute("INSERT INTO docente(id,nombre) VALUES(1,'Docente Demo')")
        for identity, encrypted in zip([
            ('demo_admin', 'Administración Demo', 'ADMIN', None, None),
            ('demo_alumno', 'Alumno Demo', 'ALUMNO', 1, None),
            ('demo_docente', 'Docente Demo', 'DOCENTE', None, 1),
            ('demo_apoderado', 'Apoderado Demo', 'FAMILIAR', None, None),
        ], credentials):
            username, display_name, role, student, teacher = identity
            SharedUser.objects.create(username=username, display_name=display_name, role=role,
                                      alumno_id=student, docente_id=teacher, password_hash=encrypted,
                                      enabled=True, notifications=False, status_audience='PRIVATE',
                                      password_change_required=(role == 'ADMIN'))

        year = date.today().year
        cursor.execute('INSERT INTO school_year(id,name) VALUES(%s,%s)', [year, f'Año escolar {year}'])
        cursor.executemany('INSERT INTO school_period(id,year_id,name,position) VALUES(%s,%s,%s,%s)',
                           [(f'demo-period-{index}', year, f'Trimestre {index}', index) for index in range(1, 4)])
        cursor.execute("UPDATE school_year SET active_period_id='demo-period-1' WHERE id=%s", [year])
        cursor.executemany(
            "INSERT INTO school_classroom(id,year_id,level,grade,section,grading_mode,maximum,passing_score,passing_achievement) "
            "VALUES(%s,%s,'SECUNDARIA',%s,'A','NUMERIC',20,11,'A')",
            [(f'demo-class-{grade}', year, grade) for grade in range(1, 6)],
        )
        timestamp = now()
        cursor.execute("INSERT INTO school_enrollment(id,year_id,classroom_id,student_id,created_at) "
                       "VALUES('demo-enrollment',%s,'demo-class-2',1,%s)", [year, timestamp])
        cursor.executemany('INSERT INTO curso(id,nombre,docente_id) VALUES(%s,%s,1)',
                           [(1, 'Matemática'), (2, 'Comunicación')])
        cursor.executemany("INSERT INTO school_course(id,classroom_id,course_id,teacher_username) "
                           "VALUES(%s,'demo-class-2',%s,'demo_docente')", [('demo-math', 1), ('demo-communication', 2)])
        cursor.executemany('INSERT INTO matricula(alumno_id,curso_id) VALUES(1,%s)', [(1,), (2,)])
        cursor.execute("INSERT INTO guardian_link(guardian,alumno_id,verified_by,verified_at) "
                       "VALUES('demo_apoderado',1,'demo_admin',%s)", [timestamp])
        event('ADMIN_PROVISIONED', 'demo_admin', timestamp, actor='demo-seed')
        event('DEMO_SEEDED', SEED_MARK, timestamp, actor='demo_admin')
