"""Question-bank sections on /mocks, and the bulk import route behind them.

Runs against the production database like every integration suite here. The
real `mock_papers` rows are only ever READ. What this suite writes is
throwaway: users from _fixtures, and rows whose slug starts `zztest-`, which
it inserts through POST /admin/mocks/import-one (so the route itself is under
test) and deletes, files and all, in the finally block. They exist for the
few seconds the suite runs.
"""
import os
import re
import sys

os.environ.pop("CANONICAL_HOST", None)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import io  # noqa: E402

import psycopg  # noqa: E402

import app as A  # noqa: E402
from db import get_db  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402
from _fixtures import fresh_user, purge_user  # noqa: E402

app = A.app
app.debug = False
PW = generate_password_hash("sections-test-pw")
PRO, FREE, ADMIN = ("mspro@telos.test", "msfree@telos.test",
                    "msadmin@telos.test")
PDF = b"%PDF-1.4\n% zztest fixture\n%%EOF\n"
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


def item(slug, **kw):
    d = {"slug": slug, "title": f"ZZTEST {slug}", "subject": "TMUA",
         "category": "topic", "topic": "Fixture topic", "also_esat": "0",
         "description": "Fixture row, removed by the test suite.",
         "price_pence": "100", "question_count": "20",
         "suggested_minutes": "75", "sort_order": "9000"}
    d.update(kw)
    return d


def import_one(c, fields, data=PDF, filename="fixture.pdf"):
    form = dict(fields)
    form["file"] = (io.BytesIO(data), filename)
    return c.post("/admin/mocks/import-one", data=form,
                  content_type="multipart/form-data")


def section(body, key):
    """The HTML of one section block on /mocks, by its data-section key."""
    m = re.search(rf'data-section="{key}"(.*?)<!-- /section {key} -->',
                  body, re.S)
    return m.group(1) if m else ""


def row_ids(html):
    return [int(x) for x in re.findall(r'data-mock-id="(\d+)"', html)]


def cleanup():
    with get_db() as db:
        rows = db.execute("SELECT id, filename FROM mock_papers "
                          "WHERE slug LIKE 'zztest-%'").fetchall()
        for r in rows:
            db.execute("DELETE FROM purchases WHERE mock_paper_id=?", (r["id"],))
            db.execute("DELETE FROM mock_papers WHERE id=?", (r["id"],))
    for r in rows:
        if r["filename"]:
            try:
                os.remove(os.path.join(A.MOCK_FOLDER, r["filename"]))
            except OSError:
                pass


try:
    cleanup()
    with get_db() as db:
        pro_id = fresh_user(db, PRO, "mspro", PW, grandfathered=True)
        free_id = fresh_user(db, FREE, "msfree", PW)
        admin_id = fresh_user(db, ADMIN, "msadmin", PW, is_admin=1,
                              grandfathered=True)
        for uid in (pro_id, free_id, admin_id):
            # No subjects -> every request is a 302 to the subject picker.
            db.execute("INSERT INTO user_subjects (user_id, board, subject, level) "
                       "VALUES (?,?,?,?) ON CONFLICT DO NOTHING",
                       (uid, "Edexcel", "Further Maths", "A-Level"))
    pro, free, admin = client_for(pro_id), client_for(free_id), client_for(admin_id)

    # ── 1. the migration is idempotent ─────────────────────────────────────
    sql_path = os.path.join(ROOT, "migrations", "053_mock_papers_sections.sql")
    with open(sql_path, encoding="utf-8") as fh:
        sql = fh.read()
    con = psycopg.connect(os.environ["DATABASE_URL"])
    try:
        for n in (1, 2):
            with con.cursor() as cur:
                cur.execute(sql)
            con.commit()
        check("053 applies twice without error", True, True)
    except Exception as e:  # noqa: BLE001
        con.rollback()
        check(f"053 applies twice without error ({e})", False, True)
    finally:
        con.close()

    # ── 6. import-one refuses what it should ───────────────────────────────
    r = free.post("/admin/mocks/import-one",
                  data=dict(item("zztest-nope"),
                            file=(io.BytesIO(PDF), "x.pdf")),
                  content_type="multipart/form-data")
    check("a non-admin gets 403", r.status_code, 403)
    check("a non-PDF name is refused",
          import_one(admin, item("zztest-bad1"), filename="x.png").status_code, 400)
    check("a .pdf without the %PDF header is refused",
          import_one(admin, item("zztest-bad2"), data=b"not a pdf").status_code, 400)
    check("an unknown subject is refused",
          import_one(admin, item("zztest-bad3", subject="STEP")).status_code, 400)
    check("an unknown category is refused",
          import_one(admin, item("zztest-bad4", category="mock")).status_code, 400)
    check("a bad slug is refused",
          import_one(admin, item("zztest-Bad_5")).status_code, 400)
    check("a missing title is refused",
          import_one(admin, item("zztest-bad6", title="")).status_code, 400)
    with get_db() as db:
        n = db.execute("SELECT COUNT(*) AS n FROM mock_papers "
                       "WHERE slug LIKE 'zztest-%'").fetchone()["n"]
    check("and none of those wrote a row", n, 0)

    # ── 5. insert, then update by slug keeping the price ───────────────────
    r = import_one(admin, item("zztest-mixed", category="mixed", topic="",
                               sort_order="9000"))
    check("a new slug inserts", (r.status_code, r.get_json().get("action")),
          (200, "added"))
    mixed_id = r.get_json()["id"]
    r = import_one(admin, item("zztest-topic", sort_order="9001"))
    topic_id = r.get_json()["id"]
    r = import_one(admin, item("zztest-shared", also_esat="1",
                               sort_order="9002", price_pence="100"))
    shared_id = r.get_json()["id"]

    with get_db() as db:
        db.execute("UPDATE mock_papers SET price_pence=250 WHERE id=?", (shared_id,))
        before = db.execute("SELECT filename FROM mock_papers WHERE id=?",
                            (shared_id,)).fetchone()["filename"]
    r = import_one(admin, item("zztest-shared", also_esat="1", sort_order="9002",
                               price_pence="100", title="ZZTEST shared, renamed"),
                   data=PDF + b"% v2\n", filename="Renamed.pdf")
    check("the same slug again updates the same row",
          (r.status_code, r.get_json().get("action"), r.get_json().get("id")),
          (200, "updated", shared_id))
    with get_db() as db:
        row = db.execute("SELECT * FROM mock_papers WHERE id=?",
                         (shared_id,)).fetchone()
    check("and keeps the owner's price", row["price_pence"], 250)
    check("but takes the new title", row["title"], "ZZTEST shared, renamed")
    check("and the new download name", row["orig_name"], "Renamed.pdf")
    check("overwriting the same stored file", row["filename"], before)
    with open(os.path.join(A.MOCK_FOLDER, row["filename"]), "rb") as fh:
        check("whose bytes are the new upload", fh.read().endswith(b"% v2\n"), True)
    check("the new fields are stored",
          (row["category"], row["topic"], row["also_esat"], row["question_count"],
           row["suggested_minutes"], row["sort_order"]),
          ("topic", "Fixture topic", True, 20, 75, 9002))

    # ── 2 + 3. sections on /mocks ─────────────────────────────────────────
    body = free.get("/mocks").get_data(as_text=True)
    tmua_mixed = section(body, "tmua-mixed")
    tmua_topic = section(body, "tmua-topic")
    esat_topic = section(body, "esat-topic")
    check("a mixed row sits under TMUA, Mixed mock sets",
          mixed_id in row_ids(tmua_mixed), True)
    check("and not under Topic sets", mixed_id in row_ids(tmua_topic), False)
    check("a topic row sits under TMUA, Topic sets",
          topic_id in row_ids(tmua_topic), True)
    check("and not under ESAT", topic_id in row_ids(esat_topic), False)
    check("an also_esat row is under TMUA Topic sets",
          shared_id in row_ids(tmua_topic), True)
    check("and under ESAT Topic sets, with the same id",
          shared_id in row_ids(esat_topic), True)
    with get_db() as db:
        n = db.execute("SELECT COUNT(*) AS n FROM mock_papers "
                       "WHERE slug='zztest-shared'").fetchone()["n"]
    check("as one row, not two", n, 1)
    check("the TMUA copy says it is also for ESAT",
          "Also for ESAT" in tmua_topic.split(f'data-mock-id="{shared_id}"')[1]
          .split("data-mock-id=")[0], True)
    check("rows show question count and time",
          "20 questions · 75 min" in tmua_topic, True)
    check("the Challenging banks lead TMUA Mixed mock sets",
          "TMUA Challenging Question Bank 01" in tmua_mixed.split("ZZTEST")[0], True)
    check("and are not topic sets", "Challenging Question Bank" in tmua_topic, False)
    check("Exam Mode papers are still listed",
          "Timed Exam Mode papers" in body, True)

    # ── 4. one purchase, two places ───────────────────────────────────────
    dl = f"/mocks/{shared_id}/download"
    check("before buying, neither place offers a download",
          (dl in tmua_topic, dl in esat_topic), (False, False))
    check("and the free account gets 'buy' at the download URL",
          free.get(dl).status_code, 302)
    with get_db() as db:
        db.execute("INSERT INTO purchases (user_id, mock_paper_id, stripe_session_id) "
                   "VALUES (?,?,?)", (free_id, shared_id, "zztest_session"))
    body = free.get("/mocks").get_data(as_text=True)
    check("after one purchase it downloads from TMUA",
          dl in section(body, "tmua-topic"), True)
    check("and from ESAT", dl in section(body, "esat-topic"), True)
    r = free.get(dl)
    check("the download serves the PDF", (r.status_code, r.data[:4]), (200, b"%PDF"))
    r.close()

    # Pro: the page says once, at the top, that everything is included, and
    # every row offers the download instead of a price.
    body = pro.get("/mocks").get_data(as_text=True)
    check("Pro is told every set is included", "included with your Pro plan" in body, True)
    for key in ("tmua-topic", "esat-topic"):
        html = section(body, key)
        part = html.split(f'data-mock-id="{shared_id}"')[1].split("data-mock-id=")[0]
        check(f"Pro can download it under {key}, with no price",
              (dl in part, "Buy £" in part), (True, False))
    check("and is not offered Pro", body.count("Get Pro"), 0)
    free_body = free.get("/mocks").get_data(as_text=True)
    check("and the free page has exactly one Get Pro button",
          free_body.count(">Get Pro<"), 1)

finally:
    cleanup()
    with get_db() as db:
        for e in (PRO, FREE, ADMIN):
            purge_user(db, e)

print()
print("ALL PASS" if not fails else f"FAILURES ({len(fails)}): {fails}")
sys.exit(1 if fails else 0)
