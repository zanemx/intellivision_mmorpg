-- One pending loot summary per hero. Use the quest notice sequence so a
-- delayed discovery acknowledgment cannot clear a different kind of notice.
ALTER TABLE characters ADD COLUMN loot_notice_id integer,
                       ADD COLUMN loot_message varchar(20);
