from contextlib import closing
import os
from pathlib import Path
import sqlite3

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

app = FastAPI()
DB_PATH = Path(os.environ.get("INTV_DB_PATH", Path(__file__).with_name("db.sqlite3")))


def open_db() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH, timeout=5)
    try:
        with connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS launch_counter (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    total INTEGER NOT NULL CHECK (total >= 0)
                )
            """)
        return connection
    except Exception:
        connection.close()
        raise


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/launch-count", response_class=PlainTextResponse)
def get_launches() -> str:
    with closing(open_db()) as connection:
        row = connection.execute("SELECT total FROM launch_counter WHERE id = 1").fetchone()
        return str(row[0] if row else 0)


@app.post("/launch-count", response_class=PlainTextResponse)
def record_launch() -> str:
    # Read the new value as part of the atomic write, before another launch can change it.
    with closing(open_db()) as connection, connection:
        row = connection.execute("""
            INSERT INTO launch_counter (id, total) VALUES (1, 1)
            ON CONFLICT(id) DO UPDATE SET total = launch_counter.total + 1
            RETURNING total
        """).fetchone()
        return str(row[0])
