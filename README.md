# Printable 3D Factory

Automated local pipeline for generating micro-detailed, 3D-printable character models in **Blender 5.3.1** and packaging daily release bundles (`.stl`, `.blend`, studio renders, QA report, and marketplace copy) for monetization.

## Platform Automation & Monetization Matrix

| Platform | Automated Upload API | Monetization | Best Use |
| --- | --- | --- | --- |
| **MyMiniFactory** | **Yes** — Upload API v2 (`POST /api/v2/object`) | Direct sales & Tribes (requires Premium Creator) | Primary 3D-printable character marketplace |
| **Gumroad** | **Yes** — mature REST API | Direct global sales (~10% flat fee) | Zero-friction automated storefront for ZIP bundles |
| **Cults3D** | Read/analytics API + pre-filled URL intents (limited write API) | Direct sales (~80% creator / 15% Cults / 5% bank) | High-traffic paid STL marketplace (semi-auto queue) |
| **MakerWorld** | No public write API (anti-spam moderation) | Points → Bambu Lab gift cards / hardware | Open-source discovery with verified `.3mf` print profiles |
| **Printables** | No public write API | Prusa Points → filament / parts | Community reach & reputation |

## Repo Structure

```text
printable-3d-factory/
├── blender/
│   └── build_character.py      # Headless Blender 5.3.1 builder, QA checks, STL export & renders
├── catalog/
│   └── queue.json              # Daily character design queue (archetypes, palettes, dimensions)
├── scripts/
│   ├── generate_daily.py       # Runs Blender, writes listing copy, zips bundle, updates queue
│   ├── publish_gumroad.py      # Gumroad REST API uploader (--dry-run by default)
│   └── publish_myminifactory.py # MyMiniFactory Upload API v2 uploader (--dry-run by default)
├── releases/                   # Generated daily bundles (STL, BLEND, PNGs, DESCRIPTION.md, ZIP)
└── launchd/
    └── com.vinodn.printable3dfactory.plist
```

## Quick Start

Generate the next character in the queue:

```bash
python3 scripts/generate_daily.py
```

Generate a specific model:

```bash
python3 scripts/generate_daily.py --id bot-sentinel-01
```

Dry-run publishing (safe default):

```bash
python3 scripts/publish_gumroad.py --slug bot-sentinel-01 --dry-run
python3 scripts/publish_myminifactory.py --slug bot-sentinel-01 --dry-run
```

To actually publish later, export `GUMROAD_ACCESS_TOKEN` or `MMF_ACCESS_TOKEN` and pass `--publish`.

## Daily Automation (macOS `launchd`)

Edit paths if needed and load the plist:

```bash
cp launchd/com.vinodn.printable3dfactory.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.vinodn.printable3dfactory.plist
```

## Quality Checklist Before Publishing
- Confirm `qa_report.json` shows `non_manifold_edges: 0` (or verify in your slicer).
- Open `hero.png`, `side.png`, and `back.png` to inspect silhouette and micro-details.
- Import `<slug>.stl` into PrusaSlicer / Bambu Studio / OrcaSlicer before your first live listing to validate print orientation and supports.
