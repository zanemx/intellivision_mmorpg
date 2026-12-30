"""The map screen (keypad 8): four server-composed pages.

Screen 15 FINKEEP LANDS and 16 FINKEEP CASTLE are top-down grids of room
blocks the disc moves a cursor over; 17 LELIA is the land as a picture; 18
THIS ROOM lists the room's exits, who is in it and where the party is. ENTER
(the top button) goes on to the next page: lands, castle, Lelia, this room,
lands again. CLEAR goes back to the lands page, keypad 8 closes the map.

Rooms sit on a page by map ID (LANDS and CASTLE below); a road is drawn
between two neighbouring blocks when a gate or an open edge joins them (a
wide road for an open edge). A room not placed shows its host's block: the
inn and its basement are the village, the castle's rooms are the courtyard
on the lands page, and every Haunted Cellar room is one block.

Selection 31 asks for the page centred on the caller: the cursor starts on
their room, and the first row starts with ``@`` and the cell's number (48 + n)
so the cartridge moves its selection there.
"""
import screens
from screens import WHITE, YELLOW, RED, clean

LANDS_SCREEN, CASTLE_SCREEN, WORLD_SCREEN, ROOM_SCREEN = 15, 16, 17, 18
HERE = 31
ART_VERSION = "["  # screen 1 pages 6-7 (the cartridge maps "[" to "`" there)

FOREST, FIELD, WATER, TOWN, STONE, CELLAR, HAUNT = 4, 5, 1, 3, 8, 11, 15
# map_id: (column, row, block color) on a 5 x 5 grid; blocks are 3 cards wide.
LANDS = {
    "fenris_den": (0, 0, FOREST), "pine_hollow": (1, 0, FOREST), "old_mine_road": (2, 0, FOREST),
    "briarwood": (0, 1, FOREST), "forest_entrance": (1, 1, FOREST), "castle_backlands": (2, 1, FIELD),
    "grobers_lake": (3, 1, WATER), "west_fields": (1, 2, FIELD), "finkeep_courtyard": (2, 2, STONE),
    "east_pasture": (3, 2, FIELD), "graveyard": (1, 3, TOWN), "village_exterior": (2, 3, TOWN),
    "village_market": (3, 3, TOWN), "trainers_hall": (4, 3, TOWN), "training_grounds": (2, 4, FIELD),
    "crafters_yard": (3, 4, TOWN),
}
LANDS_HOSTS = {"copper_bell_inn": "village_exterior", "copper_bell_basement": "village_exterior"}
# map_id: (column, row, block color) on a 6 x 4 grid: columns 0-2 the ground
# floor, 3-5 the upper floor (rows 0-1) and the cellars (rows 2-3); 2 cards wide.
CASTLE = {
    "castle_arcane_study": (0, 0, STONE), "castle_throne_room": (1, 0, STONE), "castle_workshop": (2, 0, STONE),
    "castle_dining_hall": (0, 1, STONE), "castle_great_hall": (1, 1, STONE),
    "castle_physicians_ward": (2, 1, STONE), "castle_kitchen": (0, 2, STONE),
    "castle_gatehouse": (1, 2, STONE), "castle_guardroom": (2, 2, STONE),
    "castle_west_tower": (3, 0, STONE), "castle_royal_quarters": (4, 0, STONE),
    "castle_east_tower": (5, 0, STONE), "castle_guest_rooms": (3, 1, STONE),
    "castle_upper_gallery": (4, 1, STONE), "castle_barracks": (5, 1, STONE),
    "castle_cellar_stairs": (3, 2, CELLAR), "castle_larder": (4, 2, CELLAR),
    "castle_grain_store": (3, 3, CELLAR), "castle_wine_cellar": (4, 3, CELLAR),
    "haunted_cellar": (5, 3, HAUNT),
}
# Lelia (screen 17): "#" land, "F" Finkeep, "?" a land nobody has reached.
LELIA = (
    "    ####      ####  ",
    "  #######    ###### ",
    " ###?#####   ##?### ",
    " ###FFFF###   ##### ",
    " ##FFFFF####  ####  ",
    "  #FFFF##?#    ##   ",
    "   #######     #?#  ",
    "    ####      ##    ",
)
LAND, FINKEEP_GREEN = 11, 5

# GRAM cards 26-36 (screen 1 page 6): ^A block, ^B road across, ^C road down,
# ^D wide road across, ^E wide road down, ^F the hero, ^G ^H ^I the cursor's
# frame (left, middle, right), ^J the frame's middle with the hero in it, ^K a
# room not yet visited (a gray checker).
CARDS = (
    ["########"] * 8,
    ["........"] * 3 + ["########"] * 2 + ["........"] * 3,
    ["...##..."] * 8,
    ["........"] * 2 + ["########"] * 4 + ["........"] * 2,
    ["..####.."] * 8,
    ["...##...", "...##...", "..####..", ".#.##.#.", "..####..", "..#..#..", "..#..#..", "..#..#.."],
    ["########", "#.......", "#.......", "#.......", "#.......", "#.......", "#.......", "########"],
    ["########", "........", "........", "........", "........", "........", "........", "########"],
    ["########", ".......#", ".......#", ".......#", ".......#", ".......#", ".......#", "########"],
    ["########", "...##...", "..####..", ".#.##.#.", "..####..", "..#..#..", "..#..#..", "########"],
    ["#.#.#.#.", ".#.#.#.#"] * 4,
)
BLOCK, ROAD_H, ROAD_V, WIDE_H, WIDE_V, HERO, FRAME_L, FRAME_M, FRAME_R, FRAME_HERO, UNSEEN = (
    f"^{chr(65 + i)}" for i in range(11))
UNSEEN_COLOR = 8  # gray


def art(page: int) -> bytes:
    """Screen 1 page 6: the map's cards; page 7 is blank (128 bytes each)."""
    if page != 6:
        return bytes(128)
    out = bytearray()
    for card in CARDS:
        out += bytes(int(row.replace("#", "1").replace(".", "0"), 2) for row in card)
    return bytes(out.ljust(128, b"\0"))


def encode(cells: dict, row: int) -> str:
    """One screen row from {(row, col): (token, color)}: blank runs jump with
    "{", a run of three or more equal cards repeats with "`" and a count."""
    text, col, last = "", 0, None
    filled = sorted(c for (r, c) in cells if r == row)
    i = 0
    while i < len(filled):
        c = filled[i]
        if c - col >= 2:
            text += "{" + chr(48 + c)
        else:
            text += " " * (c - col)
        token, color = cells[(row, c)]
        run = 1
        while i + run < len(filled) and filled[i + run] == c + run and cells[(row, c + run)] == (token, color):
            run += 1
        if color != last:
            text += f"~{color:X}"
            last = color
        text += f"`{chr(48 + run)}{token}" if run >= 3 else token * run
        col = c + run
        i += run
    return text


def put(cells: dict, row: int, col: int, text: str, color: int = WHITE) -> None:
    for i, ch in enumerate(clean(text)[:20 - col]):
        cells[(row, col + i)] = (ch, color)


def page_rows(title: str, page: int, cells: dict, start: str = "") -> list[str]:
    head = f"{start}~{YELLOW}{title:<17}~{WHITE}{page}/4"
    return [head] + [encode(cells, r) for r in range(1, 12)]


def visited(db, player: int) -> set[int]:
    """Areas the active hero has been to."""
    return {area for area, in db.execute("""
        SELECT v.area_id FROM character_visits v JOIN characters c ON c.character_id = v.character_id
        WHERE c.player_id = %s AND c.active""", (player,))}


def seen_keys(areas, layout, hosts, been: set[int], here) -> set[str]:
    """The page's blocks the hero has been to (a host counts as seen with any
    of its rooms), plus their own."""
    keys = {placed(areas, layout, hosts, area_id) for area_id in been} | {here}
    return {key for key in keys if key}


def hero_area(db, player: int) -> int | None:
    row = db.execute("SELECT area_id FROM player_positions WHERE player_id = %s", (player,)).fetchone()
    return row[0] if row else None


def placed(areas, layout: dict, hosts: dict, area_id: int | None) -> str | None:
    """The layout key whose block stands for that area on a page."""
    area = areas.get(area_id) if area_id is not None else None
    if area is None:
        return None
    if area.instance_zone == "haunted_cellar" and "haunted_cellar" in layout:
        return "haunted_cellar"
    if area.map_id in layout:
        return area.map_id
    if area.map_id in hosts:
        return hosts[area.map_id]
    if "finkeep_courtyard" in layout and area.map_id.startswith(("castle_", "haunted_")):
        return "finkeep_courtyard"
    return None


def links(areas, layout: dict, hosts: dict) -> dict:
    """{(key, key): wide} for each gate or open edge between two placed blocks."""
    joined = {}
    for area_id, area in areas.items():
        a = placed(areas, layout, hosts, area_id)
        if a is None:
            continue
        for target, wide in ([(e.area, False) for e in area.exits.values()]
                             + [(t, True) for t in area.edges.values()]):
            b = placed(areas, layout, hosts, target)
            if b and b != a:
                key = tuple(sorted((a, b)))
                joined[key] = joined.get(key, False) or wide
    return joined


def names(areas, layout: dict) -> dict:
    by_map = {area.map_id: area.name for area in areas.values()}
    found = {key: by_map.get(key, key.replace("_", " ").title()) for key in layout}
    if "haunted_cellar" in found:
        found["haunted_cellar"] = "Haunted Cellar"
    return found


def grid_page(areas, player_area, selection, *, layout, hosts, columns, rows, width, origin,
              title, page, target, labels=(), road_color=False, been=frozenset()):
    """A page of room blocks: (column, row) to card (x, y) by `origin`. A room
    the hero hasn't been to is a gray checker with "???" for its name."""
    here = placed(areas, layout, hosts, player_area)
    seen = seen_keys(areas, layout, hosts, been, here)
    cell_of = {key: row * columns + col for key, (col, row, _) in layout.items()}
    count = columns * rows
    start = ""
    if selection == HERE:
        selection = cell_of.get(here, 0)
        start = "@" + chr(48 + selection)
    selection = min(selection, count - 1)
    cells, label = {}, ""
    for key, (col, row, color) in layout.items():
        x, y = origin(col, row)
        chosen = cell_of[key] == selection
        middle = (FRAME_HERO if key == here else FRAME_M) if chosen else (HERO if key == here else BLOCK)
        unseen = key not in seen
        tokens = ([FRAME_L] + [middle] * (width - 2) + [FRAME_R]) if chosen else [UNSEEN if unseen else BLOCK] * width
        if not chosen and key == here:
            tokens[width // 2] = HERO
        for i, token in enumerate(tokens):
            cells[(y, x + i)] = (token, YELLOW if chosen or token == HERO else UNSEEN_COLOR if unseen else color)
        if chosen:
            label = "???" if unseen else names(areas, layout)[key]
    for (a, b), wide in links(areas, layout, hosts).items():
        if a not in seen and b not in seen:
            continue  # a road shows once the hero has been to one of its ends
        (ac, ar, _), (bc, br, _) = layout[a], layout[b]
        ax, ay = origin(ac, ar)
        bx, by = origin(bc, br)
        # Castle corridors take their rooms' color; a door between two kinds of
        # room (the cellar's iron door) and the lands' roads are yellow.
        color = layout[a][2] if road_color and layout[a][2] == layout[b][2] else YELLOW
        if ar == br and abs(ac - bc) == 1 and abs(ax - bx) == width + 1:
            cells[(ay, min(ax, bx) + width)] = (WIDE_H if wide else ROAD_H, color)
        elif ac == bc and abs(ar - br) == 1 and abs(ay - by) == 2:
            cells[(min(ay, by) + 1, ax + width // 2)] = (WIDE_V if wide else ROAD_V, color)
    for row, col, text in labels:
        put(cells, row, col, text)
    put(cells, 11, 0, label)
    header = f"W{chr(96 + columns)}{chr(48 + count)}{chr(48 + target)}{ART_VERSION}"
    return header, page_rows(title, page, cells, start)


def lands_screen(db, areas, player: int, selection: int) -> str:
    header, rows = grid_page(areas, hero_area(db, player), selection, layout=LANDS, hosts=LANDS_HOSTS,
                             been=visited(db, player),
                             columns=5, rows=5, width=3, origin=lambda c, r: (c * 4, 2 + r * 2),
                             title="FINKEEP LANDS", page=2, target=CASTLE_SCREEN)
    return screens.pack(header, rows)


def castle_screen(db, areas, player: int, selection: int) -> str:
    header, rows = grid_page(areas, hero_area(db, player), selection, layout=CASTLE, hosts={},
                             been=visited(db, player),
                             columns=6, rows=4, width=2,
                             origin=lambda c, r: (c * 3 if c < 3 else 11 + (c - 3) * 3, 2 + r * 2),
                             title="FINKEEP CASTLE", page=3, target=WORLD_SCREEN,
                             labels=((1, 0, "GROUND"), (1, 11, "UPPER"), (5, 11, "BELOW")),
                             road_color=True)
    return screens.pack(header, rows)


def world_screen(db, areas, player: int) -> str:
    cells = {}
    for r, line in enumerate(LELIA):
        for c, ch in enumerate(line):
            if ch == "#":
                cells[(r + 2, c)] = (BLOCK, LAND)
            elif ch == "F":
                cells[(r + 2, c)] = (BLOCK, FINKEEP_GREEN)
            elif ch == "?":
                cells[(r + 2, c)] = ("?", WHITE)
    here = hero_area(db, player)
    if here is not None:
        cells[(6, 5)] = (HERO, YELLOW)
    put(cells, 11, 0, "Finkeep")
    return screens.pack(f"W10{chr(48 + ROOM_SCREEN)}{ART_VERSION}", page_rows("LELIA", 4, cells))


DIRECTIONS = (("N", "N"), ("S", "S"), ("W", "W"), ("E", "E"))


def exit_side(cell: tuple[int, int]) -> str:
    col, row = cell
    if row == 0:
        return "N"
    if row == 10:
        return "S"
    if col == 0:
        return "W"
    if col == 19:
        return "E"
    return "DOOR"


def room_screen(db, areas, player: int) -> str:
    """Screen 18: this room's exits, its people and the party's rooms (text)."""
    area_id = hero_area(db, player)
    area = areas.get(area_id) if area_id is not None else None
    rows = [""] * 12
    title = clean(area.name)[:16] if area else "THIS ROOM"
    rows[0] = f"~{YELLOW}{title:<17}~{WHITE}1/4"
    if area:
        exits, seen = [], set()
        for side, target in sorted(area.edges.items(), key=lambda e: "NSWE".index(e[0])):
            if target in areas and target not in seen:
                exits.append((side, areas[target].name))
                seen.add(target)
        for cell, link in sorted(area.exits.items(), key=lambda e: (e[0][1], e[0][0])):
            if link.area in areas and link.area not in seen:
                exits.append((exit_side(cell), areas[link.area].name))
                seen.add(link.area)
        exits.sort(key=lambda e: ("N", "S", "W", "E", "DOOR").index(e[0]))
        for i, (side, name) in enumerate(exits[:6]):
            rows[2 + i] = f"~{WHITE}" + clean(f"{side:<{5 if side == 'DOOR' else 3}}{name}")[:20]
        people = sorted({npc.name.split()[-1] for npc in area.npcs.values()})
        if people:
            rows[8] = f"~{WHITE}" + clean("HERE " + " ".join(people))[:20]
    party = db.execute("""SELECT c.name, p.area_id FROM party_members m
                          JOIN party_members me ON me.party_id = m.party_id
                          JOIN characters c ON c.character_id = m.character_id
                          JOIN player_positions p ON p.player_id = c.player_id
                          JOIN characters mine ON mine.character_id = me.character_id
                          WHERE mine.player_id = %s AND mine.active AND m.character_id <> me.character_id
                          ORDER BY m.position LIMIT 2""", (player,)).fetchall()
    for i, (name, where) in enumerate(party):
        place = areas[where].name if where in areas else "?"
        rows[9 + i] = f"~{WHITE}" + clean(f"{name}: {place}")[:20]
    return screens.pack(f"W10{chr(48 + LANDS_SCREEN)}-", rows)


def map_screen(db, areas, player: int, screen: int, selection: int) -> str | None:
    if screens.active_hero(db, player) is None:
        return None
    if screen == LANDS_SCREEN:
        return lands_screen(db, areas, player, selection)
    if screen == CASTLE_SCREEN:
        return castle_screen(db, areas, player, selection)
    if screen == WORLD_SCREEN:
        return world_screen(db, areas, player)
    return room_screen(db, areas, player)
