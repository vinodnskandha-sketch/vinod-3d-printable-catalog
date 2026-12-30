#!/usr/bin/env python3
"""Publisher for Cults3D GraphQL API (`createCreation` mutation).

Requires:
  - CULTS3D_API_USER (your Cults3D nickname)
  - CULTS3D_API_KEY  (from https://cults3d.com/en/api/keys)
  - Public HTTPS URLs for STL/images (Cults3D fetches assets by URL)

Usage:
    python3 scripts/publish_cults3d.py --slug bot-sentinel-01 --dry-run
    python3 scripts/publish_cults3d.py --slug bot-sentinel-01 --file-base-url https://your-host/releases/bot-sentinel-01 --publish
"""

import argparse
import base64
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--slug", required=True)
    parser.add_argument("--file-base-url", help="Public HTTPS base URL hosting the release STL and PNGs")
    parser.add_argument("--category-id", default="Q2F0ZWdvcnkvMQ==", help="Cults3D categoryId (optional override)")
    parser.add_argument("--publish", action="store_true", help="Actually call Cults3D GraphQL createCreation")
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
                f"Blocked by verifier ({vreport.get('checks_passed')}/{vreport.get('checks_total')} passed)."
            )

    file_urls = []
    image_urls = []
    if args.file_base_url:
        base = args.file_base_url.rstrip("/")
        file_urls = [f"{base}/{listing['files']['stl']}"]
        image_urls = [f"{base}/{img}" for img in listing["files"]["images"]]

    variables = {
        "name": listing["title"],
        "description": description,
        "details": "Printed with PLA/PLA+ at 0.12-0.16mm layer height, 15% gyroid infill. See ASSEMBLY_GUIDE.md.",
        "downloadPrice": float(listing["price_usd"]),
        "currency": "USD",
        "fileUrls": file_urls,
        "imageUrls": image_urls,
        "tagNames": listing["tags"][:10],
        "locale": "EN",
    }

    if not args.publish or args.dry_run:
        print("[DRY RUN] Would POST https://cults3d.com/graphql (createCreation) with:")
        print(json.dumps({**variables, "description": f"<{len(description)} chars>"}, indent=2))
        if not args.file_base_url:
            print("Note: Pass --file-base-url https://... so Cults3D can fetch your .stl and .png files,")
            print(f"or upload {outdir / listing['files']['bundle_zip']} directly at https://cults3d.com/en/creations/new")
        return

    user = os.environ.get("CULTS3D_API_USER")
    api_key = os.environ.get("CULTS3D_API_KEY")
    if not user or not api_key:
        raise SystemExit("Set CULTS3D_API_USER and CULTS3D_API_KEY environment variables before using --publish.")

    if not file_urls or not image_urls:
        raise SystemExit(
            "Cults3D GraphQL createCreation requires public HTTPS --file-base-url for STL & PNG files.\n"
            f"Either host releases/{args.slug}/ at a public HTTPS URL and pass --file-base-url, "
            f"or upload {outdir / listing['files']['bundle_zip']} directly at https://cults3d.com/en/creations/new"
        )

    mutation = """
    mutation CreateCreation(
      $name: String!,
      $description: String!,
      $details: String,
      $downloadPrice: Float,
      $currency: CurrencyEnum,
      $fileUrls: [String!]!,
      $imageUrls: [String!]!,
      $tagNames: [String!],
      $locale: LocaleEnum
    ) {
      createCreation(
        name: $name,
        description: $description,
        details: $details,
        downloadPrice: $downloadPrice,
        currency: $currency,
        fileUrls: $fileUrls,
        imageUrls: $imageUrls,
        tagNames: $tagNames,
        locale: $locale
      ) {
        creation {
          id
          url(locale: EN)
        }
        errors
      }
    }
    """

    creds = base64.b64encode(f"{user}:{api_key}".encode("utf-8")).decode("ascii")
    req = urllib.request.Request(
        "https://cults3d.com/graphql",
        data=json.dumps({"query": mutation, "variables": variables}).encode("utf-8"),
        headers={
            "Authorization": f"Basic {creds}",
            "Content-Type": "application/json",
            "User-Agent": "printable-3d-factory/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            print(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        print(f"[Cults3D HTTP {exc.code}] {body[:500]}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
