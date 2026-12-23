import uuid
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint, Uuid
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def maintenant() -> datetime:
    return datetime.now(timezone.utc)


class Entreprise(Base):
    __tablename__ = "entreprises"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    nom: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)

    # Informations légales imprimées sur les devis (toutes facultatives en base : remplies dans « Mon entreprise »)
    forme_juridique: Mapped[str | None] = mapped_column(String(40), nullable=True)  # EI, SARL, SAS...
    capital: Mapped[str | None] = mapped_column(String(40), nullable=True)
    adresse: Mapped[str | None] = mapped_column(String(200), nullable=True)
    code_postal: Mapped[str | None] = mapped_column(String(10), nullable=True)
    ville: Mapped[str | None] = mapped_column(String(100), nullable=True)
    telephone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    email_contact: Mapped[str | None] = mapped_column(String(254), nullable=True)
    siret: Mapped[str | None] = mapped_column(String(14), nullable=True)
    immatriculation: Mapped[str | None] = mapped_column(String(80), nullable=True)  # « RM 123 456 789 Toulouse »
    tva_intracom: Mapped[str | None] = mapped_column(String(20), nullable=True)
    franchise_tva: Mapped[bool | None] = mapped_column(Boolean, nullable=True)  # art. 293 B du CGI
    assurance_nom: Mapped[str | None] = mapped_column(String(120), nullable=True)
    assurance_coordonnees: Mapped[str | None] = mapped_column(String(200), nullable=True)
    assurance_contrat: Mapped[str | None] = mapped_column(String(60), nullable=True)
    assurance_zone: Mapped[str | None] = mapped_column(String(120), nullable=True)
    mediateur_nom: Mapped[str | None] = mapped_column(String(120), nullable=True)
    mediateur_site: Mapped[str | None] = mapped_column(String(200), nullable=True)
    validite_jours: Mapped[int | None] = mapped_column(Integer, nullable=True)
    devis_gratuit: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    conditions_paiement: Mapped[str | None] = mapped_column(String(300), nullable=True)
    gestion_dechets: Mapped[str | None] = mapped_column(String(400), nullable=True)
    logo: Mapped[str | None] = mapped_column(String(300), nullable=True)  # chemin relatif au dossier de stockage
    delai_paiement_jours: Mapped[int | None] = mapped_column(Integer, nullable=True)  # échéance des factures (30 par défaut)
    metier: Mapped[str | None] = mapped_column(String(20), nullable=True)  # batiment | comptabilite | juridique | autre (app/metiers.py)
    metier_precision: Mapped[str | None] = mapped_column(String(80), nullable=True)  # « paysagiste » pour « autre »
    clients_particuliers: Mapped[bool | None] = mapped_column(Boolean, nullable=True)  # médiateur et rétractation
    relances_auto: Mapped[bool | None] = mapped_column(Boolean, nullable=True)  # relancer factures et devis sans réponse
    # Abonnement (app/formules.py) : choisi par l'entreprise (Stripe, plus tard) ou offert par l'administrateur
    formule: Mapped[str] = mapped_column(String(20), default="decouverte", server_default="decouverte")
    formule_offerte: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())  # gratuit à vie
    suspendue_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    suspension_motif: Mapped[str | None] = mapped_column(String(300), nullable=True)
    demarrage_masque: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())  # démarrage guidé fermé
    # Prix fournisseurs : coefficient appliqué au prix d'achat (1,30 = +30 %) et fournisseurs suivis
    coef_marge: Mapped[float | None] = mapped_column(Float, nullable=True)
    fournisseurs: Mapped[list | None] = mapped_column(JSON, nullable=True)

    utilisateurs: Mapped[list["Utilisateur"]] = relationship(back_populates="entreprise", cascade="all, delete-orphan")
    documents: Mapped[list["Document"]] = relationship(back_populates="entreprise", cascade="all, delete-orphan")
    devis: Mapped[list["Devis"]] = relationship(back_populates="entreprise", cascade="all, delete-orphan")
    factures: Mapped[list["Facture"]] = relationship(back_populates="entreprise", cascade="all, delete-orphan")
    invitations: Mapped[list["Invitation"]] = relationship(cascade="all, delete-orphan", overlaps="entreprise")


class Utilisateur(Base):
    __tablename__ = "utilisateurs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    entreprise_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    # hash Argon2 ; vide pour un compte créé avec Google / Microsoft, tant qu'aucun mot de passe n'est défini
    mot_de_passe: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Adresse prouvée (code reçu par e-mail, Google, invitation, lien de réinitialisation). Sans elle, pas de
    # session, pas de rattachement à Google et pas d'administration : personne ne réserve l'adresse d'un autre.
    email_verifie_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    role: Mapped[str] = mapped_column(String(20), default="employe")  # patron | employe
    totp_secret: Mapped[str | None] = mapped_column(String(255), nullable=True)  # chiffré (Fernet)
    totp_actif: Mapped[bool] = mapped_column(Boolean, default=False)  # = double authentification active
    methode_2fa: Mapped[str | None] = mapped_column(String(10), nullable=True)  # "app" (QR code) | "email"
    email_2fa: Mapped[str | None] = mapped_column(String(320), nullable=True)  # adresse qui reçoit les codes
    # Preuve d'acceptation des conditions générales (date et version du texte)
    conditions_acceptees_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    conditions_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)

    entreprise: Mapped[Entreprise] = relationship(back_populates="utilisateurs")
    sessions: Mapped[list["SessionAppareil"]] = relationship(back_populates="utilisateur", cascade="all, delete-orphan")
    codes_email: Mapped[list["CodeEmail"]] = relationship(cascade="all, delete-orphan")
    identites: Mapped[list["IdentiteExterne"]] = relationship(back_populates="utilisateur", cascade="all, delete-orphan")


class IdentiteExterne(Base):
    """Compte Google ou Microsoft lié à un utilisateur (connexion SSO)."""

    __tablename__ = "identites_externes"
    __table_args__ = (UniqueConstraint("fournisseur", "sujet"), UniqueConstraint("utilisateur_id", "fournisseur"))

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    fournisseur: Mapped[str] = mapped_column(String(20))  # google | microsoft
    sujet: Mapped[str] = mapped_column(String(255))  # identifiant stable du compte chez le fournisseur
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)  # pour l'affichage seulement
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)

    utilisateur: Mapped["Utilisateur"] = relationship(back_populates="identites")


class SessionAppareil(Base):
    """Une connexion sur un appareil (écran « Appareils connectés »)."""

    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    appareil: Mapped[str | None] = mapped_column(String(300), nullable=True)
    ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    derniere_activite: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    revoquee: Mapped[bool] = mapped_column(Boolean, default=False)

    utilisateur: Mapped[Utilisateur] = relationship(back_populates="sessions")


class CodeEmail(Base):
    """Code à 6 chiffres envoyé par e-mail. On ne stocke que son empreinte (HMAC), jamais le code."""

    __tablename__ = "codes_email"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    but: Mapped[str] = mapped_column(String(20))  # activation | connexion | action | reinitialisation
    email: Mapped[str] = mapped_column(String(320))
    empreinte: Mapped[str] = mapped_column(String(64))
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    tentatives: Mapped[int] = mapped_column(Integer, default=0)
    utilise: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)


class Document(Base):
    """Document fourni par le professionnel (catalogue, tarifs, ancien devis, CGV...).

    Le fichier d'origine est stocké sur disque sous un nom généré (jamais le nom envoyé),
    le texte extrait est gardé en base pour le RAG.
    """

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    entreprise_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), index=True)
    ajoute_par_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True)
    nom: Mapped[str] = mapped_column(String(255))  # nom d'origine, pour l'affichage uniquement
    categorie: Mapped[str] = mapped_column(String(20))  # tarifs | fournisseur | ancien_devis | legal | autre
    extension: Mapped[str] = mapped_column(String(10))
    taille: Mapped[int] = mapped_column(Integer)  # octets
    empreinte: Mapped[str] = mapped_column(String(64), index=True)  # SHA-256, pour repérer les doublons
    chemin: Mapped[str] = mapped_column(String(500))  # relatif au dossier de stockage
    texte: Mapped[str | None] = mapped_column(Text, nullable=True)
    nb_caracteres: Mapped[int] = mapped_column(Integer, default=0)
    nb_morceaux: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)  # passages indexés pour la recherche
    version_index: Mapped[str | None] = mapped_column(String(200), nullable=True)  # découpage + modèle utilisés
    statut: Mapped[str] = mapped_column(String(20))  # pret | vide | erreur
    message: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)

    entreprise: Mapped[Entreprise] = relationship(back_populates="documents")
    morceaux: Mapped[list["Morceau"]] = relationship(back_populates="document", cascade="all, delete-orphan")


class Morceau(Base):
    """Passage d'un document, avec son vecteur (embedding), pour la recherche (RAG).

    Le vecteur est stocké en octets (float32) : ça marche avec SQLite comme avec PostgreSQL.
    Passer sur une colonne pgvector indexée quand une entreprise dépassera ~100 000 passages.
    """

    __tablename__ = "morceaux"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    entreprise_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    contexte: Mapped[str] = mapped_column(String(500))  # ex. "Catalogue 2026.pdf · Page 1"
    contenu: Mapped[str] = mapped_column(Text)
    vecteur: Mapped[bytes] = mapped_column(LargeBinary)

    document: Mapped[Document] = relationship(back_populates="morceaux")


class Devis(Base):
    """Devis enregistré : créé depuis le brouillon de l'IA, puis modifié par le professionnel.

    Les montants sont en centimes (entiers) : pas d'erreur d'arrondi des nombres à virgule.
    Les totaux ne sont pas stockés, ils sont recalculés à partir des lignes (services/devis_enregistres.py).
    """

    __tablename__ = "devis"
    __table_args__ = (UniqueConstraint("entreprise_id", "numero"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    entreprise_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), index=True)
    auteur_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True)
    numero: Mapped[str] = mapped_column(String(20))  # D-2026-001, suit l'ordre de création dans l'entreprise
    statut: Mapped[str] = mapped_column(String(20), default="brouillon")  # brouillon | envoye | accepte | refuse
    titre: Mapped[str] = mapped_column(String(120))
    client_nom: Mapped[str] = mapped_column(String(120), default="")
    client_adresse: Mapped[str] = mapped_column(String(200), default="")
    client_email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    delai: Mapped[str | None] = mapped_column(String(200), nullable=True)  # « Début en mars, 3 jours de travaux »
    envoye_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    envoye_a: Mapped[str | None] = mapped_column(String(254), nullable=True)
    relance_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # une seule relance
    # Acceptation en ligne : lien secret (seule son empreinte est gardée) et preuve de l'acceptation
    lien_empreinte: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lien_expire_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    signe_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    signe_par: Mapped[str | None] = mapped_column(String(120), nullable=True)
    signe_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    signe_appareil: Mapped[str | None] = mapped_column(String(300), nullable=True)
    refuse_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    refus_motif: Mapped[str | None] = mapped_column(String(500), nullable=True)
    dictee: Mapped[str] = mapped_column(Text, default="")  # ce que le professionnel a dit, pour mémoire
    taux_tva: Mapped[float] = mapped_column(Float, default=10.0)  # taux par défaut des lignes : 0 | 2.1 | 5.5 | 10 | 20
    # Obligatoire dès qu'une ligne est à 0 % sans franchise : « Exonération de TVA, article 261-4-4° du CGI »…
    mention_exoneration: Mapped[str | None] = mapped_column(String(200), nullable=True)
    suggestions: Mapped[list] = mapped_column(JSON, default=list)  # [{"libelle", "raison"}]
    # Langue du client : le PDF est bilingue (français + cette langue) ; traductions des textes saisis {français: traduction}
    langue: Mapped[str] = mapped_column(String(5), default="fr", server_default="fr")
    traductions: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, onupdate=maintenant)

    entreprise: Mapped[Entreprise] = relationship(back_populates="devis")
    lignes: Mapped[list["LigneDevis"]] = relationship(
        back_populates="devis", cascade="all, delete-orphan", order_by="LigneDevis.position"
    )


class LigneDevis(Base):
    """Ligne d'un devis. statut : d'où vient le prix et s'il est fiable.

    ok         : prix trouvé dans un document et vérifié par le code
    valide     : prix saisi ou confirmé par le professionnel
    a_verifier : proposé par l'IA mais douteux (hors total tant qu'il n'est pas validé)
    a_completer: pas de prix
    """

    __tablename__ = "lignes_devis"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    devis_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("devis.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    libelle: Mapped[str] = mapped_column(String(200))
    quantite: Mapped[float] = mapped_column(Float, default=1.0)
    unite: Mapped[str] = mapped_column(String(12), default="u")
    prix_unitaire_centimes: Mapped[int] = mapped_column(Integer, default=0)  # HT
    taux_tva: Mapped[float | None] = mapped_column(Float, nullable=True)  # vide = taux du devis
    statut: Mapped[str] = mapped_column(String(12), default="valide")
    remarque: Mapped[str | None] = mapped_column(String(300), nullable=True)
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    source_nom: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_extrait: Mapped[str | None] = mapped_column(Text, nullable=True)

    devis: Mapped[Devis] = relationship(back_populates="lignes")


class Facture(Base):
    """Facture émise à partir d'un devis. Une facture émise ne se modifie ni ne se supprime (obligation légale) :
    tout ce qu'elle affiche est figé à l'émission (lignes, totaux, informations de l'entreprise et du client).

    Trois types, dans la même numérotation continue (F-2026-0001, F-2026-0002…) :
    - facture : la facture du devis (déduit les acomptes déjà facturés) ;
    - acompte : un pourcentage du devis, facturé avant les travaux ;
    - avoir : annule une facture ou un acompte (montants négatifs).
    """

    __tablename__ = "factures"
    __table_args__ = (UniqueConstraint("entreprise_id", "numero"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    entreprise_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), index=True)
    devis_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("devis.id", ondelete="SET NULL"), nullable=True, index=True)
    numero: Mapped[str] = mapped_column(String(20))
    type: Mapped[str] = mapped_column(String(10), default="facture")  # facture | acompte | avoir
    pourcentage: Mapped[float | None] = mapped_column(Float, nullable=True)  # acompte : part du devis
    facture_origine_id: Mapped[uuid.UUID | None] = mapped_column(  # avoir : la facture annulée
        ForeignKey("factures.id", ondelete="SET NULL"), nullable=True, index=True
    )
    motif: Mapped[str | None] = mapped_column(String(300), nullable=True)  # avoir
    # facture : acomptes déduits [{"numero", "date", "ttc_centimes"}] et reste à payer
    acomptes_deduits: Mapped[list | None] = mapped_column(JSON, nullable=True)
    reste_a_payer_centimes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    statut: Mapped[str] = mapped_column(String(12), default="emise")  # emise | payee
    date_emission: Mapped[date] = mapped_column(Date)
    date_execution: Mapped[date] = mapped_column(Date)  # date de fin des travaux
    date_echeance: Mapped[date] = mapped_column(Date)
    date_paiement: Mapped[date | None] = mapped_column(Date, nullable=True)
    devis_numero: Mapped[str] = mapped_column(String(20), default="")
    titre: Mapped[str] = mapped_column(String(120))
    client_nom: Mapped[str] = mapped_column(String(120))
    client_adresse: Mapped[str] = mapped_column(String(200), default="")
    client_email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    client_siren: Mapped[str | None] = mapped_column(String(14), nullable=True)  # client professionnel
    taux_tva: Mapped[float] = mapped_column(Float)  # taux par défaut du devis (0 en franchise)
    mention_exoneration: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # [{"libelle", "quantite", "unite", "prix_unitaire_centimes", "total_centimes", "taux_tva"}]
    lignes: Mapped[list] = mapped_column(JSON)
    total_ht_centimes: Mapped[int] = mapped_column(Integer)
    total_tva_centimes: Mapped[int] = mapped_column(Integer)
    total_ttc_centimes: Mapped[int] = mapped_column(Integer)
    emetteur: Mapped[dict] = mapped_column(JSON)  # informations de l'entreprise au jour de l'émission
    langue: Mapped[str] = mapped_column(String(5), default="fr", server_default="fr")  # copiée du devis, figée
    traductions: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # figées à l'émission
    envoye_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    envoye_a: Mapped[str | None] = mapped_column(String(254), nullable=True)
    relances: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # relances de paiement envoyées
    relance_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    # PDF archivé à l'émission (fichier figé : un nouveau logo ou une nouvelle version de Dicto ne le change pas),
    # avec son empreinte SHA-256 ; version « acquittée » archivée au paiement. facturx : XML Factur-X joint ou non.
    pdf_chemin: Mapped[str | None] = mapped_column(String(300), nullable=True)
    pdf_empreinte: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pdf_acquitte_chemin: Mapped[str | None] = mapped_column(String(300), nullable=True)
    facturx: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    entreprise: Mapped[Entreprise] = relationship(back_populates="factures")


class Invitation(Base):
    """Invitation d'un employé par le patron : lien à usage unique valable 7 jours (seule son empreinte est gardée)."""

    __tablename__ = "invitations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    entreprise_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(320))
    empreinte: Mapped[str] = mapped_column(String(64))
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    utilisee: Mapped[bool] = mapped_column(Boolean, default=False)
    invite_par_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)

    entreprise: Mapped[Entreprise] = relationship()


class JournalAdmin(Base):
    """Trace de chaque action de l'administrateur de Dicto (qui, quoi, sur qui, quand). Jamais modifiée."""

    __tablename__ = "journal_admin"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    admin_email: Mapped[str] = mapped_column(String(320))  # gardé même si le compte disparaît
    action: Mapped[str] = mapped_column(String(40))
    entreprise_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True, index=True)  # sans clé étrangère : la trace survit
    detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, index=True)


class PrixInternet(Base):
    """Cache des prix relevés sur internet pour un article (24 h), partagé : ce sont des prix publics,
    et seule la désignation de l'article est envoyée, jamais le client ni le devis."""

    __tablename__ = "prix_internet"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    cle: Mapped[str] = mapped_column(String(64), index=True)  # empreinte de l'article et des fournisseurs
    article: Mapped[str] = mapped_column(String(200))
    offres: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, index=True)


class RecherchePrix(Base):
    """Recherches internet faites par une entreprise : sert au quota mensuel de sa formule."""

    __tablename__ = "recherches_prix"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    entreprise_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), index=True)
    nb_articles: Mapped[int] = mapped_column(Integer, default=0)
    nb_recherches: Mapped[int] = mapped_column(Integer, default=0)  # recherches web facturées par Mistral
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
