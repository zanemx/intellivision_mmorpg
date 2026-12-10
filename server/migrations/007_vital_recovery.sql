-- Fractions are ten-thousandths of a point. Recovery is timed per online
-- session so time spent offline never banks points.
ALTER TABLE room_presence
    ADD COLUMN vitals_ms bigint,
    ADD COLUMN health_after_ms bigint NOT NULL DEFAULT 0,
    ADD COLUMN health_fraction integer NOT NULL DEFAULT 0,
    ADD COLUMN energy_fraction integer NOT NULL DEFAULT 0;
