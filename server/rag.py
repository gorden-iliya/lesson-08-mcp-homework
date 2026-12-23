"""
The RAG tool's engine - now backed by PostgreSQL + pgvector.

Exercise 3 kept the KB in an in-memory FAISS index rebuilt at every start. This
version reads from a persistent vector database: PostgreSQL with the pgvector
extension, running in Docker (docker-compose.yml). the articles are embedded and loaded ONCE by index_kb.py;
the server only reads.

The public interface is unchanged - search_kb(query, k) still 
returns [{article, score, text}] - so server.py's tool and the agent don't change. that is
the MCP boundary: clients see the tool, never the engine behind it.

Each KB article is short, so it's embedded whole as a single row.
Titan returns normalized vectors, so 1 - cosine distance is the same score FAISS reported.

"""

import json
import os
from contextlib import closing
from pathlib import Path

import boto3
import psycopg2
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv())

KB_DIR = Path(__file__).resolve().parent.parent / "data" / "it_kb"
REGION = os.environ.get("AWS_REGION", "us-east-1")
EMBED_MODEL_ID = os.environ.get("BEDROCK_EMBEDDING_MODEL_ID", "amazon.titan-embed-text-v2:0")
EMBED_DIM = 1024
TOP_K = 3
KB_DATABASE_URL = os.environ.get("KB_DATABASE_URL")

_bedrock = boto3.client("bedrock-runtime", region_name=REGION)

def embed_text(text: str) -> list[float]:
    """
    One Titan embedding call. normalize=True so cosine distance is meaningful.
    The stored rows and the query must use the SAME model.
    """
    resp = _bedrock.invoke_model(
        modelId=EMBED_MODEL_ID,
        body=json.dumps({"inputText": text, "dimensions": EMBED_DIM, "normalize": True})
    )
    return json.loads(resp["body"].read())["embedding"]

def to_pgvector(vec: list[float]) -> str:
    """
    pgvector accepts a vector as text like '[0.1, 0.2, ...]' cast with ::vector,
    so no extra Python package is needed.
    """
    return json.dumps(vec)

def connect():
    """
    Open a new connection. One per call keeps it simple and survives the 
    container being restarted, a busy server would use a connection pool.
    """
    if not KB_DATABASE_URL:
        raise RuntimeError("Set KB_DATABASE_URL in .env")
    try:
        return psycopg2.connect(KB_DATABASE_URL, connect_timeout=5)
    except psycopg2.OperationalError as e:
        raise RuntimeError(
            "can't reach the KB database. Start it with: docker compose up -d"
        ) from e

def search_kb(query: str, k: int = TOP_K) -> list[dict]:
    """
    Return the top-k KB articles most similar to `query`, best first.
    """
    qvec = to_pgvector(embed_text(query))
    with closing(connect()) as conn, conn.cursor() as cur:
        # <=> is cosine distance (0 == identical); 1 -distance = cosine similarity
        # The vector is passed as a parameter, never pasted into the SQL string.
        cur.execute(
            "SELECT article, text, 1 - (embedding <=> %s::vector) AS score "
            "FROM kb_articles ORDER BY embedding <=> %s::vector LIMIT %s",
            (qvec, qvec, k),
        )
        rows = cur.fetchall()
    return [
        {"article": article, "score": round(float(score), 3), "text": text}
        for article, text, score in rows
    ]

def warm_index() -> int:
    """
    Check the KB table is ready (called at server startup). Returns its row count.
    Nothing is built here any more - loading is index_kb.py's job.
    """
    try:
        with closing(connect()) as conn, conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM kb_articles")
            count = cur.fetchone()[0]
    except psycopg2.errors.UndefinedTable as e:
        raise RuntimeError("Table kb_articles is missing - is db/init.sql mounted?") from e
    if count == 0:
        raise RuntimeError("kb_articles is empty. Load it with: python server/index_kb.py")
    return count
