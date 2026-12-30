#!/usr/bin/env python3
"""Automated QA verifier gate for 3D-printable release bundles.

Must pass before any publisher script is allowed to upload (--publish).
Usage:
    python3 scripts/verify_release.py --slug bot-sentinel-01
"""

import argparse
import json
import struct
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RELEASES_DIR = ROOT / "releases"


def read_png_size(path: Path):
    with path.open("rb") as f:
        header = f.read(24)
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    w, h = struct.unpack(">II", header[16:24])
    return (w, h)


def verify_release(slug: str) -> dict:
    outdir = RELEASES_DIR / slug
    checks = []

    def add(name: str, passed: bool, detail: str):
        checks.append({"check": name, "passed": bool(passed), "detail": detail})

    if not outdir.exists():
        return {
            "slug": slug,
            "passed": False,
            "score": 0,
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "checks": [{"check": "release_dir_exists", "passed": False, "detail": str(outdir)}],
        }

    # 1. Required files present & non-empty
    required_files = [
        f"{slug}.stl",
        f"{slug}.blend",
        f"{slug}_bundle.zip",
        "DESCRIPTION.md",
        "ASSEMBLY_GUIDE.md",
        "listing.json",
        "qa_report.json",
        "hero.png",
        "side.png",
        "back.png",
    ]
    missing = [f for f in required_files if not (outdir / f).exists() or (outdir / f).stat().st_size == 0]
    add("required_files_present", not missing, "all present" if not missing else f"missing/empty: {missing}")

    # 2. STL size check
    stl_path = outdir / f"{slug}.stl"
    if stl_path.exists():
        stl_kb = stl_path.stat().st_size / 1024.0
        add("stl_non_trivial_size", stl_kb >= 50.0, f"{stl_kb:.1f} KB (min 50 KB)")

    # 3. ZIP integrity check
    zip_path = outdir / f"{slug}_bundle.zip"
    if zip_path.exists():
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                bad = zf.testzip()
            add("bundle_zip_integrity", bad is None, "ok" if bad is None else f"corrupt entry: {bad}")
        except zipfile.BadZipFile as exc:
            add("bundle_zip_integrity", False, str(exc))

    # 4. Mesh & printability QA checks
    qa_path = outdir / "qa_report.json"
    if qa_path.exists():
        qa = json.loads(qa_path.read_text(encoding="utf-8"))
        nm = qa.get("non_manifold_edges", -1)
        add("mesh_watertight", qa.get("watertight_pass") is True and nm == 0, f"non_manifold_edges={nm}")

        tris = qa.get("triangles", 0)
        add("triangle_count_range", 1000 <= tris <= 500000, f"{tris:,} triangles (range 1,000–500,000)")

        target_h = float(qa.get("target_height_mm", 0))
        actual_h = float(qa.get("dimensions_mm", {}).get("z", 0))
        add("scale_accuracy_mm", abs(actual_h - target_h) <= 1.0, f"actual={actual_h}mm vs target={target_h}mm")

        vol = float(qa.get("estimated_volume_cm3", 0))
        add("positive_print_volume", vol > 1.0, f"{vol:.2f} cm3")

    # 5. Studio render PNG checks
    for img in ("hero.png", "side.png", "back.png"):
        p = outdir / img
        if p.exists():
            size_kb = p.stat().st_size / 1024.0
            dims = read_png_size(p)
            ok = dims is not None and dims[0] >= 512 and dims[1] >= 512 and size_kb >= 10.0
            add(f"render_{img}", ok, f"{dims} ({size_kb:.1f} KB)")

    # 6. Listing metadata & branding checks
    listing_path = outdir / "listing.json"
    if listing_path.exists():
        listing = json.loads(listing_path.read_text(encoding="utf-8"))
        add("author_branded", bool(listing.get("author")), f"author={listing.get('author')!r}")
        add("valid_price", float(listing.get("price_usd", 0)) > 0, f"${listing.get('price_usd')}")
        add("enough_tags", len(listing.get("tags", [])) >= 5, f"{len(listing.get('tags', []))} tags (min 5)")
        add("regions_tagged", len(listing.get("regions", [])) >= 1, f"regions={listing.get('regions')}")

    desc_path = outdir / "DESCRIPTION.md"
    if desc_path.exists():
        desc = desc_path.read_text(encoding="utf-8")
        add("description_quality", len(desc) >= 400 and "ASSEMBLY_GUIDE.md" in desc, f"{len(desc)} chars")

    passed_count = sum(1 for c in checks if c["passed"])
    all_passed = passed_count == len(checks) and len(checks) > 0
    score = round((passed_count / len(checks)) * 100, 1) if checks else 0.0

    report = {
        "slug": slug,
        "passed": all_passed,
        "score": score,
        "checks_passed": passed_count,
        "checks_total": len(checks),
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
    }
    (outdir / "verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--slug", required=True)
    args = parser.parse_args()

    report = verify_release(args.slug)
    status = "PASS" if report["passed"] else "FAIL"
    print(f"[VERIFY {status}] {args.slug}: {report['checks_passed']}/{report['checks_total']} checks ({report['score']}%)")
    for c in report["checks"]:
        mark = "OK" if c["passed"] else "FAIL"
        print(f"  [{mark}] {c['check']}: {c['detail']}")

    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
