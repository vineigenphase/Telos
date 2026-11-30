---
description: Start or continue the Telos 2.0 "marked script" redesign
---

1. Run the steps in `.claude/commands/reload-telos.md` and report briefly.
2. Re-read the "Current workstream" section of `CLAUDE.md`. The design canvas linked there is the source of truth.
3. Check out branch `redesign-v2` (create it from `main` if it doesn't exist) and work out which work-order step is next from the git log.
4. Do that one step. Run `railway run ".venv\Scripts\python.exe" "tests\run_all.py"`, fix failures, commit, push the branch, show the owner what changed, then stop and wait for "next".
5. Never merge to `main` yourself — that deploys to telosapp.co.uk.
