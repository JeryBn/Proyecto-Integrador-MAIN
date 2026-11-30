"""Install the packaged Flyway schema in a dedicated local Compose project."""

import argparse
from contextlib import contextmanager
import os
import re
import secrets
import signal
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
USER = 'colegia_flyway'
ACCOUNT = f"'{USER}'@'%'"
PROTECTED = {'colegia', 'colegia-qa04', 'colegia-demo', 'colegia-clean10a'}
TRIGGER_COLUMNS = {
    'school_course': 'course_id',
    'matricula': 'curso_id',
    'actividad': 'curso_id',
    'timetable': 'curso_id',
    'course_grade': 'course_id',
    'school_publication': 'course_id',
}
ROOT_SQL = ['exec', '-T', 'mysql', 'sh', '-ec',
            'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot --connect-timeout=5 '
            '--batch --skip-column-names --unbuffered "$MYSQL_DATABASE"']


class Installer:
    def __init__(self, project):
        self.compose = ['docker', 'compose', '-p', project, '-f', 'docker-compose.yml']

    def run(self, args, data=None, capture=False, timeout=300):
        return subprocess.run(self.compose + args, input=data, text=True, cwd=ROOT,
                              stdout=subprocess.PIPE if capture else None,
                              check=True, timeout=timeout).stdout

    def sql(self, statement):
        return self.run(ROOT_SQL, statement + '\n', capture=True, timeout=30).strip()

    @contextmanager
    def exclusive_installation(self):
        with subprocess.Popen(self.compose + ROOT_SQL, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True, cwd=ROOT) as lock:
            try:
                lock.stdin.write("SELECT GET_LOCK('colegia:flyway:install',0);\n")
                lock.stdin.flush()
                if lock.stdout.readline().strip() != '1':
                    raise RuntimeError('Ya hay otra instalación en curso o MySQL no concedió el bloqueo.')
                yield
            finally:
                lock.stdin.close()
                try:
                    lock.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    lock.kill()

    def grant_trigger_sources(self):
        self.sql('\n'.join(
            f'GRANT TRIGGER, SELECT (`{column}`) ON `{self.schema}`.`{table}` TO {ACCOUNT};'
            for table, column in TRIGGER_COLUMNS.items()
        ))

    def grant_trigger_access(self):
        self.grant_trigger_sources()
        self.sql(f'GRANT SELECT (id, history_verified_empty), UPDATE (history_verified_empty) '
                 f'ON `{self.schema}`.`curso` TO {ACCOUNT};')

    def account_exists(self):
        return self.sql(f"SELECT COUNT(*) FROM mysql.user WHERE user='{USER}' AND host='%';") == '1'

    def close_account(self):
        if not self.account_exists():
            return
        self.sql(f'ALTER USER {ACCOUNT} ACCOUNT LOCK;')
        for session_id in self.sql(f"SELECT ID FROM information_schema.PROCESSLIST WHERE USER='{USER}';").splitlines():
            if not session_id.isdecimal():
                raise RuntimeError('Identificador de conexión inválido.')
            try:
                self.sql(f'KILL CONNECTION {session_id};')
            except subprocess.CalledProcessError:
                # The one-shot migrator may already have closed this connection.
                if self.sql(f'SELECT ID FROM information_schema.PROCESSLIST WHERE ID={session_id};'):
                    raise
        self.sql(f'REVOKE ALL PRIVILEGES, GRANT OPTION FROM {ACCOUNT};')
        owned_triggers = self.sql(f"SELECT COUNT(*) FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=DATABASE() "
                                  f"AND DEFINER='{USER}@%';")
        if owned_triggers != '0':
            self.grant_trigger_access()
        print('Cuenta de migración bloqueada y permisos temporales revocados.', flush=True)

    def migrate(self, target, password):
        self.run(['run', '--rm', '-T', '--no-deps', '--entrypoint', 'java', 'springboot',
                  '-Dloader.main=pe.tecsup.main.install.SchemaMigration', '-cp', '/app/app.jar',
                  'org.springframework.boot.loader.launch.PropertiesLauncher', str(target)], password + '\n')

    def install(self, recover):
        running = set(self.run(['ps', '--services', '--filter', 'status=running'], capture=True).split())
        if running & {'springboot', 'django-admin', 'web-admin', 'web-usuario'}:
            raise RuntimeError('Detén primero las aplicaciones de este proyecto para impedir escrituras.')
        self.run(['up', '-d', '--wait', '--wait-timeout', '120', 'mysql'])
        with self.exclusive_installation():
            self.install_locked(recover)

    def install_locked(self, recover):
        self.schema = self.sql('SELECT DATABASE();')
        if not re.fullmatch(r'[A-Za-z0-9_]{1,64}', self.schema):
            raise RuntimeError('DB_NAME debe contener solo letras, números y guiones bajos.')
        if self.sql(f"SELECT CURRENT_USER() LIKE '{USER}@%';") != '0':
            raise RuntimeError('Se requiere el administrador local de MySQL.')
        if recover:
            self.close_account()
            return
        if self.sql('SELECT @@log_bin, @@log_bin_trust_function_creators, @@foreign_key_checks;') != '1\t0\t1':
            raise RuntimeError('Se requieren log_bin=1, log_bin_trust_function_creators=0 y claves foráneas activas.')
        history = self.sql("SELECT COUNT(*) FROM information_schema.TABLES "
                           "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='flyway_schema_history';")
        if history == '1':
            version, failures = self.sql('SELECT COALESCE(MAX(CAST(version AS UNSIGNED)),0), '
                                         'COALESCE(SUM(success=0),0) FROM flyway_schema_history;').split('\t')
        else:
            version, failures = '0', '0'
            if self.sql('SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE();') != '0':
                raise RuntimeError('El esquema tiene tablas sin historial Flyway. Revisa antes de migrar.')
        if failures != '0' or version not in {'0', '26', '27'}:
            raise RuntimeError('El esquema no está vacío, en V26 o en V27 con historial exitoso. Conserva el volumen.')
        if version == '27':
            if self.sql(f"SELECT account_locked FROM mysql.user WHERE user='{USER}' AND host='%';") != 'Y':
                raise RuntimeError('Comprueba el definidor bloqueado antes de iniciar las aplicaciones.')
            self.verify()
            return
        if version == '26':
            self.verify_course_references()
            if self.sql("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                        "AND TABLE_NAME='curso' AND COLUMN_NAME IN ('archived','history_verified_empty');") != '0':
                raise RuntimeError('Se detectó DDL de V27 sin historial exitoso. Usa el respaldo verificado.')
        self.run(['build', 'springboot'], timeout=900)
        exists = self.account_exists()
        if exists and (self.sql(f'SHOW GRANTS FOR {ACCOUNT};').replace('`', "'") != f'GRANT USAGE ON *.* TO {ACCOUNT}'
                       or self.sql(f"SELECT account_locked FROM mysql.user WHERE user='{USER}' AND host='%';") != 'Y'):
            raise RuntimeError('La cuenta de migración ya existe con acceso. Revisa su estado antes de reintentar.')
        password = secrets.token_hex(32)
        try:
            operation = 'ALTER' if exists else 'CREATE'
            self.sql(f"{operation} USER {ACCOUNT} IDENTIFIED BY '{password}' ACCOUNT LOCK;")
            schema = f'`{self.schema}`'
            temporary = f'GRANT SELECT, INSERT, CREATE, ALTER, INDEX, REFERENCES ON {schema}.* TO {ACCOUNT};'
            # MySQL requires CREATE in the same GRANT to name a table that Flyway has yet to create.
            self.sql(temporary + f'\nGRANT CREATE, UPDATE ON {schema}.flyway_schema_history TO {ACCOUNT};'
                     f'\nALTER USER {ACCOUNT} ACCOUNT UNLOCK;')
            if version == '0':
                self.migrate(26, password)
            self.grant_trigger_sources()
            self.sql(f'GRANT SUPER ON *.* TO {ACCOUNT};')
            self.migrate(27, password)
        finally:
            # Defer Ctrl+C during cleanup; the recovery command covers abrupt host or engine loss.
            previous = {sig: signal.signal(sig, signal.SIG_IGN) for sig in (signal.SIGINT, signal.SIGTERM)}
            try:
                self.close_account()
            finally:
                for sig, handler in previous.items():
                    signal.signal(sig, handler)
        self.verify()

    def verify_course_references(self):
        for table in ('school_course', 'course_grade', 'school_publication'):
            if self.sql(f'SELECT COUNT(*) FROM `{table}` r LEFT JOIN curso c ON c.id=r.course_id '
                        'WHERE r.course_id IS NOT NULL AND c.id IS NULL;') != '0':
                raise RuntimeError(f'{table} contiene referencias huérfanas a cursos.')

    def verify(self):
        metrics = self.sql(f"""
            SELECT (SELECT COUNT(*) FROM flyway_schema_history WHERE version='27' AND success=1),
                   (SELECT COUNT(*) FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=DATABASE()
                        AND DEFINER='{USER}@%' AND TRIGGER_NAME LIKE 'course_history_%'),
                   (SELECT COUNT(*) FROM information_schema.REFERENTIAL_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=DATABASE()
                        AND CONSTRAINT_NAME IN ('fk_school_course_course','fk_course_grade_course',
                                                'fk_school_publication_course') AND DELETE_RULE='RESTRICT'),
                   (SELECT COUNT(*) FROM mysql.user WHERE user='{USER}' AND host='%' AND account_locked='Y'
                        AND Super_priv='N'),
                   (SELECT COUNT(*) FROM mysql.tables_priv WHERE Db=DATABASE() AND User='{USER}'
                        AND Table_name='flyway_schema_history'),
                   (SELECT COUNT(*) FROM mysql.db WHERE Db=DATABASE() AND User='{USER}'),
                   (SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()
                        AND TABLE_NAME='curso' AND COLUMN_NAME IN ('archived','history_verified_empty')),
                   (SELECT COUNT(*) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE()
                        AND TABLE_NAME='school_course' AND INDEX_NAME='idx_school_course_course' AND COLUMN_NAME='course_id');
        """)
        if metrics != '1\t12\t3\t1\t0\t0\t2\t1':
            raise RuntimeError('La verificación de V27, sus dependencias o la revocación falló. Mantén los servicios detenidos.')
        self.verify_course_references()
        print('Flyway V27, 12 disparadores, tres FK restrictivas y revocación verificados.', flush=True)


def interrupted(signum, _frame):
    raise KeyboardInterrupt(f'Señal {signum}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', required=True)
    parser.add_argument('--recover-account', action='store_true', help='Solo bloquea la cuenta y retira permisos temporales.')
    args = parser.parse_args()
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,40}', args.project) or args.project in PROTECTED:
        parser.error('Selecciona un nombre de proyecto local nuevo, como colegia-local.')
    signal.signal(signal.SIGTERM, interrupted)
    if os.name == 'nt':
        signal.signal(signal.SIGBREAK, interrupted)
    try:
        Installer(args.project).install(args.recover_account)
    except (RuntimeError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        print(f'Instalación interrumpida: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
