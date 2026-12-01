"""Peak Advice: Telos-branded PDF advice volumes that release on fixed dates.

No scheduler. Every volume is uploaded ahead of time with a `publish_at` (UTC)
and every page, and the file route, filters on publish_at <= now_utc() at
request time. A volume "releases" the moment its time passes, whether or not
anything runs at midnight. See migrations/052_peak_advice.sql.

Live to users  <=>  status = 'scheduled' AND publish_at <= now
                    AND both PDFs present

Where the volumes come from: `flask --app app peak-advice sync`, run on the
owner's machine against production (`railway run`). The source Markdown and
the built PDFs live in tools/peak-advice/, which is deliberately NOT in git:
the repository is public, and committing it would publish every paid volume,
and the titles of unreleased ones, to anyone browsing GitHub. Same reasoning
as the official admissions PDFs (scripts/upload_admissions_papers.py).
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import re
import sys
import types
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import click
from flask import (Blueprint, Response, abort, flash, g, redirect,
                   render_template, request, url_for)
from flask.cli import AppGroup
from flask_login import current_user, login_required

from auth import requires_admin, user_is_pro
from db import get_db

peak = Blueprint("peak_advice", __name__)

ROOT = Path(__file__).resolve().parent
KIT = Path(os.environ.get("PEAK_ADVICE_KIT", ROOT / "tools" / "peak-advice"))

# One free volume for free accounts, as the upgrade hook. Empty to turn off.
FREE_SAMPLE = os.environ.get("PEAK_ADVICE_FREE_SAMPLE", "general-v1").strip()
MAX_PDF_BYTES = 10 * 1024 * 1024
NEW_DAYS = 7
# Coming-soon cards look this far ahead. Also keeps anything scheduled far in
# the future (test fixtures use 2099) off the real library page.
HORIZON_DAYS = 366

# (slug prefix, tab label, default track). Order is the tab order.
SUBJECTS = [
    ("general", "General", "General Advice"),
    ("maths", "Maths", "A-Level Maths"),
    ("fm", "Further Maths", "A-Level Further Maths"),
    ("physics", "Physics", "A-Level Physics"),
    ("chem", "Chemistry", "A-Level Chemistry"),
    ("bio", "Biology", "A-Level Biology"),
]
SUBJECT_ORDER = {s: i for i, (s, _, _) in enumerate(SUBJECTS)}
SUBJECT_TAB = {s: label for s, label, _ in SUBJECTS}
DEFAULT_TRACK = {s: track for s, _, track in SUBJECTS}

META_COLS = ("id, slug, track, subject, board, volume, issue, title, subtitle, "
             "subject_label, spec, pages, publish_at, status, sha_dark, sha_light, "
             "synced_at, updated_at, "
             "(pdf_dark IS NOT NULL) AS has_dark, (pdf_light IS NOT NULL) AS has_light, "
             "COALESCE(octet_length(pdf_dark), 0) AS size_dark, "
             "COALESCE(octet_length(pdf_light), 0) AS size_light")


# ── time ─────────────────────────────────────────────────────────────────────
_fake_now: datetime | None = None   # set by tests through set_fake_now()


def is_production() -> bool:
    """True only inside a real Railway deployment. `railway run` on a laptop
    injects the project's variables but not these two, so local previews and
    the test suite still count as not-production."""
    return bool(os.environ.get("RAILWAY_DEPLOYMENT_ID") or os.environ.get("RAILWAY_REPLICA_ID"))


def set_fake_now(dt: datetime | None) -> None:
    global _fake_now
    _fake_now = dt


def now_utc() -> datetime:
    """The one clock every release decision reads.

    PEAK_ADVICE_FAKE_NOW (an ISO timestamp) previews the library at another
    moment, and is ignored in production so it can never leak there."""
    if _fake_now is not None:
        return _fake_now
    fake = os.environ.get("PEAK_ADVICE_FAKE_NOW", "").strip()
    if fake and not is_production():
        dt = datetime.fromisoformat(fake)
        return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    return datetime.now(timezone.utc)


def _last_sunday(year, month):
    d = date(year, month + 1, 1) - timedelta(days=1) if month < 12 else date(year, 12, 31)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def _uk_offset_for_utc(dt_utc: datetime) -> timedelta:
    """BST runs 01:00 UTC on the last Sunday of March to 01:00 UTC on the last
    Sunday of October. Used only if zoneinfo has no tz database (Windows
    without tzdata); the rule is the law, so it is not an approximation."""
    y = dt_utc.year
    start = datetime.combine(_last_sunday(y, 3), datetime.min.time(), timezone.utc) + timedelta(hours=1)
    end = datetime.combine(_last_sunday(y, 10), datetime.min.time(), timezone.utc) + timedelta(hours=1)
    return timedelta(hours=1) if start <= dt_utc < end else timedelta(0)


def _london():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo("Europe/London")
    except Exception:   # ZoneInfoNotFoundError, or no zoneinfo at all
        return None


def uk_to_utc(text: str) -> datetime:
    """'2027-04-01 00:00' (Europe/London wall time) -> aware UTC datetime."""
    naive = datetime.strptime(text.strip(), "%Y-%m-%d %H:%M")
    tz = _london()
    if tz is not None:
        return naive.replace(tzinfo=tz).astimezone(timezone.utc)
    guess = naive.replace(tzinfo=timezone.utc)
    return guess - _uk_offset_for_utc(guess - timedelta(hours=1))


def to_uk(dt: datetime) -> datetime:
    dt = dt.astimezone(timezone.utc)
    tz = _london()
    if tz is not None:
        return dt.astimezone(tz)
    return (dt + _uk_offset_for_utc(dt)).replace(tzinfo=None)


def uk_label(dt: datetime, with_time=True) -> str:
    u = to_uk(dt)
    s = f"{u.day} {u.strftime('%b %Y')}"
    return f"{s} {u.strftime('%H:%M')} UK" if with_time else s


# ── visibility ───────────────────────────────────────────────────────────────
def is_live(row, now: datetime | None = None) -> bool:
    now = now or now_utc()
    return (row["status"] == "scheduled" and row["publish_at"] <= now
            and bool(row["has_dark"]) and bool(row["has_light"]))


def _sort_key(r):
    return (-r["publish_at"].timestamp(), SUBJECT_ORDER.get(r["subject"], 99), r["volume"])


def library_rows(db, now):
    rows = db.execute(f"SELECT {META_COLS} FROM peak_advice_volumes").fetchall()
    return [dict(r) for r in rows]


def split_library(rows, now, subject=None):
    """(released, coming_soon) as users see them, newest month first, with the
    latest General issue pinned to the top of the released list."""
    if subject:
        rows = [r for r in rows if r["subject"] == subject]
    released = sorted((r for r in rows if is_live(r, now)), key=_sort_key)
    horizon = now + timedelta(days=HORIZON_DAYS)
    soon = sorted((r for r in rows
                   if r["status"] == "scheduled" and not is_live(r, now)
                   and r["publish_at"] <= horizon),
                  key=lambda r: (r["publish_at"], SUBJECT_ORDER.get(r["subject"], 99)))
    gen = [r for r in released if r["subject"] == "general"]
    if gen:
        top = max(gen, key=lambda r: r["publish_at"])
        released.remove(top)
        released.insert(0, top)
    return released, soon


def can_read(user, slug) -> bool:
    return user_is_pro(user) or bool(getattr(user, "is_admin", False)) or (FREE_SAMPLE and slug == FREE_SAMPLE)


def nav_status(user_id):
    """(has_unseen_new, released_this_month) in one statement, memoised per
    request: the sidebar and the Today card both ask, and the dashboard has a
    statement budget (test_trend_deltas)."""
    if "peak_status" in g:
        return g.peak_status
    now = now_utc()
    month_start = to_uk(now).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    month_start_utc = (uk_to_utc(month_start.strftime("%Y-%m-%d %H:%M")))
    try:
        with get_db() as db:
            row = db.execute(
                "SELECT "
                " COUNT(*) FILTER (WHERE v.publish_at > ? AND NOT EXISTS ("
                "   SELECT 1 FROM peak_advice_views w WHERE w.volume_id = v.id AND w.user_id = ?)) AS unseen,"
                " COUNT(*) FILTER (WHERE v.publish_at >= ?) AS this_month "
                "FROM peak_advice_volumes v "
                "WHERE v.status = 'scheduled' AND v.publish_at <= ? "
                "  AND v.pdf_dark IS NOT NULL AND v.pdf_light IS NOT NULL",
                (now - timedelta(days=NEW_DAYS), user_id, month_start_utc, now)).fetchone()
        g.peak_status = (bool(row["unseen"]), int(row["this_month"]))
    except Exception:
        # A missing table (migration not yet run) must not take the sidebar
        # down with it.
        g.peak_status = (False, 0)
    return g.peak_status


# ── pages ────────────────────────────────────────────────────────────────────
@peak.route("/peak-advice")
def library_redirect():
    """The library moved inside Pro Zone on 2026-12-01; keep the old link."""
    return redirect(url_for("peak_advice.library", **request.args), 301)


@peak.route("/pro/peak-advice")
@login_required
def library():
    now = now_utc()
    subject = request.args.get("s") if request.args.get("s") in SUBJECT_TAB else None
    with get_db() as db:
        rows = library_rows(db, now)
    released, soon = split_library(rows, now, subject)
    next_at = soon[0]["publish_at"] if soon else None
    next_count = sum(1 for r in soon if r["publish_at"] == next_at) if next_at else 0
    from pro_zone import TABS
    return render_template(
        "peak_advice/library.html", tabs=TABS,
        released=released, soon=soon, subject=subject, subject_tabs=SUBJECTS,
        next_at=next_at, next_count=next_count,
        is_pro=user_is_pro(current_user), free_sample=FREE_SAMPLE,
        can_read=lambda slug: can_read(current_user, slug), uk_label=uk_label)


def _volume_meta(db, slug):
    row = db.execute(f"SELECT {META_COLS} FROM peak_advice_volumes WHERE slug=?", (slug,)).fetchone()
    return dict(row) if row else None


def _gate(slug):
    """Shared by the viewer and the file route. Returns (row, preview) or a
    response. Unreleased or held -> 404 for everyone but admins, so the
    endpoint does not reveal what exists."""
    is_admin = bool(getattr(current_user, "is_admin", False))
    with get_db() as db:
        row = _volume_meta(db, slug)
    if not row:
        abort(404)
    live = is_live(row)
    if not live and not is_admin:
        abort(404)
    if not can_read(current_user, slug):
        flash("Peak Advice is a Telos Pro feature — upgrade to unlock it.", "error")
        return redirect(url_for("subscription", **{"from": "peak-advice"}))
    return row, not live


@peak.route("/peak-advice/<slug>/read")
@login_required
def viewer(slug):
    got = _gate(slug)
    if not isinstance(got, tuple):
        return got
    row, preview = got
    mode = "light" if request.args.get("mode") == "light" else "dark"
    return render_template("peak_advice/viewer.html", v=row, mode=mode, preview=preview,
                           uk_label=uk_label)


@peak.route("/peak-advice/<slug>.pdf")
@login_required
def pdf(slug):
    got = _gate(slug)
    if not isinstance(got, tuple):
        return got
    row, preview = got
    mode = "light" if request.args.get("mode") == "light" else "dark"
    col = "pdf_light" if mode == "light" else "pdf_dark"
    with get_db() as db:
        data = db.execute(f"SELECT {col} AS b FROM peak_advice_volumes WHERE id=?", (row["id"],)).fetchone()["b"]
        if data is None:
            abort(404)
        if not preview:
            db.execute("INSERT INTO peak_advice_views (user_id, volume_id, mode) VALUES (?,?,?)",
                       (current_user.id, row["id"], mode))
    data = bytes(data)
    name = f"Telos-Peak-Advice_{slug}_{mode.title()}.pdf"
    disp = "attachment" if request.args.get("download") else "inline"
    resp = Response(data, mimetype="application/pdf")
    resp.headers["Content-Disposition"] = f'{disp}; filename="{name}"'
    resp.headers["Cache-Control"] = "private, no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


# ── admin ────────────────────────────────────────────────────────────────────
def _fmt_left(delta: timedelta) -> str:
    s = int(delta.total_seconds())
    if s <= 0:
        return "now"
    d, h = s // 86400, (s % 86400) // 3600
    return f"{d}d {h:02d}h" if d else f"{h}h {(s % 3600) // 60:02d}m"


@peak.route("/admin/peak-advice")
@login_required
@requires_admin
def admin():
    now = now_utc()
    with get_db() as db:
        rows = [dict(r) for r in db.execute(
            f"SELECT {META_COLS}, (SELECT COUNT(*) FROM peak_advice_views w WHERE w.volume_id = v.id) AS views "
            f"FROM peak_advice_volumes v ORDER BY publish_at, slug").fetchall()]
    for r in rows:
        r["live"] = is_live(r, now)
    upcoming = [r for r in rows if r["status"] == "scheduled" and r["publish_at"] > now]
    nxt = None
    if upcoming:
        at = min(r["publish_at"] for r in upcoming)
        nxt = {"label": uk_label(at), "count": sum(1 for r in upcoming if r["publish_at"] == at),
               "left": _fmt_left(at - now)}
    return render_template("peak_advice/admin.html", rows=rows, nxt=nxt,
                           uk_label=uk_label, to_uk=to_uk)


def _admin_row(slug):
    with get_db() as db:
        row = _volume_meta(db, slug)
    if not row:
        abort(404)
    return row


@peak.route("/admin/peak-advice/<slug>/hold", methods=["POST"])
@login_required
@requires_admin
def admin_hold(slug):
    row = _admin_row(slug)
    new = "scheduled" if row["status"] == "held" else "held"
    with get_db() as db:
        db.execute("UPDATE peak_advice_volumes SET status=?, updated_at=NOW() WHERE id=?", (new, row["id"]))
    flash(f"{slug} is now {'held back' if new == 'held' else 'scheduled'}.", "success")
    return redirect(url_for("peak_advice.admin"))


@peak.route("/admin/peak-advice/<slug>/release", methods=["POST"])
@login_required
@requires_admin
def admin_release(slug):
    row = _admin_row(slug)
    raw = (request.form.get("release") or "").replace("T", " ")
    try:
        at = uk_to_utc(raw)
    except ValueError:
        flash("That release time was not understood.", "error")
        return redirect(url_for("peak_advice.admin"))
    with get_db() as db:
        db.execute("UPDATE peak_advice_volumes SET publish_at=?, updated_at=NOW() WHERE id=?", (at, row["id"]))
    flash(f"{slug} now releases {uk_label(at)}. The next sync resets it if the "
          f"release: line in its .md differs.", "success")
    return redirect(url_for("peak_advice.admin"))


@peak.route("/admin/peak-advice/<slug>/replace", methods=["POST"])
@login_required
@requires_admin
def admin_replace(slug):
    row = _admin_row(slug)
    mode = request.form.get("mode")
    f = request.files.get("pdf")
    if mode not in ("dark", "light") or not f:
        flash("Choose Dark or Light and a PDF.", "error")
        return redirect(url_for("peak_advice.admin"))
    data = f.read(MAX_PDF_BYTES + 1)
    if len(data) > MAX_PDF_BYTES or not data.startswith(b"%PDF-"):
        flash("That is not a PDF of 10 MB or less.", "error")
        return redirect(url_for("peak_advice.admin"))
    sha = hashlib.sha256(data).hexdigest()
    with get_db() as db:
        db.execute(f"UPDATE peak_advice_volumes SET pdf_{mode}=?, sha_{mode}=?, pages=COALESCE(?, pages), "
                   f"updated_at=NOW() WHERE id=?", (data, sha, count_pages(data), row["id"]))
    flash(f"Replaced the {mode} PDF for {slug}. The next sync from the repo will "
          f"overwrite it if the PDF in tools/peak-advice/dist differs.", "success")
    return redirect(url_for("peak_advice.admin"))


# ── sync ─────────────────────────────────────────────────────────────────────
def count_pages(data: bytes) -> int | None:
    n = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", data))
    return n or None


def _load_build_module():
    """Import the kit's build.py for parse_front_matter, rather than copying
    it. build.py imports `markdown` at module level for rendering, which the
    sync never does, so a stand-in is supplied if it is not installed."""
    path = KIT / "build.py"
    if not path.exists():
        raise click.ClickException(f"{path} not found. Is the Peak Advice kit in tools/peak-advice?")
    stub = None
    if importlib.util.find_spec("markdown") is None and "markdown" not in sys.modules:
        stub = sys.modules["markdown"] = types.ModuleType("markdown")
    try:
        spec = importlib.util.spec_from_file_location("peak_advice_build", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        if stub is not None:
            sys.modules.pop("markdown", None)
    return mod


def volume_from_meta(slug, meta, queued):
    subject = slug.split("-v")[0]
    if subject not in SUBJECT_ORDER:
        raise click.ClickException(f"{slug}: file name must start with one of {', '.join(SUBJECT_ORDER)}")
    if not meta.get("release"):
        raise click.ClickException(f"{slug}: no release: line in its front matter")
    track = meta.get("track") or DEFAULT_TRACK[subject]
    title = meta.get("title", "").rstrip(".") if queued else meta.get("title")
    return {
        "slug": slug, "subject": subject, "track": track,
        "board": meta.get("board") or meta.get("spec"),
        "volume": int(meta.get("volume") or re.search(r"-v(\d+)$", slug).group(1)),
        "issue": meta.get("issue"),
        "title": title,
        "subtitle": meta.get("subtitle") or meta.get("title_em") or meta.get("standfirst"),
        "subject_label": meta.get("subject_label") or track,
        "spec": meta.get("spec") or meta.get("board"),
        "publish_at": uk_to_utc(meta["release"]),
        "file": meta.get("file"),
        "queued": queued,
    }


def read_kit():
    build = _load_build_module()
    content = KIT / "content"
    vols = []
    for path in sorted(content.glob("*.md")):
        if path.name.startswith("_"):
            continue
        meta, _ = build.parse_front_matter(path.read_text(encoding="utf-8"))
        v = volume_from_meta(path.stem, meta, queued=False)
        if not v["file"]:
            raise click.ClickException(f"{path.stem}: no file: line in its front matter")
        for mode in ("dark", "light"):
            pdf_path = KIT / "dist" / f"{v['file']}_{mode.title()}.pdf"
            if not pdf_path.exists():
                raise click.ClickException(f"{path.stem}: missing {pdf_path.name} in dist/ (build it first)")
            data = pdf_path.read_bytes()
            v[f"pdf_{mode}"] = data
            v[f"sha_{mode}"] = hashlib.sha256(data).hexdigest()
        v["pages"] = count_pages(v["pdf_dark"])
        vols.append(v)
    built = {v["slug"] for v in vols}
    for path in sorted((content / "_queue").glob("*.md")):
        if path.stem in built:
            continue   # the finished version in content/ wins
        meta, _ = build.parse_front_matter(path.read_text(encoding="utf-8"))
        vols.append(volume_from_meta(path.stem, meta, queued=True))
    return vols


META_FIELDS = ("track", "subject", "board", "volume", "issue", "title", "subtitle",
               "subject_label", "spec", "publish_at")


def sync_volumes(db, vols, dry_run=False):
    """Upsert by slug. Replaces a PDF only when its sha256 changed and never
    writes `status`, so an admin hold survives. Returns report rows."""
    db.execute("SELECT pg_advisory_xact_lock(hashtext('peak_advice_sync'))")
    now = now_utc()
    report = []
    for v in vols:
        cur = db.execute(f"SELECT {META_COLS} FROM peak_advice_volumes WHERE slug=?", (v["slug"],)).fetchone()
        cur = dict(cur) if cur else None
        if cur is None:
            action = "NEW"
            if not dry_run:
                db.execute(
                    "INSERT INTO peak_advice_volumes (slug, track, subject, board, volume, issue, title, "
                    "subtitle, subject_label, spec, publish_at, pdf_dark, pdf_light, sha_dark, sha_light, "
                    "pages, synced_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NOW())",
                    (v["slug"], v["track"], v["subject"], v["board"], v["volume"], v["issue"], v["title"],
                     v["subtitle"], v["subject_label"], v["spec"], v["publish_at"],
                     v.get("pdf_dark"), v.get("pdf_light"), v.get("sha_dark"), v.get("sha_light"),
                     v.get("pages")))
            state = {"status": "scheduled", "publish_at": v["publish_at"],
                     "has_dark": "pdf_dark" in v, "has_light": "pdf_light" in v}
        else:
            changed = [f for f in META_FIELDS if cur[f] != v[f]]
            sets, args = [f"{f}=?" for f in changed], [v[f] for f in changed]
            for mode in ("dark", "light"):
                if f"pdf_{mode}" in v and cur[f"sha_{mode}"] != v[f"sha_{mode}"]:
                    sets += [f"pdf_{mode}=?", f"sha_{mode}=?"]
                    args += [v[f"pdf_{mode}"], v[f"sha_{mode}"]]
                    changed.append(mode)
            if v.get("pages") and cur["pages"] != v["pages"]:
                sets.append("pages=?")
                args.append(v["pages"])
            action = "UPDATED" if sets else "UNCHANGED"
            if not dry_run:
                if sets:
                    db.execute(f"UPDATE peak_advice_volumes SET {', '.join(sets)}, updated_at=NOW(), "
                               f"synced_at=NOW() WHERE id=?", (*args, cur["id"]))
                else:
                    db.execute("UPDATE peak_advice_volumes SET synced_at=NOW() WHERE id=?", (cur["id"],))
            state = {"status": cur["status"], "publish_at": v["publish_at"],
                     "has_dark": cur["has_dark"] or "pdf_dark" in v,
                     "has_light": cur["has_light"] or "pdf_light" in v}
        report.append({"slug": v["slug"], "release": uk_label(v["publish_at"]),
                       "status": state["status"], "action": action,
                       "pdfs": "queued" if v["queued"] else "dark+light",
                       "live": is_live(state, now)})
    return report


cli = AppGroup("peak-advice", help="Peak Advice release queue.")


@cli.command("sync")
@click.option("--build", "do_build", is_flag=True, help="Rebuild the PDFs with tools/peak-advice/build.py first.")
@click.option("--dry-run", is_flag=True, help="Show what would change and change nothing.")
def sync_command(do_build, dry_run):
    """Upload every volume in tools/peak-advice to the database."""
    if do_build:
        import subprocess
        click.echo("building PDFs…")
        subprocess.run([sys.executable, str(KIT / "build.py")], cwd=str(KIT), check=True)
    vols = read_kit()
    db = get_db()
    try:
        report = sync_volumes(db, vols, dry_run=dry_run)
        if dry_run:
            db.rollback()
        else:
            db.commit()
    finally:
        db.close()
    click.echo(f"{'slug':<12} {'release (UK)':<22} {'status':<10} {'change':<10} {'pdfs':<11} live")
    for r in report:
        click.echo(f"{r['slug']:<12} {r['release']:<22} {r['status']:<10} {r['action']:<10} "
                   f"{r['pdfs']:<11} {'yes' if r['live'] else 'no'}")
    click.echo(f"{len(report)} volumes, {sum(r['live'] for r in report)} live now"
               + (" (dry run: nothing written)" if dry_run else ""))
