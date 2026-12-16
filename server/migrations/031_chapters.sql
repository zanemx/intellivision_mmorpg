-- Chapters: every ten levels a hero opens a new chapter of the world (levels
-- 1-10 are chapter 1, 11-20 chapter 2, ...). Reaching level 11 in chapter 1
-- moves the hero into chapter 2, and so on. A hero plays one chapter at a
-- time (the chapter screen can return to an earlier one) and only meets
-- heroes in the same chapter. In an earlier chapter the hero plays at that
-- chapter's top level and earns no XP.
--
-- Worn gear, the bag and talents belong to a chapter. The usual tables
-- (character_equipment, character_inventory, character_talents) keep
-- holding the chapter being played, so their shape and every query on them
-- stay as they were; the chapters a hero is not playing wait in the
-- chapter_* tables below and swap in when the hero changes chapter. Monsters
-- keep their tables too: chapter n stores its wolves and dummies under the
-- room key area_id + 1000 * (n - 1) (server/combat.py).
ALTER TABLE characters ADD COLUMN chapter smallint NOT NULL DEFAULT 1 CHECK (chapter >= 1);

-- Chapters a hero has opened.
CREATE TABLE character_chapters (
    character_id integer NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    chapter smallint NOT NULL CHECK (chapter >= 1),
    PRIMARY KEY (character_id, chapter)
);
INSERT INTO character_chapters (character_id, chapter) SELECT character_id, 1 FROM characters;

CREATE FUNCTION current_chapter(cid integer) RETURNS smallint LANGUAGE sql STABLE AS
$$ SELECT chapter FROM characters WHERE character_id = cid $$;

-- The gear, bag and talents of the chapters a hero is not playing.
CREATE TABLE chapter_equipment (
    character_id integer NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    chapter smallint NOT NULL,
    slot smallint NOT NULL,
    item_id text NOT NULL,
    durability integer NOT NULL,
    PRIMARY KEY (character_id, chapter, slot)
);
CREATE TABLE chapter_inventory (
    character_id integer NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    chapter smallint NOT NULL,
    item_id text NOT NULL,
    quantity bigint NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (character_id, chapter, item_id)
);
CREATE TABLE chapter_talents (
    character_id integer NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    chapter smallint NOT NULL,
    talent_id text NOT NULL,
    rank smallint NOT NULL,
    PRIMARY KEY (character_id, chapter, talent_id)
);

-- Replace the playing tables' rows with a stashed chapter's.
CREATE FUNCTION restore_chapter(cid integer, wanted smallint) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    DELETE FROM character_equipment WHERE character_id = cid;
    INSERT INTO character_equipment (character_id, slot, item_id, durability)
        SELECT character_id, slot, item_id, durability FROM chapter_equipment
        WHERE character_id = cid AND chapter = wanted;
    DELETE FROM character_inventory WHERE character_id = cid;
    INSERT INTO character_inventory (character_id, item_id, quantity)
        SELECT character_id, item_id, quantity FROM chapter_inventory
        WHERE character_id = cid AND chapter = wanted;
    DELETE FROM character_talents WHERE character_id = cid;
    INSERT INTO character_talents (character_id, talent_id, rank)
        SELECT character_id, talent_id, rank FROM chapter_talents
        WHERE character_id = cid AND chapter = wanted;
END $$;

-- Changing chapter puts the chapter being left away and brings in the one
-- being entered. A chapter opened for the first time starts as a copy of the
-- latest chapter before it.
CREATE FUNCTION switch_character_chapter() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    cid integer := NEW.character_id;
    source smallint;
BEGIN
    DELETE FROM chapter_equipment WHERE character_id = cid AND chapter = OLD.chapter;
    INSERT INTO chapter_equipment (character_id, chapter, slot, item_id, durability)
        SELECT character_id, OLD.chapter, slot, item_id, durability FROM character_equipment
        WHERE character_id = cid;
    DELETE FROM chapter_inventory WHERE character_id = cid AND chapter = OLD.chapter;
    INSERT INTO chapter_inventory (character_id, chapter, item_id, quantity)
        SELECT character_id, OLD.chapter, item_id, quantity FROM character_inventory
        WHERE character_id = cid;
    DELETE FROM chapter_talents WHERE character_id = cid AND chapter = OLD.chapter;
    INSERT INTO chapter_talents (character_id, chapter, talent_id, rank)
        SELECT character_id, OLD.chapter, talent_id, rank FROM character_talents
        WHERE character_id = cid;
    IF EXISTS (SELECT 1 FROM character_chapters WHERE character_id = cid AND chapter = NEW.chapter) THEN
        PERFORM restore_chapter(cid, NEW.chapter);
    ELSE
        SELECT max(chapter) INTO source FROM character_chapters
        WHERE character_id = cid AND chapter < NEW.chapter;
        IF source IS NOT NULL AND source <> OLD.chapter THEN
            PERFORM restore_chapter(cid, source);
        END IF;
        INSERT INTO character_chapters (character_id, chapter) VALUES (cid, NEW.chapter);
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER chapter_changed AFTER UPDATE ON characters
    FOR EACH ROW WHEN (OLD.chapter IS DISTINCT FROM NEW.chapter) EXECUTE FUNCTION switch_character_chapter();

CREATE FUNCTION first_character_chapter() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO character_chapters (character_id, chapter) VALUES (NEW.character_id, NEW.chapter)
        ON CONFLICT DO NOTHING;
    RETURN NULL;
END $$;
CREATE TRIGGER chapter_opened AFTER INSERT ON characters
    FOR EACH ROW EXECUTE FUNCTION first_character_chapter();

-- Levelling past the top of the chapter being played moves the hero on.
-- (Earlier chapters earn no XP, so this only happens in the latest one.)
-- Named to run after derive_character_level.
CREATE FUNCTION advance_chapter() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.level <= OLD.chapter * 10 AND NEW.level > NEW.chapter * 10 THEN
        NEW.chapter := (NEW.level - 1) / 10 + 1;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER level_opens_chapter BEFORE UPDATE OF experience ON characters
    FOR EACH ROW EXECUTE FUNCTION advance_chapter();

-- Heroes already past level 10 continue in their latest chapter.
UPDATE characters SET chapter = (level - 1) / 10 + 1 WHERE level > 10;
