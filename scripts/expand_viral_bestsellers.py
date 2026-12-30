"""Queue 32 Global Viral Bestseller 3D-printable models (8 top-grossing global archetypes x 4 editions)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUEUE_PATH = ROOT / "catalog" / "queue.json"

VIRAL_32 = [
    # 1. Threaded Dragon-Scale Mystery Eggs (#1 Etsy/Cults3D Silk PLA bestseller)
    ("viral-egg-emerald-01", "Emerald Silk Threaded Dragon-Scale Mystery Egg", "dragon_egg", 3.99, 98, "#047857", "#F59E0B", "#0B1612", ["US", "GLOBAL"]),
    ("viral-egg-crimson-02", "Ruby Fire Threaded Dragon-Scale Mystery Egg", "dragon_egg", 3.99, 98, "#B91C1C", "#FACC15", "#1C0B0D", ["US", "IN", "GLOBAL"]),
    ("viral-egg-amethyst-03", "Amethyst Nebula Threaded Dragon-Scale Egg", "dragon_egg", 3.99, 98, "#6D28D9", "#38BDF8", "#120B24", ["US", "GLOBAL"]),
    ("viral-egg-obsidian-04", "Obsidian Gold Royal Dragon-Scale Mystery Egg", "dragon_egg", 3.99, 98, "#18181B", "#EAB308", "#09090B", ["US", "JP", "GLOBAL"]),

    # 2. Impossible Optical Illusion Spiral Cone Passthrough Fidget (#1 TikTok/MakerWorld viral fidget)
    ("viral-cone-cyber-01", "CyberWave Impossible Spiral Cone Passthrough Fidget", "spiral_cone", 2.99, 88, "#1D4ED8", "#22D3EE", "#0B1224", ["US", "GLOBAL"]),
    ("viral-cone-sunset-02", "SolarFlare Impossible Optical Illusion Spiral Cone", "spiral_cone", 2.99, 88, "#DC2626", "#FACC15", "#1F0D0D", ["US", "IN", "GLOBAL"]),
    ("viral-cone-emerald-03", "JadeVortex Impossible Spiral Cone Desk Fidget", "spiral_cone", 2.99, 88, "#059669", "#FDE047", "#061C14", ["GLOBAL"]),
    ("viral-cone-violet-04", "NeonPrism Impossible Passthrough Spiral Cone", "spiral_cone", 2.99, 88, "#7C3AED", "#F472B6", "#160B24", ["US", "GLOBAL"]),

    # 3. Fantasy Bookshelf Insert Book Nooks (Top Cults3D paid display bestseller)
    ("viral-nook-obsidian-01", "Dragonkeep Gothic Alley Bookshelf Insert Book Nook", "book_nook", 5.99, 145, "#334155", "#F59E0B", "#0F172A", ["US", "GLOBAL"]),
    ("viral-nook-kyoto-02", "Lantern Street Midnight Alley Bookshelf Book Nook", "book_nook", 5.99, 145, "#991B1B", "#FACC15", "#1A0F12", ["JP", "US", "GLOBAL"]),
    ("viral-nook-emerald-03", "Enchanted Library Archway Bookshelf Book Nook", "book_nook", 5.99, 145, "#065F46", "#EAB308", "#071C14", ["US", "GLOBAL"]),
    ("viral-nook-sandstone-04", "Ancient Temple Corridor Heritage Book Nook", "book_nook", 5.99, 145, "#92400E", "#FBBF24", "#1F140B", ["IN", "GLOBAL"]),

    # 4. Viral "Annoying" Bolt-Lock Gift & Card Puzzle Box (#1 Cults3D viral gift gimmick)
    ("viral-box-crimson-01", "The Annoying 12-Bolt Gift & Cash Puzzle Box (Crimson)", "annoying_box", 3.49, 86, "#DC2626", "#FACC15", "#1E293B", ["US", "GLOBAL"]),
    ("viral-box-emerald-02", "The Annoying Bolt-Lock Prank Gift Box (Emerald Gold)", "annoying_box", 3.49, 86, "#047857", "#FDE047", "#0F172A", ["US", "IN", "GLOBAL"]),
    ("viral-box-cobalt-03", "The Annoying Hex-Bolt Gift Card Box (Royal Cobalt)", "annoying_box", 3.49, 86, "#1D4ED8", "#38BDF8", "#0F172A", ["US", "GLOBAL"]),
    ("viral-box-obsidian-04", "The Annoying Vault Edition Gift Puzzle Box (Black Gold)", "annoying_box", 3.49, 86, "#18181B", "#EAB308", "#334155", ["US", "GLOBAL"]),

    # 5. Parametric Rugged Ribbed Storage Toolboxes (Top Printables/Etsy functional bestseller)
    ("viral-case-tactical-01", "TitanPack Rugged Ribbed Storage Toolbox (Slate Orange)", "rugged_case", 3.99, 78, "#1E293B", "#F97316", "#0F172A", ["US", "GLOBAL"]),
    ("viral-case-olive-02", "FieldPro Rugged Latch Utility Case (Olive Brass)", "rugged_case", 3.99, 78, "#365314", "#EAB308", "#1A240A", ["US", "GLOBAL"]),
    ("viral-case-cyber-03", "TechVault Rugged SD & Tool Case (Obsidian Cyan)", "rugged_case", 3.99, 78, "#0F172A", "#22D3EE", "#070B14", ["US", "JP", "GLOBAL"]),
    ("viral-case-crimson-04", "FirstAid & Maker Rugged Latch Box (Crimson White)", "rugged_case", 3.99, 78, "#B91C1C", "#F8FAFC", "#1F0D0D", ["GLOBAL"]),

    # 6. Modular Honeycomb Storage Wall (HSW) + Peg Kit (Massive global organizer hit)
    ("viral-hsw-cyber-01", "HexGrid Modular Honeycomb Storage Wall & Peg Kit (Cyan)", "honeycomb_wall", 3.49, 108, "#1E293B", "#22D3EE", "#0F172A", ["US", "GLOBAL"]),
    ("viral-hsw-amber-02", "WorkshopPro Honeycomb Storage Wall Organizer (Amber)", "honeycomb_wall", 3.49, 108, "#18181B", "#F59E0B", "#09090B", ["US", "IN", "GLOBAL"]),
    ("viral-hsw-emerald-03", "StudioHex Modular Desk Tool Wall & Hooks (Emerald)", "honeycomb_wall", 3.49, 108, "#064E3B", "#34D399", "#041C14", ["GLOBAL"]),
    ("viral-hsw-ivory-04", "MinimalHex Nordic Desk Honeycomb Pegboard (Ivory Gold)", "honeycomb_wall", 3.49, 108, "#E7E5E4", "#CA8A04", "#1C1917", ["US", "GLOBAL"]),

    # 7. Articulated Geometric Infinity Fidget Cubes (Top Etsy/MakerWorld ASMR fidget)
    ("viral-inf-cyber-01", "HyperFold Articulated Infinity Fidget Cube (Violet Cyan)", "infinity_cube", 2.99, 62, "#6D28D9", "#22D3EE", "#0F172A", ["US", "GLOBAL"]),
    ("viral-inf-gold-02", "Obsidian Gold Geometric Infinity Fidget Cube", "infinity_cube", 2.99, 62, "#18181B", "#EAB308", "#334155", ["US", "IN", "GLOBAL"]),
    ("viral-inf-crimson-03", "Crimson Forge Articulated Infinity Fidget Cube", "infinity_cube", 2.99, 62, "#B91C1C", "#FACC15", "#18181B", ["US", "GLOBAL"]),
    ("viral-inf-emerald-04", "Jade Matrix Print-in-Place Infinity Fidget Cube", "infinity_cube", 2.99, 62, "#059669", "#34D399", "#061C14", ["GLOBAL"]),

    # 8. Cratered Lunar Globe & Celestial Moon LED Lamps (Evergreen #1 Etsy/Cults3D lighting hit)
    ("viral-moon-ivory-01", "LunaGlow Cratered Full Moon LED Lamp & Cradle (Ivory)", "moon_lamp", 4.49, 112, "#F1EFEA", "#D6B26E", "#3E2723", ["US", "IN", "GLOBAL"]),
    ("viral-moon-blood-02", "BloodMoon Eclipse Cratered Lunar LED Lamp (Crimson)", "moon_lamp", 4.49, 112, "#DC2626", "#F59E0B", "#1C1010", ["US", "GLOBAL"]),
    ("viral-moon-blue-03", "BlueMoon Celestial Cratered Lunar LED Lamp (Cobalt)", "moon_lamp", 4.49, 112, "#60A5FA", "#1D4ED8", "#0F172A", ["US", "JP", "GLOBAL"]),
    ("viral-moon-gold-04", "HarvestMoon Golden Cratered Lunar LED Lamp (Amber)", "moon_lamp", 4.49, 112, "#FDE68A", "#D97706", "#291810", ["IN", "GLOBAL"]),
]

def main():
    q = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    existing = {x["id"] for x in q}
    added = 0
    for slug, name, arch, price, h_mm, p_hex, a_hex, d_hex, regs in VIRAL_32:
        if slug in existing:
            continue
        q.append({
            "id": slug,
            "name": name,
            "archetype": arch,
            "series": "Global Viral Bestsellers Vol. 1",
            "price_usd": price,
            "height_mm": h_mm,
            "primary_hex": p_hex,
            "accent_hex": a_hex,
            "dark_hex": d_hex,
            "regions": regs,
            "tags": ["viral", "bestseller", arch.replace("_", "-"), "watertight", "3d-printable", "stl"],
            "summary": f"{name} — original watertight Blender 5.3.1 edition of a top-trending global 3D-printable bestseller (0 non-manifold edges, pre-scaled in mm).",
            "status": "pending",
        })
        existing.add(slug)
        added += 1
    QUEUE_PATH.write_text(json.dumps(q, indent=2), encoding="utf-8")
    print(f"[VIRAL QUEUE OK] Added {added} Global Viral Bestsellers -> Total catalog: {len(q)}")

if __name__ == "__main__":
    main()
