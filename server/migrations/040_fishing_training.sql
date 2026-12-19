-- Fishing is learned from Fisherman Reed, and casting needs a rod (or the
-- Fine Pole) in the bag. Heroes who have already fished keep fishing: they
-- count as trained and get a used rod unless they own the Fine Pole.
ALTER TABLE characters ADD COLUMN fishing_trained boolean NOT NULL DEFAULT false;

ALTER TABLE characters DISABLE TRIGGER USER;
ALTER TABLE character_inventory DISABLE TRIGGER USER;
UPDATE characters SET fishing_trained = true WHERE fish_caught > 0;
INSERT INTO character_inventory (character_id, item_id, quantity)
SELECT c.character_id, 'fishing_rod', 1 FROM characters c
WHERE c.fish_caught > 0 AND NOT EXISTS (
    SELECT 1 FROM character_inventory i WHERE i.character_id = c.character_id
    AND i.item_id IN ('fine_pole', 'fishing_rod'));
ALTER TABLE character_inventory ENABLE TRIGGER USER;
ALTER TABLE characters ENABLE TRIGGER USER;
