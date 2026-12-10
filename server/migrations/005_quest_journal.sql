-- Each acceptance gets its own handle, including when a hero retakes a quest.
ALTER TABLE character_quests ADD COLUMN entry_id integer GENERATED ALWAYS AS IDENTITY UNIQUE;
