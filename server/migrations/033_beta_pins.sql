-- Beta testers sign in on the web player with a PIN. Each PIN belongs to
-- one player; redeeming it returns that player's token (kept here, since
-- players only store a hash), so a tester can use any browser.
CREATE TABLE beta_pins (
    pin_hash BYTEA PRIMARY KEY,
    player_id INTEGER UNIQUE NOT NULL REFERENCES players(player_id),
    token TEXT NOT NULL,
    label TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_used TIMESTAMPTZ
);
