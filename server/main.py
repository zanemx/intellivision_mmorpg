from contextlib import closing
from hashlib import sha256
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Path as PathParam, Request
from fastapi.responses import PlainTextResponse

# Slots map to the ROM's 15 nonblack STIC colors, starting with yellow and cyan.
ROOM_COLORS = 15
SPAWNS = [(x, y) for y in (40, 24, 56, 8, 72) for x in (76, 88, 64, 100, 52)]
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
            connection.execute("""
                CREATE TABLE IF NOT EXISTS players (
                    player_id INTEGER PRIMARY KEY,
                    token_hash BLOB UNIQUE NOT NULL,
                    launches INTEGER NOT NULL DEFAULT 0 CHECK (launches >= 0)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS player_positions (
                    player_id INTEGER PRIMARY KEY REFERENCES players(player_id),
                    x INTEGER NOT NULL CHECK (x BETWEEN 0 AND 152),
                    y INTEGER NOT NULL CHECK (y BETWEEN 0 AND 80)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS room_presence (
                    player_id INTEGER PRIMARY KEY REFERENCES players(player_id),
                    last_seen REAL NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS player_colors (
                    player_id INTEGER PRIMARY KEY REFERENCES players(player_id),
                    slot INTEGER NOT NULL CHECK (slot BETWEEN 0 AND 14)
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


@app.post("/players", response_class=PlainTextResponse, status_code=201)
def create_player() -> PlainTextResponse:
    token = secrets.token_hex(16)
    with closing(open_db()) as connection, connection:
        connection.execute("INSERT INTO players (token_hash) VALUES (?)",
                           (sha256(token.encode("ascii")).digest(),))
    return PlainTextResponse(token, status_code=201, headers={"Cache-Control": "no-store"})


async def read_token(request: Request) -> bytes:
    # FujiNet posts the 32 ASCII bytes directly, regardless of its Content-Type.
    token = bytearray()
    async for chunk in request.stream():
        if len(token) + len(chunk) > 32:
            raise HTTPException(status_code=401, detail="Invalid player credential")
        token.extend(chunk)
    if not re.fullmatch(b"[0-9a-f]{32}", token):
        raise HTTPException(status_code=401, detail="Invalid player credential")
    return bytes(token)


def player_id(token: bytes = Depends(read_token)) -> int:
    with closing(open_db()) as connection:
        row = connection.execute(
            "SELECT player_id FROM players WHERE token_hash = ?", (sha256(token).digest(),)
        ).fetchone()
    if row:
        return row[0]
    raise HTTPException(status_code=401, detail="Unknown player credential")


@app.post("/launch-count", response_class=PlainTextResponse)
def record_launch(player: int = Depends(player_id)) -> str:
    # Read the new value as part of the atomic write, before another launch can change it.
    with closing(open_db()) as connection, connection:
        connection.execute("UPDATE players SET launches = launches + 1 WHERE player_id = ?", (player,))
        row = connection.execute("""
            INSERT INTO launch_counter (id, total) VALUES (1, 1)
            ON CONFLICT(id) DO UPDATE SET total = launch_counter.total + 1
            RETURNING total
        """).fetchone()
        return str(row[0])


def position_reply(x: int, y: int) -> str:
    # Two fixed-width decimal coordinates fit in one FujiNet mailbox read.
    return f"{x:03d}{y:03d}"


@app.post("/position", response_class=PlainTextResponse)
def load_position(player: int = Depends(player_id)) -> str:
    with closing(open_db()) as connection:
        row = connection.execute(
            "SELECT x, y FROM player_positions WHERE player_id = ?", (player,)
        ).fetchone()
    return position_reply(*(row or (76, 40)))


@app.post("/position/{x}/{y}", response_class=PlainTextResponse)
def save_position(
    x: Annotated[int, PathParam(ge=0, le=152)],
    y: Annotated[int, PathParam(ge=0, le=80)],
    player: int = Depends(player_id),
) -> str:
    with closing(open_db()) as connection, connection:
        write_position(connection, player, x, y)
    return position_reply(x, y)


def write_position(connection: sqlite3.Connection, player: int, x: int, y: int) -> None:
    connection.execute("""
        INSERT INTO player_positions (player_id, x, y) VALUES (?, ?, ?)
        ON CONFLICT(player_id) DO UPDATE SET x = excluded.x, y = excluded.y
    """, (player, x, y))


def sync_room(
    player: int, move: tuple[int, int] | None = None, *, legacy: bool = False
) -> str:
    with closing(open_db()) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        now = time.time()
        connection.execute("DELETE FROM room_presence WHERE last_seen <= ?", (now - 10,))
        others = connection.execute("""
            SELECT r.player_id, p.x, p.y, c.slot FROM room_presence AS r
            JOIN player_positions AS p ON p.player_id = r.player_id
            LEFT JOIN player_colors AS c ON c.player_id = r.player_id
            WHERE r.player_id <> ? ORDER BY r.player_id
        """, (player,)).fetchall()
        if len(others) >= ROOM_COLORS:
            if legacy:
                raise HTTPException(status_code=409, detail="Room is full")
            return "FULL"

        used = {slot for _, _, _, slot in others if slot is not None}
        # Allocate missing assignments for pre-upgrade players while holding the room lock.
        peers = []
        for peer_id, x, y, slot in others:
            if slot is None:
                slot = assign_color(connection, peer_id, used)
                used.add(slot)
            peers.append((slot, x, y))
        color = assign_color(connection, player, used)
        position = move
        if position is None:
            position = connection.execute(
                "SELECT x, y FROM player_positions WHERE player_id = ?", (player,)
            ).fetchone()
        if position is None:
            position = next(
                (x, y) for x, y in SPAWNS
                if all(abs(px - x) >= 5 or abs(py - y) >= 7 for _, px, py in peers)
            )
            write_position(connection, player, *position)
        elif move is not None:
            write_position(connection, player, *move)
        connection.execute("""
            INSERT INTO room_presence (player_id, last_seen) VALUES (?, ?)
            ON CONFLICT(player_id) DO UPDATE SET last_seen = excluded.last_seen
        """, (player, now))
    if legacy:
        return position_reply(*position) + (position_reply(*peers[0][1:]) if peers else "")
    roster = [(color, *position), *peers]
    return "".join(chr(65 + slot) + position_reply(x, y) for slot, x, y in roster)


def assign_color(connection: sqlite3.Connection, player: int, used: set[int]) -> int:
    saved = connection.execute(
        "SELECT slot FROM player_colors WHERE player_id = ?", (player,)
    ).fetchone()
    if saved and saved[0] not in used:
        return saved[0]
    # Prefer colors never assigned, then the least shared offline preference.
    counts = dict(connection.execute("SELECT slot, COUNT(*) FROM player_colors GROUP BY slot"))
    free = set(range(ROOM_COLORS)) - used
    slot = min(free, key=lambda n: (counts.get(n, 0), n))
    connection.execute("""
        INSERT INTO player_colors (player_id, slot) VALUES (?, ?)
        ON CONFLICT(player_id) DO UPDATE SET slot = excluded.slot
    """, (player, slot))
    return slot


@app.post("/v2/room", response_class=PlainTextResponse)
def room_roster(player: int = Depends(player_id)) -> str:
    return sync_room(player)


@app.post("/v2/room/{x}/{y}", response_class=PlainTextResponse)
def move_with_roster(
    x: Annotated[int, PathParam(ge=0, le=152)],
    y: Annotated[int, PathParam(ge=0, le=80)],
    player: int = Depends(player_id),
) -> str:
    return sync_room(player, (x, y))


@app.post("/room", response_class=PlainTextResponse)
def check_in(player: int = Depends(player_id)) -> str:
    return sync_room(player, legacy=True)


@app.post("/room/{x}/{y}", response_class=PlainTextResponse)
def move_in_room(
    x: Annotated[int, PathParam(ge=0, le=152)],
    y: Annotated[int, PathParam(ge=0, le=80)],
    player: int = Depends(player_id),
) -> str:
    return sync_room(player, (x, y), legacy=True)
