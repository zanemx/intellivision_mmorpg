-- Separate staff identities from player profiles and beta keys.
CREATE TABLE dashboard_staff (
    email text PRIMARY KEY CHECK (email=lower(email)),
    google_sub text UNIQUE,
    role text NOT NULL CHECK (role IN ('owner','admin','moderator')),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE dashboard_sessions (
    token_hash bytea PRIMARY KEY,
    -- Only the transitional admin password uses a NULL subject.
    google_sub text REFERENCES dashboard_staff(google_sub) ON DELETE CASCADE,
    config_tag bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    seen_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE dashboard_nonces (
    nonce_hash bytea PRIMARY KEY,
    expires_at timestamptz NOT NULL
);
CREATE TABLE dashboard_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at timestamptz NOT NULL DEFAULT now(),
    actor text NOT NULL,
    action text NOT NULL,
    target text
);
