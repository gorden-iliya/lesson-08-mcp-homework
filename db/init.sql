-- Runs once, when the Postgres volume is first created.
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS kb_articles (
    article     TEXT PRIMARY KEY,       -- file name without .md, e.g. 'vpn_access'
    text        TEXT NOT NULL,          -- the full article
    embedding   VECTOR(1024) NOT NULL   -- Titan Text Embedding v2, normalized
);

-- HNSW = approximate nearest-neighbour index; vector_cosine_ops last <=> use it.
CREATE INDEX IF NOT EXISTS kb_articles_embedding_hnsw
    ON kb_articles USING hnsw (embedding vector_cosine_ops);