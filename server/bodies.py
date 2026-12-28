"""Bodies on the ground: spirits' bodies, and bodies left behind by heroes who
returned to life in the last five minutes (migration 038). Everyone in the
room sees them."""

from world import CARD

MAILBOX = 129  # bytes in the FujiNet reply mailbox
MAX_BODIES = 4


def body_cells(db, area_id: int, chapter: int, now: float, instance: int | None = None) -> list[tuple[int, int]]:
    """Bodies in this room and chapter; in an instanced room (`instance` set),
    only those of heroes in the same copy."""
    rows = db.execute("""
        SELECT corpse_x, corpse_y FROM characters
        WHERE active AND corpse_area = %(area)s AND chapter = %(chapter)s
              AND (%(instance)s::int IS NULL OR instance_id = %(instance)s)
        UNION
        SELECT b.x, b.y FROM lingering_bodies AS b JOIN characters AS c USING (character_id)
        WHERE b.area_id = %(area)s AND b.expires_at > %(now)s AND c.chapter = %(chapter)s
              AND (%(instance)s::int IS NULL OR c.instance_id = %(instance)s)
        """, {"area": area_id, "chapter": chapter, "now": now, "instance": instance}).fetchall()
    return sorted({(x // CARD, y // CARD) for x, y in rows})


def body_block(cells: list[tuple[int, int]], room: int) -> str:
    """`*`, a count digit, then column and row as ASCII `A` plus the card index.

    Only as many bodies as fit in the `room` bytes left in the mailbox.
    """
    if room < 2:
        return ""
    fit = min(MAX_BODIES, len(cells), (room - 2) // 2)
    return "*" + str(fit) + "".join(chr(65 + x) + chr(65 + y) for x, y in cells[:fit])


# Harvest spot kinds as the ROM draws them (lowercase: used up, for later).
SPOT_CODES = {"copper_node": "C", "honeyweed": "H", "wolf_body": "W", "woodcutter": "L", "woodcutter_hurt": "l"}
MAX_SPOTS = 6


def spot_block(spots, room: int) -> str:
    """`^`, a count digit, then column, row (ASCII `A` plus the card index) and
    kind code for each harvest spot that fits in the `room` bytes left."""
    if room < 2:
        return ""
    fit = min(MAX_SPOTS, len(spots), (room - 2) // 3)
    return "^" + str(fit) + "".join(chr(65 + x) + chr(65 + y) + SPOT_CODES[kind] for x, y, kind in spots[:fit])
