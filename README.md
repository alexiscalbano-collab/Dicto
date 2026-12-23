# 🎙️ Dicto

**Vos devis à la voix, à vos prix.**

Dicto permet à tout professionnel qui fait des devis de le créer en moins d'une minute : il décrit la prestation à l'oral, et l'IA génère un devis complet en s'appuyant sur **ses propres documents** (tarifs, catalogue, anciens devis, CGV).

Artisans du bâtiment, cabinets d'expertise comptable, avocats, notaires et juristes, consultants, formateurs… : le métier choisi à la première connexion adapte les exemples, les consignes données à l'IA et les mentions imprimées sur les devis et factures (voir « Métiers »).

## Fonctionnalités

- 🎤 Dictée vocale et transcription automatique
- 📂 Envoi de ses documents (PDF même scannés, Excel, Word, CSV, photos) et lecture automatique du texte
- 📄 Devis généré à partir de ses propres prix (RAG), TVA par ligne, puis facture, acompte ou avoir en un clic, au format Factur-X (facture électronique)
- 🗣️ Interface en 6 langues (français, anglais, espagnol, allemand, italien, portugais), au choix en haut de la page de connexion et de l'accueil
- 🌍 Devis, factures et e-mails bilingues pour un client étranger : français + anglais, espagnol, allemand, italien ou portugais
- ✍️ Le client accepte le devis en ligne, sans compte ; relances automatiques des devis et des factures
- 👥 Plusieurs personnes par entreprise (le patron invite ses employés)
- 🧰 Adapté au métier, choisi à la première connexion : bâtiment, comptabilité, juridique et notariat, ou toute autre activité
- 🚀 Démarrage guidé, avec des documents d'exemple pour essayer tout de suite
- 💡 Suggestion des postes oubliés, à partir des anciens devis
- 🏷️ Prix fournisseurs : meilleur prix d'achat et promos en cours, dans ses tarifs fournisseurs et sur internet
- 💬 Assistant qui répond aux questions sur ses documents
- 🔐 Adresse e-mail confirmée par un code à l'inscription, connexion avec Google ou Microsoft, double authentification (appli ou e-mail), gestion des appareils connectés
- 🛡️ Données isolées par entreprise, chiffrées, jamais utilisées pour entraîner une IA
- 🧑‍💼 Administration de la plateforme et formules d'abonnement (Découverte, Solo, Pro, Équipe, Entreprise)

## Stack

| Couche | Technologies |
|---|---|
| Front | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| API | FastAPI, SQLAlchemy 2, Pydantic |
| Base de données | SQLite (dev) → PostgreSQL |
| Recherche (RAG) | Embeddings locaux model2vec + recherche par mots-clés |
| IA | Rédaction : Ollama en local, Mistral ou Groq en ligne ; dictée : whisper.cpp en local, Mistral (Voxtral) ou Groq ; embeddings : model2vec, toujours en local |
| Sécurité | Argon2, JWT en cookie httpOnly, TOTP / code e-mail, Fernet |

## Structure

```
dicto/
├── .github/workflows/ci.yml  # tests, lint et build à chaque push
├── backend/                  # API FastAPI
│   ├── app/
│   │   ├── routers/          # les routes HTTP seulement (validation, appels aux services) : auth, sso, compte,
│   │   │                     # entreprise, documents, devis (dictée et rédaction), mes_devis, acceptation,
│   │   │                     # factures, prix, equipe, demarrage, assistant, admin. Un routeur n'en importe jamais un autre
│   │   ├── services/         # la logique : devis_enregistres, factures (+ facturx), entreprise, connexion,
│   │   │                     # acceptation, documents, administration, dictée, rédaction du devis, PDF, e-mail,
│   │   │                     # extraction et OCR, découpage, embeddings, RAG, LLM, prix fournisseurs, relances…
│   │   ├── metiers.py, formules.py  # réglages par métier ; formules d'abonnement et leurs limites
│   │   ├── models.py, schemas.py, security.py, migrations.py
│   │   └── main.py
│   ├── migrations/           # migrations Alembic de la base
│   ├── requirements.in       # dépendances directes ; requirements.txt = versions figées
│   ├── scripts/              # modèle whisper, compte de démonstration
│   └── tests/
├── frontend/                 # Application Next.js
│   ├── app/                  # pages : métier (1re connexion), accueil, dictée, devis, factures, documents,
│   │                         # assistant, mon entreprise, équipe, sécurité, administration, acceptation
│   │                         # client, connexion, inscription, invitation, pages légales, hors ligne
│   ├── components/
│   └── lib/                  # client de l'API (lib/api/, un fichier par domaine), calculs des devis
├── deploiement/              # Caddyfile et scripts du serveur
├── docs/                     # Manuel d'utilisation (Word)
├── maquettes/index.html      # les 17 écrans réunis dans un seul fichier, à ouvrir dans le navigateur
├── db/init.sql               # Extensions PostgreSQL (pgvector)
├── docker-compose.yml        # PostgreSQL pour le développement
└── docker-compose.prod.yml   # production
```

## Maquettes et manuel

- **`maquettes/index.html`** : les 17 écrans de l'application dans un seul fichier, à ouvrir dans un navigateur
  (aucune installation). Rangés par parcours : inscription et démarrage (confirmation de l'adresse, choix du
  métier, Bien démarrer), devis (accueil, dictée, devis, prix fournisseurs, documents, assistant), client et
  facturation (acceptation en ligne, facture Factur-X), entreprise et équipe, sécurité, administration. Les liens
  et boutons d'un écran mènent à l'écran visé.
- **`docs/Manuel-utilisation-Dicto.docx`** : le manuel pour les utilisateurs (14 parties, version 1.2), de la
  création du compte à la facturation, avec un tableau de résolution des problèmes.

## Lancer en local

Prérequis : Python 3.12+, Node.js 20+, et pour la dictée whisper.cpp + ffmpeg (voir « Dictée »).

```bash
# 1. Configuration
cp .env.example .env
# Remplir JWT_SECRET (openssl rand -hex 32) et DATA_ENCRYPTION_KEY (commande dans .env.example)

# 2. API (terminal 1)
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt                 # API + outils de test, versions figées
uvicorn app.main:app --reload --reload-dir app --port 8001     # doc : http://localhost:8001/docs

# 3. Front (terminal 2)
cd frontend
cp .env.example .env.local
npm install
npm run dev                                   # http://localhost:3000
```

En développement, la base est un fichier SQLite (`backend/dicto.db`), les documents envoyés sont rangés dans `backend/uploads/` et les e-mails (codes de vérification) s'affichent dans le terminal de l'API. Le front appelle l'API via `/api/...`, transmis par Next.js : le cookie de session reste sur le même site.

## Tests

```bash
cd backend
python -m pytest -q
```

Les tests utilisent SQLite en mémoire. Pour les lancer sur PostgreSQL, comme en production :
`TEST_DATABASE_URL=postgresql+psycopg://dicto:dicto@localhost:5440/dicto python -m pytest -q`

## Comptes et sécurité

| Route | Rôle |
|---|---|
| `POST /auth/inscription` | Crée l'entreprise et le compte patron, puis envoie un code (`etape: "email"`) ; même réponse si l'adresse a déjà un compte, dont le titulaire reçoit « Vous avez déjà un compte » (une fois par heure au plus). Le renvoi du code suit le même délai de 30 s dans les deux cas |
| `POST /auth/email/verifier` · `/auth/email/renvoyer` | Code reçu par e-mail : l'adresse est prouvée, le compte s'active |
| `POST /auth/connexion` | E-mail + mot de passe. Ouvre la session, ou demande le code (`etape: "2fa"`) |
| `POST /auth/verification` | Code à 6 chiffres (appli ou e-mail) → session ouverte |
| `POST /auth/verification/renvoyer` | Renvoie le code par e-mail (toutes les 30 s max) |
| `POST /auth/deconnexion` | Déconnecte l'appareil courant |
| `GET /auth/moi` | Compte connecté |
| `POST /auth/2fa/activer` · `/2fa/confirmer` | Double authentification par appli (QR code) |
| `POST /auth/2fa/email/activer` · `/2fa/email/confirmer` | Double authentification par e-mail |
| `POST /auth/2fa/desactiver` | Exige le mot de passe et un code |
| `GET /auth/sessions` | Appareils connectés |
| `POST /auth/sessions/{id}/revoquer` · `/sessions/revoquer-tout` | Déconnexion à distance |
| `GET /compte/export` · `DELETE /compte` | Export et suppression des données (RGPD) |
| `POST /auth/mot-de-passe` | Définit (compte Google / Microsoft) ou change le mot de passe |
| `POST /auth/mot-de-passe-oublie` · `/auth/reinitialiser` | Lien par e-mail (30 min, usage unique) puis nouveau mot de passe |
| `GET /auth/sso/{google\|microsoft}/debut` | Envoie vers Google / Microsoft (`?mode=lier` : lier au compte connecté) |
| `POST /auth/sso/echanger` · `/sso/inscription` | Termine la connexion ou crée le compte au retour |
| `DELETE /auth/sso/{fournisseur}` | Délie le compte (refusé si c'est le seul moyen de se connecter) |

- Mots de passe de 12 caractères minimum, hashés avec Argon2
- Session en cookie `httpOnly` + `SameSite=Strict` : aucun token lisible par le JavaScript
- Même message d'erreur pour un mauvais mot de passe et un compte inconnu
- Blocage de 15 min après 5 échecs (par e-mail et par IP)
- Codes e-mail valables 10 min, à usage unique, stockés en empreinte HMAC
- Secret TOTP chiffré en base
- Mot de passe oublié : même réponse que l'adresse ait un compte ou non ; le lien est dans le `#` de l'adresse (jamais dans les journaux) ; le changement déconnecte tous les appareils
- Inscription : acceptation des conditions obligatoire, date et version enregistrées (`CONDITIONS_VERSION`)
- **Adresse e-mail prouvée** avant toute session (code par e-mail, ou Google, invitation, lien de réinitialisation) :
  personne ne peut réserver l'adresse d'un autre. Google ne rattache qu'à un compte confirmé, l'administration exige
  une adresse confirmée, et un compte jamais confirmé (vide) est remplacé par le vrai titulaire. 20 inscriptions
  par IP et par heure au plus
- **Une clé par usage**, dérivée de `JWT_SECRET` (HKDF) : sessions, codes e-mail, liens de réinitialisation,
  invitations et liens d'acceptation. Changer `JWT_SECRET` déconnecte tout le monde et annule les liens en cours

### Connexion Google et Microsoft

Facultative : sans les variables `GOOGLE_*` / `MICROSOFT_*` dans `.env`, les boutons n'apparaissent pas.

- OpenID Connect avec PKCE, `state` et `nonce`. Le jeton d'identité est vérifié avec les clés publiques du fournisseur (signature, émetteur, destinataire, expiration)
- Dicto ne demande que `openid email profile` : aucun accès aux mails, fichiers ou contacts
- La double authentification Dicto reste demandée si elle est active
- Google : un compte existant avec le même e-mail (vérifié par Google) est relié automatiquement
- Microsoft : jamais de rattachement par l'e-mail (pas toujours vérifié). Il faut se connecter puis lier le compte dans Sécurité
- Le retour vers Dicto passe par un jeton à usage unique de 2 minutes, dans le `#` de l'adresse (jamais envoyé aux serveurs)

**Google** : [console.cloud.google.com](https://console.cloud.google.com) → API et services → Écran de consentement OAuth (type Externe, champs d'application `openid`, `email`, `profile`), puis Identifiants → Créer → ID client OAuth → Application Web.
URI de redirection autorisée : `{FRONTEND_URL}/api/auth/sso/google/retour`, par ex. `https://dicto.duckdns.org/api/auth/sso/google/retour` (et `http://localhost:3000/api/auth/sso/google/retour` en local).

**Microsoft** : [entra.microsoft.com](https://entra.microsoft.com) → Inscriptions d'applications → Nouvelle inscription, « Comptes dans un annuaire organisationnel et comptes Microsoft personnels », plateforme Web.
URI de redirection : `{FRONTEND_URL}/api/auth/sso/microsoft/retour`. Puis Certificats et secrets → Nouveau secret client. `MICROSOFT_TENANT=common` accepte comptes pro et perso.

## Documents

| Route | Rôle |
|---|---|
| `POST /documents` | Envoi d'un fichier (multipart : `fichier`, `categorie`) et extraction du texte |
| `GET /documents` | Documents de l'entreprise |
| `GET /documents/{id}` | Détail et aperçu du texte extrait |
| `GET /documents/{id}/fichier` | Téléchargement du fichier d'origine |
| `PATCH /documents/{id}` | Changement de catégorie |
| `GET /documents/recherche?q=` | Passages les plus utiles pour une question (ce que l'IA lira) |
| `POST /documents/reindexer` | Indexe les documents pas encore prêts (`?tout=true` : tous) |
| `DELETE /documents/{id}` | Suppression (patron, ou employé pour ses propres documents) |

- Catégories : **Vos tarifs** (prix de vente), **Tarifs fournisseurs** (prix d'achat et promos, pour comparer ;
  jamais recopiés dans un devis), **Anciens devis**, **Documents légaux**, **Autres**
- Formats : PDF, Excel (.xlsx), Word (.docx), CSV, TXT, photos JPEG et PNG, 10 Mo maximum
- Le contenu est vérifié (un `.exe` renommé en `.pdf` est refusé), ainsi que la taille une fois décompressé (xlsx, docx)
- Fichiers rangés sous un nom généré, par entreprise : le nom envoyé n'est jamais utilisé comme chemin
- Doublons détectés par empreinte SHA-256
- PDF scannés et photos lus par OCR (Tesseract, en français, sur le serveur : rien ne part chez un tiers) ;
  30 pages scannées et 4 minutes au plus par document. Sur un Mac : `brew install tesseract tesseract-lang`.
  Sans Tesseract, le document est gardé et signalé « sans texte »
- Si la lecture échoue de façon inattendue, le document est gardé et marqué illisible : l'envoi ne plante jamais

## Démarrage guidé

Après le choix du métier, l'accueil affiche « Bien démarrer » avec trois étapes cochées toutes seules :
compléter Mon entreprise, ajouter des documents, faire un premier devis (`GET /demarrage`).
« Charger des documents d'exemple » ajoute des documents fictifs adaptés au métier (tarifs, tarif fournisseur
avec promos pour le bâtiment, ancien devis, CGV ; `services/exemples.py`), nommés « Exemple – … » et retirables
en un clic. La carte disparaît une fois les étapes faites, ou avec « Masquer ».

## Dictée

La transcription tourne **sur le serveur** avec [whisper.cpp](https://github.com/ggml-org/whisper.cpp) et le modèle `large-v3-turbo` : gratuite, et la voix de l'utilisateur n'est envoyée à aucun service extérieur.

```bash
brew install whisper-cpp ffmpeg
cd backend
./scripts/telecharger_modele_whisper.sh
```

Le modèle (~1,6 Go) va dans `backend/modeles/` (ignoré par git). Sur une machine modeste : `./scripts/telecharger_modele_whisper.sh small` puis `WHISPER_MODELE=modeles/ggml-small.bin` dans le `.env`.

- Le navigateur enregistre en webm (Chrome, Firefox) ou mp4 (Safari) ; ffmpeg convertit en WAV 16 kHz mono pour Whisper.
- 5 minutes et 25 Mo au plus. L'audio et le texte ne sont ni conservés ni journalisés : fichiers temporaires effacés juste après.
- Un vocabulaire du métier est donné à Whisper (receveur, faïence, mitigeur…) pour mieux écrire les termes techniques.
- `GET /devis/transcription/etat` dit si le moteur est prêt, et sinon quoi installer ; la page Dictée l'affiche.
- Le micro n'est accessible qu'en https ou sur `localhost`.
- En ligne : `TRANSCRIPTION_MOTEUR=mistral` (Voxtral, données dans l'UE) ou `groq`.

## Rédaction du devis

`POST /devis/generer` transforme la dictée en brouillon de devis (`services/devis.py`) :

1. **Extraits utiles** : une recherche par élément dicté (« receveur 120 par 90 », « paroi vitrée »…) plus une sur l'ensemble, 14 extraits au plus, numérotés.
2. **Rédaction** par le modèle, en JSON imposé par un schéma : lignes (libellé, quantité, unité, prix, numéro de l'extrait source), client, adresse, TVA, et suggestions tirées des anciens devis.
3. **Vérification par le code**, pour cadrer même un petit modèle :
   - chaque prix doit apparaître dans l'extrait cité, sinon la ligne passe « à vérifier » ; sans prix, « prix à compléter » ;
   - une ligne qui ne parle d'aucun élément dicté, ou une quantité jamais dite (une dimension « 120 par 90 » n'est pas une quantité), passe « à vérifier » ;
   - les lignes « Suggestion : … » et les doublons sont retirés des lignes ;
   - une suggestion n'est gardée que si un **ancien devis** de l'entreprise la contient (la moitié de ses mots-clés au moins) ;
   - le total ne compte que les prix vérifiés, le reste est chiffré à part ; TVA ramenée à 5,5 / 10 / 20 %.

Trois moteurs, au choix dans le `.env` (`LLM_FOURNISSEUR`) :

| | `ollama` (par défaut) | `mistral` | `groq` |
| --- | --- | --- | --- |
| Coût | gratuit | quelques centimes par devis (offre Scale) | gratuit (~25 devis par jour) |
| Données | restent sur le serveur | Mistral AI, France, traitées dans l'UE | Groq, États-Unis |
| Entraînement | non | jamais avec l'offre Scale ; offre gratuite : décocher le partage dans Admin → Privacy | non ; activer « Zero Data Retention » |
| Qualité | correcte (`qwen2.5:7b`) | meilleure | meilleure |

```bash
brew install ollama
ollama serve
ollama pull qwen2.5:7b
```

Le modèle fait environ 4,7 Go. `GET /devis/generation/etat` dit si le moteur est prêt, et sinon quoi faire.

## Métiers

Le métier (`batiment`, `comptabilite`, `juridique` — notaires compris —, `autre`) se choisit sur l'écran **« Quel est votre métier ? »** (`/metier`), affiché à la première connexion du responsable, après l'inscription par e-mail comme avec Google ou Microsoft : tant qu'il n'est pas choisi (`Moi.metier_a_choisir`), toutes les pages y ramènent. Les employés invités n'ont rien à choisir. Il s'enregistre dans le compte de l'entreprise (`PUT /entreprise/metier`) et se modifie ensuite dans « Mon entreprise ». Pour « Autre activité », une précision facultative (« paysagiste ») est transmise aux consignes de l'IA. Tout ce qui en dépend est dans `backend/app/metiers.py` (et `frontend/lib/metiers.ts` pour les textes de l'écran) :

| | Bâtiment | Comptabilité, juridique, autre |
| --- | --- | --- |
| IA | exemple et vocabulaire du chantier, TVA 10 / 5,5 % selon les travaux | exemple du métier (mission, honoraires, heures…), TVA 20 % par défaut |
| Dictée | vocabulaire des travaux | vocabulaire du métier (bilan, paie, statuts, consultation…) |
| Devis | adresse du chantier, assurance décennale et zone couverte (obligatoires), gestion des déchets, « Devis reçu avant l'exécution des travaux » | adresse du client, assurance professionnelle imprimée si elle est renseignée, « Bon pour accord » |

Quel que soit le métier, « Je travaille aussi pour des particuliers » ajoute le médiateur de la consommation (obligatoire) et le délai de rétractation. Une entreprise créée avant ce choix reste dans le bâtiment.

## Factures

Depuis un devis prêt, « Créer la facture » (`POST /factures/depuis-devis/{id}`) :

- numérotation continue par année (`F-2026-0001`), une seule facture par devis, et le devis passe « accepté » ;
- tout est **figé à l'émission** (lignes, totaux, informations de l'entreprise et du client) : modifier ensuite le devis ou « Mon entreprise » ne change pas la facture ;
- pas de modification ni de suppression possible (une correction passera par un avoir), et un devis facturé ne se supprime plus ;
- PDF avec les mentions obligatoires : date des travaux, SIREN du client professionnel, nature de l'opération, échéance (`delai_paiement_jours`, 30 jours par défaut), escompte, pénalités de retard, indemnité de 40 €, assurance décennale ;
- suivi : à payer, payée, en retard ; envoi par e-mail ; incluses dans l'export RGPD.

| Route | Rôle |
| --- | --- |
| `POST /factures/depuis-devis/{id}` | Facture du devis ; les acomptes déjà facturés sont déduits (« reste à payer ») |
| `POST /factures/acompte/{id}` | Facture d'acompte (`pourcentage` du devis, moins de 100 % en tout) |
| `POST /factures/{id}/avoir` | Avoir qui annule toute la facture (`motif`) ; on peut ensuite refacturer le devis |
| `GET /factures/de-devis/{id}` | Factures d'un devis et ce qu'il est encore possible d'émettre |
| `POST /factures/{id}/paiement` · `envoyer` · `relancer` | Payée ou non, envoi au client, relance de paiement |

**TVA par ligne** : chaque ligne peut avoir son taux (0 ; 2,1 ; 5,5 ; 10 ; 20 %), sinon celle du devis. Le PDF
détaille la TVA par taux. Une ligne à 0 % hors franchise demande une mention d'exonération.

**Relances automatiques** (à activer dans « Mon entreprise ») : facture non payée relancée le lendemain de
l'échéance puis tous les 7 jours, 3 fois au plus, PDF joint ; devis sans réponse relancé une fois après 7 jours,
avec un nouveau lien d'acceptation. Le client répond directement à l'entreprise. Une tâche de l'API passe toutes
les heures (`RELANCES_ACTIVES=false` pour la couper) ; une relance est réservée en base avant l'envoi, donc
jamais envoyée deux fois. Sur PostgreSQL, un verrou (`pg_try_advisory_lock`) fait en plus qu'un seul processus
fait le passage, même avec plusieurs workers ou serveurs.

**Factur-X** : le PDF de chaque facture, acompte et avoir est un PDF/A-3 qui porte ses données en XML (norme CII,
profil EN 16931, `services/facturx.py`) : SIREN et TVA du vendeur, SIREN du client, lignes, TVA par taux
(franchise en base : catégorie E, code `VATEX-FR-FRANCHISE`), échéance, acomptes déduits, facture annulée par un
avoir. Les polices sont embarquées (Liberation Sans normale, grasse et italique, licence SIL OFL, `app/polices/`) et un profil de couleur sRGB
est déclaré. Contrôles :

- le XML est vérifié contre le schéma officiel (XSD) avant d'être joint ;
- les tests le passent au **Schematron officiel EN 16931** de la Commission européenne (règles BR-xx, celles
  qu'applique une plateforme agréée ; `tests/en16931/`, licence EUPL, exécuté avec Saxon) ;
- la CI passe chaque facture, acompte et avoir à **veraPDF** (PDF/A-3b).

Le **n° de TVA intracommunautaire** est obligatoire pour émettre une facture (sauf franchise en base) : sans lui,
une plateforme agréée la refuserait (règle BR-S-02). En franchise, il reste facultatif dans Mon entreprise ; sans
lui, la facture part en PDF simple, et la page de la facture le dit (`electronique` dans l'API). En
**autoliquidation**, le SIREN du client est exigé (règle BR-AE-02).

**Archivage** : le PDF de chaque facture, acompte et avoir est enregistré à l'émission, avec son empreinte SHA-256
(`<entreprise>/factures/<id>.pdf`), puis une version « Payée le … » au paiement. Le téléchargement, l'envoi et
les relances utilisent ces fichiers figés : un nouveau logo ou une nouvelle version de Dicto ne change pas une
facture émise. Les factures d'avant l'archivage le sont à leur premier téléchargement. Les caractères que la
police ne sait pas dessiner (émojis…) sont retirés des PDF : une case vide est interdite en PDF/A.
La mention de franchise suit la date du document : « TVA non applicable, art. 293 B du CGI » jusqu'au
31 décembre 2026, puis « art. L. 233-3 du CIBS » (recodification de la TVA ; l'ancienne mention reste admise
jusqu'au 30 juin 2028). La facture électronique est obligatoire entre entreprises en France (réception depuis
septembre 2026, émission pour les PME et TPE en septembre 2027). Reste : la transmission par une plateforme agréée.

## Recherche dans les documents (RAG)

1. **Découpage** (`services/decoupage.py`) : passages d'environ 600 caractères, et de 8 lignes au plus pour les listes (catalogues, tableaux), avec leur contexte (document, page ou feuille). L'en-tête d'un tableau est répété dans chaque passage pour qu'il se comprenne seul.
2. **Embeddings** (`services/embeddings.py`) : modèle multilingue [model2vec](https://github.com/MinishLab/model2vec) qui tourne **sur le serveur**. Aucun texte de l'utilisateur n'est envoyé à un service extérieur. Le modèle (~500 Mo) se télécharge au premier usage.
3. **Recherche hybride** (`services/rag.py`) : 60 % sens (similarité des vecteurs) + 40 % mots (mots de la question présents dans le passage, les mots rares comme les références comptant plus). Ainsi « douche italienne » trouve « receveur extra-plat », et « REC-120 » ou « 120x90 » ressortent toujours. Les mots vides (« par », « de »…) sont ignorés, et une dimension « 120x90 » ou « 120×90 » compte aussi comme « 120 » et « 90 ».
4. Les vecteurs sont stockés en base (octets) et comparés en mémoire, entreprise par entreprise : simple et suffisant jusqu'à ~100 000 passages par entreprise. Au-delà, passer à pgvector.

Un document envoyé est indexé tout de suite. S'il n'a pas pu l'être (modèle pas encore téléchargé, hors ligne), ou s'il a été indexé avec un ancien découpage ou un autre modèle (`version_index`), il passe « À préparer » et un bouton relance l'indexation.

## Données & confidentialité

**Les données d'un client de Dicto ne servent jamais à entraîner une IA et ne sont jamais partagées avec un autre client.**

- Isolation par entreprise : tout objet chargé par id passe par `security.verifier_appartenance()`
- Transcription de la dictée et recherche dans les documents faites en local : les documents ne sont envoyés à aucun service d'IA pour être indexés
- Rédaction du devis en local par défaut (Ollama) ; en ligne, uniquement via des API sans entraînement sur les données clients
- En production, Mistral (France) est recommandé : dictée et devis restent dans l'UE. Avec Groq (États-Unis), le dire dans la politique de confidentialité et activer « Zero Data Retention »
- Compte Mistral : désactiver « Autoriser l'utilisation de vos appels API pour entraîner les modèles » (Admin → Confidentialité) et laisser les modèles Labs désactivés
- Prix fournisseurs sur internet (seulement à la demande) : seule la désignation des articles part, jamais le client ni le devis, sans conservation chez Mistral (`store=false`)
- Export et suppression du compte à tout moment

Pages légales (mentions, CGV, confidentialité, contrat de sous-traitance) : voir « Pages légales ».

## Pages légales

`/mentions-legales`, `/conditions` (CGU et CGV, clients professionnels), `/confidentialite` et `/sous-traitance` (contrat RGPD article 28), liées depuis la connexion, l'inscription et Sécurité.

- Les informations de l'éditeur (SIRET, adresse, contact) et la liste des sous-traitants sont dans `frontend/lib/legal.ts` ; ce qui reste à compléter s'affiche en orange.
- Après une modification des textes : changer `DATE_MISE_A_JOUR` (front) et `CONDITIONS_VERSION` (API).
- Ces textes sont une base sérieuse, pas un avis juridique : à faire relire avant la commercialisation.

## Assistant

`POST /assistant` répond à une question de l'utilisateur (« Quel est mon prix pour un receveur 120 par 90 ? »)
**uniquement à partir de ses documents** :

1. recherche des 6 passages les plus utiles (la même que pour les devis) ; s'il n'y en a aucun, le modèle n'est pas appelé ;
2. le modèle répond en JSON imposé : réponse courte, numéros des passages utilisés, ou « pas trouvé » ;
3. le code vérifie que les sources citées existent et que **chaque montant de la réponse figure dans une source**.
   Sinon la réponse est marquée « à vérifier ».

La page Assistant affiche chaque réponse avec ses sources, et le passage surligné.

## Application installable (PWA)

- Manifeste (`app/manifest.ts`), icônes, raccourcis « Nouveau devis » et « Assistant ».
- Service worker minimal (`public/sw.js`), actif en production seulement :
  fichiers statiques gardés pour un démarrage rapide, page « Pas de connexion » hors réseau.
  **Les données (`/api`) ne sont jamais mises en cache sur le téléphone.**
- Installation : sur Android/Chrome, « Installer l'application » ; sur iPhone/Safari, Partager → « Sur l'écran d'accueil ».
  Depuis un autre appareil que l'ordinateur de développement, il faut un site en **https** (mise en ligne).

## Compte de démonstration

Pour tester sans tout saisir, l'API étant lancée :

```bash
cd backend
python scripts/preparer_demo.py
```

Le script crée le compte `demo@plomberie-martin.fr` (mot de passe `Demo-Dicto-2026!`), remplit « Mon entreprise »
avec des informations **fictives**, ajoute un logo, envoie les documents de `~/dicto-exemples` et crée deux devis :
l'un prêt à envoyer, l'autre avec des lignes à relire. Options : `--email`, `--exemples`, `--api`.

## Fonctionnement du devis

1. Audio → `POST /devis/transcrire` → texte (whisper.cpp en local), relu et corrigé par l'utilisateur
2. Texte → `POST /devis/generer` : recherche des passages utiles dans les documents (recherche hybride locale), puis génération des lignes par le LLM, au format JSON
3. Brouillon → `POST /devis` : enregistré avec un numéro (D-2026-001…), puis vérifié et corrigé par l'utilisateur (`PUT /devis/{id}`)
4. Mise en page PDF par le code (template), sans IA, puis envoi

## Devis enregistrés

| Route | Rôle |
| --- | --- |
| `POST /devis` | Enregistre un devis (le brouillon de l'IA) ; numéro attribué par entreprise et par année |
| `GET /devis` | Devis de l'entreprise, du plus récemment modifié au plus ancien |
| `GET /devis/{id}` | Fiche complète : client, lignes, sources, totaux, dictée d'origine |
| `PUT /devis/{id}` | Remplace l'en-tête, le statut et toutes les lignes |
| `DELETE /devis/{id}` | Suppression |

- Montants stockés en centimes ; totaux toujours recalculés par l'API, jamais repris du navigateur.
- Chaque ligne a un statut : **vérifié** (prix retrouvé dans l'extrait source), **validé** (saisi ou confirmé par l'utilisateur), **à vérifier**, **à compléter**. Seules les lignes vérifiées ou validées entrent dans le total.
- Le serveur corrige le statut envoyé : un prix « vérifié » qui n'est plus dans son extrait devient « validé », un prix à 0 devient « à compléter ».
- Une source ne peut pas pointer vers le document d'une autre entreprise ; un devis d'une autre entreprise répond 404.
- Les devis font partie de l'export RGPD.

## PDF et envoi du devis

| Route | Rôle |
| --- | --- |
| `GET /entreprise` · `PUT /entreprise` | Informations légales imprimées sur les devis (modifiables par le patron) |
| `PUT /entreprise/metier` | Métier choisi à la première connexion (et précision pour « Autre activité ») |
| `GET /prix-fournisseurs` · `PUT /prix-fournisseurs` | Fournisseurs suivis, coefficient de marge, quota de recherches internet |
| `POST /devis/{id}/prix-fournisseurs` | Compare les prix des fournitures d'un devis (tarifs importés, et internet si demandé) |
| `POST /devis/{id}/lignes/{ligne}/prix-fournisseur` | Reprend un prix fournisseur × coefficient dans la ligne |
| `POST /entreprise/logo` · `GET` · `DELETE` | Logo PNG ou JPEG, réenregistré en PNG (sans métadonnées), 800 px max |
| `GET /devis/{id}/pdf` | PDF du devis ; `?apercu=true` donne un aperçu en filigrane tant qu'il manque quelque chose |
| `POST /devis/{id}/envoyer` | Envoie le PDF au client par e-mail (réponses adressées à l'entreprise, copie possible) |
| `POST /devis/{id}/traduire` | Relance la traduction des textes saisis (si l'IA ne répondait pas à l'enregistrement) |

Le PDF est mis en page par le code (ReportLab), jamais par l'IA. Il porte les mentions d'un devis du bâtiment :
identité, SIRET et immatriculation de l'entreprise, date, durée de validité et gratuité du devis, détail HT des
prestations, TVA (ou « TVA non applicable, art. 293 B du CGI » en franchise), total TTC, date de début et durée
des travaux, conditions de paiement, gestion des déchets, assurance décennale (assureur et zone couverte),
médiateur de la consommation, délai de rétractation hors établissement, et la case « Devis reçu avant l'exécution
des travaux » à signer.

Le PDF et l'envoi sont refusés tant que le devis a des lignes à revoir, pas de client, ou qu'il manque une
information obligatoire dans « Mon entreprise ». Envois limités à 30 par heure et par entreprise.
Sans `SMTP_HOST` dans le `.env`, l'e-mail s'affiche dans le terminal de l'API, avec le nom de la pièce jointe.

### Langue de l'interface

L'interface existe en français, anglais, espagnol, allemand, italien et portugais. La langue se choisit en haut
des pages de connexion, d'inscription, d'accueil et d'acceptation d'un devis ; à la première visite, c'est celle
du navigateur si elle est proposée. Le choix est gardé dans le navigateur.

Les écrans restent écrits en français : `components/Traduction.tsx` remplace à l'affichage chaque texte par sa
traduction, prise dans un dictionnaire par langue (`lib/i18n/dicos/`, { texte français : traduction }), et suit
les changements faits par React. Un texte absent du dictionnaire reste en français, l'écran ne casse pas. Ce que
les utilisateurs saisissent (clients, lignes, documents, réponses de l'assistant) est marqué `translate="no"` et
n'est jamais traduit. Dates et montants suivent la langue (`lib/i18n/format.ts`). Les pages légales restent en
français, avec une note qui le signale. Ajouter une langue : un dictionnaire de plus, et son code dans
`lib/i18n/langues.ts`.

### Langue du client

Pour un client qui ne parle pas français, on choisit sa langue sur le devis : anglais, espagnol, allemand, italien
ou portugais. Le devis, puis ses factures, acomptes et avoirs, restent rédigés en français, aux normes françaises :
la loi du 4 août 1994 (dite loi Toubon) impose le français sur les devis et les factures, surtout envers un
particulier, et un tribunal français ne retient pas un contrat en langue étrangère sans traduction certifiée. La
traduction est donc ajoutée sous chaque texte, en gris italique, avec la mention « le français fait foi ».

- Intitulés et mentions légales : traduits une fois pour toutes dans `app/services/langues.py` ; le formulaire de
  rétractation reprend le modèle officiel de la directive 2011/83/UE dans chaque langue.
- Textes saisis (objet, lignes, délai, conditions de paiement, gestion des déchets, motif d'un avoir) : traduits
  par l'IA à l'enregistrement, gardés avec le devis et figés sur la facture à l'émission. Si l'IA ne répond pas,
  ils restent en français seul (le document reste valable) et l'écran propose de réessayer.
- L'e-mail d'envoi est bilingue lui aussi. Le XML Factur-X reste en français.
- Les normes d'un autre pays (TVA étrangère, autres mentions obligatoires) ne sont pas gérées : les documents
  sont ceux d'une entreprise française.

### Acceptation en ligne

| Route | Rôle |
| --- | --- |
| `POST /devis/{id}/lien` | Nouveau lien d'acceptation à copier (SMS, messagerie) ; l'ancien ne marche plus |
| `POST /public/devis` · `/pdf` | Le client lit le devis et son PDF (sans compte, avec le jeton du lien) |
| `POST /public/devis/accepter` · `/refuser` | Le client accepte (nom + case à cocher) ou refuse avec un mot |

- Le lien part aussi dans l'e-mail d'envoi. Seule l'empreinte du secret est gardée ; il expire avec la validité
  du devis et tombe si le contenu du devis change. Essais limités par adresse IP.
- Preuve gardée : nom saisi, date, adresse IP, navigateur (signature électronique simple). Le PDF porte la
  mention « Accepté en ligne le … par … ». L'entreprise est prévenue par e-mail ; un devis accepté ne se modifie plus.

## Prix fournisseurs

Sur un devis, « Comparer les prix » cherche, pour chaque fourniture (la main-d'œuvre est ignorée), le prix d'achat :

1. **Dans les tarifs fournisseurs** importés (catégorie « Tarifs fournisseurs » dans Documents) : gratuit, ce sont les
   vrais prix d'achat du professionnel. Les colonnes « Prix promo » (ou « Remise % ») et « Fin promo » sont lues ; une
   promotion terminée est ignorée. Ces tarifs ne sont **jamais** recopiés tels quels dans un devis dicté (prix d'achat).
2. **Sur internet**, si la case est cochée : un seul appel à l'API Mistral (outil `web_search`, `store=false`) pour tout
   le devis, avec seulement la désignation des articles et les fournisseurs suivis. Une offre n'est gardée que si sa page
   a réellement été consultée par la recherche ; le prix est relu et borné par le code. Résultats en cache 24 h.

Coût : environ 0,03 € par recherche web chez Mistral, d'où un **quota mensuel par formule** (Découverte 0, Solo 50,
Pro 150, Équipe 300, Entreprise 600 ; `app/formules.py`). Une erreur de l'API n'est pas décomptée.

« Utiliser » reprend le prix d'achat HT × le **coefficient** de l'entreprise (Mon entreprise → Prix fournisseurs, 1,30 =
+30 %) ; la ligne passe « validée » avec le fournisseur, la promo et la page en source. Les fournisseurs cités dans les
documents sont proposés automatiquement (`services/prix_fournisseurs.py`).

Configuration : `RECHERCHE_PRIX_INTERNET=true` et `MISTRAL_API_KEY` (même si `LLM_FOURNISSEUR` est un autre moteur).

## Administration

Réservée aux adresses de `ADMIN_EMAILS` (fichier `.env`, jamais dans le code), avec la double authentification
obligatoire. Page `/admin` (lien dans « Mon compte et sécurité ») :

- statistiques : entreprises, actives sur 30 jours, devis, factures, revenu mensuel estimé ;
- comptes : formule (Découverte, Solo, Pro, Équipe, Entreprise, offerte ou non), suspension, déconnexion d'une personne,
  retrait de la double authentification après vérification d'identité ;
- journal de toutes ces actions.

L'administration montre des chiffres, jamais le contenu des clients (devis, factures, documents, dictées).
Au démarrage, l'entreprise de chaque administrateur reçoit la formule Entreprise (utilisateurs illimités)
offerte à vie.

### Formules

Prix HT par mois (`backend/app/formules.py`) :

| | Découverte | Solo | Pro | Équipe | Entreprise |
|---|---|---|---|---|---|
| Prix mensuel | 0 € | 15 € | 25 € | 45 € | 89 € |
| Prix annuel (par mois) | 0 € | 12 € | 20 € | 36 € | 71 € |
| Devis par mois | 3 | illimités | illimités | illimités | illimités |
| Dictées par mois | 10 | 60 | 200 | 600 | 2 000 |
| Documents | 10 | 100 | 500 | illimités | illimités |
| Pages scannées (OCR) par mois | 0 | 30 | 200 | 1 000 | 3 000 |
| Utilisateurs | 1 | 1 | 2 | 5 | illimités |
| Acceptation en ligne | – | ✓ | ✓ | ✓ | ✓ |
| Relances automatiques | – | – | ✓ | ✓ | ✓ |
| Recherches de prix sur internet par mois | 0 | 50 | 150 | 300 | 600 |

Seul le quota de recherches de prix sur internet est déjà appliqué (chaque recherche coûte environ 0,03 €) ;
les autres limites le seront avec le paiement (Stripe).

## Équipe

Le patron invite ses employés depuis « Mon équipe » (`/equipe`) : un e-mail avec un lien valable 7 jours, où
l'employé choisit son mot de passe. L'employé fait des devis et ajoute des documents ; seul le patron modifie
« Mon entreprise », invite ou retire quelqu'un.

## Qualité

- **Tests** : `cd backend && python -m pytest -q` (SQLite en mémoire) ; sur PostgreSQL avec `TEST_DATABASE_URL`.
- **Front** : `cd frontend && npm run lint && npm run typecheck`.
- **Parcours dans le navigateur** : `cd frontend && npm run build && npm run e2e` (Playwright : inscription et choix du métier, mot de passe oublié, pages légales, démarrage guidé, devis → facture, prix fournisseurs). L'API et le front sont lancés tout seuls, sur une base jetable.
- **CI** : GitHub Actions lance tout ça à chaque push et à chaque pull request (tests sur SQLite et PostgreSQL, lint, types, build, parcours, facture électronique contrôlée par veraPDF).
- **Documents Word** (`docs/*.docx`) : pour voir leur texte dans `git diff`, une fois par machine :
  `git config diff.docx.textconv "pandoc --to=plain"` (avec pandoc installé).
- **Branche `main`** : sur GitHub, Settings → Branches → protéger `main` et interdire le force-push, dès qu'une
  deuxième personne travaille sur le dépôt.
- **Dépendances Python figées** : on modifie `requirements.in`, puis `uv pip compile requirements.in --universal --python-version 3.12 -o requirements.txt`.
- **Base de données** : migrations Alembic (`backend/migrations/`), appliquées automatiquement au démarrage de l'API. Après une modification de `app/models.py` : `cd backend && alembic revision --autogenerate -m "description"`, puis relire le fichier créé.

## Mise en ligne

Un seul serveur (VPS OVH, Ubuntu, hébergé en France), quatre conteneurs
(`docker-compose.prod.yml`) :

| Conteneur | Rôle |
|---|---|
| `caddy` | https automatique (Let's Encrypt), seul point d'entrée (ports 80/443) ; `/api/*` → API, le reste → Next.js |
| `frontend` | Next.js (sortie `standalone`) |
| `backend` | FastAPI, utilisateur non-root, jamais exposé directement |
| `db` | PostgreSQL + pgvector, jamais exposé |

```bash
git clone https://github.com/<compte>/dicto.git && cd dicto
bash deploiement/installer-serveur.sh      # Docker, pare-feu, mises à jour de sécurité
bash deploiement/preparer-env.sh           # .env : secrets générés, clés saisies sur le serveur
docker compose -f docker-compose.prod.yml up -d --build
```

- `PRODUCTION=true` : l'API refuse de démarrer avec un secret par défaut, sans https ou sans PostgreSQL, et ne publie pas sa documentation (`/docs`).
- IA : `preparer-env.sh` propose Mistral (France, recommandé) ou Groq (gratuit) ; la recherche dans les documents reste sur le serveur. La recherche de prix sur internet demande la clé Mistral ; sur le compte Mistral, activer « API Pay-As-You-Go » et fixer un plafond de dépenses (par exemple 10 € par mois).
- Sauvegardes : `deploiement/sauvegarder.sh` (base + documents, 14 jours), à lancer chaque nuit par `cron`. Garder aussi une copie hors du serveur (téléchargée régulièrement, ou OVH Object Storage) : si le serveur disparaît, ses sauvegardes aussi.
- Test des sauvegardes : `deploiement/tester-restauration.sh` charge la dernière dans une base jetable et compte ce qu'elle contient. Une fois par mois par `cron`.
- Mise à jour : `git pull && docker compose -f docker-compose.prod.yml up -d --build`.

### Surveillance

- **Panne** : `GET /api/health` répond 200 si l'API et la base fonctionnent, 503 sinon. Le déclarer dans un service gratuit comme UptimeRobot (vérification toutes les 5 minutes, alerte par e-mail).
- **Erreurs** : avec `ALERTE_EMAIL` dans le `.env`, chaque erreur 500 envoie un e-mail (route, type d'erreur, endroit du code), au plus un toutes les 10 minutes pour la même erreur. Aucune donnée de l'utilisateur dans le message.
- **Journaux** : `docker compose -f docker-compose.prod.yml logs --since 1h backend` ; 30 Mo au plus par conteneur, les plus anciens sont effacés.

## Roadmap

> **Gel des fonctionnalités** jusqu'à la fin du test avec le premier utilisateur (cabinet comptable et juridique) :
> seulement des corrections, de la sécurité et la mise en ligne. On regarde ensuite ce qu'il utilise vraiment avant
> d'ajouter quoi que ce soit ; Stripe vient juste après.

- [x] Comptes, sessions et double authentification
- [x] Export et suppression des données
- [x] Envoi des documents et extraction du texte
- [x] Recherche dans les documents (découpage, embeddings locaux, recherche hybride)
- [x] Dictée et transcription (whisper.cpp en local)
- [x] Génération du devis (Ollama, Mistral ou Groq, prix vérifiés par le code)
- [x] Devis enregistrés, modifiables, avec totaux recalculés
- [x] PDF conforme et envoi par e-mail
- [x] Assistant sur les documents (réponses sourcées, montants vérifiés)
- [x] Factures depuis les devis (numérotation continue, mentions obligatoires, suivi des paiements)
- [x] Factures d'acompte, avoirs, TVA par ligne
- [x] Acceptation du devis en ligne et relances automatiques
- [x] Employés (invitations)
- [x] Lecture des PDF scannés et des photos (OCR)
- [x] Prix fournisseurs : tarifs importés, promos, recherche internet avec quota
- [x] Choix du métier à la première connexion et démarrage guidé
- [x] Administration et formules d'abonnement
- [x] Application installable (PWA)
- [x] Préparation de la mise en ligne (Docker, https, sauvegardes, alertes)
- [x] Devis et factures bilingues (français + langue du client)
- [x] Interface en 6 langues
- [ ] Mise en ligne sur un serveur (OVH)
- [ ] Tests avec de vrais utilisateurs (artisans, comptables, juristes…)
- [ ] Abonnements (Stripe)
- [x] Factur-X (profil EN 16931) sur les factures, acomptes et avoirs
- [x] PDF/A-3 (polices embarquées, profil sRGB), Schematron EN 16931 dans les tests, veraPDF dans la CI
- [ ] Transmission par une plateforme agréée (à choisir et tester dans son environnement de démonstration)
