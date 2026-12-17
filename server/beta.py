"""Browser beta keys. Keep the original digest format for existing accounts."""
import re
import secrets
import time
from hashlib import sha256

FAILURE_WINDOW = 60.0
FAILURE_LIMIT = 20
_failures: list[float] = []


def key_hash(key: str) -> bytes:
    return sha256(b"paralellia-pin:" + key.encode("ascii")).digest()


def throttled(now: float | None = None) -> bool:
    now = time.time() if now is None else now
    _failures[:] = [t for t in _failures if now - t < FAILURE_WINDOW]
    return len(_failures) >= FAILURE_LIMIT


def redeem(db, key: str) -> str | None:
    row = db.execute("""UPDATE beta_pins SET last_used = now()
                        WHERE pin_hash = %s AND revoked_at IS NULL RETURNING token""",
                     (key_hash(key),)).fetchone()
    if row is None:
        _failures.append(time.time())
        return None
    return row[0]


def testers(db):
    rows = db.execute("""
        SELECT b.label, b.last_used, b.revoked_at, b.revision,
               array_agg(c.name ORDER BY c.name) FILTER (WHERE c.name IS NOT NULL)
        FROM beta_pins b LEFT JOIN characters c USING (player_id)
        GROUP BY b.pin_hash ORDER BY lower(b.label)
    """)
    return [dict(label=label, last_used=used, revoked_at=revoked, revision=revision, heroes=heroes or [])
            for label, used, revoked, revision, heroes in rows]


def _fresh_key(db):
    # All issuers serialize the active + retired check in the same transaction.
    while True:
        key = f"{secrets.randbelow(100_000_000):08d}"
        digest = key_hash(key)
        if not db.execute("""SELECT 1 FROM beta_pins WHERE pin_hash = %s
                             UNION ALL SELECT 1 FROM retired_beta_keys WHERE key_hash = %s""",
                          (digest, digest)).fetchone():
            return key


def issue(db, labels: list[str]) -> dict[str, str]:
    labels = [s.strip() for s in labels]
    if not 1 <= len(labels) <= 100 or any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._'-]{0,39}", s)
                                         for s in labels):
        raise ValueError("Enter 1–100 tester names, each up to 40 characters. Start with a letter or digit.")
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(784222)")
        keys = {}
        for label in labels:
            if db.execute("SELECT 1 FROM beta_pins WHERE lower(label) = lower(%s)", (label,)).fetchone():
                raise ValueError(f"{label} already exists. Choose a different name or regenerate its key.")
            token = secrets.token_hex(16)
            player = db.execute("INSERT INTO players (token_hash) VALUES (%s) RETURNING player_id",
                                (sha256(token.encode()).digest(),)).fetchone()[0]
            key = _fresh_key(db)
            db.execute("INSERT INTO beta_pins (pin_hash, player_id, token, label) VALUES (%s,%s,%s,%s)",
                       (key_hash(key), player, token, label))
            keys[label] = key
        return keys


def change(db, label: str, *, regenerate: bool, revision: int | None = None) -> dict[str, str]:
    """Invalidate all browsers, preserving the original player and heroes."""
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(784222)")
        row = db.execute("""SELECT player_id, pin_hash, revision, revoked_at FROM beta_pins
                            WHERE lower(label) = lower(%s) FOR UPDATE""", (label,)).fetchone()
        if not row or (revision is not None and revision != row[2]) or (row[3] and not regenerate):
            raise ValueError("Tester missing or changed. Refresh the list and try again.")
        player, old_hash, _, revoked = row
        if not revoked:
            db.execute("INSERT INTO retired_beta_keys VALUES (%s)", (old_hash,))
        token = secrets.token_hex(16)
        db.execute("UPDATE players SET token_hash = %s WHERE player_id = %s",
                   (sha256(token.encode()).digest(), player))
        if regenerate:
            key = _fresh_key(db)
            db.execute("""UPDATE beta_pins SET pin_hash = %s, token = %s, revoked_at = NULL,
                          revision = revision + 1 WHERE player_id = %s""", (key_hash(key), token, player))
            return {label: key}
        # A longer, random placeholder cannot match a key even on an older server.
        db.execute("""UPDATE beta_pins SET pin_hash = %s, token = '', revoked_at = now(),
                      revision = revision + 1 WHERE player_id = %s""", (secrets.token_bytes(33), player))
        return {}
