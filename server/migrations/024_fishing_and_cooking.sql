ALTER TABLE characters
    ADD COLUMN meal_will integer NOT NULL DEFAULT 0,
    ADD COLUMN meal_until_ms bigint NOT NULL DEFAULT 0;

-- The cartridge echoes the selected menu key on confirmation. Give each
-- visit a fresh revision so delayed purchases cannot spend more gold.
CREATE TABLE lakeside_orders (
    character_id integer PRIMARY KEY REFERENCES characters(character_id) ON DELETE CASCADE,
    revision bigint GENERATED ALWAYS AS IDENTITY,
    npc_id text NOT NULL,
    selection text,
    receipt text
);
