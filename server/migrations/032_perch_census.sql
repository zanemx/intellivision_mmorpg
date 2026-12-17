-- Bash's census now counts Yellow Perch, the lake's only fish. Heroes who
-- accepted it earlier get credit for the perch already in their bag, as
-- 029 did for minnows.
UPDATE character_quests AS q
SET objective_counts = q.objective_counts ||
    jsonb_build_object('collect/yellow_perch', LEAST(i.quantity, 2))
FROM character_inventory AS i
WHERE q.character_id = i.character_id AND i.item_id = 'yellow_perch'
  AND q.quest_id = 'minnow_census' AND NOT q.completed
  AND COALESCE((q.objective_counts->>'collect/yellow_perch')::int, 0) < LEAST(i.quantity, 2);
