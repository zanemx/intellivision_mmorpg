-- Instanced zones (the Haunted Cellar): each party gets its own copy of the
-- zone's rooms. A hero's instance_id says which copy it is in; 0 outside one.
-- An instance stays alive for INSTANCE_IDLE_SECONDS (instances.py) after a
-- hero last stood in it, so a party can walk out and back, or run back from
-- the graveyard, and find its fights where it left them.
ALTER TABLE characters ADD COLUMN instance_id integer NOT NULL DEFAULT 0;
CREATE TABLE instances (
    instance_id serial PRIMARY KEY,
    zone_id text NOT NULL,
    created_at double precision NOT NULL,
    last_seen double precision NOT NULL
);
-- Elites remember who hurt them (threat) and when they last cast or healed.
ALTER TABLE forest_wolves ADD COLUMN threat text NOT NULL DEFAULT '';
ALTER TABLE forest_wolves ADD COLUMN next_cast double precision NOT NULL DEFAULT 0;
