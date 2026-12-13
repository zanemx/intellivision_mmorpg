-- The original trial auto-completed on the kill and paid nothing.
-- Keep the kill and acceptance so those heroes can collect Vale's reward.
UPDATE character_quests
SET completed = false
WHERE quest_id = 'gate_trial' AND completed
  AND objective_counts @> '{"break_dummy/training_grounds": 1}';
