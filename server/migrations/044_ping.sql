-- The cartridge reports its last exchange's round trip (in frames) with each
-- combat poll; the party screen shows it for everyone online.
ALTER TABLE room_presence ADD COLUMN IF NOT EXISTS ping_frames integer;
