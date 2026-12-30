#!/usr/bin/env python3
"""Publisher template for MyMiniFactory Upload API v2 (dry-run by default).

Requires a MyMiniFactory Premium Creator account and OAuth access token.
Usage:
    python3 scripts/publish_myminifactory.py --slug bot-sentinel-01 --dry-run
    MMF_ACCESS_TOKEN=... python3 scripts/publish_myminifactory.py --slug bot-sentinel-01 --publish
"""

import argparse
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--slug", required=True)
    parser.add_argument("--publish", action="store_true", help="Actually call MMF Upload API v2")
    parser.add_argument("--dry-run", action="store_true", help="Print payload without sending")
    args = parser.parse_args()

    outdir = ROOT / "releases" / args.slug
    listing = json.loads((outdir / "listing.json").read_text(encoding="utf-8"))
    description = (outdir / "DESCRIPTION.md").read_text(encoding="utf-8")

    vpath = outdir / "verification.json"
    if args.publish and not args.dry_run:
        if not vpath.exists():
            raise SystemExit(f"Blocked: run python3 scripts/verify_release.py --slug {args.slug} first.")
        vreport = json.loads(vpath.read_text(encoding="utf-8"))
        if not vreport.get("passed"):
            raise SystemExit(
                f"Blocked by verifier ({vreport.get('checks_passed')}/{vreport.get('checks_total')} passed). "
                "Fix failing checks in verification.json before publishing."
            )

    payload = {
        "name": listing["title"],
        "description": description,
        "tags": listing["tags"],
        "price": listing["price_usd"],
        "visibility": 0,  # Draft / private first for visual QA
    }

    if not args.publish or args.dry_run:
        print("[DRY RUN] Would POST https://www.myminifactory.com/api/v2/object with:")
        print(json.dumps({**payload, "description": f"<{len(description)} chars>"}, indent=2))
        print(f"Then upload STL: {outdir / listing['files']['stl']}")
        return

    token = os.environ.get("MMF_ACCESS_TOKEN")
    if not token:
        raise SystemExit("Set MMF_ACCESS_TOKEN environment variable before using --publish.")

    req = urllib.request.Request(
        "https://www.myminifactory.com/api/v2/object",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            print(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        print(f"[MMF HTTP {exc.code}] Upload API v2 rejected the request.")
        if exc.code in (401, 403):
            print("Note: MMF Upload API v2 requires an OAuth Bearer access token (and a Premium Creator plan for selling).")
        if body:
            print(body[:500])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
