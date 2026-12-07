"""Rédaction d'un devis à partir de la dictée et des documents de l'artisan.

1. Recherche des extraits utiles (une recherche par élément dicté + une sur l'ensemble).
2. Le modèle rédige les lignes et indique pour chaque prix l'extrait d'où il vient.
3. Le CODE vérifie chaque prix dans son extrait, normalise la TVA et calcule les totaux.
   Un prix introuvable n'est jamais gardé en silence : la ligne passe « à vérifier ».
"""
import re
import uuid

from sqlalchemy.orm import Session

from app.services import embeddings, llm, rag

EXTRAITS_MAX = 10
LIGNES_MAX = 40
TAUX_TVA = (5.5, 10.0, 20.0)

SYSTEME = """Tu prépares le brouillon d'un devis pour un artisan du bâtiment, à partir de sa dictée \
et d'extraits numérotés de SES documents (catalogue, tarifs, anciens devis, CGV).

Règles :
1. "lignes" = UNIQUEMENT les travaux et fournitures que la dictée cite, plus la pose de ces fournitures \
si ses tarifs la facturent à part. Rien d'autre : pas de ligne pour un travail que la dictée ne cite pas.
2. Un prix ne vient JAMAIS de toi. prix_unitaire = prix HT recopié tel quel d'un extrait, \
"source" = numéro de cet extrait. Si aucun extrait ne donne le prix : prix_unitaire 0 et source null.
3. Quantités : celles dictées ; sinon 1. Une dimension (« 120 par 90 ») n'est PAS une quantité.
4. Libellés courts et professionnels, avec la référence produit si elle existe.
5. Client, adresse et délai : UNIQUEMENT ceux de la dictée, jamais ceux d'un extrait (un ancien devis parle \
d'un AUTRE client). Chaîne vide s'ils ne sont pas dictés. "delai" = date ou durée dictée (« début en avril »).
6. "suggestions" : au plus 3 postes qu'un ANCIEN DEVIS de l'artisan contient pour un chantier semblable \
et que la dictée ne cite pas. Jamais dans "lignes". Pas de prix.
7. taux_tva : 10 pour des travaux dans un logement de plus de 2 ans, 5.5 pour une rénovation énergétique, 20 sinon.

Exemple. Extraits : [1] « REC-120 Receveur extra-plat 120x90 blanc u 389,00 € » ; \
[2] « Pose receveur | forfait | 150 » ; [3] ancien devis : « Kit étanchéité SPEC 1 u 145,00 € ».
Dictée : « Douche chez Mme Roux, receveur 120 par 90. »
Réponse : {"titre": "Douche – receveur extra-plat", "client": "Mme Roux", "adresse": "", "delai": "", \
"lignes": [{"libelle": "Receveur extra-plat 120x90 blanc (REC-120)", "quantite": 1, "unite": "u", "prix_unitaire": 389, "source": 1}, \
{"libelle": "Pose du receveur", "quantite": 1, "unite": "forfait", "prix_unitaire": 150, "source": 2}], \
"suggestions": [{"libelle": "Kit étanchéité SPEC", "raison": "présent dans un ancien devis de douche"}], "taux_tva": 10}

Réponds uniquement avec le JSON demandé."""

SCHEMA = {
    "type": "object",
    "properties": {
        "titre": {"type": "string"},
        "client": {"type": "string"},
        "adresse": {"type": "string"},
        "delai": {"type": "string"},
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
    "required": ["titre", "client", "adresse", "delai", "lignes", "suggestions", "taux_tva"],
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
    ajouter(rag.rechercher(db, entreprise_id, dictee, k=4))
    # Les anciens devis servent aux suggestions : on en garde toujours un peu
    ajouter(rag.rechercher(db, entreprise_id, dictee, k=2, categories=["ancien_devis"]))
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


# Mots trop généraux pour dire qu'une ligne « parle » d'un élément dicté
GENERIQUES = frozenset(
    "pose poser fourniture fournitures forfait main oeuvre travaux travail installation mise place "
    "ensemble lot blanc extra plat fixe neuf neuve compris hors chantier prestation "
    "remplacement remplacer creation refection renovation reprise changement".split()
)


DIMENSION = re.compile(r"\d+(?:[.,]\d+)?\s*(?:x|par|sur)\s*\d+(?:[.,]\d+)?")


def racines(texte: str) -> set[str]:
    """Débuts de mots utiles (5 lettres) : « vitrée » et « vitre », « dépose » et « déposé » se rejoignent."""
    return {m[:5] for m in embeddings.mots(texte) if len(m) >= 3 and not m.isdigit() and m not in GENERIQUES}


# Morceaux de dictée qui ne sont pas des travaux : client, lieu, date
AUTRE_QUE_TRAVAUX = re.compile(
    r"\s*(?:chez|pour|a|au|aux|client|debut|fin|demarrage|livraison|delai|date)\b"
    r"|.*\b(?:janvier|fevrier|mars|avril|mai|juin|juillet|aout|septembre|octobre|novembre|decembre"
    r"|semaines?|jours?|mois|urgent)\b"
)
# Une pièce seule (« salle de bain ») situe le chantier, ce n'est pas un travail
PIECES = "salle bain eau cuisine wc toilettes buanderie chambre garage cave sous sol maison appartement logement etage"

CIVILITES = {"madame": "Madame", "mme": "Mme", "monsieur": "Monsieur", "m": "M.", "mr": "M.",
             "mademoiselle": "Mademoiselle", "mlle": "Mlle"}
CLIENT_DICTE = re.compile(
    r"\b(madame|mme|monsieur|mr|mademoiselle|mlle|m)\.?\s+([a-zà-ÿ][a-zà-ÿ'-]+)",
    re.IGNORECASE,
)


def _majuscule(mot: str) -> str:
    return "-".join(p[:1].upper() + p[1:] for p in mot.split("-"))


def joli_client(nom: str) -> str:
    """« madame dupont » → « Madame Dupont » ; un nom déjà écrit avec des majuscules est gardé."""
    mots = nom.strip().split()
    if not mots:
        return ""
    civ = CIVILITES.get(mots[0].lower().rstrip("."))
    if civ:
        mots[0] = civ
    reste = [
        m if any(c.isupper() for c in m) or ((i or civ) and m in {"de", "du", "des", "d'"}) else _majuscule(m)
        for i, m in enumerate(mots[1 if civ else 0:])
    ]
    return " ".join(mots[:1] + reste if civ else reste)


def client_dicte(dictee: str) -> str:
    """Le client nommé dans la dictée (« chez madame Dupont »), ou rien."""
    m = CLIENT_DICTE.search(dictee)
    if not m:
        return ""
    # « chez Mme Roux à Aucamville » : le nom de famille seul
    return joli_client(f"{m.group(1)} {m.group(2).split()[0]}")


def _dicte(valeur: str, dictee: str) -> str:
    """Garde la valeur seulement si ses mots ont été dits (le modèle recopie parfois un ancien devis)."""
    valeur = valeur.strip()
    if not valeur:
        return ""
    mots_dits = set(embeddings.mots(dictee))
    mots = [m for m in embeddings.mots(valeur) if m not in CIVILITES and len(m) >= 2]
    if not mots or not all(m in mots_dits for m in mots):
        return ""
    return joli_client(valeur) if CLIENT_DICTE.match(valeur) else valeur[:1].upper() + valeur[1:]


def _libelle_dicte(element: str) -> str:
    texte = re.sub(r"^(?:un|une|le|la|les|des|du|de|d'|l')\s*", "", element.strip(), flags=re.IGNORECASE)
    return (texte[:1].upper() + texte[1:])[:200]


def _est_suggestion(libelle: str) -> bool:
    return embeddings.normaliser(libelle).lstrip().startswith(("suggestion", "option", "en option"))


def _sans_prefixe(libelle: str) -> str:
    return libelle.split(":", 1)[1].strip() if ":" in libelle else libelle


def verifier(brut: dict, extraits: list[dict], dictee: str = "") -> dict:
    """Transforme la réponse du modèle en devis sûr.

    - chaque prix doit figurer dans l'extrait cité ;
    - une ligne qui ne correspond à rien de dicté, ou une quantité jamais dite, est « à vérifier » ;
    - une suggestion n'est gardée que si un ANCIEN DEVIS de l'artisan la contient ;
    - le total ne compte que les prix vérifiés ; le reste est chiffré à part.
    """
    racines_dictee = racines(dictee)
    # Quantités dites : les nombres de la dictée, sauf ceux des dimensions (« 120 par 90 », « 120x90 »)
    nombres_dictee = nombres(DIMENSION.sub(" ", embeddings.normaliser(dictee)))
    lignes: list[dict] = []
    vus: set[str] = set()
    candidates = list(brut.get("suggestions") or [])

    for l in (brut.get("lignes") or [])[:LIGNES_MAX]:
        if not isinstance(l, dict) or not str(l.get("libelle", "")).strip():
            continue
        libelle = str(l["libelle"]).strip()[:200]
        if _est_suggestion(libelle):  # le modèle a mis une suggestion dans les lignes
            candidates.append({"libelle": _sans_prefixe(libelle), "raison": ""})
            continue
        cle = embeddings.normaliser(libelle)
        if cle in vus:
            continue
        vus.add(cle)

        quantite = _nombre(l.get("quantite"), 1.0)
        quantite = quantite if quantite > 0 else 1.0
        prix = round(max(_nombre(l.get("prix_unitaire")), 0.0), 2)
        source_num = l.get("source")
        extrait = None
        if isinstance(source_num, (int, float)) and not isinstance(source_num, bool) and 1 <= int(source_num) <= len(extraits):
            extrait = extraits[int(source_num) - 1]

        if prix == 0:
            statut, remarque = "a_completer", "Prix introuvable dans vos documents."
        elif extrait is None:
            statut, remarque = "a_verifier", "Prix sans source : à vérifier."
        elif prix not in nombres(extrait["contenu"]):
            statut, remarque = "a_verifier", "Ce prix n'apparaît pas dans l'extrait cité : à vérifier."
        elif racines_dictee and not (racines(libelle) & racines_dictee):
            statut, remarque = "a_verifier", "Non cité dans la dictée : à confirmer."
        elif quantite != 1 and round(quantite, 2) not in nombres_dictee:
            statut, remarque = "a_verifier", "Quantité non dictée : à vérifier."
        else:
            statut, remarque = "ok", None

        lignes.append(
            {
                "libelle": libelle,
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

    # Suggestions : seulement ce qu'un ancien devis contient, et pas déjà dans les lignes
    anciens = [e for e in extraits if e.get("categorie") == "ancien_devis"]
    racines_lignes = set().union(*(racines(l["libelle"]) for l in lignes)) if lignes else set()
    suggestions, deja = [], set()
    for s in candidates:
        if not isinstance(s, dict):
            continue
        libelle = _sans_prefixe(str(s.get("libelle", "")).strip())[:200]
        r = racines(libelle)
        if not r or r & racines_lignes or r & racines_dictee or frozenset(r) in deja:
            continue
        # au moins la moitié de ses mots-clés dans un même ancien devis
        seuil = max(1, -(-len(r) // 2))
        origine = next((e for e in anciens if len(r & racines(e["contenu"])) >= seuil), None)
        if origine is None:
            continue
        deja.add(frozenset(r))
        suggestions.append({"libelle": libelle, "raison": f"Présent dans « {origine['nom']} »"})
        if len(suggestions) == 3:
            break

    # Client, adresse, délai : seulement ce qui a été dit (jamais le client d'un ancien devis)
    client = _dicte(str(brut.get("client") or ""), dictee) or client_dicte(dictee)
    adresse = _dicte(str(brut.get("adresse") or ""), dictee)
    delai = _dicte(str(brut.get("delai") or ""), dictee)
    titre = str(brut.get("titre") or "Devis").strip()[:120]

    # Un élément dicté sans aucune ligne ne disparaît pas : il devient une ligne « à compléter »
    deja_dit = racines(" ".join([client, adresse, delai, titre, PIECES]))
    couverts = set().union(*(racines(l["libelle"]) for l in lignes)) if lignes else set()
    sans_client = re.sub(r"\bchez\b", ",", CLIENT_DICTE.sub(",", dictee), flags=re.IGNORECASE)
    for element in _elements(sans_client):
        r = racines(element)
        if not r or r & couverts or r <= deja_dit or AUTRE_QUE_TRAVAUX.match(embeddings.normaliser(element)):
            continue
        if len(lignes) >= LIGNES_MAX:
            break
        couverts |= r
        lignes.append({
            "libelle": _libelle_dicte(element), "quantite": 1.0, "unite": "u", "prix_unitaire": 0.0,
            "total_ht": 0.0, "statut": "a_completer",
            "remarque": "Dicté, mais aucun prix trouvé dans vos documents : à compléter.", "source": None,
        })

    taux = _nombre(brut.get("taux_tva"), 10.0)
    taux = min(TAUX_TVA, key=lambda t: abs(t - taux))
    total_ht = round(sum(l["total_ht"] for l in lignes if l["statut"] == "ok"), 2)
    total_tva = round(total_ht * taux / 100, 2)
    return {
        "titre": titre,
        "client": client[:120],
        "adresse": adresse[:200],
        "delai": delai[:200],
        "lignes": lignes,
        "suggestions": suggestions,
        "taux_tva": taux,
        "total_ht": total_ht,
        "total_tva": total_tva,
        "total_ttc": round(total_ht + total_tva, 2),
        "total_a_verifier": round(sum(l["total_ht"] for l in lignes if l["statut"] == "a_verifier"), 2),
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
    devis = verifier(brut, extraits, dictee)
    devis["moteur"] = llm.settings.llm_fournisseur
    return devis
