"""
Module d'URLs pour l'application accounts.

Definit les routes associees aux vues d'authentification, de gestion
de profil et de la page d'accueil.  Le namespace ``accounts`` est
declare via ``app_name``.
"""

from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views

app_name = 'accounts'

urlpatterns = [
    path('', views.accueil, name='accueil'),
    path('inscription/', views.inscription, name='inscription'),
    path('connexion/', views.connexion, name='connexion'),
    path('deconnexion/', views.deconnexion, name='deconnexion'),
    # Réinitialisation du mot de passe par e-mail (vues Django intégrées).
    path('mot-de-passe-oublie/', views.PasswordResetViewThrottled.as_view(
        template_name='accounts/password_reset_form.html',
        email_template_name='accounts/password_reset_email.html',
        subject_template_name='accounts/password_reset_subject.txt',
        success_url=reverse_lazy('accounts:password_reset_done'),
    ), name='password_reset'),
    path('mot-de-passe-oublie/envoye/', auth_views.PasswordResetDoneView.as_view(
        template_name='accounts/password_reset_done.html',
    ), name='password_reset_done'),
    path('reinitialiser/<uidb64>/<token>/', views.PasswordResetConfirmViewSecure.as_view(
        template_name='accounts/password_reset_confirm.html',
        success_url=reverse_lazy('accounts:password_reset_complete'),
    ), name='password_reset_confirm'),
    path('reinitialiser/termine/', auth_views.PasswordResetCompleteView.as_view(
        template_name='accounts/password_reset_complete.html',
    ), name='password_reset_complete'),
    path('profil/', views.profil, name='profil'),
    path('profil/modifier/', views.modifier_profil, name='modifier_profil'),
    path('profil/portfolio/', views.gestion_portfolio, name='portfolio'),
    path('profil/portfolio/<int:pk>/supprimer/', views.supprimer_projet, name='supprimer_projet'),
    path('prestataires/<int:pk>/', views.profil_prestataire, name='profil_prestataire'),
    path('abonnement/', views.abonnement, name='abonnement'),
    path('notifications/', views.mes_notifications, name='notifications'),
    path('notifications/marquer-lues/', views.marquer_lues, name='marquer_lues'),
    path('cgu/', views.cgu, name='cgu'),
]
