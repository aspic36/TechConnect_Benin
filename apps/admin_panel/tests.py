from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Abonnement, Notification, User
from apps.demandes.models import Demande


class AdminPanelTests(TestCase):

    def setUp(self):
        self.staff = User.objects.create_user(
            username='staff', password='Passw0rd!',
            role=User.Role.CLIENT, is_staff=True)
        self.client_u = User.objects.create_user(
            username='client', password='Passw0rd!', role=User.Role.CLIENT)
        User.objects.create_user(
            username='presta', password='Passw0rd!', role=User.Role.PRESTATAIRE)

    def test_dashboard_reserve_au_staff(self):
        self.client.login(username='client', password='Passw0rd!')
        reponse = self.client.get(reverse('admin_panel:dashboard'))
        self.assertNotEqual(reponse.status_code, 200)

    def test_dashboard_accessible_au_staff(self):
        self.client.login(username='staff', password='Passw0rd!')
        reponse = self.client.get(reverse('admin_panel:dashboard'))
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse.context['total_clients'], 2)
        self.assertEqual(reponse.context['total_prestataires'], 1)

    def test_liste_prestataires(self):
        User.objects.create_user(
            username='presta2', password='Passw0rd!', role=User.Role.PRESTATAIRE)
        self.client.login(username='staff', password='Passw0rd!')
        reponse = self.client.get(reverse('admin_panel:prestataires'))
        self.assertEqual(len(reponse.context['prestataires']), 2)

    def test_verification_prestataire(self):
        non_verifie = User.objects.create_user(
            username='presta3', password='Passw0rd!', role=User.Role.PRESTATAIRE)
        self.client.login(username='staff', password='Passw0rd!')
        self.client.post(reverse('admin_panel:verifier', args=[non_verifie.pk]))
        non_verifie.refresh_from_db()
        self.assertTrue(non_verifie.is_verified)

    def test_prestataires_a_verifier_comptes(self):
        User.objects.create_user(
            username='presta4', password='Passw0rd!', role=User.Role.PRESTATAIRE)
        self.client.login(username='staff', password='Passw0rd!')
        reponse = self.client.get(reverse('admin_panel:dashboard'))
        self.assertEqual(reponse.context['prestataires_a_verifier'], 2)


class ModerationTests(TestCase):

    def setUp(self):
        self.staff = User.objects.create_user(
            username='staff', password='Passw0rd!', role=User.Role.CLIENT, is_staff=True)
        self.client_u = User.objects.create_user(
            username='client', password='Passw0rd!', role=User.Role.CLIENT)
        self.demande = Demande.objects.create(
            client=self.client_u, titre='À valider', description='x',
            statut=Demande.Statut.EN_ATTENTE)

    def test_moderation_reservee_au_staff(self):
        self.client.login(username='client', password='Passw0rd!')
        reponse = self.client.get(reverse('admin_panel:demandes'))
        self.assertNotEqual(reponse.status_code, 200)

    def test_liste_seulement_en_attente(self):
        Demande.objects.create(client=self.client_u, titre='Déjà en cours', description='x',
                               statut=Demande.Statut.EN_COURS)
        self.client.login(username='staff', password='Passw0rd!')
        reponse = self.client.get(reverse('admin_panel:demandes'))
        self.assertEqual(len(reponse.context['demandes']), 1)

    def test_valider_demande(self):
        self.client.login(username='staff', password='Passw0rd!')
        self.client.post(reverse('admin_panel:valider_demande', args=[self.demande.pk]))
        self.demande.refresh_from_db()
        self.assertEqual(self.demande.statut, Demande.Statut.EN_COURS)

    def test_supprimer_demande(self):
        self.client.login(username='staff', password='Passw0rd!')
        self.client.post(reverse('admin_panel:refuser_demande', args=[self.demande.pk]))
        self.assertFalse(Demande.objects.filter(pk=self.demande.pk).exists())


class CommissionBackOfficeTests(TestCase):

    def setUp(self):
        from apps.demandes.models import Categorie
        self.staff = User.objects.create_user(
            username='staff', password='Passw0rd!',
            role=User.Role.CLIENT, is_staff=True)
        self.client_u = User.objects.create_user(
            username='client', password='Passw0rd!', role=User.Role.CLIENT)
        self.presta = User.objects.create_user(
            username='presta', password='Passw0rd!', role=User.Role.PRESTATAIRE)
        categorie = Categorie.objects.create(nom='Web', slug='web')
        self.demande = Demande.objects.create(
            client=self.client_u, categorie=categorie, titre='Site',
            description='x', statut=Demande.Statut.EN_COURS)

    def _mission_terminee(self):
        from apps.propositions.models import Commission, Mission, Proposition
        proposition = Proposition.objects.create(
            demande=self.demande, prestataire=self.presta,
            prix=100000, delais_jours=10, statut=Proposition.Statut.ACCEPTEE)
        mission = Mission.objects.create(
            demande=self.demande, proposition=proposition,
            client=self.client_u, prestataire=self.presta,
            statut=Mission.Statut.TERMINEE)
        commission = Commission.objects.create(
            mission=mission, montant=10000, date_limite=timezone.now())
        return mission, commission

    def test_confirm_commission_marque_payee(self):
        mission, commission = self._mission_terminee()
        self.client.login(username='staff', password='Passw0rd!')
        self.client.post(reverse('admin_panel:confirmer_commission', args=[commission.pk]))
        commission.refresh_from_db()
        self.assertEqual(commission.statut, 'payee')

    def test_dashboard_compte_les_commissions_en_attente(self):
        mission, commission = self._mission_terminee()
        self.client.login(username='staff', password='Passw0rd!')
        reponse = self.client.get(reverse('admin_panel:dashboard'))
        self.assertEqual(reponse.context['commissions_en_attente'], 1)


class AbonnementBackOfficeTests(TestCase):

    def setUp(self):
        self.staff = User.objects.create_user(
            username='staff', password='Passw0rd!',
            role=User.Role.CLIENT, is_staff=True)
        self.client_u = User.objects.create_user(
            username='client', password='Passw0rd!', role=User.Role.CLIENT)
        self.presta = User.objects.create_user(
            username='presta', password='Passw0rd!', role=User.Role.PRESTATAIRE)
        self.abonnement = Abonnement.objects.create(
            prestataire=self.presta, plan=User.Plan.STANDARD, montant=2000,
            methode=Abonnement.Methode.MOBILE_MONEY)

    def test_liste_abonnements_reservee_au_staff(self):
        self.client.login(username='client', password='Passw0rd!')
        reponse = self.client.get(reverse('admin_panel:abonnements'))
        self.assertNotEqual(reponse.status_code, 200)

    def test_confirmer_abonnement_active_le_plan(self):
        self.client.login(username='staff', password='Passw0rd!')
        self.client.post(reverse('admin_panel:confirmer_abonnement', args=[self.abonnement.pk]))
        self.abonnement.refresh_from_db()
        self.presta.refresh_from_db()
        self.assertEqual(self.abonnement.statut, Abonnement.Statut.ACTIF)
        self.assertEqual(self.presta.plan, User.Plan.STANDARD)
        self.assertIsNotNone(self.presta.date_debut_plan)
        self.assertIsNotNone(self.abonnement.date_confirmation)
        self.assertLess(
            (self.presta.date_fin_plan - self.presta.date_debut_plan).days, 31)

    def test_refuser_abonnement_laisse_le_plan(self):
        self.client.login(username='staff', password='Passw0rd!')
        self.client.post(reverse('admin_panel:refuser_abonnement', args=[self.abonnement.pk]))
        self.abonnement.refresh_from_db()
        self.presta.refresh_from_db()
        self.assertEqual(self.abonnement.statut, Abonnement.Statut.REFUSE)
        self.assertEqual(self.presta.plan, User.Plan.GRATUIT)

    def test_dashboard_compte_les_abonnements_a_confirmer(self):
        self.client.login(username='staff', password='Passw0rd!')
        reponse = self.client.get(reverse('admin_panel:dashboard'))
        self.assertEqual(reponse.context['abonnements_a_confirmer'], 1)

    def test_confirmer_deux_fois_n_etend_pas_la_periode(self):
        self.client.login(username='staff', password='Passw0rd!')
        self.client.post(reverse('admin_panel:confirmer_abonnement', args=[self.abonnement.pk]))
        self.abonnement.refresh_from_db()
        date_fin = self.abonnement.date_fin
        self.client.post(reverse('admin_panel:confirmer_abonnement', args=[self.abonnement.pk]))
        self.abonnement.refresh_from_db()
        self.assertEqual(self.abonnement.date_fin, date_fin)

    def test_confirmer_abonnement_notifie_le_prestataire(self):
        self.client.login(username='staff', password='Passw0rd!')
        self.client.post(reverse('admin_panel:confirmer_abonnement', args=[self.abonnement.pk]))
        notification = Notification.objects.get(destinataire=self.presta)
        self.assertEqual(notification.type, 'abonnement')
        self.assertFalse(notification.est_lue)

    def test_refuser_abonnement_notifie_le_prestataire(self):
        self.client.login(username='staff', password='Passw0rd!')
        self.client.post(reverse('admin_panel:refuser_abonnement', args=[self.abonnement.pk]))
        notification = Notification.objects.get(destinataire=self.presta)
        self.assertEqual(notification.type, 'abonnement')

    def test_valider_demande_notifie_le_client(self):
        demande = Demande.objects.create(
            client=self.client_u, titre='À valider', description='x',
            statut=Demande.Statut.EN_ATTENTE)
        self.client.login(username='staff', password='Passw0rd!')
        self.client.post(reverse('admin_panel:valider_demande', args=[demande.pk]))
        notification = Notification.objects.get(destinataire=self.client_u)
        self.assertEqual(notification.type, 'demande')

    def test_valider_demande_alerte_les_prestataires_competents(self):
        from apps.demandes.models import Categorie
        categorie = Categorie.objects.create(nom='Web', slug='web')
        self.presta.competences.add(categorie)
        demande = Demande.objects.create(
            client=self.client_u, categorie=categorie, titre='À valider',
            description='x', statut=Demande.Statut.EN_ATTENTE)
        self.client.login(username='staff', password='Passw0rd!')
        self.client.post(reverse('admin_panel:valider_demande', args=[demande.pk]))
        self.assertTrue(Notification.objects.filter(
            destinataire=self.presta, type='demande').exists())

    def test_confirmer_commission_notifie_le_prestataire(self):
        from apps.demandes.models import Categorie
        from apps.propositions.models import Commission, Mission, Proposition
        categorie = Categorie.objects.create(nom='Web', slug='web')
        demande = Demande.objects.create(
            client=self.client_u, categorie=categorie, titre='Site',
            description='x', statut=Demande.Statut.EN_COURS)
        proposition = Proposition.objects.create(
            demande=demande, prestataire=self.presta,
            prix=100000, delais_jours=10, statut=Proposition.Statut.ACCEPTEE)
        mission = Mission.objects.create(
            demande=demande, proposition=proposition,
            client=self.client_u, prestataire=self.presta,
            statut=Mission.Statut.TERMINEE)
        commission = Commission.objects.create(
            mission=mission, montant=10000, date_limite=timezone.now())
        self.client.login(username='staff', password='Passw0rd!')
        self.client.post(reverse('admin_panel:confirmer_commission', args=[commission.pk]))
        notification = Notification.objects.get(destinataire=self.presta)
        self.assertEqual(notification.type, 'commission')


class ConfirmationPaiementTests(TestCase):
    """Confirmation back-office des paiements locaux (virement / repli)."""

    def setUp(self):
        from apps.demandes.models import Categorie
        from apps.propositions.models import Mission, Paiement, Proposition
        self.staff = User.objects.create_user(
            username='staff', password='Passw0rd!',
            role=User.Role.CLIENT, is_staff=True)
        self.client_u = User.objects.create_user(
            username='client', password='Passw0rd!', role=User.Role.CLIENT)
        self.presta = User.objects.create_user(
            username='presta', password='Passw0rd!', role=User.Role.PRESTATAIRE)
        categorie = Categorie.objects.create(nom='Web', slug='web')
        demande = Demande.objects.create(
            client=self.client_u, categorie=categorie, titre='Site',
            description='x', statut=Demande.Statut.EN_COURS)
        proposition = Proposition.objects.create(
            demande=demande, prestataire=self.presta,
            prix=100000, delais_jours=10, statut=Proposition.Statut.ACCEPTEE)
        mission = Mission.objects.create(
            demande=demande, proposition=proposition,
            client=self.client_u, prestataire=self.presta)
        self.paiement = Paiement.objects.create(
            mission=mission, montant=100000,
            methode=Paiement.Methode.VIREMENT,
            statut=Paiement.Statut.EN_ATTENTE)

    def test_confirmer_paiement_marque_paye_et_notifie(self):
        self.client.login(username='staff', password='Passw0rd!')
        self.client.post(reverse('admin_panel:confirmer_paiement', args=[self.paiement.pk]))
        self.paiement.refresh_from_db()
        self.assertEqual(self.paiement.statut, 'paye')
        notification = Notification.objects.get(destinataire=self.presta)
        self.assertEqual(notification.type, 'mission')

    def test_liste_paiements_compte_les_attentes(self):
        self.client.login(username='staff', password='Passw0rd!')
        reponse = self.client.get(reverse('admin_panel:paiements'))
        self.assertEqual(reponse.context['a_confirmer'], 1)
        self.assertEqual(len(reponse.context['paiements']), 1)

    def test_dashboard_compte_les_paiements_a_confirmer(self):
        self.client.login(username='staff', password='Passw0rd!')
        reponse = self.client.get(reverse('admin_panel:dashboard'))
        self.assertEqual(reponse.context['paiements_a_confirmer'], 1)


class LitigeBackOfficeTests(TestCase):
    """Médiation et résolution des litiges dans le back-office."""

    def setUp(self):
        from apps.demandes.models import Categorie
        from apps.propositions.models import Litige, Mission, Proposition
        self.staff = User.objects.create_user(
            username='staff', password='Passw0rd!',
            role=User.Role.CLIENT, is_staff=True)
        self.client_u = User.objects.create_user(
            username='client', password='Passw0rd!', role=User.Role.CLIENT)
        self.presta = User.objects.create_user(
            username='presta', password='Passw0rd!', role=User.Role.PRESTATAIRE)
        categorie = Categorie.objects.create(nom='Web', slug='web')
        demande = Demande.objects.create(
            client=self.client_u, categorie=categorie, titre='Site',
            description='x', statut=Demande.Statut.MISSION_ACTIVE)
        proposition = Proposition.objects.create(
            demande=demande, prestataire=self.presta,
            prix=100000, delais_jours=10, statut=Proposition.Statut.ACCEPTEE)
        self.mission = Mission.objects.create(
            demande=demande, proposition=proposition,
            client=self.client_u, prestataire=self.presta,
            statut=Mission.Statut.LITIGE)
        self.litige = Litige.objects.create(
            mission=self.mission, signaleur=self.client_u,
            motif='Travail non terminé')

    def test_liste_litiges_expose_le_motif(self):
        self.client.login(username='staff', password='Passw0rd!')
        reponse = self.client.get(reverse('admin_panel:litiges'))
        litige = reponse.context['litiges'][0].litige
        self.assertEqual(litige.motif, 'Travail non terminé')

    def test_passer_mediation_notifie_les_parties(self):
        self.client.login(username='staff', password='Passw0rd!')
        self.client.post(reverse('admin_panel:mediation', args=[self.litige.pk]))
        self.litige.refresh_from_db()
        self.assertEqual(self.litige.statut, 'mediation')
        for dest in (self.client_u, self.presta):
            self.assertTrue(Notification.objects.filter(
                destinataire=dest, type='litige').exists())

    def _payer_mission(self, montant=100000):
        from apps.propositions.models import Paiement
        return Paiement.objects.create(
            mission=self.mission, montant=montant,
            statut=Paiement.Statut.PAYE)

    def _resoudre(self, en_faveur, provider):
        from unittest.mock import patch
        with patch('apps.paiements.services.get_provider', return_value=provider):
            self.client.login(username='staff', password='Passw0rd!')
            self.client.post(
                reverse('admin_panel:resoudre_litige', args=[self.litige.pk]),
                {'en_faveur': en_faveur, 'decision': 'Décision test.'},
            )

    def test_resoudre_litige_client_rembourse_les_fonds(self):
        from apps.paiements.providers.base import ResultatReversement
        from apps.propositions.models import Commission
        self._payer_mission()

        class _Fake:
            appels = []

            def initier_reversement(self, **kwargs):
                self.appels.append(kwargs)
                return ResultatReversement('9', 'remb_client', 'pending')

            def envoyer_reversement(self, payout_id, telephone=None):
                return 'sent'

        self._resoudre('client', _Fake())
        self.litige.refresh_from_db()
        self.assertEqual(self.litige.reglement_details['statut'], 'rembourse_client')
        self.assertEqual(self.litige.reglement_details['rembourse_client'], 100000)
        self.assertFalse(Commission.objects.filter(mission=self.mission).exists())

    def test_resoudre_litige_prestataire_reverse_et_commissionne(self):
        from apps.paiements.providers.base import ResultatReversement
        from apps.propositions.models import Commission
        self._payer_mission()

        class _Fake:
            def initier_reversement(self, **kwargs):
                return ResultatReversement('10', 'pout_litige', 'pending')

            def envoyer_reversement(self, payout_id, telephone=None):
                return 'sent'

        self._resoudre('prestataire', _Fake())
        self.litige.refresh_from_db()
        commission = Commission.objects.get(mission=self.mission)
        self.assertEqual(commission.montant, 5000)
        self.assertEqual(commission.statut, Commission.Statut.PAYEE)
        self.assertEqual(self.litige.reglement_details['reverse_prestataire'], 95000)

    def test_resoudre_litige_partage_rembourse_et_reverse(self):
        from apps.paiements.providers.base import ResultatReversement
        from apps.propositions.models import Commission
        self._payer_mission()

        class _Fake:
            def initier_reversement(self, **kwargs):
                return ResultatReversement('11', 'pout_partage', 'pending')

            def envoyer_reversement(self, payout_id, telephone=None):
                return 'sent'

        self._resoudre('partage', _Fake())
        self.litige.refresh_from_db()
        commission = Commission.objects.get(mission=self.mission)
        self.assertEqual(commission.montant, 2500)
        self.assertEqual(self.litige.reglement_details['rembourse_client'], 50000)
        self.assertEqual(self.litige.reglement_details['reverse_prestataire'], 47500)

    def test_resoudre_litige_fonds_deja_reverses_ne_paie_pas(self):
        from apps.propositions.models import Commission
        Commission.objects.create(
            mission=self.mission, montant=5000, date_limite=timezone.now(),
            statut=Commission.Statut.PAYEE)

        class _Fake:
            def __init__(self):
                self.appels = 0

            def initier_reversement(self, **kwargs):
                self.appels += 1
                raise AssertionError('aucun payout attendu')

        fake = _Fake()
        self._resoudre('client', fake)
        self.litige.refresh_from_db()
        self.assertEqual(fake.appels, 0)
        self.assertEqual(self.litige.reglement_details['statut'], 'fonds_deja_reverses')

    def test_resoudre_litige_sans_fonds_ne_paie_pas(self):
        from apps.propositions.models import Commission

        class _Fake:
            def initier_reversement(self, **kwargs):
                raise AssertionError('aucun payout attendu')

        self._resoudre('client', _Fake())
        self.litige.refresh_from_db()
        self.assertEqual(self.litige.reglement_details['statut'], 'aucun_fonds')
        self.assertFalse(Commission.objects.filter(mission=self.mission).exists())

    def test_resoudre_litige_cloture_mission_demande_et_notifie(self):
        self.client.login(username='staff', password='Passw0rd!')
        self.client.post(
            reverse('admin_panel:resoudre_litige', args=[self.litige.pk]),
            {'en_faveur': 'client', 'decision': 'Remboursement du client.'},
        )
        self.litige.refresh_from_db()
        self.mission.refresh_from_db()
        self.mission.demande.refresh_from_db()
        self.assertEqual(self.litige.statut, 'clos')
        self.assertEqual(self.litige.en_faveur, 'client')
        self.assertEqual(self.mission.statut, 'cloturee')
        self.assertEqual(self.mission.demande.statut, 'cloturee')
        for dest in (self.client_u, self.presta):
            self.assertTrue(Notification.objects.filter(
                destinataire=dest, type='litige').exists())


class StatistiquesTests(TestCase):
    """Page de statistiques avancées du back-office."""

    def setUp(self):
        from apps.demandes.models import Categorie
        from apps.propositions.models import Commission, Mission, Proposition
        self.staff = User.objects.create_user(
            username='staff', password='Passw0rd!',
            role=User.Role.CLIENT, is_staff=True)
        self.client_u = User.objects.create_user(
            username='client', password='Passw0rd!', role=User.Role.CLIENT)
        self.presta = User.objects.create_user(
            username='presta', password='Passw0rd!', role=User.Role.PRESTATAIRE)
        self.categorie = Categorie.objects.create(nom='Web', slug='web')
        demande = Demande.objects.create(
            client=self.client_u, categorie=self.categorie, titre='Site',
            description='x', statut=Demande.Statut.CLOTUREE)
        proposition = Proposition.objects.create(
            demande=demande, prestataire=self.presta,
            prix=200000, delais_jours=10, statut=Proposition.Statut.ACCEPTEE)
        mission = Mission.objects.create(
            demande=demande, proposition=proposition,
            client=self.client_u, prestataire=self.presta,
            statut=Mission.Statut.TERMINEE)
        Commission.objects.create(
            mission=mission, montant=10000,
            statut=Commission.Statut.PAYEE, date_limite=timezone.now())

    def test_statistiques_reserve_au_staff(self):
        self.client.login(username='client', password='Passw0rd!')
        reponse = self.client.get(reverse('admin_panel:statistiques'))
        self.assertNotEqual(reponse.status_code, 200)

    def test_statistiques_revenus_categories_et_top_prestataires(self):
        self.client.login(username='staff', password='Passw0rd!')
        reponse = self.client.get(reverse('admin_panel:statistiques'))
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse.context['revenus_encaisses'], 10000)
        self.assertEqual(reponse.context['nb_missions_terminees'], 1)
        self.assertEqual(reponse.context['categories'][0].nb_missions, 1)
        self.assertEqual(len(reponse.context['top_prestataires']), 1)
        self.assertEqual(reponse.context['top_prestataires'][0]['ca'], 200000)
