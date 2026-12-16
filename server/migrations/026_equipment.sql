-- What each hero wears or wields. Slots 0-7: head, chest, legs, feet, hands,
-- neck, weapon 1, weapon 2. Durability belongs to the worn piece.
CREATE TABLE character_equipment (
    character_id integer NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    slot smallint NOT NULL CHECK (slot BETWEEN 0 AND 7),
    item_id text NOT NULL,
    durability integer NOT NULL CHECK (durability >= 0),
    PRIMARY KEY (character_id, slot)
);

-- Warriors already in the realm wear their starting gear.
INSERT INTO character_equipment (character_id, slot, item_id, durability)
SELECT character_id, 6, 'iron_sword', 20 FROM characters WHERE class = 0
ON CONFLICT DO NOTHING;
INSERT INTO character_equipment (character_id, slot, item_id, durability)
SELECT character_id, 1, 'leather_armor', 20 FROM characters WHERE class = 0
ON CONFLICT DO NOTHING;
