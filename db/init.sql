-- Extensions PostgreSQL nécessaires.
-- Les tables sont créées par SQLAlchemy (backend/app/models.py) au démarrage de l'API.
CREATE EXTENSION IF NOT EXISTS vector;   -- embeddings pour le RAG
CREATE EXTENSION IF NOT EXISTS pgcrypto;
