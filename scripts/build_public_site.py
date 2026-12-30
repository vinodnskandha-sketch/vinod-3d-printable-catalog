#!/usr/bin/env python3
"""Generate a clean, spam-safe static GitHub Pages catalog (`docs/index.html`).

Includes:
- Free open-source sample STL (`gadget-wall-hook-01.stl`) in `docs/free/`
- Studio hero renders copied into `docs/assets/`
- Direct Buy links to Gumroad & Cults3D for every verified model & bundle

Usage:
    python3 scripts/build_public_site.py
"""

import html
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUEUE_PATH = ROOT / "catalog" / "queue.json"
CONFIG_PATH = ROOT / "catalog" / "config.json"
RELEASES_DIR = ROOT / "releases"
DOCS_DIR = ROOT / "docs"
ASSETS_DIR = DOCS_DIR / "assets"
FREE_DIR = DOCS_DIR / "free"

FREE_SAMPLE_SLUGS = ["gadget-wall-hook-01"]
GUMROAD_STORE_URL = "https://vinodskandha.gumroad.com"
CULTS3D_STORE_URL = "https://cults3d.com/en/users/vinodnskandha/3d-models"


def main():
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    items = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    FREE_DIR.mkdir(parents=True, exist_ok=True)

    verified_items = []
    for it in items:
        slug = it["id"]
        vpath = RELEASES_DIR / slug / "verification.json"
        if not vpath.exists():
            continue
        vr = json.loads(vpath.read_text(encoding="utf-8"))
        if not vr.get("passed"):
            continue

        hero_src = RELEASES_DIR / slug / "hero.png"
        hero_rel = None
        if hero_src.exists():
            dst = ASSETS_DIR / f"{slug}.png"
            shutil.copy2(hero_src, dst)
            hero_rel = f"assets/{slug}.png"

        free_stl_rel = None
        if slug in FREE_SAMPLE_SLUGS:
            stl_src = RELEASES_DIR / slug / f"{slug}.stl"
            guide_src = RELEASES_DIR / slug / "ASSEMBLY_GUIDE.md"
            if stl_src.exists():
                shutil.copy2(stl_src, FREE_DIR / f"{slug}.stl")
                free_stl_rel = f"free/{slug}.stl"
            if guide_src.exists():
                shutil.copy2(guide_src, FREE_DIR / f"{slug}_GUIDE.md")

        verified_items.append(
            {
                **it,
                "hero_rel": hero_rel,
                "free_stl_rel": free_stl_rel,
                "gumroad_link": it.get("gumroad_url") or f"{GUMROAD_STORE_URL}/l/{slug}",
            }
        )

    esc = html.escape
    brand = config.get("brand_name", "Vinod N 3D Studio")
    author = config.get("author_name", "Vinod N")
    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    bundles = [x for x in verified_items if x.get("archetype") == "bundle"]
    singles = [x for x in verified_items if x.get("archetype") != "bundle"]
    free_samples = [x for x in verified_items if x.get("free_stl_rel")]

    def render_card(m, is_bundle=False):
        img = f'<img src="{esc(m["hero_rel"])}" alt="{esc(m["name"])}" loading="lazy" />' if m.get("hero_rel") else ""
        qa = m.get("qa") or {}
        dims = qa.get("dimensions_mm")
        dim_txt = f"{dims['x']}×{dims['y']}×{dims['z']} mm" if dims else "Multi-model pack"
        badge = '<span class="tag bundle">Bundle · Save 33%</span>' if is_bundle else '<span class="tag">Watertight STL + BLEND</span>'
        free_btn = (
            f'<a class="btn free" href="{esc(m["free_stl_rel"])}" download>Download Free STL</a>'
            if m.get("free_stl_rel")
            else ""
        )
        buy_btn = f'<a class="btn primary" href="{esc(m["gumroad_link"])}" target="_blank" rel="noopener">Get on Gumroad (${m["price_usd"]:.2f}) ↗</a>'
        cults_btn = (
            f'<a class="btn ghost" href="{esc(m["cults3d_url"])}" target="_blank" rel="noopener">Cults3D ↗</a>'
            if m.get("cults3d_url")
            else ""
        )
        return f"""
        <article class="card">
          <div class="thumb">{img}</div>
          <div class="body">
            <div class="meta-row">{badge}<span class="dim">{esc(dim_txt)}</span></div>
            <h3>{esc(m['name'])}</h3>
            <p>{esc(m.get('summary', ''))}</p>
            <div class="btns">{free_btn}{buy_btn}{cults_btn}</div>
          </div>
        </article>"""

    free_html = "".join(render_card(m) for m in free_samples)
    bundle_html = "".join(render_card(m, is_bundle=True) for m in bundles)
    single_html = "".join(render_card(m) for m in singles)

    page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{esc(brand)} — Open 3D Printable STL Catalog</title>
  <meta name="description" content="Watertight, print-ready 3D printable STL & Blender models by {esc(author)}: desk gadgets, precision sundials, shadow lamps, planters, and collectible figurines." />
  <style>
    :root {{ --bg:#0d1117; --card:#161b22; --border:#2a313c; --text:#e6edf3; --muted:#8b949e; --accent:#58a6ff; --ok:#2ea043; --gold:#d29922; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; background:var(--bg); color:var(--text); line-height:1.5; }}
    .wrap {{ max-width:1160px; margin:0 auto; padding:32px 20px 72px; }}
    .hero {{ border:1px solid var(--border); background:linear-gradient(135deg,#131b26,#182230); border-radius:16px; padding:32px; margin-bottom:32px; }}
    .hero h1 {{ margin:0 0 8px; font-size:28px; }}
    .hero p {{ margin:0 0 18px; color:var(--muted); max-width:700px; }}
    .hero-links {{ display:flex; gap:10px; flex-wrap:wrap; }}
    h2 {{ margin:36px 0 14px; font-size:19px; }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(270px,1fr)); gap:16px; }}
    .card {{ background:var(--card); border:1px solid var(--border); border-radius:12px; overflow:hidden; display:flex; flex-direction:column; }}
    .thumb {{ height:210px; background:#0b0f14; display:flex; align-items:center; justify-content:center; }}
    .thumb img {{ width:100%; height:100%; object-fit:cover; }}
    .body {{ padding:14px 16px; display:flex; flex-direction:column; gap:8px; flex:1; }}
    .meta-row {{ display:flex; justify-content:space-between; align-items:center; gap:8px; font-size:11px; }}
    .tag {{ background:#1d2836; color:#79c0ff; padding:2px 8px; border-radius:999px; font-weight:600; }}
    .tag.bundle {{ background:#3b2a0d; color:#f2cc60; }}
    .dim {{ color:var(--muted); }}
    .card h3 {{ margin:0; font-size:15px; }}
    .card p {{ margin:0; font-size:12.5px; color:var(--muted); flex:1; }}
    .btns {{ display:flex; gap:8px; flex-wrap:wrap; margin-top:8px; }}
    .btn {{ display:inline-block; padding:7px 11px; border-radius:8px; font-size:12px; font-weight:600; text-decoration:none; border:1px solid var(--border); color:var(--text); }}
    .btn.primary {{ background:#1f6feb; border-color:#388bfd; color:#fff; }}
    .btn.free {{ background:#1b4721; border-color:#2ea043; color:#7ee787; }}
    .btn.ghost {{ background:transparent; }}
    footer {{ margin-top:48px; padding-top:18px; border-top:1px solid var(--border); color:var(--muted); font-size:12px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <section class="hero">
      <h1>{esc(brand)} — 3D Printable Catalog</h1>
      <p>Every model is verified watertight (0 non-manifold edges), pre-scaled in millimeters for FDM &amp; resin printers, and shipped with Blender source files and assembly/print guides.</p>
      <div class="hero-links">
        <a class="btn primary" href="{GUMROAD_STORE_URL}" target="_blank" rel="noopener">Full Gumroad Store ↗</a>
        <a class="btn ghost" href="{CULTS3D_STORE_URL}" target="_blank" rel="noopener">Cults3D Profile ↗</a>
      </div>
    </section>

    <h2>Free Open-Source Sample Print</h2>
    <section class="grid">{free_html}</section>

    <h2>Discounted Collector Bundles (Save 33%)</h2>
    <section class="grid">{bundle_html}</section>

    <h2>All Verified 3D Printable Models ({len(singles)})</h2>
    <section class="grid">{single_html}</section>

    <footer>
      Designed by {esc(author)} ({esc(brand)}) · Catalog updated {updated} · All STL meshes verified manifold before release.
    </footer>
  </div>
</body>
</html>"""

    (DOCS_DIR / "index.html").write_text(page, encoding="utf-8")
    print(f"[SITE OK] Built {DOCS_DIR / 'index.html'} with {len(verified_items)} verified items ({len(free_samples)} free sample, {len(bundles)} bundles, {len(singles)} singles).")


if __name__ == "__main__":
    main()
