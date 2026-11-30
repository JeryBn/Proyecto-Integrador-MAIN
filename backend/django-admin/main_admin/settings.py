import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.environ['MAIN_DJANGO_SECRET_KEY']
DEBUG = False
ALLOWED_HOSTS = os.getenv('MAIN_DJANGO_HOSTS', '127.0.0.1,localhost').split(',')
INSTALLED_APPS = ['django.contrib.sessions', 'administration']
MIDDLEWARE = ['django.middleware.security.SecurityMiddleware',
              'django.contrib.sessions.middleware.SessionMiddleware',
              'django.middleware.common.CommonMiddleware', 'django.middleware.csrf.CsrfViewMiddleware',
              'django.middleware.clickjacking.XFrameOptionsMiddleware']
ROOT_URLCONF = 'main_admin.urls'
WSGI_APPLICATION = 'main_admin.wsgi.application'
DATABASES = {'default': {
    'ENGINE': 'django.db.backends.mysql', 'NAME': os.environ['MAIN_DB_NAME'],
    'USER': os.environ['MAIN_DB_USER'], 'PASSWORD': os.environ['MAIN_DB_PASSWORD'],
    'HOST': os.getenv('MAIN_DB_HOST', '127.0.0.1'), 'PORT': os.getenv('MAIN_DB_PORT', '3306'),
    'OPTIONS': {'charset': 'utf8mb4', 'init_command': "SET sql_mode='STRICT_TRANS_TABLES', time_zone='-05:00'"},
}}
LANGUAGE_CODE = 'es-pe'
TIME_ZONE = 'America/Lima'
# Contrato existente: fechaLimite es hora de Lima sin offset; no convertir dos veces.
USE_TZ = False
SESSION_COOKIE_NAME = 'MAIN_ADMIN_SESSION'
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_AGE = 1800
SESSION_COOKIE_SECURE = os.getenv('MAIN_HTTPS', 'false').lower() == 'true'
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
CSRF_USE_SESSIONS = True
CSRF_FAILURE_VIEW = 'administration.views.csrf_failure'
ADMIN_ASSISTANT_ENABLED = os.getenv('MAIN_ADMIN_ASSISTANT_ENABLED', 'false').lower() == 'true'
ADMIN_ASSISTANT_USERS = frozenset(
    user.strip() for user in os.getenv('MAIN_ADMIN_ASSISTANT_USERS', '').split(',') if user.strip()
)
ADMIN_ASSISTANT_MODEL = os.getenv('MAIN_OLLAMA_MODEL', 'qwen2.5:1.5b')
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Optional school SMTP; credentials remain in the local environment.
EMAIL_HOST = os.getenv('MAIN_SMTP_HOST', '')
EMAIL_PORT = int(os.getenv('MAIN_SMTP_PORT', '587'))
EMAIL_HOST_USER = os.getenv('MAIN_SMTP_USERNAME', '')
EMAIL_HOST_PASSWORD = os.getenv('MAIN_SMTP_PASSWORD', '')
EMAIL_USE_TLS = os.getenv('MAIN_SMTP_STARTTLS', 'true').lower() == 'true'
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = os.getenv('MAIN_ACCOUNTS_MAIL_FROM', '')

# The common web entry point is enabled explicitly by an isolated deployment.
WEB_ACCESS_ENABLED = os.getenv('COLEGIA_WEB_ACCESS_ENABLED', 'false').lower() == 'true'
if WEB_ACCESS_ENABLED:
    from urllib.parse import urlsplit
    from django.core.exceptions import ImproperlyConfigured

    WEB_ACCESS_ADMIN_ORIGIN = os.getenv('COLEGIA_WEB_ACCESS_ADMIN_ORIGIN', '')
    WEB_ACCESS_SCHOOL_ORIGIN = os.getenv('COLEGIA_WEB_ACCESS_SCHOOL_ORIGIN', '')
    WEB_ACCESS_SPRING = os.getenv('COLEGIA_WEB_ACCESS_SPRING', '')
    try:
        admin_origin = urlsplit(WEB_ACCESS_ADMIN_ORIGIN)
        school_origin = urlsplit(WEB_ACCESS_SCHOOL_ORIGIN)
        if (
            WEB_ACCESS_SPRING != 'http://springboot:8081'
            or admin_origin.scheme != ('https' if SESSION_COOKIE_SECURE else 'http')
            or admin_origin.scheme != school_origin.scheme
            or admin_origin.hostname not in ALLOWED_HOSTS
            or admin_origin.hostname != school_origin.hostname
            or admin_origin.port == school_origin.port
            or (admin_origin.scheme == 'http' and admin_origin.hostname != 'localhost')
            or any(
                origin.username or origin.password or origin.path or origin.query or origin.fragment
                or configured != origin.geturl() or origin.netloc != origin.netloc.lower()
                for origin, configured in (
                    (admin_origin, WEB_ACCESS_ADMIN_ORIGIN), (school_origin, WEB_ACCESS_SCHOOL_ORIGIN),
                )
            )
        ):
            raise ValueError
    except ValueError:
        raise ImproperlyConfigured('Los destinos del acceso web común no son válidos.') from None
