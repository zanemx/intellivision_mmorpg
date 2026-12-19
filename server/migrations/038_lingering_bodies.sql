-- A hero's body stays where it fell for five minutes after the hero returns
-- to life (at the body or through the Angel of Rest), and everyone in the room
-- sees it. While the hero is a spirit the body is characters.corpse_*.
CREATE TABLE lingering_bodies (
    character_id integer PRIMARY KEY REFERENCES characters(character_id) ON DELETE CASCADE,
    area_id integer NOT NULL,
    x integer NOT NULL,
    y integer NOT NULL,
    expires_at double precision NOT NULL
);
CREATE INDEX lingering_bodies_area ON lingering_bodies (area_id, expires_at);

CREATE FUNCTION keep_revived_body() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.corpse_area IS NOT NULL AND OLD.corpse_x IS NOT NULL AND NEW.corpse_area IS NULL THEN
        INSERT INTO lingering_bodies (character_id, area_id, x, y, expires_at)
        VALUES (NEW.character_id, OLD.corpse_area, OLD.corpse_x, OLD.corpse_y,
                extract(epoch FROM clock_timestamp()) + 300)
        ON CONFLICT (character_id) DO UPDATE SET area_id = excluded.area_id, x = excluded.x,
            y = excluded.y, expires_at = excluded.expires_at;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER keep_revived_body AFTER UPDATE OF corpse_area ON characters
    FOR EACH ROW EXECUTE FUNCTION keep_revived_body();
