"""Rédaction d'un devis à partir de la dictée et des documents de l'artisan.

1. Recherche des extraits utiles (une recherche par élément dicté + une sur l'ensemble).
2. Le modèle rédige les lignes et indique pour chaque prix l'extrait d'où il vient.
3. Le CODE vérifie chaque prix dans son extrait, normalise la TVA et calcule les totaux.
   Un prix introuvable n'est jamais gardé en silence : la ligne passe « à vérifier ».
"""
import re
import uuid

from sqlalchemy.orm import Session

from app.services import llm, rag

EXTRAITS_MAX = 14
LIGNES_MAX = 40
TAUX_TVA = (5.5, 10.0, 20.0)

SYSTEME = """Tu prépares le brouillon d'un devis pour un artisan du bâtiment, à partir de sa dictée \
et d'extraits numérotés de SES documents (catalogue, tarifs, anciens devis, CGV).

Règles :
1. Un prix ne vient JAMAIS de toi. Chaque prix_unitaire est un prix HT recopié tel quel d'un extrait, \
et "source" est le numéro de cet extrait. Si aucun extrait ne donne le prix, mets prix_unitaire à 0 et source à null.
2. Une ligne par fourniture ou prestation dictée. Si ses tarifs facturent la pose à part, ajoute la ligne de pose.
3. Quantités : celles dictées, sinon 1. Unités : u, m², ml, h, forfait, lot.
4. Libellés courts et professionnels, comme dans ses anciens devis, avec la référence produit si elle existe.
5. N'invente ni client ni adresse : chaîne vide s'ils ne sont pas dictés.
6. "suggestions" : au plus 4 postes que ses anciens devis contiennent pour un chantier semblable mais que \
la dictée n'a pas cités (ex. évacuation des gravats). Sans prix.
7. taux_tva : 10 pour des travaux dans un logement de plus de 2 ans, 5.5 pour une rénovation énergétique, 20 sinon.
8. Réponds uniquement avec le JSON demandé."""

SCHEMA = {
    "type": "object",
    "properties": {
        "titre": {"type": "string"},
        "client": {"type": "string"},
        "adresse": {"type": "string"},
        "lignes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "libelle": {"type": "string"},
                    "quantite": {"type": "number"},
                    "unite": {"type": "string"},
                    "prix_unitaire": {"type": "number"},
                    "source": {"type": ["integer", "null"]},
                },
                "required": ["libelle", "quantite", "unite", "prix_unitaire", "source"],
            },
        },
        "suggestions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"libelle": {"type": "string"}, "raison": {"type": "string"}},
                "required": ["libelle", "raison"],
            },
        },
        "taux_tva": {"type": "number"},
    },
    "required": ["titre", "client", "adresse", "lignes", "suggestions", "taux_tva"],
}


# ---------- 1. Recherche des extraits ----------

def _elements(dictee: str) -> list[str]:
    """Découpe la dictée en éléments (« receveur 120 par 90 », « paroi vitrée »…)."""
    morceaux = re.split(r"[.,;:\n]|\b(?:et|puis|avec|plus)\b", dictee, flags=re.IGNORECASE)
    return [m.strip() for m in morceaux if m and len(m.strip()) >= 4]


def extraits_utiles(db: Session, entreprise_id: uuid.UUID, dictee: str) -> list[dict]:
    resultats: list[dict] = []
    vus: set[tuple] = set()

    def ajouter(liste: list[dict]):
        for r in liste:
            cle = (r["document_id"], r["contenu"])
            if cle not in vus and len(resultats) < EXTRAITS_MAX:
                vus.add(cle)
                resultats.append(r)

    for element in _elements(dictee)[:10]:
        ajouter(rag.rechercher(db, entreprise_id, element, k=2))
    ajouter(rag.rechercher(db, entreprise_id, dictee, k=6))
    return resultats


# ---------- 3. Vérifications par le code ----------

NOMBRE_GROUPE = re.compile(r"\d{1,3}(?:[   ]\d{3})+(?:[.,]\d{1,2})?")  # 1 240,00
NOMBRE = re.compile(r"\d+(?:[.,]\d{1,2})?")  # 389,00 / 390


def nombres(texte: str) -> set[float]:
    """Tous les montants d'un texte : « 1 240,00 € », « 389.00 », « 390 »."""
    resultat = set()
    # Les deux lectures : « 2 160,00 » peut être « 2160 » ou « 2 » puis « 160 »
    for m in NOMBRE_GROUPE.findall(texte) + NOMBRE.findall(texte):
        brut = re.sub(r"[   ]", "", m).replace(",", ".")
        try:
            resultat.add(round(float(brut), 2))
        except ValueError:
            pass
    return resultat


def _nombre(valeur, defaut: float = 0.0) -> float:
    try:
        n = float(valeur)
    except (TypeError, ValueError):
        return defaut
    return n if n == n and abs(n) != float("inf") else defaut


def verifier(brut: dict, extraits: list[dict]) -> dict:
    """Transforme la réponse du modèle en devis sûr : prix contrôlés, TVA autorisée, totaux calculés."""
    lignes = []
    for l in (brut.get("lignes") or [])[:LIGNES_MAX]:
        if not isinstance(l, dict) or not str(l.get("libelle", "")).strip():
            continue
        quantite = _nombre(l.get("quantite"), 1.0)
        quantite = quantite if quantite > 0 else 1.0
        prix = round(max(_nombre(l.get("prix_unitaire")), 0.0), 2)
        source_num = l.get("source")
        extrait = None
        if isinstance(source_num, (int, float)) and 1 <= int(source_num) <= len(extraits):
            extrait = extraits[int(source_num) - 1]

        if prix == 0:
            statut, remarque = "a_completer", "Prix introuvable dans vos documents."
        elif extrait is None:
            statut, remarque = "a_verifier", "Prix sans source : à vérifier."
        elif prix not in nombres(extrait["contenu"]):
            statut, remarque = "a_verifier", "Ce prix n'apparaît pas dans l'extrait cité : à vérifier."
        else:
            statut, remarque = "ok", None

        lignes.append(
            {
                "libelle": str(l["libelle"]).strip()[:200],
                "quantite": round(quantite, 2),
                "unite": (str(l.get("unite") or "u").strip() or "u")[:12],
                "prix_unitaire": prix,
                "total_ht": round(quantite * prix, 2),
                "statut": statut,
                "remarque": remarque,
                "source": (
                    {"document_id": str(extrait["document_id"]), "nom": extrait["nom"], "extrait": extrait["contenu"]}
                    if extrait and statut != "a_completer"
                    else None
                ),
            }
        )

    taux = _nombre(brut.get("taux_tva"), 10.0)
    taux = min(TAUX_TVA, key=lambda t: abs(t - taux))
    total_ht = round(sum(l["total_ht"] for l in lignes), 2)
    total_tva = round(total_ht * taux / 100, 2)
    suggestions = [
        {"libelle": str(s.get("libelle", "")).strip()[:200], "raison": str(s.get("raison", "")).strip()[:300]}
        for s in (brut.get("suggestions") or [])[:4]
        if isinstance(s, dict) and str(s.get("libelle", "")).strip()
    ]
    return {
        "titre": str(brut.get("titre") or "Devis").strip()[:120],
        "client": str(brut.get("client") or "").strip()[:120],
        "adresse": str(brut.get("adresse") or "").strip()[:200],
        "lignes": lignes,
        "suggestions": suggestions,
        "taux_tva": taux,
        "total_ht": total_ht,
        "total_tva": total_tva,
        "total_ttc": round(total_ht + total_tva, 2),
        "a_revoir": sum(1 for l in lignes if l["statut"] != "ok"),
    }


# ---------- Ensemble ----------

def rediger(db: Session, entreprise_id: uuid.UUID, dictee: str) -> dict:
    extraits = extraits_utiles(db, entreprise_id, dictee)
    numerotes = "\n\n".join(
        f"[{i}] {e['nom']}{' · ' + e['contexte'] if e['contexte'] and e['contexte'] != e['nom'] else ''}\n{e['contenu']}"
        for i, e in enumerate(extraits, 1)
    ) or "(aucun document)"
    message = f"EXTRAITS DES DOCUMENTS DE L'ARTISAN :\n\n{numerotes}\n\nCHANTIER DICTÉ :\n{dictee.strip()}"
    brut = llm.appeler_json(SYSTEME, message, SCHEMA)
    devis = verifier(brut, extraits)
    devis["moteur"] = llm.settings.llm_fournisseur
    return devis
