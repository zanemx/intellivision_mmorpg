-- A hero has one Home across chapters. Changing inns replaces this map ID
-- without changing the hero's saved position or the graveyard corpse run.
ALTER TABLE characters ADD COLUMN home_map_id text;
