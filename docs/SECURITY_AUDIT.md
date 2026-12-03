# Audit de sécurité — TechConnect Bénin

Date : 3 décembre 2026. Périmètre : code Django (`config/`, `apps/`), templates, configuration Nginx/gunicorn/Docker, dépendances, historique Git et environnement local. Méthode : revue statique croisée, vérification des fichiers et ports en local, preuves de concept sans altérer les données de production. Aucune valeur secrète n'est reproduite ci-dessous.

## Synthèse

| Criticité | Nombre |
|---|---|
| Critique | 2 |
| Élevé | 5 |
| Moyen | 8 |
| Faible | 5 |

La suite de tests passe (161 tests, `config.settings_test`) : les failles ci-dessous ne sont pas couvertes par les tests existants.

## Critique

### C1. Django 5.2.18 non corrigé — 7 CVE publiées le 2 décembre 2026

`requirements.txt:3` (`Django==5.2.18`), version installée confirmée à 5.2.18. Les notes de version 5.2.20 corrigent sept problèmes de sécurité, notamment **CVE-2026-132092** (injection SQL dans les lookups `range` et `in`, CVSS 3.1 = 9.8), **CVE-2026-124827** (écriture de fichier côté serveur via GeoDjango), **CVE-2026-115868** (XSS dans `truncatechars_html`) et **CVE-2026-125673** (empoisonnement de cache).

Atténuations vérifiées : pas de GeoDjango, pas de `truncatechars_html`, usages de `__in` sur des listes statiques. L'upload de fichiers reste une voie d'entrée pour la CVE portant sur les multiparts.

Correctif : passer à `Django==5.2.20`, relancer les tests, vider les caches éventuellement empoisonnés, redémarrer gunicorn. Source : notes de version officielles 5.2.19/5.2.20 et registre CVE.

### C2. Pièces jointes de litiges servies sans authentification

`deploy/techconnect_nginx.conf:23-28` (`location /media/` avec `alias`, `expires 7d`, `Cache-Control: public`), `apps/propositions/models.py:201-204` (`FileField(upload_to='litiges/')`), `templates/admin_panel/litiges.html:33`, `templates/propositions/detail_mission.html:112`. Django ne sert pas les médias avec `DEBUG=False` (`config/urls.py:42-43`) : Nginx est le seul point de service, sans session ni contrôle « parties + staff ».

Les noms de fichiers sont conservés sauf collision. Toute personne connaissant ou devinant `/media/litiges/<nom>.pdf` lit une preuve financière confidentielle, même sans compte, et le proxy peut la mettre en cache publiquement. Avatars et portfolio sont exposés de la même façon.

Correctif : retirer `location /media/`, servir les pièces via une vue `@login_required` qui vérifie l'appartenance à la mission puis `FileResponse` avec `Content-Disposition: attachment` ; à défaut, URLs signées à courte durée et noms aléatoires.

## Élevé

### E1. Demandes non modérées lisibles et proposables

`apps/propositions/views.py:33,39` : `get_object_or_404(Demande, pk=pk)` sans filtre de statut, puis `EN_ATTENTE` accepté explicitement. Or `detail_demande` (`apps/demandes/views.py:183-191`) et le catalogue (`apps/demandes/views.py:65-67`) réservent ces demandes au client et à l'équipe. Un prestataire peut énumérer les identifiants, lire titre et description via `templates/propositions/soumettre.html:5-6` et poster une proposition avant modération.

Correctif : `get_object_or_404(Demande, pk=pk, statut=Demande.Statut.EN_COURS)` et appliquer le même contrôle que la vue de détail.

### E2. Anti brute-force contournable et utilisable pour verrouiller un compte

`apps/accounts/security.py:20` : la clé de cache est `f'connexion_echoue:{username}'` sans normalisation ; `config/settings.py` ne définit pas `CACHES` donc `LocMemCache` est propre à chaque processus, alors que `deploy/techconnect.service:14` lance **3 workers** gunicorn.

Preuve en local : 5 échecs pour `victime` → compte bloqué (`tentative_autorisee` = `False`) ; `Victime`, `VICTIME`, `victime ` et ` Victime` → tous autorisés (`True`). MySQL compare les login de façon insensible à la casse et ignore les espaces : la contre-mesure est donc contournable. Inversement, cinq POST avec le login d'un tiers suffisent à le bloquer 15 minutes.

Correctif : normaliser `strip().lower()`, clé composée de l'IP et du login, cache partagé (Redis/DB), délai progressif, et `limit_req` Nginx sur `/connexion/`.

### E3. Identifiants de démo codés en dur dans un dépôt public

`apps/accounts/management/commands/seed_demo.py:37,51-53,412-415`, `README.md:97` : un mot de passe unique en clair pour les cinq comptes de démo, dont un prestataire Pro actif. Si `seed_demo` est exécuté sur l'instance exposée, n'importe qui se connecte avec ces droits.

Correctif : mot de passe aléatoire ou issu d'une variable secrète, désactiver la commande en production, forcer le changement à la première connexion.

### E4. MySQL, Adminer et Nginx écoutent sur toutes les interfaces

`docker-compose.yml:11-12` (`3307:3306`), `:16-21` (`8081:8080`, image `adminer` sans version), `deploy/techconnect_nginx.conf:15` (`listen 8083;`). Vérification : `ss -ltn` montre `0.0.0.0:3307`, `0.0.0.0:8081`, `0.0.0.0:8083`, conteneurs `techconnect_db` et `techconnect_adminer` actifs. Adminer est une interface d'administration sans contrôle d'accès réseau propre.

Correctif : lier à `127.0.0.1` (`127.0.0.1:3307:3306`, `127.0.0.1:8081:8080`, `listen 127.0.0.1:8083;`), épingler les images, désactiver Adminer en production, vérifier le firewall.

### E5. Secrets et sauvegardes lisibles par les autres utilisateurs locaux

`stat` : `.env`, `IDENTIFIANTS.md` et les deux dumps dans `backups/` sont en mode **664**. `scripts/backup_db.sh:21-23` crée les dumps avec l'umask hérité.

Ces fichiers contiennent (sans les reproduire) la clé secrète Django, les mots de passe MySQL root/applicatif, SMTP et FedaPay. Un autre compte local peut lire la clé Django et forger des cookies de session signés, ou lire les hash de mots de passe dans les dumps. Le fait que ces fichiers soient hors Git ne protège pas contre les autres UID de la machine.

Correctif : `chmod 600` sur ces fichiers, `umask 077` dans le script de backup puis `chmod 600 "$FICHIER"`, rotation des secrets déjà exposés localement.

## Moyen

- **M1. Redirection ouverte** — `apps/demandes/views.py:161-164` : `destination.startswith('/')` accepte `//site-pirate.example`, interprété comme une URL absolue par le navigateur. Liens exposés dans `templates/demandes/detail_demande.html:35` et `templates/demandes/catalogue.html:67`. Utiliser `url_has_allowed_host_and_scheme`.
- **M2. Actions à effet de bord par GET** — `apps/accounts/views.py:185-191` (suppression de projet, sans `@require_POST`, simple `confirm()`), `:271-275` (`marquer_lues`), `apps/demandes/views.py:143-164` (favoris). Une image tierce peut déclencher l'action avec les cookies de la victime.
- **M3. `X-Forwarded-Proto` accepté sans proxy de confiance** — `deploy/techconnect_nginx.conf:9-12` (`default $http_x_forwarded_proto;`). La map recopie la valeur du client vers Django qui la fait信任 via `SECURE_PROXY_SSL_HEADER` (`config/settings.py:76,242`) : un appel direct à `:8083` avec `X-Forwarded-Proto: https` désactive la redirection HTTPS.
- **M4. Dérive de la configuration déployée** — `/etc/nginx/sites-available/techconnect:12-19` envoie `X-Forwarded-Proto $scheme` et n'a pas de `location /media/`, contrairement au dépôt. Avec `DEBUG=False`, cela crée une boucle HTTPS via ngrok ; un futur `setup_nginx.sh` activerait en plus le problème C2. Comparer et recopier la configuration versionnée.
- **M5. Reset de mot de passe sans limitation de débit** — `config/urls.py:22-27`, `apps/accounts/emails.py:19-47` (`fail_silently=True`). Des POST répétés inondent la boîte SMTP et épuisent le quota.
- **M6. Sessions actives non révoquées après reset** — `config/urls.py:31-37` utilise `PasswordResetConfirmView` sans surcharge de `form_valid` ni signal : un cookie volé reste valable après réinitialisation.
- **M7. Évaluations multiples** — `apps/propositions/views.py:248-275`, `apps/propositions/models.py:71-87` : aucune contrainte `(mission, auteur)` ; un client peut poster plusieurs notes et manipuler la moyenne publique du prestataire.
- **M8. CI et dépendances non verrouillées** — `.github/workflows/ci.yml` sans bloc `permissions:`, actions `@v4/@v5` non épinglées, code de PR exécuté avec `GITHUB_TOKEN` ; `requirements.txt` ne fixe que Django, `docker-compose.yml` utilise `mysql:8.0` et `adminer` sans digest.

## Faible

- **F1.** `apps/paiements/views.py:38-45` journalise la valeur brute de `X-FEDAPAY-SIGNATURE` ; ne conserver que l'exception.
- **F2.** `apps/paiements/providers/fedapay.py:178-188` : `float(horodatage)` et `corps.decode()` non protégés → 500 sur signature mal formée ; capturer `ValueError`, `UnicodeDecodeError`, `JSONDecodeError` et répondre 400.
- **F3.** Aucune Content-Security-Policy ; le script inline de `templates/base.html:136-153` doit d'abord être externalisé.
- **F4.** `AGENTS.md:53` publie une adresse SMTP personnelle et `:86` l'hôte ngrok public : remplacer par une adresse de service et limiter `server_name`.
- **F5.** `apps/accounts/tests.py:155-188` ne teste que la forme minuscule du login et ne vérifie pas réellement la remise à zéro du compteur (1 échec < seuil 5).

## Points solides vérifiés

- Webhook FedaPay : HMAC via `compare_digest`, secret vide = rejet, tolérance 5 min, journal `EvenementWebhook` unique et traitement atomique, pas de contournement de signature trouvé.
- Contrôles d'appartenance effectifs sur demandes, missions, messagerie, litiges et back-office (`@staff_member_required`) ; actions sensibles POST-only avec `select_for_update`.
- Aucun SQL brut, `mark_safe`, `|safe` ou `autoescape off` ; aucun secret à haute entropie dans les 44 commits ; `.env`, `backups/`, `media/` et `IDENTIFIANTS.md` ignorés par Git.
- Idempotence financière (commission et reversement) et validateurs d'extension/taille sur les uploads.
- `DEBUG=False` par défaut avec refus de la clé de développement, HSTS, cookies sécurisés, `nosniff`, `Referrer-Policy`.

## Ordre de correction recommandé

1. **C1** : Django 5.2.20 immédiatement (CVE critique publiée il y a un jour), tests + vidage des caches.
2. **C2** : retirer le `/media/` public ou le limiter aux avatars avec contrôle d'accès pour les litiges.
3. **E5 + E4** : `chmod 600`, `umask 077`, rotation des secrets, binding loopback de MySQL/Adminer/Nginx.
4. **E2 + E1 + M1/M2** : normalisation et cache partagé, filtre de statut dans `soumettre_proposition`, `url_has_allowed_host_and_scheme`, POST + CSRF.
5. **M8 + M5/M6/M7** : CI verrouillée, dépendances épinglées, limitation du reset, révocation des sessions, unicité des évaluations.
