-- A skinnable wolf leaves its body where it died for five minutes (skinning
-- will take it sooner). The wolf itself respawns at home as before.
ALTER TABLE forest_wolves ADD COLUMN body_x integer, ADD COLUMN body_y integer,
    ADD COLUMN body_until double precision;
