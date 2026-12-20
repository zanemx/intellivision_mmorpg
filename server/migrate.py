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

        # Bootstrap once under the migration lock. A config change must never
        # promote an existing account or silently create another owner.
        owner = os.getenv("INTV_DASHBOARD_OWNER_EMAIL", "").strip().lower()
        if owner and os.getenv("INTV_GOOGLE_CLIENT_ID"):
            db.execute("""INSERT INTO dashboard_staff(email, role)
                          SELECT %s, 'owner'
                          WHERE NOT EXISTS (SELECT 1 FROM dashboard_staff WHERE role='owner')""",
                       (owner,))


if __name__ == "__main__":
    migrate()
