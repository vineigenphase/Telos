"""Telos Interview — the `interview` blueprint.

AI mock Oxbridge interviews in Maths, Physics, Engineering and Natural
Sciences, ported from the standalone Interviewed app. A sibling product rather
than another tab: it has its own landing page, its own layout and its own
passes, and shares only the accounts, the database, Stripe and the wordmark.

What changed in the port, and why:

- Identity is the Telos account, not an anonymous browser cookie. Starting an
  interview needs one; the landing page does not. Every interview route checks
  `user_id` against the signed-in user and 404s otherwise, so another
  account's interview is indistinguishable from one that does not exist.
- Passes live in `access_passes` (045) with scope 'INTERVIEW' or
  'INTERVIEW_LIVE', instead of the reference app's own key table. There is no
  key to type in: a pass belongs to the account that bought it.
- Expiry is computed in SQL, never in Python. Exam Mode learned that two clocks
  are one clock too many; a pass window is the same kind of deadline.
- Inside the streaming turn, no database connection is held while Claude is
  talking. The row is read and the connection returned before the first token;
  a fresh one is borrowed only to write the reply once streaming ends. A held
  connection would pin one of the pool's five for the length of every reply.

Pro does NOT include Telos Interview. £4.99 for a month of Pro would undercut
the £29 season pass, and the 7-day trial would give it away for nothing.
Admins are exempt from every limit so the product can be checked by hand.
"""

from __future__ import annotations

import base64
import json
import os
import random
import re
import secrets
import threading
import time
from collections import defaultdict, deque

from flask import (Blueprint, Response, abort, current_app, jsonify, redirect,
                   render_template, request, stream_with_context, url_for)
from flask_login import current_user, login_required

import interview_problems as bank
from db import get_db
from interview_prompts import (OPENERS, REPORT_INSTRUCTIONS,
                               interviewer_system, report_user_message)

interview = Blueprint("interview", __name__, url_prefix="/interview")


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")
REPORT_MODEL = os.environ.get("REPORT_MODEL", CLAUDE_MODEL)

FREE_INTERVIEWS = 1
FREE_TURNS = 10
PAID_TURNS = 30
PAID_DAILY_INTERVIEWS = 8
MAX_TEXT = 2500
MAX_IMAGE_BYTES = 900_000

TUTOR_NAME = os.environ.get("TUTOR_NAME", "Vinu")

# The one place Interview prices live, as PRICING does for Pro. Templates and
# check_stripe.py read from here; nothing else states a price.
#
# `days` is a rolling window from purchase (or from the current expiry, if a
# pass is still running). `days = None` means the fixed season end.
PASS_SCOPES = ("INTERVIEW", "INTERVIEW_LIVE")
PASSES = {
    "week": {
        "name": "Interview 7-day pass",
        "price_pence": 999,
        "scope": "INTERVIEW",
        "days": 7,
        "env": "STRIPE_PRICE_INTERVIEW_WEEK",
        "note": "Unlimited mock interviews for 7 days. No auto-renewal.",
    },
    "season": {
        "name": "Interview season pass",
        "price_pence": 2900,
        "scope": "INTERVIEW",
        "days": None,
        "env": "STRIPE_PRICE_INTERVIEW_SEASON",
        "note": "Unlimited mock interviews until 20 December. One payment.",
    },
    "live": {
        "name": "Season pass + live mock",
        "price_pence": 5900,
        "scope": "INTERVIEW_LIVE",
        "days": None,
        "env": "STRIPE_PRICE_INTERVIEW_LIVE",
        "note": (f"Everything in the season pass, plus a 30-minute live mock "
                 f"interview with {TUTOR_NAME}, a human tutor, with written "
                 f"feedback."),
    },
}


def fmt_price(pence):
    """£29 for whole pounds, £9.99 otherwise."""
    return f"£{pence // 100}" if pence % 100 == 0 else f"£{pence / 100:.2f}"


def season_end():
    """The season's last day, as YYYY-MM-DD. Ends 23:59 Europe/London."""
    return os.environ.get("INTERVIEW_SEASON_END", "2026-12-20")


# Converted to a timestamptz by Postgres, so the season ends on the same clock
# every expiry comparison reads. A Python datetime here would be a second clock.
SEASON_END_SQL = "((?::date + TIME '23:59') AT TIME ZONE 'Europe/London')"


def booking_url():
    return os.environ.get("INTERVIEW_BOOKING_URL", "")


def live_enabled():
    """The £59 live mock is offered only when there is somewhere to book it."""
    return bool(booking_url())


def mock_ai():
    """Canned tutor replies instead of Claude.

    Read on every call rather than once at import, so a test that sets
    INTERVIEW_MOCK_AI can never be overridden by an ANTHROPIC_API_KEY that
    `railway run` happens to inject. Tests never call Anthropic.
    """
    return (not os.environ.get("ANTHROPIC_API_KEY")
            or os.environ.get("INTERVIEW_MOCK_AI") == "1")


_anthropic = None


def claude():
    global _anthropic
    if _anthropic is None:
        import anthropic
        _anthropic = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    return _anthropic


def _log(event, user_id=None, detail=None):
    # Imported here because app.py registers this blueprint; importing back at
    # module level would be circular. exam.py does the same.
    from app import log_event
    log_event(event, user_id, detail)


# ---------------------------------------------------------------------------
# Rate limits — per user, per process
# ---------------------------------------------------------------------------
#
# In memory, so each gunicorn worker keeps its own count and the effective
# ceiling is the limit times the worker count. That is fine for what these are
# for: stopping a stuck key or a runaway script from burning API credit, not
# metering anyone. The lock matters under gthread, where one process serves
# eight requests at once.

_hits = defaultdict(deque)
_hits_lock = threading.Lock()


def rate_limited(bucket, limit, window=60):
    key = (bucket, current_user.id)
    t = time.time()
    with _hits_lock:
        q = _hits[key]
        while q and q[0] < t - window:
            q.popleft()
        if len(q) >= limit:
            return True
        q.append(t)
        return False


# ---------------------------------------------------------------------------
# Passes and allowances
# ---------------------------------------------------------------------------

def active_pass(db, user_id):
    """The user's longest-running live Interview pass, or None."""
    return db.execute(
        "SELECT id, scope, expires_at FROM access_passes "
        "WHERE user_id=? AND scope IN (?, ?) AND expires_at > NOW() "
        "ORDER BY expires_at DESC LIMIT 1",
        (user_id, *PASS_SCOPES)).fetchone()


def grant_pass(db, user_id, plan, stripe_session_id=None, price_pence=None):
    """Write one access_passes row for `plan`. Returns True if a row was written.

    Re-buying extends from whichever is later, now or the current expiry, so a
    week bought with three days left adds seven days rather than throwing three
    away. GREATEST ignores NULLs, which covers the first purchase.

    A new row per purchase, never an UPDATE of an old one: 045's rows are the
    history of what was bought. `stripe_session_id` is UNIQUE, so whichever of
    the webhook and the success route lands second writes nothing. A NULL
    session id (an admin grant) never conflicts.
    """
    p = PASSES[plan]
    if p["days"]:
        expiry = f"GREATEST(NOW(), cur.e) + INTERVAL '{int(p['days'])} days'"
        params = ()
    else:
        expiry = f"GREATEST({SEASON_END_SQL}, cur.e)"
        params = (season_end(),)
    cur = db.execute(
        "INSERT INTO access_passes "
        "  (user_id, scope, expires_at, price_pence, stripe_session_id) "
        f"SELECT ?, ?, {expiry}, ?, ? "
        "FROM (SELECT MAX(expires_at) AS e FROM access_passes "
        "      WHERE user_id=? AND scope IN (?, ?)) cur "
        "ON CONFLICT (stripe_session_id) DO NOTHING",
        (user_id, p["scope"], *params,
         p["price_pence"] if price_pence is None else price_pence,
         stripe_session_id, user_id, *PASS_SCOPES))
    # Not rowcount: db.py appends RETURNING id to an INSERT and releases a
    # savepoint after it, so rowcount describes the RELEASE. lastrowid is
    # None exactly when ON CONFLICT wrote nothing.
    return cur.lastrowid is not None


def free_used(db, user_id):
    return db.execute(
        "SELECT COUNT(*) AS n FROM interviews WHERE user_id=? AND free",
        (user_id,)).fetchone()["n"]


def paid_today(db, user_id):
    """Paid interviews in the rolling 24 hours, not since midnight."""
    return db.execute(
        "SELECT COUNT(*) AS n FROM interviews WHERE user_id=? AND NOT free "
        "AND created_at > NOW() - INTERVAL '24 hours'",
        (user_id,)).fetchone()["n"]


def _is_admin(user):
    return bool(getattr(user, "is_admin", False))


@interview.context_processor
def _inject():
    has_access = False
    if current_user.is_authenticated:
        if _is_admin(current_user):
            has_access = True
        else:
            with get_db() as db:
                has_access = active_pass(db, current_user.id) is not None
    return {
        "has_access": has_access,
        "plans": {k: dict(v, price=fmt_price(v["price_pence"]))
                  for k, v in PASSES.items()},
        "subjects": bank.SUBJECTS,
        "mock_ai": mock_ai(),
        "live_enabled": plan_on_sale("live"),
        "public_url": current_app.config.get("PUBLIC_URL") or request.url_root.rstrip("/"),
        "support_email": current_app.config.get("LEGAL_EMAIL"),
    }


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

@interview.route("")
def home():
    _log("interview_landed",
         current_user.id if current_user.is_authenticated else None,
         (request.args.get("r") or "")[:40] or None)
    counts = {s: len(bank.problems_for(s)) for s in bank.SUBJECTS}
    free_left = FREE_INTERVIEWS
    if current_user.is_authenticated:
        with get_db() as db:
            free_left = max(0, FREE_INTERVIEWS - free_used(db, current_user.id))
    return render_template("interview/index.html", counts=counts,
                           free_left=free_left,
                           notice=request.args.get("notice"))


@interview.route("/start/<subject>")
@login_required
def start(subject):
    if subject not in bank.SUBJECTS:
        abort(404)
    # Engineering asks which branch first, unless this is a retry of a named
    # problem. Nothing is spent on the choice: the checks below run after it.
    track = request.args.get("track")
    if (subject == "engineering" and track not in bank.ENGINEERING_TRACKS
            and not request.args.get("problem")):
        tracks = [(k, t, len(bank.problems_for("engineering", k)))
                  for k, t in bank.ENGINEERING_TRACKS.items()]
        return render_template("interview/choose_track.html", tracks=tracks,
                               level=request.args.get("level"))
    uid = current_user.id
    with get_db() as db:
        if _is_admin(current_user):
            free, turn_limit = False, PAID_TURNS
        elif active_pass(db, uid):
            if paid_today(db, uid) >= PAID_DAILY_INTERVIEWS:
                return redirect(url_for("interview.home", notice="daily_limit"))
            free, turn_limit = False, PAID_TURNS
        else:
            if free_used(db, uid) >= FREE_INTERVIEWS:
                return redirect(url_for("interview.passes", reason="free_used"))
            free, turn_limit = True, FREE_TURNS

        # Prefer problems this person hasn't seen yet
        seen = {r["problem_id"] for r in db.execute(
            "SELECT problem_id FROM interviews WHERE user_id=?", (uid,)).fetchall()}
        pool = bank.problems_for(subject, track)
        fresh = [p for p in pool if p["id"] not in seen] or pool
        # Retry this problem: same subject only, so a crafted link cannot put a
        # physics problem in a maths interview.
        chosen = bank.get_problem(request.args.get("problem", ""))
        if chosen and chosen["subject"] == subject:
            fresh = [chosen]
        want = request.args.get("level")
        if want in {"1", "2", "3"}:
            fresh = [p for p in fresh if str(p["difficulty"]) == want] or fresh
        problem = random.choice(fresh)

        iid = secrets.token_urlsafe(10)
        messages = [{"role": "assistant", "content": random.choice(OPENERS)}]
        db.execute(
            "INSERT INTO interviews (id, user_id, subject, problem_id, messages, "
            "                        turn_limit, free) VALUES (?,?,?,?,?,?,?)",
            (iid, uid, subject, problem["id"], json.dumps(messages),
             turn_limit, free))
    _log("interview_start_free" if free else "interview_start_paid", uid,
         f"{subject}{'/' + track if track in bank.ENGINEERING_TRACKS else ''}:{problem['id']}")
    return redirect(url_for("interview.room", iid=iid))


def load_interview(db, iid):
    row = db.execute("SELECT * FROM interviews WHERE id=?", (iid,)).fetchone()
    if not row or row["user_id"] != current_user.id:
        abort(404)
    return row


@interview.route("/<iid>")
@login_required
def room(iid):
    with get_db() as db:
        row = load_interview(db, iid)
    if row["status"] == "reported":
        return redirect(url_for("interview.report", iid=iid))
    problem = bank.get_problem(row["problem_id"])
    return render_template(
        "interview/interview.html",
        iv=row,
        problem=problem,
        subject=bank.SUBJECTS[row["subject"]],
        messages=json.loads(row["messages"]),
        turns_left=row["turn_limit"] - row["turns"],
        turn_limit=row["turn_limit"],
        free_turns=FREE_TURNS,
        is_free=bool(row["free"]),
        started_at=row["created_at"].isoformat(),
    )


@interview.route("/<iid>/report")
@login_required
def report(iid):
    with get_db() as db:
        row = load_interview(db, iid)
    if not row["report"]:
        return redirect(url_for("interview.room", iid=iid))
    problem = bank.get_problem(row["problem_id"])
    rep = json.loads(row["report"])
    return render_template(
        "interview/report.html", iv=row, problem=problem,
        subject=bank.SUBJECTS[row["subject"]], rep=rep,
        hints_total=len(problem["hints"]),
        replay=build_replay(json.loads(row["messages"]), rep),
    )


def build_replay(messages, rep):
    """The conversation for the report, with the quoted best moment marked. Escaped here, not in the template."""
    from markupsafe import Markup, escape
    quote = ((rep.get("best_moment") or {}).get("quote") or "").strip().strip('"“”')
    out, marked = [], False
    for m in messages:
        text = m.get("content") or ("(showed the scratchpad)" if m.get("had_image") else "")
        html = escape(text)
        if quote and not marked and m["role"] == "user" and quote in text:
            i = text.index(quote)
            html = escape(text[:i]) + Markup("<mark>") + escape(quote) + Markup("</mark>") + escape(text[i + len(quote):])
            marked = True
        out.append({"role": m["role"], "html": html, "hint": bool(m.get("hint")), "image": bool(m.get("had_image"))})
    return out


@interview.route("/history")
@login_required
def history():
    # UK local time converted by Postgres, as the National Mock pages do: the
    # app has no tz database of its own to trust on every machine.
    with get_db() as db:
        rows = db.execute(
            "SELECT id, subject, problem_id, status, report, "
            "       created_at AT TIME ZONE 'Europe/London' AS created_local "
            "FROM interviews WHERE user_id=? ORDER BY created_at DESC LIMIT 50",
            (current_user.id,)).fetchall()
    items = []
    for r in rows:
        p = bank.get_problem(r["problem_id"])
        rep = json.loads(r["report"]) if r["report"] else None
        d = r["created_local"]
        items.append({"id": r["id"], "subject": bank.SUBJECTS[r["subject"]]["name"],
                      "title": p["title"] if p else "", "status": r["status"],
                      "verdict": rep["verdict"] if rep else None,
                      "date": f"{d.day} {d:%b, %H:%M}"})
    return render_template("interview/history.html", items=items)


@interview.route("/passes")
def passes():
    _log("interview_passes_view",
         current_user.id if current_user.is_authenticated else None,
         request.args.get("reason"))
    end = season_end()
    from datetime import date
    d = date.fromisoformat(end)
    return render_template(
        "interview/pricing.html", reason=request.args.get("reason"),
        checkout_ready=bool(os.environ.get("STRIPE_SECRET_KEY"))
        and all(price_id(k) for k in ("week", "season")),
        season_end=f"{d.day} {d:%B}")


# ---------------------------------------------------------------------------
# Payments
# ---------------------------------------------------------------------------
#
# A pass is granted in two places, as the £1 papers are: here in the success
# route, which asks Stripe rather than trusting the redirect, and in app.py's
# _grant_one_time_purchase from the webhook, for the student who closes the tab
# on Stripe's confirmation screen. stripe_session_id is UNIQUE in
# access_passes, so whichever lands second writes nothing.

def price_id(plan):
    return os.environ.get(PASSES[plan]["env"], "")


def plan_on_sale(plan):
    return plan in PASSES and bool(price_id(plan)) and (plan != "live" or live_enabled())


@interview.route("/pass/checkout", methods=["POST"])
@login_required
def checkout():
    from app import STRIPE_ENABLED, stripe, stripe_customer_for

    plan = request.form.get("plan", "season")
    if not (STRIPE_ENABLED and plan_on_sale(plan)):
        return redirect(url_for("interview.passes"))
    _log("interview_checkout", current_user.id, plan)
    try:
        customer_id = stripe_customer_for(current_user)
        sess = stripe.checkout.Session.create(
            mode="payment",
            customer=customer_id,
            line_items=[{"price": price_id(plan), "quantity": 1}],
            allow_promotion_codes=True,
            metadata={"user_id": current_user.id, "interview_plan": plan},
            success_url=url_for("interview.pass_success", _external=True)
                        + "?session_id={CHECKOUT_SESSION_ID}",
            cancel_url=url_for("interview.passes", _external=True),
        )
    except Exception as exc:
        current_app.logger.exception("Interview checkout failed: %s", exc)
        return redirect(url_for("interview.passes", reason="unpaid"))
    return redirect(sess.url, code=303)


@interview.route("/pass/success")
@login_required
def pass_success():
    """Verify the session with Stripe, then grant. The redirect is not evidence."""
    from app import STRIPE_ENABLED, _sget, stripe

    session_id = request.args.get("session_id")
    if not (STRIPE_ENABLED and session_id):
        return redirect(url_for("interview.passes", reason="unpaid"))
    try:
        sess = stripe.checkout.Session.retrieve(session_id)
    except Exception:
        return redirect(url_for("interview.passes", reason="unpaid"))

    meta = _sget(sess, "metadata") or {}
    plan = _sget(meta, "interview_plan")
    paid = (_sget(sess, "status") == "complete"
            and _sget(sess, "payment_status") == "paid")
    mine = str(_sget(meta, "user_id")) == str(current_user.id)
    if not (paid and mine and plan in PASSES):
        return redirect(url_for("interview.passes", reason="unpaid"))

    with get_db() as db:
        if grant_pass(db, current_user.id, plan, session_id,
                      _sget(sess, "amount_total")):
            _log("interview_pass_granted", current_user.id, plan)
        row = db.execute(
            "SELECT expires_at AT TIME ZONE 'Europe/London' AS e FROM access_passes "
            "WHERE user_id=? AND scope IN (?, ?) ORDER BY expires_at DESC LIMIT 1",
            (current_user.id, *PASS_SCOPES)).fetchone()
    e = row["e"]
    return render_template(
        "interview/welcome.html", plan=PASSES[plan],
        expires=f"{e.day} {e:%B %Y}",
        booking_url=booking_url() if plan == "live" else None)


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------

def revoke_pass(db, pass_id):
    """End a pass now. Returns the row's user_id, or None if nothing changed.

    The one exception to 045's never-shorten rule, and only ever by hand: it
    exists for refunds. The row is kept, so the record that this person once
    had access survives the refund.
    """
    row = db.execute(
        "UPDATE access_passes SET expires_at = NOW() "
        "WHERE id=? AND scope IN (?, ?) AND expires_at > NOW() "
        "RETURNING user_id", (pass_id, *PASS_SCOPES)).fetchone()
    return row["user_id"] if row else None


@interview.route("/admin", methods=["GET", "POST"])
@login_required
def admin():
    if not _is_admin(current_user):
        abort(403)
    message = None
    if request.method == "POST":
        if rate_limited("admin", 30):
            abort(429)
        action = request.form.get("action")
        note = (request.form.get("note") or "").strip()[:120]
        with get_db() as db:
            if action == "grant":
                plan = request.form.get("plan", "season")
                email = (request.form.get("email") or "").strip().lower()
                user = db.execute("SELECT id FROM users WHERE email=?",
                                  (email,)).fetchone()
                if plan not in PASSES:
                    abort(400)
                if not user:
                    message = f"No Telos account uses {email}. Ask them to sign up first."
                else:
                    grant_pass(db, user["id"], plan, None, 0)
                    _log("interview_pass_granted_admin", user["id"],
                         f"{plan}: {note}" if note else plan)
                    message = f"Granted a {PASSES[plan]['name'].lower()} to {email}."
            elif action == "revoke":
                uid = revoke_pass(db, request.form.get("pass_id", type=int))
                if uid:
                    _log("interview_pass_revoked", uid, note or None)
                    message = "Pass revoked. It ended just now."
                else:
                    message = "That pass had already ended."

    with get_db() as db:
        def n(sql, *args):
            return db.execute(sql, args).fetchone()["n"]

        funnel = [
            ("Landed", "interview_landed"),
            ("Free starts", "interview_start_free"),
            ("Pass page views", "interview_passes_view"),
            ("Checkouts", "interview_checkout"),
        ]
        stats = [(label, n("SELECT COUNT(*) AS n FROM analytics_events WHERE event=?", ev))
                 for label, ev in funnel]
        stats.append(("Passes sold", n(
            "SELECT COUNT(*) AS n FROM access_passes "
            "WHERE scope IN (?, ?) AND stripe_session_id IS NOT NULL", *PASS_SCOPES)))
        stats.append(("Interviews, last 24h", n(
            "SELECT COUNT(*) AS n FROM interviews "
            "WHERE created_at > NOW() - INTERVAL '24 hours'")))
        days = db.execute(
            "SELECT (created_at AT TIME ZONE 'Europe/London')::date AS day, "
            "  COUNT(*) FILTER (WHERE event='interview_landed') AS visits, "
            "  COUNT(*) FILTER (WHERE event='interview_start_free') AS free_starts, "
            "  COUNT(*) FILTER (WHERE event='interview_passes_view') AS pricing, "
            "  COUNT(*) FILTER (WHERE event='interview_checkout') AS checkouts "
            "FROM analytics_events WHERE event LIKE 'interview%' "
            "  AND created_at > NOW() - INTERVAL '14 days' "
            "GROUP BY 1 ORDER BY 1 DESC").fetchall()
        by_subject = db.execute(
            "SELECT subject, COUNT(*) AS n FROM interviews "
            "GROUP BY subject ORDER BY n DESC").fetchall()
        recent = db.execute(
            "SELECT p.id, p.scope, p.price_pence, p.stripe_session_id, "
            "       p.expires_at > NOW() AS live, "
            "       p.expires_at AT TIME ZONE 'Europe/London' AS expires_local, "
            "       u.email "
            "FROM access_passes p JOIN users u ON u.id = p.user_id "
            "WHERE p.scope IN (?, ?) ORDER BY p.id DESC LIMIT 30",
            PASS_SCOPES).fetchall()
    return render_template("interview/admin.html", stats=stats, days=days,
                           by_subject=by_subject, recent=recent,
                           message=message)


# ---------------------------------------------------------------------------
# The interview API
# ---------------------------------------------------------------------------

class TagFilter:
    """Strips [[HINT]] / [[END]] control tags from a token stream, even when split across chunks."""

    def __init__(self):
        self.buf = ""
        self.tags = []

    TAGS = ("[[HINT]]", "[[END]]")

    def feed(self, text):
        self.buf += text
        out = []
        while self.buf:
            i = self.buf.find("[")
            if i == -1:
                out.append(self.buf)
                self.buf = ""
                break
            out.append(self.buf[:i])
            rest = self.buf[i:]
            full = next((t for t in self.TAGS if rest.startswith(t)), None)
            if full:
                self.tags.append(full[2:-2])
                self.buf = rest[len(full):]
            elif any(t.startswith(rest) for t in self.TAGS):
                self.buf = rest  # could still become a tag: wait for more text
                break
            else:
                out.append(rest[0])
                self.buf = rest[1:]
        return "".join(out)

    def flush(self):
        rest, self.buf = self.buf, ""
        return rest


def history_for_claude(messages, new_image=None):
    """Convert stored messages into Anthropic format. Only the latest turn carries an image."""
    out = []
    for i, m in enumerate(messages):
        if m["role"] == "user":
            text = m["content"] or "(no words, just showing my working)"
            if m.get("had_image") and not (new_image and i == len(messages) - 1):
                text += "\n[I showed you my scratchpad at this point]"
            if new_image and i == len(messages) - 1:
                out.append({"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": new_image[0], "data": new_image[1]}},
                    {"type": "text", "text": text + "\n(This is a photo of my scratchpad.)"},
                ]})
            else:
                out.append({"role": "user", "content": text})
        else:
            out.append({"role": "assistant", "content": m["content"]})
    # The API needs the first message to be from the user
    if out and out[0]["role"] == "assistant":
        out.insert(0, {"role": "user", "content": "(I've sat down and I'm reading the problem on the board.)"})
    return out


MOCK_REPLIES = [
    "Good, keep going. What made you think of that?",
    "Interesting. Is that always true, or only for the cases you've tried?",
    "Let's slow down there. Can you check that step with a really simple example?",
    "What would happen if you looked at it from the other direction? What stays the same?",
    "Nice. Can you convince me that's the whole story, and not just a pattern?",
]


def parse_image(data_url):
    if not data_url:
        return None
    m = re.match(r"^data:(image/(?:jpeg|png|webp));base64,(.+)$", data_url, re.S)
    if not m:
        return None
    try:
        raw = base64.b64decode(m.group(2), validate=False)
    except (ValueError, TypeError):
        return None
    if len(raw) > MAX_IMAGE_BYTES:
        return None
    return m.group(1), m.group(2)


NOTES_RE = re.compile(r"</?\s*interviewer_notes\s*>", re.I)


def clean_text(text):
    """The candidate's words, with any <interviewer_notes> they typed removed.

    That block is how the system tells the tutor the state of the interview.
    A candidate who types one could otherwise claim hints they never had or
    turns they do not have left.
    """
    return NOTES_RE.sub("", text or "").strip()[:MAX_TEXT]


def sse(event, data):
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def with_cache_and_state(api_messages, state_note):
    """Cache everything up to the tutor's previous reply, and pass the changing state in the newest message.

    Keeping the state out of the system prompt means the cached prefix stays identical between turns.
    """
    out = [dict(m) for m in api_messages]
    last = out[-1]
    content = last["content"] if isinstance(last["content"], list) else [{"type": "text", "text": last["content"]}]
    last["content"] = content + [{"type": "text", "text": f"<interviewer_notes>{state_note}</interviewer_notes>"}]
    if len(out) >= 3:
        prev = out[-2]
        if isinstance(prev["content"], str):
            prev["content"] = [{"type": "text", "text": prev["content"], "cache_control": {"type": "ephemeral"}}]
    return out


@interview.route("/api/<iid>/turn", methods=["POST"])
@login_required
def turn(iid):
    if rate_limited("turn", 20):
        return jsonify(error="You're sending messages very fast. Take a breath and try again in a moment."), 429
    with get_db() as db:
        row = load_interview(db, iid)
    # The connection is back in the pool from here on. Nothing below holds
    # one until the reply has finished streaming.
    if row["status"] != "live":
        return jsonify(error="This interview has finished. Open your report or start another."), 409
    if row["turns"] >= row["turn_limit"]:
        return jsonify(error="You've used all the turns for this interview. Finish it to get your report."), 409

    body = request.get_json(silent=True) or {}
    text = clean_text(body.get("text"))
    image = parse_image(body.get("image"))
    if body.get("image") and not image:
        return jsonify(error="That picture is too large or in the wrong format. Try clearing some of the board."), 400
    if not text and not image:
        return jsonify(error="Say or type something first."), 400

    problem = bank.get_problem(row["problem_id"])
    messages = json.loads(row["messages"])
    messages.append({"role": "user", "content": text, "had_image": bool(image)})
    prior_turns = row["turns"]
    turns = prior_turns + 1
    turns_left = row["turn_limit"] - turns
    final_turn = turns_left <= 0
    hints_used = row["hints_used"]

    static_prompt, state_note = interviewer_system(problem, hints_used, turns_left, final_turn)
    system = [{"type": "text", "text": static_prompt, "cache_control": {"type": "ephemeral"}}]
    api_messages = with_cache_and_state(history_for_claude(messages, new_image=image), state_note)
    use_mock = mock_ai()
    logger = current_app.logger

    @stream_with_context
    def generate():
        nonlocal hints_used
        filt = TagFilter()
        full = []
        try:
            if use_mock:
                reply = "That's the end of our time. Thank you, that was a good conversation. [[END]]" if final_turn \
                    else random.choice(MOCK_REPLIES) + (" Here's a nudge: " + problem["hints"][min(hints_used, 2)] + " [[HINT]]"
                                                        if "help" in text.lower() or "stuck" in text.lower() else "")
                for word in re.findall(r"\S+\s*", reply):
                    time.sleep(0.03)
                    piece = filt.feed(word)
                    if piece:
                        full.append(piece)
                        yield sse("delta", {"t": piece})
            else:
                with claude().messages.stream(
                    model=CLAUDE_MODEL, max_tokens=700, system=system, messages=api_messages,
                ) as stream:
                    for chunk in stream.text_stream:
                        piece = filt.feed(chunk)
                        if piece:
                            full.append(piece)
                            yield sse("delta", {"t": piece})
            tail = filt.flush()
            if tail:
                full.append(tail)
                yield sse("delta", {"t": tail})
        except Exception as exc:  # network or API error: don't consume the turn
            logger.exception("Claude call failed: %s", exc)
            yield sse("error", {"message": "The tutor lost their train of thought. Send that again."})
            return

        reply_text = "".join(full).strip()
        if "HINT" in filt.tags:
            hints_used = min(hints_used + 1, len(problem["hints"]))
        ended = "END" in filt.tags or final_turn
        messages.append({"role": "assistant", "content": reply_text, "hint": "HINT" in filt.tags})
        # `AND turns=?` so two tabs answering at once cannot both write: the
        # second finds the count already moved and its reply is dropped
        # rather than overwriting the first one's transcript.
        with get_db() as db:
            cur = db.execute(
                "UPDATE interviews SET messages=?, turns=?, hints_used=?, status=?, "
                "ended_at=CASE WHEN ? THEN NOW() ELSE ended_at END "
                "WHERE id=? AND turns=?",
                (json.dumps(messages), turns, hints_used, "ended" if ended else "live",
                 ended, iid, prior_turns))
            written = cur.rowcount == 1
        if not written:
            yield sse("error", {"message": "This interview moved on in another tab. Reload to catch up."})
            return
        yield sse("done", {"hints_used": hints_used, "ended": ended, "turns_left": max(0, turns_left)})

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def clamp_report(rep):
    verdicts = ["Strong", "Promising", "Borderline", "Not yet"]
    out = {
        "verdict": rep.get("verdict") if rep.get("verdict") in verdicts else "Borderline",
        "headline": str(rep.get("headline", ""))[:300],
        "scores": {},
        "strengths": [str(s)[:300] for s in (rep.get("strengths") or [])][:3],
        "improvements": [str(s)[:300] for s in (rep.get("improvements") or [])][:3],
        "best_moment": None,
        "model_approach": str(rep.get("model_approach", ""))[:900],
        "practise_next": str(rep.get("practise_next", ""))[:300],
    }
    for k in ["reasoning", "communication", "hint_response", "fluency"]:
        try:
            out["scores"][k] = max(1, min(10, int(round(float((rep.get("scores") or {}).get(k, 5))))))
        except (TypeError, ValueError):
            out["scores"][k] = 5
    bm = rep.get("best_moment") or {}
    if isinstance(bm, dict) and bm.get("quote"):
        out["best_moment"] = {"quote": str(bm["quote"])[:200], "why": str(bm.get("why", ""))[:300]}
    return out


@interview.route("/api/<iid>/finish", methods=["POST"])
@login_required
def finish(iid):
    if rate_limited("finish", 6):
        return jsonify(error="Slow down a little and try again."), 429
    with get_db() as db:
        row = load_interview(db, iid)
        duration = db.execute(
            "SELECT GREATEST(1, ROUND(EXTRACT(EPOCH FROM NOW() - created_at) / 60))::int AS m "
            "FROM interviews WHERE id=?", (iid,)).fetchone()["m"]
    if row["report"]:
        return jsonify(url=url_for("interview.report", iid=iid))
    messages = json.loads(row["messages"])
    candidate_turns = [m for m in messages if m["role"] == "user"]
    if not candidate_turns:
        return jsonify(error="Say something to the tutor first. There's nothing to give feedback on yet."), 400

    problem = bank.get_problem(row["problem_id"])

    if mock_ai():
        rep = {
            "verdict": "Promising",
            "headline": "You engaged well and kept talking, but you leaned on hints for the key step.",
            "scores": {"reasoning": 6, "communication": 7, "hint_response": 6, "fluency": 5},
            "strengths": ["You thought out loud the whole way through.", "You tried small cases before generalising."],
            "improvements": ["Justify each step before moving on.", "When stuck, try a simpler version of the problem yourself before asking."],
            "best_moment": {"quote": candidate_turns[-1]["content"][:120] or "(showed working)", "why": "You committed to an idea and tested it."},
            "model_approach": problem["solution"],
            "practise_next": "Practise explaining a full solution out loud in under two minutes.",
        }
    else:
        try:
            resp = claude().messages.create(
                model=REPORT_MODEL, max_tokens=1500, system=REPORT_INSTRUCTIONS,
                messages=[{"role": "user", "content": report_user_message(problem, messages, row["hints_used"], duration)}],
            )
            raw = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
            m = re.search(r"\{.*\}", raw, re.S)
            rep = json.loads(m.group(0)) if m else {}
        except Exception as exc:
            current_app.logger.exception("Report failed: %s", exc)
            return jsonify(error="The report didn't generate. Try again in a moment; your interview is saved."), 502

    rep = clamp_report(rep)
    rep["duration_min"] = duration
    rep["hints_used"] = row["hints_used"]
    with get_db() as db:
        db.execute(
            "UPDATE interviews SET report=?, status='reported', "
            "ended_at=COALESCE(ended_at, NOW()) WHERE id=? AND user_id=?",
            (json.dumps(rep), iid, current_user.id))
    _log("interview_report", current_user.id, rep["verdict"])
    return jsonify(url=url_for("interview.report", iid=iid))
