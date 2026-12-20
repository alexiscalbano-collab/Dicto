"""Prix fournisseurs : retrouver le prix d'achat d'un article, et les promotions en cours.

Deux sources :
1. les tarifs fournisseurs importés par le professionnel (catégorie « fournisseur ») : gratuit,
   ce sont ses vrais prix d'achat, promotions et dates de fin comprises ;
2. internet, par l'outil de recherche web de l'API Mistral : prix PUBLICS, à titre indicatif.
   Seule la désignation de l'article part (jamais le client ni le devis), sans conservation chez
   Mistral (store=false). Chaque offre gardée doit venir d'une page réellement consultée :
   une adresse que le modèle n'a pas lue est écartée.

Le code ne fait jamais confiance au modèle pour un prix : il le relit, le borne et le rattache à sa source.
"""
import hashlib
import json
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlparse

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.formules import FORMULES
from app.models import Document, Entreprise, PrixInternet, RecherchePrix
from app.services import embeddings, exemples, llm, rag
from app.services.devis import racines

TVA_DEFAUT = 20.0  # prix public TTC → HT
CACHE = timedelta(hours=24)
ARTICLES_MAX = 12  # lignes comparées par devis
ARTICLES_PAR_RECHERCHE = 8  # articles regroupés dans un seul appel internet
OFFRES_MAX = 4
PRIX_MAX = 100_000

# Distributeurs courants (détection dans les documents). Le professionnel peut en ajouter d'autres.
FOURNISSEURS_CONNUS = (
    "Point P", "Cedeo", "Leroy Merlin", "Castorama", "Brico Dépôt", "Bricoman", "Bricomarché", "Weldom",
    "Mr.Bricolage", "ManoMano", "Gedimat", "Big Mat", "Tout Faire", "Samse", "Dispano", "Panofrance",
    "Chausson", "Prolians", "Würth", "Legallais", "Rexel", "Sonepar", "CGED", "Yesss Électrique",
    "Richardson", "Brossette", "Téréva", "Distriartisan", "La Plateforme du Bâtiment", "Lapeyre", "Tollens",
    "Zolpan", "Seigneurie", "Aubade", "Partedis", "Frans Bonhomme", "Descours & Cabaud", "Raja", "Bruneau",
    "Lyreco", "Office Depot", "JPG", "Manutan", "Boulanger Pro", "LDLC Pro",
)

# Lignes qui ne s'achètent pas chez un fournisseur
MAIN_OEUVRE = re.compile(
    r"^(?:pose|main|mo\b|deplacement|depose|taux horaire|forfait|mise en service|evacuation|nettoyage|"
    r"raccordement|installation|heure|honoraires?|mission|conseil|redaction|etude|tenue|accompagnement)"
)
UNITES_TEMPS = {"h", "heure", "heures", "j", "jour", "jours", "demi-journee", "mois", "an"}

PROMO = re.compile(r"\bpromo|\bremise|\bsoldes?\b|\boffre\b|prix barr|-\s?\d{1,2}\s?%", re.IGNORECASE)
MONTANT = re.compile(r"\d{1,3}(?:[   ]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?")
EUROS = re.compile(r"(\d{1,3}(?:[   ]\d{3})+(?:[.,]\d{1,2})?|\d+[.,]\d{2})\s*(?:€|eur)", re.IGNORECASE)
DATE_FIN = re.compile(
    r"(?:jusqu'?\s?au|jusqu'?\s?a|fin(?:\s+le)?|valable\s+jusqu'?\s?au|au)\s*(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?",
    re.IGNORECASE,
)
DATE = re.compile(r"(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?|(\d{4})-(\d{2})-(\d{2})")


# ---------- Petits outils ----------

def _montant(texte: str) -> float | None:
    m = MONTANT.search(texte or "")
    if not m:
        return None
    try:
        n = round(float(re.sub(r"[   ]", "", m.group(0)).replace(",", ".")), 2)
    except ValueError:
        return None
    return n if 0 < n < PRIX_MAX else None


def _date(jour: str | None, mois: str | None, annee: str | None, aujourd_hui: date) -> date | None:
    try:
        j, m = int(jour or 0), int(mois or 0)
        a = int(annee) if annee else aujourd_hui.year
        a = a + 2000 if a < 100 else a
        d = date(a, m, j)
    except ValueError:
        return None
    if not annee and d < aujourd_hui - timedelta(days=60):  # « jusqu'au 15/01 » lu en décembre : l'an prochain
        d = date(d.year + 1, d.month, d.day)
    return d


def _date_texte(texte: str, aujourd_hui: date) -> date | None:
    m = DATE.search(texte or "")
    if not m:
        return None
    if m.group(4):
        return _date(m.group(6), m.group(5), m.group(4), aujourd_hui)
    return _date(m.group(1), m.group(2), m.group(3), aujourd_hui)


def est_fourniture(libelle: str, unite: str = "") -> bool:
    """Une ligne qui s'achète (receveur, mitigeur, licence…), pas du temps de travail."""
    if (unite or "").strip().lower().rstrip(".") in UNITES_TEMPS:
        return False
    return not MAIN_OEUVRE.match(embeddings.normaliser(libelle).strip())


def _correspond(libelle: str, texte: str) -> bool:
    """Au moins la moitié des mots-clés de la ligne du devis se retrouvent dans la ligne du tarif."""
    r = racines(libelle)
    if not r:
        return False
    return len(r & racines(texte)) >= max(1, -(-len(r) // 2))


def prix_reference(offre: dict) -> float:
    """Prix HT d'achat, pour comparer les offres entre elles."""
    if offre.get("prix_ht"):
        return float(offre["prix_ht"])
    return round(float(offre.get("prix_ttc") or 0) / (1 + TVA_DEFAUT / 100), 2)


MOTS_NOM_FICHIER = re.compile(
    r"\b(?:tarifs?|fournisseurs?|prix|catalogues?|listes?|grilles?|promos?|promotions?|achats?|ht|ttc|"
    r"janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|octobre|novembre|d[ée]cembre|\d{2,4})\b",
    re.IGNORECASE,
)


def nom_document(nom: str) -> str:
    """« Exemple – Tarif fournisseur Sanitaire Sud décembre.csv » → « Sanitaire Sud »."""
    base = re.sub(r"\.[a-z0-9]{2,4}$", "", nom, flags=re.IGNORECASE).removeprefix(exemples.PREFIXE)
    propre = " ".join(MOTS_NOM_FICHIER.sub(" ", base).replace("_", " ").split()).strip(" -–—·,;")
    return propre or base


def nom_connu(texte: str) -> str | None:
    t = f" {embeddings.normaliser(texte)} "
    for nom in FOURNISSEURS_CONNUS:
        n = embeddings.normaliser(nom)
        if re.search(rf"(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])", t):
            return nom
    return None


# ---------- Fournisseurs du professionnel ----------

def detecter_fournisseurs(db: Session, entreprise_id: uuid.UUID) -> list[str]:
    """Distributeurs cités dans ses documents (noms et contenu), pour les lui proposer."""
    trouves: set[str] = set()
    for doc in db.scalars(select(Document).where(Document.entreprise_id == entreprise_id)):
        t = f" {embeddings.normaliser(doc.nom + ' ' + (doc.texte or '')[:200_000])} "
        for nom in FOURNISSEURS_CONNUS:
            n = embeddings.normaliser(nom)
            if re.search(rf"(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])", t):
                trouves.add(nom)
    return sorted(trouves)


def fournisseurs_suivis(e: Entreprise) -> list[str]:
    return [f for f in (e.fournisseurs or []) if isinstance(f, str) and f.strip()]


def coef(e: Entreprise) -> float:
    return float(e.coef_marge or 1.0)


# ---------- 1. Tarifs importés ----------

def _colonnes(en_tete: list[str]) -> dict[str, int]:
    """Repère les colonnes utiles d'un tarif : désignation, prix, prix promo, remise, fin de promo, fournisseur."""
    cols: dict[str, int] = {}
    for i, brut in enumerate(en_tete):
        c = embeddings.normaliser(brut)
        est_promo = any(m in c for m in ("promo", "remise", "solde", "net remise"))
        if "fournisseur" in c or "distributeur" in c:
            cols.setdefault("fournisseur", i)
        elif any(m in c for m in ("fin", "jusqu", "valable", "date")):
            cols.setdefault("fin", i)
        elif est_promo and "%" in c:
            cols.setdefault("remise", i)
        elif est_promo:
            cols.setdefault("promo", i)
        elif "prix" in c or "tarif" in c or "pu " in f"{c} " or "€" in brut:
            cols.setdefault("prix", i)
            if "ttc" in c:
                cols["prix_ttc"] = 1
        elif any(m in c for m in ("design", "article", "libelle", "produit", "description")):
            cols.setdefault("designation", i)
    return cols


def _offre_ligne(ligne: str, cols: dict[str, int] | None, defaut_fournisseur: str, aujourd_hui: date) -> dict | None:
    if cols is not None and " | " in ligne:
        cellules = [c.strip() for c in ligne.split(" | ")]
        lire = lambda cle: cellules[cols[cle]] if cle in cols and cols[cle] < len(cellules) else ""  # noqa: E731
        prix = _montant(lire("prix"))
        if prix is None:
            return None
        promo = _montant(lire("promo"))
        remise = _montant(lire("remise"))
        if promo is None and remise and remise < 100:
            promo = round(prix * (1 - remise / 100), 2)
        fin = _date_texte(lire("fin"), aujourd_hui)
        designation = lire("designation") or cellules[0]
        fournisseur = lire("fournisseur") or defaut_fournisseur
    else:
        montants = [_montant(m) for m in EUROS.findall(ligne)] or [_montant(ligne)]
        montants = [m for m in montants if m]
        if not montants:
            return None
        prix, promo = montants[0], None
        if PROMO.search(ligne) and len(montants) >= 2:
            prix, promo = max(montants[:2]), min(montants[:2])
        m = DATE_FIN.search(ligne)
        fin = _date(m.group(1), m.group(2), m.group(3), aujourd_hui) if m else None
        designation = re.split(r"\s[—–-]\s|\s\|\s|;", ligne)[0].strip() or ligne
        fournisseur = nom_connu(ligne) or defaut_fournisseur
        cols = {}
    if fin and fin < aujourd_hui:  # promotion terminée : on garde le prix normal
        promo, fin = None, None
    en_promo = promo is not None and promo < prix
    ttc = bool(cols and cols.get("prix_ttc"))
    paye = promo if en_promo else prix
    return {
        "fournisseur": fournisseur[:120],
        "designation": designation[:200],
        "prix_ht": None if ttc else paye,
        "prix_ttc": paye if ttc else None,
        "promo": en_promo,
        "prix_avant_promo": prix if en_promo else None,
        "fin_promo": fin.isoformat() if en_promo and fin else None,
        "origine": "document",
        "url": None,
    }


def offres_documents(db: Session, entreprise_id: uuid.UUID, libelle: str, aujourd_hui: date | None = None) -> list[dict]:
    aujourd_hui = aujourd_hui or date.today()
    offres: list[dict] = []
    vues: set[tuple] = set()
    for p in rag.rechercher(db, entreprise_id, libelle, k=4, categories=["fournisseur"]):
        defaut = nom_connu(f"{p['nom']} {p['contexte']}") or nom_document(p["nom"])
        lignes = p["contenu"].splitlines()
        cols = None
        if lignes and " | " in lignes[0] and not any(_montant(c) for c in lignes[0].split(" | ")[1:]):
            cols = _colonnes(lignes[0].split(" | "))
            lignes = lignes[1:]
            if "prix" not in cols:
                cols = None
        for ligne in lignes:
            if not _correspond(libelle, ligne):
                continue
            o = _offre_ligne(ligne, cols, defaut, aujourd_hui)
            if not o:
                continue
            cle = (o["fournisseur"], o["designation"], o["prix_ht"], o["prix_ttc"])
            if cle in vues:
                continue
            vues.add(cle)
            o.update(source=p["nom"], document_id=str(p["document_id"]), releve_le=None)
            offres.append(o)
    return offres


# ---------- 2. Internet ----------

def internet_disponible() -> bool:
    return bool(settings.recherche_prix_internet and settings.mistral_api_key)


def debut_du_mois(maintenant: datetime | None = None) -> datetime:
    m = maintenant or datetime.now(timezone.utc)
    return m.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def quota(e: Entreprise) -> int:
    f = FORMULES.get(e.formule) or FORMULES["decouverte"]
    return f.recherches_prix_par_mois


def utilisees(db: Session, entreprise_id: uuid.UUID) -> int:
    return int(db.scalar(
        select(func.coalesce(func.sum(RecherchePrix.nb_recherches), 0))
        .where(RecherchePrix.entreprise_id == entreprise_id, RecherchePrix.created_at >= debut_du_mois())
    ) or 0)


def cle_cache(article: str, fournisseurs: list[str]) -> str:
    texte = embeddings.normaliser(article).strip() + "|" + ",".join(sorted(embeddings.normaliser(f) for f in fournisseurs))
    return hashlib.sha256(texte.encode()).hexdigest()


def _domaine(url: str) -> str:
    try:
        d = urlparse(url).netloc.lower()
    except ValueError:
        return ""
    return d[4:] if d.startswith("www.") else d


CONSIGNE = """Tu relèves des prix d'articles chez des distributeurs français, sur leurs sites, avec la recherche web.
Pour chaque article numéroté : au plus 3 offres, de préférence chez ces fournisseurs : {fournisseurs}.
Pour chaque offre : le prix affiché aujourd'hui (TTC, en euros), si une promotion est en cours, \
le prix avant promotion et la date de fin si la page l'indique.
N'invente rien : chaque offre doit venir d'une page que tu as consultée, avec son adresse exacte. \
Si tu ne trouves pas, ne mets pas d'offre pour cet article.
Réponds uniquement avec ce JSON :
{{"offres": [{{"article": 1, "fournisseur": "", "designation": "", "prix_ttc": 0, "promo": false, \
"prix_avant_promo": null, "fin_promo": "AAAA-MM-JJ ou vide", "url": ""}}]}}

ARTICLES :
{articles}"""


def _json(texte: str) -> dict:
    debut, fin = texte.find("{"), texte.rfind("}")
    if debut < 0 or fin <= debut:
        return {}
    try:
        donnees = json.loads(texte[debut:fin + 1])
    except json.JSONDecodeError:
        return {}
    return donnees if isinstance(donnees, dict) else {}


def _lire_reponse(r: dict) -> tuple[str, set[str], int]:
    """Texte de la réponse, adresses des pages consultées, nombre de recherches web."""
    texte, urls, executions = [], set(), 0
    for sortie in r.get("outputs") or []:
        if sortie.get("type") == "tool.execution":
            executions += 1
            continue
        contenu = sortie.get("content")
        if isinstance(contenu, str):
            texte.append(contenu)
            continue
        for bout in contenu or []:
            if bout.get("type") == "text":
                texte.append(bout.get("text") or "")
            elif bout.get("type") == "tool_reference" and bout.get("url"):
                urls.add(bout["url"])
    connecteurs = (r.get("usage") or {}).get("connectors") or {}
    nb = connecteurs.get("web_search") if isinstance(connecteurs, dict) else None
    return "".join(texte), urls, int(nb) if isinstance(nb, (int, float)) and nb > 0 else max(executions, 1)


def offres_valides(brut: dict, articles: list[str], urls_lues: set[str], aujourd_hui: date) -> dict[int, list[dict]]:
    """Garde les offres dont la page a vraiment été consultée, avec un prix plausible."""
    domaines_lus = {_domaine(u) for u in urls_lues} - {""}
    resultat: dict[int, list[dict]] = {i: [] for i in range(len(articles))}
    for o in brut.get("offres") or []:
        if not isinstance(o, dict):
            continue
        try:
            i = int(o.get("article")) - 1
        except (TypeError, ValueError):
            continue
        url = str(o.get("url") or "").strip()
        if i not in resultat or not url.startswith(("https://", "http://")) or _domaine(url) not in domaines_lus:
            continue
        prix = _montant(str(o.get("prix_ttc")))
        if prix is None:
            continue
        avant = _montant(str(o.get("prix_avant_promo"))) if o.get("prix_avant_promo") else None
        en_promo = bool(o.get("promo")) and (avant is None or avant > prix)
        fin = _date_texte(str(o.get("fin_promo") or ""), aujourd_hui) if en_promo else None
        if fin and fin < aujourd_hui:
            continue  # promotion déjà terminée : la page n'est plus à jour
        if len(resultat[i]) >= OFFRES_MAX:
            continue
        resultat[i].append({
            "fournisseur": (str(o.get("fournisseur") or "").strip() or _domaine(url))[:120],
            "designation": (str(o.get("designation") or "").strip() or articles[i])[:200],
            "prix_ht": None,
            "prix_ttc": prix,
            "promo": en_promo,
            "prix_avant_promo": avant if en_promo else None,
            "fin_promo": fin.isoformat() if fin else None,
            "origine": "internet",
            "url": url[:500],
            "source": _domaine(url),
            "document_id": None,
            "releve_le": aujourd_hui.isoformat(),
        })
    return resultat


def chercher_internet(articles: list[str], fournisseurs: list[str], aujourd_hui: date | None = None) -> tuple[dict[int, list[dict]], int]:
    """Un seul appel pour plusieurs articles. Renvoie les offres par article et le nombre de recherches faites."""
    aujourd_hui = aujourd_hui or date.today()
    if not settings.mistral_api_key:
        raise llm.LLMIndisponible("Recherche internet indisponible : clé MISTRAL_API_KEY manquante.")
    consigne = CONSIGNE.format(
        fournisseurs=", ".join(fournisseurs) or "les distributeurs professionnels habituels",
        articles="\n".join(f"{i}. {a}" for i, a in enumerate(articles, 1)),
    )
    corps = {
        "model": settings.mistral_modele_recherche,
        "inputs": [{"role": "user", "content": consigne}],
        "tools": [{"type": "web_search"}],
        "completion_args": {"temperature": 0},
        "store": False,  # rien n'est conservé chez Mistral
    }
    try:
        with httpx.Client(transport=llm._transport, timeout=llm.DELAI_S) as client:
            r = client.post(f"{llm.MISTRAL_URL}/conversations", json=corps,
                            headers={"Authorization": f"Bearer {settings.mistral_api_key}"})
    except httpx.TimeoutException:
        raise llm.LLMIndisponible("La recherche internet a mis trop de temps. Réessayez.")
    except httpx.HTTPError:
        raise llm.LLMIndisponible("Recherche internet injoignable. Réessayez dans un instant.")
    if r.status_code in (401, 403):
        raise llm.LLMIndisponible("Clé MISTRAL_API_KEY refusée.")
    if r.status_code == 429:
        raise llm.LLMIndisponible("Trop de recherches en ce moment. Réessayez dans une minute.")
    if r.status_code != 200:
        raise llm.LLMIndisponible(f"La recherche internet a répondu une erreur ({r.status_code}).")
    try:
        texte, urls, nb = _lire_reponse(r.json())
    except (ValueError, AttributeError, TypeError):
        raise llm.LLMIndisponible("Réponse de la recherche internet illisible.")
    return offres_valides(_json(texte), articles, urls, aujourd_hui), nb


# ---------- Ensemble ----------

def comparer(db: Session, e: Entreprise, lignes: list, internet: bool) -> dict:
    """Offres pour chaque ligne « fourniture » d'un devis, de la moins chère à la plus chère."""
    aujourd_hui = date.today()
    candidates = [l for l in lignes if est_fourniture(l.libelle, l.unite)][:ARTICLES_MAX]
    par_ligne = {l.id: offres_documents(db, e.id, l.libelle, aujourd_hui) for l in candidates}
    etat_internet = {"demande": internet, "fait": False, "message": None, "restantes": 0}

    if internet:
        restantes = quota(e) - utilisees(db, e.id)
        fournisseurs = fournisseurs_suivis(e)
        if not internet_disponible():
            etat_internet["message"] = "La recherche internet n'est pas activée sur ce serveur."
        elif quota(e) == 0:
            etat_internet["message"] = "La recherche internet n'est pas comprise dans la formule Découverte."
        else:
            # Ce qui a déjà été cherché dans les 24 h (par n'importe quel client) n'est pas recherché à nouveau
            depuis = datetime.now(timezone.utc) - CACHE
            manquantes = []
            for l in candidates:
                cache = db.scalars(
                    select(PrixInternet).where(PrixInternet.cle == cle_cache(l.libelle, fournisseurs),
                                               PrixInternet.created_at >= depuis)
                    .order_by(PrixInternet.created_at.desc()).limit(1)
                ).first()
                if cache is not None:
                    par_ligne[l.id] += list(cache.offres or [])
                else:
                    manquantes.append(l)
            if manquantes and restantes <= 0:
                etat_internet["message"] = "Quota de recherches internet atteint ce mois-ci."
            elif manquantes:
                lot = manquantes[:ARTICLES_PAR_RECHERCHE]
                try:
                    trouvees, nb = chercher_internet([l.libelle for l in lot], fournisseurs, aujourd_hui)
                except llm.LLMIndisponible as erreur:
                    etat_internet["message"] = str(erreur)
                else:
                    db.add(RecherchePrix(entreprise_id=e.id, nb_articles=len(lot), nb_recherches=nb))
                    for i, l in enumerate(lot):
                        db.add(PrixInternet(cle=cle_cache(l.libelle, fournisseurs), article=l.libelle[:200],
                                            offres=trouvees.get(i, [])))
                        par_ligne[l.id] += trouvees.get(i, [])
                    db.commit()
                    etat_internet["fait"] = True
                    if len(manquantes) > len(lot):
                        etat_internet["message"] = f"{len(lot)} articles cherchés sur internet ; relancez pour les suivants."
            else:
                etat_internet["fait"] = True
        etat_internet["restantes"] = max(0, quota(e) - utilisees(db, e.id))

    resultat = []
    for l in candidates:
        offres = sorted(par_ligne[l.id], key=prix_reference)
        for o in offres:
            o["prix_reference_ht"] = prix_reference(o)
        resultat.append({
            "ligne_id": str(l.id), "libelle": l.libelle, "quantite": l.quantite, "unite": l.unite,
            "prix_actuel": l.prix_unitaire_centimes / 100, "offres": offres,
        })
    return {"lignes": resultat, "internet": etat_internet, "coef_marge": coef(e)}
