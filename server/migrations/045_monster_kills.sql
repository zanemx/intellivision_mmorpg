-- Combat now logs the monster ID and the hero who landed the killing blow.
-- The old trigger inferred both from a wolf's previous target, which can be
-- missing on a one-hit kill. Retire it to keep one event per kill.
DROP TRIGGER analytics_wolf_killed ON forest_wolves;
DROP FUNCTION analytics_wolf();
