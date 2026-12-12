-- Preserve the first paid acceptance when a hero starts another run.
-- The journal continues to hold one current acceptance per hero and quest.
CREATE TABLE quest_first_completions (
    character_id integer NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    quest_id text NOT NULL,
    entry_id integer NOT NULL,
    PRIMARY KEY (character_id, quest_id)
);
