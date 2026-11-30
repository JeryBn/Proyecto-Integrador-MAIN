"""Administración académica sobre el esquema compartido propiedad de Flyway."""
import json
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo
from django.conf import settings
from django.db import connection, transaction, IntegrityError, OperationalError
from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods, require_GET
from .models import Activity, Course, SharedUser, Audit
from .views import admin_only, error, pagination


class ValidationError(ValueError):
    """Error de entrada apto para mostrarse sin exponer fallos internos."""


def record(request, action, subject):
    Audit.objects.create(id=str(uuid.uuid4()), actor=request.admin_actor, action=action,
                         subject=str(subject), occurred_at=datetime.now(ZoneInfo(settings.TIME_ZONE)).replace(tzinfo=None))


def body(request, allowed):
    if request.content_type != 'application/json' or len(request.body) > 32768:
        raise ValidationError('Se requiere un objeto JSON de tamaño válido.')
    try:
        value = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValidationError('JSON inválido. Revisa el contenido e inténtalo nuevamente.') from None
    if not isinstance(value, dict) or value.keys() - allowed:
        raise ValidationError('Objeto JSON con campos conocidos requerido.')
    return value


def positive(value):
    return type(value) is int and 1 <= value <= 9007199254740991


COURSE_MAX_VERSION = 2147483647
COURSE_DEPENDENCIES = (
    ('school_course', 'course_id', 'asignaciones a aulas o docentes'),
    ('matricula', 'curso_id', 'matrículas'),
    ('actividad', 'curso_id', 'actividades o entregas'),
    ('timetable', 'curso_id', 'horarios'),
    ('course_grade', 'course_id', 'calificaciones'),
    ('school_publication', 'course_id', 'comunicados, tareas o exámenes'),
)


def course_data(item, lifecycle=False):
    data = dict(id=item.id, name=item.nombre, teacherId=item.docente_id,
                teacher=item.docente.nombre, version=item.admin_version)
    if lifecycle:
        data['archived'] = item.archived
    return data


def course_dependencies(course_id):
    found = []
    with connection.cursor() as cursor:
        for table, column, name in COURSE_DEPENDENCIES:
            cursor.execute(f'SELECT 1 FROM {table} WHERE {column}=%s LIMIT 1', [course_id])
            if cursor.fetchone():
                found.append(name)
    return found


def change_course_lifecycle(request, course_id):
    deleting = request.method == 'DELETE'
    fields = {'expectedVersion'} if deleting else {'expectedVersion', 'archived'}
    value = body(request, fields)
    version = value.get('expectedVersion')
    if type(version) is not int or not 0 <= version <= COURSE_MAX_VERSION:
        raise ValidationError('Actualiza el curso antes de continuar.')
    archived = value.get('archived')
    if not deleting and type(archived) is not bool:
        raise ValidationError('Indica si el curso se archiva o se reactiva.')
    with transaction.atomic():
        item = Course.objects.select_for_update().filter(pk=course_id).first()
        if item is None:
            return error(404, 'NOT_FOUND')
        if item.admin_version != version:
            return error(409, 'CONFLICT', 'El curso cambió. Actualiza el catálogo.')
        if deleting:
            references = course_dependencies(course_id)
            if references:
                return error(409, 'COURSE_HAS_DEPENDENCIES', 'El curso tiene '+', '.join(references)+'.')
            if not item.history_verified_empty:
                return error(409, 'COURSE_HISTORY_NOT_EMPTY', 'El curso tiene historial académico o su ausencia no se puede verificar. Puedes archivarlo.')
            with connection.cursor() as cursor:
                cursor.execute('DELETE FROM curso WHERE id=%s AND admin_version=%s', [course_id, version])
                if cursor.rowcount != 1:
                    return error(409, 'CONFLICT', 'El curso cambió. Actualiza el catálogo.')
            record(request, 'COURSE_DELETED', course_id)
            return JsonResponse({'id': course_id})
        if item.archived != archived:
            if version == COURSE_MAX_VERSION or not Course.objects.filter(pk=course_id, admin_version=version).update(
                    archived=archived, admin_version=version+1):
                return error(409, 'CONFLICT', 'El curso cambió o agotó sus revisiones.')
            record(request, 'COURSE_ARCHIVED' if archived else 'COURSE_REACTIVATED', course_id)
            item.archived = archived
            item.admin_version += 1
        return JsonResponse(course_data(item, lifecycle=True))


@require_http_methods(['GET', 'POST', 'PUT', 'PATCH', 'DELETE'])
@admin_only
def courses(request, item_id=None):
    if request.method == 'GET':
        if item_id is not None:
            return error(405, 'METHOD_NOT_ALLOWED')
        page = pagination(request)
        if page is None:
            return error(400, 'VALIDATION_ERROR', 'Paginación inválida.')
        offset, limit = page
        query = request.GET.get('q', '').strip()
        if len(request.GET.getlist('q')) > 1 or len(query) > 100 or any(ord(c) < 32 for c in query):
            return error(400, 'VALIDATION_ERROR', 'Búsqueda de cursos inválida.')
        courses = Course.objects.select_related('docente').order_by('id')
        status = request.GET.get('status')
        if 'status' in request.GET:
            if len(request.GET.getlist('status')) != 1 or status not in ('ALL', 'ACTIVE', 'ARCHIVED'):
                return error(400, 'VALIDATION_ERROR', 'Selecciona cursos activos, archivados o todos.')
            if status != 'ALL':
                courses = courses.filter(archived=status == 'ARCHIVED')
        if query:
            match = Q(nombre__icontains=query)
            if query.isascii() and query.isdecimal() and positive(int(query)):
                match |= Q(pk=int(query))
            courses = courses.filter(match)
        return JsonResponse([course_data(c, lifecycle=status is not None) for c in courses[offset:offset+limit]], safe=False)
    if request.method in ('PATCH', 'DELETE'):
        if item_id is None:
            return error(405, 'METHOD_NOT_ALLOWED')
        try:
            return change_course_lifecycle(request, item_id)
        except ValidationError as exc:
            return error(400, 'VALIDATION_ERROR', str(exc))
        except UnicodeError:
            return error(400, 'VALIDATION_ERROR', 'El texto contiene caracteres no válidos.')
        except IntegrityError:
            return error(409, 'DATA_CONFLICT', 'El curso tiene referencias o cambió durante la operación. Actualiza el catálogo.')
        except OperationalError as exc:
            if exc.args and exc.args[0] in (1205, 1213):
                return error(409, 'CONFLICT', 'Otra operación está usando este curso. Actualiza y vuelve a intentar.')
            raise
    create = request.method == 'POST'
    if create != (item_id is None):
        return error(405, 'METHOD_NOT_ALLOWED')
    try:
        value = body(request, {'id', 'name', 'teacherUsername', 'expectedVersion'})
        cid = value.get('id')
        if not positive(cid) or (not create and cid != item_id):
            raise ValidationError('Identificador positivo y coincidente requerido.')
        name, teacher_name = value.get('name'), value.get('teacherUsername')
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
            raise ValidationError('Nombre de curso de 1 a 100 caracteres requerido.')
        if not isinstance(teacher_name, str) or not 1 <= len(teacher_name.strip()) <= 60:
            raise ValidationError('Usuario docente requerido.')
        version = value.get('expectedVersion')
        if (create and version is not None) or (not create and (type(version) is not int or version < 0)):
            raise ValidationError('Versión previa inválida. Actualiza antes de editar.')
        with transaction.atomic():
            teacher = SharedUser.objects.filter(username=teacher_name.strip(), enabled=True, role='DOCENTE').first()
            if not teacher or teacher.docente_id is None:
                raise ValidationError('El responsable debe ser una cuenta docente activa.')
            if create:
                if (Course.objects.select_for_update().filter(pk=cid).exists()
                        or Audit.objects.select_for_update().filter(action='COURSE_DELETED', subject=str(cid)).exists()):
                    return error(409, 'CONFLICT', 'El identificador ya está en uso o corresponde a un curso retirado.')
                item = Course.objects.create(id=cid, nombre=name.strip(), docente_id=teacher.docente_id,
                                             admin_version=0, history_verified_empty=True)
            else:
                item = Course.objects.select_for_update().filter(pk=cid).first()
                if item is None:
                    return error(404, 'NOT_FOUND')
                if item.admin_version != version:
                    return error(409, 'CONFLICT', 'El curso cambió. Actualiza antes de guardarlo.')
                if version == COURSE_MAX_VERSION:
                    return error(409, 'CONFLICT', 'El curso agotó sus revisiones.')
                if item.archived and item.docente_id != teacher.docente_id:
                    return error(409, 'COURSE_ARCHIVED', 'Reactiva el curso antes de asignar otro docente.')
                with connection.cursor() as cursor:
                    cursor.execute('SELECT COUNT(*) FROM timetable WHERE curso_id=%s', [cid])
                    if cursor.fetchone()[0] and item.docente_id != teacher.docente_id:
                        raise ValidationError('Retira o ajusta primero el horario antes de cambiar de docente.')
                # Comparación atómica adicional, incluso en motores sin SELECT FOR UPDATE.
                if not Course.objects.filter(pk=cid, admin_version=version).update(
                        nombre=name.strip(), docente_id=teacher.docente_id, admin_version=version+1):
                    return error(409, 'CONFLICT', 'El curso cambió. Actualiza antes de guardarlo.')
            record(request, 'COURSE_CREATED' if create else 'COURSE_UPDATED', cid)
            result = course_data(Course.objects.select_related('docente').get(pk=cid))
        return JsonResponse(result, status=201 if create else 200)
    except ValidationError as exc:
        return error(400, 'VALIDATION_ERROR', str(exc))
    except UnicodeError:
        return error(400, 'VALIDATION_ERROR', 'El texto contiene caracteres no válidos.')
    except IntegrityError:
        return error(409, 'DATA_CONFLICT', 'Conflicto de datos; no se guardaron cambios.')


@require_http_methods(['GET', 'PUT'])
@admin_only
def students(request, item_id):
    if request.method == 'GET':
        if not Course.objects.filter(pk=item_id).exists():
            return error(404, 'NOT_FOUND')
        page = pagination(request)
        if page is None:
            return error(400, 'VALIDATION_ERROR', 'Paginación inválida.')
        offset, limit = page
        with connection.cursor() as cursor:
            cursor.execute('SELECT u.username,a.id,a.nombre FROM alumno a JOIN matricula m ON m.alumno_id=a.id JOIN main_user u ON u.alumno_id=a.id WHERE m.curso_id=%s ORDER BY a.id LIMIT %s OFFSET %s', [item_id, limit, offset])
            return JsonResponse([dict(username=r[0], studentId=r[1], name=r[2]) for r in cursor.fetchall()], safe=False)
    try:
        value = body(request, {'username', 'enrolled'})
        username, enrolled = value.get('username'), value.get('enrolled')
        if not isinstance(username, str) or not 1 <= len(username.strip()) <= 60 or type(enrolled) is not bool:
            raise ValidationError('Usuario y decisión de matrícula explícita requeridos.')
        with transaction.atomic():
            course = Course.objects.select_for_update().filter(pk=item_id).first()
            if course is None:
                return error(404, 'NOT_FOUND')
            student = SharedUser.objects.filter(pk=username.strip(), role='ALUMNO').first()
            if not student or student.alumno_id is None or (enrolled and not student.enabled):
                raise ValidationError('La matrícula requiere una cuenta de estudiante activa.')
            with connection.cursor() as cursor:
                if enrolled:
                    cursor.execute('SELECT COUNT(*) FROM matricula WHERE curso_id=%s AND alumno_id=%s', [item_id, student.alumno_id])
                    changed = cursor.fetchone()[0] == 0
                    if changed:
                        if course.archived:
                            return error(409, 'COURSE_ARCHIVED', 'Reactiva el curso antes de matricular a otro estudiante.')
                        cursor.execute('INSERT INTO matricula(alumno_id,curso_id) VALUES(%s,%s)', [student.alumno_id, item_id])
                else:
                    cursor.execute('DELETE FROM matricula WHERE curso_id=%s AND alumno_id=%s', [item_id, student.alumno_id])
                    changed = cursor.rowcount > 0
            if changed:
                record(request, 'ENROLLMENT_GRANTED' if enrolled else 'ENROLLMENT_REVOKED', f'{item_id}:{student.username}')
        return JsonResponse({}, status=200)
    except ValidationError as exc:
        return error(400, 'VALIDATION_ERROR', str(exc))
    except UnicodeError:
        return error(400, 'VALIDATION_ERROR', 'El texto contiene caracteres no válidos.')
    except IntegrityError:
        return error(409, 'DATA_CONFLICT', 'Conflicto de datos; no se guardaron cambios.')


@require_GET
@admin_only
def audit(request):
    page = pagination(request)
    if page is None:
        return error(400, 'VALIDATION_ERROR', 'Paginación inválida.')
    offset, limit = page
    entries = list(Audit.objects.order_by('-occurred_at', '-id')[offset:offset+limit])
    activity_actions = {'ACTIVITY_CREATED', 'ACTIVITY_UPDATED'}
    activity_ids = {
        int(entry.subject) for entry in entries
        if entry.action in activity_actions and entry.subject.isascii()
        and entry.subject.isdecimal() and len(entry.subject) <= 16
    }
    titles = dict(Activity.objects.filter(pk__in=activity_ids).values_list('id', 'titulo'))
    return JsonResponse([
        dict(id=entry.id, actor=entry.actor, action=entry.action, subject=entry.subject,
             activityTitle=titles.get(int(entry.subject)) if entry.action in activity_actions
             and entry.subject.isascii() and entry.subject.isdecimal() and len(entry.subject) <= 16 else None,
             occurredAt=entry.occurred_at.isoformat(timespec='seconds'))
        for entry in entries
    ], safe=False)
