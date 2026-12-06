from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Path as PathParam, Request
from fastapi.responses import PlainTextResponse

from world import TRAINING_GROUNDS, TRAINING_SPAWNS, GameMap

# Slots map to the ROM's 15 nonblack STIC colors, starting with yellow and cyan.
ROOM_COLORS = 15
SPAWNS = [(x, y) for y in (40, 24, 56, 8, 72) for x in (76, 88, 64, 100, 52)]
app = FastAPI()
DB_PATH = Path(os.environ.get("INTV_DB_PATH", Path(__file__).with_name("db.sqlite3")))
REALMS_PATH = Path(os.environ.get("INTV_REALMS_PATH", Path(__file__).with_name("realms.json")))
# One character per player for now; the tables and replies already allow more.
MAX_CHARACTERS = 1
CHARACTER_NAME = re.compile(r"[A-Z][A-Z0-9]{0,7}")
REALM_NAME = re.compile(r"[A-Z0-9 ]{1,12}")
# Placeholder starting sheet from the Quicksilver character screen. The formulas
# linking these (and how race, class and gear change them) are still to be designed.
# The last five are percentages.
STARTING_STATS = {
    "health": 230, "armor": 0, "strength": 10, "agility": 10, "intelligence": 10,
    "will": 10, "stamina": 10, "damage_rate": 18, "luck": 10,
    "hit_rate": 52, "critical_strike": 2, "dodge": 12, "resist_magic": 12, "skill_chance": 10,
}
# Specialization 0 Tough, 1 Quick, 2 Wise.
SPECIALIZATION_STAT = ("strength", "agility", "intelligence")
SPECIALIZATION_BONUS = 2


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
            # Choices from the creation screen; numeric codes are listed in docs/PROTOCOL.md.
            connection.execute("""
                CREATE TABLE IF NOT EXISTS characters (
                    character_id INTEGER PRIMARY KEY,
                    player_id INTEGER NOT NULL REFERENCES players(player_id),
                    name TEXT UNIQUE NOT NULL,
                    gender INTEGER NOT NULL CHECK (gender BETWEEN 0 AND 1),
                    race INTEGER NOT NULL CHECK (race BETWEEN 0 AND 2),
                    class INTEGER NOT NULL CHECK (class BETWEEN 0 AND 2),
                    specialization INTEGER NOT NULL CHECK (specialization BETWEEN 0 AND 2),
                    level INTEGER NOT NULL DEFAULT 1 CHECK (level BETWEEN 1 AND 99),
                    health INTEGER NOT NULL,
                    armor INTEGER NOT NULL,
                    strength INTEGER NOT NULL,
                    agility INTEGER NOT NULL,
                    intelligence INTEGER NOT NULL,
                    will INTEGER NOT NULL,
                    stamina INTEGER NOT NULL,
                    damage_rate INTEGER NOT NULL,
                    luck INTEGER NOT NULL,
                    hit_rate INTEGER NOT NULL,
                    critical_strike INTEGER NOT NULL,
                    dodge INTEGER NOT NULL,
                    resist_magic INTEGER NOT NULL,
                    skill_chance INTEGER NOT NULL
                )
            """)
            connection.execute(
                "CREATE INDEX IF NOT EXISTS characters_by_player ON characters (player_id)"
            )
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
    player: int, move: tuple[int, int] | None = None, *, legacy: bool = False,
    world: GameMap | None = None,
) -> str:
    """Check a player into the shared room and return the roster.

    With a world map (the /v3 routes), moves into walls or longer than one
    step are ignored, saved positions inside walls respawn, and each record
    ends with the hero's class digit.
    """
    spawns = SPAWNS if world is None else TRAINING_SPAWNS
    with closing(open_db()) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        now = time.time()
        if world is not None:
            hero_class = first_character_class(connection, player)
            if hero_class is None:
                return "NOCHR"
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
            peers.append((slot, x, y, peer_id))
        color = assign_color(connection, player, used)
        saved = connection.execute(
            "SELECT x, y FROM player_positions WHERE player_id = ?", (player,)
        ).fetchone()
        if world is None:
            position = move or saved
        else:
            # The map is authoritative: a blocked or oversized move leaves the hero in place.
            position = saved if saved and world.walkable(*saved) else None
            if position and move and world.walkable(*move) and is_one_step(position, move):
                position = move
        if position is None:
            position = next(
                ((x, y) for x, y in spawns
                 if all(abs(px - x) >= 5 or abs(py - y) >= 7 for _, px, py, _ in peers)),
                spawns[0],
            )
        if position != saved:
            write_position(connection, player, *position)
        connection.execute("""
            INSERT INTO room_presence (player_id, last_seen) VALUES (?, ?)
            ON CONFLICT(player_id) DO UPDATE SET last_seen = excluded.last_seen
        """, (player, now))
        if world is not None:
            classes = {player: hero_class}
            for _, _, _, peer_id in peers:
                peer_class = first_character_class(connection, peer_id)
                # Heroes from older ROMs have no character; draw them with the generic sprite.
                classes[peer_id] = 9 if peer_class is None else peer_class
    if legacy:
        return position_reply(*position) + (position_reply(*peers[0][1:3]) if peers else "")
    roster = [(color, *position, player), *peers]
    if world is None:
        return "".join(chr(65 + slot) + position_reply(x, y) for slot, x, y, _ in roster)
    return "".join(
        chr(65 + slot) + position_reply(x, y) + str(classes[pid]) for slot, x, y, pid in roster
    )


def is_one_step(start: tuple[int, int], end: tuple[int, int]) -> bool:
    # One controller step moves up to four pixels on each axis, on the four-pixel grid.
    dx, dy = abs(end[0] - start[0]), abs(end[1] - start[1])
    return dx <= 4 and dy <= 4 and end[0] % 4 == 0 and end[1] % 4 == 0


def first_character_class(connection: sqlite3.Connection, player: int) -> int | None:
    row = connection.execute(
        "SELECT class FROM characters WHERE player_id = ? ORDER BY character_id LIMIT 1",
        (player,),
    ).fetchone()
    return None if row is None else row[0]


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


@app.post("/v3/room", response_class=PlainTextResponse)
def training_roster(player: int = Depends(player_id)) -> str:
    return sync_room(player, world=TRAINING_GROUNDS)


@app.post("/v3/room/{x}/{y}", response_class=PlainTextResponse)
def training_move(
    x: Annotated[int, PathParam(ge=0, le=152)],
    y: Annotated[int, PathParam(ge=0, le=80)],
    player: int = Depends(player_id),
) -> str:
    return sync_room(player, (x, y), world=TRAINING_GROUNDS)


# ---- Server list ("master list") -------------------------------------------

def load_realms() -> list[dict]:
    """Realms from realms.json, or just this server when the file is absent."""
    if not REALMS_PATH.exists():
        return [{"id": 1, "name": os.environ.get("INTV_REALM_NAME", "FINKEEP"),
                 "origin": "self"}]
    realms = json.loads(REALMS_PATH.read_text(encoding="utf-8"))
    for realm in realms:
        if not (isinstance(realm.get("id"), int) and 1 <= realm["id"] <= 99):
            raise ValueError(f"realm id must be 1-99: {realm!r}")
        if not REALM_NAME.fullmatch(realm.get("name", "")):
            raise ValueError(f"realm name must be 1-12 of A-Z, 0-9 or space: {realm!r}")
        origin = realm.get("origin", "")
        if origin != "self" and not re.fullmatch(r"https?://[a-zA-Z0-9.-]+:\d{1,5}", origin):
            raise ValueError(f"realm origin must be 'self' or scheme://host:port: {realm!r}")
    return realms[:8]


@app.post("/v3/realms", response_class=PlainTextResponse)
def list_realms() -> str:
    # Public: the ROM asks before it has a credential for any realm.
    with closing(open_db()) as connection:
        online = connection.execute(
            "SELECT COUNT(*) FROM room_presence WHERE last_seen > ?", (time.time() - 10,)
        ).fetchone()[0]
    records = []
    for realm in load_realms():
        # Only this server's own population is known; remote realms report "--".
        players = f"{min(online, 99):02d}" if realm["origin"] == "self" else "--"
        records.append(f"{realm['id']:02d}{players}{realm['name']:<12}")
    return str(len(records)) + "".join(records)


@app.post("/v3/realms/{realm_id}", response_class=PlainTextResponse)
def realm_origin(realm_id: Annotated[int, PathParam(ge=1, le=99)]) -> str:
    for realm in load_realms():
        if realm["id"] == realm_id:
            # "=" tells the ROM to keep talking to the server that sent the list.
            return "=" if realm["origin"] == "self" else realm["origin"]
    raise HTTPException(status_code=404, detail="Unknown realm")


# ---- Characters ------------------------------------------------------------

SUMMARY_COLUMNS = "character_id, name, gender, race, class, specialization, level"


def character_record(row: tuple) -> str:
    # 18 bytes: what the ROM needs for character select. Full sheets come from /armory.
    character_id, name, gender, race, hero_class, specialization, level = row
    return (f"{character_id % 10000:04d}{gender}{race}{hero_class}{specialization}"
            f"{level:02d}{name:<8}")


def character_list(connection: sqlite3.Connection, player: int) -> str:
    rows = connection.execute(
        f"SELECT {SUMMARY_COLUMNS} FROM characters WHERE player_id = ? "
        "ORDER BY character_id LIMIT 9", (player,),
    ).fetchall()
    return str(len(rows)) + "".join(character_record(row) for row in rows)


@app.post("/v3/characters", response_class=PlainTextResponse)
def list_characters(player: int = Depends(player_id)) -> str:
    with closing(open_db()) as connection:
        return character_list(connection, player)


@app.post("/v3/characters/{gender}/{race}/{hero_class}/{specialization}/{name}",
          response_class=PlainTextResponse)
def create_character(
    gender: Annotated[int, PathParam(ge=0, le=1)],
    race: Annotated[int, PathParam(ge=0, le=2)],
    hero_class: Annotated[int, PathParam(ge=0, le=2)],
    specialization: Annotated[int, PathParam(ge=0, le=2)],
    name: str,
    player: int = Depends(player_id),
) -> str:
    if not CHARACTER_NAME.fullmatch(name):
        return "BADNM"
    stats = dict(STARTING_STATS)
    stats[SPECIALIZATION_STAT[specialization]] += SPECIALIZATION_BONUS
    with closing(open_db()) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        owner = connection.execute(
            "SELECT player_id, gender, race, class, specialization FROM characters WHERE name = ?",
            (name,),
        ).fetchone()
        if owner is not None:
            # A retried request after a lost reply finds its own identical character.
            if owner == (player, gender, race, hero_class, specialization):
                return character_list(connection, player)
            return "TAKEN"
        count = connection.execute(
            "SELECT COUNT(*) FROM characters WHERE player_id = ?", (player,)
        ).fetchone()[0]
        if count >= MAX_CHARACTERS:
            return "LIMIT"
        columns = ["player_id", "name", "gender", "race", "class", "specialization", *stats]
        connection.execute(
            f"INSERT INTO characters ({', '.join(columns)}) "
            f"VALUES ({', '.join('?' * len(columns))})",
            (player, name, gender, race, hero_class, specialization, *stats.values()),
        )
        return character_list(connection, player)


GENDERS = ("Male", "Female")
RACES = ("Human", "Dwarf", "Elf")
CLASSES = ("Paladin", "Priest", "Mage")
SPECIALIZATIONS = ("Tough", "Quick", "Wise")


@app.get("/armory/{name}")
def armory(name: str) -> dict:
    """Public character sheet, like Quicksilver's web character viewer."""
    with closing(open_db()) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            "SELECT * FROM characters WHERE name = ?", (name.upper(),)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="No such character")
    sheet = {key: row[key] for key in ("name", "level", *STARTING_STATS)}
    sheet.update(gender=GENDERS[row["gender"]], race=RACES[row["race"]],
                 hero_class=CLASSES[row["class"]],
                 specialization=SPECIALIZATIONS[row["specialization"]])
    return sheet
