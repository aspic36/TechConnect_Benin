"""Réglages dédiés aux tests automatisés et à la CI.

Réutilise la configuration réelle mais neutralise les protections propres à la
production (redirection HTTPS, HSTS) et les envois d'e-mails.
"""

from .settings import *  # noqa: F401,F403
from .settings import STORAGES

DEBUG = True
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

# Pas de manifeste collectstatic en CI : sert les fichiers statiques bruts.
STORAGES['staticfiles']['BACKEND'] = (
    'django.contrib.staticfiles.storage.StaticFilesStorage')

# Cache mémoire isolé pour les tests.
CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
