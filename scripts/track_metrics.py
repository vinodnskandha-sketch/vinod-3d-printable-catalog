#!/usr/bin/env python3
"""Fetch per-model views, downloads, sales & revenue across connected platforms.

Reads API tokens from environment variables when available:
- GUMROAD_ACCESS_TOKEN
- MMF_ACCESS_TOKEN
- CULTS3D_API_USER / CULTS3D_API_KEY

Outputs a markdown dashboard to reports/performance.md (safe read-only).
"""

import argparse
import base64
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = ROOT / "reports"


def fetch_gumroad_products(token: str):
    url = f"https://api.gumroad.com/v2/products?access_token={token}"
    with urllib.request.urlopen(url, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    rows = []
    for p in data.get("products", []):
        rows.append(
            {
                "platform": "Gumroad",
                "name": p.get("name", ""),
                "views": p.get("sales_count", "N/A"),
                "sales": p.get("sales_count", 0),
                "revenue_usd": round(p.get("sales_usd_cents", 0) / 100.0, 2),
                "url": p.get("short_url", ""),
            }
        )
    return rows


def fetch_cults3d_creations(user: str, api_key: str):
    query = """
    query {
      myself {
        user {
          nick
        }
        creationsBatch(limit: 50) {
          results {
            name(locale: EN)
            url(locale: EN)
            viewsCount
            downloadsCount
            price(currency: USD) { cents }
          }
        }
      }
    }
    """
    creds = base64.b64encode(f"{user}:{api_key}".encode("utf-8")).decode("ascii")
    req = urllib.request.Request(
        "https://cults3d.com/graphql",
        data=json.dumps({"query": query}).encode("utf-8"),
        headers={
            "Authorization": f"Basic {creds}",
            "Content-Type": "application/json",
            "User-Agent": "printable-3d-factory/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if data.get("errors"):
        raise RuntimeError(data["errors"][0].get("message", "Cults3D GraphQL error"))
    myself = (data.get("data") or {}).get("myself") or {}
    nick = (myself.get("user") or {}).get("nick")
    results = ((myself.get("creationsBatch") or {}).get("results")) or []
    rows = []
    for item in results:
        rows.append(
            {
                "platform": "Cults3D",
                "name": item.get("name", ""),
                "views": item.get("viewsCount", 0),
                "sales": item.get("downloadsCount", 0),
                "revenue_usd": 0.0,
                "url": item.get("url", ""),
            }
        )
    return nick, rows


def fetch_mmf_objects(token: str, username: str):
    """Fetch user objects from MyMiniFactory API v2 (tries ?key= then Bearer)."""
    url_key = f"https://www.myminifactory.com/api/v2/users/{username}/objects?key={token}"
    req = urllib.request.Request(url_key, headers={"User-Agent": "printable-3d-factory/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code not in (401, 403):
            raise
        url_bearer = f"https://www.myminifactory.com/api/v2/users/{username}/objects"
        req_b = urllib.request.Request(
            url_bearer,
            headers={
                "Authorization": f"Bearer {token}",
                "User-Agent": "printable-3d-factory/1.0",
            },
        )
        with urllib.request.urlopen(req_b, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))

    items = data.get("items") or []
    rows = []
    for item in items:
        rows.append(
            {
                "platform": "MyMiniFactory",
                "name": item.get("name", ""),
                "views": item.get("views", 0),
                "sales": item.get("downloads", 0),
                "revenue_usd": 0.0,
                "url": item.get("url", ""),
            }
        )
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Report connection status without remote calls")
    args = parser.parse_args()

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    def clean_env(name: str):
        val = os.environ.get(name) or ""
        return val.strip().strip('"\'\u201c\u201d\u2018\u2019')

    gumroad_token = clean_env("GUMROAD_ACCESS_TOKEN")
    mmf_token = clean_env("MMF_ACCESS_TOKEN")
    mmf_user = clean_env("MMF_USERNAME")
    cults_user = clean_env("CULTS3D_API_USER")
    cults_key = clean_env("CULTS3D_API_KEY")

    rows = []
    status = {
        "Gumroad": "connected" if gumroad_token else "needs GUMROAD_ACCESS_TOKEN",
        "MyMiniFactory": (
            "connected" if (mmf_token and mmf_user) else ("needs MMF_USERNAME" if mmf_token else "needs MMF_ACCESS_TOKEN")
        ),
        "Cults3D": "connected" if (cults_user and cults_key) else "needs CULTS3D_API_USER + CULTS3D_API_KEY",
    }

    if gumroad_token and not args.dry_run:
        try:
            rows.extend(fetch_gumroad_products(gumroad_token))
            status["Gumroad"] = "verified live"
        except Exception as exc:
            status["Gumroad"] = f"error: {exc}"

    if mmf_token and mmf_user and not args.dry_run:
        try:
            mmf_rows = fetch_mmf_objects(mmf_token, mmf_user)
            rows.extend(mmf_rows)
            status["MyMiniFactory"] = f"verified live ({mmf_user}, {len(mmf_rows)} objects)"
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace").strip().replace("\n", " ")[:120]
            status["MyMiniFactory"] = f"auth/http error ({exc.code}: {detail})" if detail else f"auth/http error ({exc.code})"
        except Exception as exc:
            status["MyMiniFactory"] = f"error: {exc}"

    if cults_user and cults_key and not args.dry_run:
        try:
            nick, cults_rows = fetch_cults3d_creations(cults_user, cults_key)
            rows.extend(cults_rows)
            status["Cults3D"] = f"verified live ({nick or cults_user}, {len(cults_rows)} creations)"
        except urllib.error.HTTPError as exc:
            status["Cults3D"] = f"auth/http error ({exc.code})"
        except Exception as exc:
            status["Cults3D"] = f"error: {exc}"

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# 3D Printable Factory — Performance Report",
        f"_Updated: {now}_",
        "",
        "## Connected Platforms",
        "| Platform | Status |",
        "| --- | --- |",
    ]
    for k, v in status.items():
        lines.append(f"| {k} | {v} |")

    lines.extend(["", "## Per-Model Performance", ""])
    if rows:
        lines.append("| Platform | Model | Views | Sales | Revenue (USD) | Link |")
        lines.append("| --- | --- | ---: | ---: | ---: | --- |")
        for r in rows:
            lines.append(
                f"| {r['platform']} | {r['name']} | {r['views']} | {r['sales']} | ${r['revenue_usd']:.2f} | {r['url']} |"
            )
    else:
        lines.append("_No live sales data yet — sign up and export API tokens to populate live views, sales, and revenue._")

    out_path = REPORTS_DIR / "performance.md"
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {out_path}")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
