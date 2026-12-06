CREATE TABLE players (
    player_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    token_hash BYTEA UNIQUE NOT NULL
);

CREATE TABLE player_positions (
    player_id INTEGER PRIMARY KEY REFERENCES players(player_id),
    x INTEGER NOT NULL CHECK (x BETWEEN 0 AND 152),
    y INTEGER NOT NULL CHECK (y BETWEEN 0 AND 80)
);

CREATE TABLE room_presence (
    player_id INTEGER PRIMARY KEY REFERENCES players(player_id),
    last_seen DOUBLE PRECISION NOT NULL
);

CREATE TABLE player_colors (
    player_id INTEGER PRIMARY KEY REFERENCES players(player_id),
    slot INTEGER NOT NULL CHECK (slot BETWEEN 0 AND 14)
);

CREATE TABLE characters (
    character_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    player_id INTEGER UNIQUE NOT NULL REFERENCES players(player_id),
    name TEXT UNIQUE NOT NULL,
    gender INTEGER NOT NULL CHECK (gender BETWEEN 0 AND 1),
    race INTEGER NOT NULL CHECK (race BETWEEN 0 AND 2),
    class INTEGER NOT NULL CHECK (class BETWEEN 0 AND 2),
    specialization INTEGER NOT NULL CHECK (specialization BETWEEN 0 AND 2),
    level INTEGER NOT NULL DEFAULT 1 CHECK (level BETWEEN 1 AND 99),
    health INTEGER NOT NULL,
    armor INTEGER NOT NULL,
    strength INTEGER NOT NULL,
    agility INTEGER NOT NULL,
    intelligence INTEGER NOT NULL,
    will INTEGER NOT NULL,
    stamina INTEGER NOT NULL,
    damage_rate INTEGER NOT NULL,
    luck INTEGER NOT NULL,
    hit_rate INTEGER NOT NULL,
    critical_strike INTEGER NOT NULL,
    dodge INTEGER NOT NULL,
    resist_magic INTEGER NOT NULL,
    skill_chance INTEGER NOT NULL
);
