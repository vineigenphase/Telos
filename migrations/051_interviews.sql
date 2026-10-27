-- 051_interviews.sql
-- Telos Interview: one row per mock Oxbridge interview.
--
-- `messages` is JSON stored as TEXT, not JSONB, on purpose. db.py rewrites
-- every `?` into a placeholder, so Postgres's jsonb `?` operator is
-- unreachable from this codebase anyway, and nothing ever queries inside the
-- transcript: it is read whole, appended to, and written back whole.
--
-- `free` marks the one free interview every account gets. It is stored on the
-- row rather than worked out later from whether a pass was active at the time,
-- because a pass bought afterwards must not turn a free interview into a paid
-- one retroactively, and the free allowance is counted from these rows.
--
-- Passes are not a table of their own. They reuse `access_passes` (045) with
-- scope 'INTERVIEW' or 'INTERVIEW_LIVE', which was built for exactly this
-- shape: one payment, a fixed window, nothing renews.
--
-- Idempotent.

CREATE TABLE IF NOT EXISTS interviews (
    id          TEXT PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    subject     TEXT,
    problem_id  TEXT,
    messages    TEXT NOT NULL,
    hints_used  INT DEFAULT 0,
    turns       INT DEFAULT 0,
    turn_limit  INT,
    status      TEXT DEFAULT 'live',
    report      TEXT,
    free        BOOLEAN,
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    ended_at    TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS interviews_user_created
    ON interviews (user_id, created_at DESC);

COMMENT ON COLUMN interviews.status IS
    'live (in progress), ended (the tutor or the turn limit closed it), '
    'reported (the report has been written).';
COMMENT ON COLUMN interviews.messages IS
    'JSON array as text. Assistant messages carry "hint": true when the tutor '
    'gave a hint; user messages carry "had_image" when the scratchpad was shown.';
