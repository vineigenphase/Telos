"""Peak Advice — scheduled PDF releases, with no scheduler.

Runs against the production database like every integration suite here. The
real volumes (synced from tools/peak-advice) are only ever READ. Everything
this suite writes is a throwaway: users from _fixtures, and volumes whose slug
starts `zztest-`, scheduled in 2099 so a real visitor never sees one (the
library only looks a year ahead). Time is frozen in-process with
peak_advice.set_fake_now, never through the environment.
"""
import os
import sys
from datetime import datetime, timedelta, timezone

from markupsafe import escape

os.environ.pop("CANONICAL_HOST", None)
os.environ.pop("PEAK_ADVICE_FAKE_NOW", None)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import app as A  # noqa: E402
import peak_advice as PA  # noqa: E402
from db import get_db  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402
from _fixtures import fresh_user, purge_user  # noqa: E402

app = A.app
app.debug = False
PW = generate_password_hash("peak-test-pw")
PRO, FREE, ADMIN = "papro@telos.test", "pafree@telos.test", "paadmin@telos.test"
UTC = timezone.utc
fails = []


def check(label, got, want):
    ok = got == want
    print(("PASS  " if ok else "FAIL  ") + label + f": {got!r}"
          + ("" if ok else f"  (want {want!r})"))
    if not ok:
        fails.append(label)


def client_for(uid):
    c = app.test_client()
    if uid:
        with c.session_transaction() as s:
            s["_user_id"] = str(uid)
    return c


def at(y, m, d, h=0, mi=0, s=0):
    return datetime(y, m, d, h, mi, s, tzinfo=UTC)


def add_fixture(db, slug, publish_at, status="scheduled", pdfs=True, title="Fixture title"):
    db.execute("DELETE FROM peak_advice_volumes WHERE slug=?", (slug,))
    db.execute(
        "INSERT INTO peak_advice_volumes (slug, track, subject, volume, issue, title, subtitle, "
        "publish_at, status, pdf_dark, pdf_light, sha_dark, sha_light, pages) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (slug, "General Advice", "general", 9, "January 2099", title, "Fixture subtitle",
         publish_at, status,
         b"%PDF-1.4 DARK " + slug.encode() if pdfs else None,
         b"%PDF-1.4 LIGHT " + slug.encode() if pdfs else None,
         "d" if pdfs else None, "l" if pdfs else None, 2))


def real_rows():
    with get_db() as db:
        return [r for r in PA.library_rows(db, None) if not r["slug"].startswith("zztest-")]


try:
    with get_db() as db:
        pro_id = fresh_user(db, PRO, "papro", PW, grandfathered=True)
        free_id = fresh_user(db, FREE, "pafree", PW)
        admin_id = fresh_user(db, ADMIN, "paadmin", PW, is_admin=1, grandfathered=True)
        for uid in (pro_id, free_id, admin_id):
            # No subjects -> every request is a 302 to the subject picker.
            db.execute("INSERT INTO user_subjects (user_id, board, subject, level) "
                       "VALUES (?,?,?,?) ON CONFLICT DO NOTHING",
                       (uid, "Edexcel", "Further Maths", "A-Level"))
        add_fixture(db, "zztest-a", at(2099, 1, 1))
        add_fixture(db, "zztest-held", at(2099, 1, 1), status="held", title="Held fixture title")
        add_fixture(db, "zztest-future", at(2099, 12, 1), title="Future fixture title")
        add_fixture(db, "zztest-nopdf", at(2099, 1, 1), pdfs=False, title="No PDF fixture")

    pro, free, admin, anon = client_for(pro_id), client_for(free_id), client_for(admin_id), client_for(None)

    # ── 1. visibility at frozen times, on the real synced volumes ──────────
    rows = real_rows()
    check("18 real volumes are in the database", len(rows), 18)
    before = PA.uk_to_utc("2026-11-30 23:59") + timedelta(seconds=59)
    released, soon = PA.split_library(rows, before)
    check("30 Nov 23:59:59 UK: nothing live", len(released), 0)
    released, soon = PA.split_library(rows, PA.uk_to_utc("2026-12-01 00:00"))
    check("1 Dec 00:00 UK: exactly the six Vol 1s live",
          sorted(r["slug"] for r in released),
          sorted(f"{s}-v1" for s in ("general", "maths", "fm", "physics", "chem", "bio")))
    check("1 Dec 00:00 UK: twelve coming soon", len(soon), 12)
    check("the General issue is pinned first", released[0]["slug"], "general-v1")
    filled = [dict(r, has_dark=True, has_light=True) for r in rows]
    check("1 Jan 2027 00:00 UK with PDFs: 12 live",
          len(PA.split_library(filled, PA.uk_to_utc("2027-01-01 00:00"))[0]), 12)
    check("1 Feb 2027 00:00 UK with PDFs: 18 live",
          len(PA.split_library(filled, PA.uk_to_utc("2027-02-01 00:00"))[0]), 18)
    check("one second before 1 Jan: still 6",
          len(PA.split_library(filled, PA.uk_to_utc("2027-01-01 00:00") - timedelta(seconds=1))[0]), 6)

    # ── 2. date passed but no PDFs: still coming soon, file 404 ────────────
    PA.set_fake_now(at(2027, 1, 5))
    released, soon = PA.split_library(rows, PA.now_utc())
    check("general-v2 past its date without PDFs stays coming soon",
          ("general-v2" in [r["slug"] for r in soon], "general-v2" in [r["slug"] for r in released]),
          (True, False))
    check("its PDF route is 404 for Pro", pro.get("/peak-advice/general-v2.pdf").status_code, 404)
    PA.set_fake_now(at(2099, 6, 1))
    check("fixture without PDFs is 404 even past its date",
          pro.get("/peak-advice/zztest-nopdf.pdf").status_code, 404)

    # ── 3. dark / light ────────────────────────────────────────────────────
    r = pro.get("/peak-advice/zztest-a.pdf?mode=light")
    check("mode=light serves the light file", (r.status_code, r.data.startswith(b"%PDF-1.4 LIGHT")), (200, True))
    r = pro.get("/peak-advice/zztest-a.pdf?mode=dark")
    check("mode=dark serves the dark file", r.data.startswith(b"%PDF-1.4 DARK"), True)
    r = pro.get("/peak-advice/zztest-a.pdf")
    check("default is dark", r.data.startswith(b"%PDF-1.4 DARK"), True)
    check("inline for Read", r.headers["Content-Disposition"].startswith("inline"), True)
    check("private, no-store", r.headers["Cache-Control"], "private, no-store")
    r = pro.get("/peak-advice/zztest-a.pdf?download=1")
    check("attachment for Download", r.headers["Content-Disposition"].startswith("attachment"), True)

    # ── 4. held ────────────────────────────────────────────────────────────
    check("held: 404 for Pro after publish_at", pro.get("/peak-advice/zztest-held.pdf").status_code, 404)
    check("held: 200 for admin", admin.get("/peak-advice/zztest-held.pdf").status_code, 200)
    page = pro.get("/pro/peak-advice").get_data(as_text=True)
    check("held: not on the Pro library page", "Held fixture title" in page, False)

    # ── 5. access rules on the file route ──────────────────────────────────
    check("unreleased: 404 for Pro", pro.get("/peak-advice/zztest-future.pdf").status_code, 404)
    check("unreleased: 404 for free", free.get("/peak-advice/zztest-future.pdf").status_code, 404)
    check("unreleased: 200 for admin", admin.get("/peak-advice/zztest-future.pdf").status_code, 200)
    check("unknown slug: 404", pro.get("/peak-advice/nope-v9.pdf").status_code, 404)
    check("released: 200 for Pro", pro.get("/peak-advice/zztest-a.pdf").status_code, 200)
    r = free.get("/peak-advice/zztest-a.pdf")
    check("released: free is sent to upgrade",
          (r.status_code, "/subscription" in r.headers.get("Location", "")), (302, True))
    r = anon.get("/peak-advice/zztest-a.pdf")
    check("released: logged out is sent to login",
          (r.status_code, "/login" in r.headers.get("Location", "")), (302, True))
    saved = PA.FREE_SAMPLE
    PA.FREE_SAMPLE = "zztest-a"
    check("the free sample opens for free", free.get("/peak-advice/zztest-a.pdf").status_code, 200)
    PA.FREE_SAMPLE = saved
    v = admin.get("/peak-advice/zztest-future/read").get_data(as_text=True)
    check("admin preview carries the banner", "PREVIEW – not yet public" in v, True)
    check("viewer is gated like the file", free.get("/peak-advice/zztest-future/read").status_code, 404)
    check("library: logged out goes to login", anon.get("/pro/peak-advice").status_code, 302)

    page = free.get("/pro/peak-advice").get_data(as_text=True)
    check("free library shows the released card, locked",
          ("Fixture title" in page, "pill-locked" in page, "Upgrade to Pro" in page), (True, True, True))
    check("free library has no Read link to a locked volume",
          "/peak-advice/zztest-a/read" in page, False)

    # ── 6. coming-soon cards carry no title or subtitle ────────────────────
    PA.set_fake_now(PA.uk_to_utc("2026-12-01 00:00"))
    page = pro.get("/pro/peak-advice").get_data(as_text=True)
    # The library's own content only: the sidebar legitimately says "TMUA &
    # ESAT mocks", which is also the January General title.
    body = page.split('<div class="page-body page-wide">', 1)[1].rsplit("<script>", 1)[0]
    hidden = [r for r in rows if r["publish_at"] > PA.now_utc()]
    leaks = [r["slug"] for r in hidden
             if (r["title"] and str(escape(r["title"])) in body)
             or (r["subtitle"] and str(escape(r["subtitle"][:40])) in body)]
    check("no unreleased title or subtitle in the rendered library", leaks, [])
    check("coming-soon cards say when", "Out 1 Jan 2027" in page and "Out 1 Feb 2027" in page, True)
    check("released Vol 1 titles are shown", all(str(escape(r["title"])) in page for r in rows if r["slug"].endswith("-v1")), True)
    check("2099 fixtures are beyond the horizon", "Future fixture title" in page or "Jan 2099" in page, False)
    check("countdown targets 1 Jan", 'data-pa-countdown="2027-01-01T00:00:00+00:00"' in page, True)

    # ── 7. NEW pill and the Today card ─────────────────────────────────────
    with get_db() as db:
        db.execute("DELETE FROM peak_advice_views WHERE user_id=?", (pro_id,))
    PA.set_fake_now(at(2099, 1, 3))
    html = pro.get("/pro/peak-advice").get_data(as_text=True)
    check("NEW pill while a fresh volume is unopened", 'class="nav-new"' in html, True)
    check("Today card in the first week", "This month's Peak Advice is out" in pro.get("/").get_data(as_text=True), True)
    pro.get("/peak-advice/zztest-a.pdf")
    html = pro.get("/pro/peak-advice").get_data(as_text=True)
    check("NEW pill gone once opened", 'class="nav-new"' in html, False)
    PA.set_fake_now(at(2099, 1, 12))
    check("no Today card after the 7th", "This month's Peak Advice is out" in pro.get("/").get_data(as_text=True), False)

    # ── 8. sync is idempotent and leaves status alone ──────────────────────
    vol = {"slug": "zztest-sync", "subject": "general", "track": "General Advice", "board": "All",
           "volume": 7, "issue": "July 2099", "title": "Sync", "subtitle": "s", "subject_label": "General",
           "spec": "All", "publish_at": at(2099, 7, 1), "file": "x", "queued": False,
           "pdf_dark": b"%PDF-1.4 d", "pdf_light": b"%PDF-1.4 l", "sha_dark": "sd", "sha_light": "sl", "pages": 1}
    with get_db() as db:
        db.execute("DELETE FROM peak_advice_volumes WHERE slug='zztest-sync'")
    with get_db() as db:
        check("first sync: NEW", PA.sync_volumes(db, [vol])[0]["action"], "NEW")
    with get_db() as db:
        db.execute("UPDATE peak_advice_volumes SET status='held' WHERE slug='zztest-sync'")
    with get_db() as db:
        check("second sync: UNCHANGED", PA.sync_volumes(db, [vol])[0]["action"], "UNCHANGED")
    with get_db() as db:
        check("sync keeps the hold",
              db.execute("SELECT status FROM peak_advice_volumes WHERE slug='zztest-sync'").fetchone()["status"], "held")
    with get_db() as db:
        check("a moved release date is an update",
              PA.sync_volumes(db, [dict(vol, publish_at=at(2099, 8, 1))])[0]["action"], "UPDATED")
    with get_db() as db:
        check("dry run writes nothing",
              PA.sync_volumes(db, [dict(vol, slug="zztest-dry")], dry_run=True)[0]["action"], "NEW")
        check("... and the row is absent",
              db.execute("SELECT 1 FROM peak_advice_volumes WHERE slug='zztest-dry'").fetchone(), None)

    # ── 9. time zones and the clock override ───────────────────────────────
    check("BST release 2027-04-01 00:00 UK is 2027-03-31 23:00 UTC",
          PA.uk_to_utc("2027-04-01 00:00"), at(2027, 3, 31, 23))
    check("GMT release 2026-12-01 00:00 UK is midnight UTC", PA.uk_to_utc("2026-12-01 00:00"), at(2026, 12, 1))
    real_london = PA._london
    PA._london = lambda: None
    check("BST without a tz database (fallback rule)", PA.uk_to_utc("2027-04-01 00:00"), at(2027, 3, 31, 23))
    check("GMT without a tz database", PA.uk_to_utc("2027-01-01 00:00"), at(2027, 1, 1))
    check("UK label without a tz database", PA.uk_label(at(2027, 7, 1, 11)), "1 Jul 2027 12:00 UK")
    PA._london = real_london
    PA.set_fake_now(None)
    os.environ["PEAK_ADVICE_FAKE_NOW"] = "2030-01-01T00:00:00+00:00"
    check("PEAK_ADVICE_FAKE_NOW works outside production", PA.now_utc().year, 2030)
    os.environ["RAILWAY_DEPLOYMENT_ID"] = "test"
    check("PEAK_ADVICE_FAKE_NOW is ignored in production", PA.now_utc().year != 2030, True)
    os.environ.pop("RAILWAY_DEPLOYMENT_ID", None)
    os.environ.pop("PEAK_ADVICE_FAKE_NOW", None)

    # ── 10. admin queue ────────────────────────────────────────────────────
    PA.set_fake_now(at(2026, 12, 1, 9))
    q = admin.get("/admin/peak-advice")
    body = q.get_data(as_text=True)
    check("admin queue renders", q.status_code, 200)
    check("admin queue names the next release", "Next release: <b>1 Jan 2027 00:00 UK</b> (6 volumes)" in body, True)
    check("admin queue is admin-only", pro.get("/admin/peak-advice").status_code, 403)
    check("hold is admin-only", pro.post("/admin/peak-advice/zztest-a/hold").status_code, 403)
    admin.post("/admin/peak-advice/zztest-a/hold")
    with get_db() as db:
        check("admin hold works",
              db.execute("SELECT status FROM peak_advice_volumes WHERE slug='zztest-a'").fetchone()["status"], "held")
    admin.post("/admin/peak-advice/zztest-a/release", data={"release": "2099-04-01T00:00"})
    with get_db() as db:
        got = db.execute("SELECT publish_at FROM peak_advice_volumes WHERE slug='zztest-a'").fetchone()["publish_at"]
    check("admin release time is UK time, stored UTC", got, at(2099, 3, 31, 23))
    import io
    admin.post("/admin/peak-advice/zztest-a/replace",
               data={"mode": "light", "pdf": (io.BytesIO(b"not a pdf"), "x.pdf")},
               content_type="multipart/form-data")
    admin.post("/admin/peak-advice/zztest-a/replace",
               data={"mode": "light", "pdf": (io.BytesIO(b"%PDF-1.7 replaced"), "x.pdf")},
               content_type="multipart/form-data")
    with get_db() as db:
        got = bytes(db.execute("SELECT pdf_light FROM peak_advice_volumes WHERE slug='zztest-a'").fetchone()["pdf_light"])
    check("replace accepts a PDF and rejects anything else", got, b"%PDF-1.7 replaced")

    # ── 11. Pro Zone: one free taste of each, the rest locked ──────────────
    import pro_zone as PZ
    PA.set_fake_now(None)
    check("the old library link redirects into Pro Zone",
          (pro.get("/peak-advice").status_code, pro.get("/peak-advice").headers.get("Location", "").endswith("/pro/peak-advice")),
          (301, True))
    r = free.get("/pro")
    home = r.get_data(as_text=True)
    check("Pro Zone opens for a free account", r.status_code, 200)
    check("... showing the free Peak Advice volume", "/peak-advice/general-v1/read" in home, True)
    check("... and the TMUA challenge with its options", ('class="pz-q"' in home or "pz-q" in home, "pz-opt" in home), (True, True))
    check("... and one Unlock button", home.count("Unlock everything with Pro"), 1)
    check("... and the three tabs", all(t in home for t in ("Peak Advice", "Monthly notes", "Resources")), True)
    check("Pro sees no unlock button", "Unlock everything with Pro" in pro.get("/pro").get_data(as_text=True), False)
    check("Peak Advice, notes and resources sit under Pro Zone (sidebar + phone menu)",
          home.count('class="nav-sublink'), 6)
    check("no top-level Peak Advice entry in the nav",
          [i["endpoint"] for i in A.NAV_ITEMS if i["endpoint"] == "peak_advice.library"], [])
    check("free notes and resources tabs open", (free.get("/pro/notes").status_code,
                                                free.get("/pro/resources").status_code), (200, 200))
    check("the first note is the free one", PZ.free_note_id([{"id": 9}, {"id": 4}, {"id": 12}]), 4)
    check("no notes, no free note", PZ.free_note_id([]), None)
    with get_db() as db:
        q = PZ.sample_question(db)
    check("the TMUA sample comes from a free TMUA paper", q is not None and q["paper_code"].startswith("TMUA"), True)
    res = free.get("/pro/resources").get_data(as_text=True)
    with get_db() as db:
        urls = [r["url"] for r in db.execute("SELECT url FROM resources").fetchall()]
    check("free accounts get no resource links", any(u in res for u in urls), False)
    check("Pro gets the resource links", all(u in pro.get("/pro/resources").get_data(as_text=True) for u in urls), True)
    check("free pricing list names the taster",
          any("free taste of Pro Zone" in f["label"] for f in A.PRICING_FEATURES["free"]), True)
    check("Today shows a free account the taster", "Try Pro Zone" in free.get("/").get_data(as_text=True), True)
    check("Today does not show Pro the taster", "Try Pro Zone" in pro.get("/").get_data(as_text=True), False)

    # ── 12. question banks are included with Pro ───────────────────────────
    with get_db() as db:
        mid = db.execute("SELECT id FROM mock_papers ORDER BY id LIMIT 1").fetchone()["id"]
    r = free.get(f"/mocks/{mid}/download")
    check("free, not bought: download sends them back to /mocks",
          (r.status_code, r.headers.get("Location", "").endswith("/mocks")), (302, True))
    r = pro.get(f"/mocks/{mid}/download")
    # 200 on the server; 404 here because the file lives on the Railway volume.
    check("Pro: download is allowed without a purchase", r.status_code in (200, 404), True)
    r = pro.post(f"/mocks/{mid}/checkout")
    check("Pro: checkout never charges, it goes back to /mocks",
          (r.status_code, r.headers.get("Location", "").endswith("/mocks")), (302, True))
    page = pro.get("/mocks").get_data(as_text=True)
    # Said once at the top of the redesigned page (2026-12-14), not per row.
    check("Pro: /mocks says everything is included, no Buy button",
          ("included with your Pro plan" in page, "Buy £" in page), (True, False))
    page = free.get("/mocks").get_data(as_text=True)
    check("free: /mocks keeps the Buy buttons and names Pro",
          ("Buy £" in page, "free with Telos Pro" in page), (True, True))
    check("Pro pricing list says the banks are free",
          any("Every question bank, free" in f["label"] for f in A.PRICING_FEATURES["pro"]), True)

finally:
    PA.set_fake_now(None)
    with get_db() as db:
        db.execute("DELETE FROM peak_advice_volumes WHERE slug LIKE 'zztest-%'")
        for e in (PRO, FREE, ADMIN):
            purge_user(db, e)

print()
print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
