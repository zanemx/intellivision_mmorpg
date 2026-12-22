-- Player analytics (see server/analytics.py and the dashboard's Analytics tab).
--
-- Triggers on the tables the game already writes record what heroes do, so
-- every route (and every cartridge version) is covered without changes to
-- the routes themselves. Changes made inside another trigger (chapter swaps,
-- cascaded deletes) are skipped with pg_trigger_depth() so they are not
-- counted as player actions. Only new tables and triggers: the previous
-- release keeps working on this schema.

CREATE TABLE analytics_events (
    event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at TIMESTAMPTZ NOT NULL DEFAULT now(),
    player_id INTEGER,
    character_id INTEGER,
    kind TEXT NOT NULL,
    area_id SMALLINT,
    detail JSONB NOT NULL DEFAULT '{}'
);
CREATE INDEX analytics_events_at ON analytics_events (at);
CREATE INDEX analytics_events_kind_at ON analytics_events (kind, at);
CREATE INDEX analytics_events_character ON analytics_events (character_id, at);

-- Time in the world: one row per stretch of play, extended by the presence
-- heartbeat every room request writes, split by gaps of 5 minutes or a
-- change of hero. Kept for good (one small row per session).
CREATE TABLE analytics_sessions (
    session_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    player_id INTEGER NOT NULL,
    character_id INTEGER,
    started_at TIMESTAMPTZ NOT NULL,
    last_seen TIMESTAMPTZ NOT NULL,
    client TEXT NOT NULL DEFAULT 'desktop'
);
CREATE INDEX analytics_sessions_player ON analytics_sessions (player_id, session_id);
CREATE INDEX analytics_sessions_started ON analytics_sessions (started_at);

-- Seconds each hero spends in each room per (UTC) day, from the heartbeat.
CREATE TABLE analytics_room_time (
    day DATE NOT NULL,
    area_id SMALLINT NOT NULL,
    character_id INTEGER NOT NULL,
    seconds DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (day, area_id, character_id)
);

-- How each player last entered the world: 'web' (the browser player) or 'desktop'.
CREATE TABLE analytics_clients (
    player_id INTEGER PRIMARY KEY,
    client TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Daily totals of events older than the detailed log keeps (180 days).
CREATE TABLE analytics_daily (
    day DATE NOT NULL,
    kind TEXT NOT NULL,
    events BIGINT NOT NULL,
    PRIMARY KEY (day, kind)
);

CREATE FUNCTION analytics_log(p_player INTEGER, p_character INTEGER, p_kind TEXT,
                              p_area INTEGER, p_detail JSONB) RETURNS void AS $$
    INSERT INTO analytics_events (player_id, character_id, kind, area_id, detail)
    VALUES (p_player, p_character, p_kind, p_area::smallint, COALESCE(p_detail, '{}'));
$$ LANGUAGE sql;

CREATE FUNCTION analytics_hero_area(p_character INTEGER) RETURNS INTEGER AS $$
    SELECT p.area_id FROM characters c JOIN player_positions p USING (player_id)
    WHERE c.character_id = p_character;
$$ LANGUAGE sql STABLE;

-- Heroes: creation, levels, deaths, chapters, gold and fishing.
CREATE FUNCTION analytics_character() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        PERFORM analytics_log(NEW.player_id, NEW.character_id, 'hero_created', NULL,
            jsonb_build_object('class', NEW.class, 'race', NEW.race,
                               'specialization', NEW.specialization, 'gender', NEW.gender));
        RETURN NEW;
    ELSIF TG_OP = 'DELETE' THEN
        PERFORM analytics_log(OLD.player_id, OLD.character_id, 'hero_deleted', NULL,
                              jsonb_build_object('level', OLD.level, 'class', OLD.class));
        RETURN OLD;
    END IF;
    IF NEW.level > OLD.level THEN
        PERFORM analytics_log(NEW.player_id, NEW.character_id, 'level_up',
                              analytics_hero_area(NEW.character_id),
                              jsonb_build_object('level', NEW.level, 'class', NEW.class));
    END IF;
    IF OLD.corpse_area IS NULL AND NEW.corpse_area IS NOT NULL THEN
        PERFORM analytics_log(NEW.player_id, NEW.character_id, 'death', NEW.corpse_area,
                              jsonb_build_object('level', NEW.level, 'class', NEW.class));
    ELSIF OLD.corpse_area IS NOT NULL AND NEW.corpse_area IS NULL THEN
        PERFORM analytics_log(NEW.player_id, NEW.character_id, 'revive',
                              analytics_hero_area(NEW.character_id), '{}');
    END IF;
    IF NEW.chapter IS DISTINCT FROM OLD.chapter THEN
        PERFORM analytics_log(NEW.player_id, NEW.character_id, 'chapter', NULL,
                              jsonb_build_object('chapter', NEW.chapter, 'from', OLD.chapter));
    END IF;
    IF NEW.gold <> OLD.gold THEN
        PERFORM analytics_log(NEW.player_id, NEW.character_id, 'gold',
                              analytics_hero_area(NEW.character_id),
                              jsonb_build_object('delta', NEW.gold - OLD.gold));
    END IF;
    IF NEW.fish_caught > OLD.fish_caught THEN
        PERFORM analytics_log(NEW.player_id, NEW.character_id, 'fish',
                              analytics_hero_area(NEW.character_id),
                              jsonb_build_object('count', NEW.fish_caught - OLD.fish_caught,
                                                 'fish', NEW.last_fish_id));
    END IF;
    IF NEW.fishing_level > OLD.fishing_level THEN
        PERFORM analytics_log(NEW.player_id, NEW.character_id, 'fishing_level', NULL,
                              jsonb_build_object('level', NEW.fishing_level));
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER analytics_hero_created AFTER INSERT ON characters
    FOR EACH ROW EXECUTE FUNCTION analytics_character();
CREATE TRIGGER analytics_hero_deleted AFTER DELETE ON characters
    FOR EACH ROW EXECUTE FUNCTION analytics_character();
CREATE TRIGGER analytics_hero_changed AFTER UPDATE ON characters
    FOR EACH ROW WHEN (OLD.level IS DISTINCT FROM NEW.level
                       OR OLD.corpse_area IS DISTINCT FROM NEW.corpse_area
                       OR OLD.chapter IS DISTINCT FROM NEW.chapter
                       OR OLD.gold IS DISTINCT FROM NEW.gold
                       OR OLD.fish_caught IS DISTINCT FROM NEW.fish_caught
                       OR OLD.fishing_level IS DISTINCT FROM NEW.fishing_level)
    EXECUTE FUNCTION analytics_character();

-- Quests: accepted, ready to turn in (completed), abandoned.
CREATE FUNCTION analytics_quest() RETURNS trigger AS $$
DECLARE
    who INTEGER;
BEGIN
    IF TG_OP = 'DELETE' THEN
        SELECT player_id INTO who FROM characters WHERE character_id = OLD.character_id;
        PERFORM analytics_log(who, OLD.character_id, 'quest_abandon',
                              analytics_hero_area(OLD.character_id),
                              jsonb_build_object('quest', OLD.quest_id));
        RETURN OLD;
    END IF;
    SELECT player_id INTO who FROM characters WHERE character_id = NEW.character_id;
    PERFORM analytics_log(who, NEW.character_id,
                          CASE WHEN TG_OP = 'INSERT' THEN 'quest_accept' ELSE 'quest_complete' END,
                          analytics_hero_area(NEW.character_id),
                          jsonb_build_object('quest', NEW.quest_id));
    RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER analytics_quest_accept AFTER INSERT ON character_quests
    FOR EACH ROW WHEN (pg_trigger_depth() < 1) EXECUTE FUNCTION analytics_quest();
CREATE TRIGGER analytics_quest_complete AFTER UPDATE ON character_quests
    FOR EACH ROW WHEN (NOT OLD.completed AND NEW.completed AND pg_trigger_depth() < 1)
    EXECUTE FUNCTION analytics_quest();
CREATE TRIGGER analytics_quest_abandon AFTER DELETE ON character_quests
    FOR EACH ROW WHEN (NOT OLD.completed AND pg_trigger_depth() < 1)
    EXECUTE FUNCTION analytics_quest();

-- The bag: items and silver gained or lost (loot, catches, meals, potions,
-- vendors, destroying). Chapter swaps happen inside a trigger and are skipped.
CREATE FUNCTION analytics_bag() RETURNS trigger AS $$
DECLARE
    hero INTEGER := COALESCE(NEW.character_id, OLD.character_id);
    item TEXT := COALESCE(NEW.item_id, OLD.item_id);
    delta BIGINT := COALESCE(NEW.quantity, 0) - COALESCE(OLD.quantity, 0);
    who INTEGER;
BEGIN
    IF TG_OP = 'DELETE' THEN delta := -OLD.quantity; END IF;
    IF TG_OP = 'INSERT' THEN delta := NEW.quantity; END IF;
    IF delta <> 0 THEN
        SELECT player_id INTO who FROM characters WHERE character_id = hero;
        IF item = 'silver' THEN
            PERFORM analytics_log(who, hero, 'silver', analytics_hero_area(hero),
                                  jsonb_build_object('delta', delta));
        ELSE
            PERFORM analytics_log(who, hero, 'item', analytics_hero_area(hero),
                                  jsonb_build_object('item', item, 'delta', delta));
        END IF;
    END IF;
    RETURN NULL;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER analytics_bag_changed AFTER INSERT OR UPDATE OF quantity OR DELETE ON character_inventory
    FOR EACH ROW WHEN (pg_trigger_depth() < 1) EXECUTE FUNCTION analytics_bag();

-- Talents learned (a reset deletes them all at once: one event per talent).
CREATE FUNCTION analytics_talent() RETURNS trigger AS $$
DECLARE
    who INTEGER;
BEGIN
    SELECT player_id INTO who FROM characters WHERE character_id = COALESCE(NEW.character_id, OLD.character_id);
    IF TG_OP = 'DELETE' THEN
        PERFORM analytics_log(who, OLD.character_id, 'talent_reset', NULL,
                              jsonb_build_object('talent', OLD.talent_id, 'rank', OLD.rank));
    ELSE
        PERFORM analytics_log(who, NEW.character_id, 'talent', NULL,
                              jsonb_build_object('talent', NEW.talent_id, 'rank', NEW.rank));
    END IF;
    RETURN NULL;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER analytics_talent_changed AFTER INSERT OR UPDATE OF rank OR DELETE ON character_talents
    FOR EACH ROW WHEN (pg_trigger_depth() < 1) EXECUTE FUNCTION analytics_talent();

-- Rooms: every change of room, for time spent per room and where players stop.
CREATE FUNCTION analytics_room() RETURNS trigger AS $$
DECLARE
    hero INTEGER;
BEGIN
    SELECT character_id INTO hero FROM characters
    WHERE player_id = NEW.player_id AND active ORDER BY character_id LIMIT 1;
    PERFORM analytics_log(NEW.player_id, hero, 'room', NEW.area_id,
        CASE WHEN TG_OP = 'UPDATE' THEN jsonb_build_object('from', OLD.area_id) ELSE '{}' END);
    RETURN NULL;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER analytics_room_first AFTER INSERT ON player_positions
    FOR EACH ROW EXECUTE FUNCTION analytics_room();
CREATE TRIGGER analytics_room_changed AFTER UPDATE OF area_id ON player_positions
    FOR EACH ROW WHEN (OLD.area_id IS DISTINCT FROM NEW.area_id) EXECUTE FUNCTION analytics_room();

-- Social: parties joined and quick chat.
CREATE FUNCTION analytics_social() RETURNS trigger AS $$
DECLARE
    who INTEGER;
BEGIN
    SELECT player_id INTO who FROM characters WHERE character_id = NEW.character_id;
    IF TG_TABLE_NAME = 'party_members' THEN
        PERFORM analytics_log(who, NEW.character_id, 'party_join', analytics_hero_area(NEW.character_id),
                              jsonb_build_object('party', NEW.party_id));
    ELSE
        PERFORM analytics_log(who, NEW.character_id, 'chat', analytics_hero_area(NEW.character_id),
                              jsonb_build_object('phrase', NEW.phrase));
    END IF;
    RETURN NULL;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER analytics_party_join AFTER INSERT ON party_members
    FOR EACH ROW WHEN (pg_trigger_depth() < 1) EXECUTE FUNCTION analytics_social();
CREATE TRIGGER analytics_chat_new AFTER INSERT ON room_chat
    FOR EACH ROW EXECUTE FUNCTION analytics_social();
CREATE TRIGGER analytics_chat_again AFTER UPDATE ON room_chat
    FOR EACH ROW WHEN (OLD.said_ms IS DISTINCT FROM NEW.said_ms) EXECUTE FUNCTION analytics_social();

-- Monsters: a wolf's death counts for the hero it was after.
CREATE FUNCTION analytics_wolf() RETURNS trigger AS $$
DECLARE
    who INTEGER;
BEGIN
    SELECT player_id INTO who FROM characters WHERE character_id = OLD.target;
    PERFORM analytics_log(who, OLD.target, 'kill', NEW.area_id % 1000, '{"monster": "wolf"}');
    RETURN NULL;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER analytics_wolf_killed AFTER UPDATE OF death_count ON forest_wolves
    FOR EACH ROW WHEN (NEW.death_count > OLD.death_count) EXECUTE FUNCTION analytics_wolf();

-- Sessions from the presence heartbeat: extend the player's current session
-- (at most every 15 seconds), or start one after a 5-minute gap or a change
-- of hero.
CREATE FUNCTION analytics_presence() RETURNS trigger AS $$
DECLARE
    seen TIMESTAMPTZ := to_timestamp(NEW.last_seen);
    hero INTEGER;
    current analytics_sessions%ROWTYPE;
BEGIN
    SELECT character_id INTO hero FROM characters
    WHERE player_id = NEW.player_id AND active ORDER BY character_id LIMIT 1;
    SELECT * INTO current FROM analytics_sessions
    WHERE player_id = NEW.player_id ORDER BY session_id DESC LIMIT 1;
    IF current.session_id IS NOT NULL AND seen - current.last_seen < interval '5 minutes'
       AND current.character_id IS NOT DISTINCT FROM hero THEN
        IF seen - current.last_seen >= interval '15 seconds' THEN
            UPDATE analytics_sessions SET last_seen = seen WHERE session_id = current.session_id;
            INSERT INTO analytics_room_time (day, area_id, character_id, seconds)
            SELECT (seen AT TIME ZONE 'UTC')::date, p.area_id, hero,
                   extract(epoch FROM seen - current.last_seen)
            FROM player_positions p WHERE p.player_id = NEW.player_id AND hero IS NOT NULL
            ON CONFLICT (day, area_id, character_id)
            DO UPDATE SET seconds = analytics_room_time.seconds + excluded.seconds;
        END IF;
    ELSIF current.session_id IS NULL OR seen > current.last_seen THEN
        INSERT INTO analytics_sessions (player_id, character_id, started_at, last_seen, client)
        VALUES (NEW.player_id, hero, seen, seen,
                COALESCE((SELECT client FROM analytics_clients WHERE player_id = NEW.player_id), 'desktop'));
    END IF;
    RETURN NULL;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER analytics_presence_new AFTER INSERT ON room_presence
    FOR EACH ROW EXECUTE FUNCTION analytics_presence();
CREATE TRIGGER analytics_presence_seen AFTER UPDATE OF last_seen ON room_presence
    FOR EACH ROW WHEN (NEW.last_seen > OLD.last_seen) EXECUTE FUNCTION analytics_presence();
