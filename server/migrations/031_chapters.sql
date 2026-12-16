-- Chapters: every ten levels a hero opens a new chapter of the world (levels
-- 1-10 are chapter 1, 11-20 chapter 2, ...). Reaching level 11 in chapter 1
-- moves the hero into chapter 2, and so on. A hero plays one chapter at a
-- time (the chapter screen can return to an earlier one) and only meets
-- heroes in the same chapter. In an earlier chapter the hero plays at that
-- chapter's top level and earns no XP. Worn gear, the bag and talents belong
-- to a chapter; monsters live separately in each chapter.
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

-- Rows written without a chapter belong to the hero's current one.
CREATE FUNCTION fill_chapter() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.chapter IS NULL THEN
        NEW.chapter := current_chapter(NEW.character_id);
    END IF;
    RETURN NEW;
END $$;

ALTER TABLE character_equipment ADD COLUMN chapter smallint;
UPDATE character_equipment SET chapter = 1;
ALTER TABLE character_equipment ALTER COLUMN chapter SET NOT NULL,
    DROP CONSTRAINT character_equipment_pkey, ADD PRIMARY KEY (character_id, chapter, slot);
CREATE TRIGGER equipment_chapter BEFORE INSERT ON character_equipment
    FOR EACH ROW EXECUTE FUNCTION fill_chapter();

ALTER TABLE character_inventory ADD COLUMN chapter smallint;
UPDATE character_inventory SET chapter = 1;
ALTER TABLE character_inventory ALTER COLUMN chapter SET NOT NULL,
    DROP CONSTRAINT character_inventory_character_id_item_id_key,
    ADD CONSTRAINT character_inventory_chapter_item UNIQUE (character_id, chapter, item_id);
CREATE TRIGGER inventory_chapter BEFORE INSERT ON character_inventory
    FOR EACH ROW EXECUTE FUNCTION fill_chapter();

ALTER TABLE character_talents ADD COLUMN chapter smallint;
UPDATE character_talents SET chapter = 1;
ALTER TABLE character_talents ALTER COLUMN chapter SET NOT NULL,
    DROP CONSTRAINT character_talents_pkey, ADD PRIMARY KEY (character_id, chapter, talent_id);
CREATE TRIGGER talents_chapter BEFORE INSERT ON character_talents
    FOR EACH ROW EXECUTE FUNCTION fill_chapter();

ALTER TABLE forest_wolves ADD COLUMN chapter smallint NOT NULL DEFAULT 1,
    DROP CONSTRAINT forest_wolves_pkey, ADD PRIMARY KEY (chapter, area_id, home_x, home_y);
ALTER TABLE training_dummies ADD COLUMN chapter smallint NOT NULL DEFAULT 1,
    DROP CONSTRAINT training_dummies_pkey, ADD PRIMARY KEY (chapter, area_id, x, y);

-- Opening a chapter (by levelling into it or choosing it) copies the gear,
-- bag and talents of the latest chapter before it.
CREATE FUNCTION open_character_chapter() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    source smallint;
BEGIN
    IF NEW.chapter > 1 AND NOT EXISTS (SELECT 1 FROM character_chapters
                                       WHERE character_id = NEW.character_id AND chapter = NEW.chapter) THEN
        SELECT coalesce(max(chapter), 1) INTO source FROM character_chapters
        WHERE character_id = NEW.character_id AND chapter < NEW.chapter;
        INSERT INTO character_equipment (character_id, chapter, slot, item_id, durability)
            SELECT character_id, NEW.chapter, slot, item_id, durability FROM character_equipment
            WHERE character_id = NEW.character_id AND chapter = source ON CONFLICT DO NOTHING;
        INSERT INTO character_inventory (character_id, chapter, item_id, quantity)
            SELECT character_id, NEW.chapter, item_id, quantity FROM character_inventory
            WHERE character_id = NEW.character_id AND chapter = source ON CONFLICT DO NOTHING;
        INSERT INTO character_talents (character_id, chapter, talent_id, rank)
            SELECT character_id, NEW.chapter, talent_id, rank FROM character_talents
            WHERE character_id = NEW.character_id AND chapter = source ON CONFLICT DO NOTHING;
    END IF;
    INSERT INTO character_chapters (character_id, chapter) VALUES (NEW.character_id, NEW.chapter)
        ON CONFLICT DO NOTHING;
    RETURN NULL;
END $$;
CREATE TRIGGER chapter_opened AFTER INSERT ON characters
    FOR EACH ROW EXECUTE FUNCTION open_character_chapter();
CREATE TRIGGER chapter_changed AFTER UPDATE ON characters
    FOR EACH ROW WHEN (OLD.chapter IS DISTINCT FROM NEW.chapter) EXECUTE FUNCTION open_character_chapter();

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
