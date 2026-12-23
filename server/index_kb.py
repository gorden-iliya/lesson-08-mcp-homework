"""
Load the IT knowledge base into PostgreSQL + pgvector.

Run once:

    docker compose up -d        # start the database.
    python server/index_kb.py   # embed the 15 articles and store them.

Safe to re-run: ON CONFLICT updates an article instead of duplicating it.
"""

from contextlib import closing
import rag

def main() -> None:
    docs = [(p.stem, p.read_text(encoding="utf-8")) for p in sorted(rag.KB_DIR.glob("*.md"))]
    # opens a db connection
    with closing(rag.connect()) as conn:
        # creates a db cursor to execute SQL command. 
        # it's a control structure to bridge between the Python code and the PostgreSQL DB
        with conn.cursor() as cur:
            for i, (article, text) in enumerate(docs, start=1):
                cur.execute(
                    "INSERT INTO kb_articles (article, text, embedding) "
                    "VALUES (%s, %s, %s::vector) "
                    "ON CONFLICT (article) DO UPDATE "
                    # EXCLUDED is a special PostgreSQL table reference that 
                    # represents new values that would have been inserted
                    "SET text = EXCLUDED.text, embedding = EXCLUDED.embedding",
                    (article, text, rag.to_pgvector(rag.embed_text(text))),
                )
                print(f"    embedded {i}/{len(docs)}: {article}")
        conn.commit()
    print(f"kb_articles now holds {rag.warm_index()} articles.")

if __name__ == "__main__":
    main()