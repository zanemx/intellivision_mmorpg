-- Servers from before 015 insert heroes without naming `active`. Defaulting it
-- to true keeps that release working on this schema (the deploy's rollback
-- check runs it), since such servers allow only one hero per player. Current
-- servers always set `active` explicitly.
ALTER TABLE characters ALTER COLUMN active SET DEFAULT true;
