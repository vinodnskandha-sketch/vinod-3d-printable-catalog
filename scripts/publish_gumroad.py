#!/usr/bin/env python3
"""Publisher template for Gumroad REST API (dry-run by default).

Usage:
    python3 scripts/publish_gumroad.py --slug bot-sentinel-01 --dry-run
    GUMROAD_ACCESS_TOKEN=... python3 scripts/publish_gumroad.py --slug bot-sentinel-01 --publish
"""

import argparse
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--slug", required=True)
    parser.add_argument("--publish", action="store_true", help="Actually call Gumroad API")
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
        "price": int(round(float(listing["price_usd"]) * 100)),
        "currency": "usd",
        "description": description,
        "custom_permalink": args.slug,
        "tags[]": listing["tags"][:5],
    }

    if not args.publish or args.dry_run:
        print("[DRY RUN] Would POST https://api.gumroad.com/v2/products with:")
        print(json.dumps({**payload, "description": f"<{len(description)} chars>"}, indent=2))
        print(f"Attach bundle file in Gumroad UI or upload endpoint: {outdir / listing['files']['bundle_zip']}")
        return

    token = os.environ.get("GUMROAD_ACCESS_TOKEN")
    if not token:
        raise SystemExit("Set GUMROAD_ACCESS_TOKEN environment variable before using --publish.")

    form = {**payload, "access_token": token}
    data = urllib.parse.urlencode(form, doseq=True).encode("utf-8")
    req = urllib.request.Request("https://api.gumroad.com/v2/products", data=data, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        print(resp.read().decode("utf-8"))


if __name__ == "__main__":
    main()
