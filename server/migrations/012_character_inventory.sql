-- The handle identifies this exact stack revision on the cartridge. Replacing it
-- on every change makes a delayed use/discard harmless, even after reacquisition.
CREATE TABLE character_inventory (
    handle integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    character_id integer NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    item_id text NOT NULL,
    quantity bigint NOT NULL CHECK (quantity > 0),
    UNIQUE (character_id, item_id)
);

INSERT INTO character_inventory (character_id, item_id, quantity)
SELECT character_id, 'lake_fish', fish_caught FROM characters WHERE fish_caught > 0;
