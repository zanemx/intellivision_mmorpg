-- Ranks each hero has learned in their class's talent tree. A hero earns one
-- point per level-up; unspent points are (level - 1) minus the ranks here.
CREATE TABLE character_talents (
    character_id integer NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    talent_id text NOT NULL,
    rank smallint NOT NULL CHECK (rank BETWEEN 1 AND 5),
    PRIMARY KEY (character_id, talent_id)
);
