CREATE TABLE character_quests (
    character_id INTEGER NOT NULL REFERENCES characters(character_id),
    quest_id TEXT NOT NULL,
    PRIMARY KEY (character_id, quest_id)
);
