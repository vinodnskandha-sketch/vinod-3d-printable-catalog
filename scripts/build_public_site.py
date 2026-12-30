#!/usr/bin/env python3
"""Generate a posh, designer-grade static GitHub Pages 3D Studio storefront (`docs/index.html`).

Features:
- Luxury designer dark & light mode toggle (persisted in localStorage)
- First-visit Privacy & Cookie/Analytics Consent Banner (gates GA4 + GoatCounter cleanly)
- Region filter (ALL / IN / JP / US / GLOBAL) + Category filter + Live Search
- Interactive WebGL 3D STL Previewer modal (Three.js + STLLoader) for free samples & multi-angle render lightbox
- Tiered pricing cards (Free Open-Source / Single STL / Collector Bundles -33% / Commercial Inquiry)
- Direct Email Order & Custom Lead Capture form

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

FREE_SAMPLE_SLUGS = [
    "gadget-wall-hook-01",
    "bot-sentinel-01",
    "gadget-sundial-01",
    "pot-hex-selfwater-01",
    "pot-spiral-twist-01",
    "lamp-shadow-wolf-01",
    "gadget-phone-stand-01",
    "gadget-cable-clip-01",
    "planter-geometric-01",
    "seasonal-newyear-2027-01",
    "shadow-moon-coaster-01",
    "hero-guardian-01",
]
USD_TO_INR = 85
GUMROAD_STORE_URL = "https://vinodskandha.gumroad.com"
CULTS3D_STORE_URL = "https://cults3d.com/en/users/vinodnskandha/3d-models"


def category_of(item: dict) -> str:
    arch = item.get("archetype", "")
    if arch == "bundle":
        return "Bundles"
    if arch in ("hex_pot", "spiral_pot", "home_planter"):
        return "Desk Pots & Planters"
    if arch in ("shadow_lamp", "shadow_caddy", "functional_physics"):
        return "Sundials & Shadow Lamps"
    if arch in ("wall_hook", "functional_gadget"):
        return "Desk Gadgets & Hooks"
    if arch in ("seasonal_newyear", "seasonal_holiday"):
        return "Seasonal & Trophies"
    return "Characters & Heroes"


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
            if not dst.exists() or hero_src.stat().st_mtime > dst.stat().st_mtime:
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
                "category": category_of(it),
                "regions": it.get("regions") or ["GLOBAL"],
                "hero_rel": hero_rel,
                "free_stl_rel": free_stl_rel,
                "gumroad_live": bool(it.get("gumroad_url")),
                "gumroad_link": it.get("gumroad_url") or config.get("direct_payment_url", GUMROAD_STORE_URL),
            }
        )

    esc = html.escape
    brand = config.get("brand_name", "Vinod N 3D Studio")
    author = config.get("author_name", "Vinod N")
    ga4 = (config.get("ga4_measurement_id") or "").strip()
    goat = (config.get("goatcounter_site") or "").strip()
    contact_email = (config.get("contact_email") or "vinodnskandha@gmail.com").strip()
    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    bundles = [x for x in verified_items if x.get("archetype") == "bundle"]
    singles = [x for x in verified_items if x.get("archetype") != "bundle"]
    free_samples = [x for x in verified_items if x.get("free_stl_rel")]

    categories = sorted({x["category"] for x in singles})
    cat_btns = f'<button class="pill active" data-cat="ALL" onclick="setCat(this)">All ({len(singles)})</button>'
    for cat in categories:
        cnt = sum(1 for x in singles if x["category"] == cat)
        cat_btns += f'<button class="pill" data-cat="{esc(cat)}" onclick="setCat(this)">{esc(cat)} ({cnt})</button>'

    region_defs = [("ALL", "All Regions"), ("US", "US"), ("IN", "India"), ("JP", "Japan"), ("GLOBAL", "Global")]
    reg_btns = "".join(
        f'<button class="pill {"active" if code == "ALL" else ""}" data-reg="{code}" onclick="setReg(this)">{label}</button>'
        for code, label in region_defs
    )

    def render_card(m, is_bundle=False):
        img = f'<img src="{esc(m["hero_rel"])}" alt="{esc(m["name"])}" loading="lazy" />' if m.get("hero_rel") else ""
        qa = m.get("qa") or {}
        dims = qa.get("dimensions_mm")
        dim_txt = f"{dims['x']}×{dims['y']}×{dims['z']} mm" if dims else "Multi-Model Pack"
        badge = '<span class="tag bundle">Bundle · Save 33%</span>' if is_bundle else f'<span class="tag">{esc(m["category"])}</span>'
        regs = ",".join(m.get("regions") or ["GLOBAL"])
        free_btn = (
            f'<a class="btn free" href="{esc(m["free_stl_rel"])}" download>Free STL</a>'
            f'<button class="btn ghost" onclick="open3DViewer(\'{esc(m["free_stl_rel"])}\', \'{esc(m["name"])}\')">3D View</button>'
            if m.get("free_stl_rel")
            else f'<button class="btn ghost" onclick="openImgModal(\'{esc(m.get("hero_rel") or "")}\', \'{esc(m["name"])}\', \'{esc(dim_txt)}\')">Inspect</button>'
        )
        inr_price = int(round(float(m["price_usd"]) * USD_TO_INR))
        price_label = f"${m['price_usd']:.2f} / ₹{inr_price}"
        if m.get("gumroad_live"):
            buy_btn = f'<a class="btn primary" href="{esc(m["gumroad_link"])}" target="_blank" rel="noopener">Buy {price_label} ↗</a>'
        else:
            buy_btn = f'<a class="btn order" href="#contact" onclick="prefillOrder(\'{esc(m["id"])}\', \'{esc(m["name"])}\', \'{price_label}\')">Order {price_label}</a>'
        cults_btn = (
            f'<a class="btn ghost" href="{esc(m["cults3d_url"])}" target="_blank" rel="noopener">Cults3D ↗</a>'
            if m.get("cults3d_url")
            else ""
        )
        search_blob = esc(f"{m['name']} {m['id']} {m.get('category','')} {regs} {' '.join(m.get('tags',[]))}".lower())
        return f"""
        <article class="card" data-cat="{esc(m['category'])}" data-reg="{esc(regs)}" data-search="{search_blob}">
          <div class="thumb">{img}</div>
          <div class="body">
            <div class="meta-row">{badge}<span class="dim">{esc(dim_txt)}</span></div>
            <h3>{esc(m['name'])}</h3>
            <p>{esc(m.get('summary', ''))}</p>
            <div class="btns">{buy_btn}{free_btn}{cults_btn}</div>
          </div>
        </article>"""

    free_html = "".join(render_card(m) for m in free_samples)
    bundle_html = "".join(render_card(m, is_bundle=True) for m in bundles)
    single_html = "".join(render_card(m) for m in singles)

    page = f"""<!doctype html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{esc(brand)} — Architectural &amp; Collectible 3D Printable Studio</title>
  <meta name="description" content="Designer 3D printable STL & Blender studio by {esc(author)}: watertight sundials, shadow lamps, modular desk pots, wall hooks, and collectible characters." />
  <style>
    :root {{
      --bg:#0b0e14; --bg2:#121722; --card:#151b26; --border:#242e3f;
      --text:#eef2f7; --muted:#94a3b8; --accent:#c8a45d; --accent-fg:#0b0e14;
      --btn-pri:#c8a45d; --btn-pri-hover:#ddb86f; --ok-bg:#143322; --ok-fg:#5eead4;
      --shadow:0 12px 32px rgba(0,0,0,.35);
    }}
    [data-theme="light"] {{
      --bg:#f7f5f0; --bg2:#efeae1; --card:#ffffff; --border:#e2dcd0;
      --text:#17191e; --muted:#5c6472; --accent:#9a6f24; --accent-fg:#ffffff;
      --btn-pri:#17191e; --btn-pri-hover:#2d323d; --ok-bg:#e6f4ea; --ok-fg:#137333;
      --shadow:0 10px 28px rgba(23,25,30,.07);
    }}
    * {{ box-sizing:border-box; }}
    html {{ scroll-behavior:smooth; }}
    body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Inter","Segoe UI",sans-serif; background:var(--bg); color:var(--text); line-height:1.55; transition:background .2s,color .2s; }}
    nav {{ position:sticky; top:0; z-index:40; backdrop-filter:blur(12px); background:color-mix(in srgb, var(--bg) 84%, transparent); border-bottom:1px solid var(--border); }}
    .nav-in {{ max-width:1220px; margin:0 auto; padding:14px 22px; display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; }}
    .logo {{ font-weight:700; letter-spacing:.04em; font-size:15px; display:flex; align-items:center; gap:8px; }}
    .logo span {{ color:var(--accent); }}
    .nav-actions {{ display:flex; gap:10px; align-items:center; flex-wrap:wrap; }}
    .wrap {{ max-width:1220px; margin:0 auto; padding:34px 22px 84px; }}
    .hero {{ border:1px solid var(--border); background:radial-gradient(circle at top right, color-mix(in srgb, var(--accent) 16%, transparent), transparent 55%), var(--bg2); border-radius:20px; padding:42px 36px; margin-bottom:36px; box-shadow:var(--shadow); }}
    .eyebrow {{ font-size:11px; text-transform:uppercase; letter-spacing:.14em; color:var(--accent); font-weight:700; margin-bottom:10px; }}
    .hero h1 {{ margin:0 0 12px; font-size:clamp(26px,4vw,40px); line-height:1.15; letter-spacing:-.02em; max-width:780px; }}
    .hero p {{ margin:0 0 22px; color:var(--muted); max-width:680px; font-size:15px; }}
    .tiers {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:12px; margin:24px 0 0; }}
    .tier {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:14px 16px; }}
    .tier strong {{ font-size:13px; display:block; margin-bottom:3px; }}
    .tier span {{ font-size:12px; color:var(--muted); }}
    .customizer {{ border:1px solid var(--accent); background:var(--card); border-radius:18px; padding:26px; margin-bottom:36px; box-shadow:var(--shadow); }}
    .cust-grid {{ display:grid; grid-template-columns:1.1fr 1fr; gap:22px; align-items:start; }}
    @media (max-width:860px) {{ .cust-grid {{ grid-template-columns:1fr; }} }}
    .upload-row {{ display:grid; grid-template-columns:repeat(3,1fr); gap:10px; margin:12px 0; }}
    .up-slot {{ border:1px dashed var(--border); border-radius:10px; padding:10px; text-align:center; background:var(--bg); cursor:pointer; font-size:11.5px; color:var(--muted); }}
    .up-slot img {{ width:100%; height:76px; object-fit:cover; border-radius:6px; margin-top:6px; display:none; }}
    .suit-grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(130px,1fr)); gap:8px; margin:10px 0 14px; }}
    .suit-btn {{ border:1px solid var(--border); background:var(--bg); color:var(--text); border-radius:10px; padding:8px 10px; font-size:12px; cursor:pointer; text-align:left; }}
    .suit-btn.active {{ border-color:var(--accent); background:color-mix(in srgb, var(--accent) 18%, transparent); }}
    .preview-stage {{ background:#090c11; border:1px solid var(--border); border-radius:14px; padding:16px; text-align:center; }}
    .preview-stage img.suit-img {{ width:100%; max-height:280px; object-fit:contain; border-radius:10px; }}
    .face-strip {{ display:flex; gap:8px; justify-content:center; margin-top:10px; flex-wrap:wrap; }}
    .face-strip img {{ width:54px; height:54px; object-fit:cover; border-radius:50%; border:2px solid var(--accent); }}
    .step-badge {{ display:inline-block; background:var(--accent); color:var(--accent-fg); font-size:10.5px; font-weight:700; padding:2px 8px; border-radius:999px; margin-right:6px; }}
    h2 {{ margin:42px 0 14px; font-size:20px; letter-spacing:-.01em; }}
    .filter-bar {{ display:flex; flex-direction:column; gap:10px; margin-bottom:18px; background:var(--card); border:1px solid var(--border); padding:14px; border-radius:14px; }}
    .filter-row {{ display:flex; gap:8px; flex-wrap:wrap; align-items:center; }}
    .search {{ background:var(--bg); color:var(--text); border:1px solid var(--border); border-radius:10px; padding:9px 13px; min-width:260px; flex:1; font-size:13px; }}
    .pill {{ background:transparent; color:var(--muted); border:1px solid var(--border); border-radius:999px; padding:6px 12px; font-size:12px; cursor:pointer; font-weight:500; }}
    .pill.active, .pill:hover {{ background:var(--accent); color:var(--accent-fg); border-color:var(--accent); }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(265px,1fr)); gap:18px; }}
    .card {{ background:var(--card); border:1px solid var(--border); border-radius:14px; overflow:hidden; display:flex; flex-direction:column; box-shadow:var(--shadow); transition:transform .16s ease; }}
    .card:hover {{ transform:translateY(-3px); }}
    .thumb {{ height:215px; background:#090c11; display:flex; align-items:center; justify-content:center; overflow:hidden; }}
    .thumb img {{ width:100%; height:100%; object-fit:cover; }}
    .body {{ padding:15px 16px; display:flex; flex-direction:column; gap:7px; flex:1; }}
    .meta-row {{ display:flex; justify-content:space-between; align-items:center; gap:6px; font-size:11px; }}
    .tag {{ background:color-mix(in srgb, var(--accent) 16%, transparent); color:var(--accent); padding:2px 9px; border-radius:999px; font-weight:600; }}
    .tag.bundle {{ background:var(--ok-bg); color:var(--ok-fg); }}
    .dim {{ color:var(--muted); }}
    .card h3 {{ margin:0; font-size:15px; line-height:1.3; }}
    .card p {{ margin:0; font-size:12.5px; color:var(--muted); flex:1; }}
    .btns {{ display:flex; gap:7px; flex-wrap:wrap; margin-top:10px; }}
    .btn {{ display:inline-block; padding:8px 12px; border-radius:9px; font-size:12px; font-weight:600; text-decoration:none; border:1px solid var(--border); color:var(--text); cursor:pointer; background:transparent; }}
    .btn.primary {{ background:var(--btn-pri); border-color:var(--btn-pri); color:var(--accent-fg); }}
    .btn.primary:hover {{ background:var(--btn-pri-hover); }}
    .btn.order {{ border-color:var(--accent); color:var(--accent); }}
    .btn.free {{ background:var(--ok-bg); border-color:var(--ok-fg); color:var(--ok-fg); }}
    .contact-box {{ margin-top:52px; background:var(--card); border:1px solid var(--border); border-radius:16px; padding:28px; max-width:700px; box-shadow:var(--shadow); }}
    .contact-box input, .contact-box textarea {{ width:100%; background:var(--bg); color:var(--text); border:1px solid var(--border); border-radius:10px; padding:10px 13px; margin-bottom:10px; font-size:13px; font-family:inherit; }}
    .modal {{ display:none; position:fixed; inset:0; background:rgba(0,0,0,.82); z-index:90; align-items:center; justify-content:center; padding:20px; }}
    .modal-box {{ background:var(--card); border:1px solid var(--border); border-radius:16px; max-width:860px; width:100%; padding:18px; }}
    #viewer-canvas {{ width:100%; height:440px; background:#090c11; border-radius:10px; display:block; }}
    .consent {{ display:none; position:fixed; left:18px; right:18px; bottom:18px; max-width:740px; margin:0 auto; background:var(--card); border:1px solid var(--accent); border-radius:14px; padding:16px 18px; z-index:100; box-shadow:var(--shadow); }}
    footer {{ margin-top:56px; padding-top:20px; border-top:1px solid var(--border); color:var(--muted); font-size:12px; display:flex; justify-content:space-between; flex-wrap:wrap; gap:10px; }}
  </style>
</head>
<body>
  <nav>
    <div class="nav-in">
      <div class="logo"><span>◆</span> {esc(brand)}</div>
      <div class="nav-actions">
        <a class="btn ghost" href="#free">Free 3D Sample</a>
        <a class="btn ghost" href="#bundles">Bundles</a>
        <a class="btn ghost" href="#catalog">Catalog ({len(singles)})</a>
        <a class="btn ghost" href="#contact">Direct Order</a>
        <button class="btn order" id="theme-btn" onclick="toggleTheme()">Light Mode</button>
      </div>
    </div>
  </nav>

  <div class="wrap">
    <section class="hero">
      <div class="eyebrow">Precision 3D Printable Design Studio · {len(verified_items)} Verified Releases</div>
      <h1>Watertight 3D Printable Objects, Sundials, Shadow Lamps &amp; Collectibles.</h1>
      <p>Every STL is engineered in Blender, verified manifold (0 non-manifold edges), pre-scaled in millimeters for FDM &amp; resin printers, and delivered with editable <code>.BLEND</code> source files and step-by-step print guides.</p>
      <div class="btns">
        <a class="btn primary" href="{GUMROAD_STORE_URL}" target="_blank" rel="noopener">Shop Full Gumroad Store ↗</a>
        <a class="btn ghost" href="{CULTS3D_STORE_URL}" target="_blank" rel="noopener">Cults3D Studio ↗</a>
        <a class="btn free" href="#free">Try Free Interactive 3D Sample</a>
      </div>
      <div class="tiers">
        <div class="tier"><strong>Free Open-Source Hook</strong><span>$0 · Test our print tolerances &amp; inspect live in 3D</span></div>
        <div class="tier"><strong>Single Printable Kits</strong><span>$1.99–$5.99 · Priced $0.50 under market benchmark</span></div>
        <div class="tier"><strong>Collector Bundles</strong><span>Save 33% · Multi-model packs with guides</span></div>
        <div class="tier"><strong>Commercial / Custom</strong><span>Direct email invoice for print-farm licenses</span></div>
      </div>
    </section>

    <h2 id="custom-hero">Custom Face-to-3D Hero Studio (STL + OBJ)</h2>
    <section class="customizer">
      <div class="cust-grid">
        <div>
          <div class="eyebrow">Flagship Experience · Custom 3D Figurine Checkout</div>
          <h3 style="margin:0 0 8px;font-size:20px;">Turn Your Multi-Angle Photos into a 3D Printable Hero</h3>
          <p style="margin:0 0 14px;color:var(--muted);font-size:13px;">Upload front, left, and right side photos, blend them with your favorite original comic-style armor or collector suit, pick STL + OBJ format, and submit for custom sculpting &amp; print-ready delivery.</p>

          <div style="font-size:12px;font-weight:700;"><span class="step-badge">1</span>Upload Multi-Angle Face Photos (Local Browser Preview)</div>
          <div class="upload-row">
            <label class="up-slot">Front View<input type="file" accept="image/*" hidden onchange="previewFace(this,'f-front')" /><img id="f-front" /></label>
            <label class="up-slot">Left Profile<input type="file" accept="image/*" hidden onchange="previewFace(this,'f-left')" /><img id="f-left" /></label>
            <label class="up-slot">Right Profile<input type="file" accept="image/*" hidden onchange="previewFace(this,'f-right')" /><img id="f-right" /></label>
          </div>

          <div style="font-size:12px;font-weight:700;margin-top:12px;"><span class="step-badge">2</span>Choose Character Suit &amp; Blending Style</div>
          <div class="suit-grid">
            <button class="suit-btn active" data-suit="Vanguard Shield Hero" data-img="assets/hero-guardian-01.png" data-stl="free/hero-guardian-01.stl" onclick="pickSuit(this)"><strong>Shield Hero</strong><br/><span style="font-size:11px;color:var(--muted);">Armored w/ Shield</span></button>
            <button class="suit-btn" data-suit="Ironcrest Tech Armor" data-img="assets/hero-aegis-02.png" data-stl="free/bot-sentinel-01.stl" onclick="pickSuit(this)"><strong>Tech Armor</strong><br/><span style="font-size:11px;color:var(--muted);">Reactor Chest Suit</span></button>
            <button class="suit-btn" data-suit="Solaris Golden Knight" data-img="assets/hero-solar-03.png" data-stl="free/bot-sentinel-01.stl" onclick="pickSuit(this)"><strong>Golden Knight</strong><br/><span style="font-size:11px;color:var(--muted);">Crowned Armor</span></button>
            <button class="suit-btn" data-suit="Nightwatch Stealth Suit" data-img="assets/hero-shadow-04.png" data-stl="free/bot-sentinel-01.stl" onclick="pickSuit(this)"><strong>Stealth Suit</strong><br/><span style="font-size:11px;color:var(--muted);">Tactical Matte</span></button>
            <button class="suit-btn" data-suit="Crimson Vanguard Suit" data-img="assets/hero-crimson-05.png" data-stl="free/hero-guardian-01.stl" onclick="pickSuit(this)"><strong>Crimson Suit</strong><br/><span style="font-size:11px;color:var(--muted);">Red &amp; Gold Crest</span></button>
            <button class="suit-btn" data-suit="Mecha Shogun Armor" data-img="assets/bot-shogun-07.png" data-stl="free/bot-sentinel-01.stl" onclick="pickSuit(this)"><strong>Mecha Shogun</strong><br/><span style="font-size:11px;color:var(--muted);">Samurai Mech</span></button>
          </div>

          <div style="font-size:12px;font-weight:700;margin-top:8px;"><span class="step-badge">3</span>Format &amp; Scale</div>
          <div class="btns" style="margin-top:8px;">
            <select id="cust-format" class="btn" style="background:var(--bg);">
              <option value="STL + OBJ + BLEND ($9.99 / ₹849)">STL + OBJ + BLEND ($9.99 / ₹849)</option>
              <option value="STL Only ($7.99 / ₹679)">STL Only ($7.99 / ₹679)</option>
              <option value="Commercial Pack STL + OBJ ($19.99 / ₹1,699)">Commercial Pack STL + OBJ ($19.99 / ₹1,699)</option>
            </select>
            <select id="cust-scale" class="btn" style="background:var(--bg);">
              <option value="100 mm Desk Scale">100 mm Desk Scale</option>
              <option value="150 mm Collector Scale">150 mm Collector Scale</option>
              <option value="75 mm Tabletop Scale">75 mm Tabletop Scale</option>
            </select>
          </div>
          <div class="btns" style="margin-top:14px;">
            <a class="btn primary" href="#contact" onclick="sendCustomToCheckout()">Proceed to Simple Checkout →</a>
            <button class="btn ghost" onclick="openSelected3D()">Spin Base Suit in 3D</button>
          </div>
        </div>

        <div class="preview-stage">
          <div style="font-size:12px;color:var(--accent);font-weight:700;margin-bottom:8px;" id="stage-label">Selected Suit: Vanguard Shield Hero</div>
          <img id="stage-img" class="suit-img" src="assets/hero-guardian-01.png" alt="Selected 3D Suit Preview" />
          <div id="face-strip" class="face-strip"></div>
          <div style="font-size:11.5px;color:var(--muted);margin-top:10px;">Photos preview locally in your browser. Once payment is confirmed, your custom blended <strong>.STL + .OBJ</strong> is sculpted &amp; delivered to your email.</div>
        </div>
      </div>
    </section>

    <h2 id="free">Free Open-Source Sample Prints (Interactive 3D Preview)</h2>
    <section class="grid">{free_html}</section>

    <h2 id="bundles">Discounted Collector Bundles (Save 33%)</h2>
    <section class="grid">{bundle_html}</section>

    <h2 id="catalog">Complete 3D Printable Catalog ({len(singles)} Models)</h2>
    <div class="filter-bar">
      <div class="filter-row">
        <input class="search" id="search" type="search" placeholder="Search sundial, desk pot, wall hook, shadow lamp, hero, robot..." oninput="applyFilters()" />
        {reg_btns}
      </div>
      <div class="filter-row">{cat_btns}</div>
    </div>
    <section class="grid" id="catalog-grid">{single_html}</section>

    <section class="contact-box" id="contact">
      <h2 style="margin-top:0;">Direct Checkout Request &amp; Commercial Licensing</h2>
      <p style="color:var(--muted);font-size:13px;margin-top:0;">Need an instant direct payment link (Gumroad / UPI / PayPal / custom multi-pack) or commercial 3D-print-farm rights? Message <strong>{esc(contact_email)}</strong> directly:</p>
      <form action="https://formsubmit.co/{esc(contact_email)}" method="POST">
        <input type="hidden" name="_subject" value="New 3D Model Order / Lead — {esc(brand)}" />
        <input type="hidden" name="_captcha" value="false" />
        <input type="text" name="name" placeholder="Your Name" required />
        <input type="email" name="email" placeholder="Your Email (for instant STL delivery)" required />
        <input type="text" id="model-field" name="model" placeholder="Model ID, Bundle, or Custom Request" />
        <textarea name="message" rows="3" placeholder="Tell us which models, print scale, or commercial license you need..."></textarea>
        <button class="btn primary" type="submit">Send Direct Request ↗</button>
      </form>
    </section>

    <footer>
      <span>Designed by {esc(author)} ({esc(brand)}) · Updated {updated}</span>
      <span><a href="#" onclick="resetPrivacy();return false;" style="color:var(--accent);">Privacy Preferences</a> · All meshes verified 0 non-manifold edges</span>
    </footer>
  </div>

  <!-- Lightbox & Interactive 3D STL Viewer Modal -->
  <div id="modal" class="modal" onclick="if(event.target===this)closeModal()">
    <div class="modal-box">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
        <div><strong id="m-title" style="font-size:15px;"></strong><div id="m-sub" style="font-size:12px;color:var(--muted);"></div></div>
        <button class="btn ghost" onclick="closeModal()">Close</button>
      </div>
      <div id="m-body"></div>
    </div>
  </div>

  <!-- First-Visit Privacy & Analytics Consent Banner -->
  <div id="consent" class="consent">
    <div style="font-size:13px;margin-bottom:10px;">
      <strong>Privacy Notice:</strong> We use privacy-friendly analytics (GoatCounter / optional Google Analytics) to understand which 3D printable designs makers enjoy most. No personal data is sold.
    </div>
    <div class="btns" style="margin-top:0;">
      <button class="btn primary" onclick="saveConsent('accepted')">Accept Analytics</button>
      <button class="btn ghost" onclick="saveConsent('declined')">Essential Only</button>
    </div>
  </div>

  <script>
    const GA4_ID = {json.dumps(ga4)};
    const GOAT_SITE = {json.dumps(goat)};
    let activeCat = 'ALL', activeReg = 'ALL';

    function applyTheme(t) {{
      document.documentElement.setAttribute('data-theme', t);
      document.getElementById('theme-btn').textContent = t === 'dark' ? 'Light Mode' : 'Dark Mode';
      localStorage.setItem('studio_theme', t);
    }}
    function toggleTheme() {{
      applyTheme(document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
    }}
    applyTheme(localStorage.getItem('studio_theme') || 'dark');

    function setCat(btn) {{
      btn.parentElement.querySelectorAll('.pill').forEach(b => b.classList.remove('active'));
      btn.classList.add('active'); activeCat = btn.dataset.cat; applyFilters();
    }}
    function setReg(btn) {{
      btn.parentElement.querySelectorAll('.pill').forEach(b => b.classList.remove('active'));
      btn.classList.add('active'); activeReg = btn.dataset.reg; applyFilters();
    }}
    function applyFilters() {{
      const q = (document.getElementById('search').value || '').toLowerCase().trim();
      document.querySelectorAll('#catalog-grid .card').forEach(card => {{
        const okCat = activeCat === 'ALL' || card.dataset.cat === activeCat;
        const okReg = activeReg === 'ALL' || (card.dataset.reg || '').split(',').includes(activeReg);
        const okQ = !q || (card.dataset.search || '').includes(q);
        card.style.display = (okCat && okReg && okQ) ? 'flex' : 'none';
      }});
    }}
    function prefillOrder(id, name, price) {{
      const el = document.getElementById('model-field');
      if (el) el.value = name + ' (' + id + ') — ' + price;
    }}
    let selectedSuit = 'Vanguard Shield Hero';
    let selectedStl = 'free/hero-guardian-01.stl';
    const uploadedAngles = {{}};
    function pickSuit(btn) {{
      document.querySelectorAll('.suit-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      selectedSuit = btn.dataset.suit;
      selectedStl = btn.dataset.stl;
      document.getElementById('stage-label').textContent = 'Selected Suit: ' + selectedSuit;
      document.getElementById('stage-img').src = btn.dataset.img;
    }}
    function previewFace(input, imgId) {{
      const file = input.files && input.files[0];
      if (!file) return;
      const url = URL.createObjectURL(file);
      const img = document.getElementById(imgId);
      img.src = url; img.style.display = 'block';
      uploadedAngles[imgId] = url;
      document.getElementById('face-strip').innerHTML = Object.values(uploadedAngles).map(u => '<img src="' + u + '" />').join('');
    }}
    function openSelected3D() {{ open3DViewer(selectedStl, selectedSuit); }}
    function sendCustomToCheckout() {{
      const fmt = document.getElementById('cust-format').value;
      const sc = document.getElementById('cust-scale').value;
      const angles = Object.keys(uploadedAngles).length;
      const el = document.getElementById('model-field');
      if (el) el.value = 'CUSTOM FACE-TO-3D: ' + selectedSuit + ' | ' + sc + ' | ' + fmt + ' (' + angles + ' photo angles ready)';
    }}
    function closeModal() {{ document.getElementById('modal').style.display = 'none'; document.getElementById('m-body').innerHTML = ''; }}
    function openImgModal(src, title, sub) {{
      document.getElementById('m-title').textContent = title;
      document.getElementById('m-sub').textContent = 'Dimensions: ' + sub + ' · Watertight STL + BLEND';
      document.getElementById('m-body').innerHTML = '<img src="' + src + '" style="width:100%;max-height:520px;object-fit:contain;border-radius:10px;background:#090c11;" />';
      document.getElementById('modal').style.display = 'flex';
    }}
    async function open3DViewer(stlUrl, title) {{
      document.getElementById('m-title').textContent = title + ' — Interactive 3D Preview';
      document.getElementById('m-sub').textContent = 'Drag to rotate · Scroll to zoom · Live WebGL STL mesh';
      document.getElementById('m-body').innerHTML = '<canvas id="viewer-canvas"></canvas>';
      document.getElementById('modal').style.display = 'flex';
      const [THREE, {{ STLLoader }}, {{ OrbitControls }}] = await Promise.all([
        import('https://esm.sh/three@0.169.0'),
        import('https://esm.sh/three@0.169.0/examples/jsm/loaders/STLLoader.js'),
        import('https://esm.sh/three@0.169.0/examples/jsm/controls/OrbitControls.js')
      ]);
      const canvas = document.getElementById('viewer-canvas');
      if (!canvas) return;
      const renderer = new THREE.WebGLRenderer({{ canvas, antialias: true }});
      renderer.setSize(canvas.clientWidth, 440, false);
      const scene = new THREE.Scene(); scene.background = new THREE.Color(0x0b0f17);
      const camera = new THREE.PerspectiveCamera(45, canvas.clientWidth / 440, 0.1, 2000);
      camera.position.set(120, 100, 160);
      const controls = new OrbitControls(camera, canvas); controls.enableDamping = true;
      scene.add(new THREE.AmbientLight(0xffffff, 0.7));
      const dl = new THREE.DirectionalLight(0xffe6b3, 1.4); dl.position.set(120, 180, 140); scene.add(dl);
      const dl2 = new THREE.DirectionalLight(0x7aa2f7, 0.8); dl2.position.set(-140, 60, -100); scene.add(dl2);
      new STLLoader().load(stlUrl, geom => {{
        geom.computeVertexNormals(); geom.center();
        const mesh = new THREE.Mesh(geom, new THREE.MeshStandardMaterial({{ color: 0xc8a45d, metalness: 0.35, roughness: 0.35 }}));
        mesh.rotation.x = -Math.PI / 2;
        scene.add(mesh);
        (function anim() {{ if (!document.getElementById('viewer-canvas')) return; requestAnimationFrame(anim); controls.update(); renderer.render(scene, camera); }})();
      }});
    }}

    function loadAnalytics() {{
      if (GA4_ID && !window.__gaLoaded) {{
        window.__gaLoaded = true;
        const s = document.createElement('script'); s.async = true; s.src = 'https://www.googletagmanager.com/gtag/js?id=' + GA4_ID; document.head.appendChild(s);
        window.dataLayer = window.dataLayer || []; function gtag(){{dataLayer.push(arguments);}} gtag('js', new Date()); gtag('config', GA4_ID);
      }}
      if (GOAT_SITE && !window.__goatLoaded) {{
        window.__goatLoaded = true;
        const g = document.createElement('script'); g.async = true; g.src = '//gc.zgo.at/count.js'; g.setAttribute('data-goatcounter', 'https://' + GOAT_SITE + '.goatcounter.com/count'); document.head.appendChild(g);
      }}
    }}
    function saveConsent(val) {{
      localStorage.setItem('studio_privacy_consent', val);
      document.getElementById('consent').style.display = 'none';
      if (val === 'accepted') loadAnalytics();
    }}
    function resetPrivacy() {{ localStorage.removeItem('studio_privacy_consent'); document.getElementById('consent').style.display = 'block'; }}
    const prevConsent = localStorage.getItem('studio_privacy_consent');
    if (!prevConsent) document.getElementById('consent').style.display = 'block';
    else if (prevConsent === 'accepted') loadAnalytics();
  </script>
</body>
</html>"""

    (DOCS_DIR / "index.html").write_text(page, encoding="utf-8")
    print(f"[SITE OK] Built posh designer studio at {DOCS_DIR / 'index.html'} with {len(verified_items)} verified items.")


if __name__ == "__main__":
    main()
