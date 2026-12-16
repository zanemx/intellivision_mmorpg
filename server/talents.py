"""Talent trees: one point per level-up, spent up a three-path ladder.

Trees are world content (world/talents/<class>.yaml). Tier 1 is the bottom
row of the ladder; a talent above it needs at least one rank in the talent
directly below it on the same path. Box index = (tier - 1) * 3 + path, so
the cartridge's Up adds three.
"""
from world_data.schemas.talent import PATHS, TIERS

STAT_TEXT = {
    "health": ("", "HEALTH"), "armor": ("", "ARMOR"), "strength": ("", "STRENGTH"),
    "agility": ("", "AGILITY"), "intelligence": ("", "INTELLECT"), "will": ("", "WILL"),
    "stamina": ("", "STAMINA"), "luck": ("", "LUCK"), "damage_rate": ("", "DAMAGE"),
    "hit_rate": ("%", "HIT"), "critical_strike": ("%", "CRIT"), "dodge": ("%", "DODGE"),
    "resist_magic": ("%", "RESIST"), "skill_chance": ("%", "SKILL"),
    "spell_power": ("", "MAGIC"), "heal_power": ("", "HEALING"), "cast_speed": ("%", "CASTING"),
    "energy_cost": ("%", "EN COST"), "energy_regen": ("", "EN REGEN"), "threat": ("%", "THREAT"),
}
# Talent-only stats, as shown on the COMBAT page.
EXTRA_ROWS = (("MAGIC", "spell_power"), ("HEALING", "heal_power"), ("CASTING", "cast_speed"),
              ("ENERGY COST", "energy_cost"), ("ENERGY REGEN", "energy_regen"), ("THREAT", "threat"))

# 6x6 pictures; each card gets a one-pixel box around it.
ICONS = {
    "sword":  ("....##", "...##.", "#.##..", ".##...", ".##...", "#..#.."),
    "crit":   ("..##..", "#.##.#", ".####.", ".####.", "#.##.#", "..##.."),
    "target": (".####.", "#....#", "#.##.#", "#.##.#", "#....#", ".####."),
    "shield": ("######", "#.##.#", "#.##.#", "#....#", ".#..#.", "..##.."),
    "heart":  (".##.##", "######", "######", ".####.", "..##..", "......"),
    "boot":   ("..#...", "...#..", "#####.", "...#..", "..#...", "......"),
    "fist":   ("..##..", ".####.", "######", "######", ".####.", ".#..#."),
    "drop":   ("..##..", "..##..", ".####.", "######", "######", ".####."),
    "bolt":   ("....##", "...##.", "..####", "...##.", "..##..", ".##..."),
    "flame":  ("...#..", "..##..", ".##.#.", "##.###", "######", ".####."),
    "cross":  ("..##..", "..##..", "######", "######", "..##..", "..##.."),
    "skull":  (".####.", "######", "#.##.#", "######", ".####.", ".#..#."),
    "swirl":  (".####.", "#.....", "#.###.", "#...#.", "#####.", "......"),
    "book":   ("##.##.", "#.#.#.", "#.#.#.", "#.#.#.", "##.##.", "......"),
    "crown":  ("......", "#.##.#", "######", "######", "######", "......"),
}
ICON_ORDER = tuple(ICONS)
ARROW = ("...##...", "..####..", ".######.", "...##...", "...##...", "...##...", "...##...", "........")
ART_VERSION = {"warrior": "w", "priest": "p", "mage": "m"}


def card(rows) -> bytes:
    return bytes(int(r.replace("#", "1").replace(".", "0"), 2) for r in rows)


def art(page: int) -> bytes:
    """Screen 1 pages 2-3: GRAM 26-41 holds the fifteen icons and the arrow."""
    if page == 3:
        return bytes(128)
    boxed = [card(["#" * 8] + [f"#{row}#" for row in ICONS[name]] + ["#" * 8]) for name in ICON_ORDER]
    return b"".join(boxed) + card(ARROW)


def tree_of(world, hero_class: str):
    return world.talents.get(hero_class.lower())


def learned(db, character_id: int) -> dict[str, int]:
    return dict(db.execute("SELECT talent_id, rank FROM character_talents WHERE character_id = %s"
                           " AND chapter = current_chapter(character_id)",
                           (character_id,)).fetchall())


def boxes(tree) -> dict[int, object]:
    return {(t.tier - 1) * PATHS + t.path: t for t in tree.talents}


def bonuses(world, hero_class: str, ranks: dict[str, int]) -> dict[str, int]:
    tree = tree_of(world, hero_class)
    total: dict[str, int] = {}
    for talent in tree.talents if tree else ():
        for stat, amount in talent.bonuses.items():
            if ranks.get(talent.id):
                total[stat] = total.get(stat, 0) + amount * ranks[talent.id]
    return total


def effect(stat: str, amount: int) -> str:
    unit, label = STAT_TEXT[stat]
    sign = "-" if stat == "energy_cost" else "+"
    return f"{sign}{amount}{unit} {label}"


def state(tree, ranks: dict[str, int], talent, points: int) -> str:
    """LOCKED, MAXED, NO POINTS or OPEN."""
    rank = ranks.get(talent.id, 0)
    if rank >= talent.max_rank:
        return "MAXED"
    below = boxes(tree).get((talent.tier - 2) * PATHS + talent.path) if talent.tier > 1 else None
    if talent.tier > 1 and (below is None or ranks.get(below.id, 0) == 0):
        return "LOCKED"
    return "NO POINTS" if points <= 0 else "OPEN"


def learn(db, character_id: int, tree, talent, ranks: dict[str, int], points: int) -> bool:
    if state(tree, ranks, talent, points) != "OPEN":
        return False
    db.execute("""INSERT INTO character_talents (character_id, talent_id, rank) VALUES (%s, %s, 1)
                  ON CONFLICT (character_id, chapter, talent_id) DO UPDATE SET rank = character_talents.rank + 1""",
               (character_id, talent.id))
    ranks[talent.id] = ranks.get(talent.id, 0) + 1
    return True

