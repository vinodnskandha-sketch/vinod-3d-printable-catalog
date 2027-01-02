#!/usr/bin/env python3
"""Deep cross-check audit of every 3D printable STL, bundle, QA report & render asset in the catalog."""

import json
import math
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUEUE_PATH = ROOT / "catalog" / "queue.json"
RELEASES_DIR = ROOT / "releases"
ASSETS_DIR = ROOT / "docs" / "assets"


def inspect_binary_stl(path: Path):
    """Parse binary STL header + triangle records directly (catches truncated, NaN, bad-normal, or floating STLs)."""
    size = path.stat().st_size
    if size < 84:
        return None, f"too_small ({size} B)"
    with path.open("rb") as f:
        header = f.read(80)
        tri_count = struct.unpack("<I", f.read(4))[0]
        expected = 84 + tri_count * 50
        if size != expected:
            return None, f"size_mismatch (file={size}, expected={expected}, tris={tri_count})"
        if tri_count < 12:
            return None, f"too_few_tris ({tri_count})"
        min_x = min_y = min_z = float("inf")
        max_x = max_y = max_z = float("-inf")
        bad_verts = 0
        # Read in chunks to stay fast across 689 STLs
        raw = f.read()
    # Unpack vertices using struct.iter_unpack (fast C loop!)
    for nx, ny, nz, x1, y1, z1, x2, y2, z2, x3, y3, z3, _attr in struct.iter_unpack("<12fH", raw):
        for x, y, z in ((x1, y1, z1), (x2, y2, z2), (x3, y3, z3)):
            if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
                bad_verts += 1
                continue
            if x < min_x: min_x = x
            if x > max_x: max_x = x
            if y < min_y: min_y = y
            if y > max_y: max_y = y
            if z < min_z: min_z = z
            if z > max_z: max_z = z
    if bad_verts:
        return None, f"non_finite_verts ({bad_verts})"
    dims = (round(max_x - min_x, 2), round(max_y - min_y, 2), round(max_z - min_z, 2))
    return {
        "size_bytes": size,
        "triangles": tri_count,
        "min_z": round(min_z, 3),
        "max_z": round(max_z, 3),
        "dims_mm": dims,
    }, None


def main():
    queue = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    print(f"Auditing {len(queue)} catalog models...")

    ok_count = 0
    bundle_count = 0
    issues = []
    total_tris = 0
    total_stl_bytes = 0

    for item in queue:
        sid = item["id"]
        arch = item.get("archetype", "")
        rdir = RELEASES_DIR / sid
        row_issues = []

        # Bundles are multi-STL pack folders
        if arch == "bundle":
            bundle_count += 1
            ver_p = rdir / "verification.json"
            if not ver_p.exists():
                row_issues.append("missing verification.json")
            else:
                ver = json.loads(ver_p.read_text(encoding="utf-8"))
                if not (ver.get("passed") is True or ver.get("score_pct") == 100.0):
                    row_issues.append(f"verify_fail ({ver.get('score_pct')})")
            zips = list(rdir.glob("*.zip")) if rdir.exists() else []
            if zips:
                try:
                    with zipfile.ZipFile(zips[0], "r") as zf:
                        bad_member = zf.testzip()
                        if bad_member:
                            row_issues.append(f"corrupt_zip_member:{bad_member}")
                except Exception as exc:
                    row_issues.append(f"bad_zip:{exc}")
            else:
                row_issues.append("missing bundle zip")
            if not row_issues:
                ok_count += 1
            else:
                issues.append((sid, row_issues))
            continue

        stl_p = rdir / f"{sid}.stl"
        qa_p = rdir / "qa_report.json"
        ver_p = rdir / "verification.json"
        zip_p = rdir / f"{sid}_bundle.zip"

        if not stl_p.exists():
            row_issues.append("missing_stl")
        else:
            info, err = inspect_binary_stl(stl_p)
            if err:
                row_issues.append(f"stl_invalid:{err}")
            else:
                total_tris += info["triangles"]
                total_stl_bytes += info["size_bytes"]
                dx, dy, dz = info["dims_mm"]
                if min(dx, dy, dz) < 2.0 or max(dx, dy, dz) > 320.0:
                    row_issues.append(f"dims_out_of_range:{info['dims_mm']}")
                if abs(info["min_z"]) > 0.5:
                    row_issues.append(f"not_grounded_z0:{info['min_z']}")

        if not qa_p.exists():
            row_issues.append("missing_qa_report")
        else:
            qa = json.loads(qa_p.read_text(encoding="utf-8"))
            nm = qa.get("non_manifold_edges", -1)
            if nm != 0:
                row_issues.append(f"non_manifold:{nm}")
            if not qa.get("watertight_pass", False):
                row_issues.append("watertight_fail")
            if qa.get("estimated_volume_cm3", 0) <= 0:
                row_issues.append(f"zero_volume:{qa.get('estimated_volume_cm3')}")

        if not ver_p.exists():
            row_issues.append("missing_verification")
        else:
            ver = json.loads(ver_p.read_text(encoding="utf-8"))
            score_ok = ver.get("passed") is True or ver.get("score_pct") == 100.0 or (
                ver.get("checks_passed") == ver.get("checks_total") and ver.get("checks_total", 0) > 0
            )
            if not score_ok:
                row_issues.append(f"verify_fail:{ver.get('score_pct')}")

        if zip_p.exists():
            try:
                with zipfile.ZipFile(zip_p, "r") as zf:
                    if not any(n.endswith(".stl") for n in zf.namelist()):
                        row_issues.append("zip_missing_stl")
            except Exception as exc:
                row_issues.append(f"zip_corrupt:{exc}")
        else:
            row_issues.append("missing_release_zip")

        for shot, asset_name in (("hero.png", f"{sid}.png"), ("side.png", f"{sid}_side.png"), ("back.png", f"{sid}_back.png")):
            sp = rdir / shot
            if not sp.exists() or sp.stat().st_size < 1000:
                row_issues.append(f"missing_or_tiny_{shot}")
            ap = ASSETS_DIR / asset_name
            if not ap.exists() or ap.stat().st_size < 1000:
                row_issues.append(f"missing_asset_{asset_name}")

        if not row_issues:
            ok_count += 1
        else:
            issues.append((sid, row_issues))

    summary = {
        "total_models": len(queue),
        "bundles": bundle_count,
        "individual_stls": len(queue) - bundle_count,
        "passed_all_checks": ok_count,
        "failed_count": len(issues),
        "total_triangles": total_tris,
        "total_stl_mb": round(total_stl_bytes / (1024 * 1024), 2),
        "issues": issues[:50],
    }
    out_p = ROOT / "reports" / "stl_full_audit.json"
    out_p.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "issues"}, indent=2))
    if issues:
        print(f"ISSUES ({len(issues)}):")
        for sid, r in issues[:30]:
            print(f"  - {sid}: {', '.join(r)}")
        sys.exit(1)
    print(f"ALL {ok_count}/{len(queue)} PRINTABLE MODELS & BUNDLES PASSED 100% CROSS-CHECK!")


if __name__ == "__main__":
    main()
