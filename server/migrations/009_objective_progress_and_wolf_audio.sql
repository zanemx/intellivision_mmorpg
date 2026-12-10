ALTER TABLE character_quests ADD COLUMN objective_counts jsonb NOT NULL DEFAULT '{}';
ALTER TABLE forest_wolves ADD COLUMN death_count bigint NOT NULL DEFAULT 0;
