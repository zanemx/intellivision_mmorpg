-- When a spirit first stood on its body: it rises three seconds later if it
-- stays (the cartridge counts 3, 2, 1). NULL while it is elsewhere.
ALTER TABLE characters ADD COLUMN corpse_touch_ms BIGINT;
