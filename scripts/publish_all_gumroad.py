#!/usr/bin/env python3
"""Batch-publish all 15/15 verified models to Gumroad and record live URLs in catalog/queue.json.

Usage:
    python3 scripts/publish_all_gumroad.py --dry-run
    python3 scripts/publish_all_gumroad.py --publish
"""

import argparse
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUEUE_PATH = ROOT / "catalog" / "queue.json"
RELEASES_DIR = ROOT / "releases"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--publish", action="store_true", help="Actually publish to Gumroad")
    parser.add_argument("--dry-run", action="store_true", help="List eligible verified models without sending")
    parser.add_argument("--limit", type=int, default=8, help="Max models to publish per day (default 8, safely under 10/day cap)")
    args = parser.parse_args()

    items = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    eligible = []
    for it in items:
        if it.get("gumroad_url"):
            continue
        vpath = RELEASES_DIR / it["id"] / "verification.json"
        if not vpath.exists():
            continue
        vr = json.loads(vpath.read_text(encoding="utf-8"))
        if vr.get("passed"):
            eligible.append(it)

    eligible = eligible[: args.limit]
    if not eligible:
        print("No unpublished verified (15/15) models ready to push.")
        return

    print(f"Found {len(eligible)} verified models ready for Gumroad:")
    for it in eligible:
        print(f"  - {it['id']} | {it['name']} | ${it['price_usd']:.2f}")

    if not args.publish or args.dry_run:
        print("\n[DRY RUN] Re-run with --publish to create these Gumroad listings.")
        return

    token = (os.environ.get("GUMROAD_ACCESS_TOKEN") or "").strip().strip('"\'\u201c\u201d')
    if not token:
        raise SystemExit("Set GUMROAD_ACCESS_TOKEN environment variable before using --publish.")

    published = 0
    for it in eligible:
        slug = it["id"]
        outdir = RELEASES_DIR / slug
        listing = json.loads((outdir / "listing.json").read_text(encoding="utf-8"))
        description = (outdir / "DESCRIPTION.md").read_text(encoding="utf-8")

        form = {
            "access_token": token,
            "name": listing["title"],
            "price": int(round(float(listing["price_usd"]) * 100)),
            "currency": "usd",
            "description": description,
            "custom_permalink": slug,
            "tags[]": listing["tags"][:5],
        }
        data = urllib.parse.urlencode(form, doseq=True).encode("utf-8")
        req = urllib.request.Request("https://api.gumroad.com/v2/products", data=data, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                res = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            print(f"[STOPPED at HTTP {exc.code}] {slug}: {body[:300]}")
            if exc.code in (429, 400, 403):
                print("Daily Gumroad quota likely reached — remaining models stay queued for tomorrow's batch.")
                break
            raise

        if res.get("success") and res.get("product"):
            url = res["product"].get("short_url") or res["product"].get("landing_url")
            it["status"] = "published_gumroad"
            it["gumroad_url"] = url
            it["gumroad_product_id"] = res["product"].get("id")
            QUEUE_PATH.write_text(json.dumps(items, indent=2) + "\n", encoding="utf-8")
            published += 1
            print(f"[PUBLISHED {published}/{len(eligible)}] {slug} -> {url}")
        else:
            print(f"[STOPPED] {slug}: {res}")
            if "limit" in str(res).lower() or "day" in str(res).lower():
                print("Daily Gumroad quota reached — remaining models stay queued for tomorrow's batch.")
                break
        time.sleep(1.5)

    print(f"\nDone: published {published}/{len(eligible)} models to Gumroad.")
    print("Run `python3 scripts/track_metrics.py` and refresh http://127.0.0.1:8790")


if __name__ == "__main__":
    main()
