import hashlib
"""
Module de vues pour l'application accounts.

Gere l'ensemble des flux utilisateur : page d'accueil, inscription,
connexion (avec protection brute-force), deconnexion, consultation et
edition du profil.  Chaque vue redirige automatiquement vers l'espace
approprie selon le role de l'utilisateur (client ou prestataire).
"""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import PasswordResetConfirmView, PasswordResetView
from django.contrib.sessions.models import Session
from django.contrib.auth import update_session_auth_hash
from django.core.cache import cache
from django.views.decorators.http import require_POST
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .emails import envoyer_email
from .forms import ConnexionForm, DemandeAbonnementForm, InscriptionForm, ProfilForm, ProjetForm
from .models import Abonnement, Notification, Projet, User
from .notifications import notifier_staff
from .security import (
    client_ip, enregistrer_echec, reinitialiser_echecs, tentative_autorisee,
)


def accueil(request):
    """Page d'accueil du site.

    - Utilisateur connecte : redirection vers son tableau de bord role.
    - Utilisateur anonyme : affichage de la landing page.
    """
    if request.user.is_authenticated:
        return redirect(accueil_selon_role(request.user))
    return render(request, 'accounts/accueil.html')


def accueil_selon_role(user):
    """Renvoie le nom de la vue d'accueil adapte au role de ``user``.

    - ``None``            -> page de connexion
    - role ``prestataire``-> catalogue public des demandes
    - role ``client``     -> liste de ses propres demandes
    """
    if user is None:
        return 'accounts:connexion'
    if user.role == 'prestataire':
        return 'demandes:catalogue'
    return 'demandes:mes_demandes'


def cgu(request):
    """Page statique « Conditions générales d'utilisation » de la plateforme."""
    return render(request, 'accounts/cgu.html')


def inscription(request):
    """Inscription d'un nouveau compte utilisateur.

    GET  : affiche le formulaire vierge.
    POST : valide et cree l'utilisateur, puis le connecte automatiquement
           et redirige vers son espace.
    """
    if request.user.is_authenticated:
        return redirect(accueil_selon_role(request.user))
    if request.method == 'POST':
        form = InscriptionForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            # Un nouveau prestataire déclenche une alerte staff (à vérifier).
            if user.role == User.Role.PRESTATAIRE:
                notifier_staff(
                    f'Nouveau prestataire à vérifier : {user.username}',
                    Notification.Type.SYSTEME,
                    reverse('admin_panel:prestataires'),
                )
            # E-mail de bienvenue (si une adresse a été renseignée).
            if user.email:
                envoyer_email(
                    [user],
                    'Bienvenue sur TechConnect Bénin ⚡',
                    f'Bienvenue <strong>{user.username}</strong> ! Ton compte '
                    f'{"prestataire" if user.role == User.Role.PRESTATAIRE else "client"} '
                    'a été créé avec succès sur la plateforme de mise en relation '
                    'des services informatiques au Bénin.',
                    bouton='Démarrer',
                    lien=request.build_absolute_uri(reverse(accueil_selon_role(user))),
                )
            messages.success(request, f'Bienvenue {user.username} !')
            return redirect(accueil_selon_role(user))
    else:
        form = InscriptionForm()
    return render(request, 'accounts/inscription.html', {'form': form})


def connexion(request):
    """Authentification de l'utilisateur avec protection brute-force.

    Avant toute validation du formulaire, verifie que le login n'a pas
    depasse le nombre maximal de tentatives echouees autorisees (cf.
    ``security.tentative_autorisee``).  En cas de succes le compteur
    est reinitialise ; en cas d'echec il est incremente.
    """
    if request.user.is_authenticated:
        return redirect(accueil_selon_role(request.user))
    if request.method == 'POST':
        login_saisi = request.POST.get('username', '')
        ip = client_ip(request)
        # --- Contre-mesure brute-force : blocage si trop d'echecs ---
        if not tentative_autorisee(login_saisi, ip):
            messages.error(request, 'Trop de tentatives échouées. Réessaie dans 15 minutes.')
            form = ConnexionForm()
        else:
            form = ConnexionForm(request, data=request.POST)
            if form.is_valid():
                user = form.get_user()
                login(request, user)
                # Reinitialisation du compteur d'echecs apres succes
                reinitialiser_echecs(login_saisi, ip)
                messages.success(request, f'Content de te revoir {user.username} !')
                return redirect(accueil_selon_role(user))
            # Enregistrement de l'echec dans le cache (login connu uniquement)
            if User.objects.filter(username__iexact=(login_saisi or '').strip()).exists():
                enregistrer_echec(login_saisi, ip)
    else:
        form = ConnexionForm()
    return render(request, 'accounts/connexion.html', {'form': form})


@login_required
@require_POST
def deconnexion(request):
    """Deconnexion de l'utilisateur et redirection vers la page de connexion."""
    logout(request)
    messages.info(request, 'Tu es bien déconnecté.')
    return redirect('accounts:connexion')


@login_required
def profil(request):
    """Affiche la page de profil de l'utilisateur connecte."""
    return render(request, 'accounts/profil.html')


@login_required
def modifier_profil(request):
    """Edition du profil de l'utilisateur connecte.

    GET  : formulaire pre-rempli avec les donnees courantes.
    POST : validation et enregistrement (y compris l'avatar).
    """
    if request.method == 'POST':
        # request.FILES gere le telechargement d'avatar
        form = ProfilForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Profil mis à jour.')
            return redirect('accounts:profil')
    else:
        form = ProfilForm(instance=request.user)
    return render(request, 'accounts/modifier_profil.html', {'form': form})


@login_required
def gestion_portfolio(request):
    """Gestion du portfolio du prestataire : liste des projets + ajout.

    Chaque projet (titre, description, image, lien) renforce le profil
    public du prestataire et sa crédibilité auprès des clients.
    """
    if request.user.role != User.Role.PRESTATAIRE:
        messages.error(request, 'Seul un prestataire peut gérer un portfolio.')
        return redirect('demandes:catalogue')
    if request.method == 'POST':
        form = ProjetForm(request.POST, request.FILES)
        if form.is_valid():
            projet = form.save(commit=False)
            projet.prestataire = request.user
            projet.save()
            messages.success(request, 'Projet ajouté à ton portfolio !')
            return redirect('accounts:portfolio')
    else:
        form = ProjetForm()
    return render(request, 'accounts/portfolio.html', {
        'form': form,
        'projets': request.user.portfolio.all(),
    })


@login_required
@require_POST
def supprimer_projet(request, pk):
    """Supprime un projet du portfolio du prestataire connecté."""
    projet = get_object_or_404(Projet, pk=pk, prestataire=request.user)
    projet.delete()
    messages.success(request, 'Projet retiré de ton portfolio.')
    return redirect('accounts:portfolio')


def profil_prestataire(request, pk):
    """Page publique du profil d'un prestataire (note, vérification, portfolio)."""
    from apps.propositions.models import Mission

    prestataire = get_object_or_404(User, pk=pk, role=User.Role.PRESTATAIRE)
    return render(request, 'accounts/profil_prestataire.html', {
        'prestataire': prestataire,
        'projets': prestataire.portfolio.all(),
        'nb_missions': prestataire.missions_prestataire.filter(
            statut__in=[Mission.Statut.TERMINEE, Mission.Statut.CLOTUREE]
        ).count(),
    })


@login_required
def abonnement(request):
    """Page d'abonnement du prestataire : plan en cours, quota et demande d'upgrade.

    Le prestataire choisit un plan payant (Standard/Pro) et un moyen de paiement :
    la demande est créée en « en attente », confirmée ensuite par un admin (back-office).
    """
    if request.user.role != User.Role.PRESTATAIRE:
        messages.error(request, 'Seul un prestataire peut souscrire un abonnement.')
        return redirect('demandes:mes_demandes')
    autorise, utilisees, quota = request.user.peut_proposer()
    en_attente = request.user.abonnements.filter(
        statut=Abonnement.Statut.EN_ATTENTE
    ).first()
    if request.method == 'POST':
        form = DemandeAbonnementForm(request.POST)
        if en_attente:
            messages.warning(request, 'Une demande d’abonnement est déjà en attente de confirmation.')
            return redirect('accounts:abonnement')
        if form.is_valid():
            demande = form.save(commit=False)
            demande.prestataire = request.user
            demande.montant = {
                User.Plan.STANDARD: settings.PLAN_STANDARD_PRIX,
                User.Plan.PRO: settings.PLAN_PRO_PRIX,
            }[demande.plan]
            demande.save()
            notifier_staff(
                f'Nouvelle demande d’abonnement {demande.get_plan_display()} '
                f'({demande.montant} FCFA) — {request.user.username}',
                Notification.Type.ABONNEMENT,
                reverse('admin_panel:abonnements'),
            )
            messages.info(
                request,
                f'Demande d’abonnement {demande.get_plan_display()} ({demande.montant} FCFA) '
                'enregistrée. Un administrateur va la confirmer.',
            )
            return redirect('accounts:abonnement')
    else:
        form = DemandeAbonnementForm()
    return render(request, 'accounts/abonnement.html', {
        'form': form,
        'autorise': autorise,
        'utilisees': utilisees,
        'quota': quota,
        'en_attente': en_attente,
        'plan_actuel': request.user.plan_effectif(),
        'prochaine_recharge': request.user.prochaine_recharge(),
        'plan_gratuit_propositions': settings.PLAN_GRAUIT_PROPOSITIONS,
        'plan_standard_prix': settings.PLAN_STANDARD_PRIX,
        'plan_standard_propositions': settings.PLAN_STANDARD_PROPOSITIONS,
        'plan_pro_prix': settings.PLAN_PRO_PRIX,
    })


@login_required
def mes_notifications(request):
    """Affiche les notifications de l'utilisateur connecté (non lues d'abord)."""
    notifications = request.user.notifications.all()
    return render(request, 'accounts/notifications.html', {'notifications': notifications})


@login_required
@require_POST
def marquer_lues(request):
    """Marque toutes les notifications de l'utilisateur comme lues."""
    request.user.notifications.filter(est_lue=False).update(est_lue=True)
    return redirect('accounts:notifications')


class PasswordResetViewThrottled(PasswordResetView):
    """Reset mot de passe avec limitation de débit (par email + IP), réponse inchangée."""

    def form_valid(self, form):
        email = (form.cleaned_data.get('email') or '').strip().lower()
        ip = client_ip(self.request)
        clef_email = 'pwd_reset_email:' + hashlib.sha256(email.encode('utf-8')).hexdigest()
        clef_ip = 'pwd_reset_ip:' + hashlib.sha256((ip or '').encode('utf-8')).hexdigest()
        n_email = cache.get(clef_email, 0)
        n_ip = cache.get(clef_ip, 0)
        if n_email >= 5 or n_ip >= 10:
            return redirect(self.get_success_url())
        cache.set(clef_email, n_email + 1, 900)
        cache.set(clef_ip, n_ip + 1, 900)
        return super().form_valid(form)


def _revoquer_sessions_utilisateur(user, sauf_cle=None):
    """Supprime toutes les sessions actives d'un utilisateur (sauf `sauf_cle`)."""
    for session in Session.objects.all():
        if sauf_cle and session.session_key == sauf_cle:
            continue
        try:
            data = session.get_decoded()
        except Exception:
            continue
        if data.get('_auth_user_id') == str(user.pk):
            session.delete()


class PasswordResetConfirmViewSecure(PasswordResetConfirmView):
    """Reset confirmé + révocation des sessions existantes de l'utilisateur."""

    def form_valid(self, form):
        response = super().form_valid(form)
        user = form.user
        _revoquer_sessions_utilisateur(user, sauf_cle=self.request.session.session_key)
        update_session_auth_hash(self.request, user)
        return response
