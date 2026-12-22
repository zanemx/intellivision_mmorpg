-- A new level refills health and energy, in a fight too. Spirits wait for
-- their body, and an update that sets the meters itself keeps its values.
-- Named to run after derive_character_level.
CREATE FUNCTION restore_vitals_on_level() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.level > OLD.level AND NEW.corpse_area IS NULL
       AND NEW.health = OLD.health AND NEW.energy = OLD.energy THEN
        NEW.health := 100;
        NEW.energy := 100;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER level_restores_vitals BEFORE UPDATE OF experience ON characters
    FOR EACH ROW EXECUTE FUNCTION restore_vitals_on_level();
