"""Protection anti brute-force pour la connexion.

Compte les échecs dans le cache (partagé entre workers en production).
Le login est normalisé (casse + espaces) et la clé combine login + IP client
pour éviter qu'un tiers bloque un compte et qu'une variante de casse
contourne le blocage."""

import hashlib

from django.core.cache import cache

MAX_TENTATIVES_ECHOUEES = 5
DUREE_BLOCAGE_SECONDES = 60 * 15


def _normaliser(username):
    return (username or '').strip().lower()


def client_ip(request):
    """IP client réelle (derrière un proxy de confiance, sinon REMOTE_ADDR)."""
    real = request.META.get('HTTP_X_REAL_IP')
    if real:
        return real.strip()
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if forwarded:
        return forwarded.split(',')[-1].strip()
    return request.META.get('REMOTE_ADDR', '')


def _clef_bruteforce(username, ip=None):
    login = _normaliser(username)
    composante = f'{login}|{ip}' if ip else login
    digest = hashlib.sha256(composante.encode('utf-8')).hexdigest()
    return f'connexion_echoue:{digest}'


def tentative_autorisee(username, ip=None):
    """Renvoie True si le login peut encore tenter (compteur < seuil)."""
    return cache.get(_clef_bruteforce(username, ip), 0) < MAX_TENTATIVES_ECHOUEES


def reinitialiser_echecs(username, ip=None):
    """Supprime le compteur après une connexion réussie."""
    cache.delete(_clef_bruteforce(username, ip))


def enregistrer_echec(username, ip=None):
    """Incrémente le compteur ; expiration après la durée de blocage."""
    clef = _clef_bruteforce(username, ip)
    tentatives = cache.get(clef, 0) + 1
    cache.set(clef, tentatives, DUREE_BLOCAGE_SECONDES)
