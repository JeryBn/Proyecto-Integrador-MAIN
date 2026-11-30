from django.conf import settings
from django.urls import path
from administration import views
from administration import academic
from administration import identity
from administration import scheduling, grades
from administration import moderation
from administration import retention
from administration import appeals
from administration import review_accounts
from administration import school
from administration import account_access
from administration.assistant import assistant

handler404 = 'administration.views.api_not_found'
handler500 = 'administration.views.api_server_error'

urlpatterns = [
    path('api/admin/v1/assistant', assistant),
    path('api/admin/access/requests', account_access.requests),
    path('api/admin/v1/users/<str:username>/contact', account_access.contact),
    path('api/admin/v1/users/<str:username>/invitation', account_access.invitation),
    path('diseno/<str:name>', views.design_asset),
    path('api/admin/school/catalog', school.catalog),
    path('api/admin/school/years', school.years),
    path('api/admin/school/active-period', school.active_period),
    path('api/admin/school/classrooms', school.classrooms),
    path('api/admin/school/classrooms/<str:item_id>', school.classrooms),
    path('api/admin/school/assignments', school.assignments),
    path('api/admin/school/enrollments', school.enrollments),
    path('api/admin/school/marks', school.marks),
    path('api/admin/school/attendance', school.attendance),
    path('api/admin/school/recovery', school.recovery),
    path('api/admin/school/overview', school.overview),
    path('api/admin/health', views.health),
    path('api/admin/reviewer/password', review_accounts.change_password),
    path('api/admin/v1/appeals', appeals.queue),
    path('api/admin/v1/appeals/<str:appeal_id>', appeals.detail),
    path('api/admin/v1/appeals/<str:appeal_id>/media', appeals.download),
    path('api/admin/v1/appeals/<str:appeal_id>/resolve', appeals.resolve),
    path('api/admin/v1/retention-holds', retention.holds),
    path('api/admin/v1/moderation/<str:kind>/<str:item_id>/retention-hold', retention.hold),
    path('moderation.html', moderation.page),
    path('moderation.js', moderation.page, {'name':'moderation.js'}),
    path('moderation.css', moderation.page, {'name':'moderation.css'}),
    path('api/admin/v1/moderation/<str:kind>', moderation.queue),
    path('api/admin/v1/moderation/messages/<str:item_id>/review', moderation.review, {'kind':'messages'}),
    path('api/admin/v1/moderation/statuses/<str:item_id>/review', moderation.review, {'kind':'statuses'}),
    path('api/admin/v1/moderation/messages/<str:item_id>/attachment', moderation.download, {'kind':'messages'}),
    path('api/admin/v1/moderation/statuses/<str:item_id>/media', moderation.download, {'kind':'statuses'}),
    path('api/admin/v1/timetable', scheduling.timetable),
    path('api/admin/v1/timetable/<str:slot_id>', scheduling.timetable),
    path('api/admin/v1/courses/<int:item_id>/grades', grades.save),
    path('api/admin/v1/users', identity.users),
    path('api/admin/v1/user-directory', identity.user_directory),
    path('api/admin/v1/users/<str:username>/reset-password', identity.change_account, {'action':'reset-password'}),
    path('api/admin/v1/users/<str:username>/enable', identity.change_account, {'action':'enable'}),
    path('api/admin/v1/users/<str:username>/disable', identity.change_account, {'action':'disable'}),
    path('api/admin/v1/users/<str:username>/archive', identity.change_account, {'action':'archive'}),
    path('api/admin/v1/users/<str:username>/restore', identity.change_account, {'action':'restore'}),
    path('api/admin/v1/guardians', identity.guardians),
    path('api/admin/v1/guardians/<str:guardian>/<int:student_id>', identity.guardians),
    path('api/admin/v1/contacts', identity.contacts),
    path('api/admin/v1/reports', identity.reports),
    path('api/admin/v1/courses', academic.courses),
    path('api/admin/v1/courses/<int:item_id>', academic.courses),
    path('api/admin/v1/courses/<int:item_id>/students', academic.students),
    path('api/admin/v1/audit', academic.audit),
    path('', views.page), path('admin.html', views.page), path('favicon.ico', views.favicon), path('favicon.svg', views.favicon), path('assets/<str:name>', views.asset),
    path('api/admin/csrf', views.csrf), path('api/admin/login', views.login),
    path('api/admin/logout', views.logout), path('api/admin/perfil', views.profile),
    path('api/admin/cursos', views.courses), path('api/admin/actividades', views.activities),
    path('api/admin/actividades/<int:item_id>', views.detail),
]

if settings.WEB_ACCESS_ENABLED:
    from administration import web_access

    urlpatterns += [
        path('api/acceso/csrf', web_access.csrf),
        path('api/acceso/login', web_access.login),
    ]
