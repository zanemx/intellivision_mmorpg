-- Start existing heroes at their current level. Only future unlocks need notices.
ALTER TABLE characters ADD COLUMN quest_discovery_level integer NOT NULL DEFAULT 1;
UPDATE characters SET quest_discovery_level = level;

CREATE TABLE quest_notices (
    notice_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    character_id integer NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    quest_id text NOT NULL,
    npc_id text NOT NULL,
    acknowledged boolean NOT NULL DEFAULT false,
    UNIQUE (character_id, quest_id)
);
