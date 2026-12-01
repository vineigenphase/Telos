# Peak Advice

Monthly Telos-branded PDF advice volumes for Pro: one General issue and one
per subject (Maths, Further Maths, Physics, Chemistry, Biology), each in a
Dark and a Light edition. They release on the 1st of the month at 00:00 UK
time, with nobody running anything at midnight.

## What was built

| Piece | Where |
|---|---|
| Tables `peak_advice_volumes`, `peak_advice_views` | `migrations/052_peak_advice.sql` (additive) |
| Release logic, routes, admin actions, sync command | `peak_advice.py` (a blueprint) |
| Library (inside Pro Zone at `/pro/peak-advice`; `/peak-advice` redirects), viewer, admin queue | `templates/peak_advice/` |
| Sidebar: a sub-tab of Pro Zone (Peak Advice · Monthly notes · Resources), with a NEW pill | `NAV_ITEMS` in `app.py`, `pro_zone.py`, `templates/pro/` |
| "This month's Peak Advice is out" card on Today, 1st–7th, dismissible | `templates/dashboard.html` |
| Tests | `tests/test_peak_advice.py` |

**How a release happens.** There is no scheduler, cron or worker. Every
volume is uploaded in advance with a `publish_at` timestamp (stored in UTC,
converted from the UK wall time in the `.md` front matter). Every page and the
file route check `publish_at <= now` when the request arrives. A volume is
live when it is `scheduled`, its time has passed and **both** PDFs are present.
A volume past its date without PDFs stays a "coming soon" card, so a late
volume never shows a broken link.

**Who sees what** (enforced on the server):

- **Pro:** reads and downloads every released volume, Dark or Light.
- **Free:** sees the library and the released cards (title, subtitle) with a
  lock and Upgrade to Pro. Pro Zone's "Try one free" page gives them General
  Vol 1, the first monthly note and a TMUA challenge question. The file and viewer routes send them to
  `/subscription?from=peak-advice`. Exception: the free sample, General Vol 1.
- **Logged out:** sent to log in, as for every other Pro page.
- **Admins:** can open anything, including unreleased and held volumes, with a
  "PREVIEW – not yet public" banner.
- Coming-soon cards show only the track, the volume number and the release
  date. No title, no subtitle, no file access. The unreleased routes answer
  **404**, not 403, so they don't confirm that a volume exists.
- PDFs are served from the database with `Cache-Control: private, no-store`.
  They are never under `/static` and have no public URL.

## Where the PDFs are stored, and why

In Postgres (Neon), as `BYTEA` columns on `peak_advice_volumes`.

- The web container's filesystem is ephemeral; files written there vanish on
  redeploy.
- Each PDF is about 250 KB, so 18 volumes × 2 editions is a few MB.
- They travel with their row, are covered by Neon's backups, and need no second
  store or new paid service.

The Railway volume, where the admissions PDFs live, was the alternative. It
was not needed at this size.

## The source files stay out of git

`tools/peak-advice/` (the Markdown, `build.py`, the fonts and the built PDFs)
is **not committed**. It's listed in `.gitignore`. The repository is public: committing it would publish every paid
volume, and the titles of unreleased ones, on GitHub. This is the same rule as
the official admissions PDFs.

That's why the sync runs from the owner's machine against production rather
than on deploy: the deployed app never has the kit.

## Publishing next month's volumes

1. Finish the `.md` and move it from `tools/peak-advice/content/_queue/` up to
   `tools/peak-advice/content/`. Check its `release:` line (UK time, e.g.
   `release: 2027-01-01 00:00`).
2. Build the Dark and Light PDFs: `python tools/peak-advice/build.py <slug>`
   (needs the kit's own `requirements.txt`, including Playwright).
3. Look first, then upload:

   ```powershell
   railway run ".venv\Scripts\flask.exe" --app app peak-advice sync --dry-run
   railway run ".venv\Scripts\flask.exe" --app app peak-advice sync
   ```

   `--build` runs `build.py` first. The sync prints each slug, its UK release
   time, its status, NEW / UPDATED / UNCHANGED and whether it is live now. It
   upserts by slug, replaces a PDF only when its SHA-256 changed and **never
   changes `status`**, so a hold made in admin survives. It stops with an error
   if a volume in `content/` has no `release:` line or is missing either PDF.
4. That's all. The volume appears at its release time. Queued volumes (in
   `_queue/`) are synced as metadata-only "coming soon" rows until their
   finished version moves up.

## Holding or rescheduling a volume

Admin → **Peak Advice queue** (`/admin/peak-advice`). It shows every volume
with its UK release time, status, live state, Dark/Light presence, pages,
sizes, short SHA, last sync and view count, plus the next release and a
countdown. Per row:

- **Hold / Unhold:** a held volume is never shown to non-admins, even after
  its date.
- **Change → Release (UK time):** saved as UTC. A later sync resets it if the
  `release:` line in the `.md` says otherwise, so change the `.md` too.
- **Change → Replace PDF:** Dark or Light, a real PDF of 10 MB or less. A later
  sync overwrites it if the PDF in `tools/peak-advice/dist/` differs.

## Settings

| Variable | Default | Effect |
|---|---|---|
| `PEAK_ADVICE_FREE_SAMPLE` | `general-v1` | One volume free accounts can open. Empty turns it off. |
| `PEAK_ADVICE_FAKE_NOW` | unset | ISO timestamp to preview the library at another moment, locally. **Ignored in a real Railway deployment** (detected by `RAILWAY_DEPLOYMENT_ID` / `RAILWAY_REPLICA_ID`, which `railway run` on a laptop does not set). |
| `PEAK_ADVICE_KIT` | `tools/peak-advice` | Where the sync looks for the kit. |

The Dark/Light choice is remembered per device (`localStorage`), like the
app's light mode.
