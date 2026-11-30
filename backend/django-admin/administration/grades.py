import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo
from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from .models import Course
from .views import admin_only, error
from .academic import ValidationError, body, positive, record
from .identity import mutation, text

MAX_VERSION = 9007199254740991


def timestamp(value):
    # java.sql.Timestamp.toString conserva al menos un decimal.
    return value.strftime('%Y-%m-%d %H:%M:%S') + '.' + (f'{value.microsecond:06d}'.rstrip('0') or '0')


def grade_response(row):
    gid, assessment, score, maximum, recorded_at, version = row
    return JsonResponse(dict(id=gid, assessment=assessment, score=float(score), maximum=float(maximum),
                             recordedAt=timestamp(recorded_at), version=version))


def conflict():
    return error(409, 'CONFLICT', 'La nota cambió. Actualiza antes de guardarla.')


@require_http_methods(['GET', 'PUT'])
@admin_only
@mutation
def save(request, item_id):
    if request.method == 'GET':
        student = request.GET.get('studentId', '')
        if not student.isascii() or not student.isdecimal() or len(student) > 16 or not positive(int(student)):
            raise ValidationError('Estudiante positivo requerido.')
        assessment = text(request.GET.get('assessment'), 120)
        with connection.cursor() as cursor:
            cursor.execute('SELECT g.id,g.assessment,g.score,g.maximum,g.recorded_at,g.version '
                           'FROM course_grade g JOIN matricula m ON m.curso_id=g.course_id AND m.alumno_id=g.student_id '
                           'WHERE g.course_id=%s AND g.student_id=%s AND g.assessment=%s',
                           [item_id, int(student), assessment])
            row = cursor.fetchone()
        return grade_response(row) if row else error(404, 'NOT_FOUND')
    value = body(request, {'studentId','assessment','score','maximum','expectedVersion','expectedRecordedAt'})
    if not positive(value.get('studentId')):
        raise ValidationError('Estudiante positivo requerido.')
    assessment = text(value.get('assessment'),120)
    numbers = []
    for key in ('score','maximum'):
        raw = value.get(key)
        if type(raw) not in (int,float):
            raise ValidationError('Nota y escala numéricas requeridas.')
        try:
            number = Decimal(str(raw))
            if not number.is_finite() or number != number.quantize(Decimal('.01')):
                raise ValidationError('Máximo dos decimales.')
            numbers.append(number)
        except InvalidOperation:
            raise ValidationError('Nota o escala inválida.')
    score,maximum = numbers
    if not 0 < maximum <= 1000 or not 0 <= score <= maximum:
        raise ValidationError('Nota entre cero y la escala máxima, hasta 1000.')
    if not Course.objects.select_for_update().filter(pk=item_id).first():
        return error(404,'NOT_FOUND')
    with connection.cursor() as cursor:
        cursor.execute('SELECT COUNT(*) FROM matricula WHERE curso_id=%s AND alumno_id=%s', [item_id,value['studentId']])
        if not cursor.fetchone()[0]:
            return error(404,'NOT_FOUND')
        lock = '' if connection.vendor == 'sqlite' else ' FOR UPDATE'
        cursor.execute('SELECT id FROM course_grade WHERE course_id=%s AND student_id=%s AND assessment=%s'+lock,
                       [item_id,value['studentId'],assessment])
        previous = cursor.fetchone()
        if previous:
            cursor.execute('SELECT id FROM school_mark WHERE id=%s'+lock, [previous[0]])
            if cursor.fetchone():
                return error(409,'CONFLICT','Edita esta evaluación en Seguimiento escolar → Notas para conservar el periodo y el gráfico.')
        expected = value.get('expectedVersion')
        if expected is None:
            return error(409, 'VERSION_REQUIRED', 'Actualiza la aplicación o recarga el portal antes de editar notas.')
        if type(expected) is not int or not -1 <= expected <= MAX_VERSION:
            raise ValidationError('Indica una revisión entera válida.')
        if (previous is None) != (expected == -1) or expected == MAX_VERSION:
            return conflict()
        gid = previous[0] if previous else str(uuid.uuid4())
        now = datetime.now(ZoneInfo(settings.TIME_ZONE)).replace(tzinfo=None)
        if previous:
            cursor.execute('UPDATE course_grade SET score=%s,maximum=%s,recorded_by=%s,recorded_at=%s,version=version+1 '
                           'WHERE id=%s AND version=%s', [score,maximum,request.admin_actor,now,gid,expected])
            if cursor.rowcount != 1:
                return conflict()
        else:
            cursor.execute('INSERT INTO course_grade(id,course_id,student_id,assessment,score,maximum,recorded_by,recorded_at,version) '
                           'VALUES(%s,%s,%s,%s,%s,%s,%s,%s,0)',
                           [gid,item_id,value['studentId'],assessment,score,maximum,request.admin_actor,now])
        # Recuperar la precisión realmente persistida, no la del reloj Python.
        cursor.execute('SELECT id,assessment,score,maximum,recorded_at,version FROM course_grade WHERE id=%s'+lock,[gid])
        saved = cursor.fetchone()
    record(request,'GRADE_UPDATED' if previous else 'GRADE_CREATED',gid)
    return grade_response(saved)
