-- Each hero keeps one Return Home timer across chapters and changes of inn.
ALTER TABLE characters ADD COLUMN home_ready_at timestamptz;
