import os, io, json, re, secrets, hashlib
from datetime import date, datetime, timezone, timedelta
from functools import wraps
from flask import (Flask, render_template, request, redirect, url_for,
                   flash, jsonify, session, send_from_directory, send_file,
                   abort)
from flask_login import (LoginManager, UserMixin, login_user, logout_user,
                         login_required, current_user)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix
from urllib.parse import urlunsplit
import psycopg
import stripe

from paper_templates import (TEMPLATES, get_paper_info, get_topics, all_combos,
                             all_qualifications, available_levels,
                             qualification_level, paper_options, has_options,
                             top_grade, display_name, DEFAULT_LEVEL, is_graded)
from seed_boundaries import seed_boundaries
import revision
from prescription import WEAK_THRESHOLD
from mailer import send_email, MAIL_ENABLED
from prediction import predict as predict_grade
from prescription import (prescribe, topic_stats, rank_topics,
                          RECENCY_WINDOW as PRESCRIPTION_RECENCY_WINDOW)
from auth import requires_admin, requires_pro, user_is_pro
import sharecards
import peak_advice
import nationalmock

import json as _json

# ── Config ───────────────────────────────────────────────────────────────────

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(32))

# ── Canonical host & HTTPS ───────────────────────────────────────────────────
# Railway terminates TLS at its edge and forwards plain HTTP, so without
# ProxyFix every _external url_for() (Stripe success/cancel URLs included)
# comes out as http:// and request.scheme lies about the real connection.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

# Unset locally -> canonical redirect and secure cookies are both off, so
# http://127.0.0.1:5000 still works. Set on Railway to "telosapp.co.uk".
CANONICAL_HOST = os.environ.get("CANONICAL_HOST", "").strip()

# Railway sets this automatically on every deploy. Drives the service worker
# cache name (Phase 2.5b) so a deploy always evicts the previous cache instead
# of relying on someone to bump a version by hand.
SW_CACHE_VERSION = os.environ.get("RAILWAY_GIT_COMMIT_SHA", "dev")[:12]

app.config.update(
    PREFERRED_URL_SCHEME="https",
    SESSION_COOKIE_SECURE=bool(CANONICAL_HOST),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

stripe.api_key = os.environ.get("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
STRIPE_ENABLED = bool(stripe.api_key)


def stripe_customer_for(user):
    """The user's Stripe customer in the current mode, creating one if needed.

    A stored id can be stale: customers created before Stripe went live
    (2026-08-28) exist only in test mode, and every live checkout for them
    failed with "No such customer". Checked on each checkout and replaced if
    Stripe no longer knows it (or it was deleted), so the next purchase works.
    """
    cid = user.stripe_customer_id
    if cid:
        try:
            cust = stripe.Customer.retrieve(cid)
            if not getattr(cust, "deleted", False):
                return cid
        except stripe.error.InvalidRequestError as exc:
            if getattr(exc, "code", None) != "resource_missing":
                raise
        app.logger.warning("Stripe customer %s for user %s is missing in this mode; "
                           "creating a new one", cid, user.id)
    cust = stripe.Customer.create(email=user.email, metadata={"user_id": user.id})
    with get_db() as db:
        db.execute("UPDATE users SET stripe_customer_id=? WHERE id=?", (cust.id, user.id))
    user.stripe_customer_id = cust.id
    return cust.id

# Legacy £2/month. Kept active forever for the handful of people already on it —
# nobody is migrated or cancelled. STRIPE_PRICE_ID is the old variable name.
STRIPE_PRICE_LEGACY  = os.environ.get("STRIPE_PRICE_LEGACY") or os.environ.get("STRIPE_PRICE_ID", "")
STRIPE_PRICE_MONTHLY = os.environ.get("STRIPE_PRICE_MONTHLY", "")
STRIPE_PRICE_ANNUAL  = os.environ.get("STRIPE_PRICE_ANNUAL", "")

# ── Pricing ───────────────────────────────────────────────────────────────────
# One source of truth. Templates read from here — never hardcode a price in a
# template, or the day you change it you'll miss one.
#
# Why £29 annual is pushed: A-level revision collapses in June when Year 13
# finish, so monthly billing gets ~7 payments then permanent churn. Annual
# captures the whole cycle up front. And the 20p fixed Stripe fee is why £2
# never worked — it ate ~14% of every payment; at £29/year you keep ~98%.
PRICING = {
    "month": {
        "key": "month",
        "price_id": STRIPE_PRICE_MONTHLY,
        "amount_pence": 499,
        "label": "£4.99",
        "period": "per month",
        "sub": "Billed monthly. Cancel any time.",
    },
    "year": {
        "key": "year",
        "price_id": STRIPE_PRICE_ANNUAL,
        "amount_pence": 3999,
        "label": "£39.99",
        "period": "per year",
        # 4.99 x 12 = 59.88, so the saving is 19.89 — "£20" rounded, and
        # 39.99 / 12 = 3.3325. Both figures are derived below rather than
        # trusted: a price that disagrees with its own arithmetic is the kind
        # of thing nobody notices until a customer does.
        "sub": "That's £3.33/month — save £20 vs monthly.",
        "recommended": True,
    },
    "legacy": {
        "key": "legacy",
        "price_id": STRIPE_PRICE_LEGACY,
        "amount_pence": 200,
        "label": "£2",
        "period": "per month",
        "sub": "Legacy price — kept for existing subscribers.",
        "hidden": True,
    },
}
DEFAULT_INTERVAL = "year"     # annual is preselected on purpose

# Free trial, in days. A card is taken up front and charged automatically when
# the trial ends, which is the arrangement that has to be stated plainly rather
# than buried — see the copy on /subscription and the landing page.
#
# Seven, not five, and the reason is worth keeping: Stripe sends its
# trial-ending reminder email only for trials of seven days or more. At five a
# customer got no warning before the charge. This is the difference between a
# renewal someone expected and a chargeback.
#
# Entitlement already handles it: Stripe reports the subscription as `trialing`,
# and both user_is_pro() and _apply_subscription() have always counted that as
# paying. Nothing else needed changing to make a trial grant Pro.
TRIAL_DAYS = 7

# Where the landing page's tutoring section sends a "book a free call". The
# default is the address the tutoring goes to, so the page works from a clean
# checkout with nothing configured. Still an environment variable, so it can be
# repointed without a deploy.
TUTORING_EMAIL = os.environ.get("TUTORING_EMAIL", "tutor.telos@gmail.com")
# The TikTok account the question banks are made for. Shown on the landing
# page so a viewer who arrives from a video can tell they are in the right
# place before they read anything else.
TIKTOK_HANDLE = os.environ.get("TIKTOK_HANDLE", "@vini_noesis")

# ── Legal ─────────────────────────────────────────────────────────────────────
#
# The terms name whoever is contracting with the student, and a sole trader
# contracts under their own name. There is no sensible default for that, and a
# wrong one would be worse than an obvious placeholder — so the placeholder is
# deliberately conspicuous, and test_legal.py fails the suite if the deployed
# environment has not set it.
LEGAL_NAME  = os.environ.get("LEGAL_NAME",  "[FULL LEGAL NAME — set LEGAL_NAME]")
LEGAL_EMAIL = os.environ.get("LEGAL_EMAIL", TUTORING_EMAIL)

# The date shown as "last updated" on both documents. A hardcoded date rather
# than today() on purpose: these pages must state when the TERMS last changed,
# not when the page was rendered. A policy that redates itself every morning
# tells a reader nothing and quietly destroys the audit trail of what they
# agreed to. Change it by hand, in the same commit that changes the wording.
LEGAL_UPDATED = "26 October 2026"

STORAGE_DIR   = os.environ.get("STORAGE_DIR", os.path.join(os.path.dirname(__file__), "storage"))
UPLOAD_FOLDER = os.path.join(STORAGE_DIR, "uploads")   # question-bank files
MOCK_FOLDER   = os.path.join(STORAGE_DIR, "mocks")     # purchasable mock papers
ALLOWED_EXT   = {"pdf", "png", "jpg", "jpeg"}
MAX_UPLOAD_MB = 50
FREE_UPLOAD_LIMIT = 10   # free plan upload cap; Pro is unlimited
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(MOCK_FOLDER, exist_ok=True)

# ── Pricing table (data-driven; later phases flip coming_soon -> live) ─────────
# NB: prices themselves are handled in Phase 5. This only drives the feature
# columns so no feature ever appears in both Free and Pro.
PRICING_FEATURES = {
    "free": [
        {"label": "Paper tracking (unlimited)"},
        {"label": "Per-question mark entry"},
        {"label": "Basic heatmap"},
        {"label": "File uploads (10 max)"},
        {"label": "A free taste of Pro Zone: Peak Advice Vol 1, a monthly note "
                  "and a TMUA challenge question"},
    ],
    # `coming_soon` must track what has actually shipped, and nothing in this
    # list carries it any more. Predicted grade shipped in Phase 3 and the
    # next-three-questions prescription in Phase 4; stats and topic analytics
    # are live too, and /stats is Pro-gated so that claim is true rather than
    # aspirational. The spaced repetition queue was removed from the offer
    # rather than left flagged — a "soon" that never arrives is worse than an
    # absence.
    "pro": [
        {"label": "Everything in Free"},
        {"label": "Predicted grade + marks to next boundary"},
        {"label": "Your next 3 questions"},
        {"label": "Full stats & topic analytics"},
        {"label": "Pro Zone: every Peak Advice volume, monthly notes and resources"},
        {"label": "Every TMUA & ESAT mock paper"},
        {"label": "Every question bank, free (TMUA & ESAT mixed mocks and topic sets)"},
        {"label": "Unlimited file uploads"},
        {"label": "Pro badge"},
    ],
}

# ── Navigation ───────────────────────────────────────────────────────────────
# One structure drives BOTH layouts — the phone's bottom tab bar (primary
# items) and the sidebar (everything) — so the two can't drift apart.
#   primary : shows in the mobile tab bar. Exactly 4: the bar has five slots
#             and the middle one is the gold "Mark a paper" button.
#   section : None for the four primary items, which sit under the switcher
#             with no heading; otherwise the sidebar heading.
#   match   : endpoints that light this item up as active.
# Order matters twice over: the sidebar emits a heading whenever the section
# changes, so items must stay contiguous by section, and `primary` picks the
# four phone tabs. Telos 2.0 (2026-11-30): five groups became four tabs plus
# "Exam mode". Telos Interview is not an item at all — the Papers/Interview
# switcher is the door, on every width. Everything not primary lives in the
# phone's menu sheet, opened from the top bar.
NAV_ITEMS = [
    {"endpoint": "dashboard",     "label": "Today",          "short": "Today",
     "icon": "today",    "primary": True,  "section": None,
     "match": ("dashboard",)},
    {"endpoint": "papers",        "label": "Papers",         "short": "Papers",
     "icon": "grid",     "primary": True,  "section": None,
     "match": ("papers", "add_paper", "edit_paper", "enter_marks")},
    {"endpoint": "heatmap",       "label": "Insights",       "short": "Insights",
     "icon": "insights", "primary": True,  "section": None,
     "match": ("heatmap", "stats")},
    {"endpoint": "revise",        "label": "Practice",       "short": "Practice",
     "icon": "practice", "primary": True,  "section": None, "badge": "due",
     "match": ("revise",)},
    # ── Exam mode ──
    {"endpoint": "exam.index",    "label": "TMUA & ESAT mocks", "short": "Exam",
     "icon": "clock",    "primary": False, "section": "Exam mode",
     "match": ("exam.index", "exam.start", "exam.player", "exam.results",
               "exam.buy", "exam.buy_success")},
    {"endpoint": "exam.tracking", "label": "Admissions papers", "short": "Tests",
     "icon": "atom",     "primary": False, "section": "Exam mode",
     "match": ("exam.tracking", "exam.test_papers", "exam.log_paper",
               "exam.tag_admissions_topics")},
    {"endpoint": "mocks",         "label": "Mock papers",    "short": "Mocks",
     "icon": "file",     "primary": False, "section": "Exam mode",
     "match": ("mocks",)},
    {"endpoint": "bank",          "label": "Question bank",  "short": "Bank",
     "icon": "database", "primary": False, "section": "Exam mode",
     "match": ("bank", "upload_file", "tag_upload")},
    # Pro Zone opens for everyone (pro_zone.py): its landing page is "Try one
    # free", and its three tabs drop down beneath it in the sidebar while you
    # are inside it. The lock stays on the item for free accounts.
    {"endpoint": "pro.index",     "label": "Pro Zone",       "short": "Pro",
     "icon": "star",     "primary": False, "section": "Exam mode", "pro": True,
     "badge": "peak",
     "children": [
         {"endpoint": "peak_advice.library", "label": "Peak Advice", "badge": "peak",
          "match": ("peak_advice.library", "peak_advice.viewer")},
         {"endpoint": "pro.notes", "label": "Monthly notes", "match": ("pro.notes",)},
         {"endpoint": "pro.resources", "label": "Resources", "match": ("pro.resources",)},
     ],
     "match": ("pro.index", "pro.notes", "pro.resources",
               "peak_advice.library", "peak_advice.viewer")},
    # ── Account ──
    {"endpoint": "subjects",      "label": "Subjects",       "short": "Subjects",
     "icon": "book",     "primary": False, "section": "Account",
     "match": ("subjects", "onboarding")},
    {"endpoint": "subscription",  "label": "Subscription",   "short": "Plan",
     "icon": "card",     "primary": False, "section": "Account",
     "match": ("subscription",)},
    {"endpoint": "boundaries",    "label": "Boundaries",     "short": "Bounds",
     "icon": "pulse",    "primary": False, "section": "Account", "admin": True,
     "match": ("boundaries",)},
    {"endpoint": "admin_content", "label": "Manage Content", "short": "Content",
     "icon": "pencil",   "primary": False, "section": "Account", "admin": True,
     "match": ("admin_content",)},
    {"endpoint": "admin_mocks",   "label": "Manage Mocks",   "short": "Mocks",
     "icon": "tag",      "primary": False, "section": "Account", "admin": True,
     "match": ("admin_mocks",)},
    {"endpoint": "exam.admin_admissions_papers", "label": "Admissions Papers",
     "short": "Papers",
     "icon": "file",     "primary": False, "section": "Account", "admin": True,
     "match": ("exam.admin_admissions_papers",)},
    {"endpoint": "peak_advice.admin", "label": "Peak Advice queue",
     "short": "Advice",
     "icon": "clock",    "primary": False, "section": "Account", "admin": True,
     "match": ("peak_advice.admin",)},
]

app.jinja_env.globals["NAV_ITEMS"] = NAV_ITEMS
app.jinja_env.globals["TIKTOK_HANDLE"] = TIKTOK_HANDLE

DB_PATH = os.path.join(os.path.dirname(__file__), "telos.db")


@app.context_processor
def nav_context():
    """Admin-filtered nav for both layouts, plus the Pro flag the templates use.

    `is_pro_user` deliberately reads current_user.is_premium rather than the
    Phase 2 `is_pro` Jinja global — Phase 2 is parked on its own branch, and
    the nav must not depend on it to render.
    """
    if not current_user.is_authenticated:
        return {"nav_visible": [], "is_pro_user": False, "papers_count": 0}
    is_admin = bool(getattr(current_user, "is_admin", False))
    is_pro = bool(getattr(current_user, "is_premium", False))
    n = paper_count(current_user.id)
    return {
        "nav_visible": [i for i in NAV_ITEMS if not i.get("admin") or is_admin],
        "is_pro_user": is_pro,
        # The Practice badge. /revise is Pro-only, so a free account has no
        # queue to count and costs no query. Memoised: the dashboard reads the
        # same number, and a page must not pay for it twice.
        "nav_due": revision_due_count(current_user.id) if is_pro else 0,
        # The Peak Advice NEW pill: a volume out in the last 7 days that this
        # account has not opened. One statement, shared with the Today card.
        "nav_peak_new": peak_advice.nav_status(current_user.id)[0],
        # Drives the Phase 2.5c install-prompt trigger — show it right after
        # the third paper, once they've seen the value.
        "papers_count": n,
    }

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Please log in to continue."


def canonical_url(path=None):
    """Absolute URL for `path` (default: the current request) on the canonical
    host. Falls back to the request's own host when CANONICAL_HOST is unset."""
    path = path if path is not None else request.path
    if not CANONICAL_HOST:
        return request.url_root.rstrip("/") + path
    return urlunsplit(("https", CANONICAL_HOST, path, "", ""))


app.jinja_env.globals["canonical_url"] = canonical_url
# UK local times, formatted from the *_local columns Postgres already
# converted. See nationalmock.fmt_time for why the conversion is not done here.
app.jinja_env.filters["uk_time"] = nationalmock.fmt_time
app.jinja_env.filters["uk_date"] = nationalmock.fmt_date
app.jinja_env.filters["uk_when"] = nationalmock.fmt_when


@app.before_request
def _force_canonical_host():
    """301 to one hostname over https — www and the old *.up.railway.app host
    both fold into CANONICAL_HOST. Two hostnames serving the same content
    splits SEO and breaks the PWA scope in Phase 2.5.

    Only GET/HEAD are redirected: a 301 on POST makes clients drop the body and
    re-issue as GET, which would silently break the Stripe webhook if its
    endpoint URL is ever stale. Those are answered on whatever host they hit.
    """
    if not CANONICAL_HOST or app.debug:
        return
    if request.method not in ("GET", "HEAD"):
        return
    if request.host.split(":")[0] == CANONICAL_HOST and request.scheme == "https":
        return
    return redirect(
        urlunsplit(("https", CANONICAL_HOST, request.path,
                    request.query_string.decode(), "")),
        301,
    )


@app.route("/favicon.ico")
def favicon():
    """Browsers ask for /favicon.ico whether or not a page links one; without
    this every first visit logged a 404 (Lighthouse best-practices)."""
    return send_from_directory(app.static_folder, "favicon.ico",
                               mimetype="image/vnd.microsoft.icon", max_age=604800)


@app.route("/robots.txt")
def robots_txt():
    body = "\n".join([
        "User-agent: *",
        "Disallow: /admin",
        "Disallow: /subscription/success",
        "Disallow: /subscription/webhook",
        "Disallow: /mocks/success",
        "Disallow: /papers",
        "Disallow: /heatmap",
        "Disallow: /stats",
        "Disallow: /bank",
        "",
        f"Sitemap: {canonical_url('/sitemap.xml')}",
        "",
    ])
    return app.response_class(body, mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap_xml():
    # Public pages only — everything else is behind @login_required, so listing
    # it would just feed crawlers a wall of redirects.
    pages = ["/", "/login", "/register", "/subscription", "/national-mock",
             "/practice-papers", "/interview"]
    urls = "".join(f"<url><loc>{canonical_url(p)}</loc></url>" for p in pages)
    body = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            f"{urls}</urlset>")
    return app.response_class(body, mimetype="application/xml")


@app.route("/offline")
def offline():
    """Cached shell fallback the service worker serves for failed navigations.
    Public and content-free by design — see TELOS_V2_ADDENDUM.md Phase 2.5b."""
    return render_template("offline.html")


@app.route("/terms")
def terms():
    """Terms of service. Public, and deliberately reachable without an account:
    somebody deciding whether to sign up has to be able to read what they would
    be agreeing to. Prices are passed in from PRICING rather than written into
    the template, so a repricing cannot leave this page lying."""
    import interview
    return render_template("terms.html", pricing=PRICING, trial_days=TRIAL_DAYS,
                           legal_name=LEGAL_NAME, legal_email=LEGAL_EMAIL,
                           legal_updated=LEGAL_UPDATED,
                           interview_passes={
                               k: dict(p, price=interview.fmt_price(p["price_pence"]))
                               for k, p in interview.PASSES.items()},
                           interview_daily=interview.PAID_DAILY_INTERVIEWS)


@app.route("/privacy")
def privacy():
    """Privacy policy. Public for the same reason, and additionally because a
    parent checking what their child's revision app collects should not have to
    create an account to find out."""
    return render_template("privacy.html", legal_name=LEGAL_NAME,
                           legal_email=LEGAL_EMAIL, legal_updated=LEGAL_UPDATED)


@app.route("/sw.js")
def service_worker():
    # Served from a Flask route (not /static/) so its default scope is "/",
    # matching manifest.webmanifest's scope. CACHE_VERSION is templated in
    # here rather than hand-bumped, so every deploy busts the old cache.
    resp = app.response_class(
        render_template("sw.js", cache_version=SW_CACHE_VERSION),
        mimetype="application/javascript",
    )
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.after_request
def _no_store_authenticated_html(resp):
    # A student's marks must never be served from a shared/cached copy on a
    # different session on the same device (e.g. a shared school iPad).
    if current_user.is_authenticated and resp.mimetype == "text/html":
        resp.headers["Cache-Control"] = "no-store"
    return resp

# Jinja2 filter so templates can parse stored JSON strings
@app.template_filter("from_json")
def from_json_filter(s):
    try:
        return _json.loads(s)
    except Exception:
        return []

# ── Database ──────────────────────────────────────────────────────────────────

from db import get_db


def init_db():
    # Schema is owned by migrate_to_postgres.py; init_db only seeds the
    # permanent grade-boundary reference data (idempotent, never overwrites).
    with get_db() as db:
        seed_boundaries(db)

# ── Auth model ────────────────────────────────────────────────────────────────

class User(UserMixin):
    def __init__(self, row):
        self.id = row["id"]
        self.email = row["email"]
        self.username = row["username"]
        self.subscription_status = row["subscription_status"]
        self.stripe_customer_id  = row["stripe_customer_id"]
        self.is_admin = bool(row["is_admin"])
        self.plan = row["plan"]
        self.plan_interval = row["plan_interval"]
        self.grandfathered = bool(row["grandfathered"])
        self.current_period_end = row["current_period_end"]

    @property
    def is_premium(self):
        return user_is_pro(self)


@login_manager.user_loader
def load_user(uid):
    with get_db() as db:
        row = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    return User(row) if row else None


@app.context_processor
def inject_globals():
    """Expose is_pro to every template so they can render locked states."""
    return {"is_pro": user_is_pro(current_user)}


# ── Access control ────────────────────────────────────────────────────────────
# requires_pro + user_is_pro now live in auth.py (single source of truth).

# requires_admin now lives in auth.py alongside requires_pro, so the exam
# blueprint can import it without a circular import back through app.py.


# ── Helpers ───────────────────────────────────────────────────────────────────

def allowed_file(fname):
    return "." in fname and fname.rsplit(".", 1)[1].lower() in ALLOWED_EXT


# Grade colours, warm-neutral palette. Kept in step with the --subj-* and
# status tokens in telos.css; templates read these rather than restating hexes.
# The ramp runs brass (top) through neutral to a muted rust, so a low grade is
# stated rather than alarmed — nothing here should look like a red error.
GRADE_COLOURS = {     # Telos 2.0: gold ink at the top, sage, then rust
    "A*": "#E8C352",   # gold, the accent itself
    "A":  "#CDB560",
    "B":  "#8FA878",   # sage
    "C":  "#A19F98",   # the muted grey: neither good news nor bad
    "D":  "#D08F45",
    "E":  "#D9806D",   # rust, lifted to 4.5:1 on the card
}


def get_grade(score, max_marks, a_star=None, a=None, b=None, c=None, top="A*"):
    """A letter grade and its colour for one attempt.

    `top` is the highest grade this qualification awards. It matters for the
    percentage fallback below: with no boundary row at all, a_star is None
    whether the qualification has no A* or simply has no data, and those two
    cases are not the same. An AS paper at 92% is an A — there is no A* on the
    certificate to give it.
    """
    if not score or not max_marks:
        return None, None
    pct = score / max_marks * 100
    if top == "A*" and a_star is not None and score >= a_star:
        return "A*", GRADE_COLOURS["A*"]
    if a is not None and score >= a:
        return "A", GRADE_COLOURS["A"]
    if b is not None and score >= b:
        return "B", GRADE_COLOURS["B"]
    if c is not None and score >= c:
        return "C", GRADE_COLOURS["C"]
    # percentage fallback
    if pct >= 90:
        return (("A*", GRADE_COLOURS["A*"]) if top == "A*"
                else ("A", GRADE_COLOURS["A"]))
    if pct >= 80: return "A",  GRADE_COLOURS["A"]
    if pct >= 70: return "B",  GRADE_COLOURS["B"]
    if pct >= 60: return "C",  GRADE_COLOURS["C"]
    if pct >= 50: return "D",  GRADE_COLOURS["D"]
    return "E", GRADE_COLOURS["E"]


# Exposed so the papers legend renders from the same source the cells do —
# previously the legend restated the hexes and could drift silently.
app.jinja_env.globals["GRADE_COLOURS"] = GRADE_COLOURS


def paper_matrix(user_id):
    """The paper completion matrix, limited to what this student studies.

    A student taking three subjects has no use for a grid of every subject in
    the catalogue, and the more the catalogue grows the worse that gets. Their
    chosen subjects drive it.

    Two deliberate fallbacks. A student who has chosen nothing yet sees
    everything, because an empty grid teaches them less than a full one. And a
    subject they have logged papers against is always included even if it is not
    currently ticked — work already done never disappears from the grid because
    of a settings change.
    """
    mine = subject_keys(user_id)
    with get_db() as db:
        done = db.execute(
            "SELECT subject, board, paper_code, year, id, score, max_marks "
            "FROM papers WHERE user_id=?", (user_id,)
        ).fetchall()
        boundaries = boundary_rows_for(db, user_id)

    done_map = {}
    for p in done:
        key = (p["subject"], p["board"], p["paper_code"], p["year"])
        done_map[key] = {"id": p["id"], "score": p["score"], "max_marks": p["max_marks"]}

    bnd_map = {}
    for b in boundaries:
        key = (b["subject"], b["board"], b["paper_code"], b["year"])
        bnd_map[key] = b

    # Subjects with logged work, so unticking a subject cannot hide it.
    logged = {(p["board"], p["subject"]) for p in done}
    show = (mine | logged) if mine else None

    matrix = []
    for board, subjects in TEMPLATES.items():
        for subject, data in subjects.items():
            if show is not None and (board, subject) not in show:
                continue
            # Optional papers the student does not sit are dropped, unless they
            # have logged one anyway — a paper with work against it always
            # stays visible.
            visible = visible_papers(user_id, board, subject)
            logged_codes = {p["paper_code"] for p in done
                            if p["board"] == board and p["subject"] == subject}
            rows = []
            for paper in data["papers"]:
                if paper["code"] not in visible and paper["code"] not in logged_codes:
                    continue
                cells = []
                for yr in data["years"]:
                    key   = (subject, board, paper["code"], yr)
                    bnd   = bnd_map.get(key)
                    entry = done_map.get(key)
                    if entry and entry["score"] is not None:
                        grade, color = get_grade(
                            entry["score"], entry["max_marks"],
                            bnd["a_star"]     if bnd else None,
                            bnd["a_boundary"] if bnd else None,
                            bnd["b_boundary"] if bnd else None,
                            bnd["c_boundary"] if bnd else None,
                            top=top_grade(qualification_level(board, subject)),
                        )
                        pct = round(entry["score"] / entry["max_marks"] * 100, 1)
                        cells.append({"year": yr, "done": True, "pct": pct,
                                      "grade": grade, "color": color, "id": entry["id"]})
                    elif entry:
                        cells.append({"year": yr, "done": True, "pct": None,
                                      "grade": None, "color": None, "id": entry["id"]})
                    else:
                        cells.append({"year": yr, "done": False})
                rows.append({"paper": paper, "cells": cells})
            matrix.append({
                "board": board, "subject": subject,
                "color": data["color"], "years": data["years"],
                "rows": rows,
            })
    return matrix

# ── Auth routes ───────────────────────────────────────────────────────────────

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        pw    = request.form["password"]
        with get_db() as db:
            row = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if row and check_password_hash(row["password_hash"], pw):
            login_user(User(row), remember=True)
            return redirect(request.args.get("next") or url_for("dashboard"))
        flash("Incorrect email or password.", "error")
    return render_template("login.html")


# Where to send a student after the subject picker, when they arrived on their
# way to something specific. A new account cannot go straight there — every
# screen but the picker is gated until they have chosen subjects — so the
# destination waits in the session instead of being lost. Only in-app paths are
# ever stored: an absolute URL here would make this an open redirect.
AFTER_SETUP = "after_setup"


def _remember_destination():
    nxt = request.args.get("next") or ""
    if nxt.startswith("/") and not nxt.startswith("//"):
        session[AFTER_SETUP] = nxt


def _destination_or(default_endpoint):
    nxt = session.pop(AFTER_SETUP, None)
    return nxt if nxt else url_for(default_endpoint)


@app.route("/register", methods=["GET", "POST"])
def register():
    _remember_destination()
    if current_user.is_authenticated:
        return redirect(url_for("onboarding"))
    if request.method == "POST":
        email    = request.form["email"].strip().lower()
        username = request.form["username"].strip()
        pw       = request.form["password"]
        if len(pw) < 8:
            flash("Password must be at least 8 characters.", "error")
            return render_template("register.html")
        try:
            with get_db() as db:
                # Attribution is written with the account rather than patched
                # on afterwards: a second statement could fail on its own and
                # leave a user whose source is lost, and the source is the one
                # number the whole launch is measured by.
                src_token = session.get(FIRST_TOUCH) or None
                signup_source, referred_by = _resolve_first_touch(db, src_token)
                code = nationalmock.new_code(
                    lambda c: db.execute(
                        "SELECT 1 FROM users WHERE referral_code=?",
                        (c,)).fetchone() is not None)
                uid = db.execute(
                    "INSERT INTO users (email, username, password_hash, "
                    "                   signup_source, referred_by, referral_code) "
                    "VALUES (?,?,?,?,?,?)",
                    (email, username, generate_password_hash(pw),
                     signup_source, referred_by, code)
                ).lastrowid
                row = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
            # Signed in on the spot rather than sent to the login form. They
            # chose that password a second ago, so asking them to type it again
            # proves nothing and costs a step — and a step is where people
            # leave, particularly the ones arriving from a video with one
            # specific thing in mind.
            login_user(User(row), remember=True)
            log_event("registered", uid, signup_source or "direct")
            flash("Account created.", "success")
            # Someone who signed up to practise an interview goes straight
            # back to it. The subject picker is for the past-paper tracker,
            # and _require_subject_setup still offers it the first time they
            # open that side of Telos.
            if (session.get(AFTER_SETUP) or "").startswith("/interview"):
                return redirect(session.pop(AFTER_SETUP))
            return redirect(url_for("onboarding"))
        except psycopg.errors.UniqueViolation:
            flash("That email is already registered.", "error")
    return render_template("register.html")


# ── Password reset ────────────────────────────────────────────────────────────

RESET_TTL_MINUTES = 60


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _issue_reset(db, user_id, ip=None):
    """Create a single-use reset token. Returns the RAW token (emailed once)."""
    raw = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(minutes=RESET_TTL_MINUTES)
    # Any earlier unused link becomes dead the moment a new one is asked for.
    db.execute("UPDATE password_resets SET used_at=NOW() "
               "WHERE user_id=? AND used_at IS NULL", (user_id,))
    db.execute("INSERT INTO password_resets (user_id, token_hash, expires_at, requested_ip) "
               "VALUES (?,?,?,?)", (user_id, _hash_token(raw), expires, ip))
    return raw


@app.route("/forgot", methods=["GET", "POST"])
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        with get_db() as db:
            row = db.execute("SELECT id, email, username FROM users WHERE email=?",
                             (email,)).fetchone()
            if row:
                raw = _issue_reset(db, row["id"], request.remote_addr)
                link = canonical_url(url_for("reset_password", token=raw))
                send_email(
                    row["email"],
                    "Reset your Telos password",
                    f"Hi {row['username']},\n\n"
                    f"Use this link to set a new password. It works once and "
                    f"expires in {RESET_TTL_MINUTES} minutes:\n\n{link}\n\n"
                    "If you didn't ask for this, you can ignore this email — "
                    "your password hasn't changed.\n",
                )
        # Deliberately identical whether or not the account exists, and whether
        # or not mail is configured. Anything else turns this into a way to
        # test which emails have Telos accounts.
        flash("If that email has an account, a reset link is on its way.", "success")
        return redirect(url_for("login"))

    return render_template("forgot.html")


@app.route("/reset/<token>", methods=["GET", "POST"])
def reset_password(token):
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    with get_db() as db:
        row = db.execute(
            "SELECT pr.id, pr.user_id FROM password_resets pr "
            "WHERE pr.token_hash=? AND pr.used_at IS NULL AND pr.expires_at > NOW()",
            (_hash_token(token),)
        ).fetchone()

    if not row:
        flash("That reset link has expired or already been used.", "error")
        return redirect(url_for("forgot_password"))

    if request.method == "POST":
        pw = request.form.get("password", "")
        if len(pw) < 8:
            flash("Password must be at least 8 characters.", "error")
            return render_template("reset.html", token=token)
        if pw != request.form.get("confirm", ""):
            flash("Those passwords don't match.", "error")
            return render_template("reset.html", token=token)

        with get_db() as db:
            # Re-check inside the write: the link may have been used since the
            # page was rendered.
            still = db.execute(
                "SELECT id FROM password_resets WHERE id=? AND used_at IS NULL "
                "AND expires_at > NOW()", (row["id"],)
            ).fetchone()
            if not still:
                flash("That reset link has expired or already been used.", "error")
                return redirect(url_for("forgot_password"))
            db.execute("UPDATE users SET password_hash=? WHERE id=?",
                       (generate_password_hash(pw), row["user_id"]))
            db.execute("UPDATE password_resets SET used_at=NOW() WHERE id=?", (row["id"],))

        flash("Password updated — you can log in now.", "success")
        return redirect(url_for("login"))

    return render_template("reset.html", token=token)


@app.route("/logout", methods=["GET", "POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))

# ── Dashboard ─────────────────────────────────────────────────────────────────

_CRITICAL_CSS = None


def landing_critical_css():
    """static/css/landing-critical.css, read once per process. Generated by
    scripts/build_critical_css.py; inlined into landing.html so the first
    screen paints before telos.css and landing.css load."""
    global _CRITICAL_CSS
    if _CRITICAL_CSS is None:
        with open(os.path.join(app.static_folder, "css", "landing-critical.css"),
                  encoding="utf-8") as f:
            _CRITICAL_CSS = f.read()
    return _CRITICAL_CSS


@app.route("/home")
def landing():
    """The landing page for everyone, signed in or not: where the Telos logo
    goes from the app and from Interview. Its canonical URL is "/", so search
    engines see one page."""
    return dashboard(force_landing=True)


@app.route("/")
def dashboard(force_landing=False):
    """The app for a signed-in student; the landing page for everyone else.

    `force_landing` is set only by /home, so the logo can take a signed-in
    student back to the landing page; "/" itself still opens Today.

    Not @login_required any more. "/" was already listed as a public page in
    sitemap.xml, and it answered crawlers and first-time visitors with a
    redirect to /login — a front door that asks who you are before telling you
    what the building is.
    """
    if force_landing or not current_user.is_authenticated:
        # Exam Mode is advertised with real papers and a real price, read from
        # the database rather than typed into the template. A landing page that
        # states a price the checkout does not charge is the specific mistake
        # the "never hardcode a price" rule exists to prevent.
        with get_db() as db:
            exam_papers = db.execute(
                "SELECT paper_code, family, module, title, series, "
                "       question_count, duration_sec, price_pence, "
                "       spec_version "
                "FROM exam_papers WHERE is_published "
                "ORDER BY family DESC, module, paper_code").fetchall()
            # The question banks, for the TikTok landing path. Same rule as
            # every other price on this page: read from the row, never typed
            # into the template.
            banks = db.execute(
                "SELECT id, title, subject, description, price_pence "
                "FROM mock_papers "
                "ORDER BY sort_order NULLS FIRST, price_pence, title").fetchall()
        # Free papers are counted, not filtered out. The old line dropped
        # zero-priced papers before taking the price set, so the moment Mock A
        # became free the page would have carried on announcing "£1 a paper"
        # — a false claim about the lead magnet, on the page the whole launch
        # points at.
        free_papers = [p for p in exam_papers if not p["price_pence"]]
        paid_prices = {p["price_pence"] for p in exam_papers if p["price_pence"]}
        prices = paid_prices
        bank_prices = [b["price_pence"] for b in banks if b["price_pence"]]
        bank_from = (f"£{min(bank_prices) // 100}"
                     if bank_prices and min(bank_prices) % 100 == 0
                     else (f"£{min(bank_prices) / 100:.2f}" if bank_prices
                           else None))
        return render_template(
            "landing.html",
            critical_css=landing_critical_css(),
            pricing=PRICING,
            trial_days=TRIAL_DAYS,
            tutoring_email=TUTORING_EMAIL,
            default_interval=DEFAULT_INTERVAL,
            pricing_features=PRICING_FEATURES,
            exam_papers=exam_papers,
            free_paper_count=len(free_papers),
            paid_price=(f"£{min(paid_prices) // 100}"
                        if paid_prices and min(paid_prices) % 100 == 0
                        else (f"£{min(paid_prices) / 100:.2f}" if paid_prices
                              else None)),
            banks=banks,
            bank_from=bank_from,
            tiktok_handle=TIKTOK_HANDLE,
            # Only quote a single price when every paper shares it. If they
            # ever differ, the page says nothing rather than something wrong.
            exam_price=(f"£{min(prices) // 100}" if len(prices) == 1
                        and min(prices) % 100 == 0 else
                        (f"£{min(prices) / 100:.2f}" if len(prices) == 1 else None)),
            exam_spec_version=(exam_papers[0]["spec_version"]
                               if exam_papers else "current"),
            coverage=landing_coverage(len(exam_papers)),
            interview_from=interview_from_price(),
            iv_banner=interview_season_banner(),
        )

    # Telos 2.0 "Today" (2026-11-30). One question above the fold: what to do
    # tonight. Everything else on the page explains why those three.
    is_pro = user_is_pro(current_user)
    total = paper_count(current_user.id)
    # Read from the cache — predictions are recomputed on write, never here.
    predictions = get_predictions(current_user.id) if is_pro else []
    # Prediction and prescription are the Pro half of the split: free gets
    # diagnosis, Pro gets prediction and prescription.
    prescriptions = build_prescriptions(current_user.id) if is_pro else None
    weak = weak_topics(current_user.id, limit=4)

    if prescriptions and prescriptions["ready"]:
        tonight = [_tonight_row(q) for q in prescriptions["picks"]]
    else:
        tonight = []
    minutes = sum(r["minutes"] for r in tonight if r["minutes"])

    return render_template(
        "dashboard.html",
        is_pro=is_pro, papers_logged=total,
        today=today_header(current_user.id, current_user.username),
        tonight=tonight, minutes=minutes, prescriptions=prescriptions,
        weak=weak, week=week_strip(current_user.id),
        where=where_you_are(current_user.id, predictions),
        interview_prompt=interview_teaser(),
        peak_new=peak_advice_card(current_user.id),
        shareable=share_options(current_user.id, predictions, total))


def peak_advice_card(user_id):
    """On the 1st-7th of a UK month, how many Peak Advice volumes came out
    this month (0 hides the card). Reuses the sidebar's memoised query.
    Pro only: a free account gets the Pro Zone taster card instead."""
    if not user_is_pro(current_user) or peak_advice.to_uk(peak_advice.now_utc()).day > 7:
        return 0
    return peak_advice.nav_status(user_id)[1]


# ── Landing: figures the page states as fact ─────────────────────────────────

def landing_coverage(mock_count):
    """The coverage strip under the landing hero. Counted, never typed: the
    README states the same figures and test_readme recounts them, so the page
    and the README cannot drift apart from the catalogue."""
    def read():
        with get_db() as db:
            return db.execute("SELECT COUNT(*) AS n FROM grade_boundaries").fetchone()["n"]
    boards = sorted({b for b, subs in TEMPLATES.items() for s_ in subs if is_graded(b, s_)})
    return {
        "qualifications": sum(len(subs) for subs in TEMPLATES.values()),
        "boundaries": int(_memo(("boundary_count",), read)),
        "boards": boards,
        "mocks": mock_count,
    }


def interview_season_banner():
    """The landing page's Interview banner, or None once the season is over.

    The only urgency it states is real: the season pass end date
    (interview.season_end(), from INTERVIEW_SEASON_END) and the days left
    until it. After that date the banner disappears rather than counting
    down to nothing.
    """
    try:
        import interview as _iv
        end = date.fromisoformat(_iv.season_end())
    except Exception:
        return None
    days = (end - datetime.now(timezone.utc).date()).days
    if days < 0:
        return None
    pro = current_user.is_authenticated and user_is_pro(current_user)
    return {"days": days, "end": f"{end.day} {end:%B}",
            "from_price": interview_from_price(),
            # Step 2 of the banner's offer: the Pro trial. Not shown to Pro
            # members; signed-in students go straight to the plans.
            "trial_days": None if pro else TRIAL_DAYS,
            "trial_url": (url_for("subscription", **{"from": "landing_banner"}) + "#plans"
                          if current_user.is_authenticated
                          else url_for("register") + "?plan=year")}


def interview_from_price():
    """'£9.99' — the cheapest Telos Interview pass, read from interview.PASSES,
    which is the only place Interview prices live."""
    try:
        import interview as _iv
        return _iv.fmt_price(min(p["price_pence"] for p in _iv.PASSES.values()))
    except Exception:
        return None


# ── Today: the pieces ─────────────────────────────────────────────────────────

# No per-question timing exists (papers.time_taken is whole-paper only), so the
# estimate is exam pace: A-level papers run at about 1.2 minutes a mark, and
# 1.5 leaves room to check. The brief suggested 4, which put three ordinary
# questions at over two hours — a headline that talks a student out of
# starting. Rounded to 5 minutes, because "about 37 minutes" is false precision.
MINUTES_PER_MARK = 1.5
WEEKLY_PAPER_TARGET = 4


def _tonight_row(q):
    try:
        marks = float(q.get("max_marks") or 0)
    except (TypeError, ValueError):
        marks = 0
    return {
        "title": q["topic"],
        "source": q.get("source") or "",
        "why": q.get("why") or "",
        "kind": q.get("kind"),
        "minutes": max(5, int(5 * round(marks * MINUTES_PER_MARK / 5))) if marks else None,
        "href": (url_for("enter_marks", pid=q["paper_id"]) if q.get("kind") == "redo"
                 else url_for("bank", topic=q["topic"])),
    }


def _tagged_marks(user_id):
    """Every topic-tagged question this student has marked. Memoised: the
    prescription engine and the weak-topic list both read it."""
    def read():
        with get_db() as db:
            return [dict(m) for m in db.execute(
                "SELECT q.topic, q.q_num, q.obtained, q.max_marks, q.paper_id, "
                "       p.year, p.paper_code, p.board, p.subject "
                "FROM question_marks q JOIN papers p ON p.id = q.paper_id "
                "WHERE p.user_id=? AND q.topic IS NOT NULL AND q.topic <> ''",
                (user_id,)
            ).fetchall()]
    return _memo(("tagged_marks", user_id), read)


def _recent_paper_ids(user_id):
    # Recency is measured in papers, newest first — same ordering as
    # recompute_predictions so the engines agree on what "recent" means.
    def read():
        with get_db() as db:
            return [r["id"] for r in db.execute(
                "SELECT id FROM papers WHERE user_id=? "
                "ORDER BY date_completed DESC, id DESC LIMIT ?",
                (user_id, PRESCRIPTION_RECENCY_WINDOW)
            ).fetchall()]
    return _memo(("recent_paper_ids", user_id), read)


def weak_topics(user_id, limit=4):
    """Where marks are going: the same ranking the prescription engine uses,
    so the list and Tonight's three never disagree about what matters. Free
    as well as Pro — this is diagnosis, and diagnosis is the free half."""
    out = []
    for t in rank_topics(_tagged_marks(user_id), _recent_paper_ids(user_id),
                         limit=limit):
        pct = int(t["pct"])
        out.append({
            "topic": t["topic"], "pct": pct,
            "lost": t["marks_lost"], "questions": t["questions_seen"],
            # rust under half, gold under three quarters, sage above
            "tone": "low" if pct < 50 else ("mid" if pct < 75 else "high"),
        })
    return out


def today_header(user_id, username):
    """Greeting and date in UK time. Read from Postgres, not Python: Windows
    has no IANA zone database and requirements.txt does not carry tzdata."""
    def read():
        with get_db() as db:
            return db.execute(
                "SELECT NOW() AT TIME ZONE 'Europe/London' AS now_local").fetchone()["now_local"]
    now = _memo(("now_local",), read)
    part = ("Morning" if now.hour < 12 else "Afternoon" if now.hour < 18 else "Evening")
    return {"greeting": f"{part}, {username}.",
            "date": now.strftime("%A ") + str(now.day) + now.strftime(" %B")}


def week_strip(user_id):
    """Monday-to-Sunday ticks for the days a paper was logged, papers this
    week against the target, and the run of consecutive days up to today.

    A real streak, computed from papers.created_at — the share card's note
    that "nothing tracks consecutive days" was about a stored field, and this
    needs none. A day with no paper yet today does not break the run until
    the day is over."""
    with get_db() as db:
        row = db.execute(
            "SELECT (NOW() AT TIME ZONE 'Europe/London')::date AS today, "
            # papers.created_at is TEXT (it came across from SQLite), so it
            # is cast before it can be put into UK time.
            "  ARRAY(SELECT DISTINCT (created_at::timestamptz AT TIME ZONE 'Europe/London')::date "
            "        FROM papers WHERE user_id=? "
            "        AND created_at::timestamptz >= NOW() - INTERVAL '120 days') AS days, "
            "  (SELECT COUNT(*) FROM papers WHERE user_id=? AND "
            "   (created_at::timestamptz AT TIME ZONE 'Europe/London')::date >= "
            "   date_trunc('week', NOW() AT TIME ZONE 'Europe/London')::date) AS this_week",
            (user_id, user_id)).fetchone()
    today = row["today"]
    days = set(row["days"] or [])
    monday = today - timedelta(days=today.weekday())
    strip = []
    for i, label in enumerate("MTWTFSS"):
        d = monday + timedelta(days=i)
        strip.append({"label": label, "done": d in days, "future": d > today,
                      "today": d == today, "name": d.strftime("%A")})
    streak = 0
    d = today if today in days else today - timedelta(days=1)
    while d in days:
        streak += 1
        d -= timedelta(days=1)
    n = int(row["this_week"] or 0)
    return {"days": strip, "count": n, "target": WEEKLY_PAPER_TARGET,
            "pct": min(100, round(n / WEEKLY_PAPER_TARGET * 100)),
            "streak": streak, "marked_today": today in days}


def where_you_are(user_id, predictions):
    """One card per subject. With a prediction (Pro), the grade and a marker
    on a C-to-top ruler; without one, the card says what is missing rather
    than drawing a marker at an invented position."""
    by_key = {(p["subject"], p["board"]): p for p in predictions}
    out = []
    for s_ in subject_progress(user_id):
        # Admissions tests are tracked, never graded — a ruler would be a
        # grade by another name. They live on the Admissions tab.
        if not is_graded(s_["board"], s_["key"]):
            continue
        top = top_grade(qualification_level(s_["board"], s_["key"]))
        ticks = ["C", "B", "A", "A*"] if top == "A*" else ["C", "B", "A"]
        p = by_key.get((s_["key"], s_["board"]))
        card = {"subject": s_["subject"], "board": s_["board"], "level": s_["level"],
                "papers": s_["logged"], "ticks": ticks, "prediction": None}
        if p and p["predicted_grade"]:
            # grade_score runs C=3, B=4, A=5, A*=6 (prediction.boundary_ladder);
            # the ruler spans C to the top grade, so normalise across that.
            span = len(ticks) - 1
            pos = (float(p["grade_score"]) - 3.0) / span
            card["prediction"] = {
                "grade": p["predicted_grade"],
                "pos": round(max(0.0, min(1.0, pos)) * 100, 1),
                "next_grade": p["next_grade"],
                "marks_to_next": p["marks_to_next"],
                "confidence": p["confidence"],
                "estimated": p.get("estimated") if hasattr(p, "get") else None,
            }
        out.append(card)
    return out


def interview_teaser():
    """One real Telos Interview problem, rotating by day. Only plain-text
    prompts qualify: the card sets it in handwriting, which cannot carry LaTeX."""
    try:
        from interview_problems import PROBLEMS
    except Exception:
        return None
    plain = [q["prompt"] for q in PROBLEMS
             if "$" not in q.get("prompt", "") and len(q.get("prompt", "")) <= 140]
    if not plain:
        return None
    return plain[date.today().toordinal() % len(plain)]


# ── Papers matrix ─────────────────────────────────────────────────────────────

@app.route("/papers")
@login_required
def papers():
    matrix = paper_matrix(current_user.id)
    return render_template("papers_list.html", matrix=matrix)

# ── Add / edit paper ──────────────────────────────────────────────────────────

@app.route("/papers/add", methods=["GET", "POST"])
@login_required
def add_paper():
    # Pre-fill from query params (coming from matrix click)
    pre = {
        "board":      request.args.get("board", ""),
        "subject":    request.args.get("subject", ""),
        "paper_code": request.args.get("paper_code", ""),
        "year":       request.args.get("year", ""),
    }
    if pre["board"] and pre["subject"] and pre["paper_code"]:
        info = get_paper_info(pre["board"], pre["subject"], pre["paper_code"])
        if info:
            pre["max_marks"] = info["max_marks"]
            pre["topics"] = get_topics(pre["board"], pre["subject"], pre["paper_code"])
    else:
        pre["topics"] = []
        pre["max_marks"] = ""

    if request.method == "POST":
        board      = request.form["board"]
        subject    = request.form["subject"]
        paper_code = request.form["paper_code"]
        year       = request.form["year"]
        series     = request.form.get("series", "June")
        max_marks  = float(request.form["max_marks"])
        date_done  = request.form.get("date_completed") or datetime.now().strftime("%Y-%m-%d")
        time_taken = request.form.get("time_taken") or None
        weak       = request.form.get("weak_topics", "").strip()
        notes      = request.form.get("notes", "").strip()

        # Parse per-question marks
        q_nums  = request.form.getlist("q_num[]")
        q_got   = request.form.getlist("q_obtained[]")
        q_max   = request.form.getlist("q_max[]")
        q_topic = request.form.getlist("q_topic[]")

        score = None
        qmarks = []
        if q_nums and any(v.strip() for v in q_got):
            total = 0.0
            for qn, got, mx, tp in zip(q_nums, q_got, q_max, q_topic):
                try:
                    if got.strip():
                        g = float(got); m = float(mx) if mx.strip() else 0.0
                        total += g
                        qmarks.append((qn, g, m, tp))
                except ValueError:
                    pass
            score = total if qmarks else None
        else:
            raw = request.form.get("score_direct", "").strip()
            try:
                score = float(raw) if raw else None
            except ValueError:
                score = None

        with get_db() as db:
            cur = db.execute(
                """INSERT INTO papers
                   (user_id, subject, board, paper_code, year, series, score, max_marks,
                    date_completed, time_taken, weak_topics, notes)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (current_user.id, subject, board, paper_code, year, series,
                 score, max_marks, date_done,
                 int(time_taken) if time_taken else None, weak, notes)
            )
            paper_id = cur.lastrowid
            for qn, got, mx, tp in qmarks:
                db.execute(
                    "INSERT INTO question_marks (paper_id, q_num, obtained, max_marks, topic) "
                    "VALUES (?,?,?,?,?)",
                    (paper_id, qn, got, mx, tp or None)
                )

        recompute_predictions(current_user.id)
        flash("Paper logged.", "success")
        return redirect(url_for("papers"))

    return render_template("papers_entry.html", pre=pre, templates=TEMPLATES,
                           mode="add")


@app.route("/papers/<int:pid>/edit", methods=["GET", "POST"])
@login_required
def edit_paper(pid):
    with get_db() as db:
        paper = db.execute(
            "SELECT * FROM papers WHERE id=? AND user_id=?",
            (pid, current_user.id)
        ).fetchone()
        if not paper:
            abort(404)
        qmarks = db.execute(
            "SELECT * FROM question_marks WHERE paper_id=? ORDER BY id",
            (pid,)
        ).fetchall()

    if request.method == "POST":
        subject    = request.form["subject"]
        board      = request.form["board"]
        paper_code = request.form["paper_code"]
        year       = request.form["year"]
        series     = request.form.get("series", "June")
        max_marks  = float(request.form["max_marks"])
        date_done  = request.form.get("date_completed") or paper["date_completed"]
        time_taken = request.form.get("time_taken") or None
        weak       = request.form.get("weak_topics", "").strip()
        notes      = request.form.get("notes", "").strip()

        q_nums  = request.form.getlist("q_num[]")
        q_got   = request.form.getlist("q_obtained[]")
        q_max   = request.form.getlist("q_max[]")
        q_topic = request.form.getlist("q_topic[]")

        score  = None
        new_qm = []
        if q_nums and any(v.strip() for v in q_got):
            total = 0.0
            for qn, got, mx, tp in zip(q_nums, q_got, q_max, q_topic):
                try:
                    if got.strip():
                        g = float(got); m = float(mx) if mx.strip() else 0.0
                        total += g
                        new_qm.append((qn, g, m, tp))
                except ValueError:
                    pass
            score = total if new_qm else paper["score"]
        else:
            raw = request.form.get("score_direct", "").strip()
            try:
                score = float(raw) if raw else paper["score"]
            except ValueError:
                score = paper["score"]

        with get_db() as db:
            db.execute(
                """UPDATE papers SET subject=?,board=?,paper_code=?,year=?,series=?,
                   score=?,max_marks=?,date_completed=?,time_taken=?,weak_topics=?,notes=?
                   WHERE id=?""",
                (subject, board, paper_code, year, series, score, max_marks,
                 date_done, int(time_taken) if time_taken else None, weak, notes, pid)
            )
            db.execute("DELETE FROM question_marks WHERE paper_id=?", (pid,))
            for qn, got, mx, tp in new_qm:
                db.execute(
                    "INSERT INTO question_marks (paper_id, q_num, obtained, max_marks, topic) "
                    "VALUES (?,?,?,?,?)",
                    (pid, qn, got, mx, tp or None)
                )

        recompute_predictions(current_user.id)
        flash("Paper updated.", "success")
        return redirect(url_for("papers"))

    info = get_paper_info(paper["board"], paper["subject"], paper["paper_code"])
    pre = dict(paper)
    pre["topics"] = get_topics(paper["board"], paper["subject"], paper["paper_code"])
    pre["max_marks"] = paper["max_marks"]
    return render_template("papers_entry.html", pre=pre, paper=paper,
                           qmarks=qmarks, templates=TEMPLATES, mode="edit", pid=pid)


@app.route("/papers/<int:pid>/delete", methods=["POST"])
@login_required
def delete_paper(pid):
    with get_db() as db:
        db.execute("DELETE FROM papers WHERE id=? AND user_id=?",
                   (pid, current_user.id))
    recompute_predictions(current_user.id)
    flash("Paper deleted.", "success")
    return redirect(url_for("papers"))

# ── Heatmap ───────────────────────────────────────────────────────────────────

# ── Analytics ─────────────────────────────────────────────────────────────────

def log_event(event, user_id=None, detail=None):
    """Server-side only, no third-party tracker.

    Never allowed to break a request: if the insert fails, the user's checkout
    still goes through and we lose one analytics row.
    """
    try:
        with get_db() as db:
            db.execute(
                "INSERT INTO analytics_events (event, user_id, detail) VALUES (?,?,?)",
                (event, user_id, detail)
            )
    except Exception:
        app.logger.warning("analytics insert failed for %s", event, exc_info=True)


# ── Predicted grade ───────────────────────────────────────────────────────────

def recompute_predictions(user_id):
    """Recompute and cache this user's predictions. Called on every change to
    their papers or question marks — never on page load, so the dashboard costs
    a fixed number of queries no matter how many papers exist.

    Also the hook where the per-request memo is dropped, and where the revision
    queue is brought back in step. This is already the single place every paper
    and mark change funnels through, which is exactly why both belong here: a
    count memoised earlier in the same request cannot outlive the write, and a
    question that just dropped below the redo threshold is queued the moment it
    is entered rather than whenever someone next opens Revise.
    """
    _forget(("paper_count", user_id))
    _forget(("tagged_marks", user_id))
    _forget(("recent_paper_ids", user_id))
    try:
        sync_revision_queue(user_id)
    except Exception:
        # A queue that fails to update must never cost a student the mark they
        # just entered. Predictions and the save itself matter more.
        app.logger.exception("revision queue sync failed for user %s", user_id)
    with get_db() as db:
        papers = db.execute(
            "SELECT board, subject, paper_code, year, score, max_marks FROM papers "
            "WHERE user_id=? ORDER BY date_completed DESC, id DESC", (user_id,)
        ).fetchall()
        # The whole row, not a subset. This used to name four boundary columns
        # and stopped there, so the published D and E values loaded by
        # migrations 009-011 never reached the engine and every prediction
        # inferred them instead. It also dropped derived_from_course, which is
        # how a set says it was computed rather than published, and — worse for
        # SQA — dropped the published D, leaving boundary_ladder to infer an E
        # for a qualification graded A-D that has no E grade at all.
        bounds = boundary_rows_for(db, user_id)

    boundary_rows = [dict(b) for b in bounds]
    groups = {}
    for p in papers:
        groups.setdefault((p["board"], p["subject"]), []).append(dict(p))

    with get_db() as db:
        for (board, subject), attempts in groups.items():
            # An admissions test has no grade to predict. Without this the call
            # still behaves — every attempt is skipped for "no boundaries
            # available" and the result comes back not-ready — but it comes
            # back carrying "Log 2 more papers to unlock your predicted grade",
            # which is a promise that can never be kept for a 1-9 scale test.
            # Nothing renders that string today; this is so nothing can.
            if not is_graded(board, subject):
                db.execute("DELETE FROM grade_predictions WHERE user_id=? AND board=? "
                           "AND subject=?", (user_id, board, subject))
                continue
            result = predict_grade(attempts, boundary_rows)
            if not result.get("ready"):
                # Not enough data is a state, not a stale prediction to keep.
                db.execute("DELETE FROM grade_predictions WHERE user_id=? AND board=? "
                           "AND subject=?", (user_id, board, subject))
                continue
            # Snapshot before overwriting, but only when the number actually
            # moved. This fires on every mark save, so recording an identical
            # row each time would bury the real movements the dashboard wants
            # to diff against.
            prev = db.execute(
                "SELECT grade_score FROM grade_prediction_history "
                "WHERE user_id=? AND board=? AND subject=? "
                "ORDER BY recorded_at DESC LIMIT 1",
                (user_id, board, subject)
            ).fetchone()
            if prev is None or round(float(prev["grade_score"]), 3) != round(
                    float(result["grade_score"]), 3):
                db.execute(
                    "INSERT INTO grade_prediction_history "
                    "(user_id, board, subject, grade_score, predicted_grade, "
                    " confidence, sample_size) VALUES (?,?,?,?,?,?,?)",
                    (user_id, board, subject, result["grade_score"],
                     result["predicted_grade"], result["confidence"],
                     result["sample_size"])
                )

            db.execute(
                "INSERT INTO grade_predictions "
                "(user_id, board, subject, grade_score, predicted_grade, next_grade, "
                " marks_to_next, confidence, sample_size, estimated, computed_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,NOW()) "
                "ON CONFLICT (user_id, board, subject) DO UPDATE SET "
                " grade_score=EXCLUDED.grade_score, predicted_grade=EXCLUDED.predicted_grade, "
                " next_grade=EXCLUDED.next_grade, marks_to_next=EXCLUDED.marks_to_next, "
                " confidence=EXCLUDED.confidence, sample_size=EXCLUDED.sample_size, "
                " estimated=EXCLUDED.estimated, computed_at=NOW()",
                (user_id, board, subject, result["grade_score"], result["predicted_grade"],
                 result["next_grade"], result["marks_to_next"], result["confidence"],
                 result["sample_size"], result.get("estimated", False))
            )
        # Subjects the user no longer has papers for shouldn't linger.
        keep = list(groups.keys())
        if keep:
            placeholders = " OR ".join(["(board=? AND subject=?)"] * len(keep))
            params = [user_id] + [v for pair in keep for v in pair]
            db.execute(f"DELETE FROM grade_predictions WHERE user_id=? "
                       f"AND NOT ({placeholders})", tuple(params))
        else:
            db.execute("DELETE FROM grade_predictions WHERE user_id=?", (user_id,))


def get_predictions(user_id):
    with get_db() as db:
        return db.execute(
            "SELECT * FROM grade_predictions WHERE user_id=? ORDER BY subject",
            (user_id,)
        ).fetchall()


# ── Prescriptions — "your next 3 questions" (Phase 4) ────────────────────────

def build_prescriptions(user_id, limit=3):
    """Fetch this user's marks and question bank, then hand them to the engine.

    Unlike predictions this is computed on read rather than cached. Two reasons:
    it is bounded by one user's own tagged questions (tens of rows, not
    thousands), and it depends on the question bank as well as the marks, so a
    cache would need invalidating from the /bank tag and delete routes too —
    more places to forget than the work is worth. If the dashboard ever gets
    slow, cache it the way recompute_predictions() does.
    """
    marks = _tagged_marks(user_id)
    recent_ids = _recent_paper_ids(user_id)
    with get_db() as db:
        bank = db.execute(
            "SELECT q.id, q.q_num, q.topics, q.max_marks, q.upload_id, "
            "       u.year, u.paper_code, u.board, u.subject "
            "FROM question_bank q JOIN uploads u ON u.id = q.upload_id "
            "WHERE q.user_id=?",
            (user_id,)
        ).fetchall()

    bank_rows = []
    for q in bank:
        row = dict(q)
        # question_bank.topics is a JSON array written by /bank/<id>/tag.
        # Anything unparseable is treated as untagged rather than crashing the
        # dashboard.
        try:
            row["topics"] = json.loads(row["topics"]) if row["topics"] else []
        except (ValueError, TypeError):
            row["topics"] = []
        bank_rows.append(row)

    return prescribe(
        [dict(m) for m in marks],
        bank=bank_rows,
        recent_paper_ids=recent_ids,
        limit=limit,
    )


# ── Dashboard stat row (UI overhaul) ─────────────────────────────────────────

TREND_WINDOW_DAYS = 7


def dashboard_stats(user_id):
    """The four headline numbers, each with a weekly delta where the data
    supports one.

    A delta is None, not 0, when there is nothing to compare against. A new
    account has not "gained 0 papers this week" — it has no trend yet, and the
    template renders those two states differently.

    Nothing here is backfillable. `question_marks.created_at` and
    `grade_prediction_history` both begin at migration 005, so every delta
    reads None until a week of real activity accumulates after that ships.
    That is expected, not a bug.
    """
    w = int(TREND_WINDOW_DAYS)
    cutoff_date = (datetime.now(timezone.utc) - timedelta(days=w)).date().isoformat()

    with get_db() as db:
        papers_total = paper_count(user_id)
        # date_completed is TEXT holding an ISO date (written by an
        # <input type="date">), so a lexicographic compare is a date compare.
        papers_recent = db.execute(
            "SELECT COUNT(*) AS n FROM papers WHERE user_id=? "
            "AND date_completed IS NOT NULL AND date_completed >= ?",
            (user_id, cutoff_date)
        ).fetchone()["n"]

        # All three windows in one pass. These were three separate statements
        # over the same join, differing only by a date filter — so the same rows
        # were scanned three times and crossed the network three times for
        # numbers that come out of one scan. FILTER is standard Postgres and
        # keeps each window readable as its own expression.
        agg = db.execute(
            "SELECT COUNT(*) AS n_all, "
            "       COALESCE(SUM(q.obtained),0) AS got_all, "
            "       COALESCE(SUM(q.max_marks),0) AS mx_all, "
            "       COUNT(*) FILTER (WHERE q.created_at >= NOW() - INTERVAL '%d days')"
            "         AS n_this, "
            "       COALESCE(SUM(q.obtained) FILTER "
            "         (WHERE q.created_at >= NOW() - INTERVAL '%d days'),0) AS got_this, "
            "       COALESCE(SUM(q.max_marks) FILTER "
            "         (WHERE q.created_at >= NOW() - INTERVAL '%d days'),0) AS mx_this, "
            "       COUNT(*) FILTER (WHERE q.created_at >= NOW() - INTERVAL '%d days' "
            "         AND q.created_at < NOW() - INTERVAL '%d days') AS n_last, "
            "       COALESCE(SUM(q.obtained) FILTER "
            "         (WHERE q.created_at >= NOW() - INTERVAL '%d days' "
            "          AND q.created_at < NOW() - INTERVAL '%d days'),0) AS got_last, "
            "       COALESCE(SUM(q.max_marks) FILTER "
            "         (WHERE q.created_at >= NOW() - INTERVAL '%d days' "
            "          AND q.created_at < NOW() - INTERVAL '%d days'),0) AS mx_last "
            "FROM question_marks q JOIN papers p ON p.id=q.paper_id "
            "WHERE p.user_id=?"
            % (w, w, w, w * 2, w, w * 2, w, w * 2, w),
            (user_id,)
        ).fetchone()
        totals = {"n": agg["n_all"], "got": agg["got_all"], "mx": agg["mx_all"]}
        this_week = {"n": agg["n_this"], "got": agg["got_this"], "mx": agg["mx_this"]}
        last_week = {"n": agg["n_last"], "got": agg["got_last"], "mx": agg["mx_last"]}

        # One stat, but a student may have several subjects. Show the one they
        # have the most evidence for rather than an average across subjects,
        # which would be a number describing nobody.
        head = db.execute(
            "SELECT board, subject, grade_score, predicted_grade, confidence, "
            "       sample_size, next_grade, marks_to_next "
            "FROM grade_predictions WHERE user_id=? "
            "ORDER BY sample_size DESC, subject LIMIT 1",
            (user_id,)
        ).fetchone()

        past = None
        if head:
            past = db.execute(
                "SELECT grade_score, predicted_grade FROM grade_prediction_history "
                "WHERE user_id=? AND board=? AND subject=? "
                f"AND recorded_at < NOW() - INTERVAL '{w} days' "
                "ORDER BY recorded_at DESC LIMIT 1",
                (user_id, head["board"], head["subject"])
            ).fetchone()

    def _acc(row):
        mx = float(row["mx"] or 0)
        return (float(row["got"]) / mx * 100) if mx > 0 else None

    accuracy = _acc(totals)
    acc_now, acc_prev = _acc(this_week), _acc(last_week)
    # Only a real week-on-week comparison counts. One empty window means no
    # trend, not a 100-point swing.
    acc_delta = round(acc_now - acc_prev, 1) if (acc_now is not None
                                                 and acc_prev is not None) else None

    grade_delta_letters = grade_delta_points = None
    if head and past:
        cur_s, old_s = float(head["grade_score"]), float(past["grade_score"])
        grade_delta_points = round(cur_s - old_s, 2)
        # Grades floor to a letter, so a move from 4.9 to 5.1 is one grade even
        # though the score only moved 0.2.
        grade_delta_letters = int(cur_s) - int(old_s)

    return {
        "grade": {
            "value": head["predicted_grade"] if head else None,
            "subject": head["subject"] if head else None,
            "confidence": head["confidence"] if head else None,
            "delta_letters": grade_delta_letters,
            "delta_points": grade_delta_points,
            # Carried so the tile can pair the grade with the action. Phase 3
            # is explicit that a bare grade must never be shown — a prediction
            # with no next step is just anxiety — so this is not optional
            # decoration, it is the reason the number is allowed on screen.
            "next_grade": head["next_grade"] if head else None,
            "marks_to_next": head["marks_to_next"] if head else None,
        },
        "papers": {
            "value": int(papers_total),
            # This one needs no migration — date_completed always existed.
            "delta": int(papers_recent) if papers_total else None,
        },
        "questions": {
            "value": int(totals["n"]),
            "delta": int(this_week["n"]) if int(this_week["n"]) else None,
        },
        "accuracy": {
            "value": round(accuracy, 1) if accuracy is not None else None,
            "delta": acc_delta,
        },
    }


def subject_progress(user_id):
    """Per-subject coverage for the 'Your subjects' row.

    This student's subjects, not the catalogue's. It used to walk every entry
    in TEMPLATES, which was survivable when there were three qualifications and
    absurd at sixty — a student taking three A-levels was shown every subject on
    every board, at 0%, under a heading that said "Your subjects".

    A subject appears if the student chose it, or if they have papers logged
    against it. The second half matters: unticking a subject must never make
    logged work vanish, and the manage screen makes the same promise.

    "Complete" means papers logged against papers that exist in the template
    (every paper code x every year), which is the only completeness this app
    can actually measure. It is coverage, not mastery — a student can be 100%
    covered and still weak, which is what the heatmap is for.
    """
    with get_db() as db:
        rows = db.execute(
            "SELECT subject, board, COUNT(*) AS n FROM papers "
            "WHERE user_id=? GROUP BY subject, board", (user_id,)
        ).fetchall()
    logged = {(r["subject"], r["board"]): int(r["n"]) for r in rows}

    wanted = {(u["subject"], u["board"]) for u in get_user_subjects(user_id)}
    wanted |= set(logged)

    out = []
    for board, subjects in TEMPLATES.items():
        for subject, data in subjects.items():
            if (subject, board) not in wanted:
                continue
            # Only the papers this student actually sits. A Further Maths
            # student taking two of four options should not be measured against
            # the two they never sit.
            codes = visible_papers(user_id, board, subject)
            available = len(codes) * len(data["years"])
            done = logged.get((subject, board), 0)
            # Spec areas = distinct topics across the papers they sit.
            areas = {t for code, topics in data.get("topics", {}).items()
                     if code in codes for t in topics}
            out.append({
                "subject": data.get("name", subject),
                "key": subject,
                "board": board,
                "level": data.get("level", DEFAULT_LEVEL),
                "colour": data["color"],
                "logged": done,
                "available": available,
                # Logging more than the catalogue offers is possible — a paper
                # kept from an unticked option, say — and a bar past 100% would
                # overflow its track.
                "pct": min(100, round(done / available * 100)) if available else 0,
                "areas": len(areas),
            })
    out.sort(key=lambda s_: (s_["subject"], s_["level"], s_["board"]))
    return out


def recent_activity(user_id, limit=6):
    """Recent papers as a compact timeline, grouped by day.

    Deliberately papers only. question_marks has carried a timestamp since
    migration 005, but nothing before that date has one, so a per-question
    feed would show a cliff rather than a history.
    """
    with get_db() as db:
        rows = db.execute(
            "SELECT id, subject, board, paper_code, year, score, max_marks, "
            "       date_completed FROM papers WHERE user_id=? "
            "ORDER BY date_completed DESC NULLS LAST, id DESC LIMIT ?",
            (user_id, limit)
        ).fetchall()

    today = datetime.now(timezone.utc).date()
    groups = []
    for r in rows:
        raw = r["date_completed"]
        try:
            d = datetime.strptime(str(raw), "%Y-%m-%d").date() if raw else None
        except ValueError:
            d = None
        if d == today:
            label = "Today"
        elif d and (today - d).days == 1:
            label = "Yesterday"
        elif d:
            label = d.strftime("%-d %b") if os.name != "nt" else d.strftime("%d %b").lstrip("0")
        else:
            label = "Undated"

        pct = (round(float(r["score"]) / float(r["max_marks"]) * 100)
               if r["score"] is not None and r["max_marks"] else None)
        item = {
            "id": r["id"], "subject": r["subject"], "board": r["board"],
            "paper_code": r["paper_code"], "year": r["year"], "pct": pct,
        }
        if groups and groups[-1]["label"] == label:
            groups[-1]["items"].append(item)
        else:
            groups.append({"label": label, "items": [item]})
    return groups


def revision_due_count(user_id):
    """Due items in the spaced-repetition queue. The table exists from the
    Phase 1 migration but nothing writes to it until Phase 6, so this reads 0
    today and lights up on its own when that ships."""
    def read():
        with get_db() as db:
            row = db.execute(
                "SELECT COUNT(*) AS n FROM revision_queue "
                "WHERE user_id=? AND due_at <= NOW()", (user_id,)
            ).fetchone()
        return int(row["n"]) if row else 0
    # Per-request memo: the nav badge and the dashboard both ask. Every write
    # to revision_queue forgets it, so a page that grades a card and then
    # renders never shows the count from before the grade.
    return _memo(("revision_due", user_id), read)


# ── Mobile mark entry ─────────────────────────────────────────────────────────

def _own_paper(pid):
    with get_db() as db:
        paper = db.execute("SELECT * FROM papers WHERE id=? AND user_id=?",
                           (pid, current_user.id)).fetchone()
    if not paper:
        abort(404)
    return paper


def _paper_totals(db, pid):
    row = db.execute(
        "SELECT COALESCE(SUM(obtained),0) AS got, COALESCE(SUM(max_marks),0) AS mx, "
        "COUNT(*) AS n FROM question_marks WHERE paper_id=?", (pid,)
    ).fetchone()
    return float(row["got"]), float(row["mx"]), int(row["n"])


@app.route("/papers/<int:pid>/enter")
@login_required
def enter_marks(pid):
    """One-question-per-screen entry. Deliberately a separate flow from the
    desktop table in papers_entry.html rather than a shrunk version of it."""
    paper = _own_paper(pid)
    with get_db() as db:
        rows = db.execute(
            "SELECT q_num, obtained, max_marks, topic FROM question_marks "
            "WHERE paper_id=? ORDER BY id", (pid,)
        ).fetchall()
    questions = [{"n": r["q_num"], "obtained": r["obtained"],
                  "max": r["max_marks"], "topic": r["topic"]} for r in rows]
    topics = get_topics(paper["board"], paper["subject"], paper["paper_code"]) or []
    return render_template("papers_enter.html", paper=paper,
                           questions=questions, topics=topics)


@app.route("/papers/<int:pid>/questions/<q_num>", methods=["POST"])
@login_required
def save_question(pid, q_num):
    """Save ONE question, debounced from the client.

    Saving per paper instead would mean a dropped connection costs a student
    every mark they just entered, and they don't come back. `skip` deletes the
    row: question_marks.obtained is NOT NULL, so "unanswered" is the absence
    of a row, not a null in one.
    """
    _own_paper(pid)
    data = request.get_json(silent=True) or {}
    q_num = str(q_num).strip()[:16]
    if not q_num:
        return jsonify({"ok": False, "error": "bad question number"}), 400

    with get_db() as db:
        if data.get("skip"):
            db.execute("DELETE FROM question_marks WHERE paper_id=? AND q_num=?",
                       (pid, q_num))
        else:
            try:
                obtained = float(data.get("obtained"))
                max_marks = float(data.get("max_marks"))
            except (TypeError, ValueError):
                return jsonify({"ok": False, "error": "obtained and max_marks must be numbers"}), 400
            if max_marks <= 0 or obtained < 0 or obtained > max_marks:
                return jsonify({"ok": False, "error": "marks out of range"}), 400

            topic = (data.get("topic") or "").strip() or None
            existing = db.execute(
                "SELECT id FROM question_marks WHERE paper_id=? AND q_num=?",
                (pid, q_num)
            ).fetchone()
            if existing:
                db.execute(
                    "UPDATE question_marks SET obtained=?, max_marks=?, topic=? WHERE id=?",
                    (obtained, max_marks, topic, existing["id"])
                )
            else:
                db.execute(
                    "INSERT INTO question_marks (paper_id, q_num, obtained, max_marks, topic) "
                    "VALUES (?,?,?,?,?)",
                    (pid, q_num, obtained, max_marks, topic)
                )

        got, mx, n = _paper_totals(db, pid)
        # Keep the paper's headline score in step with its questions.
        db.execute("UPDATE papers SET score=? WHERE id=?",
                   (got if n else None, pid))

    # The paper's score just moved, so the cached prediction is stale.
    recompute_predictions(current_user.id)

    return jsonify({"ok": True, "total": got, "max_total": mx, "answered": n,
                    "pct": round(got / mx * 100, 1) if mx else None})


# ── Spaced repetition — Phase 6 ──────────────────────────────────────────────

def sync_revision_queue(user_id, paper_id=None):
    """Keep the queue in step with the marks a student has entered.

    Anything answered below the redo threshold joins it; anything no longer
    below it, and never yet reviewed, leaves. That second half matters because
    a mistyped mark — 2 where 20 was meant — would otherwise leave a question
    the student knows perfectly well in the queue for good. A question that HAS
    been reviewed keeps its place regardless: the review history says more
    about whether it is understood than one corrected number does.

    Idempotent by construction. The table's UNIQUE (user_id, source_type,
    source_id) means re-saving a paper can never reset a schedule that reviews
    have already moved.
    """
    scope = "AND q.paper_id=?" if paper_id else ""
    args = [user_id] + ([paper_id] if paper_id else [])

    with get_db() as db:
        rows = db.execute(
            "SELECT q.id, q.topic, q.obtained, q.max_marks "
            "FROM question_marks q JOIN papers p ON p.id = q.paper_id "
            "WHERE p.user_id=? AND q.max_marks > 0 " + scope,
            tuple(args)
        ).fetchall()

        weak, strong = [], []
        for r in rows:
            ratio = float(r["obtained"]) / float(r["max_marks"])
            (weak if ratio < WEAK_THRESHOLD else strong).append(r)

        for r in weak:
            db.execute(
                "INSERT INTO revision_queue "
                "(user_id, source_type, source_id, topic) VALUES (?,?,?,?) "
                "ON CONFLICT (user_id, source_type, source_id) DO NOTHING",
                (user_id, "attempt", r["id"], r["topic"]))

        for r in strong:
            db.execute(
                "DELETE FROM revision_queue WHERE user_id=? AND source_type='attempt' "
                "AND source_id=? AND last_reviewed_at IS NULL",
                (user_id, r["id"]))

    _forget(("revision_due", user_id))
    return len(weak)


def due_revision_items(user_id):
    """Everything due now, newest question first, with the paper it came from."""
    with get_db() as db:
        return [dict(r) for r in db.execute(
            "SELECT rq.id, rq.topic, rq.ease, rq.interval_days, rq.repetitions, "
            "       rq.due_at, rq.last_reviewed_at, "
            "       q.q_num, q.obtained, q.max_marks, "
            "       p.subject, p.board, p.paper_code, p.year "
            "FROM revision_queue rq "
            "JOIN question_marks q ON q.id = rq.source_id "
            "JOIN papers p ON p.id = q.paper_id "
            "WHERE rq.user_id=? AND rq.source_type='attempt' AND rq.due_at <= NOW() "
            "ORDER BY rq.due_at, q.id DESC",
            (user_id,)
        ).fetchall()]


@app.route("/revise")
@login_required
@requires_pro("Practice")
def revise():
    """The spaced repetition queue.

    Capped at revision.DAILY_CAP. An uncapped backlog after a week away is how
    people quit, so the queue shows the highest-priority items and says plainly
    how many it is holding back.

    Priority is the Phase 4 topic score, so the queue and "your next three
    questions" agree about what matters instead of offering a student two
    different answers to the same question.
    """
    sync_revision_queue(current_user.id)
    due = due_revision_items(current_user.id)

    scores = {}
    pres = build_prescriptions(current_user.id)
    for t in (pres or {}).get("topics", []):
        scores[t["topic"]] = t.get("priority", 0)

    shown, total = revision.cap_queue(
        due, priority_of=lambda it: scores.get(it["topic"], 0))

    return render_template(
        "revise.html",
        items=shown,
        total_due=total,
        message=revision.queue_message(len(shown), total),
        outcomes=revision.OUTCOMES,
        weak_threshold=WEAK_THRESHOLD,
    )


@app.route("/revise/<int:item_id>", methods=["POST"])
@login_required
@requires_pro("Practice")
def review_revision_item(item_id):
    """Record one review and reschedule it."""
    outcome = (request.form.get("outcome") or "").strip()
    if outcome not in revision.OUTCOMES:
        flash("That is not a review outcome.", "error")
        return redirect(url_for("revise"))

    with get_db() as db:
        row = db.execute(
            "SELECT * FROM revision_queue WHERE id=? AND user_id=?",
            (item_id, current_user.id)
        ).fetchone()
        if row is None:
            # Someone else's item, or one already gone. Say nothing about which.
            flash("That question is no longer in your queue.", "error")
            return redirect(url_for("revise"))

        nxt = revision.review(dict(row), outcome)
        db.execute(
            "UPDATE revision_queue SET repetitions=?, interval_days=?, ease=?, "
            "       last_reviewed_at=NOW(), "
            "       due_at = NOW() + (? || ' days')::interval "
            "WHERE id=? AND user_id=?",
            (nxt["repetitions"], nxt["interval_days"], nxt["ease"],
             str(nxt["interval_days"]), item_id, current_user.id))
    _forget(("revision_due", current_user.id))

    log_event("revision_reviewed", user_id=current_user.id, detail=outcome)
    return redirect(url_for("revise"))


@app.route("/heatmap")
@login_required
def heatmap():
    subject_filter = request.args.get("subject", "")
    board_filter   = request.args.get("board", "")
    code_filter    = request.args.get("code", "")

    with get_db() as db:
        papers_raw = db.execute(
            "SELECT p.*, STRING_AGG(q.q_num||':'||q.obtained||'/'||q.max_marks, '|') as qdata "
            "FROM papers p LEFT JOIN question_marks q ON q.paper_id=p.id "
            "WHERE p.user_id=? GROUP BY p.id ORDER BY p.year, p.series, p.paper_code",
            (current_user.id,)
        ).fetchall()

    # Build heatmap data per (board, subject, paper_code)
    heatmap_data = {}
    max_q = {}

    for p in papers_raw:
        if subject_filter and p["subject"] != subject_filter:
            continue
        if board_filter and p["board"] != board_filter:
            continue
        if code_filter and p["paper_code"] != code_filter:
            continue

        key = (p["board"], p["subject"], p["paper_code"])
        if key not in heatmap_data:
            heatmap_data[key] = []
            max_q[key] = 0

        qmap = {}
        if p["qdata"]:
            for item in p["qdata"].split("|"):
                parts = item.split(":")
                if len(parts) == 2:
                    qn, vals = parts
                    got, mx = vals.split("/")
                    try:
                        qmap[qn] = {"obtained": float(got), "max": float(mx),
                                    "pct": round(float(got)/float(mx)*100, 1) if float(mx) else 0}
                    except (ValueError, ZeroDivisionError):
                        pass

        q_count = len(qmap)
        if q_count > max_q[key]:
            max_q[key] = q_count

        heatmap_data[key].append({
            "label": f"{p['year']} {p['paper_code']}",
            "year":  p["year"],
            "score": p["score"],
            "max":   p["max_marks"],
            "pct":   round(p["score"]/p["max_marks"]*100, 1) if p["score"] and p["max_marks"] else None,
            "qmap":  qmap,
        })

    # Build Q-number lists
    sections = []
    for key, rows in heatmap_data.items():
        board, subject, code = key
        all_nums = set()
        for r in rows:
            all_nums.update(r["qmap"].keys())
        def sort_key(x):
            try:    return (0, int(x))
            except: return (1, x)
        q_nums = sorted(all_nums, key=sort_key)
        sections.append({
            "board": board, "subject": subject, "code": code,
            "color": TEMPLATES[board][subject]["color"],
            "q_nums": q_nums, "rows": rows,
        })

    # Per-topic rollup — the mobile rendering of the same data. A 7-year x
    # 8-question grid is illegible at 390px, so phones get topics ranked
    # worst-first instead of a shrunken table.
    with get_db() as db:
        topic_rows = db.execute(
            "SELECT q.topic, q.q_num, q.obtained, q.max_marks, "
            "       p.year, p.paper_code, p.board, p.subject "
            "FROM question_marks q JOIN papers p ON p.id = q.paper_id "
            "WHERE p.user_id=? AND q.topic IS NOT NULL AND q.topic <> '' "
            "ORDER BY p.year DESC, q.id",
            (current_user.id,)
        ).fetchall()

    topic_agg = {}
    for r in topic_rows:
        if subject_filter and r["subject"] != subject_filter:
            continue
        if board_filter and r["board"] != board_filter:
            continue
        if code_filter and r["paper_code"] != code_filter:
            continue
        t = topic_agg.setdefault(r["topic"], {"topic": r["topic"], "got": 0.0,
                                              "max": 0.0, "n": 0, "detail": []})
        t["got"] += float(r["obtained"])
        t["max"] += float(r["max_marks"])
        t["n"] += 1
        t["detail"].append({
            "label": f"{r['year']} {r['paper_code']}",
            "q_num": r["q_num"],
            "obtained": float(r["obtained"]),
            "max": float(r["max_marks"]),
            "pct": round(float(r["obtained"]) / float(r["max_marks"]) * 100)
                   if float(r["max_marks"]) else 0,
        })

    topics_ranked = []
    for t in topic_agg.values():
        t["pct"] = round(t["got"] / t["max"] * 100, 1) if t["max"] else 0.0
        t["lost"] = round(t["max"] - t["got"], 1)
        topics_ranked.append(t)
    topics_ranked.sort(key=lambda t: (t["pct"], -t["lost"]))   # weakest first

    # Dropdowns
    all_subjects = [(board, subj) for board, s in TEMPLATES.items() for subj in s]
    all_codes = []
    if subject_filter and board_filter:
        try:
            all_codes = [p["code"] for p in TEMPLATES[board_filter][subject_filter]["papers"]]
        except KeyError:
            pass

    return render_template("heatmap.html", sections=sections,
                           topics_ranked=topics_ranked,
                           subject_filter=subject_filter, board_filter=board_filter,
                           code_filter=code_filter,
                           all_subjects=all_subjects, all_codes=all_codes,
                           templates=TEMPLATES)

# ── Question Bank ─────────────────────────────────────────────────────────────

@app.route("/bank")
@login_required
def bank():
    topic_filter = request.args.get("topic", "")
    subj_filter  = request.args.get("subject", "")
    with get_db() as db:
        uploads = db.execute(
            "SELECT u.*, COUNT(q.id) as q_count "
            "FROM uploads u LEFT JOIN question_bank q ON q.upload_id=u.id "
            "WHERE u.user_id=? GROUP BY u.id ORDER BY u.upload_date DESC",
            (current_user.id,)
        ).fetchall()
        questions = db.execute(
            "SELECT q.*, u.orig_name, u.subject, u.board, u.paper_code, u.year "
            "FROM question_bank q JOIN uploads u ON q.upload_id=u.id "
            "WHERE q.user_id=?",
            (current_user.id,)
        ).fetchall()

    all_topics = set()
    for q in questions:
        if q["topics"]:
            for t in json.loads(q["topics"]):
                all_topics.add(t)

    if topic_filter:
        questions = [q for q in questions
                     if q["topics"] and topic_filter in json.loads(q["topics"])]
    if subj_filter:
        questions = [q for q in questions if q["subject"] == subj_filter]

    return render_template("bank_index.html", uploads=uploads, questions=questions,
                           all_topics=sorted(all_topics),
                           topic_filter=topic_filter, subj_filter=subj_filter,
                           templates=TEMPLATES)


@app.route("/bank/upload", methods=["GET", "POST"])
@login_required
def upload_file():
    if request.method == "POST":
        if not current_user.is_premium:
            with get_db() as db:
                used = db.execute(
                    "SELECT COUNT(*) AS n FROM uploads WHERE user_id=?",
                    (current_user.id,)
                ).fetchone()["n"]
            if used >= FREE_UPLOAD_LIMIT:
                flash(f"Free plan is capped at {FREE_UPLOAD_LIMIT} uploads — "
                      "upgrade to Pro for unlimited.", "error")
                return redirect(url_for("subscription"))
        f = request.files.get("file")
        if not f or not f.filename:
            flash("No file selected.", "error")
            return redirect(request.url)
        if not allowed_file(f.filename):
            flash("Only PDF, PNG, JPG files allowed.", "error")
            return redirect(request.url)

        safe   = secure_filename(f.filename)
        uid    = secrets.token_hex(8)
        stored = f"{uid}_{safe}"
        path   = os.path.join(UPLOAD_FOLDER, stored)
        f.save(path)
        size   = os.path.getsize(path)

        with get_db() as db:
            cur = db.execute(
                """INSERT INTO uploads
                   (user_id, filename, orig_name, subject, board, paper_code, year, file_type, file_size)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (current_user.id, stored, f.filename,
                 request.form.get("subject"), request.form.get("board"),
                 request.form.get("paper_code"), request.form.get("year"),
                 request.form.get("file_type", "question_paper"), size)
            )
            upload_id = cur.lastrowid

        flash("File uploaded. Now tag the questions.", "success")
        return redirect(url_for("tag_upload", uid=upload_id))

    return render_template("bank_upload.html", templates=TEMPLATES)


@app.route("/bank/<int:uid>/tag", methods=["GET", "POST"])
@login_required
def tag_upload(uid):
    with get_db() as db:
        upload = db.execute(
            "SELECT * FROM uploads WHERE id=? AND user_id=?",
            (uid, current_user.id)
        ).fetchone()
        if not upload:
            abort(404)
        existing = db.execute(
            "SELECT * FROM question_bank WHERE upload_id=? ORDER BY id",
            (uid,)
        ).fetchall()

    if request.method == "POST":
        q_nums   = request.form.getlist("q_num[]")
        pages    = request.form.getlist("page_num[]")
        topics_l = request.form.getlist("topics[]")
        keywords = request.form.getlist("keywords[]")
        maxmarks = request.form.getlist("max_marks[]")
        notes    = request.form.getlist("notes[]")

        with get_db() as db:
            db.execute("DELETE FROM question_bank WHERE upload_id=?", (uid,))
            for qn, pg, tp, kw, mx, nt in zip(q_nums, pages, topics_l, keywords, maxmarks, notes):
                if qn.strip():
                    topics_json = json.dumps([t.strip() for t in tp.split(",") if t.strip()])
                    db.execute(
                        """INSERT INTO question_bank
                           (upload_id, user_id, q_num, page_num, topics, keywords, max_marks, notes)
                           VALUES (?,?,?,?,?,?,?,?)""",
                        (uid, current_user.id, qn.strip(),
                         int(pg) if pg.strip() else None,
                         topics_json, kw.strip(),
                         int(mx) if mx.strip() else None, nt.strip() or None)
                    )
        flash("Questions saved.", "success")
        return redirect(url_for("bank"))

    topics = get_topics(upload["board"] or "", upload["subject"] or "", upload["paper_code"] or "")
    return render_template("bank_tag.html", upload=upload, existing=existing,
                           topics=topics, templates=TEMPLATES)


@app.route("/bank/question/<int:qid>/delete", methods=["POST"])
@login_required
def delete_question(qid):
    with get_db() as db:
        db.execute("DELETE FROM question_bank WHERE id=? AND user_id=?",
                   (qid, current_user.id))
    flash("Question removed.", "success")
    return redirect(url_for("bank"))


@app.route("/uploads/<path:filename>")
@login_required
def serve_upload(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)

# ── Stats ─────────────────────────────────────────────────────────────────────

@app.route("/stats")
@login_required
@requires_pro("Full stats")
def stats():
    """Pro-gated because the pricing page sells it as Pro.

    It was reachable on the free plan while being listed as a Pro feature,
    which is the same class of untruth as the `coming_soon` flags that outlived
    the features they described. One line to reverse if stats should be free —
    but then it has to come out of the Pro list too.
    """
    with get_db() as db:
        papers = db.execute(
            "SELECT * FROM papers WHERE user_id=? AND score IS NOT NULL "
            "ORDER BY date_completed",
            (current_user.id,)
        ).fetchall()
        boundaries = {
            (b["subject"], b["board"], b["paper_code"], b["year"]): b
            for b in boundary_rows_for(db, current_user.id)
        }

    by_subject = {}
    for p in papers:
        key = (p["subject"], p["board"])
        if key not in by_subject:
            by_subject[key] = []
        bnd = boundaries.get((p["subject"], p["board"], p["paper_code"], p["year"]))
        pct = round(p["score"] / p["max_marks"] * 100, 1)
        grade, color = get_grade(
            p["score"], p["max_marks"],
            bnd["a_star"] if bnd else None,
            bnd["a_boundary"] if bnd else None,
            bnd["b_boundary"] if bnd else None,
            bnd["c_boundary"] if bnd else None,
            top=top_grade(qualification_level(p["board"], p["subject"])),
        )
        by_subject[key].append({**dict(p), "pct": pct, "grade": grade, "grade_color": color})

    # Per-code averages
    code_stats = {}
    with get_db() as db:
        rows = db.execute(
            "SELECT paper_code, board, subject, AVG(score/max_marks*100) as avg_pct, COUNT(*) as n "
            "FROM papers WHERE user_id=? AND score IS NOT NULL GROUP BY paper_code, board, subject",
            (current_user.id,)
        ).fetchall()
    for r in rows:
        code_stats[(r["subject"], r["board"], r["paper_code"])] = {
            "avg": round(r["avg_pct"], 1), "n": r["n"]
        }

    return render_template("stats.html", by_subject=by_subject,
                           code_stats=code_stats, templates=TEMPLATES)

# ── Grade Boundaries import ───────────────────────────────────────────────────

@app.route("/admin/boundaries", methods=["GET", "POST"])
@login_required
@requires_admin
def boundaries():
    if request.method == "POST":
        try:
            data = json.loads(request.form["json_data"])
            with get_db() as db:
                for row in data:
                    # d and e are optional. An import owns the whole boundary
                    # set for a row, so they are written even when absent —
                    # otherwise re-importing a paper would replace A*-C while
                    # leaving a stale D/E from a previous series attached to it,
                    # and the ladder would mix two different years.
                    db.execute(
                        """INSERT INTO grade_boundaries
                           (subject, board, paper_code, year, series,
                            a_star, a_boundary, b_boundary, c_boundary,
                            d_boundary, e_boundary)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?)
                           ON CONFLICT (subject, board, paper_code, year, series)
                           DO UPDATE SET a_star=EXCLUDED.a_star,
                                         a_boundary=EXCLUDED.a_boundary,
                                         b_boundary=EXCLUDED.b_boundary,
                                         c_boundary=EXCLUDED.c_boundary,
                                         d_boundary=EXCLUDED.d_boundary,
                                         e_boundary=EXCLUDED.e_boundary""",
                        (row["subject"], row["board"], row["paper_code"],
                         row["year"], row.get("series", "June"),
                         row.get("a_star"), row.get("a"), row.get("b"), row.get("c"),
                         row.get("d"), row.get("e"))
                    )
            flash(f"Imported {len(data)} boundary records.", "success")
        except Exception as e:
            flash(f"Import error: {e}", "error")

    with get_db() as db:
        all_bounds = db.execute(
            "SELECT * FROM grade_boundaries ORDER BY board, subject, paper_code, year DESC"
        ).fetchall()

    groups = {}
    for b in all_bounds:
        key = (b["board"], b["subject"])
        if key not in groups:
            groups[key] = []
        groups[key].append(b)

    # Paper display names live in paper_templates; the template used to carry
    # its own 25-line if/elif chain restating them.
    return render_template("boundaries.html", groups=groups,
                           paper_info=get_paper_info, templates=TEMPLATES)

# ── Pro content hub ───────────────────────────────────────────────────────────

# Pro Zone itself lives in pro_zone.py (open to every account, with a free
# taste); the content behind it is managed here.

@app.route("/admin/content", methods=["GET", "POST"])
@login_required
@requires_admin
def admin_content():
    if request.method == "POST":
        form_type = request.form.get("form_type")
        try:
            with get_db() as db:
                if form_type == "resource":
                    db.execute(
                        "INSERT INTO resources (category, title, url, description) VALUES (?,?,?,?)",
                        (request.form["category"].strip(), request.form["title"].strip(),
                         request.form["url"].strip(),
                         request.form.get("description", "").strip() or None),
                    )
                elif form_type in ("tip", "note"):
                    db.execute(
                        "INSERT INTO pro_posts (kind, subject, title, body, period) VALUES (?,?,?,?,?)",
                        (form_type, request.form.get("subject", "").strip() or None,
                         request.form["title"].strip(), request.form["body"].strip(),
                         request.form.get("period", "").strip() or None),
                    )
                else:
                    flash("Unknown content type.", "error")
                    return redirect(url_for("admin_content"))
            flash("Content added.", "success")
        except Exception as e:
            flash(f"Couldn't save: {e}", "error")
        return redirect(url_for("admin_content"))

    with get_db() as db:
        resources = db.execute("SELECT * FROM resources ORDER BY category, title").fetchall()
        posts = db.execute("SELECT * FROM pro_posts ORDER BY kind, created_at DESC, id DESC").fetchall()
    return render_template("admin_content.html", resources=resources, posts=posts)


@app.route("/admin/content/resource/<int:rid>/delete", methods=["POST"])
@login_required
@requires_admin
def delete_resource(rid):
    with get_db() as db:
        db.execute("DELETE FROM resources WHERE id=?", (rid,))
    flash("Resource deleted.", "success")
    return redirect(url_for("admin_content"))


@app.route("/admin/content/post/<int:pid>/delete", methods=["POST"])
@login_required
@requires_admin
def delete_post(pid):
    with get_db() as db:
        db.execute("DELETE FROM pro_posts WHERE id=?", (pid,))
    flash("Deleted.", "success")
    return redirect(url_for("admin_content"))

# ── Subscription ──────────────────────────────────────────────────────────────

@app.route("/subscription")
@login_required
def subscription():
    # Which plan a legacy subscriber is actually on, so the page doesn't tell
    # someone paying £2 that they're on the £4.99 tier.
    plans = [PRICING["year"], PRICING["month"]]      # annual first, deliberately
    came = request.args.get("from", "")
    if came:
        # Which locked feature actually drove someone here — the only way to
        # tell what's selling.
        log_event("upgrade_prompt_landed", user_id=current_user.id, detail=came)
    return render_template("subscription.html",
                           trial_days=TRIAL_DAYS,
                           stripe_enabled=STRIPE_ENABLED,
                           stripe_pk=os.environ.get("STRIPE_PUBLISHABLE_KEY", ""),
                           pricing_features=PRICING_FEATURES,
                           plans=plans,
                           default_interval=DEFAULT_INTERVAL,
                           pricing=PRICING,
                           came_from=request.args.get("from", ""))


@app.route("/subscription/checkout", methods=["POST"])
@login_required
def create_checkout():
    if not STRIPE_ENABLED:
        flash("Stripe not configured.", "error")
        return redirect(url_for("subscription"))

    interval = request.form.get("interval", DEFAULT_INTERVAL)
    plan = PRICING.get(interval)
    # Only the two purchasable plans — nobody can pick their way onto the
    # legacy £2 price through a crafted form post.
    if interval not in ("month", "year") or not plan or not plan["price_id"]:
        flash("That plan isn't available.", "error")
        return redirect(url_for("subscription"))

    try:
        customer_id = stripe_customer_for(current_user)

        sess = stripe.checkout.Session.create(
            customer=customer_id,
            client_reference_id=str(current_user.id),
            payment_method_types=["card"],
            line_items=[{"price": plan["price_id"], "quantity": 1}],
            mode="subscription",
            subscription_data={
                "trial_period_days": TRIAL_DAYS,
                # If the card fails when the trial ends, cancel rather than
                # leave a subscription in limbo. The student keeps nothing they
                # have not paid for, and nobody is chased for a debt they did
                # not knowingly take on.
                "trial_settings": {
                    "end_behavior": {"missing_payment_method": "cancel"},
                },
            },
            # A card up front is the whole point — the trial converts by
            # itself, so there is no second checkout to lose people at.
            payment_method_collection="always",
            metadata={"user_id": str(current_user.id), "interval": interval},
            success_url=url_for("sub_success", _external=True) + "?session_id={CHECKOUT_SESSION_ID}",
            cancel_url=url_for("subscription", _external=True),
        )
        log_event("checkout_started", user_id=current_user.id,
                  detail=f"{interval}:{request.form.get('from', '')}")
        return redirect(sess.url)
    except Exception as e:
        flash(str(e), "error")
        return redirect(url_for("subscription"))


@app.route("/subscription/portal", methods=["POST"])
@login_required
def billing_portal():
    """Stripe's own billing portal — cancellation, card updates, invoices.
    Deliberately not a custom cancel flow."""
    if not (STRIPE_ENABLED and current_user.stripe_customer_id):
        flash("No billing account to manage yet.", "error")
        return redirect(url_for("subscription"))
    try:
        portal = stripe.billing_portal.Session.create(
            customer=current_user.stripe_customer_id,
            return_url=url_for("subscription", _external=True),
        )
        return redirect(portal.url)
    except Exception as e:
        flash(str(e), "error")
        return redirect(url_for("subscription"))


@app.route("/subscription/success")
@login_required
def sub_success():
    """Confirmation page only.

    This route does NOT grant Pro. The redirect URL can be typed by hand, so
    entitlements are written by the webhook and nowhere else. The worst case
    here is a few seconds of "payment received, activating" before the webhook
    lands.
    """
    session_id = request.args.get("session_id")
    if not (STRIPE_ENABLED and session_id):
        flash("Couldn't confirm your subscription.", "error")
        return redirect(url_for("subscription"))
    try:
        sess = stripe.checkout.Session.retrieve(session_id)
    except Exception:
        flash("Couldn't confirm your subscription.", "error")
        return redirect(url_for("subscription"))

    completed = (sess["status"] == "complete"
                 and sess["payment_status"] in ("paid", "no_payment_required"))
    belongs = bool(sess["customer"]) and sess["customer"] == current_user.stripe_customer_id
    if not (completed and belongs):
        flash("We couldn't verify that payment. If you just paid, give it a moment and refresh.", "error")
        return redirect(url_for("subscription"))

    log_event("checkout_completed", user_id=current_user.id)
    if user_is_pro(current_user):
        flash("You're now a Telos Pro member!", "success")
    else:
        flash("Payment received — activating your Pro access. Refresh in a few seconds.", "success")
    return redirect(url_for("dashboard"))


# ── Stripe webhook — the ONLY place entitlements are written ──────────────────

def _sget(obj, key, default=None):
    """Safe key read for Stripe objects.

    StripeObject subclasses dict but routes attribute access through
    __getattr__, so `obj.get(...)` raises AttributeError instead of returning
    a default. Everything touching a webhook payload must go through this.
    """
    try:
        return obj[key]
    except (KeyError, TypeError):
        return default


def _grant_one_time_purchase(db, sess):
    """Record a one-off paper purchase from a completed Checkout Session.

    Why this exists, and why it duplicates the /success routes. Both the Exam
    Mode papers and the marketplace question banks recorded a sale only in the
    route Stripe redirects back to. That route is excellent at verifying — it
    asks Stripe directly rather than trusting the redirect — but it only runs if
    the student comes back. Close the tab on Stripe's confirmation screen, lose
    signal on the train, tap the home button: the card is charged and nothing
    unlocks. From inside the app that is indistinguishable from never having
    paid, and the student has no way to tell either.

    The subscription path never had this hole, because entitlements there are
    webhook-written by design. This gives the one-off purchases the same
    footing. Both paths now write, whichever arrives first; the UNIQUE
    constraint on each table makes the second one a no-op rather than a
    duplicate sale.

    Silently ignores any session that is not one of ours — the metadata is what
    identifies it, and a session without it belongs to something else.

    `_sget` throughout: a StripeObject routes attribute access through
    __getattr__, so `.get()` raises on a missing key.
    """
    if _sget(sess, "payment_status") != "paid":
        return
    meta = _sget(sess, "metadata") or {}
    user_id = _sget(meta, "user_id")
    if not user_id:
        return
    session_id = _sget(sess, "id")

    exam_paper_id = _sget(meta, "exam_paper_id")
    mock_paper_id = _sget(meta, "mock_paper_id")
    if exam_paper_id:
        db.execute(
            "INSERT INTO exam_purchases (user_id, paper_id, stripe_session_id) "
            "VALUES (?,?,?) ON CONFLICT (user_id, paper_id) DO NOTHING",
            (int(user_id), int(exam_paper_id), session_id))
        log_event("exam_paper_granted_webhook", int(user_id), str(exam_paper_id))
    elif mock_paper_id:
        db.execute(
            "INSERT INTO purchases (user_id, mock_paper_id, stripe_session_id) "
            "VALUES (?,?,?) ON CONFLICT (user_id, mock_paper_id) DO NOTHING",
            (int(user_id), int(mock_paper_id), session_id))
        log_event("mock_paper_granted_webhook", int(user_id), str(mock_paper_id))
    elif _sget(meta, "interview_plan"):
        import interview
        plan = _sget(meta, "interview_plan")
        if plan in interview.PASSES and interview.grant_pass(
                db, int(user_id), plan, session_id, _sget(sess, "amount_total")):
            log_event("interview_pass_granted_webhook", int(user_id), plan)


def _apply_subscription(db, customer_id, sub):
    """Write entitlement state from a Stripe subscription object."""
    status = _sget(sub, "status")
    # past_due deliberately keeps access: a failed card should not lock a
    # student out mid-revision. Stripe retries for ~2 weeks.
    active = status in ("active", "trialing", "past_due")
    interval = None
    try:
        interval = sub["items"]["data"][0]["price"]["recurring"]["interval"]
    except (KeyError, IndexError, TypeError):
        pass

    period_end = _sget(sub, "current_period_end")
    period_end_dt = (datetime.fromtimestamp(period_end, tz=timezone.utc)
                     if period_end else None)

    db.execute(
        "UPDATE users SET subscription_status=?, plan=?, plan_interval=?, "
        "stripe_subscription_id=?, current_period_end=? WHERE stripe_customer_id=?",
        (status if active else "free",
         "pro" if active else "free",
         interval,
         _sget(sub, "id"),
         period_end_dt,
         customer_id)
    )


@app.route("/subscription/webhook", methods=["POST"])
def stripe_webhook():
    payload = request.get_data()
    sig     = request.headers.get("Stripe-Signature", "")
    try:
        event = stripe.Webhook.construct_event(payload, sig, STRIPE_WEBHOOK_SECRET)
    except stripe.error.SignatureVerificationError:
        return "", 400
    except Exception:
        # Malformed body etc. Distinguished from a processing failure below so
        # Stripe isn't told "don't retry" when the fault is ours.
        return "", 400

    event_id = _sget(event, "id")
    etype    = _sget(event, "type")

    # Idempotency: claim the event id first. A duplicate delivery collides on
    # the primary key and is acknowledged without being processed twice.
    try:
        with get_db() as db:
            db.execute("INSERT INTO stripe_events (event_id, event_type) VALUES (?,?)",
                       (event_id, etype))
    except psycopg.errors.UniqueViolation:
        return "", 200

    obj = event["data"]["object"]
    customer = _sget(obj, "customer")

    try:
        with get_db() as db:
            if etype == "checkout.session.completed":
                sub_id = _sget(obj, "subscription")
                if sub_id:
                    sub = stripe.Subscription.retrieve(sub_id)
                    _apply_subscription(db, customer, sub)
                else:
                    # A one-off paper or question bank. Granted here as well as
                    # in the /success route, because the student may never come
                    # back to that route — see _grant_one_time_purchase.
                    _grant_one_time_purchase(db, obj)

            elif etype in ("customer.subscription.updated",
                           "customer.subscription.created"):
                _apply_subscription(db, customer, obj)
            elif etype in ("customer.subscription.deleted",
                           "customer.subscription.paused"):
                db.execute(
                    "UPDATE users SET subscription_status='free', plan='free', "
                    "current_period_end=NULL WHERE stripe_customer_id=?", (customer,))
                log_event("subscription_cancelled", detail=str(customer))
            elif etype == "invoice.payment_succeeded":
                sub_id = _sget(obj, "subscription")
                if sub_id:
                    _apply_subscription(db, customer, stripe.Subscription.retrieve(sub_id))
            elif etype == "invoice.payment_failed":
                # No downgrade here — Stripe moves the subscription to past_due
                # and retries. user_is_pro() keeps access during that window.
                log_event("payment_failed", detail=str(customer))
    except Exception:
        # Un-claim so Stripe's retry can have another go at it.
        with get_db() as db:
            db.execute("DELETE FROM stripe_events WHERE event_id=?", (event_id,))
        app.logger.exception("webhook %s (%s) failed", event_id, etype)
        return "", 500

    return "", 200

# ── Mock paper marketplace (one-off £ purchases) ──────────────────────────────

# Question banks are grouped on /mocks by subject, then by category
# (migration 053). Keys are what the CHECK constraint allows.
MOCK_CATEGORIES = {"mixed": "Mixed mock sets", "topic": "Topic sets"}
MOCK_SUBJECTS = ("TMUA", "ESAT")


def mock_sections(papers):
    """Group mock_papers rows for /mocks: subject, then category.

    `papers` must already be in display order (sort_order NULLS FIRST, then
    title), so the hand-added banks that have sold stay at the top of TMUA
    Topic sets. A topic set with also_esat is one row listed twice, under its
    own subject and under ESAT -> Topic sets: same id, so one purchase and
    one download cover both places. Empty sections are left out. Rows with a
    subject other than TMUA/ESAT go in a trailing "Other sets" block rather
    than disappearing.
    """
    out = []
    for subj in MOCK_SUBJECTS:
        groups = []
        seen = set()
        for cat, label in MOCK_CATEGORIES.items():
            rows = [p for p in papers if p["category"] == cat and (
                p["subject"] == subj
                or (subj == "ESAT" and cat == "topic" and p["also_esat"]))]
            if rows:
                seen.update(p["id"] for p in rows)
                groups.append({"key": f"{subj.lower()}-{cat}", "label": label,
                               "rows": rows,
                               "subgroups": _mock_subgroups(subj, cat, rows)})
        if groups:
            out.append({"subject": subj, "key": subj.lower(), "groups": groups,
                        "count": len(seen)})
    other = [p for p in papers if p["subject"] not in MOCK_SUBJECTS]
    if other:
        out.append({"subject": "Other", "key": "other", "count": len(other),
                    "groups": [{"key": "other", "label": "All sets",
                                "rows": other,
                                "subgroups": _mock_subgroups("", "", other)}]})
    return out


# The finer grouping /mocks draws inside a section, keyed off the slug the
# import gives each set. (kind, label, layout): "tiles" for numbered,
# interchangeable mocks (a grid of number tiles), "cards" for sets that differ
# by name. Rows with no recognised slug fall into the section's last group.
_MOCK_KINDS = [
    ("tmua-challenging-", "challenging", "Challenging question banks", "tiles"),
    ("tmua-mixed-p1-",    "p1",          "Paper 1 mixed mocks",        "tiles"),
    ("tmua-mixed-p2-",    "p2",          "Paper 2 mixed mocks",        "tiles"),
    ("esat-mixed-m1-",    "m1",          "Mathematics 1 stretch mocks", "tiles"),
    ("esat-mixed-m2-",    "m2",          "Mathematics 2 stretch mocks", "tiles"),
]
_NUM_RE = re.compile(r"(\d+)(?::\s*(.+))?$")


def _mock_kind(p):
    for prefix, kind, label, layout in _MOCK_KINDS:
        if (p["slug"] or "").startswith(prefix):
            return kind, label, layout
    if p["category"] == "topic":
        return "topic", "Topic sets", "cards"
    return "other", "More sets", "cards"


def _mock_card(p):
    """Number and short name for a card: 'TMUA Topic Set 15: Probability'
    shows as 15 / Probability. A title with no number keeps itself."""
    m = _NUM_RE.search(p["title"] or "")
    if not m:
        return None, p["title"]
    return m.group(1), m.group(2) or p["title"][:m.start()].strip()


def _mock_subgroups(subj, cat, rows):
    groups = {}
    for p in rows:
        kind, label, layout = _mock_kind(p)
        num, name = _mock_card(p)
        g = groups.setdefault(kind, {"kind": kind, "label": label,
                                     "layout": layout, "rows": []})
        g["rows"].append({"p": p, "num": num, "name": name})
    for g in groups.values():
        ps = [r["p"] for r in g["rows"]]
        descs = [p["description"] for p in ps if p["description"]]
        common = max(set(descs), key=descs.count) if descs else None
        qs = {p["question_count"] for p in ps}
        mins = {p["suggested_minutes"] for p in ps}
        # A description every set in the group shares is said once, in the
        # header; otherwise each card carries its own (Challenging banks).
        # The most common one is used when it covers at least half the group
        # (Challenging banks 2-4 share one; 1 has none and 5 its own line).
        g["blurb"] = (common if common and g["kind"] != "topic"
                      and descs.count(common) * 2 >= len(ps) else None)
        if g["kind"] == "topic":
            g["blurb"] = "One topic per set, " \
                         "with answers and worked solutions."
        g["per_card_desc"] = g["blurb"] is None and g["kind"] != "topic"
        g["meta"] = (f"{qs.pop()} questions · {mins.pop()} min"
                     if len(qs) == 1 and len(mins) == 1 and None not in qs | mins
                     else None)
    order = [k for _, k, _, _ in _MOCK_KINDS] + ["topic", "other"]
    return sorted(groups.values(), key=lambda g: order.index(g["kind"]))


@app.route("/mocks")
@login_required
def mocks():
    with get_db() as db:
        papers = db.execute(
            "SELECT * FROM mock_papers "
            "ORDER BY sort_order NULLS FIRST, title").fetchall()
        owned = {
            r["mock_paper_id"]
            for r in db.execute(
                "SELECT mock_paper_id FROM purchases WHERE user_id=?", (current_user.id,)
            ).fetchall()
        }
        # Exam Mode's own papers belong on this page too. A student looking
        # for "the mock papers" should find all of them in one place, not
        # discover later that a second, differently-named tab had five more.
        # Listed, not sold here: buying and sitting stay in Exam Mode, which
        # owns the timing, the marking and the entitlement. This is a shop
        # window onto it, so there is only ever one checkout to get wrong.
        exam_papers = db.execute(
            "SELECT id, paper_code, family, module, title, series, "
            "       question_count, duration_sec, price_pence "
            "FROM exam_papers WHERE is_published "
            "ORDER BY family DESC, module, paper_code").fetchall()
        exam_owned = {
            r["paper_id"] for r in db.execute(
                "SELECT paper_id FROM exam_purchases WHERE user_id=?",
                (current_user.id,)).fetchall()
        }
    return render_template("mocks.html", papers=papers, owned=owned,
                           sections=mock_sections(papers),
                           exam_papers=exam_papers, exam_owned=exam_owned,
                           is_pro=user_is_pro(current_user))


@app.route("/mocks/<int:mid>/checkout", methods=["POST"])
@login_required
def mock_checkout(mid):
    if not STRIPE_ENABLED:
        flash("Payments aren't configured yet.", "error")
        return redirect(url_for("mocks"))
    with get_db() as db:
        m = db.execute("SELECT * FROM mock_papers WHERE id=?", (mid,)).fetchone()
        already = db.execute(
            "SELECT 1 FROM purchases WHERE user_id=? AND mock_paper_id=?",
            (current_user.id, mid),
        ).fetchone()
    if not m:
        abort(404)
    if already:
        flash("You already own that set.", "success")
        return redirect(url_for("mocks"))
    if user_is_pro(current_user):
        flash("That set is included with your Pro plan — download it any time.", "success")
        return redirect(url_for("mocks"))
    try:
        customer_id = stripe_customer_for(current_user)
        sess = stripe.checkout.Session.create(
            mode="payment",
            customer=customer_id,
            line_items=[{
                "price_data": {
                    "currency": "gbp",
                    "product_data": {"name": m["title"]},
                    "unit_amount": m["price_pence"],
                },
                "quantity": 1,
            }],
            metadata={"user_id": current_user.id, "mock_paper_id": mid},
            success_url=url_for("mock_success", _external=True) + "?session_id={CHECKOUT_SESSION_ID}",
            cancel_url=url_for("mocks", _external=True),
        )
        return redirect(sess.url)
    except Exception as e:
        flash(str(e), "error")
        return redirect(url_for("mocks"))


@app.route("/mocks/success")
@login_required
def mock_success():
    # Verify the one-time Checkout Session with Stripe before recording the sale.
    session_id = request.args.get("session_id")
    if not (STRIPE_ENABLED and session_id):
        flash("Couldn't confirm your purchase.", "error")
        return redirect(url_for("mocks"))
    try:
        sess = stripe.checkout.Session.retrieve(session_id)
    except Exception:
        flash("Couldn't confirm your purchase.", "error")
        return redirect(url_for("mocks"))

    meta = sess["metadata"] or {}
    paid = sess["status"] == "complete" and sess["payment_status"] == "paid"
    owns = ("user_id" in meta) and str(meta["user_id"]) == str(current_user.id)
    mid = meta["mock_paper_id"] if "mock_paper_id" in meta else None
    if paid and owns and mid:
        with get_db() as db:
            db.execute(
                "INSERT INTO purchases (user_id, mock_paper_id, stripe_session_id) "
                "VALUES (?,?,?) ON CONFLICT (user_id, mock_paper_id) DO NOTHING",
                (current_user.id, int(mid), session_id),
            )
        flash("Purchase complete — it's yours to download.", "success")
    else:
        flash("We couldn't verify that purchase. If you just paid, give it a moment and refresh.", "error")
    return redirect(url_for("mocks"))


@app.route("/mocks/<int:mid>/download")
@login_required
def mock_download(mid):
    with get_db() as db:
        owned = db.execute(
            "SELECT 1 FROM purchases WHERE user_id=? AND mock_paper_id=?",
            (current_user.id, mid),
        ).fetchone()
        m = db.execute("SELECT * FROM mock_papers WHERE id=?", (mid,)).fetchone()
    if not m or not m["filename"]:
        abort(404)
    # Every question bank is included with Pro; a purchase covers free accounts.
    if not owned and not user_is_pro(current_user):
        flash("Buy this set to download it, or get every set with Telos Pro.", "error")
        return redirect(url_for("mocks"))
    return send_from_directory(MOCK_FOLDER, m["filename"],
                               as_attachment=True,
                               download_name=m["orig_name"] or m["filename"])


@app.route("/admin/mocks", methods=["GET", "POST"])
@login_required
@requires_admin
def admin_mocks():
    if request.method == "POST":
        f = request.files.get("file")
        title = request.form.get("title", "").strip()
        if not title or not f or not f.filename:
            flash("Title and a file are required.", "error")
            return redirect(url_for("admin_mocks"))
        if not allowed_file(f.filename):
            flash("Only PDF, PNG or JPG files allowed.", "error")
            return redirect(url_for("admin_mocks"))
        try:
            pounds = float(request.form.get("price", "1") or "1")
        except ValueError:
            pounds = 1.0
        price_pence = max(30, int(round(pounds * 100)))   # Stripe GBP minimum ~30p
        category = request.form.get("category", "topic")
        if category not in MOCK_CATEGORIES:
            category = "topic"
        stored = f"{secrets.token_hex(8)}_{secure_filename(f.filename)}"
        f.save(os.path.join(MOCK_FOLDER, stored))
        with get_db() as db:
            db.execute(
                "INSERT INTO mock_papers (title, subject, board, description, price_pence, "
                "filename, orig_name, category, topic, also_esat) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (title, request.form.get("subject", "").strip() or None,
                 request.form.get("board", "").strip() or None,
                 request.form.get("description", "").strip() or None,
                 price_pence, stored, f.filename, category,
                 request.form.get("topic", "").strip() or None,
                 bool(request.form.get("also_esat"))),
            )
        flash("Mock paper set added.", "success")
        return redirect(url_for("admin_mocks"))

    with get_db() as db:
        papers = db.execute(
            "SELECT m.*, (SELECT COUNT(*) FROM purchases p WHERE p.mock_paper_id=m.id) AS sales "
            "FROM mock_papers m ORDER BY m.created_at DESC, m.id DESC"
        ).fetchall()
    return render_template("admin_mocks.html", papers=papers,
                           category_labels=MOCK_CATEGORIES)


_SLUG_RE = re.compile(r"^[a-z0-9-]+$")


@app.route("/admin/mocks/import-one", methods=["POST"])
@login_required
@requires_admin
def admin_mock_import_one():
    """Upsert one question-bank row by slug, with its PDF.

    The bulk path for scripts/upload_question_banks.py, which a laptop needs
    because the PDFs must land on the Railway volume. Same protection as the
    admissions upload: admin session, POST only, a Lax session cookie.

    A new slug saves the file and inserts. A known slug overwrites that row's
    stored file and updates its metadata, but never its price_pence, so a
    price changed at /admin/mocks survives a re-run of the import.
    Answers JSON: {"action": "added"|"updated", "id": n} or {"error": "..."}.
    """
    form = request.form
    f = request.files.get("file")

    def bad(msg):
        return jsonify({"error": msg}), 400

    slug = form.get("slug", "").strip()
    title = form.get("title", "").strip()
    subject = form.get("subject", "").strip()
    category = form.get("category", "").strip()
    if not _SLUG_RE.match(slug):
        return bad("slug must match ^[a-z0-9-]+$")
    if not title:
        return bad("title is required")
    if subject not in MOCK_SUBJECTS:
        return bad(f"subject must be one of {', '.join(MOCK_SUBJECTS)}")
    if category not in MOCK_CATEGORIES:
        return bad(f"category must be one of {', '.join(MOCK_CATEGORIES)}")
    if not f or not f.filename or not allowed_file(f.filename) \
            or not f.filename.lower().endswith(".pdf"):
        return bad("a PDF file is required")
    data = f.read()
    if not data.startswith(b"%PDF"):
        return bad("that file is not a PDF")

    def as_int(name, default=None):
        try:
            return int(form.get(name, ""))
        except ValueError:
            return default

    fields = {
        "title": title, "subject": subject, "category": category,
        "topic": form.get("topic", "").strip() or None,
        "description": form.get("description", "").strip() or None,
        "also_esat": form.get("also_esat", "") in ("1", "true", "True", "on"),
        "question_count": as_int("question_count"),
        "suggested_minutes": as_int("suggested_minutes"),
        "sort_order": as_int("sort_order"),
        "orig_name": f.filename,
    }

    with get_db() as db:
        row = db.execute("SELECT id, filename FROM mock_papers WHERE slug=?",
                         (slug,)).fetchone()
        if row:
            stored = row["filename"] or \
                f"{secrets.token_hex(8)}_{secure_filename(f.filename)}"
            with open(os.path.join(MOCK_FOLDER, stored), "wb") as out:
                out.write(data)
            cols = list(fields)
            db.execute(
                f"UPDATE mock_papers SET {', '.join(c + '=?' for c in cols)}, "
                "filename=? WHERE id=?",
                tuple(fields[c] for c in cols) + (stored, row["id"]))
            return jsonify({"action": "updated", "id": row["id"]})

        price_pence = max(30, as_int("price_pence", 100))   # Stripe GBP minimum
        stored = f"{secrets.token_hex(8)}_{secure_filename(f.filename)}"
        with open(os.path.join(MOCK_FOLDER, stored), "wb") as out:
            out.write(data)
        cols = list(fields) + ["slug", "price_pence", "filename"]
        vals = tuple(fields.values()) + (slug, price_pence, stored)
        new_id = db.execute(
            f"INSERT INTO mock_papers ({', '.join(cols)}) "
            f"VALUES ({', '.join('?' for _ in cols)})", vals).lastrowid
    return jsonify({"action": "added", "id": new_id})


@app.route("/admin/mocks/<int:mid>/delete", methods=["POST"])
@login_required
@requires_admin
def delete_mock(mid):
    with get_db() as db:
        m = db.execute("SELECT * FROM mock_papers WHERE id=?", (mid,)).fetchone()
        db.execute("DELETE FROM mock_papers WHERE id=?", (mid,))
    if m and m["filename"]:
        try:
            os.remove(os.path.join(MOCK_FOLDER, m["filename"]))
        except OSError:
            pass
    flash("Mock paper deleted.", "success")
    return redirect(url_for("admin_mocks"))

# ── API ───────────────────────────────────────────────────────────────────────

@app.route("/api/templates")
@login_required
def api_templates():
    return jsonify(all_combos())


@app.route("/api/template-info")
@login_required
def api_template_info():
    board   = request.args.get("board")
    subject = request.args.get("subject")
    code    = request.args.get("code")
    info    = get_paper_info(board, subject, code)
    topics  = get_topics(board, subject, code)
    return jsonify({"info": dict(info) if info else None, "topics": topics})


# ── Phase 9 — share cards ────────────────────────────────────────────────────
#
# Free on purpose: these are marketing, not a feature. A card is a snapshot —
# the payload is written once at export and never re-read from live data, so a
# card shared in March keeps showing the March number instead of silently
# rewriting itself as the student's grade moves, and an old link cannot leak
# their current position.
#
# Note which cards a free account can actually make. Prediction is the Pro half
# of the split, so the grade card needs Pro data to exist at all; accuracy and
# papers-logged come from diagnosis, which is free. That falls out of the tier
# split rather than being a policy here.

SHARE_TOKEN_BYTES = 16          # ~22 chars of urlsafe base64


def build_share_payload(user_id, card_type, subject=None, board=None):
    """Snapshot the facts a card shows. Returns (payload, error).

    Everything here is the user's own data, and nothing personal is copied in
    — see the privacy test in tests/test_share_cards.py, which proves a payload
    carrying an email cannot change the render.
    """
    if card_type == "grade":
        rows = [r for r in get_predictions(user_id)
                if (not subject or r["subject"] == subject)
                and (not board or r["board"] == board)]
        if not rows:
            return None, "no prediction to share yet"
        r = rows[0]
        return {
            "grade": r["predicted_grade"],
            # No range_label: grade_predictions stores a single grade, not the
            # "A–A*" band predict() computes in memory. The renderer falls back
            # to the grade, and setting range_label to the same string would
            # only imply a range we don't persist.
            "subject": r["subject"],
            "board": r["board"],
            "marks_to_next": r["marks_to_next"],
            "next_grade": r["next_grade"],
            "confidence": r["confidence"],
            "sample_size": r["sample_size"],
        }, None

    if card_type == "heatmap":
        with get_db() as db:
            marks = db.execute(
                "SELECT q.topic, q.obtained, q.max_marks, q.paper_id, p.subject "
                "FROM question_marks q JOIN papers p ON p.id = q.paper_id "
                "WHERE p.user_id=? AND q.topic IS NOT NULL AND q.topic <> '' "
                + ("AND p.subject=? " if subject else ""),
                (user_id, subject) if subject else (user_id,)
            ).fetchall()
        agg = topic_stats([dict(m) for m in marks])
        if not agg:
            return None, "no tagged questions to chart yet"
        scored = sorted(
            ({"topic": t["topic"], "pct": round(t["got"] / t["max"] * 100, 1)}
             for t in agg.values() if t["max"]),
            key=lambda c: c["pct"], reverse=True)
        got = sum(t["got"] for t in agg.values())
        mx = sum(t["max"] for t in agg.values())
        return {
            "accuracy": round(got / mx * 100, 1) if mx else 0,
            "subject": subject or (marks[0]["subject"] if marks else None),
            # Strongest first so the grid reads as a gradient rather than noise.
            "cells": scored,
            "strongest": scored[0]["topic"],
            "weakest": scored[-1]["topic"],
        }, None

    if card_type == "milestone":
        with get_db() as db:
            n = db.execute("SELECT COUNT(*) AS n FROM papers WHERE user_id=?",
                           (user_id,)).fetchone()["n"]
        if not n:
            return None, "no papers logged yet"
        return {"value": n, "unit": "papers", "detail": None}, None

    return None, "unknown card type"


def share_options(user_id, predictions, papers_total):
    """Which cards this user has the data to make, cheapest checks first.

    Deliberately not build_share_payload() three times — that would put two
    extra queries (one of them over every tagged question) on every dashboard
    render to decide whether to show three buttons. The dashboard already knows
    two of the three answers.
    """
    opts = []
    if predictions:
        opts.append({"type": "grade", "label": "Predicted grade"})
    with get_db() as db:
        tagged = db.execute(
            "SELECT 1 FROM question_marks q JOIN papers p ON p.id = q.paper_id "
            "WHERE p.user_id=? AND q.topic IS NOT NULL AND q.topic <> '' LIMIT 1",
            (user_id,)).fetchone()
    if tagged:
        opts.append({"type": "heatmap", "label": "Accuracy"})
    if papers_total:
        opts.append({"type": "milestone", "label": "Papers logged"})
    return opts


@app.route("/share/<card_type>", methods=["POST"])
@login_required
def create_share_card(card_type):
    if card_type not in sharecards.RENDERERS:
        abort(404)
    payload, err = build_share_payload(
        current_user.id, card_type,
        subject=request.form.get("subject") or None,
        board=request.form.get("board") or None)
    if err:
        flash(err)
        return redirect(request.referrer or url_for("dashboard"))

    token = secrets.token_urlsafe(SHARE_TOKEN_BYTES)
    with get_db() as db:
        db.execute(
            "INSERT INTO share_cards (token, user_id, card_type, payload) "
            "VALUES (?,?,?,?)",
            (token, current_user.id, card_type, _json.dumps(payload)))
    log_event("share_card_created", current_user.id, card_type)
    return redirect(url_for("share_card", token=token))


def _load_card(token):
    with get_db() as db:
        row = db.execute("SELECT * FROM share_cards WHERE token=?",
                         (token,)).fetchone()
    if not row:
        abort(404)
    return row


@app.route("/s/<token>")
def share_card(token):
    """The public landing page. No login — this is where a screenshot leads."""
    row = _load_card(token)
    payload = row["payload"]
    if isinstance(payload, str):
        payload = _json.loads(payload)
    owned = current_user.is_authenticated and current_user.id == row["user_id"]
    if not owned:
        log_event("share_card_viewed", None, row["card_type"])
    return render_template("share.html", card=row, payload=payload, owned=owned,
                           token=token,
                           card_title=sharecards.card_title(row["card_type"], payload))


@app.route("/s/<token>.png")
def share_card_png(token):
    row = _load_card(token)
    payload = row["payload"]
    if isinstance(payload, str):
        payload = _json.loads(payload)
    size = request.args.get("size", "story")
    if size not in sharecards.SIZES:
        size = "story"
    buf = io.BytesIO()
    sharecards.render(row["card_type"], payload, size).save(buf)
    buf.seek(0)
    resp = send_file(buf, mimetype="image/png",
                     download_name=f"telos-{row['card_type']}-{size}.png")
    # The payload is immutable once written, so the PNG is too. Public because
    # the whole point is that it renders in someone else's feed.
    resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return resp


@app.route("/share/<token>/delete", methods=["POST"])
@login_required
def delete_share_card(token):
    """Revoke a card. Not in the spec, but a public page of your own grades
    that you cannot take down again is the wrong default."""
    row = _load_card(token)
    if row["user_id"] != current_user.id:
        abort(403)
    with get_db() as db:
        db.execute("DELETE FROM share_cards WHERE token=?", (token,))
    log_event("share_card_revoked", current_user.id, row["card_type"])
    flash("Card revoked. The link no longer works.")
    return redirect(url_for("dashboard"))



# ── A student's subjects ─────────────────────────────────────────────────────
#
# Telos used to infer these from logged papers, which means it knew nothing
# about a student until after they had done the work. Recorded directly now, so
# the app is about their subjects from the first screen rather than the tenth.

def _keep_other_kind(user_id, kind):
    """The user's current selections of the OTHER kind, as form keys.

    set_user_subjects replaces a user's whole selection, and the graded picker
    and the admissions picker are now separate forms — so each has to carry the
    other's choices through or saving one would silently untrack everything
    chosen on the other. Papers already logged are never touched either way,
    but a student who lost their A-levels by saving an admissions tab would
    reasonably think they had been.
    """
    want_graded = (kind == "graded")
    return [f"{s['board']}|{s['subject']}|{s['level']}"
            for s in get_user_subjects(user_id)
            if is_graded(s["board"], s["subject"]) is want_graded]


def get_user_subjects(user_id):
    """This student's chosen qualifications, in catalogue order.

    Memoised per request: the dashboard alone asked for this twice, and it
    cannot change while one page is rendering. set_user_subjects drops the memo
    so a save is never followed by a stale read.
    """
    def read():
        with get_db() as db:
            rows = db.execute(
                "SELECT * FROM user_subjects WHERE user_id=? "
                "ORDER BY subject, level, board", (user_id,)
            ).fetchall()
        return [dict(r) for r in rows]
    return _memo(("user_subjects", user_id), read)


def set_user_subjects(user_id, chosen):
    """Replace this student's subjects with `chosen`.

    `chosen` is a list of "board|subject|level" strings from the form. Anything
    not in the catalogue is dropped rather than trusted — the value arrives from
    a client, and a subject with no papers behind it would be a dead entry the
    rest of the app cannot render.

    Deliberately a replace rather than a merge: the manage screen shows the full
    set with checkboxes, so what comes back IS the intended state, and merging
    would make unticking a subject impossible.
    """
    valid = {f"{q['board']}|{q['subject']}|{q['level']}" for q in all_qualifications()}
    keep = [c for c in chosen if c in valid]

    with get_db() as db:
        db.execute("DELETE FROM user_subjects WHERE user_id=?", (user_id,))
        for c in keep:
            board, subject, level = c.split("|", 2)
            db.execute(
                "INSERT INTO user_subjects (user_id, board, subject, level) "
                "VALUES (?,?,?,?) ON CONFLICT DO NOTHING",
                (user_id, board, subject, level))
    # The request that saves subjects usually goes on to read them back. The
    # memo is per-request, so without this the save is followed by the list
    # from before the save.
    _forget(("user_subjects", user_id))
    return len(keep)


def get_user_papers(user_id):
    """{(board, subject, level): {paper_code, ...}} of chosen optional papers.

    Only optional choices are stored, so a qualification absent from this map
    has either no options or no choice made yet — both mean "show everything",
    which is what visible_papers() below does.
    """
    with get_db() as db:
        rows = db.execute("SELECT * FROM user_papers WHERE user_id=?", (user_id,)).fetchall()
    out = {}
    for r in rows:
        out.setdefault((r["board"], r["subject"], r["level"]), set()).add(r["paper_code"])
    return out


def visible_papers(user_id, board, subject, level=None):
    """The paper codes this student should see for one qualification.

    Compulsory papers always; optional papers only if chosen.

    A student who has chosen nothing sees the compulsory papers only. Edexcel
    Further Maths has ten papers and a student sits four, so showing all ten by
    default buried Core Pure 1 and 2 in eight options belonging to somebody
    else's timetable. The compulsory papers are the ones every student on that
    qualification definitely sits, which makes them the honest default.

    Nothing is lost by starting narrow: onboarding asks for the options up
    front, the manage screen can add them at any time, and paper_matrix keeps
    any paper with logged work against it regardless of what is selected here.
    """
    mandatory, optional, _n = paper_options(board, subject)
    codes = {p["code"] for p in mandatory}
    if not optional:
        return codes

    level = level or qualification_level(board, subject)
    chosen = get_user_papers(user_id).get((board, subject, level)) or set()
    return codes | {p["code"] for p in optional if p["code"] in chosen}


def set_user_papers(user_id, selections):
    """Replace the student's optional-paper choices.

    `selections` is a list of "board|subject|level|paper_code". Anything that is
    not an optional paper of a real qualification is dropped — compulsory papers
    included, because storing those would create a second source of truth about
    what is compulsory.
    """
    valid = set()
    for q in all_qualifications():
        _m, optional, _n = paper_options(q["board"], q["subject"])
        for pap in optional:
            valid.add(f"{q['board']}|{q['subject']}|{q['level']}|{pap['code']}")

    keep = [sel for sel in selections if sel in valid]
    with get_db() as db:
        db.execute("DELETE FROM user_papers WHERE user_id=?", (user_id,))
        for sel in keep:
            board, subject, level, code = sel.split("|", 3)
            db.execute(
                "INSERT INTO user_papers (user_id, board, subject, level, paper_code) "
                "VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING",
                (user_id, board, subject, level, code))
    return len(keep)


# ── Per-request memo ─────────────────────────────────────────────────────────
#
# A dashboard render asked for the same three things repeatedly: the paper count
# three times with identical arguments, and the subject list twice. Each was a
# separate round trip to Neon for an answer that cannot change mid-request.
#
# Scoped to the request via `g`, so nothing is cached between users or across a
# write. Anything memoised here must be a pure read whose answer is fixed for
# the duration of one request — never a count that a POST handler goes on to
# change and then re-reads.
def _memo(key, produce):
    from flask import g, has_request_context

    if not has_request_context():
        return produce()
    cache = getattr(g, "_telos_memo", None)
    if cache is None:
        cache = g._telos_memo = {}
    if key not in cache:
        cache[key] = produce()
    return cache[key]


def _forget(key):
    """Drop one memoised answer, for a write that invalidates it."""
    from flask import g, has_request_context

    if has_request_context():
        getattr(g, "_telos_memo", {}).pop(key, None)


def paper_count(user_id):
    """How many papers this student has logged."""
    def read():
        with get_db() as db:
            return db.execute(
                "SELECT COUNT(*) AS n FROM papers WHERE user_id=?", (user_id,)
            ).fetchone()["n"]
    return _memo(("paper_count", user_id), read)


def boundary_rows_for(db, user_id):
    """Boundary rows for the qualifications this student actually has.

    The table is over a thousand rows and grows with every board added, while a
    dashboard needs the few dozen belonging to this student. Pulling all of it
    to grade eight recent papers was the largest single query on the page.

    Scoped by (board, subject) and no further, because `select_boundaries`
    falls back WITHIN a subject — same paper other years, then same subject
    same year — and narrowing to the exact papers logged would change which
    fallback it finds, and so change the grade.

    A student with nothing chosen and nothing logged gets the whole table,
    matching the "sees everything" fallback in paper_matrix.
    """
    pairs = {(r["board"], r["subject"]) for r in db.execute(
        "SELECT DISTINCT board, subject FROM papers WHERE user_id=?", (user_id,)
    ).fetchall()}
    pairs |= subject_keys(user_id)
    if not pairs:
        return db.execute("SELECT * FROM grade_boundaries").fetchall()

    where = " OR ".join(["(board=? AND subject=?)"] * len(pairs))
    params = tuple(v for pair in sorted(pairs) for v in pair)
    return db.execute(
        "SELECT * FROM grade_boundaries WHERE " + where, params).fetchall()


def subject_keys(user_id):
    """(board, subject) pairs this student studies — the shape the rest of the
    app already filters by."""
    return {(s["board"], s["subject"]) for s in get_user_subjects(user_id)}


# ── The National Mock ──────────────────────────────────────────────────────
#
# One free timed paper, sat by everybody inside the same twelve-hour window, so
# that a percentile afterwards means something. Friday 2 October 2026,
# 10:00-22:00 UK — read from the mock_events row, never from a constant here,
# because the date has already moved once and the only safe way to move it on
# the day is an UPDATE.
#
# Public on purpose: this is the page a TikTok link points at, and a visitor
# who has to sign in before finding out what the event is will not sign in.

NM_SLUG = "nm1"

# Where a first-touch source code waits until the account exists. First touch
# rather than last: if someone finds Telos through a video, bookmarks it, and
# registers four days later from a direct visit, the video is what worked.
FIRST_TOUCH = "first_touch"


# Postgres converts to UK local, not Python. Windows ships no IANA time-zone
# database, so zoneinfo cannot resolve Europe/London on the development machine
# without adding the tzdata package — and requirements.txt is held at seven
# dependencies on purpose. The *_local columns come back as naive datetimes
# already in London time, for nationalmock.fmt_* to format.
_LOCAL = ("*, window_start AT TIME ZONE 'Europe/London' AS start_local, "
          "   window_end   AT TIME ZONE 'Europe/London' AS end_local, "
          "   results_due_at AT TIME ZONE 'Europe/London' AS results_local")


def _nm_event(db, slug=NM_SLUG):
    return db.execute(
        "SELECT " + _LOCAL + " FROM mock_events WHERE slug=?", (slug,)).fetchone()


def _nm_window(slug=NM_SLUG):
    """(window_start, window_end, start_local) for an event, or three Nones.

    Its own small query because the Exam Mode access check needs the window
    and nothing else, on every paper start and every render of the tab. The
    first two are UTC and get compared; the third is London-local and gets
    printed. Memoised per request, so a page listing ten papers asks once.
    """
    def produce():
        try:
            with get_db() as db:
                row = db.execute(
                    "SELECT window_start, window_end, "
                    "       window_start AT TIME ZONE 'Europe/London' AS start_local "
                    "FROM mock_events WHERE slug=?", (slug,)).fetchone()
            return ((row["window_start"], row["window_end"], row["start_local"])
                    if row else (None, None, None))
        except Exception:
            # A missing table or an unreachable database must not take the
            # whole app down with it. Failing open here means the lock does
            # not apply, which costs an early look at a free paper; failing
            # closed would mean nobody can sit anything at all.
            app.logger.warning("national mock window lookup failed",
                               exc_info=True)
            return (None, None, None)

    return _memo(("nm_window", slug), produce)


@app.before_request
def _capture_first_touch():
    """Record where a visitor came from, once per session.

    GETs only, and it writes a single analytics row, so a crawler hitting
    fifty URLs that all carry the same ?r= does not produce fifty rows.
    """
    if request.method not in ("GET", "HEAD"):
        return None
    raw = request.args.get("r") or request.args.get("utm_source")
    if not raw or session.get(FIRST_TOUCH):
        return None
    src = nationalmock.clean_source(raw)
    if not src:
        return None
    session[FIRST_TOUCH] = src
    session.permanent = True
    log_event("landed", current_user.id if current_user.is_authenticated else None,
              src)
    return None


def _resolve_first_touch(db, src):
    """(signup_source, referred_by) for a first-touch token.

    A token is either a campaign code I handed out (tt, tt-03, sch-foo) or
    another student's referral code. The referral table is tried first so a
    student's code can never be shadowed by a campaign code added later — and
    a token matching nothing is still stored, because an unrecognised source
    is data, not an error.
    """
    if not src:
        return None, None
    ref = db.execute(
        "SELECT id FROM users WHERE referral_code=?", (src.upper(),)).fetchone()
    if ref:
        return "ref", ref["id"]
    return src, None


@app.route("/nm")
def nm_short():
    """The link that goes in a video caption. Short enough to read aloud.

    302 rather than 301: a permanent redirect gets cached by the browser and
    by every intermediary, and /nm is precisely the URL that might need to
    point somewhere else — next year's event, or a results page — without
    waiting for caches to forget it.

    The query string is carried across verbatim rather than rebuilt through
    url_for, so ?r= survives and nothing else is quietly dropped.
    """
    target = url_for("national_mock")
    qs = request.query_string.decode()
    return redirect(f"{target}?{qs}" if qs else target, 302)


@app.route("/national-mock")
def national_mock():
    """The event page. Three states, one call to action in each."""
    now = datetime.now(timezone.utc)
    with get_db() as db:
        event = _nm_event(db)
        if not event:
            abort(404)
        papers = db.execute(
            "SELECT paper_code, family, module, title, question_count, "
            "       duration_sec FROM exam_papers "
            "WHERE paper_code = ANY(?) AND is_published "
            "ORDER BY family DESC, module", (list(event["paper_codes"]),)
        ).fetchall()
        registered = db.execute(
            "SELECT COUNT(*) AS n FROM mock_event_entries WHERE event_id=?",
            (event["id"],)).fetchone()["n"]
        entry = None
        my_results = []
        if current_user.is_authenticated:
            entry = db.execute(
                "SELECT * FROM mock_event_entries WHERE event_id=? AND user_id=?",
                (event["id"], current_user.id)).fetchone()
            # Only once the release has stamped the event. The rows exist
            # before that — the script writes every paper and stamps last — so
            # reading the stamp is what stops a student seeing a position from
            # a half-written table.
            if event["results_released_at"]:
                my_results = db.execute(
                    "SELECT r.attempt_id, r.raw, r.scaled, r.rank, "
                    "       r.percentile, r.cohort_size, r.in_cohort, "
                    "       p.paper_code, p.title, p.question_count, "
                    "       s.published, s.raw_median "
                    "FROM mock_event_results r "
                    "JOIN exam_papers p ON p.id = r.paper_id "
                    "LEFT JOIN mock_event_paper_stats s "
                    "       ON s.event_id = r.event_id AND s.paper_id = r.paper_id "
                    "WHERE r.event_id=? AND r.user_id=? "
                    "ORDER BY p.paper_code",
                    (event["id"], current_user.id)).fetchall()

    phase = nationalmock.state(event["window_start"], event["window_end"], now)
    target = (event["window_start"] if phase == nationalmock.BEFORE
              else event["window_end"])

    return render_template(
        "national_mock.html",
        event=event,
        papers=papers,
        phase=phase,
        entry=entry,
        my_results=my_results,
        # The count is published only once it argues for joining. Below the
        # threshold the page says nothing about it rather than something
        # discouraging — which is also the honest thing to show in the first
        # hour of a launch.
        registered=(registered if nationalmock.show_count(registered) else None),
        countdown_target=target,
        countdown=nationalmock.countdown(target, now),
        results_due_at=event["results_due_at"],
        tutoring_email=TUTORING_EMAIL,
        tiktok_handle=TIKTOK_HANDLE,
        trial_days=TRIAL_DAYS,
    )


@app.route("/practice-papers")
def practice_papers():
    """Public, indexable catalogue of everything sittable on Telos.

    The one page on the site a search engine can actually use. Everything else
    worth ranking for — the papers themselves, the tracker, Exam Mode — sits
    behind @login_required, which is correct and also means Telos is invisible
    to anyone searching "free TMUA practice papers". This page is the index for
    that content without un-gating any of it.

    The PDFs stay behind the login deliberately. They are third-party
    materials, and exam.admissions_pdf says why: a URL that works for anyone
    who has it is a URL that gets indexed. So the page describes the
    catalogue, and an account opens it.

    Counts and prices are read from the database and the catalogue module, not
    typed here. A page that advertises eighty papers has to stop saying eighty
    the day one is withdrawn.
    """
    import admissions_papers

    with get_db() as db:
        papers = db.execute(
            "SELECT paper_code, family, module, title, series, question_count, "
            "       duration_sec, price_pence FROM exam_papers "
            "WHERE is_published ORDER BY family DESC, module, paper_code"
        ).fetchall()
        event = _nm_event(db)

    free = [p for p in papers if not p["price_pence"]]
    paid = [p for p in papers if p["price_pence"]]

    # The official catalogue, grouped by test rather than by the internal
    # subject keys, which split a test across spec changes (ENGAA 2016-2018 and
    # 2019-2023 are two keys and one test as far as a candidate is concerned).
    groups = admissions_papers.all_official_papers()
    tests = {}
    for key, rows in groups.items():
        name = admissions_papers.test_name(key)
        slot = tests.setdefault(name, {"name": name, "papers": 0, "marked": 0,
                                       "years": set(), "pdfs": False})
        slot["papers"] += len(rows)
        slot["pdfs"] = slot["pdfs"] or key.split(" ")[0] in \
            admissions_papers.PUBLISHES_PAPERS
        for row in rows:
            if row["year"] != "SPEC":
                slot["years"].add(row["year"])
            if admissions_papers.answer_key(row["subject"], row["year"],
                                            row.get("part")):
                slot["marked"] += 1
    catalogue = []
    for slot in tests.values():
        years = sorted(slot["years"])
        slot["span"] = f"{years[0]}–{years[-1]}" if years else "specimen"
        slot["years"] = len(years)
        catalogue.append(slot)
    catalogue.sort(key=lambda s: -s["papers"])

    prices = {p["price_pence"] for p in paid}
    return render_template(
        "practice_papers.html",
        free_papers=free,
        paid_papers=paid,
        catalogue=catalogue,
        official_total=sum(s["papers"] for s in catalogue),
        official_marked=sum(s["marked"] for s in catalogue),
        paid_price=(f"£{min(prices) // 100}"
                    if prices and min(prices) % 100 == 0
                    else (f"£{min(prices) / 100:.2f}" if prices else None)),
        event=event,
        trial_days=TRIAL_DAYS,
        tutoring_email=TUTORING_EMAIL,
        tiktok_handle=TIKTOK_HANDLE,
    )


@app.route("/national-mock/join", methods=["POST"])
@login_required
def national_mock_join():
    """Register for the event. Idempotent, and both opt-ins default to off.

    Unticked by default because most of these users are sixteen to eighteen:
    under the ICO's Children's Code, sharing a score into a cohort and
    receiving marketing email are both things a student chooses rather than
    things they are enrolled in by signing up. A pre-ticked box here would be
    the clearest compliance failure in the product.
    """
    percentile = bool(request.form.get("percentile_optin"))
    marketing = bool(request.form.get("marketing_optin"))
    src = session.get(FIRST_TOUCH) or None
    with get_db() as db:
        event = _nm_event(db)
        if not event:
            abort(404)
        db.execute(
            "INSERT INTO mock_event_entries "
            "       (event_id, user_id, source, percentile_optin) "
            "VALUES (?,?,?,?) "
            # A second submit updates the choices instead of failing. Someone
            # who registers, reads the opt-in copy properly and submits again
            # is changing their mind, which the form has to let them do. The
            # source is kept from the first registration, not overwritten.
            "ON CONFLICT (event_id, user_id) DO UPDATE "
            "   SET percentile_optin = EXCLUDED.percentile_optin, "
            "       source = COALESCE(mock_event_entries.source, EXCLUDED.source)",
            (event["id"], current_user.id, src, percentile))
        # Marketing consent belongs to the account rather than the event: it
        # governs every email Telos ever sends this person, so withdrawing it
        # once has to withdraw it everywhere.
        db.execute("UPDATE users SET marketing_optin=? WHERE id=?",
                   (marketing, current_user.id))
    log_event("nm_registered", current_user.id, src or "direct")
    flash("You're in. The paper unlocks at 10:00 on Friday.", "success")
    return redirect(url_for("national_mock"))


# Endpoints reachable before a student has told us what they study. Everything
# else waits until they have, because the dashboard, the paper form and the
# heatmap are all built around their subjects and are close to meaningless
# without them.
SETUP_EXEMPT = {
    "onboarding", "subjects", "logout", "login", "register",
    "forgot_password", "reset_password", "static", "service_worker",
    "offline", "robots_txt", "sitemap_xml", "share_card", "share_card_png",
    "favicon", "landing",
    "api_templates", "api_template_info",
    # The National Mock pages. A visitor arriving from a video may well be
    # signed in with no subjects picked, and bouncing them from the event page
    # to the subject picker loses them; the join POST would lose its body.
    "national_mock", "national_mock_join", "nm_short", "practice_papers",
}


@app.before_request
def _require_subject_setup():
    """Send a signed-in student with no subjects to pick them.

    Registration already redirects there, but that only covers accounts created
    after this shipped — anyone who signed up earlier, or who removed every
    subject, would otherwise land on a dashboard with nothing in it and no
    obvious way to fix that. The catalogue check matters too: with an empty
    catalogue this would be an inescapable redirect loop.
    """
    if not current_user.is_authenticated:
        return None
    if request.endpoint in SETUP_EXEMPT or request.endpoint is None:
        return None
    # Telos Interview is a sibling product with no use for A-level subjects.
    # An applicant who signed up to practise an interview must not be sent to
    # a subject picker first, and the streaming turn would lose its body.
    if request.endpoint.startswith("interview."):
        return None
    if not all_qualifications():
        return None
    if get_user_subjects(current_user.id):
        return None
    return redirect(url_for("onboarding"))


@app.route("/welcome", methods=["GET", "POST"])
@login_required
def onboarding():
    """Pick your subjects. Shown once, straight after signing up.

    Separate from /subjects even though the two share a form, because the
    framing differs: this one is a first run with no way to get it wrong, and
    the other is a settings screen for someone who already has data.
    """
    if request.method == "POST":
        n = set_user_subjects(
            current_user.id,
            request.form.getlist("qualification")
            + _keep_other_kind(current_user.id, "admissions"))
        set_user_papers(current_user.id, request.form.getlist("paper"))
        if not n:
            flash("Pick at least one subject to get started.", "error")
            return redirect(url_for("onboarding"))
        log_event("onboarding_completed", current_user.id, str(n))
        # "Save and start my free trial": subjects are saved first, so the
        # trial is never a way to skip setup.
        if request.form.get("then") == "trial" and not user_is_pro(current_user):
            log_event("onboarding_trial_clicked", current_user.id)
            return redirect(url_for("subscription", **{"from": "onboarding"}) + "#plans")
        where = _destination_or("dashboard")
        flash("You're set up. Here's what you came for."
              if where != url_for("dashboard") else
              "You're set up. Log your first paper whenever you're ready.",
              "success")
        return redirect(where)

    chosen_papers = set()
    for key, codes in get_user_papers(current_user.id).items():
        for code in codes:
            chosen_papers.add("|".join(key) + "|" + code)

    return render_template("onboarding.html",
                           show_trial=not user_is_pro(current_user),
                           trial_days=TRIAL_DAYS,
                           yearly=PRICING["year"], monthly=PRICING["month"],
                           pro_features=[f["label"] for f in PRICING_FEATURES["pro"]
                                         if f["label"] not in ("Everything in Free", "Pro badge")][:5],
                           qualifications=all_qualifications(),
                           levels=available_levels(),
                           chosen_papers=chosen_papers,
                           chosen={f"{s['board']}|{s['subject']}|{s['level']}"
                                   for s in get_user_subjects(current_user.id)})


@app.route("/subjects", methods=["GET", "POST"])
@login_required
def subjects():
    """Add or remove subjects after setup."""
    if request.method == "POST":
        # Papers already logged against a subject are never touched. Removing a
        # subject is about what the app shows you, not about deleting work —
        # silently binning a term of logged papers because a checkbox was
        # unticked would be indefensible.
        n = set_user_subjects(
            current_user.id,
            request.form.getlist("qualification")
            + _keep_other_kind(current_user.id, "admissions"))
        set_user_papers(current_user.id, request.form.getlist("paper"))
        log_event("subjects_updated", current_user.id, str(n))
        flash("Subjects updated." if n else
              "All subjects removed — add one to see your papers grouped again.",
              "success")
        return redirect(url_for("subjects"))

    mine = get_user_subjects(current_user.id)
    # Papers logged against subjects no longer selected: shown so the student
    # can see the work is still there rather than wondering where it went.
    with get_db() as db:
        logged = db.execute(
            "SELECT board, subject, COUNT(*) AS n FROM papers WHERE user_id=? "
            "GROUP BY board, subject", (current_user.id,)).fetchall()
    chosen_pairs = {(s["board"], s["subject"]) for s in mine}
    orphaned = [dict(r) for r in logged
                if (r["board"], r["subject"]) not in chosen_pairs and r["n"]]

    chosen_papers = set()
    for key, codes in get_user_papers(current_user.id).items():
        for code in codes:
            chosen_papers.add("|".join(key) + "|" + code)

    return render_template("subjects.html",
                           # Graded work only. Admissions tests are picked on
                           # their own tab (exam.tracking), because choosing an
                           # A-level board and declaring you are sitting the
                           # ESAT are different jobs.
                           qualifications=all_qualifications("graded"),
                           levels=available_levels("graded"),
                           chosen_papers=chosen_papers,
                           chosen={f"{s['board']}|{s['subject']}|{s['level']}"
                                   for s in mine},
                           mine=mine,
                           orphaned=orphaned)


# ── Blueprints ────────────────────────────────────────────────────────────────
#
# Registered last, after every helper and decorator this module defines, so the
# import order is unambiguous. The exam blueprint takes requires_admin from
# auth.py rather than from here — importing back into app.py would be circular,
# since this is the module that registers it.
from exam import exam as exam_blueprint  # noqa: E402
from interview import interview as interview_blueprint  # noqa: E402

app.register_blueprint(exam_blueprint)
app.register_blueprint(interview_blueprint)
app.register_blueprint(peak_advice.peak)
from pro_zone import pro as pro_blueprint  # noqa: E402
app.register_blueprint(pro_blueprint)
app.cli.add_command(peak_advice.cli)

# Read by the Interview layout through current_app.config: importing these
# from app.py inside the blueprint would load this module a second time when
# it runs as __main__ (the dev server).
app.config["PUBLIC_URL"] = f"https://{CANONICAL_HOST}" if CANONICAL_HOST else None
app.config["LEGAL_EMAIL"] = LEGAL_EMAIL


# ── Boot ──────────────────────────────────────────────────────────────────────

# Run at import time so gunicorn also initialises the DB
init_db()

if __name__ == "__main__":
    print(" * Telos running on http://127.0.0.1:5000")
    app.run(debug=True)
