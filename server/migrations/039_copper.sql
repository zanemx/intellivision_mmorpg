-- Lelia's money becomes copper, silver and gold (100 copper = 1 silver,
-- 100 silver = 1 gold), kept as one copper total per hero. The old gold
-- column and silver bag stacks were placeholders on a smaller scale: quest
-- rewards and prices were multiplied by about five in copper, so both convert
-- at five copper each. The gold column stays (unused) for older releases.
ALTER TABLE characters ADD COLUMN copper bigint NOT NULL DEFAULT 0;

-- The conversion isn't play: keep it out of the analytics.
ALTER TABLE characters DISABLE TRIGGER USER;
ALTER TABLE character_inventory DISABLE TRIGGER USER;
UPDATE characters c SET copper = c.gold * 5 + 5 * coalesce(
    (SELECT sum(quantity) FROM character_inventory i WHERE i.character_id = c.character_id
     AND i.item_id = 'silver'), 0);
DELETE FROM character_inventory WHERE item_id = 'silver';
ALTER TABLE character_inventory ENABLE TRIGGER USER;
ALTER TABLE characters ENABLE TRIGGER USER;

-- Coin earned and spent, in copper.
CREATE FUNCTION analytics_coin() RETURNS trigger AS $$
BEGIN
    IF pg_trigger_depth() < 2 THEN
        PERFORM analytics_log(NEW.player_id, NEW.character_id, 'coin',
                              analytics_hero_area(NEW.character_id),
                              jsonb_build_object('delta', NEW.copper - OLD.copper));
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER analytics_coin AFTER UPDATE OF copper ON characters
    FOR EACH ROW WHEN (OLD.copper IS DISTINCT FROM NEW.copper)
    EXECUTE FUNCTION analytics_coin();
