# Telos 2.0 design source ("the marked script")

These files come from the design canvas. They are the reference for the redesign. **They are not app code.**

## screens/ (look at these first)
| File | What it is |
|---|---|
| `landing-1440.png` | Landing page, desktop. Primary target for `templates/landing.html`. |
| `landing-390.png` | The same artboard squeezed to 390px. **Not a finished phone design.** Use it for content order only. On phones: a hamburger or compact nav, hero h1 around 48px, the paper script card full width with topic rows that wrap. |
| `today-1440.png` | Dashboard ("Today"), desktop. Target for `templates/dashboard.html`. |
| `today-phone-390.png` | Dashboard, phone. **This is the real phone design** (bottom tab bar with gold + button). |
| `today-390-fluid.png` | The desktop dashboard squeezed to 390px, for reference only. |
| `interview-1440.png` / `interview-390.png` | Telos Interview home, `templates/interview/index.html`. Same caveat for 390px. |
| `system-tokens.png` | Colours, type, components, radius, motion rules. |

## *.dc.html (exact values)
Each file is one artboard. What matters:
- `style="…"` attributes: the exact colours, sizes, spacing and radii.
- `<helmet><style>`: hover states, keyframes (`.tick` draw, `.rise`, `.chalk`, `.pulse`).
- `renderVals()` at the bottom: the sample data each list renders. In the app this becomes real data from the Flask view.
- Ignore `<x-dc>`, `<sc-for>`, `<sc-if>`, `{{…}}` and `support.js`. They are canvas template syntax. Translate them to Jinja `{% for %}` / `{% if %}` / `{{ }}`.

Colours in the files are hard-coded. In the app, use the CSS variables from `CLAUDE.md` and never paste hex values into templates.
