-- Keep the existing accounts and hashes, including across a server rollback.
CREATE UNIQUE INDEX beta_labels ON beta_pins (lower(label));
ALTER TABLE beta_pins ADD COLUMN revoked_at TIMESTAMPTZ;
ALTER TABLE beta_pins ADD COLUMN revision INTEGER NOT NULL DEFAULT 1;
-- Never assign a replaced or revoked key to another tester.
CREATE TABLE retired_beta_keys (key_hash BYTEA PRIMARY KEY);
