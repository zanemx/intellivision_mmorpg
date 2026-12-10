ALTER TABLE characters
    ADD COLUMN fish_caught bigint NOT NULL DEFAULT 0,
    ADD COLUMN fish_ready double precision NOT NULL DEFAULT 0;
