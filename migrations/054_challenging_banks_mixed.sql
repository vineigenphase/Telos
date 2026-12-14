-- 054_challenging_banks_mixed.sql
-- The five TMUA Challenging Question Banks (owner, 2026-12-14):
--   * they are mixed sets, not topic sets;
--   * they cost £1.99, like every question bank from December 2026;
--   * their titles and download names are two-digit numbered, to sit
--     neatly beside "TMUA Paper 1 Mixed Mock 01" and friends;
--   * they get slugs, so the bulk import and any later script can name them.
-- sort_order stays NULL so they keep the top of TMUA -> Mixed mock sets.
--
-- Matches on the old or new title, so it is idempotent and touches no other row.

UPDATE mock_papers
SET category    = 'mixed',
    price_pence = 199,
    title       = 'TMUA Challenging Question Bank 0' || n.num,
    orig_name   = 'TMUA_Challenging_Question_Bank_0' || n.num || '.pdf',
    slug        = 'tmua-challenging-0' || n.num
FROM (VALUES ('1'), ('2'), ('3'), ('4'), ('5')) AS n(num)
WHERE mock_papers.title IN ('TMUA Challenging Question Bank ' || n.num,
                            'TMUA Challenging Question Bank 0' || n.num);
