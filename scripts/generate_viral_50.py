#!/usr/bin/env python3
"""Queue 50 diverse viral 3D-printable models across proven watertight Blender archetypes."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUEUE_PATH = ROOT / "catalog" / "queue.json"

SPECS_50 = [
    # 10 Self-Watering & Spiral Desk Pots
    ("pot-hex-emerald-02", "Emerald HexaBloom Self-Watering Planter", "hex_pot", 92, 3.99, "#2D6A4F", "#D4A373", "#1B262C"),
    ("pot-hex-terracotta-03", "Terracotta HexaBloom Desk Pot", "hex_pot", 88, 3.99, "#B55D3C", "#E9C46A", "#2B2D42"),
    ("pot-hex-obsidian-04", "Obsidian Gold Hex Desk Planter", "hex_pot", 95, 4.49, "#222831", "#E6A13C", "#16191F"),
    ("pot-hex-arctic-05", "Arctic White Hex Succulent Pot", "hex_pot", 85, 3.49, "#E5E9F0", "#5E81AC", "#2E3440"),
    ("pot-spiral-coral-02", "Coral HelixTwist Pen & Plant Pot", "spiral_pot", 105, 3.49, "#E07A5F", "#F2CC8F", "#2B2D42"),
    ("pot-spiral-sage-03", "Sage Zen HelixTwist Desk Pot", "spiral_pot", 98, 3.49, "#52796F", "#CAD2C5", "#2F3E46"),
    ("pot-spiral-cobalt-04", "Cobalt HelixTwist Ribbed Cup", "spiral_pot", 102, 3.49, "#2B4C7E", "#E6A13C", "#1C2331"),
    ("pot-spiral-charcoal-05", "Charcoal Brass HelixTwist Planter", "spiral_pot", 110, 3.99, "#2F3542", "#DDA15E", "#1E222B"),
    ("planter-fluted-sand-02", "Sandstone Fluted Desk Planter", "home_planter", 84, 2.99, "#D5C3AA", "#8C5E3C", "#2E2A27"),
    ("planter-fluted-slate-03", "Slate Minimal Fluted Succulent Pot", "home_planter", 86, 2.99, "#4A5568", "#ECC94B", "#1A202C"),
    # 10 Sundials, Shadow Lamps & LED Bulb Holders
    ("sundial-brass-garden-02", "Meridian Brass-Style Garden Sundial", "functional_physics", 120, 5.49, "#2C3E50", "#F1C40F", "#1A252F"),
    ("sundial-celestial-03", "Celestial Horizon Desk Sundial", "functional_physics", 110, 4.99, "#1F3A5F", "#E8B931", "#141B24"),
    ("sundial-zen-stone-04", "Zen Slate Equatorial Sundial", "functional_physics", 115, 4.99, "#3E4C59", "#D9A441", "#1F2933"),
    ("sundial-mini-window-05", "Pocket Windowsill Solar Clock", "functional_physics", 85, 3.99, "#354F52", "#E9C46A", "#1B262C"),
    ("lamp-shadow-forest-02", "Nordic Lantern Shadow LED Shade", "shadow_lamp", 145, 4.49, "#1B263B", "#F4A261", "#0D1B2A"),
    ("lamp-shadow-copper-03", "Copper Fretwork Tea-Light Lantern", "shadow_lamp", 138, 4.49, "#3D2C2E", "#E09F3E", "#1D1A1C"),
    ("lamp-bulb-edison-02", "Edison Cage Architectural Bulb Stand", "shadow_lamp", 140, 4.49, "#22272E", "#E6A13C", "#161B22"),
    ("lamp-bulb-zen-03", "Zen Lattice Cool-LED Bulb Holder", "shadow_lamp", 132, 3.99, "#2F3E46", "#DDA15E", "#1B2428"),
    ("shadow-caddy-eclipse-02", "Lunar Eclipse Shadow Pen Caddy", "shadow_caddy", 96, 4.49, "#1E293B", "#F59E0B", "#0F172A"),
    ("shadow-caddy-bronze-03", "Bronze Sunburst Shadow Desk Caddy", "shadow_caddy", 98, 4.49, "#3B2F2F", "#D99B26", "#1F1A1A"),
    # 10 Heavy-Duty Wall Hooks & Functional Desk Gadgets
    ("hook-apex-matte-02", "Matte Black Heavy-Duty Coat Hook", "wall_hook", 98, 1.99, "#20252C", "#E6A13C", "#121519"),
    ("hook-apex-forest-03", "Forest Brass Entryway Key Hook", "wall_hook", 92, 1.99, "#2F5249", "#DDA15E", "#1A2B26"),
    ("hook-apex-nordic-04", "Nordic Slate Backpack Wall Hook", "wall_hook", 105, 2.49, "#475569", "#F59E0B", "#1E293B"),
    ("hook-apex-headphone-05", "Desk Edge Headphone & Cable Hook", "wall_hook", 96, 2.49, "#2B3A4A", "#E05A47", "#161E27"),
    ("stand-ergo-pro-02", "ErgoPro Vertical Charging Phone Stand", "functional_gadget", 90, 2.49, "#1F2937", "#38BDF8", "#111827"),
    ("stand-ergo-tablet-03", "ErgoWide Tablet & iPad Desk Stand", "functional_gadget", 105, 2.99, "#2E3440", "#E6A13C", "#1A1E26"),
    ("stand-ergo-minimal-04", "Minimal Slate Bedside Phone Dock", "functional_gadget", 82, 1.99, "#334155", "#F97316", "#0F172A"),
    ("clip-desk-4slot-02", "Stealth 4-Slot USB-C Cable Comb", "functional_gadget", 20, 1.99, "#1E222B", "#38BDF8", "#111318"),
    ("clip-desk-studio-03", "Studio Orange 4-Channel Cord Clip", "functional_gadget", 22, 1.99, "#2B2D42", "#EF6C35", "#1A1B26"),
    ("clip-desk-pro-04", "Pro Desk 4-Slot Braided Cable Anchor", "functional_gadget", 24, 1.99, "#2D3748", "#48BB78", "#1A202C"),
    # 12 Collectible Chibi Characters & Original Heroes
    ("bot-titan-05", "Titan-05 Heavy Mech Guardian", "sentinel", 98, 4.49, "#3A4F66", "#E05A47", "#1E232A"),
    ("bot-cyber-06", "Cyber-06 Neon Recon Droid", "scout", 92, 4.49, "#1D3557", "#00B4D8", "#141B24"),
    ("bot-shogun-07", "Kuro-07 Mecha Shogun Chibi", "paladin", 102, 5.49, "#7F1D1D", "#EAB308", "#1C1917"),
    ("bot-lunar-08", "Luna-08 Deep Space Explorer", "cosmonaut", 90, 4.49, "#CBD5E1", "#2563EB", "#1E293B"),
    ("bot-emerald-09", "Jade-09 Forest Sentinel Bot", "sentinel", 94, 4.49, "#2D6A4F", "#F4A261", "#1B262C"),
    ("bot-valkyrie-10", "Nova-10 Sky Wing Guardian", "paladin", 96, 4.99, "#4338CA", "#FBBF24", "#1E1B4B"),
    ("hero-aegis-02", "Ironcrest — Original Shield Defender", "superhero_original", 102, 5.49, "#1E3A8A", "#DC2626", "#172554"),
    ("hero-solar-03", "Solaris — Original Golden Shield Hero", "superhero_original", 104, 5.49, "#92400E", "#FBBF24", "#292524"),
    ("hero-shadow-04", "Nightwatch — Original Stealth Hero", "superhero_original", 100, 5.49, "#1F2937", "#10B981", "#111827"),
    ("hero-crimson-05", "Crimson Vanguard — Armored Hero", "superhero_original", 102, 5.49, "#991B1B", "#F59E0B", "#1F242D"),
    ("bot-steampunk-11", "Brasswork-11 Clockwork Automaton", "paladin", 95, 4.99, "#6B4226", "#D4A373", "#2B1E16"),
    ("bot-arctic-12", "Frost-12 Polar Research Droid", "cosmonaut", 92, 4.49, "#E2E8F0", "#0EA5E9", "#1E293B"),
    # 8 Trophies & Seasonal Desk Collectibles
    ("trophy-star-gold-02", "Champion Star Faceted Desk Trophy", "seasonal_newyear", 95, 3.49, "#1E293B", "#F59E0B", "#0F172A"),
    ("trophy-creator-03", "Creator Milestone Geometric Award", "seasonal_newyear", 100, 3.99, "#312E81", "#FBBF24", "#1E1B4B"),
    ("trophy-gamer-04", "MVP Esports Geometric Desk Trophy", "seasonal_newyear", 96, 3.49, "#064E3B", "#34D399", "#022C22"),
    ("trophy-cricket-cup-05", "Cricket Fan Star Championship Plinth", "seasonal_newyear", 102, 3.99, "#1D4ED8", "#FACC15", "#172554"),
    ("trophy-diwali-star-06", "Festive Gold Star Tabletop Centerpiece", "seasonal_newyear", 92, 3.49, "#7C2D12", "#F59E0B", "#29150E"),
    ("trophy-2027-obsidian-07", "2027 Obsidian & Gold Desk Emblem", "seasonal_newyear", 94, 3.49, "#18181B", "#EAB308", "#09090B"),
    ("trophy-office-star-08", "Best Teammate Minimal Desk Award", "seasonal_newyear", 88, 2.99, "#334155", "#38BDF8", "#0F172A"),
    ("trophy-sakura-star-09", "Sakura Gold Geometric Desk Crest", "seasonal_newyear", 90, 3.49, "#831843", "#FDE047", "#27101C"),
]

VISOR_CYCLE = ["cyclops", "goggles", "slit", "dome"]
CREST_CYCLE = ["twin_antenna", "fin", "crown", "dish"]
BASE_CYCLE = ["hex_pedestal", "round_pedestal", "oct_pedestal"]


def main():
    items = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    existing = {it["id"] for it in items}
    added = 0
    for idx, (slug, name, arch, height_mm, price_usd, p_hex, a_hex, d_hex) in enumerate(SPECS_50):
        if slug in existing:
            continue
        items.append(
            {
                "id": slug,
                "name": name,
                "archetype": arch,
                "series": "Viral 3D Studio Vol. 2",
                "regions": ["GLOBAL", "US", "IN", "JP"],
                "height_mm": float(height_mm),
                "benchmark_price_usd": round(price_usd + 0.50, 2),
                "price_usd": float(price_usd),
                "primary_hex": p_hex,
                "accent_hex": a_hex,
                "dark_hex": d_hex,
                "visor_style": VISOR_CYCLE[idx % len(VISOR_CYCLE)],
                "crest_style": CREST_CYCLE[idx % len(CREST_CYCLE)],
                "base_style": BASE_CYCLE[idx % len(BASE_CYCLE)],
                "seed": 500 + idx,
                "tags": ["3dprintable", arch, "stl", "blender", "deskdecor", "functional", "gift", "viral"],
                "summary": f"{name} — watertight 3D-printable STL + editable BLEND source pre-scaled to {height_mm} mm with studio renders and ASSEMBLY_GUIDE.md.",
                "status": "pending",
            }
        )
        added += 1

    QUEUE_PATH.write_text(json.dumps(items, indent=2) + "\n", encoding="utf-8")
    print(f"Queued {added} new viral models (total catalog: {len(items)}).")


if __name__ == "__main__":
    main()
