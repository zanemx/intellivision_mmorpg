-- Already counted catches may still be in the bag. Only raise progress to
-- the number on hand, preserving credit for fish the hero has since used.
UPDATE character_quests AS q
SET objective_counts = q.objective_counts ||
    jsonb_build_object('collect/mud_minnow', LEAST(i.quantity, 2))
FROM character_inventory AS i
WHERE q.character_id = i.character_id AND i.item_id = 'mud_minnow'
  AND q.quest_id = 'minnow_census' AND NOT q.completed
  AND COALESCE((q.objective_counts->>'collect/mud_minnow')::int, 0) < LEAST(i.quantity, 2);
