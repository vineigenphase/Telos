# CLAUDE.md — Telos

Telos is a Flask past-paper tracker for UK students (telosapp.co.uk) with a twin product,
**Telos Interview** (AI mock Oxbridge interviews, `/interview`). Free = diagnosis,
Pro = prediction + prescription, Interview = one free interview then one-off passes.

**Start every session by reading `TELOS_STATE.md`** (or run `/reload-telos`). It is the
source of truth for infrastructure, env vars, schema, migrations and past decisions.
`TELOS_V2_SPEC.md` / `TELOS_V2_ADDENDUM.md` hold the v2 product spec; `TELOS_ARCHIVE.md` is history.

---

## Machine + commands (Windows, PowerShell)

- Repo lives at `C:\Users\User\Telos` (an old copy may exist at `past_paper_tracker` — ignore it).
  **Always `git pull` on `main` first.**
- Git auth is a repo-scoped PAT in Windows Credential Manager, so `git push` just works.
- **Pushing to `main` deploys to production.** Railway (project `hospitable-illumination`,
  service `web`, EU West) auto-deploys from GitHub `main`. There is no separate "push to Railway".
- Always quote backslash paths with `railway run`:

```powershell
railway run ".venv\Scripts\python.exe" "app.py"                          # dev server http://127.0.0.1:5000
railway run ".venv\Scripts\python.exe" "tests\run_all.py"                # all suites
railway run ".venv\Scripts\python.exe" "migrations\run_migrations.py"    # run BEFORE merging schema changes
railway status                                                            # after merge: should say Online
curl.exe -sS -o NUL -w "%{http_code}" https://telosapp.co.uk/login         # expect 200
```

## Rules

- **Never merge or push to `main` without the owner saying so.** Work on a branch, push it, and
  tell the owner it's ready to check.
- Run `tests\run_all.py` after every step. Change a test only when the behaviour changed on
  purpose, and say so in the commit.
- **Mobile-first CSS:** base styles = 390px phone; add `min-width` queries at 640 / 1024 only.
- Don't touch without being asked: `prediction.py`, `prescription.py`, `db.py`, `migrations/`,
  Stripe code, `interview.PASSES` (prices), anything secret. Env values live in Railway, never in git.
- Cloudflare DNS records stay **DNS-only (grey cloud)**.
- Official admissions PDFs live on the Railway volume. **Never commit them.**
- Update `TELOS_STATE.md` at the end of any session that changes how things work.
- One commit per logical step, written so the owner can read the log as a changelog.

---

## Telos 2.0 redesign — "the marked script" (complete, live 2026-11-30)

All six steps below are merged and live; only the owner's phone check remains
(see `TELOS_STATE.md`). Keep this section as the design reference for any new
screen. After editing `telos.css` or `landing.css`, run
`scripts/build_critical_css.py` — the landing page inlines a generated copy of
its first-screen rules and `test_landing` fails until it is rebuilt.

**Design source of truth is in the repo: `design/telos-2/`** (read `design/telos-2/README.md`).
- `screens/*.png`: rendered targets. **Look at these before building each screen.**
- `*.dc.html`: the exact markup, inline styles, copy and sample data for each artboard. Lift
  colours, spacing, sizes and copy from here; ignore the canvas template syntax.
- Live canvas (owner only): https://claude.ai/artifact/G1EBnrnELqFDHiGMNTfe5u

### Concept

Every UK student knows a marked exam script. Telos uses that language instead of generic
dark-dashboard chrome. Owner feedback on v1: **too dark, too AI-generated.**

- **Gold is ink, not paint.** It marks the one thing that matters: a drawn tick, the next action,
  the marker on the grade ruler. Max one gold-filled button per view.
- **Paper on a desk.** Warm charcoal desk; the single most important card on a screen
  (Tonight's three on the dashboard, the marked script in the landing hero) is ivory paper with
  ruled lines, a red margin line and gold-ink handwritten numbers.
- **Exam-paper type.** Question numbers + `(4 marks)` tags in mono; grades and headings in
  Newsreader; handwritten marks in Caveat (only for marks and the Interview chalkboard).

### Tokens — replace the `:root` values in `static/css/telos.css`

Keep existing variable names (templates use them); change values and add the new ones.

```css
:root {
  --bg: #0F0F11;  --surface: #131316;  --card: #19191C;  --card-2: #1F1F23;  --card-hover: #222226;
  --border: #2E2E33;  --border-sub: #242428;  --border-2: #3A3A40;
  --text: #F3F1EC;  --muted-2: #C2BFB7;  --muted: #A19F98;  --disabled: #5A5852;
  --accent: #E8C352;  --accent-rgb: 232,195,82;  --accent-hover: #F5D466;  --accent-2: #F2D57E;
  --gold: #E8C352;  --green: #7FA36B;  --red: #C2614F;  --red-rgb: 194,97,79;  --orange: #D08F45;
  --paper: #F4EFE3;  --paper-ink: #1B1A17;  --paper-muted: #5E5A50;  --paper-gold: #A57A0E;
  --paper-rule: #E4DCCB;  --paper-margin: rgba(194,97,79,.4);  --paper-btn: #17171A;
  --sans: 'Schibsted Grotesk', system-ui, sans-serif;
  --serif: 'Newsreader', Georgia, serif;
  --mono: 'JetBrains Mono', ui-monospace, monospace;
  --ink: 'Caveat', cursive;
  --radius-xs: 6px; --radius-sm: 8px; --radius: 14px; --radius-lg: 20px; --pill: 999px;
  --ease: cubic-bezier(.2,.8,.2,1);
}
```

Fonts: swap Inter → Schibsted Grotesk and add JetBrains Mono + Caveat to the Google Fonts
`<link>` in `base.html`, `auth_base.html` and `templates/interview/base.html` (see the comment
at the top of `telos.css` for why they're linked, not `@import`ed). Leave `static/fonts/` alone —
`sharecards.py` / `brand.py` use those TTFs for PNG rendering.

### Work order (branch `redesign-v2`; stop after each step and wait for "next")

1. **Tokens + fonts.** Radii move from 3–5px to 8–14px; check buttons, inputs, tags.
2. **Nav: 5 groups → 4 tabs.** `NAV_ITEMS` in `app.py`. Primary: `Today` (dashboard) ·
   `Papers` · `Insights` (heatmap + stats) · `Practice` (revise, due-count badge). Secondary
   "Exam mode": mocks, admissions, question bank, Pro Zone. Keep `match` tuples so active states
   work. Phone bottom nav: Today · Papers · **gold + "Mark a paper"** · Insights · Practice.
   `test_mobile_first.py` pins the phone tabs — update it on purpose.
3. **Dashboard → "Today"** (`templates/dashboard.html`, `dashboard()` in `app.py`):
   - Top bar: search input (`⌘K`) + gold "Mark a paper" button.
   - Greeting from date + username; headline "Three questions tonight, about N minutes"
     (N = summed estimates; fall back to 4 min per mark).
   - **Tonight's three** paper card from `build_prescriptions(user_id, 3)`. Prescriptions are
     **Pro only** — free users get the same paper card with their top 3 weak topics (from
     `topic_stats`) and one "Unlock your next three questions" row → `/pro`. Never blank.
   - "This week": 7-day tick strip (days a paper was marked) + papers this week vs target 4.
   - "Where you are": one card per subject with the **grade ruler** (System artboard); marker
     position = continuous grade from `prediction.py`, normalised across the grade ladder.
   - "Where marks are going": top 4 weak topics, bar + %, colour <50 rust, <75 gold, else sage.
   - Interview season card → `/interview`.
4. **Landing** (`templates/landing.html`, `static/css/landing.css`) to the `Main` artboard:
   sticky blurred nav (Interview "NEW" pill) → hero with the tilted paper script (ticks draw in
   via `stroke-dashoffset`) → coverage strip (67 qualifications / 1,001 boundaries / 4 boards /
   10 mocks — pull counts from data where cheap) → Diagnosis / Prescription / Prediction cards →
   Telos Interview chalkboard panel → Exam mode tiles → pricing (Free / **Pro Yearly £39.99**
   highlighted / Pro Monthly £4.99) → tutoring → "Start with one paper."
   **`test_landing.py` rule:** reveal animations may only hide content under a class that JS adds;
   never render the hiding class into the HTML. Keep every existing link: `/register`,
   `/register?plan=year`, `/register?next=/mocks`, `/interview?r=landing`, `/login`, `/terms`,
   `/privacy`, `mailto:tutor.telos@gmail.com`.
5. **Telos Interview home** (`templates/interview/index.html`, `static/css/interview.css`) to the
   `Interview` artboard: "Think out loud." hero → chalkboard demo (chalk reveal, tutor bubble,
   pulsing mic) → purpose statement → 3 beats → report preview → subjects → passes →
   "Walk in having done it before." Prices come **only** from `interview.PASSES`; the £59 live
   pass stays hidden until `INTERVIEW_BOOKING_URL` is set.
6. **Sweep the rest:** papers matrix, heatmap, stats, mocks, exam player, auth pages. Marked rows
   (paper entry, results) use the drawn gold tick / rust partial-score pattern.

### Design guardrails

- `prefers-reduced-motion: reduce` → no tick drawing, no rise-in, no pulse.
- Text contrast ≥ 4.5:1; `--muted` is the floor for small text on `--bg`.
- No emoji in UI (swap the sidebar 🔒 for an SVG from `_icons.html`).
- Never: gradient washes, glow everywhere, coloured left-border cards, more than one gold CTA.

### Done means

All suites pass; landing, Today and Interview home match the artboards at 390 / 768 / 1440;
Lighthouse accessibility ≥ 95 on landing; the owner has checked it on a phone; `TELOS_STATE.md`
updated with the new nav and tokens.
