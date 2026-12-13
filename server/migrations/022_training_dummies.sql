-- One target per solid X tile. An untouched or respawned dummy has full health.
CREATE TABLE training_dummies (
    area_id smallint NOT NULL,
    x smallint NOT NULL,
    y smallint NOT NULL,
    health smallint NOT NULL CHECK (health >= 0),
    respawn_at double precision NOT NULL,
    PRIMARY KEY (area_id, x, y)
);
