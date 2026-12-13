ALTER TABLE characters
    ADD COLUMN ready_quest_entries integer[] NOT NULL DEFAULT '{}',
    ADD COLUMN quest_ready_serial smallint NOT NULL DEFAULT 0;
