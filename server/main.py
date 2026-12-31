from contextlib import asynccontextmanager
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import secrets
import psycopg
from psycopg.rows import dict_row, tuple_row
import time
import textwrap
from threading import Lock

from typing import Annotated, Literal

from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Path as PathParam, Query, Request
from fastapi.responses import Response, FileResponse, PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from combat import FULL_HEALTH, Forest, recover_health
from catalog import Collection, PAGE_SIZE, QUERIES
import analytics
import dashboard_access as access
import beta
import gear
import atlas
import screens
import chapters
import instances
from coins import coins
import shop
from bodies import MAILBOX, body_block, body_cells, spot_block
import inn
import service_orders
import social
import tools
import tutorial
from inventory import act_on_stack, delivery_stacks, grant_item, inventory_page, item_label, remove_from_stack
from lakeside import lakeside_dialogue
import npc_services
from npc_services import services
from quest_dialogue import (
    choice_key, choice_menu, conversation_choices, has_offer, menu_field, npc_dialogues, read_journal, resolve_conversation,
)
from quest_discovery import discovery_packet, queue_unlocks
from quest_progress import credit_objective, objective_totals, saved_counts
from world import Areas, CARD, Exit, START_AREA_ID, build_areas
from world_data.schemas.map import COLUMNS, ROWS
from world_data.dependencies import get_world
from world_data.registry import WorldRegistry
from world_data.initialization import initialize_world

# Slots map to the ROM's 15 nonblack STIC colors, starting with yellow and cyan.
ROOM_COLORS = 15
# A card-grid ROM reports its card after each step; steps taken while a request
# was in flight arrive together, so a move may be a short walk (at most this many
# cards along open ground).
MAX_CARD_STEPS = 4
router = APIRouter()
REALMS_PATH = Path(os.environ.get("INTV_REALMS_PATH", Path(__file__).with_name("realms.json")))
# One character per player for now; the tables and replies already allow more.
MAX_CHARACTERS = 3
CHARACTER_NAME = re.compile(r"[A-Z][A-Z0-9]{0,7}")
# New heroes get at most six characters, so a name always fits the party
# display; older heroes keep their longer names (enter and delete still take them).
# A spirit rises this long after touching its body, wherever it is by then.
REVIVE_DELAY_MS = 3000
NEW_CHARACTER_NAME = re.compile(r"[A-Z][A-Z0-9]{0,5}")
REALM_NAME = re.compile(r"[A-Z0-9 ]{1,12}")
# Placeholder starting sheet from the Quicksilver character screen. The formulas
# linking these (and how race, class and gear change them) are still to be designed.
# The last five are percentages.
STARTING_STATS = {
    "health": 100, "armor": 0, "strength": 10, "agility": 10, "intelligence": 10,
    "will": 10, "stamina": 10, "damage_rate": 18, "luck": 10,
    "hit_rate": 52, "critical_strike": 2, "dodge": 12, "resist_magic": 12, "skill_chance": 10,
}
# Specialization 0 Tough, 1 Quick, 2 Wise.
SPECIALIZATION_STAT = ("strength", "agility", "intelligence")
SPECIALIZATION_BONUS = 2


def open_db(timeout: int = 5) -> psycopg.Connection:
    return psycopg.connect(os.environ["INTV_DATABASE_URL"], connect_timeout=timeout)


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz", dependencies=[Depends(get_world)],
            responses={503: {"description": "World or game database unavailable"}})
def readyz() -> dict[str, str]:
    try:
        with open_db(timeout=1) as connection:
            # Exercise a write transaction without changing a saved player.
            connection.execute("UPDATE players SET token_hash = token_hash WHERE FALSE")
            connection.rollback()
    except (KeyError, psycopg.Error) as exc:
        raise HTTPException(status_code=503, detail="Game database unavailable") from exc
    return {"status": "ready"}


@router.post("/v1/players", response_class=PlainTextResponse, status_code=201)
def create_player() -> PlainTextResponse:
    token = secrets.token_hex(16)
    with open_db() as connection:
        connection.execute("INSERT INTO players (token_hash) VALUES (%s)",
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
    with open_db() as connection:
        row = connection.execute(
            "SELECT player_id FROM players WHERE token_hash = %s", (sha256(token).digest(),)
        ).fetchone()
    if row:
        return row[0]
    raise HTTPException(status_code=401, detail="Unknown player credential")


def write_position(connection: psycopg.Connection, player: int, x: int, y: int, area_id: int) -> None:
    before = connection.execute("SELECT area_id FROM player_positions WHERE player_id = %s", (player,)).fetchone()
    connection.execute("""
        INSERT INTO player_positions (player_id, x, y, area_id) VALUES (%s, %s, %s, %s)
        ON CONFLICT(player_id) DO UPDATE SET x = excluded.x, y = excluded.y, area_id = excluded.area_id
    """, (player, x, y, area_id))
    if before is None or before[0] != area_id:
        # A room the hero hasn't been to shows as "?" on the map (atlas.py).
        connection.execute("""INSERT INTO character_visits (character_id, area_id)
                              SELECT character_id, %s FROM characters WHERE player_id = %s AND active
                              ON CONFLICT DO NOTHING""", (area_id, player))


def get_areas(request: Request) -> Areas:
    return request.app.state.areas


LiveAreas = Annotated[Areas, Depends(get_areas)]
LiveWorld = Annotated[WorldRegistry, Depends(get_world)]


def sync_room(areas: Areas, player: int, move: tuple[int, int] | None = None, area_id: int | None = None,
              combat_world: WorldRegistry | None = None, direction: int | None = None, serial: int = 0,
              audio: bool = False, ordered: bool = False, hero_name: str | None = None,
              elite: bool = False, stance: int = 0, bodies: bool = False, spots: bool = False, roles: bool = False,
              combat_flag: bool = False, party: int = 0, light: bool = False,
              ping: int | None = None, use: int = 0) -> str:
    started = time.perf_counter()
    try:
        return _sync_room(areas, player, move, area_id, combat_world, direction, serial, audio, ordered,
                          hero_name, elite, stance, bodies, spots, combat_flag, party, light, ping, roles, use)
    finally:
        social.server_time((time.perf_counter() - started) * 1000)


def _sync_room(areas, player, move, area_id, combat_world, direction, serial, audio, ordered,
               hero_name, elite, stance, bodies, spots, combat_flag, party, light, ping, roles=False, use=0) -> str:
    """Keep color slots realm-wide and show the heroes in the current area."""
    with open_db() as connection:
        connection.execute("LOCK TABLE room_presence IN EXCLUSIVE MODE")
        now = time.time()
        # Presence expires ten seconds after the last heartbeat. Save that
        # boundary even when a different player is the one pruning the room.
        connection.execute("""
            WITH expired AS (
                DELETE FROM room_presence WHERE last_seen <= %s
                RETURNING player_id, last_seen, health_fraction
            )
            UPDATE characters c SET offline_since_ms = floor((e.last_seen + 10) * 1000),
                offline_health_fraction = e.health_fraction
            FROM expired e WHERE c.player_id=e.player_id AND c.active
        """, (now - 10,))
        hero = connection.execute("""
            SELECT class, health, will, offline_since_ms, offline_health_fraction, attack_serial,
                   last_ordered_move, character_id, meal_will, meal_until_ms, corpse_area, corpse_x,
                   corpse_y, chapter, instance_id, name
            FROM characters WHERE player_id=%s AND active
        """, (player,)).fetchone()
        if ordered and (hero is None or hero[-1] != hero_name):
            return "RESELECT"
        if hero is None:
            return "NOCHR"
        (hero_class, health, will, offline_since, fraction, expected, last_command, cid,
         meal_will, meal_until, corpse_area, corpse_x, corpse_y, chapter, instance_id, _) = hero
        saved = connection.execute(
            "SELECT x, y, area_id FROM player_positions WHERE player_id = %s", (player,)
        ).fetchone()
        saved_area = saved[2] if saved else START_AREA_ID
        if area_id is not None and area_id != saved_area:
            return "RELOAD"
        # Earlier cartridges can display only the training grounds.
        area_id = area_id or START_AREA_ID
        area = areas[area_id].for_phase(daylight(now)[0])
        # In an instanced room, heroes and monsters belong to one party's copy.
        instance = instance_id if area.instance_zone else 0
        instances.touch(connection, instance, now)
        forest = None
        layout = area.layout
        previous = saved[:2] if saved and saved_area == area_id else None
        if previous and not layout.walkable(*previous):
            # A drawbridge can rise under a hero. Walk the span back to its
            # north bank, including half-card saves, before taking another step.
            x, y = previous
            while y >= CARD and not layout.walkable(x, y) and areas[area_id].layout.walkable(x, y):
                y -= CARD
            if not layout.walkable(x, y):
                x, y = area.spawns[0]
            write_position(connection, player, x, y, area_id)
            if ordered:
                return "RELOAD"
            previous = (x, y)
            move = None
        command = [area_id, *move, direction] if ordered and move is not None else None
        if command is not None and serial != expected:
            # A lost reply can be retried, even after a realm restart. An older
            # command or a competing command with the same serial cannot write.
            if (serial + 1) % 1000 != expected or move != previous or command != last_command:
                return "RELOAD"
        if combat_world is not None:
            forest = Forest(connection, combat_world, area, area_id, now, chapter, instance)
            forest.advance(now)
            if player in forest.defeated_players:
                forest.save()
                return "RELOAD"
        others = connection.execute("""
            SELECT r.player_id, p.x, p.y, c.slot, p.area_id, h.chapter, h.instance_id FROM room_presence AS r
            JOIN player_positions AS p ON p.player_id = r.player_id
            LEFT JOIN player_colors AS c ON c.player_id = r.player_id
            LEFT JOIN characters AS h ON h.player_id = r.player_id AND h.active
            WHERE r.player_id <> %s ORDER BY r.player_id
        """, (player,)).fetchall()
        if len(others) >= ROOM_COLORS:
            if forest is not None:
                forest.save()
            return "FULL"

        used = {slot for _, _, _, slot, _, _, _ in others if slot is not None}
        # Allocate missing assignments for pre-upgrade players while holding the room lock.
        peers = []
        for peer_id, x, y, slot, peer_area, peer_chapter, peer_instance in others:
            if slot is None:
                slot = assign_color(connection, peer_id, used)
                used.add(slot)
            # Other chapters, and other parties' copies of an instance, are unseen.
            if peer_area == area_id and peer_chapter == chapter and (not area.instance_zone or peer_instance == instance):
                peers.append((slot, x, y, peer_id))
        color = assign_color(connection, player, used)
        position = previous if previous and layout.walkable(*previous) else None
        if position and move and layout.walkable(*move) and (
                is_one_step(position, move) or layout.card_path(position, move, MAX_CARD_STEPS)):
            position = move
        if command is not None and position != move:
            forest.save()
            return "RELOAD"  # Re-fetch terrain and spawn before accepting further input.
        if position is None:
            position = next(
                ((x, y) for x, y in area.spawns
                 if layout.walkable(x, y) and all(abs(px - x) >= 5 or abs(py - y) >= 7 for _, px, py, _ in peers)),
                area.spawns[0],
            )
        if position != previous:
            write_position(connection, player, *position, area_id)
        connection.execute("""
            INSERT INTO room_presence (player_id, last_seen, combat, ping_frames) VALUES (%s, %s, %s, %s)
            ON CONFLICT(player_id) DO UPDATE SET last_seen = excluded.last_seen, combat = excluded.combat,
                ping_frames = COALESCE(excluded.ping_frames, room_presence.ping_frames)
        """, (player, now, forest is not None, ping))
        if corpse_area is not None:
            # Touching its body starts REVIVE_DELAY_MS (the cartridge counts 3, 2, 1);
            # then the hero lives again wherever it stands, at half health and energy.
            now_ms = int(now * 1000)
            on_body = corpse_area == area_id and position == (corpse_x, corpse_y)
            touched, = connection.execute("""UPDATE characters SET corpse_touch_ms=COALESCE(corpse_touch_ms,
                CASE WHEN %s THEN %s END) WHERE player_id=%s AND active RETURNING corpse_touch_ms""",
                (on_body, now_ms, player)).fetchone()
            if touched is not None and now_ms - touched >= REVIVE_DELAY_MS:
                corpse_area = None
                connection.execute("""UPDATE characters SET health=%s, energy=%s, corpse_area=NULL,
                    corpse_x=NULL, corpse_y=NULL, corpse_touch_ms=NULL WHERE player_id=%s AND active""",
                    (FULL_HEALTH // 2, 50, player))
        if offline_since is not None and corpse_area is None:
            health, fraction = recover_health(health, fraction, offline_since, int(now * 1000),
                                              will, meal_will, meal_until)
            connection.execute("""UPDATE characters SET health=%s, offline_since_ms=NULL,
                               offline_health_fraction=0 WHERE player_id=%s AND active""", (health, player))
            connection.execute("UPDATE room_presence SET health_fraction=%s WHERE player_id=%s",
                               (fraction, player))
        # Spirits report their class plus 3, so every cartridge draws a ghost.
        classes = {player: hero_class + (3 if corpse_area is not None else 0)}
        for _, _, _, peer_id in peers:
            classes[peer_id] = roster_class(connection, peer_id)
        roster = [(color, *position, player), *peers]
        if forest is not None:
            forest.make_room(cid, (position[0] // CARD, position[1] // CARD),
                             (previous[0] // CARD, previous[1] // CARD) if previous else None)
            prefix = forest.packet(player, (position[0] // CARD, position[1] // CARD),
                                   direction, serial, now, audio, ordered, command, elite, stance, roles, use)
            if forest.quests_to_complete:
                journal = read_journal(connection, combat_world, cid, for_update=True)
                for quest_id in forest.quests_to_complete:
                    complete_quest(connection, areas, combat_world, cid, combat_world.quests[quest_id], journal)
            heroes = "".join(chr(65 + slot) + chr(33 + x // 4) + chr(33 + y // 4) + str(classes[pid])
                             for slot, x, y, pid in roster)
            block = social.social_block(connection, cid, roster)
            if bodies:
                room = body_space(prefix, block, heroes)
                block += body_block(body_cells(connection, area_id, chapter, now, instance if area.instance_zone else None), room)
                if spots:
                    block += spot_block(forest.harvest_spots(now), body_space(prefix, block, heroes))
                    if combat_flag and body_space(prefix, block, heroes) >= 2:
                        block += "~" + str(int(forest.in_combat(cid)))
                        if party:
                            vitals, members = social.party_block(connection, cid, full=party >= 2,
                                                                 wide=party == 3)
                            if body_space(prefix, block, heroes) >= len(vitals):
                                block += vitals
                                if light:
                                    lights = tools.light_block(connection, combat_world, cid, members)
                                    if body_space(prefix, block, heroes) >= len(lights):
                                        block += lights
            return prefix + block + heroes
    return "".join(
        f"{chr(65 + slot)}{x:03d}{y:03d}{classes[pid]}" for slot, x, y, pid in roster
    )


def body_space(*parts: str) -> int:
    """Mailbox bytes left for the body block after the rest of a combat reply."""
    return MAILBOX - sum(len(part) for part in parts)


def is_one_step(start: tuple[int, int], end: tuple[int, int]) -> bool:
    # One controller step moves up to four pixels on each axis, on the four-pixel grid.
    dx, dy = abs(end[0] - start[0]), abs(end[1] - start[1])
    return dx <= 4 and dy <= 4 and end[0] % 4 == 0 and end[1] % 4 == 0


def is_card_step(start: tuple[int, int], end: tuple[int, int]) -> bool:
    # A card-grid ROM steps one whole card up, down, left or right, e.g. onto a gate.
    dx, dy = abs(end[0] - start[0]), abs(end[1] - start[1])
    return (dx, dy) in ((CARD, 0), (0, CARD)) and end[0] % CARD == 0 and end[1] % CARD == 0


def active_character_class(connection: psycopg.Connection, player: int) -> int | None:
    row = connection.execute(
        "SELECT class FROM characters WHERE player_id = %s AND active",
        (player,),
    ).fetchone()
    return None if row is None else row[0]


def roster_class(connection: psycopg.Connection, player: int) -> int:
    """A roster record's class digit: 0-2, 3-5 for a spirit of that class, 9 unknown."""
    row = connection.execute(
        "SELECT class, corpse_area IS NOT NULL FROM characters WHERE player_id = %s AND active",
        (player,),
    ).fetchone()
    return 9 if row is None else row[0] + (3 if row[1] else 0)


def assign_color(connection: psycopg.Connection, player: int, used: set[int]) -> int:
    saved = connection.execute(
        "SELECT slot FROM player_colors WHERE player_id = %s", (player,)
    ).fetchone()
    if saved and saved[0] not in used:
        return saved[0]
    # Prefer colors never assigned, then the least shared offline preference.
    counts = dict(connection.execute("SELECT slot, COUNT(*) FROM player_colors GROUP BY slot"))
    free = set(range(ROOM_COLORS)) - used
    slot = min(free, key=lambda n: (counts.get(n, 0), n))
    connection.execute("""
        INSERT INTO player_colors (player_id, slot) VALUES (%s, %s)
        ON CONFLICT(player_id) DO UPDATE SET slot = excluded.slot
    """, (player, slot))
    return slot


@router.post("/v1/room", response_class=PlainTextResponse)
def training_roster(areas: LiveAreas, player: int = Depends(player_id)) -> str:
    return sync_room(areas, player)


@router.post("/v1/room/{x}/{y}", response_class=PlainTextResponse)
def training_move(
    areas: LiveAreas,
    x: Annotated[int, PathParam(ge=0, le=152)],
    y: Annotated[int, PathParam(ge=0, le=80)],
    player: int = Depends(player_id),
) -> str:
    return sync_room(areas, player, (x, y))


@router.post("/v1/map", response_class=PlainTextResponse)
def current_map(areas: LiveAreas, player: int = Depends(player_id)) -> str:
    with open_db() as connection:
        saved = connection.execute("SELECT area_id FROM player_positions WHERE player_id = %s",
                                   (player,)).fetchone()
    return areas[saved[0] if saved else START_AREA_ID].for_phase(daylight(time.time())[0]).packet


@router.post("/v1/play/{area_id}", response_class=PlainTextResponse)
def area_roster(areas: LiveAreas, area_id: int, world: LiveWorld,
                fight: bool = False, audio: bool = False, order: bool = False, h: str | None = None, elite: bool = False,
                b: bool = False, n: bool = False, k: bool = False, p: Annotated[int, Query(ge=0, le=2)] = 0,
                l: bool = False, m: Annotated[int | None, Query(ge=0, le=99)] = None, f: bool = False,
                w: bool = False, g: bool = False, player: int = Depends(player_id)) -> str:
    """`b=1` adds the bodies on the ground to a combat reply; with it, `n=1` adds
    harvest spots, then `k=1` the hero's combat flag, `p=1` party vitals and
    `l=1` the light radii. `m` is the cartridge's last round trip in frames."""
    return sync_room(areas, player, area_id=area_id, combat_world=world if fight else None,
                     audio=audio, ordered=fight and order, hero_name=h, elite=elite, bodies=fight and b,
                     spots=fight and b and n, combat_flag=fight and b and n and k,
                     party=(3 if f and w else 2 if f else p) if fight and b and n and k and p else 0, light=fight and b and n and k and p and l,
                     ping=m, roles=g)


def hero_is_spirit(player: int) -> bool:
    with open_db() as connection:
        row = connection.execute("SELECT corpse_area IS NOT NULL FROM characters WHERE player_id = %s AND active",
                                 (player,)).fetchone()
    return bool(row and row[0])


@router.post("/v1/figures/{area_id}", response_class=PlainTextResponse)
def area_figures(areas: LiveAreas, area_id: int, player: int = Depends(player_id)) -> str:
    area = areas.get(area_id)
    if area is None:
        raise HTTPException(status_code=404, detail="Unknown area")
    # Spirit healers show only to spirits.
    if area.living_figure_packet and not hero_is_spirit(player):
        return area.living_figure_packet
    return area.figure_packet


@router.post("/v1/objects/{area_id}", response_class=PlainTextResponse)
def area_objects(areas: LiveAreas, area_id: int, player: int = Depends(player_id)) -> str:
    area = areas.get(area_id)
    if area is None:
        raise HTTPException(status_code=404, detail="Unknown area")
    phase = area.for_phase(daylight(time.time())[0])
    if phase.living_objects_packet and not hero_is_spirit(player):
        return phase.living_objects_packet
    return phase.objects_packet


@router.post("/v1/signs/{area_id}", response_class=PlainTextResponse)
def area_signs(areas: LiveAreas, world: LiveWorld, area_id: int, player: int = Depends(player_id)) -> str:
    """`N`, the sign count, then per sign its cell (3 digits, row * 20 + column) and 20-character text."""
    area = areas.get(area_id)
    if area is None:
        raise HTTPException(status_code=404, detail="Unknown area")
    signs = world.maps[area.map_id].signs
    return f"N{len(signs)}" + "".join(f"{sign.at.y * 20 + sign.at.x:03}{sign.text.upper():20}" for sign in signs)


@router.post("/v1/discovery/{area_id}/{ack}", response_class=PlainTextResponse)
def quest_discovery(areas: LiveAreas, world: LiveWorld, area_id: int,
                    ack: Annotated[int, PathParam(ge=0, le=2147483647)], h: str,
                    player: int = Depends(player_id), audio: bool = False) -> str:
    if area_id not in areas:
        raise HTTPException(status_code=404, detail="Unknown area")
    with open_db() as db:
        return discovery_packet(db, areas, world, player, h, area_id, ack, audio)


def reward_lines(rewards, world):
    amounts = [coins(rewards.copper)] if rewards.copper else []
    if rewards.experience:
        amounts.append(f"{rewards.experience} XP")
    lines = textwrap.wrap(" / ".join(amounts), 20)
    for reward in rewards.items:
        name = re.sub(r"[^ -~]", "?", world.items[reward.item_id].name)
        lines.extend(textwrap.wrap(f"{reward.quantity} x {name}", 20))
    return lines


# Hero class numbers as stored and sent (0 warrior, 1 priest, 2 mage).
HERO_CLASSES = ("warrior", "priest", "mage")


def section_lines(section, hero_class):
    """The section's lines for this hero's class, or its general lines."""
    name = HERO_CLASSES[hero_class] if 0 <= hero_class < len(HERO_CLASSES) else None
    return section.class_lines.get(name, section.lines)


def turn_in_lines(npc, dialogue, quest, world, hero_class=0):
    lines = list(section_lines(dialogue.turn_in, hero_class))
    if (npc.additional_dialogue_ids and not quest.completes_by_talking) or quest.repeatable or quest.delivery_items:
        # Bind the turn-in before paying. A retry of the reward page stays on this run.
        lines.extend([""] * (-len(lines) % 3))
    return lines + reward_lines(quest.rewards, world)


def conversation_menu(npc, world, level, choices, journal, page, *, prefix=(), suffix=()):
    options = list(prefix)
    for quest_id in choices:
        mark = "!" if has_offer(npc, world.quests[quest_id], level, journal) else "?"
        options.append((f"{mark} {world.quests[quest_id].name}", choice_key(quest_id)))
    return choice_menu(npc.name, options + services(npc) + list(suffix), page)


def complete_quest(connection, areas, world, cid, definition, journal):
    """Pay a ready acceptance while its journal row and the room are locked."""
    for item_id, quantity in definition.delivery_items.items():
        remove_from_stack(connection, cid, item_id, journal[definition.id].carried[item_id], quantity)
    rewards = definition.rewards
    connection.execute("UPDATE character_quests SET completed=true WHERE character_id=%s AND quest_id=%s",
                       (cid, definition.id))
    level, = connection.execute("""UPDATE characters SET copper=copper+%s,
                                   experience=experience+CASE WHEN level <= chapter * 10 THEN %s ELSE 0 END
                                   WHERE character_id=%s RETURNING level""",
                                (rewards.copper, rewards.experience, cid)).fetchone()
    for item in rewards.items:
        grant_item(connection, world, cid, item.item_id, item.quantity)
    journal[definition.id] = journal[definition.id]._replace(completed=True)
    queue_unlocks(connection, areas, world, cid, level, journal,
                  lambda req: definition.id in req.completed_quest_ids)


def npc_dialogue(areas: Areas, world: WorldRegistry, player: int, area_id: int,
                 col: int, row: int, page: int, accept: bool, browse=False, selected=None, qty=None) -> str:
    area = areas.get(area_id)
    npc = area.npcs.get((col, row)) if area else None
    if npc is None or page < 0:
        return "BLOCKED"
    with open_db() as connection:
        # Position, kill credit, and reward writes use the same serialization
        # as combat. A retried conversation observes the committed turn-in.
        connection.execute("LOCK TABLE room_presence IN EXCLUSIVE MODE")
        hero = connection.execute("""
            SELECT c.character_id, p.x, p.y, p.area_id, c.level, c.copper, c.class,
                   c.home_map_id, c.corpse_area
            FROM characters c JOIN player_positions p USING (player_id)
            WHERE c.player_id = %s AND c.active FOR UPDATE OF c, p
        """, (player,)).fetchone()
        if not hero or hero[3] != area_id or not is_card_step((hero[1], hero[2]), (col * CARD, row * CARD)):
            return "BLOCKED"
        if qty and (not selected or page or not (npc.role == "innkeeper" or npc.buys_fish)):
            return "BLOCKED"
        if npc.role == "innkeeper":
            if hero[8] is not None:
                return "BLOCKED"
            dialogues = npc_dialogues(npc, world)
            if selected is None and not accept:
                journal = read_journal(connection, world, hero[0])
                choices = conversation_choices(npc, world, hero[4], dialogues, journal, include_completed=False)
                options = inn.services(connection, npc, hero[0], hero[7])
                return conversation_menu(npc, world, hero[4], choices, journal, page, prefix=options)
            if selected not in {choice_key(key) for key in dialogues}:
                return inn.innkeeper(connection, world, npc, hero[0], hero[5], hero[7], selected, page, accept, qty)
            if qty:
                return "BLOCKED"
        if (npc.wares or npc.buys_fish) and selected is not None and (
                selected == npc_services.WARES or selected not in npc_services.KEYS) and (
                selected not in {choice_key(key) for key in npc_dialogues(npc, world)}):
            if hero[8] is not None:
                return "BLOCKED"  # spirits don't shop
            return shop.vendor(connection, world, npc, hero[0], hero[5], selected, page, accept, qty)
        if selected in npc_services.KEYS and npc.role:
            return npc_services.respond(connection, npc, hero[0], hero[6], selected, accept,
                                        spirit=hero[8] is not None, world=world)
        if not npc.dialogue_ids and npc.role is None and not npc.wares and not services(npc) and npc.greeting:
            # A townsperson who only talks: the greeting, one page.
            if selected or accept or page:
                return "BLOCKED"
            return service_orders.dialogue(npc.name, list(npc.greeting)[:3])
        if not npc.dialogue_ids:  # a vendor or trainer: just the services menu
            if selected or accept:
                return "BLOCKED"
            return conversation_menu(npc, world, hero[4], [], {}, page)
        if selected and (npc.fishing_shop or npc.recipe_ids or npc.fishing_trainer):
            if selected not in {choice_key(key) for key in npc_dialogues(npc, world)}:
                return lakeside_dialogue(connection, world, npc, hero[0], hero[5], selected, page, accept)
        journal = read_journal(connection, world, hero[0], for_update=True)
        if npc.skips_tutorial and selected == npc_services.SKIP:
            return "BLOCKED" if page else npc_services.skip_tutorial(connection, world, npc, hero[0], journal, accept)
        # A vendor's finished quest gives way to the wares.
        choices = conversation_choices(npc, world, hero[4], npc_dialogues(npc, world), journal,
                                       include_completed=not npc.wares)
        if browse or (npc.wares and not choices and selected is None and not accept):
            suffix = [(npc_services.SKIP_LABEL, npc_services.SKIP)] if npc_services.offers_skip(npc, world, journal) else []
            if len(choices) > 1 or page or services(npc) or suffix:
                return conversation_menu(npc, world, hero[4], choices, journal, page, suffix=suffix)
        dialogue, active = resolve_conversation(connection, world, npc, hero[0], hero[4], journal, page, accept, selected)
        if dialogue is None:
            if page == 0 and not accept and selected is None:
                return "A" + menu_field(npc.name) + menu_field("No work for you yet.") + " " * 80
            return "BLOCKED"
        definition = world.quests[dialogue.quest_id]
        section = dialogue.offer
        turn_in = False
        if active:
            turn_in = (not active.completed and not accept and npc.id == definition.turn_in_npc_id
                       and (definition.completes_by_talking or active.ready(definition)))
            section = dialogue.active
            if active.completed:
                section = dialogue.completed
                # A lost final turn-in reply can be retried after completion.
                if page * 3 >= len(section_lines(section, hero[6])):
                    turn_in_rows = len(turn_in_lines(npc, dialogue, definition, world, hero[6]))
                    if page == (turn_in_rows - 1) // 3:
                        page = (len(section_lines(section, hero[6])) - 1) // 3
        dialogue_lines = (turn_in_lines(npc, dialogue, definition, world, hero[6]) if turn_in
                          else section_lines(section, hero[6]))
        start = page * 3
        lines = dialogue_lines[start:start + 3]
        if not lines:
            return "BLOCKED"
        if turn_in and start + 3 >= len(dialogue_lines):
            if definition.completes_by_talking:
                credit_objective(connection, world, hero[0], f"speak_to/{npc.id}", only_quest=definition.id)
            complete_quest(connection, areas, world, hero[0], definition, journal)
        elif (active and not active.completed and not accept and start + 3 >= len(dialogue_lines)
              and any(obj.type == "speak_to" and obj.npc_id == npc.id for obj in definition.objectives)):
            credit_objective(connection, world, hero[0], f"speak_to/{npc.id}", only_quest=definition.id)
    kind = "M" if start + 3 < len(dialogue_lines) else ("A" if active else "O")
    title = re.sub(r"[^ -~]", "?", npc.name)[:20]
    fields = [title, *lines]
    fields.extend([""] * (4 - len(fields)))
    choices = dialogue.offer.choices
    fields.extend((choices.accept, choices.decline) if kind == "O" else ("", ""))
    return kind + "".join(field.ljust(20) for field in fields)


QuestSelection = Annotated[str | None, Query(pattern=r"^[0-9A-F]{12}$")]


@router.post("/v1/home/{source}", response_class=PlainTextResponse)
def return_home(areas: LiveAreas, world: LiveWorld, source: int, h: str,
                player: int = Depends(player_id), q: QuestSelection = None) -> str:
    with open_db() as db:
        return inn.return_home(db, world, areas, player, h, source, q)


@router.post("/v1/talk/{area_id}/{col}/{row}/{page}", response_class=PlainTextResponse)
def talk(areas: LiveAreas, world: LiveWorld, area_id: int, col: int, row: int, page: int,
         player: int = Depends(player_id), menu: bool = False, q: QuestSelection = None,
         qty: int | None = Query(None, ge=0, le=2**63 - 1)) -> str:
    return npc_dialogue(areas, world, player, area_id, col, row, page, False, menu, q, qty)


@router.post("/v1/accept/{area_id}/{col}/{row}", response_class=PlainTextResponse)
def accept_quest(areas: LiveAreas, world: LiveWorld, area_id: int, col: int, row: int,
                 player: int = Depends(player_id), q: QuestSelection = None,
                 qty: int | None = Query(None, ge=1, le=2**63 - 1)) -> str:
    return npc_dialogue(areas, world, player, area_id, col, row, 0, True, selected=q, qty=qty)


# The ROM can fit four 30-byte entries or six display rows in a FujiNet reply.
MenuPage = Annotated[int, PathParam(ge=0, le=65535)]
MenuEntry = Annotated[int, PathParam(ge=1, le=2147483647)]


@router.post("/v1/professions", response_class=PlainTextResponse)
def professions(world: LiveWorld, t: bool = False, player: int = Depends(player_id)) -> str:
    with open_db() as connection:
        row = connection.execute("""
            SELECT fishing_level, last_fish_id, last_fishing_gain, fishing_trained
            FROM characters WHERE player_id = %s AND active""", (player,)).fetchone()
    if row is None:
        return "NOCHR"
    level, item_id, gained, trained = row
    item = world.items.get(item_id)
    catch = item_label(world, item_id, rarity=True) if item_id else "0" + " " * 19
    tier = item.rarity if item and item.rarity else ""
    reply = f"P{int(gained)}" + menu_field(f"Fishing Lv{level}") + catch + menu_field(tier)
    # t=1 (the shore check) adds whether the hero has trained to fish.
    return reply + str(int(bool(trained))) if t else reply


@router.post("/v1/inventory/{page}", response_class=PlainTextResponse)
def list_inventory(world: LiveWorld, page: MenuPage, rarity: bool = False, player: int = Depends(player_id)) -> str:
    with open_db() as connection:
        return inventory_page(connection, world, player, page, rarity)


@router.post("/v1/item/{action}/{entry}", response_class=PlainTextResponse)
def item_action(world: LiveWorld, entry: MenuEntry, action: Literal["use", "discard"],
                player: int = Depends(player_id)) -> str:
    with open_db() as connection:
        return "R" + menu_field(act_on_stack(connection, world, player, entry, action == "use"))


@router.post("/v1/journal/{page}", response_class=PlainTextResponse)
def quest_journal(world: LiveWorld, page: MenuPage, player: int = Depends(player_id)) -> str:
    with open_db() as connection:
        rows = connection.execute("""
            SELECT q.entry_id, q.quest_id, q.objective_counts, q.defeats, q.character_id FROM character_quests q
            JOIN characters c USING (character_id) WHERE c.player_id = %s AND c.active AND NOT q.completed
            ORDER BY q.entry_id LIMIT 5 OFFSET %s
        """, (player, page * 4)).fetchall()
        visible = rows[:4]
        carried = delivery_stacks(connection, world, rows[0][4], [row[1] for row in visible]) if visible else {}
    records = []
    for entry, quest_id, counts, defeats, _ in visible:
        quest = world.quests.get(quest_id)
        label = quest_id
        if quest:
            totals = objective_totals(quest, saved_counts(quest_id, counts, defeats), carried)
            progress = f"{sum(done for done, _ in totals)}/{sum(need for _, need in totals)}"
            width = max(0, 19 - len(progress))
            label = f"{quest.name[:width].rstrip()} {progress}".strip()
        records.append(f"{entry:010d}" + menu_field(label))
    return ("L1" if len(rows) > 4 else "L0") + "".join(records)


@router.post("/v1/quest/{entry}/{page}", response_class=PlainTextResponse)
def review_quest(world: LiveWorld, entry: MenuEntry, page: MenuPage,
                 player: int = Depends(player_id)) -> str:
    with open_db() as connection:
        row = connection.execute("""
            SELECT q.quest_id,q.defeats,q.objective_counts,q.character_id,c.class FROM character_quests q JOIN characters c USING (character_id)
            WHERE c.player_id = %s AND c.active AND q.entry_id = %s AND NOT q.completed
        """, (player, entry)).fetchone()
        if row is None:
            return "GONE"
        if row[0] in tutorial.waiting(connection, world, row[3], "read_journal"):
            tutorial.did(connection, world, row[3], "read_journal")
            row = (*row[:2], {**row[2], "practice/read_journal": 1}, *row[3:])
        carried = delivery_stacks(connection, world, row[3], [row[0]])
    quest = world.quests.get(row[0])
    if quest is None:
        title, lines = row[0], ["Quest details", "unavailable."]
    else:
        title = quest.name
        lines = []
        if quest.description:
            lines.extend(textwrap.wrap(quest.description, 20))
        totals = objective_totals(quest, saved_counts(quest.id, row[2], row[1]), carried)
        for objective, (done, need) in zip(quest.objectives, totals):
            if objective.type == "break_dummy":
                lines.extend(["Break a straw dummy", f"{done}/{need} defeated"])
            elif objective.type == "speak_to":
                lines.extend(textwrap.wrap(f"Speak to {world.npcs[objective.npc_id].name}", 20))
                lines.append(f"{done}/{need} spoken to")
            elif objective.type == "practice":
                lines.extend(textwrap.wrap(tutorial.ACTIONS[objective.action], 20))
                lines.append("Done!" if done else "Not yet")
            elif objective.type == "collect":
                lines.extend(textwrap.wrap(f"Collect {world.items[objective.item_id].name}", 20))
                lines.append(f"{done}/{need} collected")
            elif objective.type == "deliver":
                name = world.items[objective.item_id].name
                lines.extend(textwrap.wrap(f"Deliver {need} {name}", 20))
                lines.append(f"{carried.get(objective.item_id, 0)} in bag")
            elif objective.type == "catch":
                lines.extend(textwrap.wrap(f"Catch {world.items[objective.item_id].name}", 20))
                lines.append(f"{done}/{need} caught")
            else:
                monster = world.monsters[objective.monster_id].name
                zone = world.zones[objective.zone_id].name
                if objective.map_id:
                    zone = world.maps[objective.map_id].name
                lines.extend(textwrap.wrap(f"Defeat {monster}", 20))
                lines.extend(textwrap.wrap(f"{done}/{need} in {zone}", 20))
        ready = all(done == need for done, need in totals)
        if not quest.complete_on_defeat and not quest.completes_by_talking:
            lines.append("Ready to turn in" if ready else "Return to")
            lines.extend(textwrap.wrap(world.npcs[quest.turn_in_npc_id].name, 20))
        if not quest.complete_on_defeat or any((quest.rewards.copper, quest.rewards.experience, quest.rewards.items)):
            lines.extend(reward_lines(quest.rewards, world))
        if quest.tutorial:
            # The how-to for the hero's class, as the quest giver tells it, last.
            giver = next(npc for npc in world.npcs.values() if quest.id in npc.quest_ids)
            lines.extend(section_lines(npc_dialogues(giver, world)[quest.id].active, row[4]))
    start = page * 5
    if start >= len(lines):
        return "GONE"
    kind = "M" if start + 5 < len(lines) else "D"
    body = "".join(menu_field(line) for line in lines[start:start + 5])
    return kind + menu_field(title) + body.ljust(100)


@router.post("/v1/abandon/{entry}", response_class=PlainTextResponse)
def abandon_quest(entry: MenuEntry, player: int = Depends(player_id)) -> str:
    with open_db() as connection:
        connection.execute("""
            DELETE FROM character_quests q USING characters c
            WHERE q.character_id = c.character_id AND c.player_id = %s AND c.active AND q.entry_id = %s AND NOT q.completed
        """, (player, entry))
    return "OK"


@router.post("/v1/play/{area_id}/{x}/{y}", response_class=PlainTextResponse)
def area_move(areas: LiveAreas, world: LiveWorld, area_id: int, x: int, y: int,
              fight: bool = False, d: Annotated[int, Query(ge=0, le=9)] = 0,
              s: Annotated[int | None, Query(ge=0, le=999)] = None, audio: bool = False,
              order: bool = False, h: str | None = None, elite: bool = False,
              t: Annotated[int, Query(ge=0, le=1)] = 0, b: bool = False, n: bool = False,
              k: bool = False, p: Annotated[int, Query(ge=0, le=2)] = 0, l: bool = False,
              m: Annotated[int | None, Query(ge=0, le=99)] = None, f: bool = False,
              w: bool = False, g: bool = False, u: Annotated[int, Query(ge=0, le=3)] = 0,
              player: int = Depends(player_id)) -> str:
    """`t` is the hero's stance (keypad 5): priest 1 = holy (heals), mage 1 = ice.
    `u` 1-3 makes the `d` attack the special move on key 4, 2 or 6 instead."""
    if fight and order and s is None:
        raise HTTPException(status_code=422, detail="Ordered moves require a serial")
    return sync_room(areas, player, (x, y), area_id, world if fight else None, d, s or 0, audio,
                     ordered=fight and order, hero_name=h, elite=elite, stance=t, bodies=fight and b,
                     spots=fight and b and n, combat_flag=fight and b and n and k,
                     party=(3 if f and w else 2 if f else p) if fight and b and n and k and p else 0, light=fight and b and n and k and p and l,
                     ping=m, roles=g, use=u)


def edge_exit(area, x: int, y: int, edge: str) -> Exit | None:
    """Leaving by an open edge from the hero's own card (x, y): the same spot
    along the neighbour's opposite edge."""
    col, row = x // CARD, y // CARD
    neighbour = area.edges.get(edge)
    on_edge = {"N": row == 0, "S": row == ROWS - 1, "W": col == 0, "E": col == COLUMNS - 1}[edge]
    if neighbour is None or not on_edge or x % CARD or y % CARD or not area.layout.walkable(x, y):
        return None
    col = {"W": COLUMNS - 1, "E": 0}.get(edge, col)
    row = {"N": ROWS - 1, "S": 0}.get(edge, row)
    return Exit(neighbour, (col * CARD, row * CARD), None)


def use_gate(areas: Areas, player: int, source: int, x: int, y: int, destination: int | None = None,
             hero_name: str | None = None, edge: str | None = None) -> str:
    area = areas.get(source)
    if edge:
        link = edge_exit(area, x, y, edge) if area else None
    else:
        link = area.exit_at(x, y) if area else None
    if link is None or (destination is not None and destination != link.area):
        return "BLOCKED"
    with open_db() as connection:
        connection.execute("LOCK TABLE room_presence IN EXCLUSIVE MODE")
        if hero_name is not None and not connection.execute(
            "SELECT 1 FROM characters WHERE player_id=%s AND active AND name=%s", (player, hero_name)
        ).fetchone():
            return "BLOCKED"
        saved = connection.execute("SELECT x, y, area_id FROM player_positions WHERE player_id = %s",
                                   (player,)).fetchone()
        if link.required_quest_id and not connection.execute("""
            SELECT 1 FROM characters c WHERE c.player_id=%s AND c.active AND (
                EXISTS (SELECT FROM character_quests q WHERE q.character_id=c.character_id
                        AND q.quest_id=%s AND q.completed)
                OR EXISTS (SELECT FROM quest_first_completions f WHERE f.character_id=c.character_id
                           AND f.quest_id=%s))
        """, (player, link.required_quest_id, link.required_quest_id)).fetchone():
            return "BLOCKED"
        # A retry must preserve the actual landing tile. At an inn door,
        # another guest may already have been standing at the named arrival.
        inn_door = area.innkeeper is not None or areas[link.area].innkeeper is not None
        arrived = saved and destination == saved[2] and (saved[:2] == link.arrival or inn_door)
        if not arrived and (not saved or source != saved[2] or not (
                is_one_step(saved[:2], (x, y)) or is_card_step(saved[:2], (x, y)))):
            return "BLOCKED"
        now = time.time()
        connection.execute("""
            UPDATE room_presence SET last_seen = %s WHERE player_id = %s AND last_seen > %s
        """, (now, player, now - 10))
        if destination is None:
            return areas[link.area].for_phase(daylight(now)[0]).packet
        if not arrived:
            arrival = link.arrival
            if inn_door:
                arrival = inn.free_arrival(connection, player, areas[link.area], link.area, arrival)
                if arrival is None:
                    return "BLOCKED"
            # A previous offer must not become valid again on returning to the same door.
            connection.execute("""DELETE FROM lakeside_orders WHERE character_id IN
                                  (SELECT character_id FROM characters WHERE player_id=%s AND active)""", (player,))
            released = connection.execute("UPDATE forest_wolves SET target=NULL WHERE target IN "
                                          "(SELECT character_id FROM characters WHERE player_id=%s AND active)", (player,))
            if released.rowcount:
                connection.execute("UPDATE room_presence SET health_after_ms=%s,health_fraction=0 WHERE player_id=%s",
                                   (int(now * 1000), player))
            write_position(connection, player, *arrival, link.area)
            zone = areas[link.area].instance_zone
            if zone and area.instance_zone != zone:
                # Walking in from outside: the party's copy, or a new one.
                cid, = connection.execute("SELECT character_id FROM characters WHERE player_id=%s AND active",
                                          (player,)).fetchone()
                instances.enter(connection, cid, zone, now)
    return "OK"


EdgeQuery = Annotated[str | None, Query(pattern=r"^[NSEW]$")]


@router.post("/v1/gate/{source}/{x}/{y}", response_class=PlainTextResponse)
def preview_gate(areas: LiveAreas, source: int, x: int, y: int, h: str | None = None, e: EdgeQuery = None,
                 player: int = Depends(player_id)) -> str:
    """`e=N/S/E/W`: leave by that open edge from the hero's own card (x, y)."""
    return use_gate(areas, player, source, x, y, hero_name=h, edge=e)


@router.post("/v1/cross/{source}/{x}/{y}/{destination}", response_class=PlainTextResponse)
def cross_gate(areas: LiveAreas, source: int, x: int, y: int, destination: int, h: str | None = None,
               e: EdgeQuery = None, player: int = Depends(player_id)) -> str:
    return use_gate(areas, player, source, x, y, destination, h, e)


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


# Every realm shares one day/night cycle, counted from the Unix epoch so it
# survives restarts: 15 minutes of day, then 5 of night, unless overridden.
DAY_SECONDS = int(os.environ.get("INTV_DAY_SECONDS", "900"))
NIGHT_SECONDS = int(os.environ.get("INTV_NIGHT_SECONDS", "300"))


def daylight(now: float) -> tuple[str, int]:
    """Return ("D" or "N", whole seconds until the phase changes)."""
    into = int(now) % (DAY_SECONDS + NIGHT_SECONDS)
    if into < DAY_SECONDS:
        return "D", DAY_SECONDS - into
    return "N", DAY_SECONDS + NIGHT_SECONDS - into


@router.post("/v1/clock", response_class=PlainTextResponse, dependencies=[Depends(player_id)])
def realm_clock() -> str:
    phase, left = daylight(time.time())
    return f"{phase}{min(left, 9999):04d}"


@router.post("/v1/corpse", response_class=PlainTextResponse)
def corpse(player: int = Depends(player_id)) -> str:
    """Where a spirit's body lies: area (2 digits), x and y (3 digits each), or NONE."""
    with open_db() as connection:
        row = connection.execute("""SELECT corpse_area, corpse_x, corpse_y FROM characters
            WHERE player_id=%s AND active AND corpse_area IS NOT NULL""", (player,)).fetchone()
    return "NONE" if row is None else f"{row[0]:02d}{row[1]:03d}{row[2]:03d}"


@router.post("/v1/pin/{key}", response_class=PlainTextResponse, include_in_schema=False)
def redeem_key(key: Annotated[str, PathParam(pattern=r"^[0-9]{8}$")]) -> PlainTextResponse:
    """Retain sign-in for previously published web players."""
    if beta.throttled():
        raise HTTPException(status_code=429, detail="Too many tries")
    with open_db() as connection:
        token = beta.redeem(connection, key)
    if token is None:
        raise HTTPException(status_code=404, detail="Unknown beta key")
    return PlainTextResponse(token, headers={"Cache-Control": "no-store"})


@router.post("/v1/beta-key", response_class=PlainTextResponse)
async def sign_in(request: Request) -> PlainTextResponse:
    """Keep the beta key out of URLs and access logs."""
    body = await request.body()
    if not re.fullmatch(rb"[0-9]{8}", body):
        raise HTTPException(status_code=422, detail="Expected eight digits")
    return await run_in_threadpool(redeem_key, body.decode("ascii"))


class CreateKeys(BaseModel, extra="forbid"):
    labels: list[Annotated[str, Field(max_length=40)]] = Field(min_length=1, max_length=100)


class ChangeKey(BaseModel, extra="forbid"):
    label: str
    revision: int = Field(ge=1)
    action: Literal["regenerate", "revoke"]


@router.get("/v1/admin/beta-keys", dependencies=[Depends(access.require_admin)])
def list_keys():
    with open_db() as db:
        return {"testers": beta.testers(db)}


@router.post("/v1/admin/beta-keys")
def manage_keys(command: CreateKeys | ChangeKey, staff: access.Staff = Depends(access.require_admin)):
    try:
        with open_db() as db:
            if isinstance(command, CreateKeys):
                keys = beta.issue(db, command.labels)
                access.audit(db, staff.email, "beta.create", ", ".join(command.labels))
            else:
                keys = beta.change(db, command.label, regenerate=command.action == "regenerate",
                                   revision=command.revision)
                access.audit(db, staff.email, "beta." + command.action, command.label)
            return {"keys": keys, "testers": beta.testers(db)}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.get("/v1/admin/analytics", dependencies=[Depends(access.require_analytics)])
def analytics_report(areas: LiveAreas, world: LiveWorld,
                     days: Annotated[int, Query(ge=1, le=365)] = 30):
    """The dashboard's Analytics tab: players, sessions, retention and play."""
    names = {"classes": list(CLASSES), "races": list(RACES), "specializations": list(SPECIALIZATIONS),
             "areas": {str(area_id): area.name for area_id, area in areas.items()},
             "quests": {quest_id: quest.name for quest_id, quest in world.quests.items()}}
    with open_db() as db:
        analytics.prune(db)
        return analytics.report(db, days, names)


@router.post("/v1/realms", response_class=PlainTextResponse)
def list_realms() -> str:
    # Public: the ROM asks before it has a credential for any realm.
    with open_db() as connection:
        online = connection.execute(
            "SELECT COUNT(*) FROM room_presence WHERE last_seen > %s", (time.time() - 10,)
        ).fetchone()[0]
    records = []
    for realm in load_realms():
        # Only this server's own population is known; remote realms report "--".
        players = f"{min(online, 99):02d}" if realm["origin"] == "self" else "--"
        records.append(f"{realm['id']:02d}{players}{realm['name']:<12}")
    return str(len(records)) + "".join(records)


@router.post("/v1/realms/{realm_id}", response_class=PlainTextResponse)
def realm_origin(realm_id: Annotated[int, PathParam(ge=1, le=99)]) -> str:
    for realm in load_realms():
        if realm["id"] == realm_id:
            # "=" tells the ROM to keep talking to the server that sent the list.
            return "=" if realm["origin"] == "self" else realm["origin"]
    raise HTTPException(status_code=404, detail="Unknown realm")


# ---- Characters ------------------------------------------------------------

SUMMARY_COLUMNS = "character_id, name, gender, race, class, specialization, level"


def character_record(row: tuple) -> str:
    # 18 bytes: what the ROM needs for character select. Full sheets come from /v1/armory.
    character_id, name, gender, race, hero_class, specialization, level = row
    return (f"{character_id % 10000:04d}{gender}{race}{hero_class}{specialization}"
            f"{level:02d}{name:<8}")


def character_list(connection: psycopg.Connection, player: int) -> str:
    rows = connection.execute(
        f"SELECT {SUMMARY_COLUMNS} FROM characters WHERE player_id = %s "
        "ORDER BY character_id LIMIT 9", (player,),
    ).fetchall()
    return str(len(rows)) + "".join(character_record(row) for row in rows)


@router.post("/v1/characters", response_class=PlainTextResponse)
def list_characters(player: int = Depends(player_id)) -> str:
    with open_db() as connection:
        return character_list(connection, player)


@router.post("/v1/characters/{gender}/{race}/{hero_class}/{specialization}/{name}",
          response_class=PlainTextResponse)
def create_character(
    gender: Annotated[int, PathParam(ge=0, le=1)],
    race: Annotated[int, PathParam(ge=0, le=2)],
    hero_class: Annotated[int, PathParam(ge=0, le=2)],
    specialization: Annotated[int, PathParam(ge=0, le=2)],
    name: str,
    world: LiveWorld,
    player: int = Depends(player_id),
) -> str:
    if not NEW_CHARACTER_NAME.fullmatch(name):
        return "BADNM"
    stats = dict(STARTING_STATS)
    stats[SPECIALIZATION_STAT[specialization]] += SPECIALIZATION_BONUS
    with open_db() as connection:
        connection.execute("LOCK TABLE characters IN EXCLUSIVE MODE")
        owner = connection.execute(
            "SELECT player_id, gender, race, class, specialization FROM characters WHERE name = %s",
            (name,),
        ).fetchone()
        if owner is not None:
            # A retried request after a lost reply finds its own identical character.
            if owner == (player, gender, race, hero_class, specialization):
                return character_list(connection, player)
            return "TAKEN"
        count = connection.execute(
            "SELECT COUNT(*) FROM characters WHERE player_id = %s", (player,)
        ).fetchone()[0]
        if count >= MAX_CHARACTERS:
            return "LIMIT"
        # A player's first hero is active at once; later heroes wait for /enter.
        # Always set active explicitly: the column defaults to true (016) so
        # the previous release still works on this schema during rollback.
        active = not connection.execute(
            "SELECT EXISTS (SELECT 1 FROM characters WHERE player_id = %s AND active)", (player,)
        ).fetchone()[0]
        if active:
            # A legacy profile without a hero can still have a saved position.
            connection.execute("DELETE FROM player_positions WHERE player_id=%s", (player,))
        columns = ["player_id", "name", "gender", "race", "class", "specialization", "active", *stats]
        character_id = connection.execute(
            f"INSERT INTO characters ({', '.join(columns)}) "
            f"VALUES ({', '.join(['%s'] * len(columns))}) RETURNING character_id",
            (player, name, gender, race, hero_class, specialization, active, *stats.values()),
        ).fetchone()[0]
        gear.wear_starting_gear(connection, world, character_id, HERO_CLASSES[hero_class])
        tutorial.notice(connection, character_id, "TALK TO VALE: SEE !")
        return character_list(connection, player)


def owned_character(connection: psycopg.Connection, player: int, name: str) -> int | None:
    row = connection.execute(
        "SELECT character_id FROM characters WHERE player_id = %s AND name = %s FOR UPDATE",
        (player, name),
    ).fetchone()
    return None if row is None else row[0]


def activate(connection: psycopg.Connection, player: int, chosen: int | None) -> None:
    """Make `chosen` the player's active hero, parking the previous one.

    The caller holds the room_presence lock. The outgoing hero leaves the
    room as if its presence had expired now: it keeps its spot and starts its
    offline recovery clock. `chosen` None leaves the player with no hero.
    """
    current = connection.execute(
        "SELECT character_id FROM characters WHERE player_id = %s AND active FOR UPDATE", (player,)
    ).fetchone()
    if current and current[0] == chosen:
        return
    now_ms = int(time.time() * 1000)
    left = connection.execute(
        "DELETE FROM room_presence WHERE player_id = %s RETURNING health_fraction", (player,)
    ).fetchone()
    spot = connection.execute(
        "DELETE FROM player_positions WHERE player_id = %s RETURNING x, y, area_id", (player,)
    ).fetchone()
    if current:
        connection.execute("DELETE FROM npc_conversations WHERE character_id = %s", current)
        service_orders.clear(connection, current[0])
        connection.execute("UPDATE forest_wolves SET target = NULL WHERE target = %s", current)
        connection.execute("""
            UPDATE characters SET active = false, saved_x = %s, saved_y = %s, saved_area = %s,
                offline_since_ms = CASE WHEN %s THEN %s ELSE offline_since_ms END,
                offline_health_fraction = CASE WHEN %s THEN %s ELSE offline_health_fraction END
            WHERE character_id = %s
        """, (*(spot or (None, None, None)), left is not None, now_ms,
              left is not None, left[0] if left else 0, current[0]))
    if chosen is None:
        return
    saved = connection.execute("""
        UPDATE characters SET active = true WHERE character_id = %s
        RETURNING saved_x, saved_y, saved_area
    """, (chosen,)).fetchone()
    # A hero that has never played starts at the area's spawn point.
    if saved[0] is not None:
        write_position(connection, player, *saved)


@router.post("/v1/characters/{name}/enter", response_class=PlainTextResponse)
def enter_character(request: Request, name: str, player: int = Depends(player_id)) -> str:
    if not CHARACTER_NAME.fullmatch(name):
        return "BADNM"
    with open_db() as connection:
        connection.execute("LOCK TABLE room_presence IN EXCLUSIVE MODE")
        chosen = owned_character(connection, player, name)
        if chosen is None:
            return "GONE"
        activate(connection, player, chosen)
        chapters.choose(connection, chosen)  # the latest; the chapter screen can pick another
        # Browsers send Origin with the web player's cross-site requests; FujiNet doesn't.
        analytics.record_client(connection, player, "web" if request.headers.get("origin") else "desktop")
    return "OK"


@router.post("/v1/characters/{name}/delete", response_class=PlainTextResponse)
def delete_character(name: str, player: int = Depends(player_id)) -> str:
    if not CHARACTER_NAME.fullmatch(name):
        return "BADNM"
    with open_db() as connection:
        connection.execute("LOCK TABLE room_presence IN EXCLUSIVE MODE")
        doomed = owned_character(connection, player, name)
        if doomed is not None:
            active = connection.execute(
                "SELECT active FROM characters WHERE character_id = %s", (doomed,)
            ).fetchone()[0]
            if active:
                # The earliest remaining hero takes over, for cartridges without slots.
                heir = connection.execute("""
                    SELECT character_id FROM characters WHERE player_id = %s AND character_id <> %s
                    ORDER BY character_id LIMIT 1
                """, (player, doomed)).fetchone()
                activate(connection, player, heir[0] if heir else None)
            connection.execute("DELETE FROM characters WHERE character_id = %s", (doomed,))
        # A retried delete after a lost reply finds the hero already gone.
        return character_list(connection, player)


GENDERS = ("Male", "Female")
RACES = ("Human", "Dwarf", "Elf")
CLASSES = ("Warrior", "Priest", "Mage")
SPECIALIZATIONS = ("Tough", "Quick", "Wise")


# Display order is shared with the cartridge's compact stat labels.
SHEET_PAGES = (
    ("health", "strength", "agility", "intelligence", "will", "stamina", "luck"),
    ("armor", "damage_rate", "hit_rate", "critical_strike", "dodge", "resist_magic", "skill_chance"),
)
PERCENT_STATS = {"hit_rate", "critical_strike", "dodge", "resist_magic", "skill_chance"}


# Every sheet reads the same lifetime XP and level thresholds in one snapshot.
SHEET_FROM = " FROM characters LEFT JOIN experience_levels USING (level)"


@router.post("/v1/sheet/{page}", response_class=PlainTextResponse)
def rom_character_sheet(page: Annotated[int, PathParam(ge=0, le=1)], xp: bool = False,
                        player: int = Depends(player_id)) -> str:
    fields = SHEET_PAGES[page]
    with open_db() as connection:
        connection.row_factory = dict_row
        row = connection.execute("SELECT *" + SHEET_FROM + " WHERE player_id = %s AND active",
                                 (player,)).fetchone()
    if row is None:
        return "NOCHR"
    sheet = character_sheet(row)
    identity = f"{sheet['race']} {sheet['hero_class']} {sheet['specialization']}"
    values = [str(sheet[field]) + ("%" if field in PERCENT_STATS else "") for field in fields]
    packet = f"S{page}{sheet['level']:02d}{identity:<20}" + "".join(value.rjust(12) for value in values)
    if xp:
        progress = (f"XP {sheet['level_experience']} / {sheet['experience_needed']}"
                    if sheet['experience_needed'] else "MAX LEVEL")
        packet += f" {progress:<19}"
    return packet


@router.post("/v1/say/{phrase}", response_class=PlainTextResponse)
def rom_say(world: LiveWorld, phrase: Annotated[int, PathParam(ge=0, le=6)], player: int = Depends(player_id)) -> str:
    """Quick chat: everyone in the room sees the phrase for a few seconds."""
    with open_db() as connection:
        row = connection.execute("SELECT character_id FROM characters WHERE player_id = %s AND active",
                                 (player,)).fetchone()
        if row is None:
            return "NOCHR"
        social.say(connection, row[0], phrase)
        tutorial.did(connection, world, row[0], "quick_chat")
    return "OK"


@router.post("/v1/party/{choice}", response_class=PlainTextResponse)
def rom_party(choice: Annotated[int, PathParam(ge=0, le=2)], player: int = Depends(player_id)) -> str:
    """Answer the pending party invitation (0 decline, 1 accept) or leave the party (2)."""
    with open_db() as connection:
        row = connection.execute("SELECT character_id FROM characters WHERE player_id = %s AND active",
                                 (player,)).fetchone()
        if row is None:
            return "NOCHR"
        if choice == 2:
            social.leave(connection, row[0])
        else:
            social.answer(connection, row[0], choice == 1)
    return "OK"


def active_sheet(connection, player: int) -> dict:
    connection.row_factory = dict_row
    row = connection.execute("SELECT *" + SHEET_FROM + " WHERE player_id = %s AND active", (player,)).fetchone()
    connection.row_factory = tuple_row
    return character_sheet(row)


# Opening one of these screens is a tutorial step.
SCREEN_LESSONS = {0: "open_character", 6: "open_party", 10: "open_bag", atlas.LANDS_SCREEN: "open_map"}


@router.post("/v1/screen/{screen}/{page}/{selection}", response_class=PlainTextResponse)
def rom_screen(world: LiveWorld, areas: LiveAreas, screen: Annotated[int, PathParam(ge=0, le=22)],
               page: Annotated[int, PathParam(ge=0, le=9)], selection: Annotated[int, PathParam(ge=0, le=31)],
               player: int = Depends(player_id)):
    """A page of a server-composed cartridge screen (see screens.py; 15-18 the map, atlas.py;
    19-22 a special move and its key)."""
    if screen == 1 and page >= 6:
        return Response(content=atlas.art(page), media_type="application/octet-stream")
    with open_db() as connection:
        if screen >= screens.SCREEN_MOVE:
            reply = screens.move_screen(connection, world, player, screen, page, selection)
        elif screen >= atlas.LANDS_SCREEN:
            reply = atlas.map_screen(connection, areas, player, screen, selection)
        elif screen == 0:
            reply = screens.character_screen(connection, world, player, page, active_sheet, selection)
        elif screen == 9:
            reply = screens.chapter_screen(connection, player, page, selection)
        elif screen == 10:
            reply = screens.bag_screen(connection, world, player, selection)
        elif screen == 14:
            reply = screens.party_screen(connection, player, screen, page, selection)
        elif screen >= 11:
            reply = screens.item_screen(connection, world, player, screen, page, selection)
        elif screen == 8:
            reply = screens.talent_screen(connection, world, player, page, selection)
        elif screen >= 6:
            reply = screens.party_screen(connection, player, screen, page, selection)
        else:
            reply = screens.item_screen(connection, world, player, screen, page, selection)
        if screen in SCREEN_LESSONS:
            tutorial.player_did(connection, world, player, SCREEN_LESSONS[screen])
    if isinstance(reply, bytes):
        return Response(content=reply, media_type="application/octet-stream")
    return "NOCHR" if reply is None else reply


@router.get("/v1/armory")
def armory_directory(search: Annotated[str, Query(max_length=8)] = "",
                     after: Annotated[str, Query(max_length=8)] = "") -> dict:
    """Browse saved heroes by name, including those outside the realm."""
    with open_db(timeout=2) as db:
        rows = db.execute("""
            SELECT name, class, level FROM characters
            WHERE starts_with(name, %s) AND name > %s ORDER BY name LIMIT %s
        """, (search.upper(), after.upper(), PAGE_SIZE + 1)).fetchall()
    return {
        "characters": [{"name": name, "hero_class": CLASSES[cls], "level": level}
                       for name, cls, level in rows[:PAGE_SIZE]],
        "next_after": rows[PAGE_SIZE - 1][0] if len(rows) > PAGE_SIZE else None,
    }


@router.get("/v1/armory/{name}")
def armory(name: str, world: LiveWorld) -> dict:
    """Public character sheet and carried items for the dashboard armory."""
    with open_db(timeout=2) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        db.row_factory = dict_row
        row = db.execute("SELECT *" + SHEET_FROM + " LEFT JOIN player_colors USING (player_id)"
                         " WHERE name = %s", (name.upper(),)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="No such character")
        stacks = db.execute("SELECT item_id, quantity FROM character_inventory WHERE character_id = %s"
                            " ORDER BY item_id",
                            (row["character_id"],)).fetchall()
    inventory = []
    for stack in stacks:
        item = world.items.get(stack["item_id"])
        inventory.append({
            "name": item.name if item else stack["item_id"].replace("_", " ").title(),
            "quantity": stack["quantity"], "rarity": item.rarity if item else None,
        })
    return {**character_sheet(row), "color_slot": row["slot"], "inventory": inventory}


def character_sheet(row):
    sheet = {key: row[key] for key in ("name", "level", "experience", *STARTING_STATS)}
    if row["meal_until_ms"] > int(time.time() * 1000):
        sheet["will"] += row["meal_will"]
    sheet["experience_needed"] = row["required_xp"] or 0
    sheet["level_experience"] = row["experience"] - row["starting_xp"] if row["required_xp"] else 0
    # In an earlier chapter the hero plays at its top level and earns no XP.
    sheet["chapter"] = row.get("chapter") or chapters.latest(sheet["level"])
    if sheet["level"] > chapters.effective_level(sheet["level"], sheet["chapter"]):
        sheet["level"] = chapters.effective_level(sheet["level"], sheet["chapter"])
        sheet["experience_needed"] = sheet["level_experience"] = 0
        sheet["chapter_capped"] = True
    sheet.update(gender=GENDERS[row["gender"]], race=RACES[row["race"]],
                 hero_class=CLASSES[row["class"]],
                 specialization=SPECIALIZATIONS[row["specialization"]])
    return sheet


DASHBOARD_FILES = Path(__file__).with_name("dashboard") / "public"


class DashboardAssets(StaticFiles):
    # Only the shared shell and public artwork are anonymous. Authorize new
    # files by default, including reports and embedded screenshot requests.
    PUBLIC = frozenset({"index.html", "dashboard.js", "dashboard.css", "press-start.ttf",
                        "font-license.txt", "dagre-graphlib-license.txt", "armory-terrace.webp"})

    async def get_response(self, path, scope):
        if path in self.PUBLIC:
            return await super().get_response(path, scope)
        await run_in_threadpool(access.require_snapshot, Request(scope), Response())
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "private, no-store"
        return response


@router.get("/dashboard", include_in_schema=False)
def dashboard():
    return FileResponse(DASHBOARD_FILES / "index.html", headers={"Cache-Control": "no-cache"})


# A release owns its marker, so rollback restores the previous deployment time.
_GIT_RESTART = Path(__file__).resolve().parent.parent / "git-restart.json"


def last_git_restart():
    try:
        record = json.loads(_GIT_RESTART.read_text())
        commit = record["commit"]
        restarted_at = record["restarted_at"]
        if re.fullmatch(r"[0-9a-f]{40}", commit) and type(restarted_at) is int and restarted_at > 0:
            return {"commit": commit, "restarted_at": restarted_at}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


# systemd supplies one identifier for the lifetime of a service invocation.
_server_instance = os.environ.get("INVOCATION_ID") or secrets.token_hex(16)


@router.get("/v1/dashboard", dependencies=[Depends(access.require_snapshot)])
def dashboard_state(request: Request, areas: LiveAreas):
    """Share a short-lived snapshot among authorized staff on this worker."""
    state = request.app.state
    with state.dashboard_lock:
        if time.monotonic() >= state.dashboard_expires:
            try:
                with open_db(timeout=2) as db:
                    db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                    db.execute("SET LOCAL statement_timeout = '2s'")
                    now = time.time()
                    rows = db.execute("""
                        SELECT h.name, h.class, h.level, c.slot, p.x, p.y, p.area_id
                        FROM room_presence r
                        JOIN characters h ON h.player_id = r.player_id AND h.active
                        JOIN player_colors c ON c.player_id = r.player_id
                        JOIN player_positions p ON p.player_id = r.player_id
                        WHERE r.last_seen > %s ORDER BY h.name
                    """, (now - 10,)).fetchall()
                    profiles, heroes = db.execute("""
                        SELECT (SELECT COUNT(*) FROM players), (SELECT COUNT(*) FROM characters)
                    """).fetchone()
                    events = db.execute("""
                        SELECT event_id, kind, character_name FROM dashboard_events
                        ORDER BY event_id DESC LIMIT 128
                    """).fetchall()
                phase = daylight(now)[0]
                state.dashboard_snapshot = {
                    "server_instance": _server_instance,
                    "events": [{"id": str(event_id), "kind": kind, "name": name}
                               for event_id, kind, name in reversed(events)],
                    "updated": int(now), "capacity": ROOM_COLORS,
                    "profiles": profiles, "heroes": heroes,
                    "last_git_restart": last_git_restart(),
                    "realm": os.environ.get("INTV_REALM_NAME", "FINKEEP"),
                    "map": areas[START_AREA_ID].for_phase(phase).layout.rows,
                    "areas": [{"id": area_id, "name": area.name, "map": area.for_phase(phase).layout.rows,
                               "innkeeper": ({"x": keeper.position.x, "y": keeper.position.y, "name": keeper.name}
                                             if (keeper := area.innkeeper) else None),
                               "connections": sorted({link.area for link in area.exits.values()} | set(area.edges.values())),
                               "exits": [{"x": x, "y": y, "to": link.area}
                                         for (x, y), link in area.exits.items()]}
                              for area_id, area in sorted(areas.items())],
                    "players": [{"name": name, "class": CLASSES[cls], "level": level,
                                 "slot": slot, "x": x, "y": y, "area_id": area_id}
                                for name, cls, level, slot, x, y, area_id in rows],
                }
            except psycopg.Error:
                state.dashboard_snapshot = None
            state.dashboard_expires = time.monotonic() + 3
        if state.dashboard_snapshot is None:
            raise HTTPException(status_code=503, detail="Realm snapshot unavailable")
        return state.dashboard_snapshot


@router.get("/v1/dashboard/database/{collection}", dependencies=[Depends(access.require_admin)])
def database_page(collection: Collection, page: Annotated[int, Query(ge=1, le=2147483647)] = 1):
    if collection == "characters":
        table = "characters"
        fields = ", ".join(("name", "level", "gender", "race", "class", "specialization",
                            "experience", "starting_xp", "required_xp", "meal_will", "meal_until_ms", *STARTING_STATS))
        query = f"SELECT {fields}" + SHEET_FROM + " ORDER BY name"
    else:
        table, query = QUERIES[collection]
    try:
        with open_db(timeout=2) as db:
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            db.execute("SET LOCAL statement_timeout = '2s'")
            total = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
            current = min(page, pages)
            db.row_factory = dict_row
            rows = db.execute(query + " LIMIT %s OFFSET %s",
                              (PAGE_SIZE, (current - 1) * PAGE_SIZE)).fetchall()
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="Realm records unavailable") from None
    if collection == "characters":
        rows = [character_sheet(row) for row in rows]
    return {"collection": collection, "page": current, "pages": pages, "page_size": PAGE_SIZE,
            "total": total, "rows": rows}


# Sites allowed to run the web player against this realm (INTV_WEB_ORIGINS
# replaces the list, space separated).
WEB_ORIGINS = "https://leliaonline.com https://www.leliaonline.com http://leliaonline.com http://www.leliaonline.com"


def create_app(world_path: str | Path | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI):
        world = initialize_world(world_path)
        areas = build_areas(world)
        application.state.world = world
        application.state.areas = areas
        application.state.dashboard_expires = 0.0
        try:
            logging.getLogger("uvicorn.error").info("[SERVER] Ready for connections.")
            yield
        finally:
            del application.state.areas
            del application.state.world

    application = FastAPI(lifespan=lifespan)
    application.state.dashboard_lock = Lock()
    application.state.dashboard_snapshot = None
    application.state.dashboard_expires = 0.0
    application.include_router(router)
    application.include_router(access.router)
    # The web player (client/web) runs on the project site and calls the realm.
    origins = os.environ.get("INTV_WEB_ORIGINS", WEB_ORIGINS).split()
    application.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
                               allow_headers=["Content-Type"])
    application.mount("/dashboard/assets", DashboardAssets(directory=DASHBOARD_FILES), name="dashboard-assets")
    # Optional, separately built static web player. Only publish its public files.
    if directory := os.environ.get("INTV_WEB_PLAYER_DIR"):
        application.mount("/v1/web", StaticFiles(directory=directory, html=True), name="web-player")
    return application


app = create_app()
