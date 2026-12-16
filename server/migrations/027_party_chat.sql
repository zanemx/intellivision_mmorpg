-- Parties of up to three heroes. A member's position (0-2) picks the color
-- everyone sees: blue, red, white.
CREATE TABLE parties (
    party_id serial PRIMARY KEY
);

CREATE TABLE party_members (
    character_id integer PRIMARY KEY REFERENCES characters(character_id) ON DELETE CASCADE,
    party_id integer NOT NULL REFERENCES parties(party_id) ON DELETE CASCADE,
    position smallint NOT NULL CHECK (position BETWEEN 0 AND 2),
    UNIQUE (party_id, position)
);

-- One pending invitation per invited hero; the newest wins.
CREATE TABLE party_invites (
    to_character integer PRIMARY KEY REFERENCES characters(character_id) ON DELETE CASCADE,
    from_character integer NOT NULL REFERENCES characters(character_id) ON DELETE CASCADE,
    created_ms bigint NOT NULL
);

-- Each hero's latest quick-chat phrase, shown to the room for a few seconds.
CREATE TABLE room_chat (
    character_id integer PRIMARY KEY REFERENCES characters(character_id) ON DELETE CASCADE,
    phrase smallint NOT NULL,
    seq integer NOT NULL DEFAULT 0,
    said_ms bigint NOT NULL
);
