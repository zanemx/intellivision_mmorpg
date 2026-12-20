-- Dedicated tool slots (the TOOLS page): one item per slot, never in the bag.
-- A hero with no light row carries the starter torch.
CREATE TABLE IF NOT EXISTS character_tools (
    character_id INTEGER NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    slot TEXT NOT NULL,
    item_id TEXT NOT NULL,
    PRIMARY KEY (character_id, slot)
);
