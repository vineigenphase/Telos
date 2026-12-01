"""Pro Zone: Peak Advice, Monthly notes and Resources, with a free taste.

Every signed-in account can open Pro Zone. The landing page, "Try one free",
gives a free account one of each thing Pro unlocks:

  * Peak Advice: the free sample volume (peak_advice.FREE_SAMPLE, General Vol 1)
  * Monthly notes: the FIRST note ever published (the December 2026 note).
    Later notes are Pro. Chosen by id rather than by a flag, so publishing the
    first note is all it takes and no column is needed.
  * Question bank: the hardest question in a free, published TMUA paper, with
    its worked solution. A free paper, so nothing paid is given away.

Everything else shows in its tab with a lock and one Upgrade button. Pro
accounts see the same tabs with everything open.
"""
import json

from flask import Blueprint, render_template
from flask_login import current_user, login_required

import peak_advice
from auth import user_is_pro
from db import get_db

pro = Blueprint("pro", __name__)

TABS = [
    ("pro.index", "Try one free", "Overview"),
    ("peak_advice.library", "Peak Advice", "Peak Advice"),
    ("pro.notes", "Monthly notes", "Monthly notes"),
    ("pro.resources", "Resources", "Resources"),
]


def free_note_id(notes):
    """The first note published is the free one; None when there are none."""
    return min((n["id"] for n in notes), default=None)


def sample_question(db):
    """The hardest question in a free, published TMUA paper, or None."""
    row = db.execute(
        "SELECT q.n, q.topic, q.difficulty, q.stem_html, q.diagram_svg, q.options, "
        "       q.answer, q.solution_html, p.title AS paper_title, p.paper_code "
        "FROM exam_questions q JOIN exam_papers p ON p.id = q.paper_id "
        "WHERE p.family = 'TMUA' AND p.is_published AND COALESCE(p.price_pence, 0) = 0 "
        "ORDER BY q.difficulty DESC NULLS LAST, p.paper_code, q.n LIMIT 1").fetchone()
    if not row:
        return None
    q = dict(row)
    opts = q["options"]
    if isinstance(opts, str):
        opts = json.loads(opts)
    q["options"] = sorted(opts.items())
    return q


def _notes(db):
    return [dict(r) for r in db.execute(
        "SELECT * FROM pro_posts WHERE kind='note' ORDER BY created_at DESC, id DESC").fetchall()]


@pro.route("/pro")
@login_required
def index():
    is_pro = user_is_pro(current_user)
    now = peak_advice.now_utc()
    with get_db() as db:
        vols = peak_advice.library_rows(db, now)
        notes = _notes(db)
        n_resources = db.execute("SELECT COUNT(*) AS n FROM resources").fetchone()["n"]
        question = sample_question(db)
    released, _ = peak_advice.split_library(vols, now)
    sample = next((v for v in released if v["slug"] == peak_advice.FREE_SAMPLE), None)
    fid = free_note_id(notes)
    note = next((n for n in notes if n["id"] == fid), None)
    return render_template(
        "pro/index.html", tabs=TABS, is_pro=is_pro, sample=sample, note=note,
        question=question, n_volumes=len(released), n_notes=len(notes),
        n_resources=n_resources)


@pro.route("/pro/notes")
@login_required
def notes():
    is_pro = user_is_pro(current_user)
    with get_db() as db:
        rows = _notes(db)
    fid = free_note_id(rows)
    return render_template("pro/notes.html", tabs=TABS, is_pro=is_pro, notes=rows,
                           free_id=fid)


@pro.route("/pro/resources")
@login_required
def resources():
    is_pro = user_is_pro(current_user)
    with get_db() as db:
        rows = db.execute("SELECT * FROM resources ORDER BY category, title").fetchall()
    by_cat = {}
    for r in rows:
        by_cat.setdefault(r["category"], []).append(r)
    return render_template("pro/resources.html", tabs=TABS, is_pro=is_pro,
                           res_by_cat=by_cat, n_resources=len(rows))
