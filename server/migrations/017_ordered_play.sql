-- The last accepted ordered command stores area, pixel x/y and action direction.
ALTER TABLE characters ADD COLUMN last_ordered_move smallint[];
