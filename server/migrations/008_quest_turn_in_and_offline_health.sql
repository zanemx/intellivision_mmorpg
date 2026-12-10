ALTER TABLE character_quests ADD COLUMN completed boolean NOT NULL DEFAULT false;
ALTER TABLE characters
    ADD COLUMN gold bigint NOT NULL DEFAULT 0,
    ADD COLUMN experience bigint NOT NULL DEFAULT 0,
    ADD COLUMN offline_since_ms bigint,
    ADD COLUMN offline_health_fraction integer NOT NULL DEFAULT 0;

-- Older offline saves have no logout timestamp. Start their clock at upgrade.
UPDATE characters c SET offline_since_ms = floor(extract(epoch FROM now()) * 1000)
WHERE EXISTS (SELECT 1 FROM player_positions p WHERE p.player_id=c.player_id)
  AND NOT EXISTS (SELECT 1 FROM room_presence r WHERE r.player_id=c.player_id);
