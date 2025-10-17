# verify_backend/settings.py
import os
from pathlib import Path
from datetime import timedelta

import dj_database_url
import environ
from corsheaders.defaults import default_headers, default_methods

# -------------------------
# Environment (.env)
# -------------------------
env = environ.Env(
    DEBUG=(bool, True),
)

BASE_DIR = Path(__file__).resolve().parent.parent
# If there is a .env file in project root, load it
env_file = BASE_DIR / '.env'
if env_file.exists():
    env.read_env(str(env_file))

# -------------------------
# Basic secrets
# -------------------------
SECRET_KEY = env('DJANGO_SECRET_KEY', default='changeme')
DEBUG = env.bool('DJANGO_DEBUG', True)

# Hosts
ALLOWED_HOSTS = env.list('DJANGO_ALLOWED_HOSTS', default=['*'])

# -------------------------
# Installed apps & middleware
# -------------------------
INSTALLED_APPS = [
    # django
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # third-party
    'rest_framework',
    'rest_framework.authtoken',
    'corsheaders',
    'cloudinary',
    'cloudinary_storage',

    # local
    'core',
]

MIDDLEWARE = [
    # corsheaders middleware MUST be before CommonMiddleware
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'verify_backend.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],  # add templates paths if needed
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'verify_backend.wsgi.application'

# -------------------------
# Database
# -------------------------
DATABASES = {
    'default': dj_database_url.config(
        default=env('DATABASE_URL', default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")
    )
}

# -------------------------
# Auth / User
# -------------------------
AUTH_USER_MODEL = 'core.User'
AUTH_PASSWORD_VALIDATORS = []

# -------------------------
# Internationalization & Timezone
# -------------------------
LANGUAGE_CODE = 'en-us'
TIME_ZONE = env('DJANGO_TIME_ZONE', default='UTC')
USE_I18N = True
USE_TZ = True

# -------------------------
# Static files
# -------------------------
STATIC_URL = '/static/'
STATIC_ROOT = env('STATIC_ROOT', default=str(BASE_DIR / 'staticfiles'))

# -------------------------
# Media & file storage
# -------------------------
MEDIA_URL = env('MEDIA_URL', default='/media/')
MEDIA_ROOT = Path(env('MEDIA_ROOT', default=str(BASE_DIR / 'media')))

# Default file storage: filesystem in DEBUG, cloudinary (or env override) otherwise
DEFAULT_FILE_STORAGE = env('DEFAULT_FILE_STORAGE', default='')
if not DEFAULT_FILE_STORAGE:
    DEFAULT_FILE_STORAGE = 'django.core.files.storage.FileSystemStorage' if DEBUG else 'cloudinary_storage.storage.MediaCloudinaryStorage'

# Cloudinary config (used only if you set DEFAULT_FILE_STORAGE to cloudinary_storage)
CLOUDINARY = {
    'cloud_name': env('CLOUDINARY_CLOUD_NAME', default=None),
    'api_key': env('CLOUDINARY_API_KEY', default=None),
    'api_secret': env('CLOUDINARY_API_SECRET', default=None),
}

# -------------------------
# REST Framework + JWT
# -------------------------
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': env.int('DRF_PAGE_SIZE', default=12),
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(days=env.int('JWT_ACCESS_DAYS', default=7)),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=env.int('JWT_REFRESH_DAYS', default=30)),
    'ROTATE_REFRESH_TOKENS': False,
    'BLACKLIST_AFTER_ROTATION': False,
}

# -------------------------
# CORS & CSRF
# -------------------------
if DEBUG:
    # Allow all origins in development only (convenience). DO NOT use this in production.
    CORS_ALLOW_ALL_ORIGINS = True
    CORS_ALLOW_CREDENTIALS = True
else:
    CORS_ALLOW_ALL_ORIGINS = False
    CORS_ALLOW_CREDENTIALS = env.bool('CORS_ALLOW_CREDENTIALS', default=True)
    cors_origins = env('CORS_ALLOWED_ORIGINS', default='')
    if cors_origins:
        CORS_ALLOWED_ORIGINS = [u.strip() for u in cors_origins.split(',') if u.strip()]

# Ensure Authorization and Content-Type are allowed in preflight responses
CORS_ALLOW_HEADERS = list(default_headers) + [
    "authorization",
    "Authorization",
    "content-type",
    "Content-Type",
    "x-requested-with",
]
# You may want the frontend to be able to read some headers
CORS_EXPOSE_HEADERS = ["Authorization"]

# allow common methods (explicit)
CORS_ALLOW_METHODS = list(default_methods)
CORS_PREFLIGHT_MAX_AGE = env.int('CORS_PREFLIGHT_MAX_AGE', default=86400)

# CSRF trusted origins (comma-separated env)
csrf_origins = env('CSRF_TRUSTED_ORIGINS', default='')
if csrf_origins:
    CSRF_TRUSTED_ORIGINS = [u.strip() for u in csrf_origins.split(',') if u.strip()]
else:
    CSRF_TRUSTED_ORIGINS = []

# -------------------------
# Email configuration
# -------------------------
# Default behaviour:
# - DEBUG=True -> console backend (safe during development)
# - DEBUG=False -> use SMTP backend only if env sets EMAIL_BACKEND to smtp
#
# To send real mail in development set:
#   EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
# and provide EMAIL_HOST, EMAIL_PORT, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD, and TLS/SSL flags.
DEFAULT_EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
EMAIL_BACKEND = env('EMAIL_BACKEND', default=(DEFAULT_EMAIL_BACKEND if DEBUG else 'django.core.mail.backends.smtp.EmailBackend'))

# SMTP settings (used only if EMAIL_BACKEND is the smtp backend)
EMAIL_HOST = env('EMAIL_HOST', default='smtp.gmail.com')
EMAIL_PORT = env.int('EMAIL_PORT', default=587)  # default to STARTTLS port
EMAIL_HOST_USER = env('EMAIL_HOST_USER', default='')
EMAIL_HOST_PASSWORD = env('EMAIL_HOST_PASSWORD', default='')
EMAIL_USE_TLS = env.bool('EMAIL_USE_TLS', default=True)   # True for STARTTLS on port 587
EMAIL_USE_SSL = env.bool('EMAIL_USE_SSL', default=False)  # True for SSL on port 465 (mutually exclusive with TLS)

# Fallbacks and admin emails
DEFAULT_FROM_EMAIL = env('DEFAULT_FROM_EMAIL', default=(EMAIL_HOST_USER or 'noreply@example.com'))
MANAGEMENT_EMAIL = env('MANAGEMENT_EMAIL', default='admin@example.com')

# -------------------------
# Security & defaults
# -------------------------
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# -------------------------
# Logging
# -------------------------
LOG_LEVEL = env('DJANGO_LOG_LEVEL', default='INFO')

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'console': {'class': 'logging.StreamHandler'},
    },
    'root': {
        'handlers': ['console'],
        'level': LOG_LEVEL,
    },
}
