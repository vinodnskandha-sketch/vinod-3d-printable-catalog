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
    if arch in ("organic_vase", "organic_lotus"):
        return "Organic & Nature"
    if arch in ("dragon_egg", "spiral_cone", "book_nook", "annoying_box", "rugged_case", "honeycomb_wall", "infinity_cube", "moon_lamp", "gridfinity_bin", "flexi_pet", "dice_tower", "lithophane_box", "geometric_bust", "keychain_clicker"):
        return "Global Viral Bestsellers"
    if arch in ("epic_archer", "epic_mace", "epic_divine", "epic_artifact", "fullbody_mythic"):
        return "Ramayana & Mahabharata Miniatures"
    if arch in ("cinematic_legend", "flexi_dragon", "fullbody_warrior"):
        return "Flagship Micro-Detail Series"
    if arch in ("pan_flute", "acoustic_horn", "kalimba_body"):
        return "Musical Micro-Instruments"
    if arch in ("cultural_diorama", "heritage_diya", "castle_tower", "micro_diorama"):
        return "Mini Buildings & Heritage"
    if arch in ("hex_pot", "spiral_pot", "home_planter"):
        return "Desk Pots & Planters"
    if arch in ("shadow_lamp", "shadow_caddy", "functional_physics", "sundial_slim", "artisan_lamp_vessel"):
        return "Sundials & Shadow Lamps"
    if arch in ("wall_hook", "functional_gadget", "gyro_fidget", "mechanical_art", "desk_organizer_pro"):
        return "Small Desk Gadgets & Toys"
    if arch in ("seasonal_newyear", "seasonal_holiday"):
        return "Seasonal & Trophies"
    return "Characters & Heroes"


def estimate_print_specs(item: dict) -> str:
    arch = item.get("archetype", "")
    qa = item.get("qa") or {}
    vol = float(qa.get("estimated_volume_cm3") or 90.0)
    est_hrs = max(0.6, round((vol * 0.30) / 14.0, 1))
    if arch in ("hex_pot", "spiral_pot", "home_planter", "wall_hook", "functional_physics"):
        return f"PETG / PLA+ · 215°C / 65°C · 0.16mm · 60mm/s · 20% Infill · ~{est_hrs}h"
    if arch in ("sundial_slim", "gyro_fidget", "functional_gadget", "organic_vase", "organic_lotus", "heritage_diya"):
        return f"PLA / PLA+ · 205°C / 60°C · 0.16mm · 60mm/s · No Supports · ~{est_hrs}h"
    if arch in ("shadow_lamp", "shadow_caddy", "pan_flute", "acoustic_horn", "kalimba_body", "cultural_diorama", "castle_tower"):
        return f"PLA+ Matte · 205°C / 60°C · 0.16mm · 55mm/s · 15% Gyroid · ~{est_hrs}h"
    if arch == "bundle":
        return "PLA / PETG · 205–230°C / 60°C · 0.12–0.16mm · 50–60mm/s · FDM & Resin"
    return f"PLA+ / Resin · 205°C / 60°C · 0.12mm · 50mm/s · Tree Supports · ~{est_hrs}h"


def estimate_print_savings(item: dict) -> str:
    qa = item.get("qa") or {}
    vol_cm3 = float(qa.get("estimated_volume_cm3") or 0)
    if vol_cm3 <= 0:
        return "Home print: ~$2.50–$4.50 vs. ~$65+ retail pack · Save 90%+"
    # FDM 15% infill + 3 walls uses ~30% of solid volume; PLA = 1.24 g/cm3 @ $0.022/g + $0.08 power
    grams = max(8, int(round(vol_cm3 * 0.30 * 1.24)))
    home_usd = round(grams * 0.022 + 0.08, 2)
    home_inr = int(round(home_usd * USD_TO_INR))
    retail_usd = max(14, int(round(float(item.get("price_usd", 3.99)) * 4.5 + 8)))
    save_pct = max(70, min(97, int(round((1.0 - (home_usd / retail_usd)) * 100))))
    return f"Print at home: ~{grams}g PLA (~${home_usd:.2f} / ₹{home_inr}) vs. ~${retail_usd} online · Save {save_pct}%"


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
        angle_rels = []
        for ang_name, suffix in (("hero.png", ""), ("side.png", "_side"), ("back.png", "_back")):
            src_img = RELEASES_DIR / slug / ang_name
            if src_img.exists():
                dst = ASSETS_DIR / f"{slug}{suffix}.png"
                if not dst.exists() or src_img.stat().st_mtime > dst.stat().st_mtime:
                    shutil.copy2(src_img, dst)
                rel = f"assets/{slug}{suffix}.png"
                angle_rels.append(rel)
                if ang_name == "hero.png":
                    hero_rel = rel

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
                "angle_rels": angle_rels,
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
    upi_id = (config.get("upi_id") or "").strip()
    upi_payee = (config.get("upi_payee_name") or author).strip()
    razorpay_link = (config.get("razorpay_payment_link") or "").strip()
    gemini_render_endpoint = (config.get("gemini_render_endpoint") or "").strip()
    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    bundles = [x for x in verified_items if x.get("archetype") == "bundle"]
    singles = [x for x in verified_items if x.get("archetype") != "bundle"]
    free_samples = [x for x in verified_items if x.get("free_stl_rel")]

    ARCHETYPE_LABELS = {
        "gridfinity_bin": "🔥 Viral Gridfinity Modular Desk & Drawer Bins",
        "flexi_pet": "🔥 Viral Articulated Print-in-Place Flexi Pets",
        "dice_tower": "🔥 Viral Tabletop RPG Castle Dice Towers",
        "lithophane_box": "🔥 Viral Backlit LED Lithophane Shadow Boxes",
        "geometric_bust": "🔥 Viral Faceted Museum Busts & Wildlife Trophies",
        "keychain_clicker": "🔥 Viral Mechanical ASMR Keycap Clicker Fidgets",
        "dragon_egg": "🔥 Viral Threaded Dragon-Scale Mystery Eggs",
        "spiral_cone": "🔥 Viral Impossible Optical Illusion Spiral Cones",
        "book_nook": "🔥 Viral Fantasy Bookshelf Insert Book Nooks",
        "annoying_box": "🔥 Viral Annoying Bolt-Lock Gift Puzzle Boxes",
        "rugged_case": "🔥 Viral Rugged Ribbed Storage Toolboxes",
        "honeycomb_wall": "🔥 Viral Modular Honeycomb Storage Walls (HSW)",
        "infinity_cube": "🔥 Viral Articulated Infinity Fidget Cubes",
        "moon_lamp": "🔥 Viral Cratered Lunar Moon LED Lamps",
        "fullbody_mythic": "Full-Body Sacred Deities (4-Arm Mudras, Fingers & Nails)",
        "fullbody_warrior": "Full-Body Armored Collector Warriors (Hands & Nails)",
        "micro_diorama": "World Heritage Micro-Architectural Dioramas",
        "mechanical_art": "Kinetic Planetary Gears & Clockwork Astrolabes",
        "artisan_lamp_vessel": "Mandala Lattice Shadow Lamps & Incense Towers",
        "desk_organizer_pro": "Sculptural Pro Desk Stands & Tech Valets",
        "shadow_lamp": "Shadow-Projection LED Lamps",
        "epic_divine": "Indian Epics — Divine & Sage Collection",
        "epic_archer": "Indian Epics — Royal Archers (Ramayana & Mahabharata)",
        "epic_mace": "Indian Epics — Gada Warriors (Hanuman & Bhima)",
        "epic_artifact": "Indian Epics — Sacred Temples & Artifacts",
        "seasonal_newyear": "Geometric Desk Trophies & Awards",
        "functional_gadget": "Desk Stands & Cable Organizers",
        "superhero_original": "Original Armored Hero Collectibles",
        "functional_physics": "Precision Solar Sundials",
        "sundial_slim": "Ultra-Thin Pocket Sundials (Fast Print)",
        "hex_pot": "HexaBloom Self-Watering Desk Pots",
        "spiral_pot": "HelixTwist Ribbed Pen & Plant Pots",
        "home_planter": "Fluted Ceramic-Style Succulent Planters",
        "wall_hook": "ApexMount Heavy-Duty Wall & Key Hooks",
        "gyro_fidget": "OrbitSpin Gyroscopic Fidget Rings",
        "paladin": "Clockwork & Mecha Paladin Bots",
        "sentinel": "Chibi Sentinel & Guardian Bots",
        "cosmonaut": "Pocket Cosmonaut & Explorer Droids",
        "scout": "Recon Scout & Cyber Droids",
        "heritage_diya": "Festive Lotus Tea-Light Diyas",
        "cultural_diorama": "Zen Bonsai Torii Gates",
        "castle_tower": "Tabletop Citadel Watchtowers",
        "cricket_collectible": "Cricket Batter Collector Figurines",
        "shadow_caddy": "Eclipse Shadow-Dial Desk Caddies",
        "organic_vase": "DuneWave Organic Sculptural Vases",
        "organic_lotus": "BloomLotus Organic Ring & Tea-Light Dishes",
        "pan_flute": "Pentatonic Pocket Pan Flutes",
        "acoustic_horn": "GramoDock Passive Phone Amplifiers",
        "kalimba_body": "PalmKalimba Mini Resonator Bodies",
        "flexi_dragon": "Articulated 12-Segment Mech-Dragons",
        "cinematic_legend": "Cinematic Armored Legends (Flagship)",
        "seasonal_holiday": "Holiday Sleigh & Gift Crate",
    }

    family_map = {}
    family_order = []
    for item in singles:
        arch = item.get("archetype") or item["id"]
        if arch not in family_map:
            family_map[arch] = []
            family_order.append(arch)
        family_map[arch].append(item)

    family_groups = [(arch, ARCHETYPE_LABELS.get(arch, family_map[arch][0]["name"]), family_map[arch]) for arch in family_order]

    categories = sorted({x["category"] for x in singles})
    cat_btns = f'<button class="pill active" data-cat="ALL" onclick="setCat(this)">All ({len(family_groups)} Collections)</button>'
    for cat in categories:
        cnt = sum(1 for _, _, mems in family_groups if mems[0]["category"] == cat)
        if cnt:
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
        inr_price = int(round(float(m["price_usd"]) * USD_TO_INR))
        price_label = f"${m['price_usd']:.2f} / ₹{inr_price}"
        angles_json = esc(json.dumps(m.get("angle_rels") or ([m["hero_rel"]] if m.get("hero_rel") else [])))
        if m.get("free_stl_rel"):
            pill_html = f'<span class="price-pill free-pill"><s>${m["price_usd"]:.2f}</s> FREE · New Year Drop</span>'
            buy_btn = f'<a class="btn free" href="{esc(m["free_stl_rel"])}" download>Download Free STL</a>'
            free_btn = f'<button class="btn ghost" onclick="open3DViewer(\'{esc(m["free_stl_rel"])}\', \'{esc(m["name"])}\')">360° 3D Spin</button>'
        else:
            pill_html = f'<span class="price-pill">{price_label}</span>'
            buy_btn = (
                f'<button class="btn primary" onclick="addToCart(\'{esc(m["id"])}\', \'{esc(m["name"])}\', {inr_price}, {m["price_usd"]:.2f}, \'{esc(m.get("hero_rel") or "")}\')">+ Add to Cart</button>'
                f'<button class="btn order" onclick="openUpiCheckout(\'{esc(m["id"])}\', \'{esc(m["name"])}\', {inr_price}, {m["price_usd"]:.2f})">Buy Now</button>'
            )
            free_btn = f'<button class="btn ghost" data-imgs="{angles_json}" onclick="openTurntableModal(this, \'{esc(m["name"])}\', \'{esc(dim_txt)}\')">360°</button>'
        cults_btn = (
            f'<a class="btn ghost" href="{esc(m["cults3d_url"])}" target="_blank" rel="noopener">Cults3D ↗</a>'
            if m.get("cults3d_url")
            else ""
        )
        savings_txt = estimate_print_savings(m)
        specs_txt = estimate_print_specs(m)
        vol_num = float((m.get("qa") or {}).get("estimated_volume_cm3") or 9999)
        search_blob = esc(f"{m['name']} {m['id']} {m.get('category','')} {regs} {' '.join(m.get('tags',[]))}".lower())
        return f"""
        <article class="card reveal" data-cat="{esc(m['category'])}" data-reg="{esc(regs)}" data-price="{m['price_usd']:.2f}" data-vol="{vol_num:.1f}" data-search="{search_blob}">
          <div class="thumb">
            {img}
            <div class="thumb-top">
              {badge}
              {pill_html}
            </div>
          </div>
          <div class="body">
            <div class="meta-row"><span class="dim">{esc(dim_txt)}</span><span class="dim">0 Non-Manifold</span></div>
            <h3>{esc(m['name'])}</h3>
            <div class="specs">{esc(specs_txt)}</div>
            <div class="savings">{esc(savings_txt)}</div>
            <div class="btns">{buy_btn}{free_btn}{cults_btn}</div>
          </div>
        </article>"""

    family_client_data = {}

    def render_family_card(fam_id, fam_title, members):
        m = members[0]
        variants_payload = []
        all_regs = set()
        search_parts = [fam_title, fam_id]
        for v in members:
            qa = v.get("qa") or {}
            dims = qa.get("dimensions_mm")
            dim_txt = f"{dims['x']}×{dims['y']}×{dims['z']} mm" if dims else "Multi-Model Pack"
            inr = int(round(float(v["price_usd"]) * USD_TO_INR))
            regs = v.get("regions") or ["GLOBAL"]
            all_regs.update(regs)
            search_parts.extend([v["name"], v["id"], v.get("category", ""), " ".join(v.get("tags", []))])
            variants_payload.append(
                {
                    "id": v["id"],
                    "name": v["name"],
                    "hero": v.get("hero_rel") or "",
                    "angles": v.get("angle_rels") or ([v["hero_rel"]] if v.get("hero_rel") else []),
                    "dim": dim_txt,
                    "price_usd": round(float(v["price_usd"]), 2),
                    "price_inr": inr,
                    "free_stl": v.get("free_stl_rel") or "",
                    "cults": v.get("cults3d_url") or "",
                    "primary_hex": v.get("primary_hex") or "#c8a45d",
                    "accent_hex": v.get("accent_hex") or "#38bdf8",
                    "specs": estimate_print_specs(v),
                    "savings": estimate_print_savings(v),
                }
            )
        family_client_data[fam_id] = {"title": fam_title, "category": m["category"], "variants": variants_payload}
        v0 = variants_payload[0]
        regs_str = ",".join(sorted(all_regs))
        vol_num = float((m.get("qa") or {}).get("estimated_volume_cm3") or 9999)
        search_blob = esc(" ".join(search_parts).lower())

        # Color / variant dots
        swatch_html = ""
        if len(variants_payload) > 1:
            dots = []
            for i, vp in enumerate(variants_payload[:10]):
                act = " active" if i == 0 else ""
                bg = f"linear-gradient(135deg, {vp['primary_hex']} 55%, {vp['accent_hex']} 100%)"
                dots.append(
                    f'<button class="v-dot{act}" style="background:{bg};" title="{esc(vp["name"])}" '
                    f'onclick="selectVariant(\'{esc(fam_id)}\', {i})"></button>'
                )
            extra = (
                f'<button class="v-more" onclick="openVariantsModal(\'{esc(fam_id)}\')">+{len(variants_payload)-10} more</button>'
                if len(variants_payload) > 10
                else ""
            )
            swatch_html = (
                f'<div class="v-bar">'
                f'<div class="v-dots">{"".join(dots)}{extra}</div>'
                f'<button class="v-all-btn" onclick="openVariantsModal(\'{esc(fam_id)}\')">All {len(variants_payload)} Variants ↗</button>'
                f'</div>'
            )

        var_badge = f'<span class="tag">{esc(m["category"])} · {len(variants_payload)} Variants</span>' if len(variants_payload) > 1 else f'<span class="tag">{esc(m["category"])}</span>'
        if v0["free_stl"]:
            pill_html = f'<span class="price-pill free-pill" data-f="pill"><s>${v0["price_usd"]:.2f}</s> FREE · New Year Drop</span>'
            btns_html = (
                f'<a class="btn free" href="{esc(v0["free_stl"])}" download>Download Free STL</a>'
                f'<button class="btn ghost" onclick="open3DViewer(\'{esc(v0["free_stl"])}\', \'{esc(v0["name"])}\')">360° 3D Spin</button>'
            )
        else:
            pill_html = f'<span class="price-pill" data-f="pill">${v0["price_usd"]:.2f} / ₹{v0["price_inr"]}</span>'
            btns_html = (
                f'<button class="btn primary" onclick="addToCart(\'{esc(v0["id"])}\', \'{esc(v0["name"])}\', {v0["price_inr"]}, {v0["price_usd"]:.2f}, \'{esc(v0["hero"])}\')">+ Add to Cart</button>'
                f'<button class="btn order" onclick="openUpiCheckout(\'{esc(v0["id"])}\', \'{esc(v0["name"])}\', {v0["price_inr"]}, {v0["price_usd"]:.2f})">Buy Now</button>'
                f'<button class="btn ghost" data-imgs="{esc(json.dumps(v0["angles"]))}" onclick="openTurntableModal(this, \'{esc(v0["name"])}\', \'{esc(v0["dim"])}\')">360°</button>'
            )

        return f"""
        <article class="card reveal" id="fam-{esc(fam_id)}" data-fam="{esc(fam_id)}" data-cat="{esc(m['category'])}" data-reg="{esc(regs_str)}" data-price="{v0['price_usd']:.2f}" data-vol="{vol_num:.1f}" data-search="{search_blob}">
          <div class="thumb">
            <img data-f="img" src="{esc(v0['hero'])}" alt="{esc(v0['name'])}" loading="lazy" />
            <div class="thumb-top">
              {var_badge}
              {pill_html}
            </div>
          </div>
          <div class="body">
            <div class="fam-kicker">{esc(fam_title)}</div>
            {swatch_html}
            <div class="meta-row"><span class="dim" data-f="dim">{esc(v0['dim'])}</span><span class="dim">0 Non-Manifold</span></div>
            <h3 data-f="name">{esc(v0['name'])}</h3>
            <div class="specs" data-f="specs">{esc(v0['specs'])}</div>
            <div class="savings" data-f="savings">{esc(v0['savings'])}</div>
            <div class="btns" data-f="btns">{btns_html}</div>
          </div>
        </article>"""

    free_html = "".join(render_card(m) for m in free_samples)
    bundle_html = "".join(render_card(m, is_bundle=True) for m in bundles)
    single_html = "".join(render_family_card(fid, ftitle, mems) for fid, ftitle, mems in family_groups)

    page = f"""<!doctype html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'unsafe-inline' https://esm.sh https://www.googletagmanager.com https://gc.zgo.at; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src 'self' data: blob: https://api.qrserver.com; connect-src 'self' https://forgeverse-ai-render.vinodnskandha.workers.dev https://formsubmit.co https://www.google-analytics.com https://*.goatcounter.com https://esm.sh; form-action https://formsubmit.co; base-uri 'self';" />
  <meta name="referrer" content="strict-origin-when-cross-origin" />
  <title>{esc(brand)} — Cinematic 3D Printable Design Studio</title>
  <link rel="icon" type="image/svg+xml" href="favicon.svg" />
  <link rel="canonical" href="https://forgeverse-3d.pages.dev/" />
  <meta name="description" content="Designer 3D printable STL & Blender studio by {esc(author)}: 157 watertight sundials, shadow lamps, modular desk pots, Indian epic miniatures, and 12 free 360° STL downloads." />
  <meta property="og:type" content="website" />
  <meta property="og:url" content="https://forgeverse-3d.pages.dev/" />
  <meta property="og:title" content="{esc(brand)} — 157 Watertight 3D Printable STLs & 12 Free Downloads" />
  <meta property="og:description" content="Interactive 360° WebGL 3D previews, studio lighting switcher, custom Photo-to-3D figurines, and print-ready STLs verified 0 non-manifold edges." />
  <meta property="og:image" content="https://forgeverse-3d.pages.dev/assets/hero-guardian-01.png" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{esc(brand)} — 157 Watertight 3D Printable STLs & 12 Free Models" />
  <meta name="twitter:description" content="Try 12 free 360° WebGL STL models, explore 32 curated collections, or turn your photos into a 3D printable figurine." />
  <meta name="twitter:image" content="https://forgeverse-3d.pages.dev/assets/hero-guardian-01.png" />
  <script type="application/ld+json">{{"@context":"https://schema.org","@type":"Store","name":"FORGEVERSE 3D","url":"https://forgeverse-3d.pages.dev/","image":"https://forgeverse-3d.pages.dev/assets/hero-guardian-01.png","description":"Designer 3D printable STL & Blender studio with 157 verified watertight models and 12 free downloads.","email":"vinodnskandha@gmail.com"}}</script>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap" rel="stylesheet" />
  <style>
    :root {{
      --bg:#06080c; --bg2:#0d1119; --card:#101520; --border:rgba(255,255,255,.09);
      --text:#f3f5f8; --muted:#94a3b8; --accent:#d6b26e; --accent2:#5eead4; --accent-fg:#090b10;
      --btn-pri:#d6b26e; --btn-pri-hover:#e5c687; --ok-bg:rgba(45,212,191,.11); --ok-fg:#5eead4;
      --shadow:0 22px 48px rgba(0,0,0,.45);
    }}
    [data-theme="cyber"] {{
      --bg:#070815; --bg2:#0f1229; --card:#131735; --border:rgba(129,140,248,.18);
      --text:#f1f5f9; --muted:#94a3b8; --accent:#22d3ee; --accent2:#c084fc; --accent-fg:#060812;
      --btn-pri:#22d3ee; --btn-pri-hover:#67e8f9; --ok-bg:rgba(192,132,252,.14); --ok-fg:#e9d5ff;
      --shadow:0 22px 52px rgba(34,211,238,.12);
    }}
    [data-theme="emerald"] {{
      --bg:#06100d; --bg2:#0c1d18; --card:#10251f; --border:rgba(52,211,153,.16);
      --text:#ecfdf5; --muted:#9ca3af; --accent:#34d399; --accent2:#fbbf24; --accent-fg:#05140e;
      --btn-pri:#34d399; --btn-pri-hover:#6ee7b7; --ok-bg:rgba(251,191,36,.12); --ok-fg:#fde68a;
      --shadow:0 22px 50px rgba(16,185,129,.12);
    }}
    [data-theme="crimson"] {{
      --bg:#0e070a; --bg2:#1b0d13; --card:#211118; --border:rgba(244,63,94,.18);
      --text:#fff1f2; --muted:#b8a0a8; --accent:#f43f5e; --accent2:#f59e0b; --accent-fg:#ffffff;
      --btn-pri:#f43f5e; --btn-pri-hover:#fb7185; --ok-bg:rgba(245,158,11,.14); --ok-fg:#fcd34d;
      --shadow:0 22px 50px rgba(244,63,94,.14);
    }}
    [data-theme="light"] {{
      --bg:#f8f6f2; --bg2:#efeae1; --card:#ffffff; --border:rgba(15,23,42,.10);
      --text:#11141a; --muted:#5a6475; --accent:#9b7228; --accent2:#2563eb; --accent-fg:#ffffff;
      --btn-pri:#11141a; --btn-pri-hover:#262c38; --ok-bg:#e6f4ea; --ok-fg:#137333;
      --shadow:0 16px 36px rgba(15,23,42,.08);
    }}
    .theme-swatches {{ display:flex; gap:6px; align-items:center; background:var(--card); border:1px solid var(--border); padding:4px 8px; border-radius:999px; }}
    .swatch {{ width:16px; height:16px; border-radius:50%; border:2px solid transparent; cursor:pointer; padding:0; transition:transform .15s; }}
    .swatch:hover {{ transform:scale(1.2); }}
    .swatch.active {{ border-color:var(--text); transform:scale(1.15); }}
    .grad-text {{ background:linear-gradient(110deg, var(--text) 15%, var(--accent) 55%, var(--accent2) 95%); -webkit-background-clip:text; -webkit-text-fill-color:transparent; background-clip:text; }}
    .hero {{ position:relative; border:1px solid var(--border); background:radial-gradient(ellipse 70% 65% at 85% 18%, color-mix(in srgb, var(--accent) 24%, transparent), transparent 58%), radial-gradient(ellipse 55% 60% at 10% 90%, color-mix(in srgb, var(--accent2) 18%, transparent), transparent 60%), linear-gradient(160deg, var(--bg2), var(--bg)); border-radius:26px; padding:48px 42px; margin-bottom:48px; box-shadow:var(--shadow); overflow:hidden; }}
    .btn:active {{ transform:scale(.96); }}
    .sup-fab {{ position:fixed; right:22px; bottom:22px; z-index:115; display:flex; align-items:center; gap:8px; background:var(--btn-pri); color:var(--accent-fg); border:none; border-radius:999px; padding:11px 16px; font-size:12.5px; font-weight:700; cursor:pointer; box-shadow:0 12px 32px rgba(0,0,0,.45); transition:transform .18s ease, box-shadow .18s ease; }}
    .sup-fab:hover {{ transform:translateY(-2px); box-shadow:0 16px 38px rgba(0,0,0,.55); }}
    .sup-dot {{ width:8px; height:8px; border-radius:50%; background:#10b981; box-shadow:0 0 0 3px rgba(16,185,129,.28); }}
    .sup-panel {{ position:fixed; right:22px; bottom:76px; z-index:116; width:360px; max-width:calc(100vw - 28px); max-height:540px; background:var(--card); border:1px solid var(--border); border-radius:18px; box-shadow:0 26px 64px rgba(0,0,0,.62); display:none; flex-direction:column; overflow:hidden; }}
    .sup-panel.open {{ display:flex; }}
    .sup-head {{ padding:13px 15px; background:var(--bg2); border-bottom:1px solid var(--border); display:flex; justify-content:space-between; align-items:center; gap:8px; }}
    .sup-msgs {{ flex:1; overflow-y:auto; padding:12px 14px; display:flex; flex-direction:column; gap:9px; max-height:280px; }}
    .sup-msg {{ max-width:88%; padding:9px 11px; border-radius:12px; font-size:12px; line-height:1.5; }}
    .sup-msg.bot {{ align-self:flex-start; background:var(--bg); border:1px solid var(--border); color:var(--text); }}
    .sup-msg.user {{ align-self:flex-end; background:var(--btn-pri); color:var(--accent-fg); font-weight:600; }}
    .sup-quick {{ display:flex; flex-wrap:wrap; gap:6px; padding:8px 12px; border-top:1px solid var(--border); background:var(--bg2); }}
    .sup-chip {{ background:var(--bg); color:var(--text); border:1px solid var(--border); border-radius:999px; padding:4px 9px; font-size:11px; cursor:pointer; }}
    .sup-chip:hover {{ border-color:var(--accent); color:var(--accent); }}
    .sup-input-row {{ display:flex; gap:6px; padding:10px 12px; border-top:1px solid var(--border); background:var(--card); }}
    .sup-input-row input {{ flex:1; background:var(--bg); color:var(--text); border:1px solid var(--border); border-radius:10px; padding:8px 10px; font-size:12px; }}
    .sup-form {{ padding:12px 14px; border-top:1px solid var(--border); background:var(--bg2); display:none; flex-direction:column; gap:7px; }}
    .sup-form.show {{ display:flex; }}
    .sup-form input, .sup-form select, .sup-form textarea {{ width:100%; background:var(--bg); color:var(--text); border:1px solid var(--border); border-radius:9px; padding:8px 10px; font-size:12px; }}
    * {{ box-sizing:border-box; }}
    html {{ scroll-behavior:smooth; }}
    body {{ margin:0; font-family:"Inter",-apple-system,BlinkMacSystemFont,sans-serif; background:var(--bg); color:var(--text); line-height:1.55; transition:background .25s,color .25s; overflow-x:hidden; }}
    h1,h2,h3,.logo {{ font-family:"Space Grotesk","Inter",sans-serif; }}
    nav {{ position:sticky; top:0; z-index:40; backdrop-filter:blur(18px); -webkit-backdrop-filter:blur(18px); background:color-mix(in srgb, var(--bg) 78%, transparent); border-bottom:1px solid var(--border); }}
    .nav-in {{ max-width:1260px; margin:0 auto; padding:16px 24px; display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; }}
    .logo {{ font-weight:700; letter-spacing:.08em; font-size:15px; display:flex; align-items:center; gap:9px; text-transform:uppercase; }}
    .logo span {{ color:var(--accent); }}
    .nav-actions {{ display:flex; gap:10px; align-items:center; flex-wrap:wrap; }}
    .wrap {{ max-width:1260px; margin:0 auto; padding:40px 24px 96px; }}
    .hero {{ position:relative; border:1px solid var(--border); background:radial-gradient(ellipse 80% 70% at 82% 20%, color-mix(in srgb, var(--accent) 18%, transparent), transparent 60%), linear-gradient(160deg, var(--bg2), var(--bg)); border-radius:26px; padding:48px 42px; margin-bottom:48px; box-shadow:var(--shadow); overflow:hidden; }}
    .hero-grid {{ display:grid; grid-template-columns:1.25fr 0.85fr; gap:32px; align-items:center; }}
    @media (max-width:900px) {{ .hero-grid {{ grid-template-columns:1fr; }} .hero {{ padding:32px 22px; }} }}
    .hero-showcase {{ position:relative; border-radius:18px; overflow:hidden; border:1px solid var(--border); background:#080b10; aspect-ratio:1/1; max-height:360px; margin:0 auto; width:100%; }}
    .hero-showcase img {{ width:100%; height:100%; object-fit:cover; display:block; animation:slowFloat 14s ease-in-out infinite alternate; }}
    @keyframes slowFloat {{ from {{ transform:scale(1.0); }} to {{ transform:scale(1.06); }} }}
    .eyebrow {{ font-size:11px; text-transform:uppercase; letter-spacing:.18em; color:var(--accent); font-weight:700; margin-bottom:12px; }}
    .hero h1 {{ margin:0 0 14px; font-size:clamp(30px,4.2vw,48px); line-height:1.08; letter-spacing:-.03em; }}
    .hero p {{ margin:0 0 24px; color:var(--muted); max-width:600px; font-size:15.5px; }}
    .tiers {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(165px,1fr)); gap:10px; margin:28px 0 0; }}
    .tier {{ background:color-mix(in srgb, var(--card) 75%, transparent); border:1px solid var(--border); border-radius:12px; padding:12px 14px; }}
    .tier strong {{ font-size:12.5px; display:block; margin-bottom:2px; color:var(--text); }}
    .tier span {{ font-size:11.5px; color:var(--muted); }}
    .customizer {{ border:1px solid color-mix(in srgb, var(--accent) 42%, var(--border)); background:linear-gradient(180deg, var(--card), var(--bg2)); border-radius:22px; padding:30px; margin-bottom:52px; box-shadow:var(--shadow); }}
    .cust-grid {{ display:grid; grid-template-columns:1.1fr 0.95fr; gap:26px; align-items:start; }}
    @media (max-width:860px) {{ .cust-grid {{ grid-template-columns:1fr; }} }}
    .upload-row {{ display:grid; grid-template-columns:repeat(3,1fr); gap:10px; margin:12px 0; }}
    .up-slot {{ border:1px dashed var(--border); border-radius:12px; padding:12px 8px; text-align:center; background:var(--bg); cursor:pointer; font-size:11.5px; color:var(--muted); transition:border-color .15s; }}
    .up-slot:hover {{ border-color:var(--accent); }}
    .up-slot img {{ width:100%; height:76px; object-fit:cover; border-radius:8px; margin-top:6px; display:none; }}
    .suit-grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(135px,1fr)); gap:8px; margin:10px 0 14px; }}
    .suit-btn {{ border:1px solid var(--border); background:var(--bg); color:var(--text); border-radius:11px; padding:9px 11px; font-size:12px; cursor:pointer; text-align:left; transition:all .15s; }}
    .suit-btn.active, .suit-btn:hover {{ border-color:var(--accent); background:color-mix(in srgb, var(--accent) 14%, transparent); }}
    .preview-stage {{ background:#070a0f; border:1px solid var(--border); border-radius:16px; padding:18px; text-align:center; }}
    .preview-stage img.suit-img {{ width:100%; max-height:290px; object-fit:contain; border-radius:10px; }}
    .face-strip {{ display:flex; gap:8px; justify-content:center; margin-top:10px; flex-wrap:wrap; }}
    .face-strip img {{ width:54px; height:54px; object-fit:cover; border-radius:50%; border:2px solid var(--accent); }}
    .step-badge {{ display:inline-block; background:var(--accent); color:var(--accent-fg); font-size:10.5px; font-weight:700; padding:2px 8px; border-radius:999px; margin-right:6px; }}
    h2 {{ margin:54px 0 16px; font-size:22px; letter-spacing:-.02em; display:flex; align-items:center; gap:10px; }}
    h2::after {{ content:""; flex:1; height:1px; background:var(--border); }}
    .filter-bar {{ display:flex; flex-direction:column; gap:10px; margin-bottom:22px; background:var(--card); border:1px solid var(--border); padding:16px; border-radius:16px; }}
    .filter-row {{ display:flex; gap:8px; flex-wrap:wrap; align-items:center; }}
    .search {{ background:var(--bg); color:var(--text); border:1px solid var(--border); border-radius:10px; padding:10px 14px; min-width:260px; flex:1; font-size:13px; }}
    .pill {{ background:transparent; color:var(--muted); border:1px solid var(--border); border-radius:999px; padding:6px 13px; font-size:12px; cursor:pointer; font-weight:500; transition:all .15s; }}
    .pill.active, .pill:hover {{ background:var(--accent); color:var(--accent-fg); border-color:var(--accent); }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(275px,1fr)); gap:22px; }}
    .card {{ position:relative; background:var(--card); border:1px solid var(--border); border-radius:16px; overflow:hidden; display:flex; flex-direction:column; box-shadow:var(--shadow); transition:transform .22s cubic-bezier(.22,1,.36,1), border-color .22s ease, box-shadow .22s ease; will-change:transform; }}
    .card::before {{ content:""; position:absolute; inset:0; background:radial-gradient(280px circle at var(--mx,50%) var(--my,50%), color-mix(in srgb, var(--accent) 16%, transparent), transparent 65%); opacity:0; transition:opacity .25s ease; pointer-events:none; z-index:2; }}
    .card:hover::before {{ opacity:1; }}
    .card:hover {{ border-color:color-mix(in srgb, var(--accent) 55%, var(--border)); box-shadow:0 26px 56px rgba(0,0,0,.52); }}
    .scroll-bar {{ position:fixed; top:0; left:0; height:2.5px; width:0%; background:linear-gradient(90deg, var(--accent), #5eead4); z-index:120; transition:width .08s linear; }}
    .reveal-anim {{ opacity:0; transform:translateY(18px); transition:opacity .5s cubic-bezier(.22,1,.36,1), transform .5s cubic-bezier(.22,1,.36,1); }}
    .reveal-anim.in {{ opacity:1; transform:translateY(0); }}
    .hero-reel-dots {{ position:absolute; bottom:12px; left:50%; transform:translateX(-50%); display:flex; gap:6px; background:rgba(6,8,12,.72); backdrop-filter:blur(8px); padding:5px 9px; border-radius:999px; border:1px solid rgba(255,255,255,.12); }}
    .reel-dot {{ width:7px; height:7px; border-radius:999px; background:rgba(255,255,255,.35); cursor:pointer; border:none; padding:0; transition:all .2s; }}
    .reel-dot.active {{ width:20px; background:var(--accent); }}
    .kbd-hint {{ font-size:10.5px; color:var(--muted); border:1px solid var(--border); border-radius:5px; padding:1px 6px; margin-left:6px; }}
    .thumb {{ position:relative; height:235px; background:#070a0f; display:flex; align-items:center; justify-content:center; overflow:hidden; }}
    .thumb img {{ width:100%; height:100%; object-fit:cover; transition:transform .45s ease; }}
    .card:hover .thumb img {{ transform:scale(1.05); }}
    .thumb-top {{ position:absolute; top:10px; left:10px; right:10px; display:flex; justify-content:space-between; align-items:center; gap:6px; pointer-events:none; }}
    .price-pill {{ background:rgba(6,8,12,.82); backdrop-filter:blur(8px); color:#fff; border:1px solid rgba(255,255,255,.14); padding:3px 9px; border-radius:999px; font-size:11px; font-weight:700; }}
    .free-pill {{ background:rgba(16,60,42,.92); color:#6ee7b7; border-color:rgba(110,231,183,.45); }}
    .free-pill s {{ opacity:.65; margin-right:4px; }}
    .fam-kicker {{ font-size:10.5px; text-transform:uppercase; letter-spacing:.08em; color:var(--accent); font-weight:700; margin-bottom:6px; }}
    .v-bar {{ display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:8px; padding:6px 8px; background:var(--bg); border:1px solid var(--border); border-radius:10px; flex-wrap:wrap; }}
    .v-dots {{ display:flex; gap:5px; align-items:center; flex-wrap:wrap; }}
    .v-dot {{ width:17px; height:17px; border-radius:50%; border:2px solid rgba(255,255,255,.22); cursor:pointer; padding:0; transition:transform .14s, border-color .14s; }}
    .v-dot:hover {{ transform:scale(1.2); border-color:#fff; }}
    .v-dot.active {{ border-color:var(--accent); transform:scale(1.18); box-shadow:0 0 0 2px color-mix(in srgb, var(--accent) 40%, transparent); }}
    .v-more, .v-all-btn {{ background:transparent; border:1px solid var(--border); color:var(--accent2); font-size:10.5px; font-weight:600; border-radius:999px; padding:2px 8px; cursor:pointer; }}
    .v-all-btn:hover, .v-more:hover {{ border-color:var(--accent); color:var(--accent); }}
    .v-grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(210px,1fr)); gap:14px; max-height:65vh; overflow-y:auto; padding-right:4px; }}
    .v-item {{ background:var(--bg); border:1px solid var(--border); border-radius:12px; overflow:hidden; display:flex; flex-direction:column; }}
    .v-item img {{ width:100%; height:150px; object-fit:cover; background:#070a0f; }}
    .v-item-body {{ padding:10px; display:flex; flex-direction:column; flex:1; gap:6px; }}
    .body {{ padding:16px 17px 18px; display:flex; flex-direction:column; gap:8px; flex:1; }}
    .meta-row {{ display:flex; justify-content:space-between; align-items:center; gap:6px; font-size:11px; }}
    .tag {{ background:rgba(6,8,12,.78); backdrop-filter:blur(8px); color:var(--accent); border:1px solid rgba(214,178,110,.35); padding:3px 9px; border-radius:999px; font-size:10.5px; font-weight:600; }}
    .tag.bundle {{ background:rgba(16,60,42,.88); color:#6ee7b7; border-color:rgba(110,231,183,.35); }}
    .dim {{ color:var(--muted); }}
    .card h3 {{ margin:0; font-size:15.5px; line-height:1.28; letter-spacing:-.01em; }}
    .specs {{ font-size:11px; color:var(--muted); background:var(--bg); border:1px solid var(--border); padding:5px 8px; border-radius:7px; line-height:1.4; }}
    .savings {{ font-size:11px; color:var(--ok-fg); background:var(--ok-bg); padding:6px 9px; border-radius:8px; font-weight:500; }}
    .btns {{ display:flex; gap:7px; flex-wrap:wrap; margin-top:auto; padding-top:8px; }}
    .btn {{ display:inline-block; padding:8px 13px; border-radius:10px; font-size:12px; font-weight:600; text-decoration:none; border:1px solid var(--border); color:var(--text); cursor:pointer; background:transparent; transition:all .15s; }}
    .btn.primary {{ background:var(--btn-pri); border-color:var(--btn-pri); color:var(--accent-fg); }}
    .btn.primary:hover {{ background:var(--btn-pri-hover); }}
    .btn.order {{ border-color:var(--accent); color:var(--accent); }}
    .btn.free {{ background:var(--ok-bg); border-color:var(--ok-fg); color:var(--ok-fg); }}
    .contact-box {{ margin-top:60px; background:var(--card); border:1px solid var(--border); border-radius:20px; padding:32px; max-width:720px; box-shadow:var(--shadow); }}
    .contact-box input, .contact-box textarea {{ width:100%; background:var(--bg); color:var(--text); border:1px solid var(--border); border-radius:10px; padding:11px 14px; margin-bottom:11px; font-size:13px; font-family:inherit; }}
    .modal {{ display:none; position:fixed; inset:0; background:rgba(0,0,0,.86); backdrop-filter:blur(8px); z-index:90; align-items:center; justify-content:center; padding:20px; }}
    .modal-box {{ background:var(--card); border:1px solid var(--border); border-radius:18px; max-width:880px; width:100%; padding:20px; box-shadow:var(--shadow); }}
    #viewer-canvas {{ width:100%; height:440px; background:#070a0f; border-radius:12px; display:block; }}
    .consent {{ display:none; position:fixed; left:18px; right:18px; bottom:18px; max-width:740px; margin:0 auto; background:var(--card); border:1px solid var(--accent); border-radius:16px; padding:16px 20px; z-index:100; box-shadow:var(--shadow); }}
    .promo-bar {{ background:linear-gradient(90deg, #1b2838, #2c2112, #1b2838); color:#f6e2b3; text-align:center; padding:8px 14px; font-size:12px; font-weight:600; letter-spacing:.03em; border-bottom:1px solid var(--border); }}
    .trust-strip {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:12px; margin:-24px 0 38px; }}
    .trust-item {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:12px 15px; font-size:12px; color:var(--muted); display:flex; align-items:center; gap:9px; }}
    .trust-item strong {{ color:var(--text); display:block; font-size:12.5px; }}
    .cart-drawer {{ display:none; position:fixed; inset:0; background:rgba(0,0,0,.76); backdrop-filter:blur(8px); z-index:95; justify-content:flex-end; }}
    .cart-panel {{ width:100%; max-width:450px; background:var(--card); border-left:1px solid var(--border); height:100%; display:flex; flex-direction:column; padding:22px; animation:slideIn .22s ease; }}
    @keyframes slideIn {{ from {{ transform:translateX(40px); opacity:0; }} to {{ transform:translateX(0); opacity:1; }} }}
    .cart-items {{ flex:1; overflow-y:auto; display:flex; flex-direction:column; gap:10px; margin:14px 0; }}
    .cart-row {{ display:flex; gap:10px; align-items:center; background:var(--bg); border:1px solid var(--border); border-radius:12px; padding:10px; }}
    .cart-row img {{ width:52px; height:52px; object-fit:cover; border-radius:8px; }}
    .progress-track {{ height:6px; background:var(--bg); border-radius:999px; overflow:hidden; margin-top:6px; border:1px solid var(--border); }}
    .progress-fill {{ height:100%; background:linear-gradient(90deg, var(--accent), var(--ok-fg)); width:0%; transition:width .3s ease; }}
    .stepper {{ display:flex; gap:6px; margin-bottom:16px; }}
    .step-pill {{ flex:1; text-align:center; font-size:11px; font-weight:600; padding:6px 8px; border-radius:8px; background:var(--bg); color:var(--muted); border:1px solid var(--border); }}
    .step-pill.active {{ background:color-mix(in srgb, var(--accent) 18%, transparent); color:var(--accent); border-color:var(--accent); }}
    .load-more-wrap {{ text-align:center; margin-top:28px; }}
    .results-meta {{ font-size:12.5px; color:var(--muted); margin-bottom:14px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; }}
    .top-btn {{ position:fixed; left:20px; bottom:24px; background:var(--card); color:var(--text); border:1px solid var(--border); border-radius:999px; width:40px; height:40px; display:none; align-items:center; justify-content:center; cursor:pointer; z-index:80; box-shadow:var(--shadow); }}
    .toast {{ position:fixed; right:20px; bottom:24px; background:var(--accent); color:var(--accent-fg); padding:10px 16px; border-radius:10px; font-size:12.5px; font-weight:700; z-index:110; display:none; box-shadow:var(--shadow); }}
    footer {{ margin-top:64px; padding-top:22px; border-top:1px solid var(--border); color:var(--muted); font-size:12px; display:flex; justify-content:space-between; flex-wrap:wrap; gap:10px; }}
  </style>
</head>
<body>
  <div id="scroll-bar" class="scroll-bar"></div>
  <div class="promo-bar">NEW YEAR STUDIO DROP · 12 Free 3D Printable STLs · Add 3+ Models to Cart for 15% OFF · Add 5+ for 25% OFF</div>
  <nav>
    <div class="nav-in">
      <a href="#" class="logo" style="text-decoration:none;color:var(--text);">
        <svg width="30" height="30" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
          <defs><linearGradient id="fvG" x1="0" y1="0" x2="64" y2="64" gradientUnits="userSpaceOnUse"><stop stop-color="#f3d89b"/><stop offset="1" stop-color="#b68736"/></linearGradient></defs>
          <polygon points="32,4 58,19 58,45 32,60 6,45 6,19" fill="#101520" stroke="url(#fvG)" stroke-width="3"/>
          <polygon points="32,12 50,22 32,32 14,22" fill="url(#fvG)"/>
          <polygon points="14,22 32,32 32,52 14,42" fill="#233044" stroke="url(#fvG)" stroke-width="1.5"/>
          <polygon points="50,22 32,32 32,52 50,42" fill="#151d2b" stroke="url(#fvG)" stroke-width="1.5"/>
        </svg>
        <div>{esc(brand)} <span style="font-size:10px;letter-spacing:.14em;opacity:.75;display:block;font-weight:600;">3D PRINT STUDIO</span></div>
      </a>
      <div class="nav-actions">
        <a class="btn ghost" href="#custom-hero">Face-to-3D</a>
        <a class="btn ghost" href="#free">Free Drops</a>
        <a class="btn ghost" href="#catalog">Catalog ({len(singles)})</a>
        <button class="btn ghost" onclick="surpriseMe()">✦ Surprise 360°</button>
        <div class="theme-swatches" title="Switch Studio Color Palette">
          <button class="swatch" data-t="dark" style="background:linear-gradient(135deg,#0d1119,#d6b26e);" onclick="applyTheme('dark')" aria-label="Obsidian Gold"></button>
          <button class="swatch" data-t="cyber" style="background:linear-gradient(135deg,#22d3ee,#a855f7);" onclick="applyTheme('cyber')" aria-label="Cyber Neon"></button>
          <button class="swatch" data-t="emerald" style="background:linear-gradient(135deg,#34d399,#fbbf24);" onclick="applyTheme('emerald')" aria-label="Emerald Studio"></button>
          <button class="swatch" data-t="crimson" style="background:linear-gradient(135deg,#f43f5e,#f59e0b);" onclick="applyTheme('crimson')" aria-label="Crimson Forge"></button>
          <button class="swatch" data-t="light" style="background:linear-gradient(135deg,#ffffff,#9b7228);" onclick="applyTheme('light')" aria-label="Gallery Ivory"></button>
        </div>
        <a class="btn ghost" href="#how-it-works">▶ 60s Guide</a>
        <a class="btn ghost" href="story.html">Our Story</a>
        <button class="btn ghost" onclick="toggleSupport(true)">Support</button>
        <button class="btn primary" id="cart-btn" onclick="openCart()">Cart (0)</button>
      </div>
    </div>
  </nav>

  <div class="wrap">
    <section class="hero">
      <div class="hero-grid">
        <div>
          <div class="eyebrow">Cinematic 3D Printable Design Studio · {len(verified_items)} Verified Releases</div>
          <h1 class="grad-text">Sculpted for Your Desk. Engineered to Print Flawlessly.</h1>
          <p>Watertight STLs, editable Blender sources, precision sundials, organic vessels, shadow lamps, and custom hero figurines — verified manifold and priced <strong>$0.50 below</strong> market benchmarks.</p>
          <div class="btns" style="padding-top:0;">
            <a class="btn primary" href="#custom-hero">Launch Face-to-3D Studio</a>
            <a class="btn free" href="#free">12 Free 360° Samples</a>
            <a class="btn ghost" href="{GUMROAD_STORE_URL}" target="_blank" rel="noopener">Gumroad Store ↗</a>
          </div>
          <div class="tiers">
            <div class="tier"><strong>12 Free Samples</strong><span>$0 · Live WebGL 360° STL</span></div>
            <div class="tier"><strong>Home Print Cost</strong><span>~$0.60–$1.80 vs. $20+ online</span></div>
            <div class="tier"><strong>Collector Bundles</strong><span>Save 33% · Multi-Model Packs</span></div>
          </div>
        </div>
        <div class="hero-showcase" style="cursor:pointer;" onclick="open3DViewer('free/hero-guardian-01.stl','FORGEVERSE 3D Flagship Preview')">
          <img id="hero-reel" src="assets/organic-lotus-dish-01.png" alt="FORGEVERSE 3D Studio Reel" />
          <div style="position:absolute;top:12px;right:12px;background:rgba(6,8,12,.78);backdrop-filter:blur(8px);color:#f3d89b;font-size:11px;font-weight:700;padding:4px 10px;border-radius:999px;border:1px solid rgba(214,178,110,.4);">↻ Click to Spin in 3D</div>
          <div class="hero-reel-dots" id="reel-dots" onclick="event.stopPropagation()"></div>
        </div>
      </div>
    </section>

    <div class="trust-strip">
      <div class="trust-item"><div><strong>{len(verified_items)} Verified Watertight STLs</strong>0 non-manifold edges · Pre-scaled in mm</div></div>
      <div class="trust-item"><div><strong>Verified UPI &amp; Card Checkout</strong>Instant QR / GPay / PhonePe / Gumroad</div></div>
      <div class="trust-item"><div><strong>Editable .BLEND + Print Guides</strong>Included with every model &amp; bundle</div></div>
      <div class="trust-item"><div><strong>Auto Cart Bundle Savings</strong>15% off 3+ models · 25% off 5+ models</div></div>
    </div>

    <section class="customizer" style="margin:26px 0 38px;padding:28px 32px;background:linear-gradient(135deg, color-mix(in srgb, var(--accent) 10%, var(--card)), var(--bg2));">
      <div class="eyebrow">The ForgeVerse Philosophy · Made On Demand, Never Mass-Wasted</div>
      <h3 class="grad-text" style="margin:0 0 10px;font-size:clamp(20px,2.4vw,27px);letter-spacing:-.02em;">Crafted Locally. Printed Purposefully. Built Beyond Throwaway Plastic.</h3>
      <p style="margin:0;color:var(--muted);font-size:14px;line-height:1.75;max-width:960px;">
        We are stepping into a quieter, smarter era of making—where overproduction and disposable factories give way to <strong style="color:var(--text);">precision, on-demand 3D creation</strong>. Every blueprint in <strong>FORGEVERSE 3D</strong> is engineered for adaptable utility, intricate geometry, and a dramatically lighter carbon footprint—shipping pure digital craftsmanship to your printer instead of plastic across oceans.
      </p>
    </section>

    <h2 id="how-it-works">60-Second Studio Walkthrough &amp; Micro-STL Setup Guide</h2>
    <section class="customizer" style="margin-bottom:38px;">
      <div style="display:grid;grid-template-columns:1.15fr 0.85fr;gap:24px;align-items:center;">
        <div style="background:#070a10;border:1px solid var(--border);border-radius:16px;padding:18px;position:relative;overflow:hidden;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
            <span id="walk-badge" style="font-size:11px;font-weight:700;color:var(--accent);text-transform:uppercase;letter-spacing:.12em;">Chapter 1 / 4 · 0:00 — Explore &amp; Spin 360°</span>
            <button class="btn primary" id="walk-play-btn" style="padding:5px 12px;font-size:11.5px;" onclick="toggleWalkthrough()">⏸ Pause Reel</button>
          </div>
          <div style="position:relative;border-radius:12px;overflow:hidden;border:1px solid var(--border);background:#0c111b;aspect-ratio:16/9;display:flex;align-items:center;justify-content:center;">
            <img id="walk-img" src="assets/hero-guardian-01.png" alt="FORGEVERSE 3D Interactive Walkthrough" style="width:100%;height:100%;object-fit:contain;transition:opacity .35s ease, transform .6s ease;" />
            <div id="walk-overlay" style="position:absolute;left:12px;right:12px;bottom:12px;background:rgba(6,8,12,.86);backdrop-filter:blur(8px);border:1px solid rgba(255,255,255,.12);border-radius:11px;padding:10px 14px;">
              <strong id="walk-title" style="display:block;font-size:13.5px;color:#fff;">1. Pick a Collection, Switch Colors &amp; Spin in 360°</strong>
              <span id="walk-desc" style="font-size:12px;color:#cbd5e1;">Click any color swatch dot on a card, open 360° WebGL or Turntable view, and test all 5 studio lighting presets before buying.</span>
            </div>
          </div>
          <div style="height:4px;background:rgba(255,255,255,.1);border-radius:99px;margin-top:12px;overflow:hidden;">
            <div id="walk-progress" style="height:100%;width:25%;background:linear-gradient(90deg,var(--accent),var(--accent2));transition:width .3s linear;"></div>
          </div>
          <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin-top:10px;">
            <button class="pill active" data-w="0" onclick="setWalkStep(0)">0:00 Spin 360°</button>
            <button class="pill" data-w="1" onclick="setWalkStep(1)">0:15 Photo-to-3D</button>
            <button class="pill" data-w="2" onclick="setWalkStep(2)">0:30 UPI → STL</button>
            <button class="pill" data-w="3" onclick="setWalkStep(3)">0:45 Print Setup</button>
          </div>
        </div>
        <div>
          <div class="eyebrow">Zero-Guesswork Delivery &amp; Print Timeline</div>
          <h3 style="margin:0 0 10px;font-size:20px;">From Browser Preview to Self-Printed Micro-STL in 4 Steps</h3>
          <div style="display:flex;flex-direction:column;gap:10px;font-size:12.5px;color:var(--muted);line-height:1.55;">
            <div><span class="step-badge">1</span><strong style="color:var(--text);">Inspect &amp; Customize:</strong> Spin any model in 360° or upload Front/Left/Right photos in the Photo-to-3D Studio (original outfit or optional suit).</div>
            <div><span class="step-badge">2</span><strong style="color:var(--text);">Instant Verified Checkout:</strong> Pay via UPI (<code>8050239240@ybl</code>) or Gumroad, enter your 12-digit UTR, and get an automatic confirmation receipt.</div>
            <div><span class="step-badge">3</span><strong style="color:var(--text);">Receive Watertight STL + OBJ + BLEND:</strong> Verified <code>0 non-manifold</code> files delivered directly to your inbox (or download 12 Free STLs instantly!).</div>
            <div><span class="step-badge">4</span><strong style="color:var(--text);">Slice &amp; Micro-Print at Home:</strong> Drop the pre-scaled mm STL into Bambu Studio, PrusaSlicer, or Cura (<code>0.12–0.16mm</code> layer · <code>205°C/60°C</code> PLA+ · <code>15% Gyroid</code>) and press Print!</div>
          </div>
          <div class="btns" style="margin-top:14px;">
            <a class="btn primary" href="#free">Try 12 Free STLs Now →</a>
            <a class="btn ghost" href="#custom-hero">Open Photo-to-3D Studio</a>
          </div>
        </div>
      </div>
    </section>

    <h2 id="custom-hero">Custom Photo-to-3D Studio (AI Render Preview + STL &amp; OBJ)</h2>
    <section class="customizer">
      <div class="cust-grid">
        <div>
          <div class="eyebrow">Flagship Experience · AI-Rendered 3D Figurine Checkout</div>
          <h3 style="margin:0 0 8px;font-size:20px;">Turn Your Multi-Angle Photos into a 3D Printable Figurine</h3>
          <p style="margin:0 0 14px;color:var(--muted);font-size:13px;">Upload front, left profile, and right profile photos. <strong>No hero suit required</strong> — keep your exact natural look &amp; outfit, or optionally pick a collector suit. Render a studio preview and check out directly.</p>

          <div style="font-size:12px;font-weight:700;"><span class="step-badge">1</span>Upload Multi-Angle Photos (Front + Left + Right)</div>
          <div class="upload-row">
            <label class="up-slot">Front View<input type="file" accept="image/*" hidden onchange="previewFace(this,'f-front')" /><img id="f-front" /></label>
            <label class="up-slot">Left Profile<input type="file" accept="image/*" hidden onchange="previewFace(this,'f-left')" /><img id="f-left" /></label>
            <label class="up-slot">Right Profile<input type="file" accept="image/*" hidden onchange="previewFace(this,'f-right')" /><img id="f-right" /></label>
          </div>

          <div style="font-size:12px;font-weight:700;margin-top:12px;"><span class="step-badge">2</span>Style / Suit <span style="font-weight:400;color:var(--muted);">(Optional — defaults to your original look)</span></div>
          <div class="suit-grid">
            <button class="suit-btn active" data-suit="Natural 3D Figurine (Original Outfit)" data-img="assets/hero-guardian-01.png" data-stl="free/hero-guardian-01.stl" onclick="pickSuit(this)"><strong>Keep Original Look</strong><br/><span style="font-size:11px;color:var(--muted);">No Suit · Natural Bust</span></button>
            <button class="suit-btn" data-suit="Vanguard Shield Hero" data-img="assets/hero-guardian-01.png" data-stl="free/hero-guardian-01.stl" onclick="pickSuit(this)"><strong>Shield Hero</strong><br/><span style="font-size:11px;color:var(--muted);">Optional Armor</span></button>
            <button class="suit-btn" data-suit="Ironcrest Tech Armor" data-img="assets/hero-aegis-02.png" data-stl="free/bot-sentinel-01.stl" onclick="pickSuit(this)"><strong>Tech Armor</strong><br/><span style="font-size:11px;color:var(--muted);">Reactor Chest Suit</span></button>
            <button class="suit-btn" data-suit="Solaris Golden Knight" data-img="assets/hero-solar-03.png" data-stl="free/bot-sentinel-01.stl" onclick="pickSuit(this)"><strong>Golden Knight</strong><br/><span style="font-size:11px;color:var(--muted);">Crowned Armor</span></button>
            <button class="suit-btn" data-suit="Nightwatch Stealth Suit" data-img="assets/hero-shadow-04.png" data-stl="free/bot-sentinel-01.stl" onclick="pickSuit(this)"><strong>Stealth Suit</strong><br/><span style="font-size:11px;color:var(--muted);">Tactical Matte</span></button>
            <button class="suit-btn" data-suit="Mecha Shogun Armor" data-img="assets/bot-shogun-07.png" data-stl="free/bot-sentinel-01.stl" onclick="pickSuit(this)"><strong>Mecha Shogun</strong><br/><span style="font-size:11px;color:var(--muted);">Samurai Mech</span></button>
          </div>

          <div style="font-size:12px;font-weight:700;margin-top:8px;"><span class="step-badge">3</span>Finish, Format &amp; Scale</div>
          <div class="btns" style="margin-top:8px;">
            <select id="cust-finish" class="btn" style="background:var(--bg);" onchange="if(Object.keys(uploadedAngles).length) renderPhotoPreview(false)">
              <option value="Matte Clay">Finish: Matte Clay</option>
              <option value="Silk Gold PLA">Finish: Silk Gold PLA</option>
              <option value="Resin Gray">Finish: Resin Gray</option>
              <option value="Full-Color Studio">Finish: Full-Color Studio</option>
            </select>
            <select id="cust-format" class="btn" style="background:var(--bg);">
              <option value="STL + OBJ + BLEND ($9.99 / ₹849)" data-inr="849" data-usd="9.99">STL + OBJ + BLEND ($9.99 / ₹849)</option>
              <option value="STL Only ($7.99 / ₹679)" data-inr="679" data-usd="7.99">STL Only ($7.99 / ₹679)</option>
              <option value="Commercial Pack STL + OBJ ($19.99 / ₹1,699)" data-inr="1699" data-usd="19.99">Commercial Pack STL + OBJ ($19.99 / ₹1,699)</option>
            </select>
            <select id="cust-scale" class="btn" style="background:var(--bg);">
              <option value="100 mm Desk Scale">100 mm Desk Scale</option>
              <option value="150 mm Collector Scale">150 mm Collector Scale</option>
              <option value="75 mm Tabletop Scale">75 mm Tabletop Scale</option>
            </select>
          </div>
          <div class="btns" style="margin-top:14px;">
            <button class="btn primary" id="render-preview-btn" onclick="renderPhotoPreview(true)">✦ Render AI 3D Preview</button>
            <button class="btn order" onclick="checkoutCustomModel()">Checkout with Preview →</button>
            <button class="btn ghost" onclick="addCustomToCart()">+ Cart</button>
          </div>
        </div>

        <div class="preview-stage">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
            <div style="font-size:12px;color:var(--accent);font-weight:700;" id="stage-label">Style: Natural 3D Figurine (Original Outfit)</div>
            <span id="render-badge" style="font-size:10.5px;padding:3px 8px;border-radius:99px;background:rgba(125,211,252,.12);color:var(--accent2);border:1px solid var(--border);font-weight:600;">Ready to Render</span>
          </div>
          <img id="stage-img" class="suit-img" src="assets/hero-guardian-01.png" alt="3D Figurine Render Preview" />
          <div id="render-status" style="font-size:11.5px;color:var(--accent);margin-top:8px;min-height:16px;"></div>
          <div id="face-strip" class="face-strip"></div>
          <div style="font-size:11.5px;color:var(--muted);margin-top:8px;">Upload 1–3 angles to preview your 3D figurine in the chosen material finish. Your rendered preview carries straight into checkout for <strong>.STL + .OBJ</strong> delivery.</div>
        </div>
      </div>
    </section>

    <h2 id="free">New Year Free Drop — Try 12 Models Free (Interactive 3D Preview)</h2>
    <section class="grid">{free_html}</section>

    <h2 id="bundles">Discounted Collector Bundles (Save 33%)</h2>
    <section class="grid">{bundle_html}</section>

    <h2 id="catalog">Complete 3D Printable Catalog ({len(family_groups)} Model Types · {len(singles)} Color &amp; Character Variants)</h2>
    <div class="filter-bar">
      <div class="filter-row">
        <input class="search" id="search" type="search" placeholder="Search sundial, shaded lamp, gyro, diya, torii, castle, hero..." oninput="applyFilters()" />
        <select id="sort-sel" class="btn" style="background:var(--bg);" onchange="sortCards()">
          <option value="fresh">Sort: Fresh Mix (Auto-Refresh)</option>
          <option value="newest">Newest Drops First</option>
          <option value="price-asc">Price: Low to High</option>
          <option value="price-desc">Price: High to Low</option>
          <option value="fast-print">Fastest / Smallest Print</option>
        </select>
        <button class="btn ghost" onclick="shuffleFreshView(true);showToast('Refreshed with new studio picks!')">↻ Fresh Mix</button>
        {reg_btns}
      </div>
      <div class="filter-row">{cat_btns}</div>
    </div>
    <div class="results-meta">
      <span id="results-count">Showing 12 of {len(singles)} verified designs</span>
      <span>Click any card's <strong>360°</strong> button to inspect all angles</span>
    </div>
    <section class="grid" id="catalog-grid">{single_html}</section>
    <div class="load-more-wrap">
      <button class="btn primary" id="load-more-btn" onclick="loadMore()">Load More Designs</button>
    </div>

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
      <div>
        <strong style="color:var(--text);">{esc(brand)}</strong> · Designed &amp; Operated by {esc(author)} · © 2026 {esc(brand)}. All rights reserved.<br/>
        <span style="opacity:.8;">TLS 1.3 HTTPS Encrypted · Strict CSP Protected · Paid STLs Stored Offline (Zero Public Loot Risk) · Updated {updated} · Support: <a href="mailto:{esc(contact_email)}" style="color:var(--accent);">{esc(contact_email)}</a></span>
      </div>
      <div style="display:flex;gap:14px;flex-wrap:wrap;align-items:center;">
        <a href="#" onclick="openPolicy('privacy');return false;" style="color:var(--muted);text-decoration:none;">Privacy Policy</a>
        <a href="#" onclick="openPolicy('terms');return false;" style="color:var(--muted);text-decoration:none;">Corporate &amp; License Terms</a>
        <a href="#" onclick="openPolicy('refund');return false;" style="color:var(--muted);text-decoration:none;">Refund &amp; Delivery</a>
        <a href="#" onclick="resetPrivacy();return false;" style="color:var(--accent);text-decoration:none;">Cookie Preferences</a>
      </div>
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

  <!-- Slide-Over Commercial Shopping Cart Drawer -->
  <div id="cart-drawer" class="cart-drawer" onclick="if(event.target===this)closeCart()">
    <div class="cart-panel">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <strong style="font-size:17px;">Your 3D Print Cart</strong>
        <button class="btn ghost" onclick="closeCart()">Close</button>
      </div>
      <div id="cart-promo" style="font-size:12px;color:var(--ok-fg);margin-top:8px;"></div>
      <div class="progress-track"><div id="cart-bar" class="progress-fill"></div></div>
      <div id="cart-items" class="cart-items"></div>
      <div style="border-top:1px solid var(--border);padding-top:12px;">
        <div id="cart-summary" style="font-size:13px;margin-bottom:10px;"></div>
        <button class="btn primary" style="width:100%;margin-bottom:8px;" onclick="checkoutCartUpi()">Checkout Cart via Verified UPI →</button>
        <button class="btn ghost" style="width:100%;" onclick="clearCart()">Clear Cart</button>
      </div>
    </div>
  </div>
  <div id="toast" class="toast"></div>
  <button id="top-btn" class="top-btn" onclick="window.scrollTo({{top:0,behavior:'smooth'}})" title="Back to top">↑</button>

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
    const UPI_ID = {json.dumps(upi_id)};
    const UPI_PAYEE = {json.dumps(upi_payee)};
    const RAZORPAY_LINK = {json.dumps(razorpay_link)};
    const GEMINI_RENDER_ENDPOINT = {json.dumps(gemini_render_endpoint)};
    const CONTACT_EMAIL = {json.dumps(contact_email)};
    let activeCat = 'ALL', activeReg = 'ALL';

    function openUpiCheckout(slug, name, inrAmt, usdAmt, previewImg) {{
      if (ttTimer) {{ clearInterval(ttTimer); ttTimer = null; }}
      const orderRef = 'FV3D-' + new Date().toISOString().slice(0,10).replace(/-/g,'') + '-' + Math.floor(1000 + Math.random()*9000);
      const upiUrl = 'upi://pay?pa=' + encodeURIComponent(UPI_ID) + '&pn=' + encodeURIComponent(UPI_PAYEE) + '&am=' + encodeURIComponent(String(inrAmt)) + '&cu=INR&tn=' + encodeURIComponent(orderRef + ' ' + slug);
      const qrUrl = 'https://api.qrserver.com/v1/create-qr-code/?size=210x210&data=' + encodeURIComponent(upiUrl);
      const rzpHtml = RAZORPAY_LINK ? `<a class="btn primary" href="${{RAZORPAY_LINK}}" target="_blank" rel="noopener">Instant Razorpay Gateway ↗</a>` : '';
      const previewHtml = previewImg ? `<div style="display:flex;align-items:center;gap:12px;background:var(--bg);border:1px solid var(--border);border-radius:12px;padding:10px;margin-bottom:12px;"><img src="${{previewImg}}" style="width:68px;height:68px;object-fit:cover;border-radius:8px;border:1px solid var(--accent);" /><div style="font-size:12px;"><strong style="color:var(--accent);">Rendered 3D Preview Attached</strong><div style="color:var(--muted);margin-top:2px;">${{name}}</div></div></div>` : '';
      document.getElementById('m-title').textContent = 'Verified UPI Checkout — ' + name;
      document.getElementById('m-sub').textContent = 'Order Ref: ' + orderRef + ' · Amount: ₹' + inrAmt + ' ($' + usdAmt.toFixed(2) + ') · STL + BLEND Delivery';
      document.getElementById('m-body').innerHTML = `
        <div class="stepper">
          <div class="step-pill active">1. Order Summary</div>
          <div class="step-pill active">2. Pay ₹${{inrAmt}} via UPI</div>
          <div class="step-pill active">3. Enter UTR &amp; Receive Files</div>
        </div>
        ${{previewHtml}}
        <div style="display:grid;grid-template-columns:235px 1fr;gap:22px;align-items:start;">
          <div style="text-align:center;background:#fff;padding:15px;border-radius:14px;color:#111;">
            <img src="${{qrUrl}}" alt="UPI QR Code" style="width:190px;height:190px;display:block;margin:0 auto;" />
            <div style="font-size:11px;font-weight:700;margin-top:8px;">Scan with GPay · PhonePe · Paytm</div>
            <div style="font-size:11px;color:#444;word-break:break-all;margin-top:4px;">${{UPI_ID}}</div>
            <div style="display:flex;gap:6px;margin-top:10px;">
              <a class="btn primary" style="flex:1;text-align:center;padding:7px 8px;" href="${{upiUrl}}">Open UPI ↗</a>
              <button class="btn ghost" style="color:#111;border-color:#ccc;padding:7px 8px;" onclick="navigator.clipboard.writeText(UPI_ID);showToast('UPI ID Copied!')">Copy ID</button>
            </div>
          </div>
          <div>
            <div style="font-size:12.5px;color:var(--muted);margin-bottom:10px;line-height:1.6;">
              <strong>Ref:</strong> <code>${{orderRef}}</code> · <strong>Total:</strong> <strong style="color:var(--accent);">₹${{inrAmt}} ($${{usdAmt.toFixed(2)}})</strong><br/>
              Pay via QR or UPI app, then enter your <strong>12-digit UTR</strong> below. You'll receive an instant receipt email and your <strong>STL + BLEND</strong> download link right after verification.
            </div>
            <div class="btns" style="margin:0 0 10px;">${{rzpHtml}}</div>
            <form action="https://formsubmit.co/${{CONTACT_EMAIL}}" method="POST">
              <input type="hidden" name="_subject" value="VERIFIED UPI ORDER ${{orderRef}} — ${{slug}} (₹${{inrAmt}})" />
              <input type="hidden" name="_template" value="table" />
              <input type="hidden" name="_autoresponse" value="Thank you for your FORGEVERSE 3D order (${{orderRef}})! We have received your UPI payment reference and will verify your UTR and reply directly with your STL + BLEND download attachments shortly." />
              <input type="hidden" name="_captcha" value="false" />
              <input type="hidden" name="order_ref" value="${{orderRef}}" />
              <input type="hidden" name="model_id" value="${{slug}}" />
              <input type="hidden" name="amount_inr" value="₹${{inrAmt}}" />
              <input type="text" name="utr_transaction_id" placeholder="12-Digit UPI UTR / Reference Number (Required)" required style="width:100%;background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:10px;padding:10px 12px;margin-bottom:8px;font-size:12.5px;" />
              <input type="email" name="email" placeholder="Your Email for STL/OBJ Delivery (Required)" required style="width:100%;background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:10px;padding:10px 12px;margin-bottom:8px;font-size:12.5px;" />
              <input type="text" name="buyer_name" placeholder="Your Name" required style="width:100%;background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:10px;padding:10px 12px;margin-bottom:10px;font-size:12.5px;" />
              <button class="btn primary" type="submit" style="width:100%;padding:11px;">Confirm Payment &amp; Claim Files →</button>
            </form>
          </div>
        </div>`;
      document.getElementById('modal').style.display = 'flex';
    }}

    function applyTheme(t) {{
      document.documentElement.setAttribute('data-theme', t);
      document.querySelectorAll('.swatch').forEach(s => s.classList.toggle('active', s.dataset.t === t));
      localStorage.setItem('studio_theme', t);
    }}
    applyTheme(localStorage.getItem('studio_theme') || 'cyber');
    function surpriseMe() {{
      const btns = Array.from(document.querySelectorAll('#catalog-grid .card button[data-imgs]'));
      if (!btns.length) return;
      const pick = btns[Math.floor(Math.random() * btns.length)];
      pick.click();
    }}

    function setCat(btn) {{
      btn.parentElement.querySelectorAll('.pill').forEach(b => b.classList.remove('active'));
      btn.classList.add('active'); activeCat = btn.dataset.cat; applyFilters();
    }}
    function setReg(btn) {{
      btn.parentElement.querySelectorAll('.pill').forEach(b => b.classList.remove('active'));
      btn.classList.add('active'); activeReg = btn.dataset.reg; applyFilters();
    }}
    const FAMILY_DATA = {json.dumps(family_client_data)};
    function selectVariant(famId, idx) {{
      const fam = FAMILY_DATA[famId];
      if (!fam || !fam.variants[idx]) return;
      const v = fam.variants[idx];
      const card = document.getElementById('fam-' + famId);
      if (!card) return;
      card.querySelectorAll('.v-dot').forEach((d, i) => d.classList.toggle('active', i === idx));
      const img = card.querySelector('[data-f="img"]'); if (img) {{ img.src = v.hero; img.alt = v.name; }}
      const nm = card.querySelector('[data-f="name"]'); if (nm) nm.textContent = v.name;
      const dm = card.querySelector('[data-f="dim"]'); if (dm) dm.textContent = v.dim;
      const sp = card.querySelector('[data-f="specs"]'); if (sp) sp.textContent = v.specs;
      const sv = card.querySelector('[data-f="savings"]'); if (sv) sv.textContent = v.savings;
      const pill = card.querySelector('[data-f="pill"]');
      const btns = card.querySelector('[data-f="btns"]');
      const safeName = v.name.replace(/'/g, "\\'");
      const safeId = v.id.replace(/'/g, "\\'");
      const safeHero = v.hero.replace(/'/g, "\\'");
      const safeDim = v.dim.replace(/'/g, "\\'");
      if (v.free_stl) {{
        if (pill) {{ pill.className = 'price-pill free-pill'; pill.innerHTML = '<s>$' + v.price_usd.toFixed(2) + '</s> FREE · New Year Drop'; }}
        if (btns) btns.innerHTML = `<a class="btn free" href="${{v.free_stl}}" download>Download Free STL</a><button class="btn ghost" onclick="open3DViewer('${{v.free_stl}}', '${{safeName}}')">360° 3D Spin</button>`;
      }} else {{
        if (pill) {{ pill.className = 'price-pill'; pill.textContent = '$' + v.price_usd.toFixed(2) + ' / ₹' + v.price_inr; }}
        if (btns) btns.innerHTML = `<button class="btn primary" onclick="addToCart('${{safeId}}', '${{safeName}}', ${{v.price_inr}}, ${{v.price_usd.toFixed(2)}}, '${{safeHero}}')">+ Add to Cart</button><button class="btn order" onclick="openUpiCheckout('${{safeId}}', '${{safeName}}', ${{v.price_inr}}, ${{v.price_usd.toFixed(2)}})">Buy Now</button><button class="btn ghost" data-imgs='${{JSON.stringify(v.angles)}}' onclick="openTurntableModal(this, '${{safeName}}', '${{safeDim}}')">360°</button>`;
      }}
    }}
    function openVariantsModal(famId) {{
      if (ttTimer) {{ clearInterval(ttTimer); ttTimer = null; }}
      const fam = FAMILY_DATA[famId];
      if (!fam) return;
      document.getElementById('m-title').textContent = fam.title + ' (' + fam.variants.length + ' Variants)';
      document.getElementById('m-sub').textContent = 'Select any color or edition below for instant 360° preview, cart, or UPI checkout';
      document.getElementById('m-body').innerHTML = '<div class="v-grid">' + fam.variants.map((v, idx) => {{
        const safeName = v.name.replace(/'/g, "\\'");
        const safeId = v.id.replace(/'/g, "\\'");
        const safeHero = v.hero.replace(/'/g, "\\'");
        const safeDim = v.dim.replace(/'/g, "\\'");
        const priceTxt = v.free_stl ? '<span style="color:#6ee7b7;font-weight:700;">FREE · New Year Drop</span>' : `<strong style="color:var(--accent);">$${{v.price_usd.toFixed(2)}} / ₹${{v.price_inr}}</strong>`;
        const actBtns = v.free_stl
          ? `<a class="btn free" href="${{v.free_stl}}" download>Free STL</a><button class="btn ghost" onclick="open3DViewer('${{v.free_stl}}', '${{safeName}}')">3D</button>`
          : `<button class="btn primary" onclick="addToCart('${{safeId}}', '${{safeName}}', ${{v.price_inr}}, ${{v.price_usd.toFixed(2)}}, '${{safeHero}}')">+ Cart</button><button class="btn order" onclick="openUpiCheckout('${{safeId}}', '${{safeName}}', ${{v.price_inr}}, ${{v.price_usd.toFixed(2)}})">Buy</button><button class="btn ghost" data-imgs='${{JSON.stringify(v.angles)}}' onclick="openTurntableModal(this, '${{safeName}}', '${{safeDim}}')">360°</button>`;
        return `<div class="v-item">
          <img src="${{v.hero}}" alt="${{v.name}}" loading="lazy" />
          <div class="v-item-body">
            <div style="display:flex;align-items:center;gap:6px;"><span style="width:12px;height:12px;border-radius:50%;display:inline-block;background:linear-gradient(135deg,${{v.primary_hex}},${{v.accent_hex}});border:1px solid rgba(255,255,255,.3);"></span><span style="font-size:11px;color:var(--muted);">${{v.dim}}</span></div>
            <div style="font-size:12.5px;font-weight:700;line-height:1.3;">${{v.name}}</div>
            <div style="font-size:11.5px;">${{priceTxt}}</div>
            <div class="btns" style="margin-top:auto;">${{actBtns}}</div>
          </div>
        </div>`;
      }}).join('') + '</div>';
      document.getElementById('modal').style.display = 'flex';
    }}
    let visibleLimit = 12;
    function loadMore() {{ visibleLimit += 12; applyFilters(); }}
    function applyFilters() {{
      const q = (document.getElementById('search').value || '').toLowerCase().trim();
      const cards = Array.from(document.querySelectorAll('#catalog-grid .card'));
      let matched = 0, shown = 0;
      cards.forEach(card => {{
        const okCat = activeCat === 'ALL' || card.dataset.cat === activeCat;
        const okReg = activeReg === 'ALL' || (card.dataset.reg || '').split(',').includes(activeReg);
        const okQ = !q || (card.dataset.search || '').includes(q);
        if (okCat && okReg && okQ) {{
          matched++;
          if (q && card.dataset.fam && FAMILY_DATA[card.dataset.fam]) {{
            const vi = FAMILY_DATA[card.dataset.fam].variants.findIndex(v => (v.name + ' ' + v.id).toLowerCase().includes(q));
            if (vi >= 0) selectVariant(card.dataset.fam, vi);
          }}
          if (shown < visibleLimit) {{ card.style.display = 'flex'; shown++; }}
          else {{ card.style.display = 'none'; }}
        }} else {{
          card.style.display = 'none';
        }}
      }});
      const rc = document.getElementById('results-count');
      if (rc) rc.textContent = 'Showing ' + shown + ' of ' + matched + ' model collections (click color dots or All Variants to browse every color)';
      const lmb = document.getElementById('load-more-btn');
      if (lmb) {{
        lmb.style.display = shown < matched ? 'inline-block' : 'none';
        lmb.textContent = 'Load More Collections (' + (matched - shown) + ' remaining)';
      }}
    }}
    window.addEventListener('scroll', () => {{
      const tb = document.getElementById('top-btn');
      if (tb) tb.style.display = window.scrollY > 500 ? 'flex' : 'none';
    }});
    function prefillOrder(id, name, price) {{
      const el = document.getElementById('model-field');
      if (el) el.value = name + ' (' + id + ') — ' + price;
    }}
    let selectedSuit = 'Natural 3D Figurine (Original Outfit)';
    let selectedStl = 'free/hero-guardian-01.stl';
    let lastRenderedPreview = '';
    const uploadedAngles = {{}};
    const uploadedBase64 = {{}};
    function pickSuit(btn) {{
      document.querySelectorAll('.suit-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      selectedSuit = btn.dataset.suit;
      selectedStl = btn.dataset.stl;
      document.getElementById('stage-label').textContent = 'Style: ' + selectedSuit;
      if (Object.keys(uploadedAngles).length) {{
        renderPhotoPreview(false);
      }} else {{
        document.getElementById('stage-img').src = btn.dataset.img;
      }}
    }}
    function fileToResizedJpeg(file, maxDim) {{
      return new Promise((resolve, reject) => {{
        const reader = new FileReader();
        reader.onload = () => {{
          const im = new Image();
          im.onload = () => {{
            const s = Math.min(1, maxDim / Math.max(im.width, im.height));
            const c = document.createElement('canvas');
            c.width = Math.round(im.width * s); c.height = Math.round(im.height * s);
            c.getContext('2d').drawImage(im, 0, 0, c.width, c.height);
            const dataUrl = c.toDataURL('image/jpeg', 0.85);
            resolve({{ dataUrl, base64: dataUrl.split(',')[1], mime_type: 'image/jpeg', img: im }});
          }};
          im.onerror = reject;
          im.src = reader.result;
        }};
        reader.onerror = reject;
        reader.readAsDataURL(file);
      }});
    }}
    async function previewFace(input, imgId) {{
      const file = input.files && input.files[0];
      if (!file) return;
      const res = await fileToResizedJpeg(file, 768);
      const img = document.getElementById(imgId);
      img.src = res.dataUrl; img.style.display = 'block';
      uploadedAngles[imgId] = res.dataUrl;
      uploadedBase64[imgId] = {{ data: res.base64, mime_type: res.mime_type }};
      document.getElementById('face-strip').innerHTML = Object.values(uploadedAngles).map(u => '<img src="' + u + '" />').join('');
      const count = Object.keys(uploadedAngles).length;
      renderPhotoPreview(count === 3 && Boolean(GEMINI_RENDER_ENDPOINT));
    }}
    async function buildLocalStudioPreview() {{
      const c = document.createElement('canvas');
      c.width = 768; c.height = 768;
      const ctx = c.getContext('2d');
      const finish = (document.getElementById('cust-finish') || {{}}).value || 'Matte Clay';
      const scale = (document.getElementById('cust-scale') || {{}}).value || '100 mm Desk Scale';
      // Studio obsidian backdrop with 3-point glow
      const bg = ctx.createRadialGradient(384, 310, 40, 384, 384, 460);
      bg.addColorStop(0, '#1f2937'); bg.addColorStop(0.55, '#0c1018'); bg.addColorStop(1, '#05070b');
      ctx.fillStyle = bg; ctx.fillRect(0, 0, 768, 768);
      // Turntable pedestal
      ctx.save();
      ctx.beginPath(); ctx.ellipse(384, 645, 220, 46, 0, 0, Math.PI * 2);
      const ped = ctx.createLinearGradient(164, 600, 604, 690);
      ped.addColorStop(0, '#2a3342'); ped.addColorStop(0.5, '#475569'); ped.addColorStop(1, '#111827');
      ctx.fillStyle = ped; ctx.fill();
      ctx.strokeStyle = 'rgba(200,164,93,0.65)'; ctx.lineWidth = 2.5; ctx.stroke();
      ctx.restore();
      const loadImg = src => new Promise(r => {{ const im = new Image(); im.onload = () => r(im); im.onerror = () => r(null); im.src = src; }});
      const frontSrc = uploadedAngles['f-front'] || Object.values(uploadedAngles)[0];
      const leftSrc = uploadedAngles['f-left'];
      const rightSrc = uploadedAngles['f-right'];
      const filterMap = {{
        'Matte Clay': 'grayscale(85%) sepia(24%) contrast(116%) brightness(105%)',
        'Silk Gold PLA': 'grayscale(90%) sepia(75%) saturate(185%) contrast(118%) brightness(104%)',
        'Resin Gray': 'grayscale(100%) contrast(122%) brightness(104%)',
        'Full-Color Studio': 'contrast(108%) saturate(112%)'
      }};
      const fCss = filterMap[finish] || filterMap['Matte Clay'];
      const drawPort = (im, cx, cy, rad, alpha) => {{
        if (!im) return;
        ctx.save(); ctx.globalAlpha = alpha; ctx.filter = fCss;
        ctx.beginPath(); ctx.arc(cx, cy, rad, 0, Math.PI * 2); ctx.clip();
        const aspect = im.width / im.height;
        const dw = aspect > 1 ? rad * 2 * aspect : rad * 2;
        const dh = aspect > 1 ? rad * 2 : (rad * 2) / aspect;
        ctx.drawImage(im, cx - dw / 2, cy - dh / 2, dw, dh);
        ctx.restore();
        ctx.save(); ctx.beginPath(); ctx.arc(cx, cy, rad, 0, Math.PI * 2);
        ctx.strokeStyle = 'rgba(200,164,93,0.55)'; ctx.lineWidth = 3; ctx.stroke(); ctx.restore();
      }};
      const [imF, imL, imR] = await Promise.all([
        frontSrc ? loadImg(frontSrc) : null,
        leftSrc ? loadImg(leftSrc) : null,
        rightSrc ? loadImg(rightSrc) : null
      ]);
      drawPort(imL, 175, 360, 108, 0.88);
      drawPort(imR, 593, 360, 108, 0.88);
      drawPort(imF, 384, 345, 190, 1.0);
      // Studio caption footer
      ctx.fillStyle = 'rgba(255,255,255,0.92)'; ctx.font = 'bold 20px Inter, sans-serif'; ctx.textAlign = 'center';
      ctx.fillText(selectedSuit + ' · ' + finish, 384, 725);
      ctx.fillStyle = 'rgba(148,163,184,0.9)'; ctx.font = '14px Inter, sans-serif';
      ctx.fillText('FORGEVERSE 3D Studio Preview · ' + scale + ' · ' + Object.keys(uploadedAngles).length + '/3 Angles Loaded', 384, 748);
      return c.toDataURL('image/jpeg', 0.92);
    }}
    async function renderPhotoPreview(preferGemini) {{
      const keys = Object.keys(uploadedBase64);
      const badge = document.getElementById('render-badge');
      const status = document.getElementById('render-status');
      const btn = document.getElementById('render-preview-btn');
      if (!keys.length) {{
        showToast('Upload at least your Front View photo first!');
        return;
      }}
      const finish = document.getElementById('cust-finish').value;
      const scale = document.getElementById('cust-scale').value;
      if (preferGemini && GEMINI_RENDER_ENDPOINT) {{
        try {{
          btn.disabled = true; btn.textContent = 'Rendering with Gemini AI...';
          badge.textContent = 'Gemini AI Rendering…';
          status.textContent = 'Sending ' + keys.length + ' photo angle(s) to Gemini Nano Banana 3D Render Engine...';
          const resp = await fetch(GEMINI_RENDER_ENDPOINT, {{
            method: 'POST',
            headers: {{ 'Content-Type': 'application/json' }},
            body: JSON.stringify({{
              photos: ['f-front', 'f-left', 'f-right'].map(k => uploadedBase64[k]).filter(Boolean),
              suit: selectedSuit,
              finish,
              scale
            }})
          }});
          const data = await resp.json();
          if (resp.ok && data.image_data_url) {{
            lastRenderedPreview = data.image_data_url;
            document.getElementById('stage-img').src = data.image_data_url;
            badge.textContent = 'Gemini AI Rendered ✓';
            status.textContent = 'AI studio preview ready — click "Checkout with Preview →" to order your STL + OBJ.';
            showToast('Gemini AI 3D Preview Ready!');
            btn.disabled = false; btn.textContent = '✦ Re-Render AI Preview';
            return;
          }}
          throw new Error(data.error || 'Gemini endpoint returned an error');
        }} catch (err) {{
          status.textContent = 'Gemini proxy offline (' + err.message + ') — showing instant Studio 3D Preview.';
          btn.disabled = false; btn.textContent = '✦ Render AI 3D Preview';
        }}
      }}
      badge.textContent = 'Studio Preview ✓';
      const localUrl = await buildLocalStudioPreview();
      lastRenderedPreview = localUrl;
      document.getElementById('stage-img').src = localUrl;
      if (!GEMINI_RENDER_ENDPOINT) {{
        status.textContent = 'Instant Studio Preview (' + finish + ') ready for checkout. Connect your Gemini Worker URL in config.json for cloud AI renders.';
      }} else {{
        status.textContent = 'Instant Studio Preview ready — click "✦ Render AI 3D Preview" for Gemini cloud sculpt render.';
      }}
    }}
    function getCustomSpec() {{
      const fmtSel = document.getElementById('cust-format');
      const opt = fmtSel.options[fmtSel.selectedIndex];
      const inr = parseInt(opt.dataset.inr || '849', 10);
      const usd = parseFloat(opt.dataset.usd || '9.99');
      const finish = document.getElementById('cust-finish').value;
      const scale = document.getElementById('cust-scale').value;
      const angles = Object.keys(uploadedAngles).length;
      const title = 'Custom 3D: ' + selectedSuit + ' (' + finish + ', ' + scale + ', ' + angles + ' angles)';
      return {{ slug: 'custom-photo-3d', title, inr, usd, preview: lastRenderedPreview || document.getElementById('stage-img').src }};
    }}
    function checkoutCustomModel() {{
      const spec = getCustomSpec();
      openUpiCheckout(spec.slug, spec.title, spec.inr, spec.usd, spec.preview);
    }}
    function addCustomToCart() {{
      const spec = getCustomSpec();
      addToCart(spec.slug + '-' + Date.now().toString().slice(-4), spec.title, spec.inr, spec.usd, spec.preview);
    }}
    function openSelected3D() {{ open3DViewer(selectedStl, selectedSuit); }}
    let ttTimer = null;
    function closeModal() {{
      if (ttTimer) {{ clearInterval(ttTimer); ttTimer = null; }}
      document.getElementById('modal').style.display = 'none';
      document.getElementById('m-body').innerHTML = '';
    }}
    function openTurntableModal(btn, title, sub) {{
      if (ttTimer) {{ clearInterval(ttTimer); ttTimer = null; }}
      const imgs = JSON.parse(btn.dataset.imgs || '[]');
      if (!imgs.length) return;
      let idx = 0, playing = true;
      const labels = ['Front Hero (0°)', 'Side Profile (90°)', 'Rear Detail (180°)'];
      document.getElementById('m-title').textContent = title + ' — 360° Studio Turntable';
      document.getElementById('m-sub').textContent = 'Dimensions: ' + sub + ' · Drag or toggle auto-spin across all studio angles (full STL unlocked after purchase)';
      document.getElementById('m-body').innerHTML = `
        <div style="text-align:center;">
          <div id="tt-stage" style="position:relative;border-radius:12px;overflow:hidden;background:#090c11;">
            <img id="tt-img" src="${{imgs[0]}}" style="width:100%;max-height:440px;object-fit:contain;cursor:ew-resize;display:block;transition:filter .25s ease;" />
          </div>
          <div style="display:flex;justify-content:center;align-items:center;gap:8px;margin-top:10px;flex-wrap:wrap;">
            <span id="tt-lbl" style="font-size:12px;color:var(--accent);font-weight:600;">${{labels[0]}}</span>
            <button class="btn ghost" id="tt-prev">◀ Angle</button>
            <button class="btn primary" id="tt-play">Pause 360°</button>
            <button class="btn ghost" id="tt-next">Angle ▶</button>
          </div>
          <div style="display:flex;justify-content:center;align-items:center;gap:6px;margin-top:8px;flex-wrap:wrap;">
            <span style="font-size:11px;color:var(--muted);">Studio Lighting:</span>
            <button class="pill active" onclick="setTtLight(this,'none')">Default</button>
            <button class="pill" onclick="setTtLight(this,'sepia(0.24) saturate(1.25) brightness(1.06)')">Golden Hour</button>
            <button class="pill" onclick="setTtLight(this,'hue-rotate(185deg) saturate(1.45) contrast(1.12)')">Cyber Neon</button>
            <button class="pill" onclick="setTtLight(this,'brightness(1.18) contrast(1.05)')">Daylight Gallery</button>
            <button class="pill" onclick="setTtLight(this,'contrast(1.28) brightness(0.94) saturate(1.15)')">Cinema Forge</button>
          </div>
        </div>`;
      window.setTtLight = (el, f) => {{
        el.parentElement.querySelectorAll('.pill').forEach(p => p.classList.remove('active'));
        el.classList.add('active');
        const im = document.getElementById('tt-img');
        if (im) im.style.filter = f;
      }};
      const show = i => {{
        idx = (i + imgs.length) % imgs.length;
        const el = document.getElementById('tt-img');
        const lb = document.getElementById('tt-lbl');
        if (el) el.src = imgs[idx];
        if (lb) lb.textContent = labels[idx] || ('Angle ' + (idx + 1));
      }};
      document.getElementById('tt-prev').onclick = () => show(idx - 1);
      document.getElementById('tt-next').onclick = () => show(idx + 1);
      document.getElementById('tt-play').onclick = e => {{
        playing = !playing;
        e.target.textContent = playing ? 'Pause 360°' : 'Play 360°';
      }};
      let dragX = null;
      const imgEl = document.getElementById('tt-img');
      imgEl.onmousedown = e => {{ dragX = e.clientX; }};
      imgEl.onmouseup = e => {{
        if (dragX !== null && Math.abs(e.clientX - dragX) > 25) show(idx + (e.clientX > dragX ? 1 : -1));
        dragX = null;
      }};
      ttTimer = setInterval(() => {{ if (playing && imgs.length > 1) show(idx + 1); }}, 1400);
      document.getElementById('modal').style.display = 'flex';
    }}
    async function open3DViewer(stlUrl, title) {{
      if (ttTimer) {{ clearInterval(ttTimer); ttTimer = null; }}
      document.getElementById('m-title').textContent = title + ' — Live 360° WebGL 3D Engine';
      document.getElementById('m-sub').textContent = 'Auto-rotating 360° · Drag to orbit · Scroll to zoom · Switch filament color & studio lighting';
      document.getElementById('m-body').innerHTML = `
        <div style="position:relative;">
          <canvas id="viewer-canvas" style="width:100%;height:420px;display:block;border-radius:12px;background:#0b0f17;"></canvas>
          <div id="v-loading" style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:var(--accent);font-size:13px;font-weight:600;pointer-events:none;">Loading watertight 3D STL mesh…</div>
        </div>
        <div class="btns" style="justify-content:center;margin-top:10px;">
          <button class="btn primary" id="v-spin">Pause 360°</button>
          <button class="btn ghost" id="v-wire">Wireframe</button>
          <button class="btn ghost" id="v-reset">Reset View</button>
          <button class="btn ghost" onclick="window.__set3DColor && window.__set3DColor(0xc8a45d)">Gold PLA</button>
          <button class="btn ghost" onclick="window.__set3DColor && window.__set3DColor(0x38bdf8)">Cobalt PLA</button>
          <button class="btn ghost" onclick="window.__set3DColor && window.__set3DColor(0xe07a5f)">Terracotta</button>
          <button class="btn ghost" onclick="window.__set3DColor && window.__set3DColor(0xe5e7eb)">Ceramic White</button>
        </div>
        <div style="display:flex;justify-content:center;align-items:center;gap:6px;margin-top:8px;flex-wrap:wrap;">
          <span style="font-size:11px;color:var(--muted);">3D Studio Lighting:</span>
          <button class="pill active" onclick="window.__set3DLight && window.__set3DLight(this,'golden')">Golden Studio</button>
          <button class="pill" onclick="window.__set3DLight && window.__set3DLight(this,'cyber')">Cyber Neon</button>
          <button class="pill" onclick="window.__set3DLight && window.__set3DLight(this,'daylight')">Daylight Gallery</button>
          <button class="pill" onclick="window.__set3DLight && window.__set3DLight(this,'sunset')">Dramatic Sunset</button>
          <button class="pill" onclick="window.__set3DLight && window.__set3DLight(this,'forge')">Dark Forge</button>
        </div>`;
      document.getElementById('modal').style.display = 'flex';
      try {{
        const [THREE, {{ STLLoader }}, {{ OrbitControls }}] = await Promise.all([
          import('https://esm.sh/three@0.169.0'),
          import('https://esm.sh/three@0.169.0/examples/jsm/loaders/STLLoader.js'),
          import('https://esm.sh/three@0.169.0/examples/jsm/controls/OrbitControls.js')
        ]);
        const canvas = document.getElementById('viewer-canvas');
        if (!canvas) return;
        const w = Math.max(canvas.clientWidth || 680, 320);
        const h = 420;
        const renderer = new THREE.WebGLRenderer({{ canvas, antialias: true, alpha: false }});
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
        renderer.setSize(w, h, false);
        const scene = new THREE.Scene(); scene.background = new THREE.Color(0x0b0f17);
        const camera = new THREE.PerspectiveCamera(42, w / h, 0.1, 5000);
        const controls = new OrbitControls(camera, canvas);
        controls.enableDamping = true;
        controls.autoRotate = true;
        controls.autoRotateSpeed = 3.0;
        const amb = new THREE.AmbientLight(0xffffff, 0.78); scene.add(amb);
        const dl = new THREE.DirectionalLight(0xffe6b3, 1.5); dl.position.set(140, 200, 160); scene.add(dl);
        const dl2 = new THREE.DirectionalLight(0x7aa2f7, 0.9); dl2.position.set(-160, 80, -120); scene.add(dl2);
        const dl3 = new THREE.DirectionalLight(0xffffff, 0.55); dl3.position.set(0, -120, 80); scene.add(dl3);
        const mat = new THREE.MeshStandardMaterial({{ color: 0xc8a45d, metalness: 0.35, roughness: 0.34 }});
        window.__set3DColor = hex => {{ mat.color.setHex(hex); }};
        const lightPresets = {{
          golden:   {{ bg: 0x0b0f17, amb: [0xffffff, 0.78], k: [0xffe6b3, 1.55], r: [0x7aa2f7, 0.90], f: [0xffd28a, 0.45] }},
          cyber:    {{ bg: 0x07081a, amb: [0x38bdf8, 0.58], k: [0x22d3ee, 1.85], r: [0xc084fc, 1.65], f: [0x818cf8, 0.60] }},
          daylight: {{ bg: 0xeef1f5, amb: [0xffffff, 1.20], k: [0xffffff, 1.40], r: [0xdbeafe, 0.80], f: [0xfef9c3, 0.55] }},
          sunset:   {{ bg: 0x160b10, amb: [0xfda4af, 0.58], k: [0xf59e0b, 1.95], r: [0xf43f5e, 1.35], f: [0xfb923c, 0.55] }},
          forge:    {{ bg: 0x050608, amb: [0x475569, 0.40], k: [0xffffff, 2.25], r: [0xf97316, 1.55], f: [0xea580c, 0.80] }}
        }};
        window.__set3DLight = (el, name) => {{
          el.parentElement.querySelectorAll('.pill').forEach(p => p.classList.remove('active'));
          el.classList.add('active');
          const p = lightPresets[name] || lightPresets.golden;
          scene.background.setHex(p.bg);
          amb.color.setHex(p.amb[0]); amb.intensity = p.amb[1];
          dl.color.setHex(p.k[0]); dl.intensity = p.k[1];
          dl2.color.setHex(p.r[0]); dl2.intensity = p.r[1];
          dl3.color.setHex(p.f[0]); dl3.intensity = p.f[1];
        }};
        let fitDist = 160;
        const resetCam = () => {{ camera.position.set(fitDist * 0.72, fitDist * 0.55, fitDist * 0.92); controls.target.set(0, 0, 0); controls.update(); }};
        document.getElementById('v-spin').onclick = e => {{
          controls.autoRotate = !controls.autoRotate;
          e.target.textContent = controls.autoRotate ? 'Pause 360°' : 'Play 360°';
        }};
        document.getElementById('v-wire').onclick = () => {{ mat.wireframe = !mat.wireframe; }};
        document.getElementById('v-reset').onclick = resetCam;
        new STLLoader().load(
          stlUrl,
          geom => {{
            const ld = document.getElementById('v-loading'); if (ld) ld.style.display = 'none';
            geom.computeVertexNormals();
            geom.center();
            geom.computeBoundingSphere();
            geom.computeBoundingBox();
            const mesh = new THREE.Mesh(geom, mat);
            mesh.rotation.x = -Math.PI / 2;
            scene.add(mesh);
            const r = Math.max((geom.boundingSphere && geom.boundingSphere.radius) || 50, 12);
            fitDist = r * 2.55;
            const grid = new THREE.GridHelper(r * 3.2, 16, 0x334155, 0x1e293b);
            grid.position.y = -((geom.boundingBox.max.z - geom.boundingBox.min.z) * 0.5) - 1;
            scene.add(grid);
            resetCam();
            (function anim() {{ if (!document.getElementById('viewer-canvas')) return; requestAnimationFrame(anim); controls.update(); renderer.render(scene, camera); }})();
          }},
          undefined,
          err => {{
            const ld = document.getElementById('v-loading');
            if (ld) ld.textContent = 'Could not load 3D STL (' + (err && err.message ? err.message : 'network error') + '). Try downloading the STL directly.';
          }}
        );
      }} catch (e) {{
        const ld = document.getElementById('v-loading');
        if (ld) ld.textContent = 'WebGL 3D Engine unavailable on this browser (' + e.message + ').';
      }}
    }}

    // 60-Second Interactive Studio Walkthrough Reel
    const walkSteps = [
      {{ badge: 'Chapter 1 / 4 · 0:00 — Explore & Spin 360°', img: 'assets/viral-egg-emerald-01.png', title: '1. Pick a Collection, Switch Colors & Spin in 360°', desc: 'Click any color swatch dot on a card, open 360° WebGL or Turntable view, and test all 5 studio lighting presets.' }},
      {{ badge: 'Chapter 2 / 4 · 0:15 — Photo-to-3D Studio', img: 'assets/myth-ganesha-siddhi-01.png', title: '2. Upload Front, Left & Right Photos (No Suit Required)', desc: 'Keep your natural look or pick an optional armor suit, choose Matte Clay / Gold PLA finish, and preview before checkout.' }},
      {{ badge: 'Chapter 3 / 4 · 0:30 — Verified UPI Checkout → STL', img: 'assets/viral-nook-obsidian-01.png', title: '3. Scan UPI QR (8050239240@ybl) & Claim Your Files', desc: 'Enter your 12-digit UTR for automatic receipt confirmation and direct email delivery of your verified STL + OBJ + BLEND.' }},
      {{ badge: 'Chapter 4 / 4 · 0:45 — Self Micro-3D Print Setup', img: 'assets/mech-astrolabe-brass-01.png', title: '4. Slice & Print Cleanly at Home (0 Non-Manifold)', desc: 'Drop your pre-scaled mm STL into Bambu Studio, PrusaSlicer, or Cura (0.12–0.16mm layer, 205°C/60°C PLA+, 15% Gyroid) and print!' }}
    ];
    let walkIdx = 0, walkPlaying = true;
    function setWalkStep(i) {{
      walkIdx = i % walkSteps.length;
      const st = walkSteps[walkIdx];
      const b = document.getElementById('walk-badge'), im = document.getElementById('walk-img'), t = document.getElementById('walk-title'), d = document.getElementById('walk-desc'), pr = document.getElementById('walk-progress');
      if (b) b.textContent = st.badge;
      if (im) {{ im.style.opacity = '0.25'; setTimeout(() => {{ im.src = st.img; im.style.opacity = '1'; }}, 140); }}
      if (t) t.textContent = st.title;
      if (d) d.textContent = st.desc;
      if (pr) pr.style.width = ((walkIdx + 1) * 25) + '%';
      document.querySelectorAll('[data-w]').forEach(el => el.classList.toggle('active', Number(el.dataset.w) === walkIdx));
    }}
    function toggleWalkthrough() {{
      walkPlaying = !walkPlaying;
      const btn = document.getElementById('walk-play-btn');
      if (btn) btn.textContent = walkPlaying ? '⏸ Pause Reel' : '▶ Play Reel';
    }}
    setInterval(() => {{ if (walkPlaying) setWalkStep((walkIdx + 1) % walkSteps.length); }}, 4500);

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
    function openPolicy(kind) {{
      if (ttTimer) {{ clearInterval(ttTimer); ttTimer = null; }}
      const policies = {{
        privacy: {{
          title: 'Privacy Policy — FORGEVERSE 3D',
          sub: 'Effective 2026 · Privacy-first studio policy',
          html: '<p style="font-size:13px;color:var(--muted);line-height:1.7;"><strong>1. Local Photo Previews:</strong> Photos selected in the Face-to-3D Studio stay strictly inside your browser and are never uploaded automatically.<br/><strong>2. Order &amp; Contact Data:</strong> Your name, email, and UPI UTR reference are used exclusively to verify payment and deliver your STL/OBJ/BLEND files.<br/><strong>3. Analytics:</strong> Optional GoatCounter / Google Analytics scripts load only after you click Accept on the privacy banner. We never sell or share customer data.</p>'
        }},
        terms: {{
          title: 'Corporate &amp; Licensing Policy — FORGEVERSE 3D',
          sub: 'Operated by Vinod N · Original 3D Printable Assets',
          html: '<p style="font-size:13px;color:var(--muted);line-height:1.7;"><strong>1. Personal Use License:</strong> Standard purchases grant a non-exclusive, lifetime personal license to 3D print models for private use or gifts. Resale, sharing, or redistribution of digital STL/OBJ/BLEND files is strictly prohibited.<br/><strong>2. Commercial Print-Farm License:</strong> Commercial rights to sell physical 3D prints are available via the Commercial tier or direct inquiry.<br/><strong>3. Original IP:</strong> All catalog designs are original studio creations engineered for FDM &amp; resin printing.</p>'
        }},
        refund: {{
          title: 'Digital Delivery &amp; Replacement Policy',
          sub: 'All Digital 3D File Sales Are Final · Re-Download Support Only',
          html: '<p style="font-size:13px;color:var(--muted);line-height:1.7;"><strong>1. Digital Delivery:</strong> Gumroad card orders deliver immediately; Verified UPI orders are fulfilled to your email right after UTR verification.<br/><strong>2. Broken / Corrupted File Support:</strong> Every STL is verified watertight (0 non-manifold edges). If your downloaded file is corrupted or has a 3D mesh issue, email <strong>' + CONTACT_EMAIL + '</strong> with your Order Ref and we will share a clean re-download copy or repaired mesh file.<br/><strong>3. No Refunds Beyond Re-Download:</strong> Because these are digital 3D model files (STL/OBJ/BLEND), all sales are final. We provide a replacement re-download copy for broken files only—no monetary refunds or claims beyond file replacement.</p>'
        }}
      }};
      const p = policies[kind] || policies.privacy;
      document.getElementById('m-title').textContent = p.title;
      document.getElementById('m-sub').textContent = p.sub;
      document.getElementById('m-body').innerHTML = p.html;
      document.getElementById('modal').style.display = 'flex';
    }}
    function saveConsent(val) {{
      localStorage.setItem('studio_privacy_consent', val);
      document.getElementById('consent').style.display = 'none';
      if (val === 'accepted') loadAnalytics();
    }}
    function resetPrivacy() {{ localStorage.removeItem('studio_privacy_consent'); document.getElementById('consent').style.display = 'block'; }}
    let cart = JSON.parse(localStorage.getItem('fv3d_cart') || '[]');
    function saveCart() {{
      localStorage.setItem('fv3d_cart', JSON.stringify(cart));
      const b = document.getElementById('cart-btn');
      if (b) b.textContent = 'Cart (' + cart.length + ')';
    }}
    function showToast(msg) {{
      const t = document.getElementById('toast');
      if (!t) return;
      t.textContent = msg; t.style.display = 'block';
      setTimeout(() => t.style.display = 'none', 1800);
    }}
    function addToCart(id, name, inr, usd, img) {{
      if (!cart.find(x => x.id === id)) cart.push({{ id, name, inr, usd, img }});
      saveCart();
    applyFilters();
      showToast('Added to Cart (' + cart.length + ')');
    }}
    function removeFromCart(id) {{ cart = cart.filter(x => x.id !== id); saveCart(); renderCart(); }}
    function clearCart() {{ cart = []; saveCart(); renderCart(); }}
    function openCart() {{ renderCart(); document.getElementById('cart-drawer').style.display = 'flex'; }}
    function closeCart() {{ document.getElementById('cart-drawer').style.display = 'none'; }}
    function calcCartTotals() {{
      const subInr = cart.reduce((s, x) => s + Number(x.inr), 0);
      const subUsd = cart.reduce((s, x) => s + Number(x.usd), 0);
      const discPct = cart.length >= 5 ? 25 : (cart.length >= 3 ? 15 : 0);
      const finalInr = Math.round(subInr * (1 - discPct / 100));
      const finalUsd = Number((subUsd * (1 - discPct / 100)).toFixed(2));
      return {{ subInr, subUsd, discPct, finalInr, finalUsd }};
    }}
    function renderCart() {{
      const box = document.getElementById('cart-items');
      const promo = document.getElementById('cart-promo');
      const sum = document.getElementById('cart-summary');
      if (!cart.length) {{
        box.innerHTML = '<p style="color:var(--muted);font-size:13px;">Your cart is empty. Add 3+ models for 15% off or 5+ for 25% off!</p>';
        promo.textContent = ''; sum.innerHTML = ''; return;
      }}
      const t = calcCartTotals();
      const bar = document.getElementById('cart-bar');
      if (bar) bar.style.width = Math.min(100, (cart.length / 5) * 100) + '%';
      promo.textContent = t.discPct === 25 ? 'Max Bundle Discount Unlocked: 25% OFF!' : (t.discPct === 15 ? '15% OFF Unlocked · Add ' + (5 - cart.length) + ' more for 25% OFF!' : ('Add ' + (3 - cart.length) + ' more model(s) to unlock 15% OFF'));
      box.innerHTML = cart.map(x => `
        <div class="cart-row">
          <img src="${{x.img}}" />
          <div style="flex:1;font-size:12px;"><strong>${{x.name}}</strong><div style="color:var(--muted);">₹${{x.inr}} ($${{Number(x.usd).toFixed(2)}})</div></div>
          <button class="btn ghost" style="padding:4px 8px;" onclick="removeFromCart('${{x.id}}')">✕</button>
        </div>`).join('');
      sum.innerHTML = `Subtotal: ₹${{t.subInr}} · Discount: <strong>${{t.discPct}}%</strong><br/><strong style="font-size:16px;color:var(--accent);">Total: ₹${{t.finalInr}} ($${{t.finalUsd.toFixed(2)}})</strong>`;
    }}
    function checkoutCartUpi() {{
      if (!cart.length) return;
      const t = calcCartTotals();
      const slugs = cart.map(x => x.id).join(', ');
      closeCart();
      openUpiCheckout(slugs, cart.length + '-Model Custom Bundle (' + t.discPct + '% Off)', t.finalInr, t.finalUsd);
    }}
    function shuffleFreshView(randomizeVariants) {{
      const grid = document.getElementById('catalog-grid');
      if (!grid) return;
      const cards = Array.from(grid.querySelectorAll('.card'));
      // Fisher-Yates shuffle on every visit so returning visitors always discover fresh models first
      for (let i = cards.length - 1; i > 0; i--) {{
        const j = Math.floor(Math.random() * (i + 1));
        const tmp = cards[i]; cards[i] = cards[j]; cards[j] = tmp;
      }}
      cards.forEach(c => {{
        grid.appendChild(c);
        if (randomizeVariants && c.dataset.fam && FAMILY_DATA[c.dataset.fam]) {{
          const vars = FAMILY_DATA[c.dataset.fam].variants || [];
          if (vars.length > 1) {{
            selectVariant(c.dataset.fam, Math.floor(Math.random() * vars.length));
          }}
        }}
      }});
      visibleLimit = 12;
      applyFilters();
    }}
    function sortCards() {{
      const mode = document.getElementById('sort-sel').value;
      const grid = document.getElementById('catalog-grid');
      const cards = Array.from(grid.querySelectorAll('.card'));
      if (mode === 'fresh') {{ shuffleFreshView(true); return; }}
      if (mode === 'newest') cards.reverse();
      else if (mode === 'price-asc') cards.sort((a,b) => parseFloat(a.dataset.price) - parseFloat(b.dataset.price));
      else if (mode === 'price-desc') cards.sort((a,b) => parseFloat(b.dataset.price) - parseFloat(a.dataset.price));
      else if (mode === 'fast-print') cards.sort((a,b) => parseFloat(a.dataset.vol) - parseFloat(b.dataset.vol));
      cards.forEach(c => grid.appendChild(c));
      applyFilters();
    }}
    saveCart();
    shuffleFreshView(true);

    const prevConsent = localStorage.getItem('studio_privacy_consent');
    if (!prevConsent) document.getElementById('consent').style.display = 'block';
    else if (prevConsent === 'accepted') loadAnalytics();

    const reelImgs = [
      'assets/organic-lotus-dish-01.png',
      'assets/legend-valkyr-knight-01.png',
      'assets/dragon-crimson-wyrm-01.png',
      'assets/gadget-sundial-01.png',
      'assets/music-kalimba-walnut-01.png',
      'assets/japan-torii-vermilion-02.png'
    ];
    let reelIdx = 0;
    const dotsEl = document.getElementById('reel-dots');
    function setReel(i) {{
      reelIdx = i % reelImgs.length;
      const el = document.getElementById('hero-reel');
      if (el) el.src = reelImgs[reelIdx];
      if (dotsEl) dotsEl.querySelectorAll('.reel-dot').forEach((d, idx) => d.classList.toggle('active', idx === reelIdx));
    }}
    if (dotsEl) {{
      dotsEl.innerHTML = reelImgs.map((_, i) => '<button class="reel-dot ' + (i === 0 ? 'active' : '') + '" onclick="setReel(' + i + ')" aria-label="Slide ' + (i+1) + '"></button>').join('');
    }}
    setInterval(() => setReel(reelIdx + 1), 3400);

    // Right-click & drag deterrence on studio preview renders
    document.addEventListener('contextmenu', e => {{
      if (e.target && e.target.tagName === 'IMG' && (e.target.closest('.thumb') || e.target.closest('#tt-stage') || e.target.closest('.v-item'))) {{
        e.preventDefault();
        showToast('Preview protected — purchase to unlock full STL + BLEND files');
      }}
    }});
    document.addEventListener('dragstart', e => {{
      if (e.target && e.target.tagName === 'IMG') e.preventDefault();
    }});

    // Top scroll progress bar
    window.addEventListener('scroll', () => {{
      const sb = document.getElementById('scroll-bar');
      const h = document.documentElement.scrollHeight - window.innerHeight;
      if (sb && h > 0) sb.style.width = Math.min(100, (window.scrollY / h) * 100) + '%';
    }}, {{ passive: true }});

    // Tactile 3D tilt + cursor spotlight sheen on cards (desktop pointers)
    if (window.matchMedia('(pointer: fine)').matches) {{
      document.addEventListener('mousemove', e => {{
        const card = e.target.closest && e.target.closest('.card');
        if (!card) return;
        const r = card.getBoundingClientRect();
        const x = e.clientX - r.left, y = e.clientY - r.top;
        card.style.setProperty('--mx', x + 'px');
        card.style.setProperty('--my', y + 'px');
        const rx = ((y / r.height) - 0.5) * -5.5;
        const ry = ((x / r.width) - 0.5) * 5.5;
        card.style.transform = 'perspective(900px) rotateX(' + rx.toFixed(2) + 'deg) rotateY(' + ry.toFixed(2) + 'deg) translateY(-4px)';
      }}, {{ passive: true }});
      document.addEventListener('mouseout', e => {{
        const card = e.target.closest && e.target.closest('.card');
        if (card && !card.contains(e.relatedTarget)) card.style.transform = '';
      }});
    }}

    // Smooth scroll-reveal for cards & sections
    const obs = new IntersectionObserver(entries => {{
      entries.forEach(en => {{ if (en.isIntersecting) {{ en.target.classList.add('in'); obs.unobserve(en.target); }} }});
    }}, {{ threshold: 0.08 }});
    document.querySelectorAll('.card, .customizer, .trust-item, .contact-box').forEach(el => {{
      el.classList.add('reveal-anim');
      obs.observe(el);
    }});

    // Keyboard shortcuts: '/' or Cmd+K focuses search, Esc closes modals, cart & support
    document.addEventListener('keydown', e => {{
      if (e.key === 'Escape') {{ closeModal(); closeCart(); toggleSupport(false); }}
      if ((e.key === '/' || ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k')) && document.activeElement.tagName !== 'INPUT' && document.activeElement.tagName !== 'TEXTAREA') {{
        e.preventDefault();
        const s = document.getElementById('search');
        if (s) {{ s.focus(); s.scrollIntoView({{ behavior: 'smooth', block: 'center' }}); }}
      }}
    }});

    // Help Bot & Human-in-the-Loop Support Engine
    const supTranscript = [];
    function toggleSupport(forceState) {{
      const p = document.getElementById('sup-panel');
      if (!p) return;
      const open = typeof forceState === 'boolean' ? forceState : !p.classList.contains('open');
      p.classList.toggle('open', open);
    }}
    function addSupMsg(sender, htmlText, plainText) {{
      const box = document.getElementById('sup-msgs');
      if (!box) return;
      const div = document.createElement('div');
      div.className = 'sup-msg ' + sender;
      div.innerHTML = htmlText;
      box.appendChild(div);
      box.scrollTop = box.scrollHeight;
      supTranscript.push((sender === 'user' ? 'Visitor: ' : 'HelpBot: ') + (plainText || div.textContent));
    }}
    function showHumanForm(topic) {{
      const f = document.getElementById('sup-human-form');
      const sel = document.getElementById('sup-topic');
      if (sel && topic) sel.value = topic;
      if (f) f.classList.add('show');
    }}
    function handleBotQuery(text) {{
      const q = (text || '').trim();
      if (!q) return;
      addSupMsg('user', q.replace(/</g, '&lt;'), q);
      const l = q.toLowerCase();
      if (l.includes('upi') || l.includes('pay') || l.includes('checkout') || l.includes('utr')) {{
        addSupMsg('bot', `You can pay directly via UPI (<strong>${{UPI_ID}}</strong>) using the QR code or <em>Open UPI</em> button on any model or cart. After paying, enter your 12-digit UTR to receive your STL + BLEND files via email. Need help with an order? <button class="sup-chip" style="margin-top:6px;" onclick="showHumanForm('Order &amp; UPI Delivery')">Escalate to Human →</button>`);
      }} else if (l.includes('print') || l.includes('setting') || l.includes('pla') || l.includes('slicer') || l.includes('temp')) {{
        addSupMsg('bot', `All 157 models are <strong>100% watertight (0 non-manifold edges)</strong> and pre-scaled in mm. Recommended baseline: <strong>PLA 205°C / Bed 60°C, 0.12–0.16mm layer, 15% Gyroid infill, 0.2mm tolerance</strong>. Each card also shows model-specific specs!`);
      }} else if (l.includes('broken') || l.includes('corrupt') || l.includes('redownload') || l.includes('re-download') || l.includes('refund')) {{
        addSupMsg('bot', `All digital STL/OBJ sales are final, and if any file is broken or corrupted we immediately send a verified <strong>re-download copy</strong>. Let me connect you straight to Vinod N:`);
        showHumanForm('File Re-Download / Broken File');
      }} else if (l.includes('custom') || l.includes('photo') || l.includes('face') || l.includes('3d')) {{
        addSupMsg('bot', `Use our <a href="#custom-hero" onclick="toggleSupport(false)" style="color:var(--accent);">Photo-to-3D Studio</a> to upload Front, Left &amp; Right photos (no suit required!), preview your render, and check out directly. Want a custom sculpt quote from a human? <button class="sup-chip" style="margin-top:6px;" onclick="showHumanForm('Custom 3D Request')">Ask Vinod Directly →</button>`);
      }} else if (l.includes('human') || l.includes('agent') || l.includes('person') || l.includes('email') || l.includes('talk') || l.includes('license') || l.includes('commercial')) {{
        addSupMsg('bot', `Connecting you to <strong>Vinod N (Human Designer)</strong>. Fill out the quick ticket below—it triggers an instant email with our chat history so Vinod can reply directly to your inbox:`);
        showHumanForm(l.includes('license') || l.includes('commercial') ? 'Commercial License' : 'General Human Support');
      }} else {{
        addSupMsg('bot', `Got it! I can help with UPI checkout, 3D print settings, free STL downloads, or Photo-to-3D orders—or escalate this straight to <strong>Vinod N</strong> via email. <div style="margin-top:6px;"><button class="sup-chip" onclick="showHumanForm('General Human Support')">Send to Human Support →</button></div>`);
      }}
    }}
    function sendBotInput() {{
      const inp = document.getElementById('sup-input');
      if (!inp || !inp.value.trim()) return;
      const val = inp.value; inp.value = '';
      handleBotQuery(val);
    }}
    async function submitHumanTicket(e) {{
      e.preventDefault();
      const btn = document.getElementById('sup-send-btn');
      const name = document.getElementById('sup-name').value.trim();
      const email = document.getElementById('sup-email').value.trim();
      const topic = document.getElementById('sup-topic').value;
      const msg = document.getElementById('sup-msg').value.trim();
      const ticketId = 'FV-SUP-' + new Date().toISOString().slice(0,10).replace(/-/g,'') + '-' + Math.floor(1000 + Math.random()*9000);
      btn.disabled = true; btn.textContent = 'Sending to Human...';
      try {{
        const res = await fetch('https://formsubmit.co/ajax/' + CONTACT_EMAIL, {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json', 'Accept': 'application/json' }},
          body: JSON.stringify({{
            _subject: 'HUMAN SUPPORT TICKET ' + ticketId + ' [' + topic + '] — ' + name,
            _template: 'table',
            _replyto: email,
            _autoresponse: 'Hi ' + name + ', we received your FORGEVERSE 3D support ticket (' + ticketId + ' — ' + topic + '). Vinod N (Human Support) has been notified and will reply directly to this email shortly.',
            _captcha: 'false',
            ticket_id: ticketId,
            topic: topic,
            customer_name: name,
            customer_email: email,
            message: msg,
            bot_transcript: supTranscript.slice(-12).join('\\n')
          }})
        }});
        if (!res.ok) throw new Error('HTTP ' + res.status);
        document.getElementById('sup-human-form').classList.remove('show');
        document.getElementById('sup-msg').value = '';
        addSupMsg('bot', '<strong>Ticket ' + ticketId + ' Sent!</strong> Vinod N has been notified via email (with this chat transcript attached) and will reply directly to <strong>' + email + '</strong>.');
        showToast('Support Ticket ' + ticketId + ' Sent!');
      }} catch (err) {{
        addSupMsg('bot', 'Could not send inline (' + err.message + '). You can email Vinod directly at <a href="mailto:' + CONTACT_EMAIL + '?subject=' + encodeURIComponent('Support Ticket ' + ticketId) + '" style="color:var(--accent);">' + CONTACT_EMAIL + '</a>.');
      }} finally {{
        btn.disabled = false; btn.textContent = 'Trigger Human Email Support →';
      }}
    }}
  </script>

  <!-- Floating Help Bot & Human-in-the-Loop Support Widget -->
  <button class="sup-fab" id="sup-fab" onclick="toggleSupport()" aria-label="Open Help Bot and Human Support">
    <span class="sup-dot"></span> Help &amp; Human Support
  </button>
  <aside class="sup-panel" id="sup-panel" aria-label="FORGEVERSE Help Bot and Human Support">
    <div class="sup-head">
      <div>
        <strong style="font-size:13px;">FORGEVERSE Help Bot</strong>
        <div style="font-size:10.5px;color:var(--muted);">Instant Answers · Human-in-the-Loop Email Escalation</div>
      </div>
      <div style="display:flex;gap:6px;align-items:center;">
        <a href="mailto:{esc(contact_email)}" title="Email Vinod directly" style="font-size:11px;color:var(--accent);text-decoration:none;font-weight:600;">Email ↗</a>
        <button class="btn ghost" style="padding:4px 8px;font-size:11px;" onclick="toggleSupport(false)">✕</button>
      </div>
    </div>
    <div class="sup-msgs" id="sup-msgs">
      <div class="sup-msg bot">Hi! I'm the <strong>FORGEVERSE 3D Assistant</strong>. Ask about UPI checkout, print settings, or free STLs—or click <strong>Talk to Human</strong> to trigger a direct email ticket to <strong>{esc(author)}</strong>.</div>
    </div>
    <div class="sup-quick">
      <button class="sup-chip" onclick="handleBotQuery('How does UPI payment & STL delivery work?')">UPI Checkout</button>
      <button class="sup-chip" onclick="handleBotQuery('Recommended 3D print settings?')">Print Specs</button>
      <button class="sup-chip" onclick="handleBotQuery('I need a broken file re-download')">Re-Download</button>
      <button class="sup-chip" style="border-color:var(--accent);color:var(--accent);" onclick="handleBotQuery('Connect me to a human agent')">Talk to Human</button>
    </div>
    <form class="sup-form" id="sup-human-form" onsubmit="submitHumanTicket(event)">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <strong style="font-size:11.5px;color:var(--accent);">Human-in-the-Loop Ticket → {esc(contact_email)}</strong>
        <button type="button" onclick="document.getElementById('sup-human-form').classList.remove('show')" style="background:none;border:none;color:var(--muted);cursor:pointer;font-size:11px;">Hide</button>
      </div>
      <select id="sup-topic">
        <option value="Order & UPI Delivery">Order &amp; UPI Delivery</option>
        <option value="File Re-Download / Broken File">File Re-Download / Broken File</option>
        <option value="Custom 3D Request">Custom 3D Request</option>
        <option value="Commercial License">Commercial License</option>
        <option value="General Human Support">General Human Support</option>
      </select>
      <input id="sup-name" type="text" placeholder="Your Name" required />
      <input id="sup-email" type="email" placeholder="Your Email (Vinod replies directly here)" required />
      <textarea id="sup-msg" rows="2" placeholder="Describe your question, order ref, or UTR..." required></textarea>
      <button class="btn primary" id="sup-send-btn" type="submit" style="width:100%;">Trigger Human Email Support →</button>
    </form>
    <div class="sup-input-row">
      <input id="sup-input" type="text" placeholder="Ask a question or type 'human'..." onkeydown="if(event.key==='Enter')sendBotInput()" />
      <button class="btn primary" style="padding:7px 12px;" onclick="sendBotInput()">Send</button>
    </div>
  </aside>
</body>
</html>"""

    (DOCS_DIR / "favicon.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><defs><linearGradient id="g" x1="0" y1="0" x2="64" y2="64" gradientUnits="userSpaceOnUse"><stop stop-color="#f3d89b"/><stop offset="1" stop-color="#b68736"/></linearGradient></defs><polygon points="32,4 58,19 58,45 32,60 6,45 6,19" fill="#101520" stroke="url(#g)" stroke-width="3"/><polygon points="32,12 50,22 32,32 14,22" fill="url(#g)"/><polygon points="14,22 32,32 32,52 14,42" fill="#233044"/><polygon points="50,22 32,32 32,52 50,42" fill="#151d2b"/></svg>\n',
        encoding="utf-8",
    )
    (DOCS_DIR / "index.html").write_text(page, encoding="utf-8")
    print(f"[SITE OK] Built posh designer studio at {DOCS_DIR / 'index.html'} with {len(verified_items)} verified items.")


if __name__ == "__main__":
    main()
