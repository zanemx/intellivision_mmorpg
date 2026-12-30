-- Special moves (world/skills, server/moves.py): the moves each hero has
-- learned, which key (slot 0, 1, 2 = keypad 4, 2, 6) each sits on, and when
-- each can be used again.
CREATE TABLE character_moves (
    character_id integer NOT NULL REFERENCES characters (character_id) ON DELETE CASCADE,
    move_id text NOT NULL,
    slot smallint CHECK (slot BETWEEN 0 AND 2),
    ready_at double precision NOT NULL DEFAULT 0,
    PRIMARY KEY (character_id, move_id)
);
CREATE UNIQUE INDEX character_moves_slot ON character_moves (character_id, slot) WHERE slot IS NOT NULL;
-- A Power Word: Shield's remaining points and a Renew's ticks.
ALTER TABLE characters ADD COLUMN shield integer NOT NULL DEFAULT 0;
ALTER TABLE characters ADD COLUMN renew_until double precision NOT NULL DEFAULT 0;
ALTER TABLE characters ADD COLUMN renew_next double precision NOT NULL DEFAULT 0;
ALTER TABLE characters ADD COLUMN renew_heal integer NOT NULL DEFAULT 0;
-- A monster's slow (Frost Bolt), hold (Polymorph, Shackle Undead: a hit ends
-- it) and bleed (Rend: one damage every bleed_every seconds, credited to bleed_by).
ALTER TABLE forest_wolves ADD COLUMN slow_until double precision NOT NULL DEFAULT 0;
ALTER TABLE forest_wolves ADD COLUMN hold_until double precision NOT NULL DEFAULT 0;
ALTER TABLE forest_wolves ADD COLUMN bleed_until double precision NOT NULL DEFAULT 0;
ALTER TABLE forest_wolves ADD COLUMN bleed_next double precision NOT NULL DEFAULT 0;
ALTER TABLE forest_wolves ADD COLUMN bleed_by integer;
-- Rooms each hero has been to: the map (atlas.py) shows the rest as "?".
CREATE TABLE character_visits (
    character_id integer NOT NULL REFERENCES characters (character_id) ON DELETE CASCADE,
    area_id integer NOT NULL,
    PRIMARY KEY (character_id, area_id)
);
