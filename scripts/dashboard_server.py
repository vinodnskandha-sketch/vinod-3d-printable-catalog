#!/usr/bin/env python3
"""Zero-dependency local UI dashboard & JSON API for Printable 3D Factory.

Designed for easy integration into a local runflow engine on a dedicated port.

Usage:
    python3 scripts/dashboard_server.py --port 8787
    # Open http://127.0.0.1:8787
    # JSON API: http://127.0.0.1:8787/api/status
"""

import argparse
import html
import json
import mimetypes
import re
import subprocess
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
QUEUE_PATH = ROOT / "catalog" / "queue.json"
CONFIG_PATH = ROOT / "catalog" / "config.json"
REPORTS_PATH = ROOT / "reports" / "performance.md"
RELEASES_DIR = ROOT / "releases"


def parse_performance_md():
    platforms = []
    rows = []
    updated = "Never"
    if not REPORTS_PATH.exists():
        return {"updated": updated, "platforms": platforms, "rows": rows}

    text = REPORTS_PATH.read_text(encoding="utf-8")
    m = re.search(r"_Updated:\s*(.+?)_", text)
    if m:
        updated = m.group(1).strip()

    section = None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("## Connected Platforms"):
            section = "platforms"
            continue
        if s.startswith("## Per-Model Performance"):
            section = "rows"
            continue
        if not s.startswith("|") or s.startswith("| ---") or s.startswith("| Platform"):
            continue
        cols = [c.strip() for c in s.strip("|").split("|")]
        if section == "platforms" and len(cols) >= 2:
            platforms.append({"platform": cols[0], "status": cols[1]})
        elif section == "rows" and len(cols) >= 6:
            rows.append(
                {
                    "platform": cols[0],
                    "model": cols[1],
                    "views": cols[2],
                    "sales": cols[3],
                    "revenue_usd": cols[4],
                    "url": cols[5],
                }
            )
    return {"updated": updated, "platforms": platforms, "rows": rows}


def build_status_payload():
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8")) if CONFIG_PATH.exists() else {}
    queue = json.loads(QUEUE_PATH.read_text(encoding="utf-8")) if QUEUE_PATH.exists() else []
    perf = parse_performance_md()

    items = []
    for it in queue:
        slug = it.get("id", "")
        rdir = RELEASES_DIR / slug
        hero = f"/releases/{slug}/hero.png" if (rdir / "hero.png").exists() else None
        vpath = rdir / "verification.json"
        verification = it.get("verification")
        if vpath.exists():
            vr = json.loads(vpath.read_text(encoding="utf-8"))
            verification = {
                "passed": vr.get("passed", False),
                "score": vr.get("score", 0),
                "checks_passed": vr.get("checks_passed", 0),
                "checks_total": vr.get("checks_total", 0),
            }
        # Match live performance metrics by slug or model name
        slug_views = 0
        slug_sales = 0
        slug_rev = 0.0
        for r in perf["rows"]:
            url_l = str(r.get("url", "")).lower()
            name_l = str(r.get("model", "")).lower()
            if (slug and slug.lower() in url_l) or (it.get("name", "").lower() and it.get("name", "").lower() in name_l):
                try:
                    slug_views += int(str(r.get("views", 0)).replace(",", ""))
                except ValueError:
                    pass
                try:
                    slug_sales += int(str(r.get("sales", 0)).replace(",", ""))
                except ValueError:
                    pass
                try:
                    slug_rev += float(str(r.get("revenue_usd", 0)).replace("$", "").replace(",", ""))
                except ValueError:
                    pass

        items.append(
            {
                "id": slug,
                "name": it.get("name", slug),
                "series": it.get("series", ""),
                "archetype": it.get("archetype", ""),
                "regions": it.get("regions", ["GLOBAL"]),
                "price_usd": it.get("price_usd", 0),
                "status": it.get("status", "pending"),
                "gumroad_url": it.get("gumroad_url"),
                "mmf_url": it.get("mmf_url"),
                "cults3d_url": it.get("cults3d_url"),
                "hero_url": hero,
                "side_url": f"/releases/{slug}/side.png" if (rdir / "side.png").exists() else None,
                "back_url": f"/releases/{slug}/back.png" if (rdir / "back.png").exists() else None,
                "local_paths": {
                    "folder": str(rdir) if rdir.exists() else None,
                    "stl": str(rdir / f"{slug}.stl") if (rdir / f"{slug}.stl").exists() else None,
                    "blend": str(rdir / f"{slug}.blend") if (rdir / f"{slug}.blend").exists() else None,
                    "bundle_zip": str(rdir / f"{slug}_bundle.zip") if (rdir / f"{slug}_bundle.zip").exists() else None,
                    "hero_png": str(rdir / "hero.png") if (rdir / "hero.png").exists() else None,
                    "side_png": str(rdir / "side.png") if (rdir / "side.png").exists() else None,
                    "back_png": str(rdir / "back.png") if (rdir / "back.png").exists() else None,
                    "description_md": str(rdir / "DESCRIPTION.md") if (rdir / "DESCRIPTION.md").exists() else None,
                },
                "views": slug_views,
                "leads_or_sales": slug_sales,
                "revenue_usd": round(slug_rev, 2),
                "verification": verification,
                "has_bundle": (rdir / f"{slug}_bundle.zip").exists(),
                "built_at": it.get("built_at"),
            }
        )

    total_revenue = 0.0
    for r in perf["rows"]:
        try:
            total_revenue += float(str(r["revenue_usd"]).replace("$", "").replace(",", ""))
        except ValueError:
            pass

    summary = {
        "total_models": len(items),
        "verified": sum(1 for x in items if (x.get("verification") or {}).get("passed")),
        "published": sum(1 for x in items if str(x.get("status", "")).startswith("published") or x.get("gumroad_url")),
        "pending_or_backlog": sum(1 for x in items if x.get("status") in ("pending", "backlog")),
        "total_revenue_usd": round(total_revenue, 2),
    }

    return {
        "brand": config.get("brand_name", "Vinod N 3D Studio"),
        "author": config.get("author_name", "Vinod N"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "performance_updated": perf["updated"],
        "summary": summary,
        "platforms": perf["platforms"],
        "models": items,
        "performance_rows": perf["rows"],
    }


def render_html(data):
    s = data["summary"]
    esc = html.escape

    platform_rows = "".join(
        f"""<tr>
            <td><strong>{esc(p['platform'])}</strong></td>
            <td><span class="badge {'ok' if 'verified' in p['status'] else ('warn' if 'token' in p['status'] else 'bad')}">{esc(p['status'])}</span></td>
        </tr>"""
        for p in data["platforms"]
    ) or '<tr><td colspan="2" class="muted">No report yet — run <code>python3 scripts/track_metrics.py</code>.</td></tr>'

    perf_rows = "".join(
        f"""<tr>
            <td>{esc(r['platform'])}</td>
            <td>{esc(r['model'])}</td>
            <td class="num">{esc(str(r['views']))}</td>
            <td class="num">{esc(str(r['sales']))}</td>
            <td class="num">{esc(str(r['revenue_usd']))}</td>
            <td>{'<a href="' + esc(r['url']) + '" target="_blank" rel="noopener">Open ↗</a>' if r['url'].startswith('http') else '—'}</td>
        </tr>"""
        for r in data["performance_rows"]
    ) or '<tr><td colspan="6" class="muted">No live listings returned yet.</td></tr>'

    matrix_rows = ""
    for m in data["models"]:
        v = m.get("verification")
        if v:
            vbadge = f'<span class="badge {"ok" if v["passed"] else "bad"}">{v["checks_passed"]}/{v["checks_total"]}</span>'
        else:
            vbadge = '<span class="badge muted-bg">Pending</span>'
        date_str = str(m.get("built_at") or "—")[:10]
        regions_str = ", ".join(m.get("regions") or ["GLOBAL"])
        gm_cell = (
            f'<a class="badge ok" href="{esc(m["gumroad_url"])}" target="_blank" rel="noopener">LIVE ↗</a>'
            if m.get("gumroad_url")
            else '<span class="badge muted-bg">Not live</span>'
        )
        mmf_cell = (
            f'<a class="badge ok" href="{esc(m["mmf_url"])}" target="_blank" rel="noopener">LIVE ↗</a>'
            if m.get("mmf_url")
            else ('<a class="badge warn" href="https://www.myminifactory.com/upload" target="_blank" rel="noopener">Upload ↗</a>' if m.get("has_bundle") else '<span class="badge muted-bg">Pending</span>')
        )
        c3d_cell = (
            f'<a class="badge ok" href="{esc(m["cults3d_url"])}" target="_blank" rel="noopener">LIVE ↗</a>'
            if m.get("cults3d_url")
            else ('<a class="badge warn" href="https://cults3d.com/en/creations/new" target="_blank" rel="noopener">Upload ↗</a>' if m.get("has_bundle") else '<span class="badge muted-bg">Pending</span>')
        )
        if m.get("hero_url"):
            imgs_json = esc(json.dumps([u for u in (m.get("hero_url"), m.get("side_url"), m.get("back_url")) if u]))
            direct_links = " · ".join(
                f'<a href="{esc(u)}" target="_blank" rel="noopener">{lbl}</a>'
                for lbl, u in (("Hero", m.get("hero_url")), ("Side", m.get("side_url")), ("Back", m.get("back_url")))
                if u
            )
            preview_btn = (
                f'<button class="refresh small-btn" data-name="{esc(m["name"])}" data-imgs="{imgs_json}" onclick="openPreview(this)">Modal</button>'
                f'<div style="font-size:11px;margin-top:4px;">{direct_links}</div>'
            )
        else:
            preview_btn = '<span class="muted">—</span>'
        lp = m.get("local_paths") or {}
        if lp.get("folder"):
            path_bits = []
            if lp.get("stl"):
                path_bits.append(
                    f'<div><strong>STL:</strong> <code>{esc(lp["stl"])}</code> '
                    f'<button class="copy-btn" data-copy="{esc(lp["stl"])}" onclick="copyPath(this)">Copy</button></div>'
                )
            if lp.get("bundle_zip"):
                path_bits.append(
                    f'<div><strong>ZIP:</strong> <code>{esc(lp["bundle_zip"])}</code> '
                    f'<button class="copy-btn" data-copy="{esc(lp["bundle_zip"])}" onclick="copyPath(this)">Copy</button></div>'
                )
            if lp.get("hero_png"):
                path_bits.append(
                    f'<div><strong>IMG:</strong> <code>{esc(lp["hero_png"])}</code> '
                    f'<button class="copy-btn" data-copy="{esc(lp["hero_png"])}" onclick="copyPath(this)">Copy</button></div>'
                )
            path_bits.append(
                f'<div><strong>Folder:</strong> '
                f'<button class="copy-btn open-btn" data-slug="{esc(m["id"])}" onclick="openFolder(this)">Open in Finder ↗</button> '
                f'<button class="copy-btn" data-copy="{esc(lp["folder"])}" onclick="copyPath(this)">Copy Path</button></div>'
            )
            paths_cell = f'<div class="paths-box">{"".join(path_bits)}</div>'
        else:
            paths_cell = '<span class="muted">Not built yet</span>'

        matrix_rows += f"""<tr>
            <td><strong>{esc(m['name'])}</strong><br/><code>{esc(m['id'])}</code></td>
            <td>{esc(date_str)}</td>
            <td class="num">${m['price_usd']:.2f}</td>
            <td class="num">{m['views']} / {m['leads_or_sales']}</td>
            <td>{esc(regions_str)}</td>
            <td>{vbadge}</td>
            <td>{gm_cell}</td>
            <td>{mmf_cell}</td>
            <td>{c3d_cell}</td>
            <td>{preview_btn}</td>
            <td>{paths_cell}</td>
        </tr>"""

    model_cards = ""
    for m in data["models"]:
        v = m.get("verification")
        if v:
            vbadge = f'<span class="badge {"ok" if v["passed"] else "bad"}">{v["checks_passed"]}/{v["checks_total"]} ({v["score"]}%)</span>'
        else:
            vbadge = '<span class="badge muted-bg">unbuilt</span>'
        st = m["status"]
        st_cls = "ok" if "published" in st else ("warn" if st == "verified" else "muted-bg")
        thumb = (
            f'<img src="{esc(m["hero_url"])}" alt="{esc(m["name"])}" />'
            if m.get("hero_url")
            else '<div class="placeholder">Planned</div>'
        )
        link_html = (
            f'<a class="btn" href="{esc(m["gumroad_url"])}" target="_blank" rel="noopener">Live on Gumroad ↗</a>'
            if m.get("gumroad_url")
            else ""
        )
        regions = ", ".join(m.get("regions") or ["GLOBAL"])
        model_cards += f"""
        <article class="card">
          <div class="thumb">{thumb}</div>
          <div class="card-body">
            <div class="row-top">
              <span class="badge {st_cls}">{esc(st)}</span>
              {vbadge}
            </div>
            <h3>{esc(m['name'])}</h3>
            <p class="meta">{esc(m['series'])} · ${m['price_usd']:.2f} · Regions: {esc(regions)}</p>
            <div class="actions">
              <code>{esc(m['id'])}</code>
              {link_html}
            </div>
          </div>
        </article>"""

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{esc(data['brand'])} — Live Dashboard</title>
  <style>
    :root {{
      --bg: #0d1117; --surface: #161b22; --border: #2a313c;
      --text: #e6edf3; --muted: #8b949e; --accent: #58a6ff;
      --ok-bg: #123322; --ok-fg: #3fb950;
      --warn-bg: #3b2a0d; --warn-fg: #d29922;
      --bad-bg: #3d1818; --bad-fg: #f85149;
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: var(--bg); color: var(--text); }}
    .wrap {{ max-width: 1180px; margin: 0 auto; padding: 28px 20px 60px; }}
    header {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 24px; }}
    h1 {{ margin: 0; font-size: 22px; }}
    h2 {{ font-size: 16px; margin: 28px 0 12px; color: var(--text); }}
    .sub {{ color: var(--muted); font-size: 13px; margin-top: 4px; }}
    .refresh {{ background: var(--surface); color: var(--text); border: 1px solid var(--border); padding: 8px 14px; border-radius: 8px; cursor: pointer; font-size: 13px; }}
    .refresh:hover {{ border-color: var(--accent); }}
    .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-bottom: 22px; }}
    .kpi {{ background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }}
    .kpi .label {{ font-size: 12px; color: var(--muted); }}
    .kpi .val {{ font-size: 24px; font-weight: 700; margin-top: 4px; }}
    .panel {{ background: var(--surface); border: 1px solid var(--border); border-radius: 10px; overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ padding: 10px 14px; border-bottom: 1px solid var(--border); text-align: left; }}
    tr:last-child td {{ border-bottom: none; }}
    th {{ color: var(--muted); font-weight: 600; font-size: 12px; text-transform: uppercase; letter-spacing: .04em; }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; }}
    .ok {{ background: var(--ok-bg); color: var(--ok-fg); }}
    .warn {{ background: var(--warn-bg); color: var(--warn-fg); }}
    .bad {{ background: var(--bad-bg); color: var(--bad-fg); }}
    .muted-bg {{ background: #21262d; color: var(--muted); }}
    .muted {{ color: var(--muted); }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 14px; }}
    .card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; }}
    .thumb {{ height: 180px; background: #0f141b; display: flex; align-items: center; justify-content: center; }}
    .thumb img {{ width: 100%; height: 100%; object-fit: cover; }}
    .placeholder {{ color: var(--muted); font-size: 12px; letter-spacing: .08em; text-transform: uppercase; }}
    .card-body {{ padding: 12px 14px; display: flex; flex-direction: column; gap: 6px; flex: 1; }}
    .row-top {{ display: flex; justify-content: space-between; align-items: center; gap: 6px; }}
    .card h3 {{ margin: 4px 0 0; font-size: 14px; line-height: 1.3; }}
    .meta {{ margin: 0; color: var(--muted); font-size: 12px; }}
    .actions {{ margin-top: auto; padding-top: 8px; display: flex; justify-content: space-between; align-items: center; gap: 8px; }}
    code {{ font-size: 11px; color: var(--muted); }}
    a {{ color: var(--accent); text-decoration: none; }}
    a.btn {{ font-size: 12px; font-weight: 600; }}
    .paths-box {{ font-size: 11px; line-height: 1.5; max-width: 340px; word-break: break-all; }}
    .copy-btn {{ background: #21262d; color: var(--text); border: 1px solid var(--border); border-radius: 5px; padding: 1px 6px; font-size: 10px; cursor: pointer; margin-left: 4px; }}
    .copy-btn:hover {{ border-color: var(--accent); }}
    .open-btn {{ background: #16304d; border-color: #2f5d8a; color: #79c0ff; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>{esc(data['brand'])} — Live Status Dashboard</h1>
        <div class="sub">Designer: {esc(data['author'])} · Report updated: {esc(data['performance_updated'])} · API: <code>/api/status</code></div>
      </div>
      <button class="refresh" onclick="location.reload()">Refresh</button>
    </header>

    <section class="kpis">
      <div class="kpi"><div class="label">Total Catalog</div><div class="val">{s['total_models']}</div></div>
      <div class="kpi"><div class="label">Verified (15/15)</div><div class="val">{s['verified']}</div></div>
      <div class="kpi"><div class="label">Published Live</div><div class="val">{s['published']}</div></div>
      <div class="kpi"><div class="label">Queued / Backlog</div><div class="val">{s['pending_or_backlog']}</div></div>
      <div class="kpi"><div class="label">Live Revenue (USD)</div><div class="val">${s['total_revenue_usd']:.2f}</div></div>
    </section>

    <h2>Connected Platforms</h2>
    <div class="panel"><table><thead><tr><th>Platform</th><th>Status</th></tr></thead><tbody>{platform_rows}</tbody></table></div>

    <h2>Live Store Performance</h2>
    <div class="panel"><table><thead><tr><th>Platform</th><th>Model</th><th class="num">Views</th><th class="num">Sales</th><th class="num">Revenue</th><th>Link</th></tr></thead><tbody>{perf_rows}</tbody></table></div>

    <h2>Platform Publishing Matrix</h2>
    <div class="panel">
      <table>
        <thead>
          <tr>
            <th>Model Name</th>
            <th>Date</th>
            <th class="num">Price</th>
            <th class="num">Views / Sales</th>
            <th>Regions</th>
            <th>QA</th>
            <th>Gumroad</th>
            <th>MyMiniFactory</th>
            <th>Cults3D</th>
            <th>Rendered Previews</th>
            <th>Source File Paths (Model &amp; Images)</th>
          </tr>
        </thead>
        <tbody>{matrix_rows}</tbody>
      </table>
    </div>

    <h2>3D Printable Catalog & Release Status</h2>
    <section class="grid">{model_cards}</section>
  </div>
  <div id="modal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,.82);z-index:99;align-items:center;justify-content:center;padding:24px;" onclick="if(event.target===this)this.style.display='none'">
    <div style="background:var(--surface);border:1px solid var(--border);border-radius:12px;max-width:960px;width:100%;padding:18px;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
        <strong id="modal-title" style="font-size:15px;"></strong>
        <button class="refresh" onclick="document.getElementById('modal').style.display='none'">Close</button>
      </div>
      <div id="modal-imgs" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;"></div>
    </div>
  </div>
  <script>
    function copyPath(btn) {{
      navigator.clipboard.writeText(btn.dataset.copy || '').then(() => {{
        const prev = btn.textContent;
        btn.textContent = 'Copied!';
        setTimeout(() => btn.textContent = prev, 1200);
      }});
    }}
    function openFolder(btn) {{
      const slug = encodeURIComponent(btn.dataset.slug || '');
      const prev = btn.textContent;
      fetch('/api/open?slug=' + slug)
        .then(r => r.json())
        .then(d => {{
          btn.textContent = d.ok ? 'Opened!' : 'Error';
          setTimeout(() => btn.textContent = prev, 1200);
        }})
        .catch(() => {{ btn.textContent = 'Error'; setTimeout(() => btn.textContent = prev, 1200); }});
    }}
    function openPreview(btn) {{
      const imgs = JSON.parse(btn.dataset.imgs || '[]');
      document.getElementById('modal-title').textContent = btn.dataset.name;
      document.getElementById('modal-imgs').innerHTML = imgs.map(src => '<img src="' + src + '" style="width:100%;border-radius:8px;border:1px solid var(--border);" />').join('');
      document.getElementById('modal').style.display = 'flex';
    }}
    setTimeout(() => {{
      if (document.getElementById('modal').style.display !== 'flex') location.reload();
    }}, 30000);
  </script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/open":
            qs = parse_qs(parsed.query)
            slug = (qs.get("slug") or [""])[0].strip()
            target = (RELEASES_DIR / slug).resolve()
            if slug and RELEASES_DIR.resolve() in target.parents and target.is_dir():
                subprocess.Popen(["open", str(target)])
                body = json.dumps({"ok": True, "opened": str(target)}).encode("utf-8")
                self.send_response(200)
            else:
                body = json.dumps({"ok": False, "error": "Folder not found"}).encode("utf-8")
                self.send_response(404)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if path == "/api/status":
            body = json.dumps(build_status_payload(), indent=2).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if path == "/" or path == "/index.html":
            body = render_html(build_status_payload()).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if path.startswith("/releases/"):
            rel = path[len("/releases/") :]
            target = (RELEASES_DIR / rel).resolve()
            if RELEASES_DIR.resolve() in target.parents and target.is_file() and target.suffix.lower() in (".png", ".json", ".md"):
                data = target.read_bytes()
                ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

        self.send_response(404)
        self.end_headers()
        self.wfile.write(b"Not found")

    def log_message(self, fmt, *args):
        return


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Dashboard UI: http://{args.host}:{args.port}")
    print(f"JSON API:     http://{args.host}:{args.port}/api/status")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped dashboard server.")


if __name__ == "__main__":
    main()
