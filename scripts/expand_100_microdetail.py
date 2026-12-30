"""Append 100 brand-new micro-detailed 3D-printable products across all categories to catalog/queue.json."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUEUE_PATH = ROOT / "catalog" / "queue.json"

NEW_100 = [
    # === 1. FULL-BODY SACRED DEITIES (20 models — 4-arm/2-arm mudras, 5 fingers, fingernails, toes & toenails) ===
    ("myth-ganesha-siddhi-01", "Shri Ganesha — Chaturbhuja Siddhi Vinayak Full-Body Statue", "fullbody_mythic", 5.99, 105, "#EA580C", "#F59E0B", "#271810", "#D98A54", ["IN", "GLOBAL"]),
    ("myth-ganesha-bronze-02", "Shri Ganesha — Antique Temple Bronze Full-Body Idol", "fullbody_mythic", 5.99, 105, "#92400E", "#FBBF24", "#1C1410", "#B47B49", ["IN", "GLOBAL"]),
    ("myth-ganesha-ivory-03", "Shri Ganesha — Ivory & Gold Mandir Collector Statue", "fullbody_mythic", 5.99, 105, "#DC2626", "#EAB308", "#1F1612", "#E5C6A8", ["IN", "US"]),
    ("myth-shiva-mahadev-04", "Lord Shiva — Mahadev Trishul Full-Body Sacred Statue", "fullbody_mythic", 6.49, 110, "#1E3A8A", "#F59E0B", "#0F172A", "#93C5FD", ["IN", "GLOBAL"]),
    ("myth-shiva-nataraja-05", "Lord Shiva — Cosmic Nataraja 4-Arm Full-Body Idol", "fullbody_mythic", 6.49, 110, "#B45309", "#FACC15", "#1C1917", "#C68B59", ["IN", "US", "GLOBAL"]),
    ("myth-shiva-adiyogi-06", "Lord Shiva — Rudra Himalayan Trident Full-Body Sculpture", "fullbody_mythic", 5.99, 108, "#334155", "#EAB308", "#0B0F17", "#94A3B8", ["IN", "GLOBAL"]),
    ("myth-durga-shakti-07", "Maa Durga — Mahishasuramardini 4-Arm Full-Body Statue", "fullbody_mythic", 6.49, 108, "#B91C1C", "#FACC15", "#271214", "#D99B66", ["IN", "GLOBAL"]),
    ("myth-lakshmi-padma-08", "Maa Lakshmi — Padmavati 4-Arm Prosperity Full-Body Idol", "fullbody_mythic", 5.99, 105, "#DB2777", "#F59E0B", "#26121A", "#E0A87A", ["IN", "GLOBAL"]),
    ("myth-saraswati-veena-09", "Maa Saraswati — Vidya Devi 4-Arm Full-Body Sculpture", "fullbody_mythic", 5.99, 105, "#E2E8F0", "#EAB308", "#1E293B", "#E2B28A", ["IN", "GLOBAL"]),
    ("myth-vishnu-narayana-10", "Lord Vishnu — Chaturbhuja Narayana Full-Body Statue", "fullbody_mythic", 6.49, 110, "#CA8A04", "#FACC15", "#172033", "#60A5FA", ["IN", "GLOBAL"]),
    ("myth-murugan-vel-11", "Lord Kartikeya — Murugan Sacred Vel Full-Body Statue", "fullbody_mythic", 5.99, 108, "#EA580C", "#FBBF24", "#1F1612", "#D49563", ["IN", "GLOBAL"]),
    ("myth-kali-bhairavi-12", "Maa Kali — Bhairavi 4-Arm Temple Guardian Statue", "fullbody_mythic", 6.49, 108, "#991B1B", "#F59E0B", "#0F0C12", "#475569", ["IN", "GLOBAL"]),
    ("myth-brahma-veda-13", "Lord Brahma — Chaturmukha Veda Creator Full-Body Statue", "fullbody_mythic", 5.99, 108, "#D97706", "#FACC15", "#231914", "#D49A6A", ["IN", "GLOBAL"]),
    ("myth-parashurama-14", "Bhagavan Parashurama — Sacred Warrior Full-Body Idol", "fullbody_mythic", 5.99, 108, "#C2410C", "#EAB308", "#241610", "#C68B59", ["IN", "GLOBAL"]),
    ("myth-dattatreya-15", "Shri Dattatreya — Gurudev Sacred Full-Body Sculpture", "fullbody_mythic", 5.99, 105, "#EA580C", "#F59E0B", "#261810", "#D19462", ["IN", "GLOBAL"]),
    ("myth-narada-muni-16", "Devarshi Narada — Celestial Sage Full-Body Figurine", "fullbody_mythic", 5.49, 102, "#F59E0B", "#FDE047", "#1E1B16", "#D8A072", ["IN", "GLOBAL"]),
    ("myth-agastya-rishi-17", "Maharishi Agastya — Siddha Sage Full-Body Statue", "fullbody_mythic", 5.49, 102, "#B45309", "#F59E0B", "#1F1814", "#C68B59", ["IN", "GLOBAL"]),
    ("myth-surya-deva-18", "Lord Surya — Radiant Sun Charioteer Full-Body Statue", "fullbody_mythic", 6.49, 108, "#DC2626", "#FACC15", "#261310", "#E09F5A", ["IN", "GLOBAL"]),
    ("myth-indra-vajra-19", "Lord Indra — Devaraja Celestial King Full-Body Statue", "fullbody_mythic", 5.99, 106, "#2563EB", "#FACC15", "#111827", "#D49A6A", ["IN", "GLOBAL"]),
    ("myth-kalki-avatar-20", "Shri Kalki — Future Radiant Guardian Full-Body Statue", "fullbody_mythic", 6.49, 110, "#E2E8F0", "#F59E0B", "#0F172A", "#D49A6A", ["IN", "US", "GLOBAL"]),

    # === 2. FULL-BODY ARMORED COLLECTOR WARRIORS (16 models — full legs, greaves, faces, 5-finger hands + fingernails) ===
    ("war-samurai-kuro-01", "Kurokage Ronin — Full-Body Samurai Katana Collector Statue", "fullbody_warrior", 5.99, 112, "#1E293B", "#EAB308", "#0B0F17", "#D4A373", ["JP", "US", "GLOBAL"]),
    ("war-samurai-crimson-02", "Akaoni Shogun — Crimson Full-Body Samurai Armor Statue", "fullbody_warrior", 5.99, 112, "#991B1B", "#F59E0B", "#1A0F12", "#D4A373", ["JP", "US", "GLOBAL"]),
    ("war-spartan-leon-03", "Spartan Hoplite — Bronze Crested Full-Body Warrior", "fullbody_warrior", 5.99, 112, "#B45309", "#FACC15", "#1C1410", "#C68B59", ["US", "GLOBAL"]),
    ("war-knight-paladin-04", "Silver Dawn Paladin — Full-Body Medieval Knight Statue", "fullbody_warrior", 5.99, 112, "#94A3B8", "#EAB308", "#1E293B", "#DEC2A6", ["US", "GLOBAL"]),
    ("war-viking-jarl-05", "Frostfjord Jarl — Full-Body Nordic Viking Chieftain", "fullbody_warrior", 5.99, 112, "#475569", "#D97706", "#111827", "#DEC2A6", ["US", "GLOBAL"]),
    ("war-valkyrie-gold-06", "Aurelia Valkyrie — Golden Winged Full-Body Warrior", "fullbody_warrior", 5.99, 110, "#CA8A04", "#FDE047", "#1F1910", "#E5C6A8", ["US", "GLOBAL"]),
    ("war-ninja-shadow-07", "Kage Shinobi — Full-Body Stealth Katana Collector", "fullbody_warrior", 5.49, 108, "#18181B", "#38BDF8", "#09090B", "#D4A373", ["JP", "GLOBAL"]),
    ("war-cyber-sentinel-08", "Valkyr-9 Cyber Knight — Neon Full-Body Blade Guardian", "fullbody_warrior", 5.99, 112, "#0E7490", "#22D3EE", "#08121A", "#D4A373", ["US", "JP", "GLOBAL"]),
    ("war-obsidian-king-09", "Obsidian Sovereign — Dark Plate Full-Body Monarch", "fullbody_warrior", 6.49, 115, "#1E1B4B", "#C084FC", "#090814", "#D4A373", ["US", "GLOBAL"]),
    ("war-emerald-warden-10", "Sylvan Warden — Emerald Leaf-Plate Full-Body Ranger", "fullbody_warrior", 5.49, 110, "#047857", "#FBBF24", "#081F17", "#D4A373", ["US", "GLOBAL"]),
    ("war-desert-nomad-11", "Sirocco Blade — Dune Gold Full-Body Warrior Statue", "fullbody_warrior", 5.49, 110, "#D97706", "#FDE68A", "#261810", "#C68B59", ["IN", "GLOBAL"]),
    ("war-alchemist-steam-12", "Brasswork Alchemist — Steampunk Full-Body Scholar", "fullbody_warrior", 5.99, 110, "#78350F", "#F59E0B", "#1A120D", "#DEC2A6", ["US", "GLOBAL"]),
    ("war-rajput-maharaja-13", "Mewar Suryavanshi — Royal Full-Body Heritage Warrior", "fullbody_warrior", 6.49, 112, "#EA580C", "#FACC15", "#24130E", "#C68B59", ["IN", "GLOBAL"]),
    ("war-maratha-mavala-14", "Sahyadri Mavala — Full-Body Maratha Sword Guardian", "fullbody_warrior", 6.49, 112, "#C2410C", "#F59E0B", "#211410", "#C68B59", ["IN", "GLOBAL"]),
    ("war-chola-admiral-15", "Chola Tiger Admiral — Full-Body Maritime Warrior", "fullbody_warrior", 5.99, 112, "#B45309", "#FACC15", "#1C1410", "#B87D4B", ["IN", "GLOBAL"]),
    ("war-astral-mage-16", "Celestia Archmage — Full-Body Starlight Staff Guardian", "fullbody_warrior", 5.99, 110, "#4338CA", "#38BDF8", "#0F1029", "#E5C6A8", ["US", "GLOBAL"]),

    # === 3. WORLD HERITAGE MICRO-ARCHITECTURAL DIORAMAS (14 models) ===
    ("dio-taj-marble-01", "Taj Mahal — Ivory Marble Micro-Architectural Diorama", "micro_diorama", 4.99, 92, "#F1EFEA", "#EAB308", "#1E293B", None, ["IN", "GLOBAL"]),
    ("dio-taj-gold-02", "Taj Mahal — Sunset Sandstone & Gold Collector Mini", "micro_diorama", 4.99, 92, "#E7C697", "#D97706", "#261B12", None, ["IN", "GLOBAL"]),
    ("dio-hampi-chariot-03", "Hampi Stone Pavilion — Heritage Carved Mini Shrine", "micro_diorama", 4.99, 90, "#C29B6C", "#B45309", "#241B14", None, ["IN", "GLOBAL"]),
    ("dio-brihadeeswara-04", "Thanjavur Brihadeeswara — Granite Temple Mini Diorama", "micro_diorama", 4.99, 95, "#A88B6A", "#F59E0B", "#1F1812", None, ["IN", "GLOBAL"]),
    ("dio-mysore-palace-05", "Mysore Royal Dome — Heritage Palace Desk Miniature", "micro_diorama", 4.99, 90, "#E5D3B3", "#CA8A04", "#211A14", None, ["IN", "GLOBAL"]),
    ("dio-kyoto-pagoda-06", "Kyoto Golden Pavilion — Micro-Detailed Zen Diorama", "micro_diorama", 4.99, 95, "#C13B2A", "#EAB308", "#181C24", None, ["JP", "GLOBAL"]),
    ("dio-angkor-spire-07", "Angkor Sanctuary — Carved Lotus Tower Mini Diorama", "micro_diorama", 4.99, 92, "#9A8B7A", "#D97706", "#1C1917", None, ["GLOBAL"]),
    ("dio-pantheon-rome-08", "Roman Pantheon — Fluted Dome & Colonnade Mini", "micro_diorama", 4.49, 88, "#D6CFC2", "#B45309", "#1E293B", None, ["US", "GLOBAL"]),
    ("dio-petra-treasury-09", "Rose Rock Sanctuary — Sandstone Archway Mini Diorama", "micro_diorama", 4.49, 90, "#C87D64", "#EAB308", "#261612", None, ["GLOBAL"]),
    ("dio-nordic-beacon-10", "Fjord Stone Lighthouse — Coastal Mini Architectural Diorama", "micro_diorama", 4.49, 94, "#E2E8F0", "#DC2626", "#0F172A", None, ["US", "GLOBAL"]),
    ("dio-obsidian-citadel-11", "Obsidian Observatory — Dark Fantasy Dome Diorama", "micro_diorama", 4.99, 94, "#1E293B", "#38BDF8", "#090D16", None, ["US", "GLOBAL"]),
    ("dio-emerald-shrine-12", "Jade Mountain Pavilion — Forest Temple Mini Diorama", "micro_diorama", 4.49, 90, "#047857", "#FBBF24", "#081C15", None, ["JP", "GLOBAL"]),
    ("dio-golden-stupa-13", "Sanchi & Bodh Stupa — Heritage Dome Meditation Mini", "micro_diorama", 4.49, 88, "#D4A373", "#F59E0B", "#211912", None, ["IN", "GLOBAL"]),
    ("dio-alpine-keep-14", "Winter Alpine Observatory — Snow-Capped Mini Diorama", "micro_diorama", 4.49, 92, "#CBD5E1", "#60A5FA", "#1E293B", None, ["US", "GLOBAL"]),

    # === 4. KINETIC PLANETARY GEARS & CLOCKWORK ART (14 models) ===
    ("mech-astrolabe-brass-01", "Celestial Brass Astrolabe — Precision Planetary Gear Art", "mechanical_art", 4.49, 95, "#334155", "#EAB308", "#0F172A", None, ["US", "GLOBAL"]),
    ("mech-astrolabe-copper-02", "Steampunk Copper Orrery — Clockwork Desk Sculpture", "mechanical_art", 4.49, 95, "#78350F", "#F59E0B", "#1A120D", None, ["US", "GLOBAL"]),
    ("mech-astrolabe-cyber-03", "CyberCore Planetary Spinner — Neon Cyan Gear Sculpture", "mechanical_art", 4.49, 92, "#0F172A", "#22D3EE", "#070B14", None, ["US", "JP", "GLOBAL"]),
    ("mech-astrolabe-emerald-04", "Chronos Jade Astrolabe — Emerald & Gold Gear Desk Art", "mechanical_art", 4.49, 92, "#065F46", "#FBBF24", "#051912", None, ["GLOBAL"]),
    ("mech-astrolabe-crimson-05", "ForgeGear Crimson Clockwork — Precision Gear Stand", "mechanical_art", 4.49, 92, "#881337", "#F43F5E", "#180A0F", None, ["US", "GLOBAL"]),
    ("mech-astrolabe-silver-06", "Titanium Horology Wheel — Minimalist Gear Sculpture", "mechanical_art", 4.49, 92, "#64748B", "#E2E8F0", "#0F172A", None, ["US", "GLOBAL"]),
    ("mech-konark-wheel-07", "Konark Sun-Chariot Wheel — Carved Heritage Gear Art", "mechanical_art", 4.99, 96, "#92400E", "#F59E0B", "#1F140D", None, ["IN", "GLOBAL"]),
    ("mech-dragon-cobalt-08", "AzureWyrm Articulated 12-Segment Mech-Dragon", "flexi_dragon", 5.49, 55, "#1D4ED8", "#38BDF8", "#0B1224", None, ["US", "GLOBAL"]),
    ("mech-dragon-gold-09", "SolarWyrm Articulated 12-Segment Golden Dragon", "flexi_dragon", 5.49, 55, "#CA8A04", "#FDE047", "#1F170B", None, ["IN", "JP", "GLOBAL"]),
    ("mech-dragon-violet-10", "NebulaWyrm Articulated 12-Segment Amethyst Dragon", "flexi_dragon", 5.49, 55, "#6D28D9", "#C084FC", "#140B24", None, ["US", "GLOBAL"]),
    ("mech-gyro-emerald-11", "ZenSpin Concentric Gyro Fidget Ring (Emerald Gold)", "gyro_fidget", 2.49, 28, "#059669", "#FACC15", "#061C14", None, ["GLOBAL"]),
    ("mech-gyro-crimson-12", "VortexSpin Concentric Gyro Fidget Ring (Crimson)", "gyro_fidget", 2.49, 28, "#DC2626", "#F59E0B", "#1F0C0C", None, ["US", "GLOBAL"]),
    ("mech-gyro-ivory-13", "PearlSpin Concentric Gyro Fidget Ring (Ivory Brass)", "gyro_fidget", 2.49, 28, "#E5E7EB", "#D97706", "#1E293B", None, ["GLOBAL"]),
    ("mech-gyro-indigo-14", "CosmosSpin Concentric Gyro Fidget Ring (Indigo)", "gyro_fidget", 2.49, 28, "#4338CA", "#38BDF8", "#0F1028", None, ["US", "GLOBAL"]),

    # === 5. MANDALA LATTICE SHADOW LAMPS, INCENSE TOWERS & ARTISAN VESSELS (18 models) ===
    ("artlamp-mandala-gold-01", "Royal Mandala Lattice LED Shadow Lamp (Amber Gold)", "artisan_lamp_vessel", 3.99, 108, "#D97706", "#FACC15", "#1C140D", None, ["IN", "GLOBAL"]),
    ("artlamp-mandala-jade-02", "Zen Jade Lattice LED Shadow Lamp & Incense Tower", "artisan_lamp_vessel", 3.99, 108, "#047857", "#34D399", "#081C15", None, ["JP", "GLOBAL"]),
    ("artlamp-mandala-ivory-03", "Nordic Ivory Lattice Shadow Lantern (Warm LED)", "artisan_lamp_vessel", 3.99, 108, "#E7E5E4", "#D6B26E", "#1C1917", None, ["US", "GLOBAL"]),
    ("artlamp-mandala-cobalt-04", "Moroccan Cobalt Lattice Shadow LED Lamp Shade", "artisan_lamp_vessel", 3.99, 108, "#1D4ED8", "#38BDF8", "#0B132B", None, ["US", "GLOBAL"]),
    ("artlamp-mandala-crimson-05", "Diwali Crimson Lotus Lattice Tea-Light Lantern", "artisan_lamp_vessel", 3.99, 108, "#B91C1C", "#F59E0B", "#1F0E0E", None, ["IN", "GLOBAL"]),
    ("artlamp-mandala-obsidian-06", "Obsidian Gold Architectural Lattice Shadow Lamp", "artisan_lamp_vessel", 3.99, 108, "#18181B", "#EAB308", "#09090B", None, ["US", "GLOBAL"]),
    ("artlamp-mandala-terracotta-07", "Terracotta Clay Lattice Backflow Incense Burner", "artisan_lamp_vessel", 3.99, 105, "#C2410C", "#FBBF24", "#24140D", None, ["IN", "GLOBAL"]),
    ("artlamp-mandala-violet-08", "Amethyst Nebula Lattice Gaming Desk LED Lamp", "artisan_lamp_vessel", 3.99, 108, "#6D28D9", "#C084FC", "#120B24", None, ["US", "GLOBAL"]),
    ("artlamp-mandala-rose-09", "Sakura Rose Lattice Bedside Ambient Shadow Lamp", "artisan_lamp_vessel", 3.99, 105, "#E11D48", "#FDE047", "#1F0B14", None, ["JP", "GLOBAL"]),
    ("artlamp-mandala-slate-10", "Minimalist Slate Lattice Diffuser Desk Lamp", "artisan_lamp_vessel", 3.99, 108, "#475569", "#94A3B8", "#0F172A", None, ["US", "GLOBAL"]),
    ("artvase-ripple-sage-11", "SageRipple Organic Sculptural Ribbed Bud Vase", "organic_vase", 3.49, 100, "#4D7C5F", "#D6B26E", "#122118", None, ["US", "GLOBAL"]),
    ("artvase-ripple-cobalt-12", "CobaltWave Organic Sculptural Desk Vase", "organic_vase", 3.49, 100, "#1E40AF", "#93C5FD", "#0B132B", None, ["US", "GLOBAL"]),
    ("artvase-ripple-ivory-13", "AlabasterWave Organic Minimalist Flower Vase", "organic_vase", 3.49, 100, "#F1EFEA", "#CA8A04", "#26231F", None, ["GLOBAL"]),
    ("artvase-ripple-amber-14", "AmberDune Organic Sculptural Terracotta Vase", "organic_vase", 3.49, 100, "#B45309", "#F59E0B", "#24150D", None, ["IN", "GLOBAL"]),
    ("artlotus-rose-15", "RoseQuartz Organic Lotus Ring & Jewelry Dish", "organic_lotus", 2.99, 48, "#DB2777", "#FDE68A", "#24101A", None, ["US", "GLOBAL"]),
    ("artlotus-cobalt-16", "SapphireLotus Organic Tea-Light & Key Dish", "organic_lotus", 2.99, 48, "#2563EB", "#FACC15", "#0E172A", None, ["GLOBAL"]),
    ("artlotus-terracotta-17", "TerracottaLotus Organic Pooja & Ring Tray", "organic_lotus", 2.99, 48, "#C2410C", "#F59E0B", "#24130C", None, ["IN", "GLOBAL"]),
    ("artlotus-obsidian-18", "ObsidianLotus Matte Black & Gold Desk Dish", "organic_lotus", 2.99, 48, "#18181B", "#EAB308", "#09090B", None, ["US", "GLOBAL"]),

    # === 6. PRO DESK STANDS, TECH VALETS & MICRO-INSTRUMENTS (18 models) ===
    ("deskpro-headphone-cyber-01", "AeroArch Sculpted Headphone & Phone Valet (Cyber Cyan)", "desk_organizer_pro", 3.99, 118, "#0F172A", "#22D3EE", "#070B14", None, ["US", "GLOBAL"]),
    ("deskpro-headphone-gold-02", "Obsidian Gold Studio Headphone & Watch Stand", "desk_organizer_pro", 3.99, 118, "#18181B", "#EAB308", "#09090B", None, ["US", "GLOBAL"]),
    ("deskpro-headphone-emerald-03", "Emerald Studio Headphone Arch & Desk Dock", "desk_organizer_pro", 3.99, 118, "#064E3B", "#34D399", "#041C14", None, ["GLOBAL"]),
    ("deskpro-gamepad-crimson-04", "ApexThrone Gaming Controller & Headset Dock (Crimson)", "desk_organizer_pro", 3.99, 115, "#1F1218", "#F43F5E", "#12080D", None, ["US", "GLOBAL"]),
    ("deskpro-gamepad-cobalt-05", "ProDock Dual-Rim Gamepad & Phone Stand (Cobalt)", "desk_organizer_pro", 3.99, 115, "#1E3A8A", "#60A5FA", "#0B1226", None, ["US", "GLOBAL"]),
    ("deskpro-valet-ivory-06", "Nordic Ivory Watch, Ring & Phone Charging Valet", "desk_organizer_pro", 3.99, 112, "#E7E5E4", "#CA8A04", "#1C1917", None, ["US", "GLOBAL"]),
    ("deskpro-valet-walnut-07", "Espresso Brass Executive Desk Valet & Phone Stand", "desk_organizer_pro", 3.99, 112, "#451A03", "#F59E0B", "#1C0E06", None, ["IN", "US", "GLOBAL"]),
    ("deskpro-valet-slate-08", "TitanSlate Minimalist Studio Tech Valet Stand", "desk_organizer_pro", 3.99, 112, "#334155", "#94A3B8", "#0F172A", None, ["GLOBAL"]),
    ("deskpro-pot-cobalt-09", "Sapphire HexaBloom Self-Watering Modular Desk Pot", "hex_pot", 3.49, 88, "#1D4ED8", "#38BDF8", "#0B132B", None, ["US", "GLOBAL"]),
    ("deskpro-pot-crimson-10", "Ruby HexaBloom Self-Watering Modular Planter", "hex_pot", 3.49, 88, "#B91C1C", "#FACC15", "#1F0D0D", None, ["GLOBAL"]),
    ("deskpro-spiral-gold-11", "Gilded HelixTwist Ribbed Desk Pen & Plant Pot", "spiral_pot", 2.99, 88, "#18181B", "#EAB308", "#09090B", None, ["US", "GLOBAL"]),
    ("deskpro-spiral-cobalt-12", "Ocean HelixTwist Ribbed Desk Pen Organizer", "spiral_pot", 2.99, 88, "#0284C7", "#7DD3FC", "#081C2E", None, ["GLOBAL"]),
    ("deskpro-hook-gold-13", "Royal Brass ApexMount Heavy-Duty Wall & Headphone Hook", "wall_hook", 2.49, 76, "#78350F", "#F59E0B", "#1C1108", None, ["IN", "US", "GLOBAL"]),
    ("deskpro-hook-cyan-14", "CyberCyan ApexMount Gaming Desk Headset Hook", "wall_hook", 2.49, 76, "#0F172A", "#22D3EE", "#070B14", None, ["US", "GLOBAL"]),
    ("deskpro-sundial-brass-15", "RoyalBrass Ultra-Thin Pocket Sundial (Fast Print)", "sundial_slim", 2.49, 52, "#92400E", "#FACC15", "#1F140A", None, ["IN", "GLOBAL"]),
    ("deskpro-sundial-arctic-16", "ArcticWhite Ultra-Thin Minimalist Desk Sundial", "sundial_slim", 2.49, 52, "#E2E8F0", "#38BDF8", "#0F172A", None, ["US", "GLOBAL"]),
    ("deskpro-flute-crimson-17", "CrimsonGold 5-Tube Pocket Pentatonic Pan Flute", "pan_flute", 3.49, 86, "#991B1B", "#FACC15", "#1F0D0D", None, ["IN", "GLOBAL"]),
    ("deskpro-kalimba-emerald-18", "EmeraldBrass 7-Key Mini Acoustic Kalimba Body", "kalimba_body", 3.99, 92, "#065F46", "#F59E0B", "#051A13", None, ["GLOBAL"]),
]

def main():
    q = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    existing = {x["id"] for x in q}
    added = 0
    for slug, name, arch, price, h_mm, p_hex, a_hex, d_hex, s_hex, regs in NEW_100:
        if slug in existing:
            continue
        item = {
            "id": slug,
            "name": name,
            "archetype": arch,
            "price_usd": price,
            "height_mm": h_mm,
            "primary_hex": p_hex,
            "accent_hex": a_hex,
            "dark_hex": d_hex,
            "regions": regs,
            "tags": [arch.replace("_", "-"), "watertight", "micro-detail", "3d-printable", "stl", "blender"],
            "status": "pending",
        }
        if s_hex:
            item["skin_hex"] = s_hex
        q.append(item)
        existing.add(slug)
        added += 1
    QUEUE_PATH.write_text(json.dumps(q, indent=2), encoding="utf-8")
    print(f"[QUEUE OK] Added {added} new micro-detailed products -> Total catalog: {len(q)}")

if __name__ == "__main__":
    main()
