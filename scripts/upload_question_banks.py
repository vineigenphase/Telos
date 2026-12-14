"""Push the December 2026 question banks (TMUA + ESAT) onto the Railway volume.

The kit lives in `tools/question-banks/`, which is gitignored: these are paid
PDFs and the repository is public. They reach production the way the
admissions papers do (scripts/upload_admissions_papers.py), through an
authenticated upload to the running app, which writes to STORAGE_DIR/mocks on
the volume and upserts the `mock_papers` row by slug.

    .venv\\Scripts\\python.exe scripts\\upload_question_banks.py

It reads `manifest.json` (59 items), signs in as an admin, and sends one item
per request to POST /admin/mocks/import-one: the PDF plus that item's fields.

It asks for the admin email and password at the terminal (not echoed, never in
the shell history). For an unattended run set TELOS_ADMIN_EMAIL and
TELOS_ADMIN_PASSWORD instead.

Defaults to https://telosapp.co.uk; pass --base http://127.0.0.1:5000 to try it
against the local dev server first. `--dry-run` lists what it would send and
stops without asking for anything. `--only SLUG` (repeatable) sends just those.

Re-running is safe: an existing slug has its file and metadata replaced, and
its price is left alone, so a price changed at /admin/mocks survives.

Standard library only, for the reason upload_admissions_papers.py gives: it
must work from the system Python as well as the venv's.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

# The HTTP plumbing (cookie session, multipart encoder, credential prompt) is
# the admissions uploader's; one copy of those twenty lines is enough.
from upload_admissions_papers import (  # noqa: E402
    _credentials, _get, _opener, _post_form)

import uuid  # noqa: E402
import urllib.error  # noqa: E402
import urllib.request  # noqa: E402

DEFAULT_MANIFEST = os.path.join(ROOT, "tools", "question-banks", "manifest.json")

# The manifest fields the route stores. question_ids, kind and esat_module are
# kept in the kit only (questions.json is the data; the row is the listing).
FIELDS = ("slug", "title", "subject", "category", "topic", "description",
          "price_pence", "question_count", "suggested_minutes", "sort_order")


def _post_item(opener, url, fields, path, timeout=300):
    """POST one PDF plus form fields as multipart/form-data."""
    boundary = "----telos" + uuid.uuid4().hex
    body = bytearray()
    for k, v in fields.items():
        body += f"--{boundary}\r\n".encode()
        body += f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode()
        body += str(v).encode("utf-8") + b"\r\n"
    name = os.path.basename(path)
    body += f"--{boundary}\r\n".encode()
    body += (f'Content-Disposition: form-data; name="file"; '
             f'filename="{name}"\r\n').encode()
    body += b"Content-Type: application/pdf\r\n\r\n"
    with open(path, "rb") as fh:
        body += fh.read()
    body += b"\r\n" + f"--{boundary}--\r\n".encode()

    req = urllib.request.Request(url, data=bytes(body), method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    req.add_header("Content-Length", str(len(body)))
    req.add_header("Accept", "application/json")
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def form_fields(item):
    """The manifest item as the strings the route reads."""
    out = {}
    for k in FIELDS:
        v = item.get(k)
        if v is not None:
            out[k] = v
    out["also_esat"] = "1" if item.get("also_esat") else "0"
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="https://telosapp.co.uk",
                    help="site to upload to (default: production)")
    ap.add_argument("--manifest", default=DEFAULT_MANIFEST,
                    help="path to manifest.json")
    ap.add_argument("--dry-run", action="store_true",
                    help="list what would be sent and stop")
    ap.add_argument("--only", action="append", default=[], metavar="SLUG",
                    help="send only this slug (repeatable)")
    args = ap.parse_args(argv)

    if not os.path.isfile(args.manifest):
        raise SystemExit(f"no manifest at {args.manifest}")
    kit = os.path.dirname(os.path.abspath(args.manifest))
    with open(args.manifest, encoding="utf-8") as fh:
        items = json.load(fh)
    if args.only:
        items = [i for i in items if i["slug"] in set(args.only)]

    missing = [i["file"] for i in items
               if not os.path.isfile(os.path.join(kit, i["file"]))]
    if missing:
        raise SystemExit("files named in the manifest are missing:\n  "
                         + "\n  ".join(missing))

    print(f"{len(items)} item(s) from {args.manifest}")
    for i in items:
        size = os.path.getsize(os.path.join(kit, i["file"])) / 1024
        print(f"  {i['slug']:<34} {i['subject']:<4} {i['category']:<5} "
              f"{size:>6.0f} KB  {i['title']}")
    if args.dry_run or not items:
        return 0

    email, password = _credentials()
    base = args.base.rstrip("/")
    opener = _opener()

    final_url, _s, _b = _post_form(opener, f"{base}/login",
                                   {"email": email, "password": password})
    if "/login" in final_url:
        raise SystemExit("login failed: check the email and password.")
    print(f"\nsigned in at {base}")

    status, _ = _get(opener, f"{base}/admin/mocks")
    if status != 200:
        raise SystemExit(f"{base}/admin/mocks answered {status}, not 200. "
                         "Either that account is not an admin, or this build "
                         "is not deployed yet.")

    url = f"{base}/admin/mocks/import-one"
    added, updated, failed = [], [], []
    for n, item in enumerate(items, 1):
        path = os.path.join(kit, item["file"])
        status, body = _post_item(opener, url, form_fields(item), path)
        try:
            result = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            result = {}
        action = result.get("action")
        if status == 200 and action in ("added", "updated"):
            (added if action == "added" else updated).append(item["slug"])
            print(f"  {n:>2}/{len(items)} {action:<7} {item['slug']} "
                  f"(id {result.get('id')})")
        else:
            failed.append(item["slug"])
            print(f"  {n:>2}/{len(items)} FAILED  {item['slug']} (HTTP {status}"
                  f"{': ' + result['error'] if result.get('error') else ''})")

    print(f"\nadded {len(added)}, updated {len(updated)}, failed {len(failed)}")
    if failed:
        print("failed: " + ", ".join(failed))
    print(f"Check {base}/admin/mocks and {base}/mocks.")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
