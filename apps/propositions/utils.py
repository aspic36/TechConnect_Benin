"""
Utilitaires pour la gestion sécurisée des fichiers uploadés.

- ``random_filename`` : nom aléatoire pour éviter les URLs prédictibles.
- ``strip_exif`` : ré-encodage d'une image sans métadonnées EXIF (GPS, appareil).
"""

import os
import uuid
from io import BytesIO

from django.core.files.base import ContentFile
from PIL import Image

EXTENSIONS_IMAGE = ('.jpg', '.jpeg', '.png', '.gif', '.webp')


def random_filename(instance, filename):
    """Génère un nom de fichier aléatoire en conservant l'extension d'origine."""
    ext = os.path.splitext(filename)[1].lower()
    return f"{uuid.uuid4().hex}{ext}"


def strip_exif(piece):
    """Supprime les métadonnées EXIF d'une image uploadée (en place).

    Ne fait rien pour les PDF ni en cas d'échec de décodage : le fichier
    d'origine est alors conservé tel quel.
    """
    if not piece:
        return
    ext = os.path.splitext(piece.name)[1].lower()
    if ext not in EXTENSIONS_IMAGE:
        return
    try:
        piece.seek(0)
        image = Image.open(piece)
        image.load()
        pixels = list(image.getdata())
        propre = Image.new(image.mode, image.size)
        propre.putdata(pixels)
        buffer = BytesIO()
        propre.save(buffer, format=image.format or 'JPEG')
        piece.seek(0)
        piece.file = ContentFile(buffer.getvalue(), name=piece.name)
        piece.size = len(piece.file)
    except Exception:
        # Image illisible : on laisse le fichier original intact.
        try:
            piece.seek(0)
        except Exception:
            pass
