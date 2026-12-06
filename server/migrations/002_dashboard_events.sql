CREATE TABLE dashboard_events (
    event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('registration', 'arrival')),
    character_name TEXT
);

CREATE FUNCTION record_dashboard_event() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    hero TEXT;
    newest BIGINT;
BEGIN
    IF TG_ARGV[0] = 'arrival' THEN
        SELECT name INTO STRICT hero FROM characters WHERE player_id = NEW.player_id;
    END IF;
    INSERT INTO dashboard_events (kind, character_name)
        VALUES (TG_ARGV[0], hero) RETURNING event_id INTO newest;
    DELETE FROM dashboard_events WHERE event_id <= newest - 128;
    RETURN NULL;
END;
$$;

CREATE TRIGGER dashboard_registration AFTER INSERT ON players
    FOR EACH ROW EXECUTE FUNCTION record_dashboard_event('registration');

-- Active players poll via ON CONFLICT DO UPDATE. A fresh admission inserts a row.
CREATE TRIGGER dashboard_arrival AFTER INSERT ON room_presence
    FOR EACH ROW EXECUTE FUNCTION record_dashboard_event('arrival');
