import json

import bcrypt
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from administration.account_access import revoke_tokens
from administration.academic import ValidationError
from administration.identity import password
from administration.models import SharedUser
from administration.moderation import now
from administration.retention import event
from .provision_admin import private_password


class Command(BaseCommand):
    help = 'Reemplaza explícitamente la contraseña de un ADMIN existente. Conserva su estado y rol.'

    def add_arguments(self, parser):
        parser.add_argument('--username', required=True)
        parser.add_argument('--confirm', required=True, help='Repite el usuario ADMIN objetivo.')
        parser.add_argument('--prompt', action='store_true', help='Solicita la clave temporal sin eco.')

    def handle(self, *args, **options):
        username = options['username']
        if not 1 <= len(username) <= 60 or username != options['confirm']:
            raise CommandError('Confirma el usuario ADMIN exactamente.')
        secret = private_password('MAIN_ADMIN_RECOVERY_PASSWORD', options['prompt'])
        try:
            hashed = password(secret)
        except ValidationError as exc:
            raise CommandError(str(exc)) from None

        with transaction.atomic():
            user = SharedUser.objects.select_for_update().filter(pk=username, role='ADMIN').first()
            if user is None or user.username != username:
                raise CommandError('La identidad indicada no corresponde a un ADMIN existente.')
            try:
                matches = bcrypt.checkpw(secret.encode(), user.password_hash.encode())
            except ValueError:
                matches = False
            if matches:
                raise CommandError('La contraseña temporal debe ser distinta de la vigente.')
            user.password_hash = hashed
            user.password_change_required = True
            user.save(update_fields=['password_hash', 'password_change_required'])
            revoke_tokens(user.username)
            event('ADMIN_PASSWORD_RECOVERED', user.username, now(), actor='admin-recovery-command')

        self.stdout.write(json.dumps({'username': user.username, 'role': user.role,
                                     'enabled': user.enabled, 'mustChangePassword': True}))
