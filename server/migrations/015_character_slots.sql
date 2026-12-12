-- Up to three heroes per player. Exactly one may be active: the hero the
-- room, map, combat, sheet, bag and journal routes act on. Position and area
-- stay in player_positions for the active hero; an inactive hero keeps its
-- last spot in saved_x/saved_y/saved_area.
ALTER TABLE characters DROP CONSTRAINT characters_player_id_key;
ALTER TABLE characters
    ADD COLUMN active boolean NOT NULL DEFAULT false,
    ADD COLUMN saved_x integer CHECK (saved_x BETWEEN 0 AND 152),
    ADD COLUMN saved_y integer CHECK (saved_y BETWEEN 0 AND 80),
    ADD COLUMN saved_area smallint CHECK (saved_area BETWEEN 1 AND 99);

-- Every existing player has exactly one hero, so it becomes the active one.
UPDATE characters SET active = true;
CREATE UNIQUE INDEX characters_one_active ON characters (player_id) WHERE active;
CREATE INDEX characters_player ON characters (player_id);

-- Deleting a hero removes its quests; wolves chasing it lose their target.
ALTER TABLE character_quests DROP CONSTRAINT character_quests_character_id_fkey,
    ADD FOREIGN KEY (character_id) REFERENCES characters(character_id) ON DELETE CASCADE;
ALTER TABLE forest_wolves DROP CONSTRAINT forest_wolves_target_fkey,
    ADD FOREIGN KEY (target) REFERENCES characters(character_id) ON DELETE SET NULL;

-- Arrivals name the active hero (the old lookup by player fails with two heroes).
CREATE OR REPLACE FUNCTION record_dashboard_event() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    hero TEXT;
    newest BIGINT;
BEGIN
    IF TG_ARGV[0] = 'arrival' THEN
        SELECT name INTO hero FROM characters WHERE player_id = NEW.player_id AND active;
    END IF;
    INSERT INTO dashboard_events (kind, character_name)
        VALUES (TG_ARGV[0], hero) RETURNING event_id INTO newest;
    DELETE FROM dashboard_events WHERE event_id <= newest - 128;
    RETURN NULL;
END;
$$;
