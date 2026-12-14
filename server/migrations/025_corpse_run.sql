-- A defeated hero leaves a corpse and returns as a spirit from the graveyard.
-- While these are set the hero is a spirit; touching the corpse revives it.
ALTER TABLE characters
    ADD COLUMN corpse_area integer,
    ADD COLUMN corpse_x integer,
    ADD COLUMN corpse_y integer;
