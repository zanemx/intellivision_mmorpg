"""Beta-tester PINs for the web player (see docs/PROTOCOL.md, /v1/pin).

A PIN is eight digits handed to one tester. It signs a browser in as that
tester's player; `python beta_pins.py` creates, lists and revokes them.
"""
import secrets
import time
from hashlib import sha256

PIN_DIGITS = 8
FAILURE_WINDOW = 60.0      # seconds
FAILURE_LIMIT = 20         # wrong PINs per window, realm-wide
_failures: list[float] = []


def pin_hash(pin: str) -> bytes:
    return sha256(b"paralellia-pin:" + pin.encode("ascii")).digest()


def throttled(now: float | None = None) -> bool:
    now = time.time() if now is None else now
    _failures[:] = [t for t in _failures if now - t < FAILURE_WINDOW]
    return len(_failures) >= FAILURE_LIMIT


def redeem(db, pin: str) -> str | None:
    """The token for this PIN's player, or None (and a counted failure)."""
    row = db.execute("UPDATE beta_pins SET last_used = now() WHERE pin_hash = %s RETURNING token",
                     (pin_hash(pin),)).fetchone()
    if row is None:
        _failures.append(time.time())
        return None
    return row[0]


def create(db, label: str) -> str:
    """A new player with a fresh token and a new unique PIN; returns the PIN."""
    token = secrets.token_hex(16)
    player = db.execute("INSERT INTO players (token_hash) VALUES (%s) RETURNING player_id",
                        (sha256(token.encode("ascii")).digest(),)).fetchone()[0]
    while True:
        pin = f"{secrets.randbelow(10 ** PIN_DIGITS):0{PIN_DIGITS}d}"
        inserted = db.execute("INSERT INTO beta_pins (pin_hash, player_id, token, label) VALUES (%s,%s,%s,%s)"
                              " ON CONFLICT (pin_hash) DO NOTHING RETURNING player_id",
                              (pin_hash(pin), player, token, label)).fetchone()
        if inserted:
            return pin


def revoke(db, label: str) -> bool:
    """Forget the PIN and rotate the player's token so signed-in browsers stop working."""
    row = db.execute("DELETE FROM beta_pins WHERE label = %s RETURNING player_id", (label,)).fetchone()
    if row is None:
        return False
    db.execute("UPDATE players SET token_hash = %s WHERE player_id = %s",
               (sha256(secrets.token_hex(16).encode("ascii")).digest(), row[0]))
    return True
