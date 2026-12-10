-- Lifetime XP at the start of each Classic level, plus the price of its next level.
CREATE TABLE experience_levels (
    level integer PRIMARY KEY,
    starting_xp bigint NOT NULL UNIQUE,
    required_xp integer NOT NULL
);

INSERT INTO experience_levels (level, starting_xp, required_xp)
SELECT level, sum(cost) OVER (ORDER BY level) - cost, cost
FROM unnest(ARRAY[
    400, 900, 1400, 2100, 2800, 3600, 4500, 5400, 6500, 7600,
    8800, 10100, 11400, 12900, 14400, 16000, 17700, 19400, 21300, 23200,
    25200, 27300, 29400, 31700, 34000, 36400, 38900, 41400, 44300, 47400,
    50800, 54500, 58600, 62800, 67100, 71600, 76100, 80800, 85700, 90700,
    95800, 101000, 106300, 111800, 117500, 123200, 129100, 135100, 141200, 147500,
    153900, 160400, 167100, 173900, 180800, 187900, 195000, 202300, 209800, 0
]) WITH ORDINALITY AS curve(cost, level);

CREATE FUNCTION set_experience_level() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    -- Older saves allowed staff-granted levels up to 99. Keep those heroes capped
    -- at their existing level while new progression ends at 60.
    IF TG_OP = 'UPDATE' AND OLD.level > 60 THEN
        NEW.level := OLD.level;
        RETURN NEW;
    END IF;
    SELECT level INTO STRICT NEW.level FROM experience_levels
    WHERE starting_xp <= NEW.experience ORDER BY starting_xp DESC LIMIT 1;
    RETURN NEW;
END;
$$;

CREATE TRIGGER derive_character_level BEFORE INSERT OR UPDATE OF experience ON characters
    FOR EACH ROW EXECUTE FUNCTION set_experience_level();

-- Retain earned XP and give previously granted levels their XP floor.
UPDATE characters c SET experience = greatest(c.experience, curve.starting_xp)
FROM experience_levels curve WHERE curve.level = least(c.level, 60);

ALTER TABLE characters ADD CHECK (experience >= 0);
