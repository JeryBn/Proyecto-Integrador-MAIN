import json
import os
import re
from getpass import GetPassWarning, getpass
import warnings

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from administration.academic import ValidationError
from administration.identity import password
from administration.models import SharedUser
from administration.moderation import now
from administration.retention import event


class Command(BaseCommand):
    help = 'Crea el primer ADMIN con una clave inicial privada; nunca sobrescribe una cuenta existente.'

    def add_arguments(self, parser):
        parser.add_argument('--username', required=True)
        parser.add_argument('--name')
        parser.add_argument('--prompt', action='store_true', help='Solicita la clave inicial sin eco.')

    def handle(self, *args, **options):
        username = options['username'].strip()
        display_name = options['name'].strip() if options['name'] is not None else None
        if not re.fullmatch(r'[a-z][a-z0-9_.-]{2,59}', username):
            raise CommandError('Identidad administrativa inválida.')
        if display_name is not None and not 1 <= len(display_name) <= 100:
            raise CommandError('Nombre administrativo inválido.')

        user = SharedUser.objects.filter(pk=username).first()
        created = False
        if user is None:
            if username in {'alumno', 'otro', 'vacio'}:
                raise CommandError('Este usuario está reservado para la demostración escolar.')
            if display_name is None:
                raise CommandError('Indica --name al crear una cuenta nueva.')
            secret = private_password('MAIN_ADMIN_INITIAL_PASSWORD', options['prompt'])
            try:
                hashed = password(secret)
            except ValidationError as exc:
                raise CommandError(str(exc)) from None
            # get_or_create resuelve altas concurrentes por la clave primaria.
            with transaction.atomic():
                user, created = SharedUser.objects.get_or_create(username=username, defaults={
                    'display_name': display_name,
                    'role': 'ADMIN',
                    'password_hash': hashed,
                    'enabled': True,
                    'password_change_required': True,
                    'notifications': False,
                    'status_audience': 'PRIVATE',
                })
                if created:
                    event('ADMIN_PROVISIONED', username, now(), actor='admin-provisioner')

        if (user.username != username or user.role != 'ADMIN'
                or (display_name is not None and user.display_name != display_name)):
            raise CommandError('La identidad ya existe con otro nombre o rol; no se modifica.')

        self.stdout.write(json.dumps({
            'username': username,
            'role': 'ADMIN',
            'created': created,
            'mustChangePassword': user.password_change_required,
            'enabled': user.enabled,
        }))


def private_password(env_name, prompt):
    if not prompt:
        value = os.environ.get(env_name)
        if not value:
            raise CommandError(f'Configura {env_name} por un canal privado o utiliza --prompt.')
        return value
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', GetPassWarning)
            first = getpass('Contraseña temporal: ')
            second = getpass('Repite la contraseña temporal: ')
    except (GetPassWarning, EOFError, KeyboardInterrupt):
        raise CommandError('Se necesita una terminal interactiva con entrada sin eco.') from None
    if first != second:
        raise CommandError('Las contraseñas no coinciden.')
    return first
