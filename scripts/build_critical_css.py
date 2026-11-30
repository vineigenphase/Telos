"""Build static/css/landing-critical.css: the CSS the landing page needs to
paint its first screen (nav + hero), inlined into landing.html so the page can
draw before telos.css and landing.css arrive.

Generated, never hand-edited. It is extracted from the real stylesheets by
selector, so it cannot drift from them: tests/test_landing.py rebuilds it in
memory and fails if the committed file differs. After changing either
stylesheet, run:

    .venv\\Scripts\\python.exe scripts\\build_critical_css.py

A rule is kept when any selector in it is "first screen": every class in the
selector is one the nav or hero uses (CRITICAL_CLASSES), or the selector has
no class at all (tokens, reset, element rules). @media blocks are filtered the
same way; @keyframes are kept only when a kept rule names them.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = ("static/css/telos.css", "static/css/landing.css")
OUT = "static/css/landing-critical.css"

# The nav and hero in templates/landing.html, plus the body and reveal classes
# they sit under. Below-the-fold sections are deliberately absent: they get
# their styles when the full stylesheets land, before anyone scrolls to them.
CRITICAL_CLASSES = {
    "lp", "lx", "lp-hero", "lp-reveal-ready", "reveal", "settled",
    "lx-nav", "lx-nav-in", "lx-wrap", "lx-logo", "lx-links", "lx-login",
    "lx-new", "lx-btn-gold", "lx-btn-line", "lx-btn-sm", "lx-cta",
    "lx-hero", "lx-hero-in", "lx-hero-copy", "lx-eyebrow", "lx-h1", "lx-lede",
    "lx-note", "lx-max", "lx-mark", "lx-part", "lx-q", "lx-tick", "lx-topic",
    "lx-ruler", "lx-ruler-fill", "lx-ruler-mark", "lx-ruler-ticks", "lx-ruler-track",
    "lx-script", "lx-script-board", "lx-script-head", "lx-script-row",
    "lx-script-rows", "lx-script-score", "lx-script-title", "lx-script-verdict",
    "lx-verdict-g", "lx-verdict-top", "gold", "on", "in",
    "lx-coverage", "lx-coverage-in",   # peeks in at the bottom of a laptop screen
    # The Interview season banner sits between the nav and the hero.
    "lx-ivb", "lx-ivb-in", "lx-ivb-copy", "lx-ivb-k", "lx-ivb-live", "lx-ivb-h",
    "lx-ivb-p", "lx-ivb-cta", "lx-ivb-btn", "lx-ivb-count", "lx-ivb-fine",
    "lx-ivb-board", "lx-ivb-board-k", "lx-ivb-chalk", "lx-ivb-mic", "lx-ivb-mic-dot",
    "lx-ivb-wave", "lx-ivb-think", "lx-ivb-flag", "lx-ivb-steps", "lx-ivb-n",
    "lx-trial", "lx-trial-pill", "lx-trial-copy",   # the trial line in the hero
    "logo-mark", "skip",
}

COMMENT = re.compile(r"/\*.*?\*/", re.S)


def _parse(s, i=0):
    """Split CSS into ('rule', prelude, body) / ('at', prelude, children) /
    ('block-at', prelude, body). Comments are dropped."""
    items, n = [], len(s)
    while i < n:
        if s[i].isspace():
            i += 1
            continue
        if s[i] == "}":
            return items, i + 1
        j = i
        while s[j] not in "{;":
            j += 1
        prelude = s[i:j].strip()
        if s[j] == ";":                      # @charset / @import
            i = j + 1
            continue
        if prelude.startswith(("@media", "@supports")):
            kids, k = _parse(s, j + 1)
            items.append(("at", prelude, kids))
            i = k
            continue
        depth, k = 0, j
        while True:
            if s[k] == "{":
                depth += 1
            elif s[k] == "}":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        body = s[j + 1:k].strip()
        items.append(("block-at" if prelude.startswith("@") else "rule", prelude, body))
        i = k + 1
    return items, i


def _critical_selector(sel):
    if "data-theme" in sel:                  # light mode: the landing page stays dark
        return False
    classes = re.findall(r"\.([A-Za-z0-9_-]+)", sel)
    if "#" in re.sub(r"\[.*?\]", "", sel):   # id selectors: none above the fold
        return False
    return all(c in CRITICAL_CLASSES for c in classes)


def _keep_rule(prelude):
    return any(_critical_selector(x.strip()) for x in prelude.split(",") if x.strip())


def _filter(items):
    out = []
    for it in items:
        if it[0] == "rule" and _keep_rule(it[1]):
            out.append(it)
        elif it[0] == "at":
            kids = _filter(it[2])
            if kids:
                out.append(("at", it[1], kids))
        elif it[0] == "block-at":
            out.append(it)                   # keyframes: pruned below
    return out


def _emit(items, used_frames, indent=""):
    lines = []
    for it in items:
        if it[0] == "rule":
            body = " ".join(it[2].split())
            lines.append(f"{indent}{' '.join(it[1].split())}{{{body}}}")
        elif it[0] == "at":
            inner = _emit(it[2], used_frames, indent)
            if inner:
                lines.append(f"{indent}{it[1]}{{\n" + "\n".join(inner) + f"\n{indent}}}")
        elif it[0] == "block-at":
            m = re.match(r"@(?:-webkit-)?keyframes\s+([\w-]+)", it[1])
            if m and m.group(1) in used_frames:
                lines.append(f"{it[1]}{{{' '.join(it[2].split())}}}")
    return lines


def build():
    kept = []
    for rel in SOURCES:
        src = COMMENT.sub("", open(os.path.join(ROOT, rel), encoding="utf-8").read())
        items, _ = _parse(src)
        kept.extend(_filter(items))
    text = " ".join(" ".join(it[2]) if it[0] != "at" else str(it[2]) for it in kept)
    used = set(re.findall(r"animation(?:-name)?\s*:\s*([\w-]+)", text))
    used |= set(re.findall(r"animation\s*:[^;]*?\b([a-z][\w-]*-(?:draw|pulse|rise|in|fade))\b", text))
    head = ("/* GENERATED by scripts/build_critical_css.py from telos.css + landing.css."
            " Do not edit; rebuild. */\n")
    return head + "\n".join(_emit(kept, used)) + "\n"


if __name__ == "__main__":
    css = build()
    with open(os.path.join(ROOT, OUT), "w", encoding="utf-8", newline="\n") as f:
        f.write(css)
    print(f"{OUT}: {len(css):,} bytes", file=sys.stderr)
