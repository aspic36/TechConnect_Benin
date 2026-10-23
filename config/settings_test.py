"""Réglages dédiés aux tests automatisés et à la CI.

Réutilise la configuration réelle mais neutralise les protections propres à la
production (redirection HTTPS, HSTS) et les envois d'e-mails.
"""

from .settings import *  # noqa: F401,F403

DEBUG = True
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
