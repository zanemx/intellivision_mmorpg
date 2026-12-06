"""Apply ordered, transactional realm migrations."""
import os
from pathlib import Path

import psycopg


def migrate():
    with psycopg.connect(os.environ["INTV_DATABASE_URL"]) as db:
        db.execute("SELECT pg_advisory_xact_lock(784221)")
        db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY)")
        applied = {row[0] for row in db.execute("SELECT version FROM schema_migrations")}
        for script in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
            if script.name not in applied:
                db.execute(script.read_text())
                db.execute("INSERT INTO schema_migrations VALUES (%s)", (script.name,))


if __name__ == "__main__":
    migrate()
