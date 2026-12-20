"""Parties of three and quick-chat phrases.

Room replies carry an 8-byte social block (see PROTOCOL.md): ``$``, the color
slots of party positions 0-2 present in the room, the latest phrase said in
the room (slot, phrase digit, sequence digit) and the slot of a hero inviting
the caller. ``-`` fills anything absent.
"""
import time

PHRASES = ("YES", "NO", "COME HERE", "ATTACK", "STOP", "HEAL ME", "PROTECT ME")
PARTY_SIZE = 3
CHAT_MS = 3000
INVITE_MS = 30000


def now_ms() -> int:
    return int(time.time() * 1000)


def party_of(db, character_id: int) -> list[tuple[int, int]]:
    """[(position, character id)] of the caller's party, or []."""
    return db.execute("""SELECT m.position, m.character_id FROM party_members m
                         JOIN party_members me ON me.party_id = m.party_id
                         WHERE me.character_id = %s ORDER BY m.position""", (character_id,)).fetchall()


def say(db, character_id: int, phrase: int) -> None:
    db.execute("""INSERT INTO room_chat (character_id, phrase, seq, said_ms) VALUES (%s, %s, 1, %s)
                  ON CONFLICT (character_id) DO UPDATE SET phrase = excluded.phrase,
                  seq = room_chat.seq + 1, said_ms = excluded.said_ms""", (character_id, phrase, now_ms()))


def invite(db, from_character: int, to_character: int) -> str:
    """Invite a hero; returns a short status line for the screen."""
    if from_character == to_character:
        return "THAT IS YOU"
    if party_of(db, to_character):
        return "ALREADY IN A PARTY"
    members = party_of(db, from_character)
    if len(members) >= PARTY_SIZE:
        return "YOUR PARTY IS FULL"
    db.execute("""INSERT INTO party_invites (to_character, from_character, created_ms) VALUES (%s, %s, %s)
                  ON CONFLICT (to_character) DO UPDATE SET from_character = excluded.from_character,
                  created_ms = excluded.created_ms""", (to_character, from_character, now_ms()))
    return "INVITE SENT"


def answer(db, character_id: int, accept: bool) -> None:
    row = db.execute("DELETE FROM party_invites WHERE to_character = %s RETURNING from_character, created_ms",
                     (character_id,)).fetchone()
    if not accept or row is None or now_ms() - row[1] > INVITE_MS or party_of(db, character_id):
        return
    inviter = row[0]
    members = party_of(db, inviter)
    if not members:
        party_id = db.execute("INSERT INTO parties DEFAULT VALUES RETURNING party_id").fetchone()[0]
        db.execute("INSERT INTO party_members (character_id, party_id, position) VALUES (%s, %s, 0)",
                   (inviter, party_id))
        members = [(0, inviter)]
    else:
        party_id = db.execute("SELECT party_id FROM party_members WHERE character_id = %s",
                              (inviter,)).fetchone()[0]
    free = [p for p in range(PARTY_SIZE) if p not in {pos for pos, _ in members}]
    if free:
        db.execute("INSERT INTO party_members (character_id, party_id, position) VALUES (%s, %s, %s)",
                   (character_id, party_id, free[0]))


def leave(db, character_id: int) -> None:
    row = db.execute("DELETE FROM party_members WHERE character_id = %s RETURNING party_id",
                     (character_id,)).fetchone()
    if row is None:
        return
    left = db.execute("SELECT count(*) FROM party_members WHERE party_id = %s", (row[0],)).fetchone()[0]
    if left < 2:  # a party of one is no party
        db.execute("DELETE FROM parties WHERE party_id = %s", (row[0],))


# The realm's average time to answer a room poll, in milliseconds (moving
# average over recent polls, this process only).
_server_ms = [0.0]


def server_time(ms: float) -> None:
    _server_ms[0] = ms if not _server_ms[0] else _server_ms[0] * 0.95 + ms * 0.05


def server_ms() -> int:
    return round(_server_ms[0])


def ping_text(frames) -> str:
    """A cartridge round trip in milliseconds (60 frames a second), or --."""
    return "--" if frames is None else str(round(frames * 1000 / 60))


def tenths(value: int) -> str:
    """0 only at zero; 1 up to 10 points; 9 from 81 to full."""
    return str(min(9, -(-max(0, value) // 10)))


def party_block(db, character_id: int, full: bool = False, wide: bool = False) -> tuple[str, list[int]]:
    """`%`, a count and, per other party member wherever it is: its position,
    the first two letters of its name and its health and energy in tenths
    (`full`: `$` instead of `%` and three right-aligned characters each;
    `wide` as well: `#` and the first six letters of the name); with the
    members' character ids in that order."""
    rows = db.execute("""SELECT m.position, c.name,
                                CASE WHEN c.corpse_area IS NULL THEN c.health ELSE 0 END, c.energy,
                                c.character_id
                         FROM party_members m
                         JOIN party_members me ON me.party_id = m.party_id
                         JOIN characters c ON c.character_id = m.character_id
                         WHERE me.character_id = %s AND m.character_id <> %s
                         ORDER BY m.position LIMIT 2""", (character_id, character_id)).fetchall()
    def value(points):
        return f"{max(0, min(points, 999)):>3}" if full else tenths(points)
    letters = 6 if wide else 2
    return ("#" if wide else "$" if full else "%") + str(len(rows)) + "".join(
        str(position) + (name.upper() + " " * letters)[:letters] + value(health) + value(energy)
        for position, name, health, energy, _ in rows), [row[4] for row in rows]


def social_block(db, character_id: int, roster) -> str:
    """The 8-byte block for a room reply. `roster` is [(slot, x, y, player id)]."""
    players = [pid for *_, pid in roster]
    rows = db.execute("SELECT player_id, character_id FROM characters WHERE active AND player_id = ANY(%s)",
                      (players,)).fetchall()
    slot_of = {}
    for slot, _x, _y, pid in roster:
        for p, c in rows:
            if p == pid:
                slot_of[c] = chr(65 + slot)
    party = ["-"] * PARTY_SIZE
    for position, member in party_of(db, character_id):
        party[position] = slot_of.get(member, "-")
    chat = "---"
    said = db.execute("""SELECT character_id, phrase, seq FROM room_chat
                         WHERE character_id = ANY(%s) AND said_ms > %s ORDER BY said_ms DESC LIMIT 1""",
                      (list(slot_of), now_ms() - CHAT_MS)).fetchone()
    if said:
        chat = slot_of[said[0]] + str(said[1]) + str(said[2] % 10)
    invited = db.execute("SELECT from_character FROM party_invites WHERE to_character = %s AND created_ms > %s",
                         (character_id, now_ms() - INVITE_MS)).fetchone()
    inviter = slot_of.get(invited[0], "-") if invited else "-"
    return "$" + "".join(party) + chat + inviter
