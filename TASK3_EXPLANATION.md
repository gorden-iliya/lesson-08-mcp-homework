# Task 3: Serve real vector retrieval through the same tool (PostgreSQL + pgvector in Docker)

> **Design change:** the README asks for the Lesson 7 OpenSearch Serverless collection.
> This design uses **PostgreSQL with the pgvector extension, running locally in Docker**,
> instead. The lesson is the same: swap the retrieval engine behind `search_knowledge_base`
> and show that no MCP client notices. Mention the substitution in your write-up.

## The goal
Right now `search_knowledge_base` runs on a **local FAISS index**: at every startup the server embeds the 15 IT KB articles into memory and searches them there. Task 3 swaps that engine for a **real, persistent vector database**: PostgreSQL + pgvector in a Docker container.

**The rule:** only the engine changes.
- The tool's name, arguments and docstring in `server.py` stay the same.
- `search_kb(query)` in `rag.py` keeps the same signature and returns the same shape: `[{"article", "score", "text"}]`.
- `agent.py` doesn't change.

**The point (the README's last question):** this shows where the MCP boundary sits. The agent sees only a tool's name, description and input schema, and gets back JSON. Whatever is behind that (FAISS, pgvector, OpenSearch) is hidden. You can swap the backend and no client notices.

```
agent.py ──MCP──► server.py: search_knowledge_base(query)   ◄── unchanged
                        │
                        ▼
                  rag.py: search_kb(query)                   ◄── same signature + return shape
                        │
          before:  FAISS in memory (rebuilt every start)
          after:   PostgreSQL + pgvector in Docker (loaded once, persists in a volume)
```

## Why pgvector (compared with OpenSearch)
| | OpenSearch Serverless | PostgreSQL + pgvector (Docker) |
|---|---|---|
| Where it runs | AWS, managed | Your machine, one container |
| Cost and setup | Collection, IAM, data access policy | `docker compose up -d` |
| Auth | AWS SigV4 (the `401` problem) | Username and password |
| Search | k-NN query DSL | Plain SQL: `ORDER BY embedding <=> query` |
| Write visibility | A few seconds' delay | Visible immediately after commit |
| Embeddings | Titan on Bedrock | Titan on Bedrock (unchanged) |

Embeddings still come from **Titan on Bedrock**. Only the store changes. The index and the query must use the same embedding model, and both use `rag.embed_text()`.

## Step 0: Prerequisites
- **Docker Desktop** is installed (Docker 27.2, Compose v2.29).
- **Port 5432 is taken** by another container (`loans-db-1`), so the homework database uses **host port 5433**.
- **Python driver:** `psycopg2` 2.9.10 is already installed. Add `psycopg2-binary` to `requirements.txt` so the dependency is recorded. No `pgvector` Python package is needed: vectors are sent as text (`'[0.1, 0.2, ...]'`) and cast with `::vector` in SQL.

## Step 1: Run Postgres with pgvector in Docker
Add a `docker-compose.yml` at the project root:
- Image **`pgvector/pgvector:0.8.0-pg17`**: PostgreSQL 17 with pgvector preinstalled. It's the image your Postgres book uses.
- Port `5433:5432`, a named volume so the data survives restarts, and a health check.
- Mount `db/init.sql` into `/docker-entrypoint-initdb.d/`. Postgres runs it automatically the **first time** the volume is created.

Start it with `docker compose up -d`, and stop it with `docker compose down`. Adding `-v` to the stop command also deletes the data.

## Step 2: Create the schema (`db/init.sql`)
```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS kb_articles (
    article    TEXT PRIMARY KEY,        -- file name without .md, e.g. 'vpn_access'
    text       TEXT NOT NULL,           -- the full article
    embedding  VECTOR(1024) NOT NULL    -- Titan v2, normalized
);

CREATE INDEX IF NOT EXISTS kb_articles_embedding_hnsw
    ON kb_articles USING hnsw (embedding vector_cosine_ops);
```
- `VECTOR(1024)` matches Titan's output size. A vector of the wrong size is rejected.
- **HNSW** is the same approximate-search algorithm OpenSearch uses. With only 15 rows, Postgres may scan the table instead of using the index. That's correct and fast; the index matters at scale.
- `vector_cosine_ops` lets the `<=>` (cosine distance) operator use the index.

## Step 3: Configuration (`.env`)
Add one connection string, with no secrets in the code:
```
KB_DATABASE_URL=postgresql://novaops:novaops@localhost:5433/novaops_kb
```
The same user, password and database name go in `docker-compose.yml`. They're local development credentials only. The lab's SQLite employee database is unaffected; it stays in memory.

## Step 4: Load the IT KB articles (once, not at every start)
Write a small script, `server/index_kb.py`:
1. Read `data/it_kb/*.md`.
2. Embed each article **whole** with `rag.embed_text()`, the same as the lab, since the articles are short.
3. Insert with **`INSERT ... ON CONFLICT (article) DO UPDATE`**, so the script can be re-run safely and updates edited articles instead of duplicating them.
4. Print the row count. It should be 15.

This is a **separate one-off step**. The lab rebuilt FAISS at every start; Postgres keeps the data in its volume, so you load it once and the server only reads.

## Step 5: Rewrite `rag.py`
| Function | Before (FAISS) | After (pgvector) |
|---|---|---|
| `embed_text()` | Titan | Same, unchanged |
| `_index()` | Embed 15 articles into FAISS | Replaced by a connection helper (`_conn()`, opened once) |
| `warm_index()` | Build the index, return 15 | `SELECT count(*) FROM kb_articles`. If it's 0 or the table is missing, fail with "run `python server/index_kb.py` first" |
| `search_kb(query, k=3)` | FAISS search | Embed the query, run one SQL query, map each row to `{article, score, text}` |

The search query:
```sql
SELECT article, text, 1 - (embedding <=> %s::vector) AS score
FROM kb_articles
ORDER BY embedding <=> %s::vector
LIMIT %s;
```
- `<=>` is **cosine distance** (0 means identical). `1 - distance` is **cosine similarity**, the **same number FAISS returned**, because Titan vectors are normalized. So the scores should match the FAISS version almost exactly. (OpenSearch would have reported `1 + similarity` instead.)
- Always pass the query vector as a **parameter** (`%s`), never by pasting it into the SQL string.
- `faiss` and `numpy` are no longer imported by `rag.py`.

## Step 6 (optional): Metadata filtering
The README makes this optional. With Postgres it's just a `WHERE` clause. For example, store each article's "Related Systems" header in a `TEXT[]` column and filter with `WHERE 'Okta' = ANY(related_systems)`. I'd skip it for now: plain vector search behaves like the FAISS version, which keeps the comparison clean.

## Step 7: Test without the agent
| Check | Expected |
|---|---|
| `docker compose ps` | the container is `healthy` |
| `python server/index_kb.py` | 15 rows; running it again still gives 15 |
| `warm_index()` | 15 |
| `search_kb("I can't connect to the VPN")` | `vpn_access` first |
| `search_kb("reset my MFA")` | `mfa_reset` first |
| Each result's keys | exactly `article`, `score`, `text` |
| Compared with FAISS on the same queries | the same top articles and nearly identical scores |
| Container stopped | `search_kb` raises a clear connection error (proves it really reads from Postgres) |

## Step 8: Test end to end and prove the boundary
1. Start Postgres (`docker compose up -d`), then the server. The server should start much faster, because there's no more embedding at startup.
2. Run `python agent.py "How do I get VPN access?"`. It should call `search_knowledge_base` and answer from the VPN article.
3. **Prove the answer came from Postgres:** stop the container and ask again. The tool now returns an error to the agent. Start it again and it works.
4. **Prove nothing else changed:** `git diff --stat` should list only `server/rag.py`, the new files (`docker-compose.yml`, `db/init.sql`, `server/index_kb.py`) and `requirements.txt`. `server.py`'s tool and `agent.py` should be unchanged.

## Step 9: Re-run the eval
Run `python eval/eval.py`. The KB cases (KB_PASSWORD, CONFUSABLE_MFA, CONFUSABLE_PASSWORD, VAGUE_CANT_LOGIN) should score as before.

## Step 10: Commit
Commit `server/rag.py`, `docker-compose.yml`, `db/init.sql`, `server/index_kb.py` and `requirements.txt`, plus a short write-up of the MCP boundary point and the OpenSearch → pgvector substitution. Don't commit `.env`; it's already ignored.

---

## Decisions (locked in)
| # | Decision | Choice | Why |
|---|---|---|---|
| 1 | Host port | **5433** | 5432 is already used by another container (`loans-db-1`) |
| 2 | Driver | **`psycopg2`**, vectors sent as text and cast with `::vector` | Already installed; no `pgvector` Python package needed |
| 3 | Loading | **A separate `server/index_kb.py` script**, run once | The server only reads; loading is an explicit step you can re-run safely |
| 4 | Optional metadata filtering | **Skipped for now** | Plain vector search matches the FAISS behaviour, so before and after compare cleanly |

## Verified before printing the code
The code was tested against a throwaway `pgvector/pgvector:0.8.0-pg17` container (since deleted):
- An empty table gives "kb_articles is empty. Load it with: python server/index_kb.py".
- `index_kb.py` loads 15 rows, and running it again still gives 15.
- `search_kb` returns exactly the keys `article`, `score`, `text`.
- **Same results as FAISS, to the third decimal:**

  | Query | FAISS (before) | pgvector (after) |
  |---|---|---|
  | "I can't connect to the VPN" | vpn_access 0.314, okta_device_change 0.132, webex_login_issue 0.13 | identical |
  | "reset my MFA" | mfa_reset 0.695, password_reset 0.352, okta_device_change 0.166 | identical |
- With the container stopped, `search_kb` raises "Can't reach the KB database. Start it with: docker compose up -d".
