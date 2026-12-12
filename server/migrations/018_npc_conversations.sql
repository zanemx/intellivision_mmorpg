-- The ROM sends NPC coordinates on subsequent pages and on acceptance.
CREATE TABLE npc_conversations (
    character_id integer NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    npc_id text NOT NULL,
    quest_id text NOT NULL,
    entry_id integer,
    PRIMARY KEY (character_id, npc_id)
);
