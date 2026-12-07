# 🎙️ Dicto

**Vos devis à la voix, à vos prix.**

Dicto permet aux artisans (plombiers, électriciens, carreleurs…) de créer un devis en moins d'une minute, directement sur le chantier : ils décrivent les travaux à l'oral, et l'IA génère un devis complet en s'appuyant sur **leurs propres documents** (catalogue fournisseur, tarifs, anciens devis, CGV).

## Fonctionnalités

- 🎤 Dictée vocale et transcription automatique
- 📂 Envoi des documents de l'artisan (PDF, Excel, Word, CSV) et lecture automatique du texte
- 📄 Devis généré à partir des prix de l'artisan (RAG)
- 💡 Suggestion des postes oubliés, à partir des anciens devis
- 💬 Assistant qui répond aux questions sur ses documents
- 🔐 Double authentification (appli ou e-mail) et gestion des appareils connectés
- 🛡️ Données isolées par entreprise, chiffrées, jamais utilisées pour entraîner une IA

## Stack

| Couche | Technologies |
|---|---|
| Front | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| API | FastAPI, SQLAlchemy 2, Pydantic |
| Base de données | SQLite (dev) → PostgreSQL |
| Recherche (RAG) | Embeddings locaux model2vec + recherche par mots-clés |
| IA | Claude (génération), Whisper (transcription), model2vec (embeddings, en local) |
| Sécurité | Argon2, JWT en cookie httpOnly, TOTP / code e-mail, Fernet |

## Structure

```
dicto/
├── backend/          # API FastAPI
│   ├── app/
│   │   ├── routers/  # auth, compte, devis, documents, assistant
│   │   ├── services/ # e-mail, extraction, stockage, découpage, embeddings, RAG, LLM, transcription
│   │   ├── models.py, schemas.py, security.py
│   │   └── main.py
│   └── tests/
├── frontend/         # Application Next.js
│   ├── app/          # pages : accueil, documents, inscription, connexion, sécurité
│   ├── components/
│   └── lib/api.ts    # client de l'API
├── maquettes/        # Maquettes HTML (ouvrir maquettes/index.html)
├── db/init.sql       # Extensions PostgreSQL (pgvector)
└── docker-compose.yml
```

## Lancer en local

Prérequis : Python 3.12+, Node.js 20+.

```bash
# 1. Configuration
cp .env.example .env
# Remplir JWT_SECRET (openssl rand -hex 32) et DATA_ENCRYPTION_KEY (commande dans .env.example)

# 2. API (terminal 1)
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:app --reload --port 8001     # doc : http://localhost:8001/docs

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

## Comptes et sécurité

| Route | Rôle |
|---|---|
| `POST /auth/inscription` | Crée l'entreprise et le compte patron |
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

- Mots de passe de 12 caractères minimum, hashés avec Argon2
- Session en cookie `httpOnly` + `SameSite=Strict` : aucun token lisible par le JavaScript
- Même message d'erreur pour un mauvais mot de passe et un compte inconnu
- Blocage de 15 min après 5 échecs (par e-mail et par IP)
- Codes e-mail valables 10 min, à usage unique, stockés en empreinte HMAC
- Secret TOTP chiffré en base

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

- Formats : PDF, Excel (.xlsx), Word (.docx), CSV, TXT, 10 Mo maximum
- Le contenu est vérifié (un `.exe` renommé en `.pdf` est refusé), ainsi que la taille une fois décompressé (xlsx, docx)
- Fichiers rangés sous un nom généré, par entreprise : le nom envoyé n'est jamais utilisé comme chemin
- Doublons détectés par empreinte SHA-256
- Un PDF scanné (sans texte) est signalé ; la lecture des images (OCR) viendra plus tard
- Si la lecture échoue de façon inattendue, le document est gardé et marqué illisible : l'envoi ne plante jamais

## Recherche dans les documents (RAG)

1. **Découpage** (`services/decoupage.py`) : passages d'environ 600 caractères, et de 8 lignes au plus pour les listes (catalogues, tableaux), avec leur contexte (document, page ou feuille). L'en-tête d'un tableau est répété dans chaque passage pour qu'il se comprenne seul.
2. **Embeddings** (`services/embeddings.py`) : modèle multilingue [model2vec](https://github.com/MinishLab/model2vec) qui tourne **sur le serveur**. Aucun texte d'artisan n'est envoyé à un service extérieur. Le modèle (~500 Mo) se télécharge au premier usage.
3. **Recherche hybride** (`services/rag.py`) : 60 % sens (similarité des vecteurs) + 40 % mots (mots de la question présents dans le passage, les mots rares comme les références comptant plus). Ainsi « douche italienne » trouve « receveur extra-plat », et « REC-120 » ou « 120x90 » ressortent toujours. Les mots vides (« par », « de »…) sont ignorés, et une dimension « 120x90 » ou « 120×90 » compte aussi comme « 120 » et « 90 ».
4. Les vecteurs sont stockés en base (octets) et comparés en mémoire, entreprise par entreprise : simple et suffisant jusqu'à ~100 000 passages par entreprise. Au-delà, passer à pgvector.

Un document envoyé est indexé tout de suite. S'il n'a pas pu l'être (modèle pas encore téléchargé, hors ligne), ou s'il a été indexé avec un ancien découpage ou un autre modèle (`version_index`), il passe « À préparer » et un bouton relance l'indexation.

## Données & confidentialité

**Les données d'un artisan ne servent jamais à entraîner une IA et ne sont jamais partagées avec un autre client.**

- Isolation par entreprise : tout objet chargé par id passe par `security.verifier_appartenance()`
- Recherche dans les documents faite en local : les documents ne sont envoyés à aucun service d'IA pour être indexés
- Fournisseurs IA utilisés uniquement via API (pas d'entraînement sur les données clients)
- Export et suppression du compte à tout moment

Avant la mise en ligne : hébergement France/UE chiffré, sauvegardes chiffrées, DPA signés avec les fournisseurs, CGU et politique de confidentialité.

## Fonctionnement du devis

1. Audio → `POST /devis/transcrire` → texte (Whisper)
2. Texte → `POST /devis/generer` : recherche des passages utiles dans les documents (pgvector), puis génération des lignes par le LLM, au format JSON
3. Calcul des totaux et mise en page PDF par le code (template), sans IA
4. L'artisan vérifie, corrige et envoie

## Roadmap

- [x] Comptes, sessions et double authentification
- [x] Export et suppression des données
- [x] Envoi des documents et extraction du texte
- [x] Recherche dans les documents (découpage, embeddings locaux, recherche hybride)
- [ ] Dictée et transcription
- [ ] Génération du devis (RAG + LLM)
- [ ] Vérification, totaux, export PDF et envoi par e-mail
- [ ] Assistant sur les documents
- [ ] PWA installable, mise en ligne, abonnements
