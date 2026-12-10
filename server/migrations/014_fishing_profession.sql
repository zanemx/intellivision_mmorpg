ALTER TABLE characters
    ADD COLUMN fishing_level integer NOT NULL DEFAULT 1 CHECK (fishing_level >= 1),
    ADD COLUMN last_fish_id text,
    ADD COLUMN last_fishing_gain boolean NOT NULL DEFAULT false;

UPDATE characters SET last_fish_id = 'lake_fish' WHERE fish_caught > 0;
