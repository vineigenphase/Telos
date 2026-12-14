-- 053_mock_papers_sections.sql
-- Question banks get sections: /mocks groups mock_papers rows by subject
-- (TMUA, ESAT) and then by category (mixed mock sets, topic sets).
--
-- slug       stable key for the bulk import (scripts/upload_question_banks.py),
--            which upserts on it. NULL for rows added by hand at /admin/mocks,
--            so the partial unique index ignores them.
-- category   'mixed' or 'topic'. Existing rows (TMUA Challenging Question
--            Banks 1-5) take the default, 'topic'.
-- topic      free text for topic sets, e.g. 'Probability'.
-- also_esat  a TMUA topic set that is also listed under ESAT -> Topic sets.
--            One row shown in two places: same id, same purchase, same download.
-- question_count, suggested_minutes   shown under the title on /mocks.
-- sort_order order within a section; NULL sorts first, so the hand-added
--            banks that have already sold stay at the top.
--
-- Additive only. Idempotent.

ALTER TABLE mock_papers ADD COLUMN IF NOT EXISTS slug              TEXT;
ALTER TABLE mock_papers ADD COLUMN IF NOT EXISTS category          TEXT NOT NULL DEFAULT 'topic';
ALTER TABLE mock_papers ADD COLUMN IF NOT EXISTS topic             TEXT;
ALTER TABLE mock_papers ADD COLUMN IF NOT EXISTS also_esat         BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE mock_papers ADD COLUMN IF NOT EXISTS question_count    INTEGER;
ALTER TABLE mock_papers ADD COLUMN IF NOT EXISTS suggested_minutes INTEGER;
ALTER TABLE mock_papers ADD COLUMN IF NOT EXISTS sort_order        INTEGER;

CREATE UNIQUE INDEX IF NOT EXISTS mock_papers_slug_key
    ON mock_papers (slug) WHERE slug IS NOT NULL;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'mock_papers_category_check'
          AND conrelid = 'mock_papers'::regclass
    ) THEN
        ALTER TABLE mock_papers
            ADD CONSTRAINT mock_papers_category_check
            CHECK (category IN ('mixed', 'topic'));
    END IF;
END
$$;
