"""RAG : découpage des docs, embeddings, recherche dans pgvector."""


def decouper(texte: str, taille: int = 800, chevauchement: int = 100) -> list[str]:
    morceaux, i = [], 0
    while i < len(texte):
        morceaux.append(texte[i : i + taille])
        i += taille - chevauchement
    return morceaux


def indexer(user_id: str, nom: str, categorie: str, contenu: bytes) -> int:
    """Extrait le texte (pypdf / openpyxl), découpe, calcule les embeddings, insère dans `chunks`."""
    # TODO : extraction selon l'extension (.pdf, .xlsx)
    # TODO : embeddings + INSERT INTO chunks
    return 0


def rechercher(user_id: str, requete: str, k: int = 5) -> list[dict]:
    """Retourne les k passages les plus proches de la requête.

    SQL :
        SELECT c.contenu, d.nom
        FROM chunks c JOIN documents d ON d.id = c.document_id
        WHERE d.entreprise_id = :entreprise
        ORDER BY c.embedding <=> :embedding
        LIMIT :k
    """
    # TODO : embedding de la requête + requête ci-dessus
    return []
