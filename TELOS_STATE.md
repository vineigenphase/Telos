# Telos — where we left off

**Last updated: 2026-12-14 (evening).** Living handoff document. Read this first, then
`TELOS_V2_SPEC.md` and `TELOS_V2_ADDENDUM.md` (the addendum reorders the
phases and adds the mobile/PWA work).

**`TELOS_ARCHIVE.md` holds the reasoning behind every settled decision.** This
file lists them; that one says why, and what it cost to find out. It was split
out on 2026-08-30 because the settled section had grown to 730 of this file's
1,063 lines, which made the document you are meant to read first the one nobody
finished. Archived means settled, not superseded — if the archive disagrees
with the code or with this file, trust those and fix the archive.

Update this file whenever a phase ships. It is the one thing that survives a
wiped machine, because it lives in the GitHub repo.

### Session — 2026-12-14: December question banks, merged and live

- **What:** 59 new £1.99 PDF sets (free with Pro) from `telos_question_banks_2026-12.zip`:
  TMUA 15 Paper 1-style + 8 Paper 2-style mixed mocks (20 q, 75 min), 23 TMUA
  topic sets (20 q; 20 of them `also_esat`), ESAT 5 Mathematics 1 + 8
  Mathematics 2 "Stretch Mocks" (27 q, 40 min). 460 questions; the 23 TMUA
  mixed mocks use each once, the topic sets regroup the same 460.
- **Kit:** `tools/question-banks/` (git-ignored: paid PDFs, `manifest.json`,
  `questions.json`, `originals/`). `questions.json` is the 460 questions as
  LaTeX data, not imported; they are not Exam Mode papers (no per-option traps).
- **Migration 053** (applied to Neon 2026-12-14, additive): `mock_papers` gains
  `slug` (partial unique index), `category` (`mixed`|`topic`, CHECK, default
  `topic`), `topic`, `also_esat`, `question_count`, `suggested_minutes`,
  `sort_order`.
- **Owner decisions (2026-12-14):** the five Challenging banks are **mixed**;
  **every** question bank is **£1.99** (was £1); titles numbered by type.
  Migration 054 (applied, live at once since prices are read from the row)
  made ids 4–8 `TMUA Challenging Question Bank 01`–`05`, `mixed`, 199p, slugs
  `tmua-challenging-01`…, download names to match; `sort_order` NULL keeps them
  at the top of TMUA → Mixed. The kit's `manifest.json` was rewritten (original
  kept as `manifest.original.json`): `TMUA Paper 1 Mixed Mock 01–15`,
  `TMUA Paper 2 Mixed Mock 01–08`, `ESAT Maths 1 Stretch Mock 01–05`,
  `ESAT Maths 2 Stretch Mock 01–08`, `TMUA Topic Set 01–23: <topic>` in
  syllabus order (algebra → calculus → functions → number/counting/stats →
  geometry → logic/proof), sentence-case topics, 199p, PDFs renamed to match.
  Pro pricing line: "Every question bank, free (TMUA & ESAT mixed mocks and
  topic sets)"; Pro Zone's list says the same. The landing "came from TikTok"
  card orders banks `sort_order NULLS FIRST` so it still features Bank 01.
- **`/mocks`** groups by TMUA → Mixed / Topic, then ESAT → Mixed / Topic.
  ESAT Topic = `topic` rows with subject ESAT **or** `also_esat`: one row in two
  places, so one purchase covers both. Order: `sort_order NULLS FIRST, title`
  (the five sold banks stay on top). `<details>` per section; phones fold all
  but the first. Helper: `mock_sections()` in `app.py`.
- **Import:** `POST /admin/mocks/import-one` (admin, JSON) upserts by slug and
  **never changes `price_pence` of an existing row**. Script:
  `.venv\Scripts\python.exe scripts\upload_question_banks.py` (`--dry-run`,
  `--base`, `--only SLUG`, `--manifest`). Tried end to end against the local
  server with a one-item `zztest-` manifest only: the local server uses the
  production DB, so a full local run would publish 59 rows whose files are on
  the laptop. **Run it for real only against production, after merge.**
- **Admin form** gains Section, Topic and "Also show under ESAT".
- `test_mock_sections.py` (35 checks) added to `run_all.py`.
- **Merged and live 2026-12-14** (`2679be2`); the owner ran the upload: 64 rows,
  all 199p, 20 shared topic sets. Spot-checked on live data: free sees Buy
  £1.99 and is sent to buy; Pro gets the download; anonymous goes to sign-in.
- **`/mocks` redesign** (merged and live 2026-12-14, `3304670`): "Question banks" page with
  one subject at a time. A sticky bar holds the TMUA/ESAT switch, instant
  search and filter chips per group. Numbered sets (Challenging banks,
  Paper 1/2 mocks, Maths 1/2 stretch mocks) are a grid of number tiles; topic
  sets are compact cards. Shared descriptions and "20 questions · 75 min" are
  said once per group. One gold "Get Pro" (free) or one "included" line (Pro)
  replaces the per-row pills, and Buy is an outline button. Progressive: with
  no JS the full grouped catalogue renders and the bar stays hidden. Grouping
  logic: `_mock_subgroups()` / `_MOCK_KINDS` in `app.py`, keyed off slug
  prefixes. `qb-` classes in `telos.css`.

### Latest sessions — 2026-12-01 to 12-04, everything merged and live

- **10 aeronautical Interview problems** (12-04, `e898490`):
  `interview_problems_aero.py`, appended to `PROBLEMS` and tagged in
  `PROBLEM_TRACKS`. 90 problems in all (engineering 30, others 20 each).
  Branches now: Mechanical 19, Aeronautical 14, Chemical 6, General 30.
  Banked turn and hover power count as both Mechanical and Aeronautical.
- **Peak Advice** (12-01): monthly Telos-branded PDF volumes, Dark + Light,
  released by date with **no scheduler**: `publish_at` is compared with the
  clock on every request. PDFs are BYTEA in `peak_advice_volumes`
  (migration 052, applied). The six Vol 1s are live; Vol 2 (1 Jan) and Vol 3
  (1 Feb) are metadata-only "coming soon" rows. Published with
  `railway run ".venv\Scripts\flask.exe" --app app peak-advice sync` from the
  owner's machine, because the source kit (`tools/peak-advice/`) must stay out
  of the public repo. Full guide: `docs/peak-advice.md`.
- **Pro Zone opens to everyone** (12-01, `pro_zone.py`): one sidebar item whose
  tabs (Peak Advice, Monthly notes, Resources) drop down under it. Its landing
  page, "Try one free", gives free accounts General Vol 1, the first monthly
  note ever published, and the hardest question from a free TMUA paper
  (TMUA-P2-A Q15) with click-to-answer. The rest shows locked with one gold
  "Unlock everything with Pro". `/peak-advice` 301s to `/pro/peak-advice`.
  Free accounts see a dismissible "Try Pro Zone" card on Today.
- **40 hard Telos Interview problems** (12-02, `b330594`):
  `interview_problems_hard.py`, appended to `PROBLEMS`. 80 problems,
  20 per subject; difficulty 3 now has 11/11/11/10 (maths/physics/natsci/
  engineering). `?level=3` filters to them, but no page offers a level picker.
- **TMUA Challenging Question Banks 2–5 on sale** (12-02): uploaded through
  Admin → Manage Mocks as `mock_papers` ids 5–8 (subject TMUA, £1.00, Bank 1
  is id 4 with 3 sales). Files are on the Railway volume (`STORAGE_DIR/mocks`)
  and verified to download. Source kit and print-friendly `-light` PDFs in
  `tools/tmua-banks/`, git-ignored.
- **Question banks are free for Pro** (12-02, `15cc8d7`): Pro accounts
  download any set without buying, checkout never charges them, `/mocks`
  shows "Included with Pro". Pro pricing line: "Every question bank, free
  (TMUA Challenging Banks and more)".
- **A more natural tutor voice** (12-02, `6bb1cf6`): still the browser's own
  speech (free), but it now ranks voices (neural "Natural"/"Online", Apple
  Enhanced/Premium/Siri, Google UK English first; novelty voices out), speaks
  a sentence at a time while the reply streams in at rate 0.96 (also dodges
  Chrome cutting long speech at ~15 s), and reads maths and shorthand as a
  tutor would ("f prime of x", Greek letters, "equals", "for example").
  Quality depends on the device: excellent in Edge and on recent Apple
  devices, basic in Chrome on older Windows. A paid neural TTS (OpenAI,
  ElevenLabs) was offered as the next step and not yet chosen.
- **Engineering branches** (12-02, live): starting an Engineering interview asks Mechanical (17 problems),
  Aeronautical (4), Chemical (6) or General (all 20) — counts as of 12-02;
  see 12-04 above for the current ones. Tags live in
  `interview_problems.PROBLEM_TRACKS`; `test_interview` fails if an
  engineering problem is untagged. Aeronautical was thin; 12-04 added 10.
- **Pricing lists** now name the free taste under Free and, under Pro, every
  Peak Advice volume, monthly notes, resources, every TMUA & ESAT mock paper
  and every question bank.
- **TikTok promo for Telos Interview** rendered locally (not in the repo):
  `C:\Users\User\Videos\telos-promo\` (27.5 s, 1080×1920, `render.py`
  re-renders it with Pillow + ffmpeg and a synthesised soundtrack).
- **Accounts snapshot (2026-12-02, test accounts excluded):** 20 accounts
  (first 2026-08-13), 2 created in the last 7 days; 13 have picked subjects,
  5 have logged a paper; 4 active in the last 7 days (analytics events);
  3 Pro, all grandfathered (owner + two), **0 paying Stripe subscriptions**;
  6 interviews by 4 people; Peak Advice views so far are only from the
  owner's `telos` account.

### Session — 2026-11-30, everything merged and live

- **Telos 2.0 redesign, all six steps** (tokens, nav, Today, landing,
  Interview home, sweep) — rows in Phase status. Only the owner's phone check
  remains.
- **Telos Interview is on sale.** Live Stripe product `prod_ViviVHtgycBN5q`
  with one-off prices £9.99 / £29 / £59, Railway `STRIPE_PRICE_INTERVIEW_*`
  set, `check_stripe.py` READY, week + season checkouts verified to reach
  Stripe Checkout. The £59 pass stays off sale until `INTERVIEW_BOOKING_URL`.
  **No real card has bought a pass yet.** `FOUNDER` code: owner chose none.
- **Stale Stripe customers fixed:** 3 users (incl. the owner) had pre-go-live
  test-mode customer ids, so every checkout failed for them. One helper,
  `stripe_customer_for()` in app.py, now checks and replaces them for Pro,
  mock sets, Exam Mode and Interview.
- **Subject picker search** (onboarding + Subjects), type-to-filter.
- **Logo → landing:** `/home` renders the landing page signed in or not; the
  logo links there from the app and Interview; signed-in visitors get "Open
  Telos" instead of Log in / Start free. Canonical stays `/`.
- **Performance:** `/favicon.ico` route; Google Fonts load non-blocking in all
  eight layouts; the landing page inlines generated critical CSS
  (`scripts/build_critical_css.py`) and loads telos.css/landing.css async.
- **Interview season banner** at the top of the landing page, counting down
  to the real season end (`INTERVIEW_SEASON_END`), gone after it. Evening
  restyle: purple/pink with a pink "LIMITED TIME" flag and pink button (the
  owner wanted it off-palette so it stands out from the gold app), plus the
  owner's option (c), copy only: "1 · Your first interview, free" then
  "2 · Then Telos Pro, free for 7 days" with a trial link (visitors →
  `/register?plan=year`, signed in → `/subscription#plans`, hidden for Pro).
  The fine print says Interview passes are separate from Pro, because Pro
  does not include Interview. Options (a) Pro includes Interview and (b) a
  discounted bundle were offered and not chosen.
- **Evening UX round** (owner feedback):
  * Subject picker readability: big bold serif subject names, bold level
    headings with a gold dot, 58px board cards, 24px tick box, gold ticked
    state.
  * Interview scratchpad (phone): the question floats on a draggable
    frosted-glass panel (`#padQ` in `interview.html`, logic in
    `interview_room.js`): drag by its bar (finger/mouse/pen), tap to
    collapse/expand in place, fades while writing, position kept per
    interview in sessionStorage. Hidden from 900px, where the problem sits
    beside the pad.
  * Pro gate on /revise now says "Practice is a Telos Pro feature"; page
    title Practice. The `?from=` slug is now `practice`.
  * 7-day Pro trial pushed: onboarding card with a gold "Save and start my
    7 free days" (saves subjects first, then `/subscription?from=onboarding
    #plans`; "Continue free" kept; hidden for Pro); landing hero "7 DAYS
    FREE" callout and a pricing band. Terms always beside the offer: card
    required, renews unless cancelled before day 7.
  * Landing: "CAME FROM @VINI_NOESIS" lost its question mark.
- **Lighthouse, production landing** (after all of the above): accessibility
  100, best practices 100, SEO 100; performance desktop 93, mobile 53-63.
  Mobile first paint went 4.8s → 1.6-2.6s, but style/layout work (blurred
  sticky nav, animated paper card, scroll-reveal measuring) now lands after
  paint as ~0.8-1.2s total blocking time. The owner chose not to chase it.

---

## What Telos is

A Flask past-paper tracker for A-level students. Log past papers, enter marks
per question, see weak topics, get a predicted grade. Free tier = diagnosis;
Pro tier = prediction and prescription.

- **Live:** https://telosapp.co.uk
- **Repo:** github.com/vineigenphase/Telos (auto-deploys `main`)
- **Local:** path varies by machine — `C:\Users\User\Telos` on one,
  `C:\Users\svinu\past_paper_tracker` on another. Same repo either way.

---

## Infrastructure

| Piece | Detail |
|---|---|
| Host | Railway, project `hospitable-illumination`, service `web`, EU West |
| Database | Neon Postgres, eu-west-2 London. Use the **direct** connection string, not `-pooler` — psycopg3 prepared statements clash with PgBouncer |
| DB layer | `db.py` — a psycopg3 shim that makes Postgres quack like the old `sqlite3` API (`?` placeholders, `.lastrowid`, sqlite3.Row-alike) |
| Files | Railway volume `web-volume` at `/data`; `STORAGE_DIR` → `/data/uploads` and `/data/mocks` |
| DNS | Cloudflare. Apex CNAME-flattened to Railway. **Records must stay DNS-only (grey cloud)** or Railway cert validation breaks |
| Email | Resend, sending as `noreply@telosapp.co.uk`, DKIM/SPF/MX verified |
| Exam Mode | 8 tables (`exam_papers`, `exam_questions`, `exam_attempts`, `exam_responses`, `exam_purchases`, `exam_scale_anchors`, `exam_spec_refs`), migrations 041-043. Five Mock A papers published, 121 questions, £1 each |
| Admissions papers | All 34 official PDFs on the volume at `STORAGE_DIR/admissions` — 16 ENGAA/NSAA (one per sitting) and 18 TMUA (one per paper) — uploaded through `/admin/admissions/papers`, **never committed**. `scripts/admissions/answer_keys.json` (tracked, 25 keys) is what marks them. Free to every signed-in student |
| Payments | Stripe, **live mode** since 2026-08-28. Full lifecycle verified with a real card — charge, webhook, Pro granted, cancel, access removed. 7-day free trial, card up front. Re-checked 2026-09-16 with `scripts/check_stripe.py`: `READY`, both prices on `prod_V9MGf8ekk9ZPDp`, webhook enabled with all 7 events, portal configured. **Telos Interview** product `prod_ViviVHtgycBN5q` (2026-11-30): one-off GBP prices week £9.99, season £29, live £59, created from `interview.PASSES`; `check_stripe.py` READY again. Account: charges + payouts enabled, card payments active |
| Git auth | Repo-scoped PAT in Windows Credential Manager, so `git push` just works |

### Environment variables (values live in Railway, never in git)

`DATABASE_URL`, `SECRET_KEY`, `STORAGE_DIR`, `CANONICAL_HOST`,
`RESEND_API_KEY`, `MAIL_FROM`, `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY`,
`STRIPE_WEBHOOK_SECRET`, `STRIPE_PRICE_MONTHLY`, `STRIPE_PRICE_ANNUAL`,
`STRIPE_PRICE_LEGACY`, `STRIPE_PRICE_ID` (old name for legacy),
`TUTORING_EMAIL`, `LEGAL_NAME`, `LEGAL_EMAIL`.

Telos Interview adds: `ANTHROPIC_API_KEY` (unset = mock tutor, canned
replies), `CLAUDE_MODEL` and `REPORT_MODEL` (both default
`claude-sonnet-5-5`), `STRIPE_PRICE_INTERVIEW_WEEK`,
`STRIPE_PRICE_INTERVIEW_SEASON`, `STRIPE_PRICE_INTERVIEW_LIVE`,
`INTERVIEW_BOOKING_URL` (the £59 pass is hidden until it is set),
`INTERVIEW_SEASON_END` (default `2026-12-20`), `TUTOR_NAME` (default Vinu).
`INTERVIEW_MOCK_AI=1` forces the mock tutor even with a key; the tests set it.

`LEGAL_NAME` is the one with no sensible default — the terms name whoever is
contracting with the student, and Telos is run by a sole trader, so it is a
person's legal name. It is set in Railway. Unset, `/terms` and `/privacy`
render a conspicuous placeholder and `test_legal.py` fails in production while
only warning locally. `LEGAL_EMAIL` falls back to `TUTORING_EMAIL`.

See `.env.example`. Pull real values with `railway variables`.

---

## Phase status

Order (from the addendum): `0 → 0.4 → 0.6 → 1 → 2 → 3 → 2.5 → 5 → 4 → 9 → 6 → 7 → 10`
(Phase 8, the weekly parent report, was cut on 2026-08-25.)

| Phase | What | Commit | Status |
|---|---|---|---|
| 0 | Data-driven pricing table, fixed Free/Pro contradiction | `f7fad02` | **live** |
| 0.4 | Custom domain, canonical-host 301, HTTPS + cookie hardening, robots/sitemap | `fbe12c5` | **live** |
| 0.6 | Mobile-first CSS, bottom tab bar, phone mark entry, per-topic heatmap | `f6ac99c` | **live** |
| 1 | Schema for tiers/plans, migrations framework | `edc6343` | **live** |
| 2 | Access control, `user_is_pro` single source of truth | `616346b` | **live** |
| 3 | Predicted grade engine | `36cdb62` | **live** |
| 5 | £4.99/mo + £39.99/yr, webhook-only entitlements, billing portal, analytics | `da0b797` | **live** (yearly repriced 2026-08-26 — `TELOS_ARCHIVE.md`, "The landing page, pricing") |
| — | Password reset via emailed single-use link | `34faf81` | **live** |
| 2.5 | PWA — manifest, service worker, install prompt, offline shell (a-d; 2.5e web push deferred) | `891147a` | **live** |
| 4 | Prescriptions — "your next 3 questions", Today panel | `98c0589` | **live** |
| — | UI overhaul — Editorial treatment across all twelve screens, new stroke logo | `7df213d` | **live** |
| 9 | Shareable card export — the growth engine | `0df51d7` | **live** |
| — | Page loader — the mark charges during navigation | `0df51d7` | **live** |
| 6 | Spaced repetition — queue fills itself, SM-2 simplified, daily cap | `pending` | **live** |
| — | 7-day free trial — card up front, converts automatically | `e703cfd` | **live** |
| — | README, proprietary LICENSE, `/terms`, `/privacy` | `9e57de0` | **live** |
| — | Social preview card + landing `og:image` | `e60265b` | **live** |
| — | Revision mentoring added to the tutoring section | `b706354` | **live** |
| 11 | Admissions tests — TMUA, ESAT, ENGAA/NSAA catalogue, ungraded model | `eca34f9` `44bc94e` | **live** |
| 11 | Exam Mode — schema, loader, admin screens | `7450fc7` | **live** |
| 11 | Exam Mode — attempt lifecycle, server-authoritative timing | `90801ae` | **live** |
| 11 | Exam Mode — the test player | `2f1ecd2` `1ff7762` | **live** |
| 11 | Exam Mode — results screen | `4858bc2` | **live** |
| 11 | Exam Mode — QA pass, £1 per paper, advertised on the landing page | `9bfc838` `317e050` | **live** |
| 11 | Exam Mode pages styled — the Phase 11 templates used five classes that were in no stylesheet | `784ca7a` | **live** |
| 11 | Admissions past-paper tracker — 80 official papers, 52 auto-marked from the official keys | `784ca7a` | **live** |
| 11 | TMUA papers and keys — 70 of 80 tracked papers now mark themselves | `7f1e3e9` | **live** |
| 12 | TMUA Pass — £3.99 for 30 days | `7d883b1` | **removed** 2026-09-18, see below |
| 13 | Mock B — five papers, 121 questions, £1 each | `5792feb` | **live** |
| 13 | W1 — Mock A made free, as the National Mock lead magnet | `88c3d4f` | **live** |
| 13 | W2 — the National Mock: event row, `/nm`, `/national-mock`, first-touch attribution, the event lock | `6aa1962` | **live** |
| 13 | W4 — cohort ranking, percentile suppression, the release script | `02fa6af` | **built, never run on real data** |
| 13 | `/practice-papers` — the one public, indexable page; nm1 re-dated to Sat 10 Oct | — | **live** |
| 14 | Telos Interview — AI mock Oxbridge interviews at `/interview`, own layout, three one-off passes | `fbbae02` `728192d` | **live** since 2026-10-27 (`95744e3`). 7-day and season passes on sale since 2026-11-30; the £59 pass waits for `INTERVIEW_BOOKING_URL` |
| 15 | Telos 2.0 redesign, step 1 — "marked script" tokens: warm charcoal `--bg #0F0F11`, gold `#E8C352`, paper tokens, radii 6/8/14/20, Schibsted Grotesk + JetBrains Mono + Caveat | `679c6a2` | **live** 2026-11-30 |
| 15 | Redesign step 2 — nav: Today · Papers · Insights (heatmap + stats) · Practice, plus "Exam mode" and "Account" groups; phone bar has a gold "Mark a paper" button in the middle; the menu sheet opens from a phone top bar | see git log | **live** 2026-11-30 |
| 15 | Redesign step 3 — dashboard becomes **Today**: "Tonight's three" on an ivory paper card (Pro picks; free users get weak topics + an unlock row), 7-day tick strip vs 4 papers/week, grade-ruler cards per subject, "where marks are going", Interview teaser. 1.5 min/mark estimate | `d53edcb` | **live** 2026-11-30 |
| 15 | Redesign step 4 — landing to the `Main` artboard (`lx-` classes; `lp-hero` kept for the test) | `64ff128` | **live** 2026-11-30 |
| 15 | Redesign step 5 — Interview home "Think out loud." (`iv2-` classes scoped to `.page-home`); £59 pass hidden until `INTERVIEW_BOOKING_URL` | `dfb9245` | **live** 2026-11-30 |
| 15 | Redesign step 6 — sweep: marked rows (gold drawn tick = full marks, rust Caveat score = partial) on paper entry, the entry flow's dots, exam results and admissions review — `markHTML()` in telos.js and `icons.tick()` are the shared source; matrix cells lose their tinted fills; heatmap + `GRADE_COLOURS` + `pctToGrade` on the 2.0 palette; auth card from 640; 75 dead `lp-` rules removed; bank `.q-row` scoped (it was overriding the entry form's grid) | `36e4aca` | **live** 2026-11-30 |
| 15 | Subject picker search — type-to-filter on onboarding and Subjects; ticked options stay ticked when hidden | `e28024c` | **live** 2026-11-30 |
| 15 | Stripe: `stripe_customer_for()` replaces stale test-mode customer ids at every checkout | `18955bc` | **live** 2026-11-30 |
| 15 | Logo → landing: `/home` route (landing for everyone), logo links from app + Interview, "Open Telos" when signed in | `283cfd1` | **live** 2026-11-30 |
| 15 | `/favicon.ico`; Google Fonts non-blocking (preload + media swap) in all eight layouts | `7a69d3b` | **live** 2026-11-30 |
| 15 | Landing critical CSS: generated inline `<style>` for the first screen, full stylesheets async; `test_landing` fails if it is stale | `ff85479` | **live** 2026-11-30 |
| 15 | Interview season banner at the top of the landing page; countdown to `INTERVIEW_SEASON_END`, hidden after; link tagged `?r=landing_banner` | `2251d11` | **live** 2026-11-30 |
| 15 | Evening UX round: subject picker readability, scratchpad glass question panel, "Practice" Pro gate, 7-day trial on onboarding + landing, banner purple/pink "LIMITED TIME" | `bed123b` | **live** 2026-11-30 |
| 15 | Banner option (c): "first interview free, then Pro free for 7 days"; TikTok eyebrow question mark removed; flaky room test fixed (compare autoescaped text) | `27f1a83` | **live** 2026-11-30 |
| 16 | **Peak Advice** — monthly Pro PDF volumes (Dark + Light) released by date with no scheduler: `publish_at` checked at request time. PDFs as BYTEA in `peak_advice_volumes` (migration 052); library `/peak-advice`, viewer, file route (404 before release), admin queue `/admin/peak-advice`, NEW pill, Today card 1st–7th. Source kit in `tools/peak-advice/` stays **out of git** (public repo); publish with `railway run flask --app app peak-advice sync`. Full guide: `docs/peak-advice.md` | see git log | **live** 2026-12-01 |
| 16 | **Pro Zone for everyone** — "Try one free" landing (General Vol 1, first monthly note, a TMUA challenge question); Peak Advice / Monthly notes / Resources as tabs that drop down under Pro Zone; Today taster card for free accounts; pricing lists updated | `0de462c` | **live** 2026-12-01 |
| 16 | 40 hard Telos Interview problems (difficulty 3), `interview_problems_hard.py` — 80 in all | `b330594` | **live** 2026-12-02 |
| 16 | TMUA Challenging Question Banks 2–5 uploaded via Admin → Manage Mocks (ids 5–8, £1.00); kit git-ignored in `tools/tmua-banks/` | `050cff1` | **live** 2026-12-02 |
| 16 | Question banks free for Pro: download without purchase, no checkout charge, "Included with Pro" on `/mocks` | `15cc8d7` | **live** 2026-12-02 |
| 16 | 10 aeronautical Telos Interview problems, `interview_problems_aero.py` — 90 in all; Aeronautical branch 4 → 14 | `344117b` | **live** 2026-12-04 |
| 17 | December question banks: `mock_papers` sections (migration 053), `/mocks` TMUA/ESAT × Mixed/Topic, `also_esat` shared rows, `POST /admin/mocks/import-one` + `scripts/upload_question_banks.py`; banks 01–05 → mixed, every set £1.99 (migration 054); 59 sets in `tools/question-banks/` (git-ignored) | `2679be2` `3304670` | **live** 2026-12-14; 59 sets uploaded; page redesigned |
| 7, 10 | Percentile, boundary simulator | — | W4 of the launch; the National Mock is the first cohort |
| 8 | Weekly parent report | — | **cut** (2026-08-25) |

---

## The National Mock — the launch event

Running **Friday 2 October 2026, 10:00–22:00 UK**. One free paper, everybody
inside the same window, a percentile afterwards.

**The date has now moved three times: Sun 4 Oct, Fri 2 Oct, and now Sat 10
Oct 2026, 10:00–22:00 UK.** The third move was made on 5 October after the
second event drew nobody, and the reason is in the brief's own calendar: the
**October TMUA/ESAT sitting is Mon 12 – Fri 16 Oct**, so Saturday the 10th is
the last weekend on which a mock is worth anything to the October cohort.
Results Sun 11 Oct 08:00 — the day before the real test, which leaves one day
to act on the topic breakdown. Moved with `scripts/nm_set_window.py`, no
deploy.

**The original reasoning, which still holds.** The brief set Sunday 4
October. The owner moved it to Friday 2 October on 29 September, with the cost
stated and accepted: no announce runway, no Saturday reminder, no beta sitters,
and most of a school-day cohort in lessons for the first seven of the twelve
hours. The consequence to watch is `min_cohort` — 20 opted-in sitters per
paper, below which that paper publishes no percentile at all. There were 16
accounts in total the night before.

Because it moved twice, **nothing about the window is hardcoded anywhere.** It
lives in one row, `mock_events` where `slug = 'nm1'`, and three things read it:
the public countdown, the event lock in `exam._access`, and the results script.
To change the event on the day, `UPDATE` that row — no deploy, and all three
follow at once. A hardcoded datetime would let the lock and the countdown
disagree, and the lock would win silently.

| Thing | Where |
| --- | --- |
| The event row | `mock_events` (`nm1`), + `mock_event_entries` |
| State machine, pure | `nationalmock.py` — `state`, `countdown`, `show_count`, `percentiles_ok` |
| The public page | `/national-mock`, `templates/national_mock.html` |
| The short link | `/nm` → 302, query string preserved verbatim |
| Attribution | `users.signup_source`, `referred_by`, `referral_code`; session key `first_touch` |
| The lock | `exam._event_lock` + `exam.NM_LOCK_BEFORE_WINDOW` |
| Results due | `mock_events.results_due_at` — Sat 3 Oct 08:00 BST |
| Ranking, pure | `nationalmock.cohort_ranks`, `median`, `above_median` |
| The release | `scripts/national_mock_release.py` — **dry run by default** |
| Result rows | `mock_event_results`, `mock_event_paper_stats` |
| Shown to the student | `exam._event_result` → `results.json` → `exam_results.js` |

### The first event drew nobody. Read this before planning the second.

**The window opened at 10:00 on Friday 2 October and closed at 22:00. Zero
registrations, zero attempts, zero visitors.** The only traffic in the whole
twelve hours was the verification hits from the build, at 01:06 and 01:10 UTC.
User count before: 16. After: 16.

The product worked. `/national-mock` served correctly in all three states, the
countdown was accurate to the second, `/nm?r=tt` carried its source, the papers
locked and unlocked on schedule, and the page never showed a price. **Nothing
failed except distribution.** The videos were written (`Telos-Launch/
tiktok_scripts.md`, six scripts with per-video link suffixes) and never posted.

This is the cost of the date move landing in full. It was flagged when the date
moved — no announce runway, no reminder, no beta sitters — and the flag was
right. Shipping the machinery the night before an event does not create an
audience for it; a launch is a distribution problem wearing an engineering
costume, and the engineering half was never the bottleneck.

**What this means for W4.** The release script ran clean against production and
had nothing to rank, which proves only that it does not crash on an empty
table. Every claim about the ranking is backed by
`tests/test_national_mock_release.py` instead, which builds a 24-person cohort
with deliberate ties, two opt-outs, an empty attempt and a re-sit. 37
assertions. **Do not treat W4 as proven in production until a real cohort has
been through it.**

**Do not publish an empty release.** Running `--publish` on nm1 would stamp
`results_released_at` over nothing, and the event page would then tell nobody
their results are ready. nm1 is better left unreleased and re-dated, or retired
in favour of a second event row with a real runway.

**Settled decisions made during the launch build:**

- **Mock A is free** (migration 047). It is the lead magnet; Mock B and later
  stay at £1. Pro still includes everything, because a plan change must never
  take something away from a subscriber.
- **National Mock percentiles are free to everyone who sat the paper.** Not a
  Pro feature. Charging for the number the event exists to produce would make
  the event an advert for itself.
- **Both opt-ins start unticked** — cohort comparison and marketing email, as
  separate choices. Most sitters are 16–18, and under the ICO Children's Code
  these are choices, not defaults. No leaderboard, and no name, username or
  email is ever shown to another user.
- **Below `min_cohort`, no percentile at all** rather than one worked out from
  a handful of scores. The mark, the scaled band and the topics still stand.
- **The lock is checked before Pro and before ownership.** A Pro subscriber
  sitting the event paper early is still sitting it early; the fairness of a
  shared cohort has no paid tier. Admins are exempt so the papers can be
  checked before the window.
- **A locked paper returns 403 `event_locked`, never 402.** A 402 makes the
  client raise a buy prompt, and a buy prompt for a free paper on the morning
  of a free event is the worst thing this flow could say.
- **The FIRST completed sitting counts, not the best.** Papers are locked until
  the window, so everyone's first attempt is a genuine cold sitting, and that
  is the only thing the cohort claim rests on. Best-of would quietly rank the
  people who sat it twice above the people who sat it once. An attempt with no
  answers recorded is skipped in favour of the next one, so an accidental
  open-and-submit does not become somebody's result — a real zero is kept.
- **Ranked on raw marks, not the scaled band.** Same paper, so raw is directly
  comparable and much finer; the 1–9 scale would tie most of the cohort.
- **Ties genuinely tie.** No secondary sort on time taken or submission order.
  Two people on 14/20 did equally well, and a separator invented to break that
  would be inventing a result.
- **Percentile is the share who scored strictly lower, as a whole number.**
  Said as "higher than N% of the cohort" — "Nth percentile" gets read as a
  grade by about half the people who see it. Whole numbers because 87.3 in a
  cohort of twenty-three is three digits of precision over four points.
- **Results are stored, never computed on read.** The anchors are editable, so
  a live query would let a position drift after it had been told to someone.
- **The share card only offers above-median results** (`above_median`). The
  student's own results page always shows the true figure; this governs what
  gets a one-tap share button, not what they are told.

---

## Publicising it — the actual bottleneck

Three days after the failed event the database still said 16 users and **every
single `landed` row came from the test suites**. Not one external visitor has
ever reached the site. That is the whole problem, and it is not an engineering
one.

What was built on 5 October to make it addressable:

- **`/practice-papers`** — the one public, indexable page. Everything worth
  ranking for (the 80 papers, the tracker, Exam Mode) is behind
  `@login_required`, which is correct and also made Telos invisible to anyone
  searching "free TMUA practice papers". This page is the index for that
  content without un-gating any of it. **The PDFs stay gated** — see
  `exam.admissions_pdf`: they are third-party materials and a public URL is an
  indexed URL. A test in `test_landing.py` asserts no PDF is ever linked from
  it.
- **`scripts/nm_set_window.py`** — move an event's window from the command
  line, UK local in, UTC stored, read back in both zones. The hour is the easy
  thing to get wrong and the window has moved three times.
- **`scripts/nm_status.py` now reports visits before registrations.** After the
  first event every figure below registrations was zero and only the visit
  count explained why: nothing had been posted. A dashboard that opens on
  "registrations: 0" invites you to go and fix the signup flow instead.
- **`Telos-Launch/community_posts.md`** and **`schools/email_template.md`** —
  drafts for r/6thForm, r/UniUK, The Student Room, Discord and schools, each
  with its own `?r=` code so two days of data name the channel that works.

**The order that matters, and it is not the W-numbers.** W3 (share card), W5
(referral) and W6 (campaign mail) are all amplification for an audience that
does not exist. One post to r/6thForm, which takes twenty minutes, is worth
more than all three. The event is a retention tool being used as an acquisition
tool, which is why it drew nobody — it works on people who already follow you.

**Schools is the highest-leverage channel and the slowest.** One head of maths
forwarding the email puts 20–30 candidates on the site at once, which is more
than the entire current user base and enough to clear `min_cohort` on one
paper. It runs on school timescales, so it is aimed at the January sitting
(4–8 Jan 2027), not at Saturday.

---

## Open items

**From 2026-12-14 (question banks, live):**

1. Owner: download one set as a Pro account on the live site. That is the one
   check not yet done: access was verified against live data (free → Buy
   £1.99, Pro → download, signed out → sign-in), but reading the volume needs
   an SSH key on the Railway account, which was not set up. The upload
   reported all 59 as added, and it reports that only after saving the file.
2. `test_interview` fails since about 2026-12-07, and the cause is the date, not
   the code: it buys two 7-day passes (expiry now+14d) and then expects the
   live pass, which ends at `INTERVIEW_SEASON_END` (2026-12-20), to be the
   active one. Once now+14d passes the season end, that is false. The test
   needs a fixed clock or a later season end.

**From 2026-12-01/02:**

1. **Publish the December monthly note** (Admin → Manage Content). The first
   note ever published is the free one in Pro Zone.
2. **Build and sync Peak Advice Vol 2 before 1 Jan** (move the `.md`s from
   `tools/peak-advice/content/_queue/` to `content/`, build, sync). Without
   PDFs they just stay "coming soon".
3. Write more chemical engineering problems: that branch has only 6.
   (Aeronautical went from 4 to 14 on 2026-12-04.)
4. Optional: a level picker in Telos Interview so students can choose the 40
   new stretch problems (`?level=3` already works server-side).
5. Bank 1 has no description while Banks 2–5 do; add one in Admin → Manage
   Mocks if wanted. Decide whether to offer the `-light` print editions.
6. A £1 real-card purchase of a bank from a free account would confirm the
   free-account buy → download path end to end (Pro downloads verified).

**Peak Advice** (live 2026-12-01; `docs/peak-advice.md`): the six Vol 1s are
live. **Pro Zone** (`pro_zone.py`) now opens for every account: its landing
page "Try one free" gives free users General Vol 1, the **first monthly note
ever published** (publish the December one first) and the hardest question
from a free TMUA paper; Peak Advice, Monthly notes and Resources are its three
tabs, dropping down under Pro Zone in the sidebar. Vol 2 (1 Jan) and Vol 3 (1 Feb) are metadata-only "coming soon" rows
until their finished `.md` moves from `tools/peak-advice/content/_queue/` to
`content/`, is built, and is synced. **A volume with no PDFs at its date stays
"coming soon"**, so the January build and sync must happen before 1 Jan.
`tools/peak-advice/` must never be committed; it is in `.gitignore`.

**Telos Interview launch** (live since 2026-10-27; on sale since 2026-11-30):

1. ~~Anthropic API key with a spend limit~~ — key set; confirm the monthly
   limit in the Anthropic Console.
2. ~~Stripe product + three one-off prices~~ — **done** 2026-11-30
   (`prod_ViviVHtgycBN5q`). `FOUNDER` promo code: **owner chose none**. Note a
   100%-off code would grant nothing (see Gotchas).
3. ~~Railway `STRIPE_PRICE_INTERVIEW_WEEK/_SEASON/_LIVE`~~ — **done**, and
   `check_stripe.py` READY. `INTERVIEW_BOOKING_URL` still unset, so the £59
   pass is hidden everywhere — set it to sell the live mock.
4. ~~Migration 051~~ — done 2026-10-26.
5. ~~Merge to main~~ — done. **Still open:** one real interview on a phone,
   including the microphone (only tested in desktop Chrome).
6. **Open — the one untested payment step:** from a second account, buy the
   7-day pass with a real card, confirm Interview unlocks, refund in Stripe,
   revoke on `/interview/admin`. Everything up to the card is verified, and
   the same webhook + verify-then-grant pattern has processed 6 real one-off
   and subscription payments, but no Interview pass has been bought yet.
7. **Content:** 40 problems (10 per subject). The owner is writing more.

**After the evening round:** check on a phone that the scratchpad's glass
question panel drags and collapses smoothly with a finger (and an Apple
Pencil if available) and that the onboarding trial button lands on the
plans. `onboarding_trial_clicked` and `?r=landing_banner` /
`?from=landing_banner` are the events to watch for whether the push works.

**Telos 2.0 redesign — "done means":** all suites pass ✓; landing / Today /
Interview home built to the artboards ✓; Lighthouse accessibility ≥ 95 on
landing ✓ (100); TELOS_STATE updated ✓. **Open: the owner's phone check**
(close and reopen the installed app first so the service worker drops the
old CSS).

**Needs a human (I can't do these):**

1. ~~**Time an 8-question paper one-handed.**~~ **Done** — the owner confirmed the phone flow works (2026-09-08). The airplane-mode retry banner has still not been seen on a real device, which is the part of this that remains unverified.
2. **Re-test the cold open after the 800ms change.** Confirmed working at
   2500ms on 2026-08-27 — black screen, then the app at 2.5s. The timeout is
   now 800ms, so the same test should show the app in under a second.
3. **Monthly checkout at £4.99.** The yearly path is proven end to end with a
   real card (`TELOS_ARCHIVE.md`, "Payments, proven live") — charge, webhook,
   Pro granted, cancel, access
   removed. Monthly is the same code with a different price id, so this is a
   low-risk confirmation rather than an unknown. It needs a SECOND account: the
   founder account is grandfathered Pro and is offered "Manage billing", never
   a purchase button. If Pro never arrives, look at the webhook rather than the
   payment — entitlements are webhook-only by design, so a missing webhook is
   indistinguishable from a failed payment inside the app.
4. **Phase 2.5 device checks** — Lighthouse PWA audit on telosapp.co.uk;
   install to home screen on a real iPhone and a real iPad and confirm it
   opens without browser chrome, correct icon/splash; confirm an
   already-installed copy picks up a new deploy within one refresh
   (the "Update available" toast).
5. **Phase 4 on a real phone.** The Today panel was measured at 390px in an
   iframe (no horizontal overflow, 76px question rows, the due row exactly at
   the 44px floor) but never opened on actual hardware. Also worth confirming
   the picks feel right against your own logged papers rather than seeded ones.
6. **Decide whether spaced repetition goes back on the pricing page.**
   `/revise` is `@requires_pro`, per the spec, but the feature was removed from
   `PRICING_FEATURES["pro"]` on 2026-08-26 while it was still vapourware. It is
   real now, so it is currently a Pro feature that is not being sold. Adding it
   back is one line, with no `coming_soon` flag.
7. **2.5e, web push** — deliberately not built yet. Needs VAPID keys and a
   `push_subscriptions` table; the addendum says ship the rest of 2.5 first,
   which is what happened.
8. **The UI overhaul on real hardware.** Every screen was reviewed in the
   browser (and at 390px in a same-origin iframe, per the auditing gotcha
   below), but none of it has been opened on an actual phone or tablet. Worth
   a pass over the dashboard, the phone mark-entry flow and the three admin
   screens, since those were the last built and got the least eyes.

9. **Have a solicitor read `/terms` and `/privacy`.** They are careful and
   specific — written from the real schema, with the statutory 14-day right
   preserved and non-excludable liability left alone — but they were not
   written by a lawyer. Worth an hour of one's time now that live money is
   moving through a trial that converts by itself.
10. **There is no way to email all subscribers.** Section 7 of the terms
   promises 30 days' notice by email before a price change, and section 14
   promises the same for material changes to the terms. `mailer.py` sends one
   message at a time and nothing iterates the user table. That promise cannot
   currently be kept — build the path before the first repricing, not during.
11. **Buy one Exam Mode paper with a real card.** Still outstanding, and
   narrower than it was: on 2026-09-18 the owner bought the £1 question bank
   with a real card and it worked end to end — live charge, `purchases` row,
   download unlocked (user 1295, `cs_live_a1Dghs…`). That proves the
   **marketplace** path. `exam_purchases` is still empty, so the Exam Mode
   £1 checkout has taken no money yet. Same shape, different route and
   different table; the £1 checkout mirrors the mock-paper flow that IS now
   proven live, but that path has never taken a payment itself. It needs a SECOND account — the founder account is
   grandfathered Pro and is never offered a purchase. Confirm the charge reads
   £1, that the paper unlocks, and that a refund does not silently leave it
   unlocked.
12. **Write more Exam Mode papers.** Only Mock A exists — five papers. Sitting
   one is a good experience; a student who buys all five has run out, and the
   £1-a-paper model only works if there is a next paper to buy.
13. **Topics in the Mock A papers are too fine-grained.** Every question
   carries a unique topic, so the results screen's "By topic" section is twenty
   rows of 1/1 — the same information as the question list below it, in a
   different shape. Six to eight topics per paper would make that section say
   something. A content change, not a code one.
14. **Film the demo account.** `scripts/seed_demo_account.py` builds it. Re-run
   it on the morning of filming: the dates are relative to today, so "this
   week" stops meaning this week as it ages.
15. **Facebook's cache, only if it matters.** LinkedIn was re-scraped on
   2026-08-30 and shows the new card. The Facebook Sharing Debugger needs a
   Facebook login, so it was skipped — and it is probably a no-op, because
   Facebook only caches a URL that has actually been shared into a Meta
   property, and the `og:image` did not exist before that day.

**Needs the owner, for the admissions tracker (2026-09-16):**

16. ~~**Upload the 16 official question papers.**~~ **Done 2026-09-16** — all
   16 ENGAA and NSAA papers are on the volume and verified serving as real
   PDFs to a logged-in student, sizes matching the sources. The 9 TMUA rows
   still read "use your own copy"; see item 18. The original note follows,
   because the mechanism still matters for the TMUA papers when they arrive.

   **Upload the official question papers.** They are on this machine at
   `scripts/admissions/documents/` (gitignored, 17MB) and nowhere else —
   production has none of them, so every paper row currently reads "use your
   own copy" rather than offering a download. `scripts/upload_admissions_papers.py`
   pushes them through the admin route. It prompts for the admin email and
   password at the terminal — not echoed, never in the shell history — so run
   it from your own shell. It cannot be run for you and should not be: an
   agent session has no terminal to prompt at, and the one thing that must not
   happen to that password is ending up in a transcript. Check the result at
   `/admin/admissions/papers`.
17. **Decide whether hosting those PDFs is a risk worth taking.** They are
   Cambridge Assessment copyright, and serving them from telosapp.co.uk to
   paying subscribers is a different act from linking to the pages that publish
   them. The owner chose to host on 2026-09-16 having been told this. The
   tracker works either way — a paper with no PDF on the volume simply says so
   — so this can be reversed by deleting the files, without touching code.
18. **TMUA has no answer keys.** `extract_keys.py` was only ever run over the
   ENGAA and NSAA papers, so TMUA's 18 papers are self-marked: the student taps
   right or wrong. The official TMUA papers and keys are published, so this is
   a matter of downloading them and running the same extractor, not of writing
   anything new.

**Noesis lives in its own repository now.** A `noesis/` package — a TikTok
content CLI for @vini_noesis — was built in this working tree on 2026-09-10
and moved out on 2026-09-11 to **github.com/vineigenphase/Noesis** (private,
`C:\Users\User\Noesis`). Nothing of it remains here: no directory, no branch,
and `README.md`, `.gitignore` and `.env.example` are back to their committed
state. `test_readme` passes, and so does the full suite.

It reads `exam_questions` over a **read-only** connection and nothing else, so
it is a consumer of this database, not a part of this application. Two things
follow. Renaming or reshaping `exam_questions` breaks content generation over
there silently — there is no test in this repo that would notice. And the
reason it could not stay is worth remembering before anything else is added
here: `test_readme.py` asserts an exact tracked-file count and a line total, so
every file added moves a number, and `requirements.txt` is pinned at exactly
seven dependencies.

**Settled — don't re-litigate.** Each line below is a decision that has
already been argued out. The reasoning, and what it cost to find out, is in
**`TELOS_ARCHIVE.md`** — read it before reopening any of these.

*Telos Interview (2026-10-26)*

- Telos Interview is a sibling product, not a tab.
- Pro does not include Telos Interview.
- Passes reuse `access_passes`, scope `INTERVIEW` / `INTERVIEW_LIVE`.
- Revoking a pass is the one exception to 045's never-shorten rule.
- Interview prices live only in `interview.PASSES`.
- One free interview per account, and starting one needs an account.
- Gunicorn runs threaded workers now.
- The admin screen is `/interview/admin`, not `/admin/interview`.

*The last session — trial, licence, legal pages, presentation (2026-08-28..30)*

- The 7-day free trial shipped 2026-08-28.
- The repository was made presentable 2026-08-29.
- Two layout changes shipped alongside the trial.
- Revision mentoring was added to the tutoring section 2026-08-30.
- Repo metadata was set 2026-08-30.

*Phases 4, 9, the UI overhaul, and the Neon wake-up*

- Phase 4 shipped 2026-08-23.
- UI overhaul shipped 2026-08-24.
- Phase 9 shipped 2026-08-25.
- The spec's "streak" card has no data behind it.
- A free account cannot make the grade card.
- The page loader is deliberately shy, and deliberately inert until needed.
- The Neon wake-up 500 is fixed.

*Grade boundaries, and the subject catalogue*

- Grade boundaries were substantially wrong, and are now sourced from the
  boards' own PDFs.
- Don't hand-type boundary data.
- `tests/test_boundaries.py` guards the class of fault, not the instance.
- Pearson's 2019 file uses two layouts.
- Six Further Maths papers have boundaries but cannot be logged.
- The subject catalogue now covers 21 qualifications across five boards.
- Coursework and speaking components count toward the grade, and were missing.
- AS-levels are a separate qualification, not half an A-level.
- A catalogue key is a storage identity, not a label.
- Three things about the data that could not have been guessed.
- AS rows carry six numbers, A-level rows carry seven.
- Gaps, stated rather than papered over.
- The subject picker nests subject -> level -> board.
- SQA is the one board whose boundaries Telos derives rather than reads.
- An SQA course is graded A-D, so the ladder needed a bottom as well as a top.
- Only 2024 and 2025 are stored, for both SQA levels.
- Two things that would have shipped wrong without a second source.
- SQA component order is SQA's, not a student's.
- Higher English is the first subject with no sibling at any other level.
- Coverage target is 2019 + 2022-2025, and 2020/2021 will never exist.
- Three more document quirks, all found by refusing to guess.
- The component-marks reader handles four spreadsheet layouts.
- A migration's DELETE must never be wider than its INSERT.
- Indentation inside a dict literal is not load-bearing, and that is a trap.

*The landing page, pricing, and the subscription screen*

- The landing page and pricing were reworked.
- The eyebrow read "A-level past papers" while the catalogue carried four
  levels.
- `TUTORING_EMAIL` drives the tutoring section's "book a free call" mailto.
- Stripe now matches the pricing table.
- `/subscription` shows three cards, not two with a radio inside one.
- Every suite that creates a throwaway user uses `tests/_fixtures.py`.

*Perceived speed, and the query count*

- Perceived speed: what was actually wrong.
- The checkout check now has a 15-second grace, and a retry that makes the
  grace safe.
- The grace on its own would have been a downgrade.
- Then the query count came down too — 24 statements to render a dashboard,
  now capped at 22 by a test.
- The memo is per-request and the invalidation is the load-bearing part.

*Phase 0.6 mark entry, and Phase 6 spaced repetition*

- Phase 0.6's one-handed target was marginal, and the reason was measurable.
- The mark allocation now carries to the next question.
- "Saved" must be reachable from exactly one place.
- Phase 6 shipped 2026-08-27.

*Admissions tests and Exam Mode (2026-09-04..10)*

- TMUA, ESAT, ENGAA and NSAA are tracked but NOT graded.
- ENGAA and NSAA structures were read from the papers, and the secondary sources were wrong.
- The 16 official answer keys are extracted and verified, never hand-typed.
- The 1-9 scale is norm-referenced and has been re-anchored four times.
- Exam Mode is server-authoritative about time, and reads one clock.
- Nothing in a live attempt's page may carry an answer.
- Papers are bought individually at £1; Pro includes every paper.
- Admissions tracking lives on its own tab, and each picker carries the other's selection.
- The `telos` demo account is seeded by script, deterministically.

*The Exam Mode pages, and the admissions tracker (2026-09-16)*

- **Four Phase 11 templates were never styled, and nobody noticed for twelve
  days.** `exam_index.html`, `admissions.html` and the two admin screens used
  `.hint`, `.pill`, `.table`, `.empty` and `.mk-row-sub` — five class names that
  appear in no stylesheet in this repository. The pages rendered as bare HTML
  tables inside correctly styled cards, which is why they looked half-finished
  rather than broken. `.hint` and `.pill` were worth having and are now defined;
  the other three were renamed to the vocabulary that already existed
  (`.data-table`, `.empty-inline`). `.mk-row-sub` is defined in `landing.css`,
  which app pages do not load — the class existed, just not there.
- **The paper list is rows, not a table.** Seven columns at 390px was a sideways
  scroll through the one screen that has something to sell.
- **An admissions paper is an ordinary `papers` row.** One `question_marks` row
  per question at one mark each, 0 or 1, plus the letter chosen in the new
  `answer_given` column. Not a table of its own, because the heatmap, the
  prescription engine and the revision queue all read those two tables and a
  parallel store would have made admissions papers invisible to every one of
  them.
- **Marking is comparing two lists of letters.** Every one of these tests is
  multiple choice at one mark a question with no negative marking, so the
  generic mark-entry screen — "how many marks out of 6?" — was twenty needless
  taps on a question whose only answers are 0 and 1.
- **The keypad's letters come from the key, not from A-E.** ENGAA Part A runs to
  H. Offering five options on a paper with eight would put three correct answers
  out of reach, and it would look like the student being wrong.
- **Re-entering a paper replaces it.** A student fixing a mistyped answer means
  to correct the sitting, not to claim they sat it twice.

*The pass that lasted a day (2026-09-18)*

- **The £3.99 TMUA pass was built, shipped and removed, and the reason is worth
  keeping.** It sold thirty days of "everything TMUA" — the two Telos mocks and
  the eighteen official past papers. UAT-UK publishes those eighteen free, so
  most of what the pass gated was a toll on a document a student can download
  in one click, and the first question anyone would ask is the one that ends
  the sale. The owner asked for it removed the day after it went live.
- **What is sold now is only what Telos made:** the five Exam Mode papers at £1
  each, and the question bank at £1. The official papers, their keys, the
  marking and the topic analysis are free to any signed-in student.
- **The mechanism is gone, not disabled.** `PASSES`, `pass_state`, `grant_pass`,
  the two routes, the webhook branch and `test_access_passes.py` were removed.
  Migration 045 and the `access_passes` table are left in place, empty and
  unused — a table with no rows costs nothing and dropping it would be the one
  irreversible part of undoing a feature that took a day to decide against.
- **Worked solutions live on TikTok**, and the pointer to @vini_noesis now sits
  on the admissions paper list, the marked-paper screen and the Mock Papers
  page rather than in a footer.
- **Mock Papers lists the Exam Mode papers too**, so "the mock papers" means
  all of them. It links rather than checks out: buying and sitting stay in Exam
  Mode, so there is one purchase path per paper rather than two.

*One-off purchases are webhook-written now (2026-09-18)*

- **A charge could land without the paper unlocking, and nothing anywhere would
  say so.** Both the £1 Exam Mode papers and the marketplace question banks
  recorded the sale only in the route Stripe redirects back to. That route
  verifies properly — it asks Stripe rather than trusting the redirect — but it
  only runs if the student returns. Close the tab on Stripe's confirmation
  screen, lose signal, tap home: charged, and nothing unlocked. From inside the
  app that is indistinguishable from never having paid.
- **Both paths write now**, through `app._grant_one_time_purchase`, dispatching
  on the session metadata (`exam_paper_id` or `mock_paper_id`). The UNIQUE
  constraint on each table makes whichever lands second a no-op. The
  subscription path never had this hole because it was webhook-written from the
  start; the one-off purchases now match it.
- **`tests/test_one_time_grants.py` posts real signed events** at the live
  route, signing with `STRIPE_WEBHOOK_SECRET` the way Stripe's own CLI does, so
  it tests the wiring rather than the helper. It skips cleanly where no secret
  is configured.
- **A Stripe event payload needs `"object": "event"` at the top level.** stripe
  15.x reads it to tell a v1 event from a v2 one and raises before looking at
  anything else, which the route turns into a 400 that looks exactly like a bad
  signature. Cost twenty minutes of suspecting the HMAC, which was correct all
  along.

*Payments, proven live*

- The live payment lifecycle is proven with a real card.
- Refunding a charge does not cancel the subscription.
- Stripe is live.
- Known good, don't "fix" — the dead parent-report columns, and the rest.

## Running it

```bash
# Local dev server, with production env injected (no .env file on this machine)
cd C:\Users\User\Telos
railway run .venv\Scripts\python.exe app.py        # http://127.0.0.1:5000

# CANONICAL_HOST must be EMPTY locally or you get a redirect loop over http.
# STORAGE_DIR should point at .\storage, not /data.

# All test suites (talks to the real Neon DB; cleans up after itself)
railway run .venv\Scripts\python.exe tests\run_all.py

# Migrations — numbered, idempotent, safe to re-run
railway run .venv\Scripts\python.exe migrations\run_migrations.py

# What boundary data is missing, per qualification, for 2019 and 2022-2025
railway run .venv\Scripts\python.exe scripts\boundaries\audit.py

# After editing telos.css or landing.css: regenerate the landing page's inline critical CSS
railway run .venv\Scripts\python.exe scripts\build_critical_css.py

# Does Stripe agree with the pricing page? Read-only; non-zero if not
railway run .venv\Scripts\python.exe scripts\check_stripe.py

# The whole codebase as one annotated file (gitignored output, ~1.6MB)
.venv\Scripts\python.exe scripts\build_source_dump.py

# The social preview card — GitHub's repo image and the landing og:image
.venv\Scripts\python.exe scripts\build_social_preview.py
```

**22 suites as of 2026-08-30.** `test_legal.py` and `test_readme.py` are the
two newest and neither tests behaviour: the first checks the legal documents
agree with the code about money, the second recounts every figure the README
states as fact.

**Run `scripts/check_stripe.py` after any change to a Stripe variable.** It
reads the expected amounts from the app's own `PRICING` table, so it asks
"does Stripe agree with the page" rather than comparing against a second
copy that can drift. Every fault it looks for produces no error until a
customer hits it: a price pointing at the wrong amount (the page advertised
£39.99 against a £29 Stripe price for a while and nothing noticed), monthly
and yearly swapped — both are valid IDs, so the app cannot tell — the two
prices on different products so the portal cannot switch plans, a missing
webhook event, and the customer portal left unactivated, which is fine in
test and 500s in live.

**`scripts/boundaries/` holds every loader that produced a boundary row**,
with its own README covering the method, each board's document URLs, and the
layout quirks that cost real time to find. The documents are gitignored
(~60MB); set `TELOS_BOUNDARY_DOCS` or drop them in
`scripts/boundaries/documents/`. `pypdf`, `cryptography` and `openpyxl` are
installed only while running a loader and are deliberately not in
`requirements.txt` — the app never parses a PDF. Read that README before
adding a board: the "don't hand-type boundary data" rule — indexed above,
reasoned out in `TELOS_ARCHIVE.md` — is the whole reason it exists.

Local dev runs against the **production** database. Fine while there's one
user; use a Neon branch once there are real students.

---

## Gotchas that cost real debugging time

- **Changed `telos.css` or `landing.css`? Rebuild the landing critical CSS.**
  The landing page paints its first screen from an inline copy generated by
  `scripts/build_critical_css.py` (`static/css/landing-critical.css`);
  `test_landing` fails with "rebuild it" until you run that script. A new
  class in the nav or hero must also be added to `CRITICAL_CLASSES` there,
  or it paints unstyled for a moment.
- **A `100%`-off promo code would grant nothing.** Both pass-grant paths
  require `payment_status == "paid"`; a free checkout is
  `"no_payment_required"`. Fine while there are no such codes.

- **`rowcount` after an INSERT means nothing through `db.py`.** The wrapper
  appends `RETURNING id` to every INSERT for `lastrowid`, inside a savepoint,
  and then runs `RELEASE SAVEPOINT` — so `cursor.rowcount` reports the
  RELEASE. `INSERT ... ON CONFLICT DO NOTHING` therefore looked as if it never
  wrote. Use `lastrowid is not None` to ask whether an INSERT wrote a row.
  UPDATE and DELETE are untouched and their `rowcount` is real. Found when
  `interview.grant_pass` reported failure on every successful grant.

- **A test suite had been re-pricing a real paper in production.**
  `tests/test_exam_attempts.py` picked "the first published TMUA paper" to test
  entitlement gating on, then wrote `price_pence` onto it — and the LAST price
  it wrote was 100. The first TMUA paper by id is `TMUA-P1-A`, which migration
  047 had made free the day before as the National Mock lead magnet. So one run
  of `tests/run_all.py` silently put the launch paper back on sale, and it was
  found at 100 pence eight hours before the event, by a different suite failing
  to start a paper it had been told was free. The suite now builds its own
  `TEST-LIFECYCLE` paper every time. **The general rule: a suite that mutates a
  real content row to test a gate will eventually mutate the wrong one.** The
  tests run against the production database, so a fixture is not a convenience
  here, it is the safety boundary.
- **The safe-area rules have to stay last in `telos.css`.** The standalone
  block and the width blocks both style `.page-header` from inside a media
  query, so specificity is identical and only source order separates them —
  and the width blocks set `padding` as a SHORTHAND, which resets padding-top
  and throws the inset away. Written above them, the fix worked in phone
  portrait and did nothing on an installed iPad or a phone in landscape. The
  `.sidebar` rule was inert at every width. Four checks in `test_mobile_first`
  guard this; each was verified to fail when its bug is put back.
- **The PWA serves CSS from the service-worker cache**, so a browser reload can
  keep showing old styles after a deploy. `CACHE_VERSION` is the git commit and
  `activate` drops old caches, so it corrects itself — but when verifying a CSS
  change by hand, fetch with `cache: 'no-store'` or you will audit the old file
  and conclude the deploy failed.
- **A JavaScript syntax error takes down the WHOLE file, and page-source tests
  cannot see it.** One unescaped quote killed the entire exam player: no Start
  button, no timer, no options. The markup was right, the routes returned the
  right data, and every test passed, because the tests read page source. Found
  by opening it in a browser. `test_mobile_first` now runs `node --check` over
  every file in `static/js`, and skips loudly rather than silently where node
  is absent.
- **Postgres's `?` jsonb operator is unreachable through `db.py`.** The shim
  rewrites every `?` into a placeholder, so `options ? answer` fails with a
  parameter-count error. Use `jsonb_exists(col, key)`, which is identical in
  effect.
- **Two clocks are one clock too many.** Exam Mode wrote `ends_at` with
  Postgres NOW() and computed the remaining time in Python — 1.84 seconds apart
  when measured, so every candidate was handed or denied that much exam time.
  Anything comparing against a stored deadline must read both ends from the
  same clock.
- **Text written into a file by a script can reach an API double-encoded.**
  The GitHub repo description went up as `â€”` instead of an em-dash: the
  generating script held the literal and was decoded as cp1252 on the way out.
  Caught only because the value was READ BACK rather than trusting the 200.
  Write non-ASCII as an escape (`—`) from ASCII-only source, and verify
  by reading, not by status code.
- **A relative `og:image` is silently ignored**, not reported. The failure is
  indistinguishable from having no image at all — the link previews blank and
  nothing anywhere says why. `test_landing.py` asserts the URL is absolute.
- **LinkedIn caches on inspection as well as on sharing**, and copies the image
  onto its own CDN. Re-run Post Inspector after changing `og-preview.png` or it
  will keep serving the old copy. X's Card Validator was retired; X re-fetches
  on first share.
- **`StripeObject.get()` raises.** It subclasses `dict` but routes attribute
  access through `__getattr__`, so `obj.get("x")` throws `AttributeError`
  instead of returning a default. Use `app._sget()` for webhook payloads.
- **Resend is behind Cloudflare.** Default `Python-urllib/3.x` User-Agent gets
  a 403 with body `error code: 1010`, which looks exactly like a bad API key.
  `mailer.py` sends an explicit User-Agent.
- **`.main` needs `min-width: 0`.** It's a flex item; without it the paper
  matrix drags the whole page into horizontal scroll (251px at 768px).
- **Touch targets are gated on `(pointer: fine)`, not width.** A 768px iPad is
  still a finger. Don't move those relaxations into a width breakpoint.
- **`login.html` and `register.html` don't extend `base.html`.** They carry
  their own `<head>`, so viewport/canonical/meta changes must be made in three
  places.
- **The webhook route is `/subscription/webhook`**, not `/stripe/webhook` as
  the spec's Phase 5 text assumes.
- **Auditing responsive layout on this machine:** Chrome won't resize below the
  display width. Load the page in a same-origin iframe at the target width
  instead, and strip the `(hover:hover)` media rule before measuring tap
  targets or you measure mouse-sized controls.
- **`railway run tests\run_all.py` used to fail most suites** on any
  machine, because `railway run` injects the real production `CANONICAL_HOST`
  into every subprocess, and the Flask test client's default Host header
  ("localhost") then gets 301'd by the canonical-redirect hook — which
  Werkzeug's test client refuses to follow. Fixed in `run_all.py`: it strips
  `CANONICAL_HOST` from each suite's env except `test_canonical_host.py`,
  which wants the real thing. If a suite is ever run standalone
  (`python tests\test_x.py` directly, not via `run_all.py`) under
  `railway run`, this will resurface.
- **The spec's `bank_questions` is really `question_bank`.** Per-user, filled
  only by that user's own upload-and-tag flow, and its `topics` column is a
  JSON array — `question_marks.topic` is a single string. Phase 4 matches the
  two case- and whitespace-insensitively.
- **Migrations do not run on deploy.** `Procfile` is bare gunicorn and nothing
  in `app.py` calls the runner, so pushing `main` deploys code against whatever
  schema production already has. Run
  `railway run .venv\Scripts\python.exe migrations\run_migrations.py` **before**
  the push, never after — the window between the two is a live 500 for every
  user if the new code reads a column that isn't there yet. Migrations are
  additive and idempotent by convention, so applying one against the old
  running code is always safe.
- **`railway run` needs quoted backslash paths.** `railway run .venv/Scripts/...`
  fails — the command is handed to `cmd.exe`, which won't take a forward-slash
  executable path. Unquoted backslashes get eaten as escapes by the shell.
  Quote both arguments: `railway run ".venv\Scripts\python.exe" "path\to.py"`.
- **`db.Row` subclasses `dict`, so `tuple(row)` gives you the column names,**
  not the values. Index by key. The entry point is `db.get_db()`; there is no
  `get_conn()`.
- **`users.created_at` is TEXT, not a timestamp.** Comparing it with
  `NOW()` fails with "operator does not exist: text > timestamp"; cast it
  (`created_at::timestamptz`). Analytics live in `analytics_events`.
- **Previewing locally, the service worker serves stale CSS.** Its cache name
  comes from `RAILWAY_GIT_COMMIT_SHA`, which is "dev" locally, so it never
  refreshes: unregister it and clear caches in the browser after a CSS edit.
  On production a deploy changes the name, but the first load after a deploy
  can still show the old stylesheet; one reload fixes it.
- **A killed `railway run` can leave its Python child running.** Stopping the
  wrapper left an old preview server holding port 5055 beside the new one;
  check `netstat -ano | findstr :5055` and stop both PIDs.
- **`railway run` does not set `RAILWAY_DEPLOYMENT_ID` / `RAILWAY_REPLICA_ID`.**
  `peak_advice.is_production()` relies on that, so `PEAK_ADVICE_FAKE_NOW` works
  on a laptop and is ignored in the real deployment.
- **PWA icons are generated, not hand-drawn.** `scripts\generate_icons.py`
  builds them from CSS values (the sidebar gradient, the heatmap's
  `pct-0..90` colors) — re-run it after changing either, don't edit the PNGs.

---

## Conventions

- One phase per branch, one commit per phase, sign-off before merging to `main`
  (merging auto-deploys).
- Schema changes only via numbered files in `migrations/`, each idempotent.
- Never hardcode a price in a template — read from `PRICING` in `app.py`.
  The same rule now covers the legal pages and the social card: `/terms` reads
  `PRICING` and `TRIAL_DAYS`, and `build_social_preview.py` counts the
  catalogue at render time.
- **The README states about twenty numbers as fact, and `test_readme.py`
  recounts every one.** Adding a route or a template will fail the build until
  the README is updated — that is deliberate. Two rules keep it honest: a claim
  whose pattern stops matching FAILS rather than silently checking nothing, and
  the check enforces the precision the README claims (plain figures exactly,
  `~`-prefixed ones to the rounding they imply). Both failure modes were
  confirmed by mutation. It also asserts every file in `tests/` is registered in
  `run_all.py` — an unregistered suite never runs and looks like coverage.
- **`LEGAL_UPDATED` changes by hand, in the same commit that changes the terms
  or privacy wording.** Never `today()`.
- **A newly settled decision goes in two places**: one line in the index above,
  and the reasoning in `TELOS_ARCHIVE.md`. Putting the paragraph here is how
  this file grew to a thousand lines the first time; putting only the paragraph
  in the archive is how a decision gets quietly re-litigated, because nobody
  scanning this file ever learns it was decided.
- Postgres `LIKE` is case-sensitive; use `ILIKE` for anything user-facing.
- Don't touch `db.py`, `migrate_to_postgres.py` or `scan_sqliteisms.py` without
  asking.
