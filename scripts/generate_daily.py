#!/usr/bin/env python3
"""Daily orchestrator for building and packaging 3D-printable characters."""

import argparse
import json
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from verify_release import verify_release

ROOT = Path(__file__).resolve().parent.parent
QUEUE_PATH = ROOT / "catalog" / "queue.json"
CONFIG_PATH = ROOT / "catalog" / "config.json"
RELEASES_DIR = ROOT / "releases"
BLENDER_BIN = Path("/Applications/Blender.app/Contents/MacOS/Blender")
BUILDER_SCRIPT = ROOT / "blender" / "build_character.py"


def load_config():
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {
        "author_name": "Vinod N",
        "brand_name": "Vinod N 3D Studio",
        "license_summary": "Personal use only.",
        "default_layer_height_mm": "0.12–0.16",
        "default_infill_pct": "15% Gyroid",
        "default_tolerance_mm": 0.2,
    }


def load_queue():
    return json.loads(QUEUE_PATH.read_text(encoding="utf-8"))


def save_queue(items):
    QUEUE_PATH.write_text(json.dumps(items, indent=2) + "\n", encoding="utf-8")


def write_assembly_guide(spec: dict, qa: dict, config: dict, outdir: Path):
    parts = spec.get("parts")
    dims = qa["dimensions_mm"]
    author = config.get("author_name", "Vinod N")
    tol = config.get("default_tolerance_mm", 0.2)

    if parts and len(parts) > 1:
        part_rows = "\n".join(f"| {i+1} | `{p}` | Print flat, supports as needed |" for i, p in enumerate(parts))
        steps = "\n".join(
            [
                "1. **Dry-fit all parts** after removing supports and brim.",
                f"2. **Check clearance** — if pegs/joints feel tight, lightly sand mating faces (designed for ~{tol} mm FDM tolerance).",
                "3. **Bond joints** with medium CA (super) glue or plastic cement in small amounts.",
                "4. **Cure & inspect** alignment on a flat surface before painting or clear-coating.",
            ]
        )
        mode_note = f"Multi-part print ({len(parts)} components)"
    else:
        part_rows = f"| 1 | `{spec['id']}.stl` | Single-piece print, pedestal flat on build plate |"
        steps = "\n".join(
            [
                "1. **Remove build-plate brim** carefully around the chamfered pedestal base.",
                "2. **Remove tree/organic supports** starting from the outer arms, chin, and backpack overhangs using flush cutters.",
                "3. **Lightly deburr** contact points with 220–400 grit sandpaper if desired.",
                "4. **Optional finishing:** prime with matte filler primer before acrylic painting.",
            ]
        )
        mode_note = "Single-piece print (no glue required)"

    guide = f"""# Assembly & Print Prep Guide — {spec['name']}

**Designer:** {author} ({config.get('brand_name', '')})  
**Build Type:** {mode_note}  
**Final Size:** {dims['x']} × {dims['y']} × {dims['z']} mm

## Bill of Parts
| # | File / Part | Orientation |
| --- | --- | --- |
{part_rows}

## Step-by-Step Assembly
{steps}

## Recommended Slicer Settings
- **Layer height:** {config.get('default_layer_height_mm', '0.12–0.16')} mm (0.05 mm for resin)
- **Nozzle:** 0.4 mm
- **Walls / Perimeters:** 3 walls for crisp edges and durable joints
- **Infill:** {config.get('default_infill_pct', '15% Gyroid')}
- **Supports:** Tree / organic supports (touching build plate preferred)
- **Estimated Volume:** {qa['estimated_volume_cm3']} cm³
"""
    (outdir / "ASSEMBLY_GUIDE.md").write_text(guide, encoding="utf-8")


def write_listing_files(spec: dict, qa: dict, config: dict, outdir: Path):
    dims = qa["dimensions_mm"]
    title = f"{spec['name']} — 3D Printable Figurine (STL + BLEND)"
    tags = spec["tags"]
    author = config.get("author_name", "Vinod N")
    brand = config.get("brand_name", "Vinod N 3D Studio")

    description = f"""# {spec['name']}

**Designed by:** {author} ({brand})  
**Series:** {spec['series']}  
**Target Regions:** {', '.join(spec.get('regions', ['GLOBAL']))}  
**Format:** Binary `.STL` (print-ready mm scale) + `.BLEND` source file + 3 studio preview PNGs + `ASSEMBLY_GUIDE.md`  
**Dimensions (as exported):** {dims['x']} × {dims['y']} × {dims['z']} mm  
**Geometry:** {qa['triangles']:,} triangles | {qa['vertices']:,} vertices | Non-manifold edges: {qa['non_manifold_edges']}

## Overview
{spec.get('summary') or spec.get('description', '')}

## Micro-Detail Highlights
- Layered armor panels with chamfered bevels for crisp highlights on FDM and resin printers
- Integrated beveled display pedestal with perimeter rivet detailing
- Recessed visor optics, brow plate, chin guard, and ear pods
- Detailed backpack power core, twin thrusters, and piping
- Reinforced boots grounded cleanly on the base

## Recommended Print Settings (FDM)
- **Layer height:** {config.get('default_layer_height_mm', '0.12–0.16')} mm (0.05 mm for resin)
- **Nozzle:** 0.4 mm
- **Infill:** {config.get('default_infill_pct', '15% Gyroid')}
- **Supports:** Tree/organic supports recommended under hands, chin, and backpack overhangs
- **Material:** PLA, PLA+, PETG, or standard resin
- **Scaling:** Pre-scaled to **{qa['target_height_mm']} mm** height; scale up freely for larger display pieces

## Files Included
- `{spec['id']}.stl` — ready to slice
- `{spec['id']}.blend` — editable Blender source
- `hero.png`, `side.png`, `back.png` — studio renders
- `ASSEMBLY_GUIDE.md` — print orientation, support removal & assembly guide
- `qa_report.json` — automated mesh & dimension report

## License
{config.get('license_summary', 'Personal use only.')}

## Tags
{', '.join(f'`{t}`' for t in tags)}
"""
    (outdir / "DESCRIPTION.md").write_text(description, encoding="utf-8")

    listing = {
        "id": spec["id"],
        "title": title,
        "author": author,
        "brand": brand,
        "series": spec["series"],
        "regions": spec.get("regions", ["GLOBAL"]),
        "region_tags": spec.get("region_tags", {}),
        "price_usd": spec["price_usd"],
        "currency": config.get("default_currency", "USD"),
        "license": config.get("license_summary", "Personal use only."),
        "tags": tags,
        "summary": spec["summary"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "qa": qa,
        "files": {
            "stl": f"{spec['id']}.stl",
            "blend": f"{spec['id']}.blend",
            "bundle_zip": f"{spec['id']}_bundle.zip",
            "assembly_guide": "ASSEMBLY_GUIDE.md",
            "images": ["hero.png", "side.png", "back.png"],
        },
    }
    (outdir / "listing.json").write_text(json.dumps(listing, indent=2) + "\n", encoding="utf-8")


def zip_bundle(spec: dict, outdir: Path):
    zip_path = outdir / f"{spec['id']}_bundle.zip"
    include = [
        f"{spec['id']}.stl",
        f"{spec['id']}.blend",
        "hero.png",
        "side.png",
        "back.png",
        "DESCRIPTION.md",
        "ASSEMBLY_GUIDE.md",
        "qa_report.json",
    ]
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in include:
            fp = outdir / name
            if fp.exists():
                zf.write(fp, arcname=name)
    return zip_path


def build_one(spec: dict, config: dict):
    outdir = RELEASES_DIR / spec["id"]
    outdir.mkdir(parents=True, exist_ok=True)
    spec_path = outdir / "spec.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")

    cmd = [
        str(BLENDER_BIN),
        "--background",
        "--python-exit-code",
        "1",
        "--python",
        str(BUILDER_SCRIPT),
        "--",
        "--spec",
        str(spec_path),
        "--outdir",
        str(outdir),
    ]
    print(f"Running Blender for {spec['id']}...")
    subprocess.run(cmd, check=True)

    qa = json.loads((outdir / "qa_report.json").read_text(encoding="utf-8"))
    write_assembly_guide(spec, qa, config, outdir)
    write_listing_files(spec, qa, config, outdir)
    zip_path = zip_bundle(spec, outdir)
    print(f"Packaged release bundle: {zip_path}")
    return qa


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", help="Specific character ID to build")
    parser.add_argument("--limit", type=int, default=1, help="Number of pending characters to build")
    args = parser.parse_args()

    if not BLENDER_BIN.exists():
        raise SystemExit(f"Blender binary not found at {BLENDER_BIN}")

    config = load_config()
    items = load_queue()
    if args.id:
        targets = [it for it in items if it["id"] == args.id]
        if not targets:
            raise SystemExit(f"ID not found in queue: {args.id}")
    else:
        targets = [it for it in items if it.get("status") == "pending"][: args.limit]
        if not targets:
            print("No pending items in catalog/queue.json.")
            return

    for spec in targets:
        qa = build_one(spec, config)
        verification = verify_release(spec["id"])
        spec["status"] = "verified" if verification["passed"] else "needs_review"
        spec["built_at"] = datetime.now(timezone.utc).isoformat()
        spec["qa"] = qa
        spec["verification"] = {
            "passed": verification["passed"],
            "score": verification["score"],
            "checks_passed": verification["checks_passed"],
            "checks_total": verification["checks_total"],
        }
        print(
            f"[VERIFY {'PASS' if verification['passed'] else 'FAIL'}] {spec['id']}: "
            f"{verification['checks_passed']}/{verification['checks_total']} ({verification['score']}%)"
        )
        save_queue(items)


if __name__ == "__main__":
    main()
