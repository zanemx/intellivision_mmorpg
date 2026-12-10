UPDATE characters SET health = 100;
ALTER TABLE characters ADD COLUMN energy integer NOT NULL DEFAULT 100,
    ADD COLUMN attack_serial integer NOT NULL DEFAULT 1,
    ADD COLUMN attack_ready double precision NOT NULL DEFAULT 0,
    ADD COLUMN attack_result integer NOT NULL DEFAULT 0;
ALTER TABLE room_presence ADD COLUMN combat boolean NOT NULL DEFAULT false;
ALTER TABLE character_quests ADD COLUMN defeats integer NOT NULL DEFAULT 0;

-- Spawn coordinates are stable across restarts and content reordering.
CREATE TABLE forest_wolves (
    area_id integer NOT NULL, home_x integer NOT NULL, home_y integer NOT NULL,
    x integer NOT NULL, y integer NOT NULL, health integer NOT NULL,
    target integer REFERENCES characters(character_id), next_step double precision NOT NULL,
    next_bite double precision NOT NULL DEFAULT 0,
    PRIMARY KEY (area_id, home_x, home_y)
);
