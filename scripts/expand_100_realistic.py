#!/usr/bin/env python3
"""Expand catalog/queue.json with 100 brand-new high-detail models (589 -> 689 total).

Includes:
  - 20 New Indian Epic & Divine Realistic-Face Figures (epic_archer: 6, epic_mace: 5, epic_divine: 9)
  - 16 New Global Legend Warriors & Cricket Batters (fullbody_warrior: 12, cricket_collectible: 4)
  - 16 New Mecha & Sculpted Busts (mecha_bust: 8, geometric_bust: 8)
  - 12 New Sculptural Bonsai (botanical_bonsai: 12)
  - 12 New Temple Torana Lamps & Heritage Diyas (temple_torana_lamp: 6, heritage_diya: 6)
  - 12 New Crystal Clusters, Artisan Bookends & Kinetic Windmills (crystal_cluster: 4, artisan_bookend: 4, kinetic_windmill: 4)
  - 12 New Mini Spacecraft, Flexi Dragons & Micro Dioramas (mini_spacecraft: 4, flexi_dragon: 4, micro_diorama: 4)

Idempotent: skips any slug already present in catalog/queue.json.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUEUE_PATH = ROOT / "catalog" / "queue.json"

# (id, name, archetype, series, price_usd, height_mm, primary_hex, accent_hex, dark_hex, regions, tags, summary)
NEW_100 = [
    # =========================================================================
    # 1. INDIAN EPIC & DIVINE REALISTIC-FACE FIGURES — 20 models
    # =========================================================================
    ("epic-lava-prince-19", "Prince Lava Royal Archer Sculpture", "epic_archer", "Ramayana Collector Series", 5.99, 98, "#C2410C", "#F59E0B", "#261812", ["IN", "US", "GLOBAL"], ["ramayana", "lava", "archer", "realistic-face", "hindu", "stl"], "Realistic sculpted portrait of Prince Lava with Kodanda bow, lotus plinth, conical Mukuta, and radiant Prabhavali arch."),
    ("epic-kusha-prince-20", "Prince Kusha Royal Archer Sculpture", "epic_archer", "Ramayana Collector Series", 5.99, 98, "#B91C1C", "#FACC15", "#241714", ["IN", "US", "GLOBAL"], ["ramayana", "kusha", "archer", "realistic-face", "hindu", "stl"], "Detailed full-body sculpture of Prince Kusha featuring sculpted eyes, lips, nose bridge, quiver, and gold zari pleated dhoti."),
    ("epic-ashwatthama-18", "Ashwatthama Warrior Archer Collector Edition", "epic_archer", "Mahabharata Legends", 5.99, 102, "#7C2D12", "#EAB308", "#1C1917", ["IN", "US", "GLOBAL"], ["mahabharata", "archer", "warrior", "realistic-face", "stl"], "Full-body Mahabharata archer statue with realistic sculpted facial planes, Vanamala garland, and carved lotus pedestal."),
    ("epic-satyaki-19", "Satyaki Vrishni Archer Figurine", "epic_archer", "Mahabharata Legends", 5.99, 100, "#1E40AF", "#FBBF24", "#172033", ["IN", "US", "GLOBAL"], ["mahabharata", "satyaki", "archer", "realistic-face", "stl"], "Noble Vrishni archer statue sculpted with multi-tier Kirita Mukuta, recurve bow, and watertight FDM-ready geometry."),
    ("epic-pradyumna-20", "Pradyumna Radiant Archer Statue", "epic_archer", "Mahabharata Legends", 5.99, 100, "#0F766E", "#F59E0B", "#132220", ["IN", "US", "GLOBAL"], ["mahabharata", "pradyumna", "archer", "realistic-face", "stl"], "Serene sculpted archer figurine blending realistic facial anatomy with classic Chola-inspired bronze ornament."),
    ("epic-shikhandi-21", "Shikhandi Panchala Archer Heritage Edition", "epic_archer", "Mahabharata Legends", 5.99, 100, "#6D28D9", "#FACC15", "#1E1630", ["IN", "US", "GLOBAL"], ["mahabharata", "panchala", "archer", "realistic-face", "stl"], "Refined Panchala archer sculpture with layered iris eyes, sculpted nose, pleated dhoti, and ceremonial Prabhavali frame."),

    ("epic-narasimha-guardian-21", "Narasimha Protector Gada Edition", "epic_mace", "Dashavatara Sacred Series", 6.49, 108, "#B45309", "#FBBF24", "#23160E", ["IN", "US", "GLOBAL"], ["narasimha", "dashavatara", "hindu", "mace", "realistic-face", "stl"], "Powerful guardian deity sculpture with fluted golden Gada mace, lotus throne plinth, and sharp multi-tier crown detail."),
    ("epic-bal-hanuman-gold-22", "Bal Hanuman Suryapriya Gold Edition", "epic_mace", "Ramayana Collector Series", 5.99, 96, "#EA580C", "#FACC15", "#291810", ["IN", "US", "GLOBAL"], ["hanuman", "ramayana", "balroop", "realistic-face", "stl"], "Warm saffron-and-gold Bal Hanuman collectible holding a fluted Gada mace with refined eyelids, lips, and lotus pedestal."),
    ("epic-bhima-royal-23", "Bhima Vrikodara Royal Mace Statue", "epic_mace", "Mahabharata Legends", 6.49, 106, "#991B1B", "#F59E0B", "#1F1412", ["IN", "US", "GLOBAL"], ["bhima", "mahabharata", "gada", "realistic-face", "stl"], "Broad-shouldered Pandava champion sculpted with realistic facial features, sacred thread, and gleaming golden Gada."),
    ("epic-ghatotkacha-royal-24", "Ghatotkacha Night Guardian Mace Edition", "epic_mace", "Mahabharata Legends", 6.49, 106, "#3730A3", "#F59E0B", "#141428", ["IN", "US", "GLOBAL"], ["ghatotkacha", "mahabharata", "mace", "realistic-face", "stl"], "Detailed royal warrior guardian featuring fluted mace, Keyura armlets, and clean support-friendly plinth geometry."),
    ("epic-balarama-haladhara-25", "Balarama Haladhara Temple Edition", "epic_mace", "Dashavatara Sacred Series", 6.49, 104, "#1D4ED8", "#FDE047", "#141D2E", ["IN", "US", "GLOBAL"], ["balarama", "dashavatara", "hindu", "realistic-face", "stl"], "Serene temple-style Balarama figurine with royal blue pleated dhoti, sculpted facial planes, and ornate gold crown."),

    ("epic-parvati-devi-21", "Devi Parvati Graceful Temple Statue", "epic_divine", "Sacred Shakti Collection", 5.99, 102, "#BE123C", "#FACC15", "#261219", ["IN", "US", "GLOBAL"], ["parvati", "devi", "shakti", "realistic-face", "hindu", "stl"], "Poised Devi Parvati sculpture with Abhaya Mudra, crimson silk drapery, sculpted Cupid's-bow lips, and lotus plinth."),
    ("epic-rukmini-devi-22", "Devi Rukmini Dwarka Edition", "epic_divine", "Sacred Shakti Collection", 5.99, 102, "#B45309", "#FDE047", "#241910", ["IN", "US", "GLOBAL"], ["rukmini", "dwarka", "devi", "realistic-face", "stl"], "Heirloom Rukmini deity statue adorned with Vanamala garland, gold zari trim, and serene lifelike facial sculpting."),
    ("epic-jambavati-devi-23", "Devi Jambavati Royal Shrine Edition", "epic_divine", "Sacred Shakti Collection", 5.99, 100, "#7E22CE", "#F59E0B", "#1E142B", ["IN", "US", "GLOBAL"], ["jambavati", "devi", "hindu", "realistic-face", "stl"], "Detailed shrine figurine in royal amethyst tones with layered eye sculpting, Kirita Mukuta, and Prabhavali halo arch."),
    ("epic-subhadra-devi-24", "Devi Subhadra Jagannath Lineage Statue", "epic_divine", "Sacred Shakti Collection", 5.99, 102, "#D97706", "#FDE047", "#241A10", ["IN", "US", "GLOBAL"], ["subhadra", "mahabharata", "devi", "realistic-face", "stl"], "Warm saffron-and-gold Subhadra sculpture designed with balanced proportions and watertight manifold STL geometry."),
    ("epic-kunti-devi-25", "Rajmata Kunti Heritage Sculpture", "epic_divine", "Mahabharata Legends", 5.49, 100, "#9A3412", "#EAB308", "#221612", ["IN", "US", "GLOBAL"], ["kunti", "mahabharata", "heritage", "realistic-face", "stl"], "Dignified royal matriarch sculpture with delicate nose and eye detailing, ceremonial flute accent, and ornate plinth."),
    ("epic-gandhari-devi-26", "Queen Gandhari Hastinapur Edition", "epic_divine", "Mahabharata Legends", 5.49, 100, "#475569", "#F59E0B", "#161B22", ["IN", "US", "GLOBAL"], ["gandhari", "mahabharata", "heritage", "realistic-face", "stl"], "Slate-and-gold Hastinapur royal collectible with fine pleated drapery, gold crown, and serene temple presence."),
    ("epic-mandodari-devi-27", "Queen Mandodari Lanka Heritage Edition", "epic_divine", "Ramayana Collector Series", 5.49, 100, "#0F766E", "#FBBF24", "#112221", ["IN", "US", "GLOBAL"], ["mandodari", "ramayana", "heritage", "realistic-face", "stl"], "Teal-and-gold royal sculpture featuring carved Prabhavali arch, layered crown tiers, and crisp 0.12mm-ready details."),
    ("epic-tara-devi-28", "Queen Tara Kishkindha Heritage Edition", "epic_divine", "Ramayana Collector Series", 5.49, 100, "#0369A1", "#FACC15", "#111E2A", ["IN", "US", "GLOBAL"], ["tara", "ramayana", "kishkindha", "realistic-face", "stl"], "Graceful sapphire-toned heritage figurine with sculpted facial anatomy, bead necklace, and gold lotus pedestal."),
    ("epic-vidura-sage-29", "Mahatma Vidura Wisdom Sage Statue", "epic_divine", "Mahabharata Legends", 5.49, 100, "#334155", "#EAB308", "#111827", ["IN", "US", "GLOBAL"], ["vidura", "mahabharata", "sage", "realistic-face", "stl"], "Calm scholarly sage sculpture with soft facial planes, gold zari border, Abhaya Mudra blessing hand, and Chola bronze arch."),

    # =========================================================================
    # 2. GLOBAL LEGEND WARRIORS & CRICKET BATTERS — 16 models
    # =========================================================================
    ("war-hoplite-athena-17", "Athenian Hoplite Bronze Guardian", "fullbody_warrior", "Global Warrior Legends", 5.49, 112, "#92400E", "#FBBF24", "#1C1917", ["EU", "US", "GLOBAL"], ["hoplite", "greek", "warrior", "realistic-face", "stl"], "Classical armored Hoplite warrior with realistic sculpted face, lamellar cuirass, sweeping helm crest, and katana-style blade."),
    ("war-roman-centurion-18", "Imperial Roman Centurion Statue", "fullbody_warrior", "Global Warrior Legends", 5.49, 112, "#991B1B", "#F59E0B", "#1F1412", ["EU", "US", "GLOBAL"], ["roman", "centurion", "warrior", "realistic-face", "stl"], "Crimson-and-gold armored centurion sculpted with realistic eyes, nose, lips, raised brow visor, and tiered plinth."),
    ("war-celtic-warden-19", "Celtic Emerald Highlands Warden", "fullbody_warrior", "Global Warrior Legends", 5.49, 112, "#166534", "#D4AF37", "#142018", ["EU", "US", "GLOBAL"], ["celtic", "knight", "warrior", "realistic-face", "stl"], "Forest-green armored Celtic guardian with gilded pauldrons, realistic sculpted face, and flowing cape."),
    ("war-persian-immortal-20", "Persian Royal Immortal Guard", "fullbody_warrior", "Global Warrior Legends", 5.49, 112, "#1E3A8A", "#FACC15", "#131C2E", ["GLOBAL", "US", "IN"], ["persian", "immortal", "warrior", "realistic-face", "stl"], "Sapphire-and-gold Immortal guardian with lamellar armor ribs, raised crest helm, and watertight collector base."),
    ("war-winged-hussar-21", "Polish Winged Hussar Commander", "fullbody_warrior", "Global Warrior Legends", 5.49, 112, "#334155", "#E2E8F0", "#0F172A", ["EU", "US", "GLOBAL"], ["hussar", "knight", "warrior", "realistic-face", "stl"], "Silver-trimmed armored commander with sculpted facial planes, layered shoulder sodes, and beveled pedestal."),
    ("war-aztec-jaguar-22", "Aztec Sun Jaguar Champion", "fullbody_warrior", "Global Warrior Legends", 5.49, 112, "#B45309", "#10B981", "#1F1810", ["US", "GLOBAL"], ["aztec", "jaguar", "warrior", "realistic-face", "stl"], "Amber-and-jade Mesoamerican champion figurine featuring horned sun helm, armored greaves, and crisp surface finish."),
    ("war-mongol-khan-23", "Steppe Khan Royal Guard", "fullbody_warrior", "Global Warrior Legends", 5.49, 112, "#7F1D1D", "#EAB308", "#1A1414", ["JP", "US", "GLOBAL"], ["mongol", "warrior", "armor", "realistic-face", "stl"], "Crimson-lacquered steppe warrior with curved blade, golden kuwagata horns, and clean FDM print stability."),
    ("war-shaolin-guard-24", "Shaolin Temple Iron Guardian", "fullbody_warrior", "Global Warrior Legends", 5.49, 112, "#C2410C", "#FACC15", "#211612", ["JP", "IN", "GLOBAL"], ["shaolin", "temple", "warrior", "realistic-face", "stl"], "Saffron-and-gold martial guardian statue with sculpted serene expression, lamellar chest plate, and rounded plinth."),
    ("war-highland-thane-25", "Highland Thane Stormplate", "fullbody_warrior", "Global Warrior Legends", 5.49, 112, "#1D4ED8", "#CBD5E1", "#0F172A", ["EU", "US", "GLOBAL"], ["highland", "scottish", "warrior", "realistic-face", "stl"], "Cobalt-blue armored champion with silver trim, articulated hands, and clean multi-part visual separation."),
    ("war-ottoman-sipahi-26", "Ottoman Sipahi Gilded Captain", "fullbody_warrior", "Global Warrior Legends", 5.49, 112, "#0F766E", "#F59E0B", "#112220", ["GLOBAL", "EU", "IN"], ["ottoman", "warrior", "armor", "realistic-face", "stl"], "Teal-and-brass ceremonial warrior featuring layered breastplate, crisp sword blade, and sculpted eyelids and lips."),
    ("war-inca-sun-27", "Inca Inti Sun Sentinel", "fullbody_warrior", "Global Warrior Legends", 5.49, 112, "#CA8A04", "#FDE047", "#231C0F", ["US", "GLOBAL"], ["inca", "sun", "warrior", "realistic-face", "stl"], "Radiant golden-bronze sun sentinel figurine designed for silk gold PLA showcase prints."),
    ("war-ronin-ash-28", "Ashigaru Ronin Stormblade", "fullbody_warrior", "Global Warrior Legends", 5.49, 112, "#475569", "#F97316", "#0F172A", ["JP", "US", "GLOBAL"], ["ronin", "samurai", "warrior", "realistic-face", "stl"], "Graphite-and-ember wandering samurai with raised kabuto visor framing realistic sculpted eyes and nose bridge."),

    ("cricket-batter-saffron-03", "Champion Cricket Batter Saffron Edition", "cricket_collectible", "Stadium Legends Series", 4.99, 100, "#EA580C", "#FACC15", "#1C1917", ["IN", "GLOBAL"], ["cricket", "batter", "sports", "realistic-face", "stl"], "Stadium batter figurine in saffron kit with open-grill helmet revealing realistic sculpted eyes, nose, and calm smile."),
    ("cricket-batter-crimson-04", "Champion Cricket Batter Crimson Edition", "cricket_collectible", "Stadium Legends Series", 4.99, 100, "#B91C1C", "#FDE047", "#1F1414", ["IN", "EU", "GLOBAL"], ["cricket", "batter", "sports", "realistic-face", "stl"], "Ribbed batting pads, willow bat grip, and realistic open-face sculpted portrait inside a raised crimson helmet."),
    ("cricket-batter-navy-05", "Champion Cricket Batter Royal Navy Edition", "cricket_collectible", "Stadium Legends Series", 4.99, 100, "#1E3A8A", "#38BDF8", "#0F172A", ["IN", "EU", "GLOBAL"], ["cricket", "batter", "sports", "realistic-face", "stl"], "Deep navy stadium edition featuring twin-gloved bat grip, clean curved helmet grill, and flat pitch plinth."),
    ("cricket-batter-ivory-06", "Test Match Cricket Batter Ivory Classic", "cricket_collectible", "Stadium Legends Series", 4.99, 100, "#E2E8F0", "#166534", "#1E293B", ["IN", "EU", "GLOBAL"], ["cricket", "test-match", "sports", "realistic-face", "stl"], "Timeless Test-match whites edition with emerald crest trim, detailed willow blade, and support-free pitch base."),

    # =========================================================================
    # 3. MECHA & SCULPTED BUSTS — 16 models
    # =========================================================================
    ("mecha-aether-cobalt-15", "Aether-IX Cobalt Mecha Bust", "mecha_bust", "Cyber Vanguard Busts", 4.99, 118, "#1D4ED8", "#38BDF8", "#0F172A", ["JP", "US", "GLOBAL"], ["mecha", "bust", "scifi", "robot", "stl"], "Multi-plate cobalt mech bust with illuminated visor slot, V-fin crest, shoulder vents, and heavy hex plinth."),
    ("mecha-shogun-crimson-16", "Shogun-04 Crimson Mecha Bust", "mecha_bust", "Cyber Vanguard Busts", 4.99, 118, "#991B1B", "#FACC15", "#18181B", ["JP", "US", "GLOBAL"], ["mecha", "samurai", "bust", "scifi", "stl"], "Crimson armored mech commander bust featuring angular cheek guards, twin antenna crests, and beveled chest armor."),
    ("mecha-solaris-gold-17", "Solaris-VII Gilded Mecha Bust", "mecha_bust", "Cyber Vanguard Busts", 4.99, 118, "#D97706", "#FDE047", "#1C1917", ["JP", "US", "GLOBAL"], ["mecha", "gold", "bust", "collectible", "stl"], "Solar-gold showcase bust engineered for silk PLA with sharp chamfered armor layers and zero overhangs."),
    ("mecha-phantom-teal-18", "Phantom-08 Recon Mecha Bust", "mecha_bust", "Cyber Vanguard Busts", 4.99, 118, "#0F766E", "#5EEAD4", "#0F172A", ["JP", "US", "GLOBAL"], ["mecha", "recon", "bust", "scifi", "stl"], "Stealth recon mech bust with swept optical brow visor, intake vents, and clean museum-grade base."),
    ("mecha-obsidian-prime-19", "Obsidian Prime Heavy Mecha Bust", "mecha_bust", "Cyber Vanguard Busts", 4.99, 118, "#1E293B", "#F97316", "#090D16", ["JP", "US", "GLOBAL"], ["mecha", "obsidian", "bust", "desk-decor", "stl"], "Dark gunmetal mecha bust accented with ember-orange trim panels and precision layered shoulder pods."),
    ("mecha-glacier-white-20", "Glacier-12 Orbital Mecha Bust", "mecha_bust", "Cyber Vanguard Busts", 4.99, 118, "#CBD5E1", "#0EA5E9", "#1E293B", ["JP", "EU", "GLOBAL"], ["mecha", "white", "orbital", "bust", "stl"], "Clean white orbital mech bust with cyan sensor bar, sculpted neck pistons, and sturdy octagonal display base."),
    ("mecha-jade-warden-21", "Jade Warden Tactical Mecha Bust", "mecha_bust", "Cyber Vanguard Busts", 4.99, 118, "#166534", "#FBBF24", "#111A14", ["JP", "IN", "GLOBAL"], ["mecha", "jade", "bust", "collectible", "stl"], "Emerald tactical bust combining angular armor plates with classic brass accent vents and chamfered pedestal."),
    ("mecha-amethyst-core-22", "Amethyst Core Astral Mecha Bust", "mecha_bust", "Cyber Vanguard Busts", 4.99, 118, "#6D28D9", "#E879F9", "#140F24", ["JP", "US", "GLOBAL"], ["mecha", "purple", "bust", "scifi", "stl"], "Vibrant astral-purple mecha bust with sharp geometric crown fins and crisp watertight STL topology."),

    ("bust-apollo-ivory-25", "Apollo Faceted Portrait Bust — Ivory", "geometric_bust", "Modern Gallery Busts", 3.99, 122, "#E7E2D8", "#D4AF37", "#1C1917", ["EU", "US", "GLOBAL"], ["bust", "sculpture", "gallery", "lowpoly", "stl"], "Classical gallery portrait bust sculpted with crisp modern planes in marble-white matte PLA."),
    ("bust-athena-sage-26", "Athena Faceted Portrait Bust — Sage", "geometric_bust", "Modern Gallery Busts", 3.99, 122, "#6B8E78", "#EAB308", "#1A221E", ["EU", "US", "GLOBAL"], ["bust", "athena", "sculpture", "decor", "stl"], "Refined sage-green faceted bust mounted on a stepped architectural plinth for minimalist shelves."),
    ("bust-marcus-bronze-27", "Marcus Aurelius Faceted Bust — Bronze", "geometric_bust", "Modern Gallery Busts", 3.99, 122, "#92400E", "#F59E0B", "#1C1410", ["EU", "US", "GLOBAL"], ["bust", "stoic", "bronze", "sculpture", "stl"], "Antique-bronze stoic portrait bust with clean geometric facets engineered for effortless 0.16mm printing."),
    ("bust-obsidian-noir-28", "Noir Gallery Portrait Bust — Obsidian", "geometric_bust", "Modern Gallery Busts", 3.99, 122, "#1E293B", "#94A3B8", "#0B0F19", ["US", "EU", "GLOBAL"], ["bust", "noir", "minimalist", "decor", "stl"], "Matte obsidian portrait sculpture ideal for modern studio desks, bookcases, and monochrome interiors."),
    ("bust-terracotta-sol-29", "Solstice Portrait Bust — Terracotta", "geometric_bust", "Modern Gallery Busts", 3.99, 122, "#C2410C", "#FDE68A", "#241610", ["US", "IN", "GLOBAL"], ["bust", "terracotta", "art", "sculpture", "stl"], "Warm Mediterranean terracotta portrait bust offering striking shadow contrast under warm desk lighting."),
    ("bust-cobalt-atelier-30", "Atelier Portrait Bust — Cobalt", "geometric_bust", "Modern Gallery Busts", 3.99, 122, "#1E40AF", "#60A5FA", "#0F172A", ["EU", "US", "GLOBAL"], ["bust", "cobalt", "modern", "sculpture", "stl"], "Bold cobalt-blue modern art bust with precision flat pedestal base and zero support requirements."),
    ("bust-rose-quartz-31", "Aurora Portrait Bust — Rose Quartz", "geometric_bust", "Modern Gallery Busts", 3.99, 122, "#BE185D", "#FBCFE8", "#23111A", ["US", "JP", "GLOBAL"], ["bust", "rose", "pastel", "decor", "stl"], "Soft rose-toned gallery bust crafted for matte pastel or silk gradient filaments."),
    ("bust-sandstone-zen-32", "Kanso Portrait Bust — Sandstone", "geometric_bust", "Modern Gallery Busts", 3.99, 122, "#D6C4A6", "#A16207", "#231D14", ["JP", "IN", "GLOBAL"], ["bust", "sandstone", "zen", "sculpture", "stl"], "Earthy sandstone finish portrait sculpture tailored for serene study rooms and architectural vignettes."),

    # =========================================================================
    # 4. SCULPTURAL BONSAI — 12 models
    # =========================================================================
    ("bonsai-wisteria-mist-13", "Twilight Wisteria Cloud Bonsai", "botanical_bonsai", "Sculptural Bonsai Collection", 4.99, 122, "#7E22CE", "#D8B4FE", "#21172E", ["JP", "US", "GLOBAL"], ["bonsai", "wisteria", "zen", "desk-decor", "stl"], "Cascading purple wisteria bonsai silhouette with sinuous trunk, exposed roots, and fluted ceramic-style pot."),
    ("bonsai-golden-ginkgo-14", "Golden Autumn Ginkgo Bonsai", "botanical_bonsai", "Sculptural Bonsai Collection", 4.99, 122, "#CA8A04", "#FDE047", "#231C11", ["JP", "US", "GLOBAL"], ["bonsai", "ginkgo", "autumn", "gold", "stl"], "Luminous golden ginkgo cloud pads poised over sculpted stone moss mound and flared artisan bowl."),
    ("bonsai-arctic-spruce-15", "Alpine Silver Spruce Bonsai", "botanical_bonsai", "Sculptural Bonsai Collection", 4.99, 122, "#334155", "#94A3B8", "#0F172A", ["EU", "US", "GLOBAL"], ["bonsai", "spruce", "winter", "minimalist", "stl"], "Crisp slate-silver alpine bonsai designed for clean monochrome or marble-PLA architectural displays."),
    ("bonsai-coral-azalea-16", "Coral Azalea Blooming Bonsai", "botanical_bonsai", "Sculptural Bonsai Collection", 4.99, 122, "#E11D48", "#FDA4AF", "#261519", ["JP", "US", "GLOBAL"], ["bonsai", "azalea", "floral", "gift", "stl"], "Layered coral-bloom foliage tiers rising from a curved trunk inside a deep glazed-style oval planter."),
    ("bonsai-olive-med-17", "Mediterranean Olive Grove Bonsai", "botanical_bonsai", "Sculptural Bonsai Collection", 4.99, 122, "#4D7C0F", "#A3E635", "#242117", ["EU", "US", "GLOBAL"], ["bonsai", "olive", "mediterranean", "decor", "stl"], "Warm silvery-olive sculptural bonsai crafted for earthy terracotta or matte sage filament prints."),
    ("bonsai-obsidian-ember-18", "Volcanic Obsidian Ember Bonsai", "botanical_bonsai", "Sculptural Bonsai Collection", 4.99, 122, "#1F2937", "#F97316", "#090C12", ["JP", "US", "GLOBAL"], ["bonsai", "obsidian", "ember", "modern", "stl"], "Dramatic charcoal-and-amber desk sculpture with six smooth foliage tiers and watertight solid roots."),
    ("bonsai-indigo-cedar-19", "Blue Atlas Cedar Cloud Bonsai", "botanical_bonsai", "Sculptural Bonsai Collection", 4.99, 122, "#1E40AF", "#60A5FA", "#111A2C", ["EU", "US", "GLOBAL"], ["bonsai", "cedar", "blue", "zen", "stl"], "Cool indigo-tinted sculptural cedar bonsai inspired by coastal Japanese ceramic vessels."),
    ("bonsai-emerald-bamboo-20", "Sacred Emerald Bamboo Bonsai", "botanical_bonsai", "Sculptural Bonsai Collection", 4.99, 122, "#047857", "#6EE7B7", "#12211C", ["JP", "IN", "GLOBAL"], ["bonsai", "emerald", "bamboo", "zen", "stl"], "Lush emerald layered canopy bonsai with clean rounded pot rim and balanced low center of gravity."),
    ("bonsai-ivory-camellia-21", "Ivory Porcelain Camellia Bonsai", "botanical_bonsai", "Sculptural Bonsai Collection", 4.99, 122, "#E7E5E4", "#D6B06C", "#292524", ["JP", "EU", "GLOBAL"], ["bonsai", "ivory", "porcelain", "minimalist", "stl"], "Museum-minimalist ivory bonsai accented with champagne-gold pot trim for airy desk aesthetics."),
    ("bonsai-copper-beech-22", "Heritage Copper Beech Bonsai", "botanical_bonsai", "Sculptural Bonsai Collection", 4.99, 122, "#9A3412", "#F59E0B", "#221610", ["EU", "US", "GLOBAL"], ["bonsai", "copper", "beech", "autumn", "stl"], "Rich burnished copper foliage tiers paired with a warm bronze-toned vessel base."),
    ("bonsai-lotus-banyan-23", "Miniature Temple Banyan Bonsai", "botanical_bonsai", "Sculptural Bonsai Collection", 4.99, 122, "#15803D", "#EAB308", "#1C1914", ["IN", "GLOBAL"], ["bonsai", "banyan", "temple", "indian", "stl"], "Sacred wide-canopy banyan bonsai sculpture resting on an ornate gold-rimmed shrine planter."),
    ("bonsai-moonlight-plum-24", "Moonlight Plum Blossom Bonsai", "botanical_bonsai", "Sculptural Bonsai Collection", 4.99, 122, "#6366F1", "#C7D2FE", "#14162B", ["JP", "US", "GLOBAL"], ["bonsai", "plum", "moonlight", "decor", "stl"], "Serene twilight-indigo flowering plum bonsai built for smooth dual-color FDM printing."),

    # =========================================================================
    # 5. TEMPLE TORANA LAMPS & HERITAGE DIYAS — 12 models
    # =========================================================================
    ("torana-ayodhya-gold-13", "Ayodhya Grand Torana Arch Lamp", "temple_torana_lamp", "Sacred Light Collection", 5.49, 130, "#B45309", "#FDE047", "#23170D", ["IN", "US", "GLOBAL"], ["lamp", "torana", "ayodhya", "diwali", "stl"], "Ornate Indian temple Torana arch LED tealight lamp casting intricate warm shadows across prayer shelves."),
    ("torana-jaipur-rose-14", "Jaipur Hawa Mahal Torana Lamp", "temple_torana_lamp", "Sacred Light Collection", 5.49, 130, "#BE123C", "#FBCFE8", "#241219", ["IN", "GLOBAL"], ["lamp", "jaipur", "torana", "arch", "stl"], "Pink-sandstone inspired scalloped Torana lantern sized for standard battery-operated LED tealights."),
    ("torana-varanasi-brass-15", "Varanasi Ghat Brass Torana Lamp", "temple_torana_lamp", "Sacred Light Collection", 5.49, 130, "#A16207", "#FACC15", "#1F1910", ["IN", "GLOBAL"], ["lamp", "varanasi", "brass", "temple", "stl"], "Antique-brass temple arch lamp featuring lotus-pillar reliefs and sturdy flared pedestal."),
    ("torana-tanjore-jade-16", "Tanjore Emerald Torana Lamp", "temple_torana_lamp", "Sacred Light Collection", 5.49, 130, "#0F766E", "#FBBF24", "#102120", ["IN", "GLOBAL"], ["lamp", "tanjore", "emerald", "diya", "stl"], "South-Indian inspired emerald-and-gold arch lantern engineered for crisp support-free FDM output."),
    ("torana-obsidian-zen-17", "Midnight Obsidian Torana Lantern", "temple_torana_lamp", "Sacred Light Collection", 5.49, 130, "#1E293B", "#F59E0B", "#090C12", ["IN", "JP", "GLOBAL"], ["lamp", "obsidian", "lantern", "ambient", "stl"], "Modern dark-slate Torana ambient lamp pairing architectural geometry with warm glowing accents."),
    ("torana-ivory-sandal-18", "Mysore Ivory Sandalwood Torana Lamp", "temple_torana_lamp", "Sacred Light Collection", 5.49, 130, "#E7DFD1", "#D97706", "#251E17", ["IN", "EU", "GLOBAL"], ["lamp", "ivory", "mysore", "temple", "stl"], "Soft sandstone-ivory decorative temple arch lamp designed to glow beautifully with translucent PLA."),

    ("diya-lotus-ruby-07", "Royal Ruby Lotus Heritage Diya", "heritage_diya", "Diwali & Festival Collection", 3.49, 58, "#B91C1C", "#FACC15", "#241313", ["IN", "US", "GLOBAL"], ["diya", "lotus", "diwali", "festival", "stl"], "Multi-petal lotus diya vessel with gilded rim and flat heat-safe pedestal for LED tealights."),
    ("diya-emerald-peacock-08", "Emerald Peacock Carved Diya", "heritage_diya", "Diwali & Festival Collection", 3.49, 58, "#047857", "#FDE047", "#11211B", ["IN", "GLOBAL"], ["diya", "peacock", "emerald", "pooja", "stl"], "Sculpted heritage festival diya in emerald-and-gold tones featuring raised petal borders."),
    ("diya-sapphire-star-09", "Sapphire Starlight Mandala Diya", "heritage_diya", "Diwali & Festival Collection", 3.49, 58, "#1D4ED8", "#FBBF24", "#111A2E", ["IN", "GLOBAL"], ["diya", "mandala", "sapphire", "diwali", "stl"], "Geometric star-petal diya engineered for fast clean printing and vivid dual-color silk finishes."),
    ("diya-brass-temple-10", "Antique Brass Temple Pooja Diya", "heritage_diya", "Diwali & Festival Collection", 3.49, 58, "#B45309", "#F59E0B", "#21170E", ["IN", "GLOBAL"], ["diya", "brass", "pooja", "traditional", "stl"], "Classic South-Indian brass-style diya offering balanced proportions and crisp petal reliefs."),
    ("diya-ivory-pearl-11", "Pearl Ivory Wedding Diya", "heritage_diya", "Diwali & Festival Collection", 3.49, 58, "#E7E5E4", "#D4AF37", "#292524", ["IN", "EU", "GLOBAL"], ["diya", "ivory", "wedding", "gift", "stl"], "Minimalist pearl-ivory lotus diya trimmed in champagne gold for weddings, gifting, and tabletop decor."),
    ("diya-amethyst-aura-12", "Amethyst Aura Festive Diya", "heritage_diya", "Diwali & Festival Collection", 3.49, 58, "#7E22CE", "#F9A8D4", "#1E1429", ["IN", "US", "GLOBAL"], ["diya", "purple", "festive", "decor", "stl"], "Rich amethyst decorative diya bowl designed for glowing LED tealight centerpieces."),

    # =========================================================================
    # 6. CRYSTALS, BOOKENDS & KINETIC WINDMILLS — 12 models
    # =========================================================================
    ("crystal-amethyst-spire-11", "Amethyst Cathedral Crystal Cluster", "crystal_cluster", "Mineral & Geode Studio", 3.99, 108, "#7E22CE", "#E879F9", "#1A1226", ["US", "EU", "GLOBAL"], ["crystal", "amethyst", "geode", "decor", "stl"], "Multi-faceted hexagonal quartz cluster rising from a beveled basalt base, ideal for translucent silk PLA."),
    ("crystal-citrine-sun-12", "Citrine Sunburst Crystal Cluster", "crystal_cluster", "Mineral & Geode Studio", 3.99, 108, "#D97706", "#FDE047", "#221910", ["US", "IN", "GLOBAL"], ["crystal", "citrine", "gold", "mineral", "stl"], "Radiant golden-amber crystal spire formation built with sharp clean facets and flat display footing."),
    ("crystal-aquamarine-13", "Aquamarine Sea Glass Crystal Cluster", "crystal_cluster", "Mineral & Geode Studio", 3.99, 108, "#0284C7", "#7DD3FC", "#0F1E2E", ["US", "JP", "GLOBAL"], ["crystal", "aquamarine", "blue", "desk-decor", "stl"], "Glacial blue crystalline formation designed to refract LED underlighting brilliantly."),
    ("crystal-emerald-vein-14", "Emerald Matrix Crystal Cluster", "crystal_cluster", "Mineral & Geode Studio", 3.99, 108, "#059669", "#6EE7B7", "#0F211B", ["EU", "IN", "GLOBAL"], ["crystal", "emerald", "mineral", "sculpture", "stl"], "Clustered emerald prismatic towers anchored cleanly into a heavy dark stone plinth."),

    ("bookend-obsidian-arch-13", "Obsidian Gothic Arch Bookend", "artisan_bookend", "Architectural Bookends", 4.99, 145, "#1E293B", "#D97706", "#0B0F19", ["EU", "US", "GLOBAL"], ["bookend", "gothic", "arch", "library", "stl"], "Weighted architectural bookend featuring pointed cathedral ribbing and brass-toned accents."),
    ("bookend-alpine-slate-14", "Alpine Ridge Mountain Bookend", "artisan_bookend", "Architectural Bookends", 4.99, 145, "#475569", "#E2E8F0", "#0F172A", ["EU", "US", "GLOBAL"], ["bookend", "mountain", "slate", "decor", "stl"], "Faceted mountain cliff bookend combining crisp snow-cap geometry with solid L-frame support."),
    ("bookend-rose-geode-15", "Rose Quartz Geode Bookend", "artisan_bookend", "Architectural Bookends", 4.99, 145, "#BE185D", "#FBCFE8", "#23111A", ["US", "JP", "GLOBAL"], ["bookend", "geode", "rose", "shelf", "stl"], "Crystalline geode-cavity bookend sculpted to anchor hardcover books with gallery elegance."),
    ("bookend-temple-sand-16", "Sandstone Heritage Pillar Bookend", "artisan_bookend", "Architectural Bookends", 4.99, 145, "#B45309", "#FDE68A", "#231910", ["IN", "EU", "GLOBAL"], ["bookend", "temple", "sandstone", "architecture", "stl"], "Warm carved-stone inspired bookend featuring stepped pilasters and balanced shelf footing."),

    ("windmill-copper-dutch-13", "Copper Heritage Windmill Sculpture", "kinetic_windmill", "Kinetic & Heritage Machines", 4.99, 138, "#B45309", "#F59E0B", "#231710", ["EU", "US", "GLOBAL"], ["windmill", "kinetic", "copper", "desk-toy", "stl"], "Detailed tapered-tower windmill with four slatted blades, chamfered roof cap, and sturdy stepped base."),
    ("windmill-nordic-slate-14", "Nordic Slate Fjord Windmill", "kinetic_windmill", "Kinetic & Heritage Machines", 4.99, 138, "#334155", "#38BDF8", "#0F172A", ["EU", "US", "GLOBAL"], ["windmill", "nordic", "slate", "model", "stl"], "Crisp slate-and-ice coastal windmill miniature sculpted for multi-color FDM desk dioramas."),
    ("windmill-tuscan-terra-15", "Tuscan Terracotta Hilltop Windmill", "kinetic_windmill", "Kinetic & Heritage Machines", 4.99, 138, "#C2410C", "#FDE047", "#241610", ["EU", "US", "GLOBAL"], ["windmill", "tuscan", "terracotta", "decor", "stl"], "Sun-warmed Mediterranean windmill featuring beveled masonry bands and bold rotor hub."),
    ("windmill-jade-garden-16", "Jade Garden Pavilion Windmill", "kinetic_windmill", "Kinetic & Heritage Machines", 4.99, 138, "#047857", "#EAB308", "#11211B", ["JP", "IN", "GLOBAL"], ["windmill", "jade", "garden", "miniature", "stl"], "Emerald-and-gold garden windmill designed with thick printable blades and zero fragile thin struts."),

    # =========================================================================
    # 7. MINI SPACECRAFT, FLEXI DRAGONS & MICRO DIORAMAS — 12 models
    # =========================================================================
    ("craft-valkyrie-white-11", "Valkyrie Orbital Shuttle Miniature", "mini_spacecraft", "Aerospace Miniatures", 4.49, 110, "#E2E8F0", "#0EA5E9", "#0F172A", ["US", "EU", "GLOBAL"], ["spacecraft", "shuttle", "aerospace", "desk-model", "stl"], "Sleek swept-wing orbital shuttle mounted cleanly on a tilted display stand with nozzle thruster details."),
    ("craft-mars-lander-12", "Ares-IV Mars Explorer Craft", "mini_spacecraft", "Aerospace Miniatures", 4.49, 110, "#C2410C", "#FDE047", "#1C1917", ["US", "IN", "GLOBAL"], ["mars", "spacecraft", "rocket", "scifi", "stl"], "Bold Martian orange-and-gold exploration craft engineered for crisp multi-part visual appeal."),
    ("craft-lunar-viper-13", "Selene Lunar Interceptor Model", "mini_spacecraft", "Aerospace Miniatures", 4.49, 110, "#334155", "#38BDF8", "#090D16", ["US", "JP", "GLOBAL"], ["lunar", "spaceship", "scifi", "collectible", "stl"], "Stealth charcoal lunar spacecraft with delta fins, canopy ridge, and beveled trophy plinth."),
    ("craft-solar-probe-14", "Helios Gold Solar Probe", "mini_spacecraft", "Aerospace Miniatures", 4.49, 110, "#CA8A04", "#FDE047", "#1E1910", ["US", "EU", "GLOBAL"], ["solar", "probe", "spacecraft", "gold", "stl"], "High-contrast silk-gold solar exploration miniature resting on a heavy hexagonal base."),

    ("dragon-celadon-jade-13", "Celadon Jade Flexi Dragon", "flexi_dragon", "Articulated Dragon Vault", 4.99, 52, "#059669", "#A7F3D0", "#0F211B", ["US", "JP", "GLOBAL"], ["dragon", "flexi", "articulated", "fidget", "stl"], "Sculpted segmented crystal-jade dragon featuring dorsal spine fins and clean print-in-place proportions."),
    ("dragon-inferno-gold-14", "Inferno Gold Flexi Dragon", "flexi_dragon", "Articulated Dragon Vault", 4.99, 52, "#B91C1C", "#FACC15", "#241212", ["US", "EU", "GLOBAL"], ["dragon", "flexi", "gold", "toy", "stl"], "Crimson-and-gold articulated dragon designed for vibrant dual-color silk PLA desk companions."),
    ("dragon-astral-indigo-15", "Astral Indigo Flexi Dragon", "flexi_dragon", "Articulated Dragon Vault", 4.99, 52, "#4338CA", "#A5B4FC", "#14122E", ["US", "JP", "GLOBAL"], ["dragon", "flexi", "astral", "collectible", "stl"], "Twilight-indigo segmented dragon with bold horned head crest and crisp tapered tail."),
    ("dragon-frost-silver-16", "Frost Silver Flexi Dragon", "flexi_dragon", "Articulated Dragon Vault", 4.99, 52, "#CBD5E1", "#38BDF8", "#1E293B", ["EU", "US", "GLOBAL"], ["dragon", "flexi", "ice", "gift", "stl"], "Icy silver-blue dragon edition built for smooth layer lines and sparkling translucent filaments."),

    ("diorama-himalaya-shrine-15", "Himalayan Peak Shrine Micro Diorama", "micro_diorama", "World Architecture Miniatures", 4.99, 102, "#E7E2D8", "#D97706", "#1E293B", ["IN", "JP", "GLOBAL"], ["diorama", "himalaya", "shrine", "architecture", "stl"], "Tiered sacred mountain shrine diorama mounted on a clean architectural collector plinth."),
    ("diorama-kyoto-pagoda-16", "Kyoto Five-Tier Pagoda Micro Diorama", "micro_diorama", "World Architecture Miniatures", 4.99, 102, "#991B1B", "#FACC15", "#1F1414", ["JP", "US", "GLOBAL"], ["diorama", "kyoto", "pagoda", "architecture", "stl"], "Vermilion-and-gold heritage pagoda vignette crafted with crisp eaves and flat support-free base."),
    ("diorama-santorini-dome-17", "Santorini Blue Dome Micro Diorama", "micro_diorama", "World Architecture Miniatures", 4.99, 102, "#E2E8F0", "#1D4ED8", "#1E293B", ["EU", "US", "GLOBAL"], ["diorama", "santorini", "dome", "architecture", "stl"], "Sunlit white-and-cobalt coastal dome miniature tailored for clean matte tabletop displays."),
    ("diorama-hampi-chariot-18", "Hampi Sandstone Heritage Micro Diorama", "micro_diorama", "World Architecture Miniatures", 4.99, 102, "#B45309", "#F59E0B", "#231910", ["IN", "EU", "GLOBAL"], ["diorama", "hampi", "sandstone", "heritage", "stl"], "Carved sandstone Indian heritage pavilion miniature resting on a beveled dark-stone collector base."),
]


def main():
    queue = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    existing = {item["id"] for item in queue}
    added = 0
    for row in NEW_100:
        sid, name, arch, series, price, h_mm, p_hex, a_hex, d_hex, regions, tags, summary = row
        if sid in existing:
            continue
        queue.append(
            {
                "id": sid,
                "name": name,
                "archetype": arch,
                "series": series,
                "regions": regions,
                "region_tags": {r: tags[:5] for r in regions},
                "height_mm": float(h_mm),
                "price_usd": float(price),
                "primary_hex": p_hex,
                "accent_hex": a_hex,
                "dark_hex": d_hex,
                "summary": summary,
                "description": summary,
                "tags": tags,
                "status": "pending",
            }
        )
        existing.add(sid)
        added += 1

    QUEUE_PATH.write_text(json.dumps(queue, indent=2) + "\n", encoding="utf-8")
    print(f"Added {added} new models. Total queue count: {len(queue)}")
    assert added in (0, 100), f"Expected 100 new models (or 0 if already run), got {added}"


if __name__ == "__main__":
    main()
