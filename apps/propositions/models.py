"""
Modèles de l'app propositions.

Définit les entités métier liées au cycle de vie d'une mission :
Proposition (offre d'un prestataire), Mission (travail lancé),
Évaluation (note 1-5), Paiement (escrow Mobile Money), Commission
(part de la plateforme retenue à la clôture) et Litige (désaccord
entre les deux parties, avec médiation du back-office).
"""

from django.conf import settings
from django.db import models

from .utils import random_filename, strip_exif
from .validators import EXTENSIONS_PIECE, valider_taille_piece


class Proposition(models.Model):
    """Offre soumise par un prestataire en réponse à une demande d'un client."""

    class Statut(models.TextChoices):
        """Statuts possibles du cycle de vie d'une proposition."""
        ENVOYEE = 'envoyee', 'Envoyée'
        ACCEPTEE = 'acceptee', 'Acceptée'
        REFUSEE = 'refusee', 'Refusée'

    demande = models.ForeignKey('demandes.Demande', on_delete=models.CASCADE, related_name='propositions')
    prestataire = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='propositions')
    prix = models.DecimalField(max_digits=12, decimal_places=0)
    delais_jours = models.PositiveIntegerField(verbose_name='Délais (jours)')
    message = models.TextField(blank=True)
    statut = models.CharField(max_length=20, choices=Statut.choices, default=Statut.ENVOYEE)
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Proposition'
        ordering = ['-date_creation']

    def __str__(self):
        """Représentation lisible de la proposition (prestataire → demande)."""
        return f"Proposition {self.prestataire.username} → {self.demande.titre}"


class Mission(models.Model):
    """Travail lancé sur une demande après l'acceptation d'une proposition."""

    class Statut(models.TextChoices):
        """Statuts du cycle de vie d'une mission (de l'en cours au litige)."""
        EN_COURS = 'en_cours', 'En cours'
        TERMINEE = 'terminee', 'Terminée'
        CLOTUREE = 'cloturee', 'Clôturée'
        LITIGE = 'litige', 'Litige'

    demande = models.OneToOneField('demandes.Demande', on_delete=models.CASCADE, related_name='mission')
    proposition = models.OneToOneField(Proposition, on_delete=models.SET_NULL, null=True, related_name='mission')
    client = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='missions_client')
    prestataire = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='missions_prestataire')
    statut = models.CharField(max_length=20, choices=Statut.choices, default=Statut.EN_COURS)
    date_debut = models.DateTimeField(null=True, blank=True)
    date_fin = models.DateTimeField(null=True, blank=True)
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Mission'
        ordering = ['-date_creation']

    def __str__(self):
        """Représentation lisible de la mission via le titre de la demande."""
        return f"Mission: {self.demande.titre}"


class Evaluation(models.Model):
    """Avis (note 1-5 et commentaire) laissé par une partie de la mission sur l'autre."""

    mission = models.ForeignKey(Mission, on_delete=models.CASCADE, related_name='evaluations')
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='evaluations_donnees')
    cible = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='evaluations_recues')
    note = models.PositiveSmallIntegerField()
    commentaire = models.TextField(blank=True)
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Évaluation'
        ordering = ['-date_creation']
        # Contrainte métier : la note doit toujours être comprise entre 1 et 5.
        constraints = [
            models.CheckConstraint(condition=models.Q(note__gte=1, note__lte=5), name='note_1_5'),
            models.UniqueConstraint(fields=['mission', 'auteur'], name='unique_eval_mission_auteur'),
        ]

    def __str__(self):
        """Représentation lisible : auteur → cible avec la note sur 5."""
        return f"{self.auteur.username} → {self.cible.username}: {self.note}/5"


class Paiement(models.Model):
    """Paiement d'une mission, collecté à l'avance (escrow Mobile Money).

    Le client paie le prix au lancement de la mission (escrow) : les fonds
    sont bloqués sur le compte plateforme, confirmés par le fournisseur de
    paiement (FedaPay, statut ``paye``) puis reversés au prestataire à la
    clôture (commission ``COMMISSION_POURCENT`` % retenue).
    """

    class Methode(models.TextChoices):
        """Opérateurs Mobile Money du Bénin + virement bancaire en repli."""
        MTN_MOMO = 'mtn_momo', 'MTN Mobile Money'
        MOOV = 'moov', 'Moov Money'
        CELTIS = 'celtis', 'Celtiis Cash'
        VIREMENT = 'virement', 'Virement bancaire'

    class Statut(models.TextChoices):
        """État de la collecte : initiée, en attente de confirmation, payée, échec."""
        EN_COURS = 'en_cours', 'En cours'
        EN_ATTENTE = 'en_attente', 'En attente'
        PAYE = 'paye', 'Payé'
        ECHEC = 'echec', 'Échec'

    mission = models.ForeignKey(Mission, on_delete=models.CASCADE, related_name='paiements')
    montant = models.DecimalField(max_digits=12, decimal_places=0)
    methode = models.CharField(max_length=20, choices=Methode.choices, default=Methode.MTN_MOMO)
    statut = models.CharField(max_length=20, choices=Statut.choices, default=Statut.EN_COURS)
    reference_txn = models.CharField(
        max_length=64, blank=True, null=True, unique=True,
        verbose_name='Référence transaction (FedaPay)')
    donnees_webhook = models.JSONField(default=dict, blank=True, verbose_name='Événement webhook reçu')
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Paiement'
        ordering = ['-date_creation']

    def __str__(self):
        """Représentation lisible : montant en FCFA et titre de la mission."""
        return f"Paiement {self.montant} FCFA — {self.mission.demande.titre}"


class Commission(models.Model):
    """Part de la plateforme (``COMMISSION_POURCENT`` % du prix) due sur une mission.

    Créée automatiquement quand une mission se termine : le montant est retenu
    sur le reversement FedaPay du prestataire (référence dans
    ``reference_payout``). Le flux manuel historique (déclaration du
    prestataire puis confirmation par l'administrateur) reste disponible
    jusqu'à la bascule complète vers le reversement automatique.
    """

    class Statut(models.TextChoices):
        """État de la commission : en attente de règlement ou réglée."""
        EN_ATTENTE = 'en_attente', 'En attente'
        PAYEE = 'payee', 'Payée'

    mission = models.OneToOneField(Mission, on_delete=models.CASCADE, related_name='commission')
    montant = models.DecimalField(max_digits=12, decimal_places=0)
    methode = models.CharField(max_length=20, choices=Paiement.Methode.choices, blank=True)
    statut = models.CharField(max_length=20, choices=Statut.choices, default=Statut.EN_ATTENTE)
    reference_payout = models.CharField(
        max_length=64, blank=True, verbose_name='Référence reversement (FedaPay)')
    date_limite = models.DateTimeField(verbose_name='Date limite de règlement')
    date_declaration = models.DateTimeField(null=True, blank=True, verbose_name='Date de déclaration de règlement')
    date_paiement = models.DateTimeField(null=True, blank=True, verbose_name='Date de confirmation de paiement')

    class Meta:
        verbose_name = 'Commission'
        ordering = ['date_limite']

    def __str__(self):
        """Représentation lisible : montant, statut et prestataire concerné."""
        return f"Commission {self.montant} FCFA ({self.get_statut_display()}) — {self.mission.prestataire.username}"

    @property
    def en_retard(self):
        """Indique si la commission est en attente ET passée à sa date limite."""
        from django.utils import timezone
        return self.statut == self.Statut.EN_ATTENTE and timezone.now() > self.date_limite


class Litige(models.Model):
    """Désaccord signalé sur une mission par le client ou le prestataire.

    Le litige est immédiatement visible du back-office (motif + pièce jointe
    éventuelle) qui peut ouvrir une médiation (invitation des deux parties
    à échanger dans la messagerie) puis le résoudre : la mission et sa
    demande passent alors en « clôturée » et une décision est notifiée.
    """

    class Statut(models.TextChoices):
        """État du litige : ouvert, en médiation ou clos."""
        OUVERT = 'ouvert', 'Ouvert'
        MEDIATION = 'mediation', 'Médiation'
        CLOS = 'clos', 'Clos'

    class EnFaveur(models.TextChoices):
        """Décision finale : fonds reversés au client, au prestataire ou partagés."""
        CLIENT = 'client', 'En faveur du client'
        PRESTATAIRE = 'prestataire', 'En faveur du prestataire'
        PARTAGE = 'partage', 'Partage entre les deux parties'

    mission = models.OneToOneField(Mission, on_delete=models.CASCADE, related_name='litige')
    signaleur = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='litiges_signales')
    motif = models.TextField(verbose_name='Motif du litige')
    piece_jointe = models.FileField(
        upload_to=random_filename,
        blank=True, null=True,
        verbose_name='Pièce jointe (preuve)',
        validators=[EXTENSIONS_PIECE, valider_taille_piece])
    statut = models.CharField(max_length=20, choices=Statut.choices, default=Statut.OUVERT)
    en_faveur = models.CharField(max_length=20, choices=EnFaveur.choices, blank=True)
    decision = models.TextField(blank=True, verbose_name='Décision de l’équipe')
    # Détail du règlement financier appliqué à la résolution (montants remboursés
    # au client, reversés au prestataire, commission retenue, échecs éventuels).
    reglement_details = models.JSONField(
        default=dict, blank=True, verbose_name='Règlement financier')
    date_creation = models.DateTimeField(auto_now_add=True)
    date_decision = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Litige'
        ordering = ['-date_creation']

    def __str__(self):
        """Représentation lisible : signaleur et titre de la mission."""
        return f"Litige {self.mission.demande.titre} ({self.get_statut_display()})"

    def save(self, *args, **kwargs):
        """Retire les métadonnées EXIF des images nouvellement téléversées."""
        if self.piece_jointe and not getattr(self.piece_jointe, '_committed', True):
            strip_exif(self.piece_jointe)
        super().save(*args, **kwargs)
