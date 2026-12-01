-- 052_peak_advice.sql
-- Peak Advice: Telos-branded PDF advice volumes that release on fixed dates.
--
-- There is no scheduler. Every volume is uploaded ahead of time with a
-- `publish_at` (UTC), and every page and the file route filter on
-- publish_at <= now at request time, so a volume "releases" the moment its
-- time passes whether or not anything runs at midnight.
--
-- Live to users  <=>  status = 'scheduled' AND publish_at <= now
--                     AND pdf_dark IS NOT NULL AND pdf_light IS NOT NULL
--
-- The PDFs are BYTEA in this table rather than files: the web container's
-- filesystem is ephemeral, each PDF is ~250 KB, and keeping them here means
-- they travel with the row, are covered by Neon's backups, and need no second
-- store. They are never under /static and have no public URL.
--
-- `status` is owned by the admin screen. The sync command upserts metadata
-- and PDFs by slug and never writes it, so a hold survives a re-sync.
--
-- Additive only. Idempotent.

CREATE TABLE IF NOT EXISTS peak_advice_volumes (
    id             SERIAL PRIMARY KEY,
    slug           TEXT NOT NULL UNIQUE,
    track          TEXT NOT NULL,
    subject        TEXT NOT NULL,
    board          TEXT,
    volume         INT NOT NULL,
    issue          TEXT,
    title          TEXT,
    subtitle       TEXT,
    subject_label  TEXT,
    spec           TEXT,
    pdf_dark       BYTEA,
    pdf_light      BYTEA,
    sha_dark       TEXT,
    sha_light      TEXT,
    pages          INT,
    publish_at     TIMESTAMPTZ NOT NULL,
    status         TEXT NOT NULL DEFAULT 'scheduled'
                   CHECK (status IN ('scheduled', 'held')),
    synced_at      TIMESTAMPTZ,
    created_at     TIMESTAMPTZ DEFAULT NOW(),
    updated_at     TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS peak_advice_volumes_publish
    ON peak_advice_volumes (publish_at);

-- One row per open of a released volume. Drives the sidebar's NEW pill (a
-- volume released in the last 7 days that this user has not opened) and the
-- admin view counts.
CREATE TABLE IF NOT EXISTS peak_advice_views (
    id         SERIAL PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    volume_id  INTEGER NOT NULL REFERENCES peak_advice_volumes(id) ON DELETE CASCADE,
    mode       TEXT,
    viewed_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS peak_advice_views_user_volume
    ON peak_advice_views (user_id, volume_id);
