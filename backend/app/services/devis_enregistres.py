"""Devis enregistrés : calculs des totaux (en centimes, toujours recalculés à partir des lignes), règles appliquées
à chaque enregistrement, présentation, PDF.

Une ligne « à vérifier » ou « à compléter » n'entre pas dans le total tant que le professionnel ne l'a pas validée.
Les routes sont dans app/routers/mes_devis.py.
"""
import uuid
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.metiers import profil
from app.models import Devis, Document, Entreprise, LigneDevis, Utilisateur
from app.security import LimiteurTentatives, verifier_appartenance
from app.services import langues, pdf_devis, stockage
from app.services.devis import nombres
from app.services.entreprise import champs_manquants, valeur

StatutLigne = Literal["ok", "valide", "a_verifier", "a_completer"]
StatutDevis = Literal["brouillon", "envoye", "accepte", "refuse"]
COMPTES_DANS_LE_TOTAL = ("ok", "valide")
TauxTva = Literal[0.0, 2.1, 5.5, 10.0, 20.0]
Langue = Literal["fr", "en", "es", "de", "it", "pt"]  # les clés de langues.LANGUES


class SourceEntree(BaseModel):
    document_id: uuid.UUID | None = None
    nom: str = Field(default="", max_length=255)
    extrait: str = Field(default="", max_length=5000)


class LigneEntree(BaseModel):
    libelle: str = Field(min_length=1, max_length=200)
    quantite: float = Field(gt=0, le=100_000)
    unite: str = Field(default="u", min_length=1, max_length=12)
    prix_unitaire: float = Field(ge=0, le=1_000_000)  # euros HT
    statut: StatutLigne = "valide"
    remarque: str | None = Field(default=None, max_length=300)
    source: SourceEntree | None = None
    taux_tva: TauxTva | None = None  # vide = taux du devis


class Suggestion(BaseModel):
    libelle: str = Field(max_length=200)
    raison: str = Field(default="", max_length=300)


class DevisEntree(BaseModel):
    titre: str = Field(default="Devis", max_length=120)
    client: str = Field(default="", max_length=120)
    adresse: str = Field(default="", max_length=200)
    client_email: EmailStr | None = None
    delai: str = Field(default="", max_length=200)
    taux_tva: TauxTva = 10.0
    mention_exoneration: str = Field(default="", max_length=200)
    lignes: list[LigneEntree] = Field(default_factory=list, max_length=100)
    suggestions: list[Suggestion] = Field(default_factory=list, max_length=10)
    langue: Langue | None = None  # langue du client (PDF bilingue) ; vide = inchangée


class Creation(DevisEntree):
    dictee: str = Field(default="", max_length=8000)


class Modification(DevisEntree):
    statut: StatutDevis = "brouillon"


class SourceSortie(BaseModel):
    document_id: str | None
    nom: str
    extrait: str


class LigneSortie(BaseModel):
    id: str
    libelle: str
    quantite: float
    unite: str
    prix_unitaire: float
    total_ht: float
    taux_tva: float | None  # taux choisi pour cette ligne ; vide = taux du devis
    taux_applique: float  # taux réellement appliqué (0 en franchise)
    statut: StatutLigne
    remarque: str | None
    source: SourceSortie | None


class DetailTva(BaseModel):
    taux: float
    base_ht: float
    tva: float


class Totaux(BaseModel):
    total_ht: float
    total_tva: float
    detail_tva: list[DetailTva]  # un élément par taux (au moins un)
    total_ttc: float
    total_a_verifier: float
    a_revoir: int


class DevisResume(Totaux):
    id: str
    numero: str
    titre: str
    client: str
    statut: StatutDevis
    created_at: datetime
    updated_at: datetime


class DevisDetail(DevisResume):
    adresse: str
    client_email: str | None
    delai: str
    dictee: str
    taux_tva: float
    mention_exoneration: str
    franchise_tva: bool  # entreprise non assujettie : TVA à 0, mention de l'art. 293 B du CGI
    envoye_le: datetime | None
    envoye_a: str | None
    relance_le: datetime | None  # relance automatique envoyée au client
    lien_actif: bool  # un lien d'acceptation en ligne est valable
    signe_le: datetime | None
    signe_par: str | None
    refuse_le: datetime | None
    refus_motif: str | None
    a_completer_avant_envoi: list[str]  # vide quand le PDF peut partir
    langue: str  # fr = PDF en français seul ; sinon PDF bilingue
    traduction_complete: bool  # tous les textes saisis ont leur traduction (sinon ils restent en français seul)
    lignes: list[LigneSortie]
    suggestions: list[Suggestion]


def centimes(euros: float) -> int:
    return int(Decimal(str(euros)).quantize(Decimal("0.01"), ROUND_HALF_UP) * 100)


def total_ligne(l: LigneDevis) -> int:
    return int((Decimal(str(l.quantite)) * l.prix_unitaire_centimes).quantize(Decimal("1"), ROUND_HALF_UP))


def taux_applique(d: Devis) -> float:
    """Taux par défaut du devis (0 en franchise)."""
    return 0.0 if d.entreprise and d.entreprise.franchise_tva else d.taux_tva


def taux_ligne(d: Devis, l: LigneDevis) -> float:
    if d.entreprise and d.entreprise.franchise_tva:
        return 0.0
    return d.taux_tva if l.taux_tva is None else l.taux_tva


def detail_tva(montants: list[tuple[float, int]], taux_defaut: float) -> tuple[list[DetailTva], int]:
    """[(taux, total HT de la ligne en centimes)] → TVA par taux (arrondie par taux), et TVA totale en centimes."""
    bases: dict[float, int] = {}
    for taux, ht in montants:
        bases[taux] = bases.get(taux, 0) + ht
    if not bases:
        bases[taux_defaut] = 0
    detail, total = [], 0
    for taux in sorted(bases):
        tva = int((Decimal(bases[taux]) * Decimal(str(taux)) / 100).quantize(Decimal("1"), ROUND_HALF_UP))
        detail.append(DetailTva(taux=taux, base_ht=bases[taux] / 100, tva=tva / 100))
        total += tva
    return detail, total


def totaux(d: Devis) -> Totaux:
    comptees = [l for l in d.lignes if l.statut in COMPTES_DANS_LE_TOTAL]
    ht = sum(total_ligne(l) for l in comptees)
    detail, tva = detail_tva([(taux_ligne(d, l), total_ligne(l)) for l in comptees], taux_applique(d))
    return Totaux(
        total_ht=ht / 100,
        total_tva=tva / 100,
        detail_tva=detail,
        total_ttc=(ht + tva) / 100,
        total_a_verifier=sum(total_ligne(l) for l in d.lignes if l.statut == "a_verifier") / 100,
        a_revoir=sum(1 for l in d.lignes if l.statut not in COMPTES_DANS_LE_TOTAL),
    )


def resume(d: Devis) -> DevisResume:
    return DevisResume(
        id=str(d.id), numero=d.numero, titre=d.titre, client=d.client_nom, statut=d.statut,
        created_at=d.created_at, updated_at=d.updated_at, **totaux(d).model_dump(),
    )


def detail(d: Devis) -> DevisDetail:
    lignes = [
        LigneSortie(
            id=str(l.id), libelle=l.libelle, quantite=l.quantite, unite=l.unite,
            prix_unitaire=l.prix_unitaire_centimes / 100, total_ht=total_ligne(l) / 100,
            taux_tva=l.taux_tva, taux_applique=taux_ligne(d, l), statut=l.statut, remarque=l.remarque,
            source=SourceSortie(
                document_id=str(l.source_document_id) if l.source_document_id else None,
                nom=l.source_nom or "", extrait=l.source_extrait or "",
            ) if l.source_nom else None,
        )
        for l in d.lignes
    ]
    return DevisDetail(
        **resume(d).model_dump(), adresse=d.client_adresse, client_email=d.client_email, delai=d.delai or "",
        dictee=d.dictee, taux_tva=d.taux_tva, mention_exoneration=d.mention_exoneration or "",
        franchise_tva=bool(d.entreprise.franchise_tva),
        envoye_le=d.envoye_le, envoye_a=d.envoye_a, a_completer_avant_envoi=problemes(d),
        lien_actif=bool(d.lien_empreinte and d.lien_expire_le and not d.signe_le
                        and _utc(d.lien_expire_le) > datetime.now(timezone.utc)),
        relance_le=d.relance_le, signe_le=d.signe_le, signe_par=d.signe_par, refuse_le=d.refuse_le, refus_motif=d.refus_motif,
        lignes=lignes, suggestions=[Suggestion(**s) for s in (d.suggestions or [])],
        langue=langues.valide(d.langue),
        traduction_complete=all(t in (d.traductions or {}) for t in textes_a_traduire(d)) if langues.valide(d.langue) != "fr" else True,
    )


def textes_a_traduire(d: Devis) -> list[str]:
    """Textes saisis qui apparaissent sur le PDF (les intitulés fixes sont traduits dans services/langues.py)."""
    e = d.entreprise
    textes = [d.titre, d.delai or "", d.mention_exoneration or "", *(l.libelle for l in d.lignes)]
    textes.append(valeur(e, "conditions_paiement") or "")
    if profil(valeur(e, "metier")).dechets:
        textes.append(valeur(e, "gestion_dechets") or "")
    return [t.strip() for t in textes if t and t.strip()]


def traduire(d: Devis) -> None:
    """Complète les traductions des textes saisis (appel au modèle de langage pour ceux qui manquent)."""
    d.traductions, _ = langues.completer(d.traductions, textes_a_traduire(d), d.langue)


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def problemes(d: Devis) -> list[str]:
    """Ce qui empêche d'envoyer un devis conforme (vide = prêt)."""
    liste = []
    if not d.client_nom.strip():
        liste.append("Nom du client")
    if not d.lignes:
        liste.append("Au moins une ligne")
    revoir = sum(1 for l in d.lignes if l.statut not in COMPTES_DANS_LE_TOTAL)
    if revoir:
        liste.append(f"{revoir} ligne{'s' if revoir > 1 else ''} à revoir (prix à valider ou à saisir)")
    if not d.entreprise.franchise_tva and not (d.mention_exoneration or "").strip() and any(
        taux_ligne(d, l) == 0 for l in d.lignes if l.statut in COMPTES_DANS_LE_TOTAL
    ):
        liste.append("Mention d'exonération de TVA (ligne à 0 %)")
    manquants = champs_manquants(d.entreprise)
    if manquants:
        liste.append("Mon entreprise : " + ", ".join(manquants))
    return liste


def _statut_ligne(entree: LigneEntree, prix: int, extrait: str) -> StatutLigne:
    """Le navigateur propose un statut ; le serveur le corrige si besoin."""
    if prix == 0:
        return "a_completer"
    if entree.statut == "ok":
        # « vérifié » seulement si le prix figure toujours dans l'extrait source ; sinon c'est le professionnel qui l'a changé
        return "ok" if extrait and round(prix / 100, 2) in nombres(extrait) else "valide"
    if entree.statut == "a_completer":
        return "valide"  # un prix a été saisi
    return entree.statut


def appliquer(d: Devis, data: DevisEntree, db: Session, user: Utilisateur) -> None:
    d.titre = data.titre.strip() or "Devis"
    d.client_nom = data.client.strip()
    d.client_adresse = data.adresse.strip()
    d.client_email = str(data.client_email) if data.client_email else None
    d.delai = data.delai.strip() or None
    d.taux_tva = float(data.taux_tva)
    d.mention_exoneration = data.mention_exoneration.strip() or None
    d.suggestions = [s.model_dump() for s in data.suggestions if s.libelle.strip()]
    if data.langue:
        d.langue = data.langue
    d.lignes.clear()
    db.flush()
    for i, l in enumerate(data.lignes):
        prix = centimes(l.prix_unitaire)
        source = l.source if l.source and l.source.nom else None
        document_id = None
        if source and source.document_id:
            doc = db.get(Document, source.document_id)
            # une source ne peut pas pointer vers le document d'une autre entreprise
            document_id = doc.id if doc and doc.entreprise_id == user.entreprise_id else None
        extrait = source.extrait if source else ""
        statut_ligne = _statut_ligne(l, prix, extrait)
        d.lignes.append(
            LigneDevis(
                position=i,
                libelle=l.libelle.strip(),
                quantite=round(l.quantite, 3),
                unite=l.unite.strip() or "u",
                prix_unitaire_centimes=prix,
                taux_tva=None if l.taux_tva is None or float(l.taux_tva) == float(data.taux_tva) else float(l.taux_tva),
                statut=statut_ligne,
                remarque=None if statut_ligne in COMPTES_DANS_LE_TOTAL else l.remarque,
                source_document_id=document_id,
                source_nom=source.nom if source else None,
                source_extrait=extrait or None,
            )
        )


def prochain_numero(db: Session, entreprise_id: uuid.UUID) -> str:
    annee = datetime.now(timezone.utc).year
    prefixe = f"D-{annee}-"
    numeros = db.scalars(
        select(Devis.numero).where(Devis.entreprise_id == entreprise_id, Devis.numero.like(f"{prefixe}%"))
    ).all()
    suivant = max((int(n.removeprefix(prefixe)) for n in numeros if n.removeprefix(prefixe).isdigit()), default=0) + 1
    return f"{prefixe}{suivant:03d}"


def sans_ids(contenu: dict) -> dict:
    return {**contenu, "lignes": [{k: v for k, v in l.items() if k != "id"} for l in contenu["lignes"]]}


def charger(db: Session, devis_id: uuid.UUID, user: Utilisateur) -> Devis:
    d = db.get(Devis, devis_id)
    verifier_appartenance(d, user)
    return d


envois = LimiteurTentatives(max_echecs=30, fenetre=60 * 60)  # 30 envois par heure et par entreprise


def pdf_du_devis(d: Devis, apercu: list[str] | None = None) -> bytes:
    e: Entreprise = d.entreprise
    logo = None
    if e.logo and stockage.chemin_absolu(e.logo).exists():
        logo = stockage.chemin_absolu(e.logo).read_bytes()
    return pdf_devis.generer(d, e, totaux(d), logo, valeur, total_ligne, taux_ligne, apercu=apercu,
                             langue=langues.Bilingue(d.langue, d.traductions))


def nom_fichier_pdf(d: Devis) -> str:
    return f"Devis-{d.numero}.pdf"


class Envoi(BaseModel):
    email: EmailStr
    message: str = Field(default="", max_length=3000)
    copie: bool = True  # copie à le professionnel
