"""Chapters: every ten levels opens a new chapter of the world.

Levels 1-10 are chapter 1, 11-20 chapter 2, and so on. A hero picks a chapter
after choosing the hero (their latest by default) and only meets heroes and
monsters in it. In an earlier chapter the hero plays at that chapter's top
level, earns no XP, and has the gear, bag and talents left there. Reaching
level 11 moves a hero from chapter 1 into chapter 2 (and so on); opening a
chapter copies the gear, bag and talents of the chapter before it. Both
happen in the database (migration 029), so every XP path follows them.
"""
LEVELS_PER_CHAPTER = 10


def latest(level: int) -> int:
    return (level - 1) // LEVELS_PER_CHAPTER + 1


def effective_level(level: int, chapter: int) -> int:
    return min(level, chapter * LEVELS_PER_CHAPTER)


def choose(db, character_id: int, chapter: int | None = None) -> int:
    """Play `chapter` (the latest when None or out of reach). Returns it."""
    level = db.execute("SELECT level FROM characters WHERE character_id = %s", (character_id,)).fetchone()[0]
    newest = latest(level)
    chapter = newest if chapter is None or not 1 <= chapter <= newest else chapter
    db.execute("UPDATE characters SET chapter = %s WHERE character_id = %s", (chapter, character_id))
    db.execute("UPDATE forest_wolves SET target = NULL WHERE target = %s", (character_id,))
    return chapter
