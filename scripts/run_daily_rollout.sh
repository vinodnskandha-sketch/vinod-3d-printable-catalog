#!/usr/bin/env bash
set -euo pipefail

ROOT="/Users/vinodn/.gemini/antigravity/scratch/printable-3d-factory"
cd "$ROOT"

# Load local gitignored secrets if present (chmod 600)
for envfile in "$ROOT/.env" "$ROOT/.env.gumroad" "$ROOT/.env.mmf"; do
  if [[ -f "$envfile" ]]; then
    # shellcheck disable=SC1090
    source "$envfile"
  fi
done

echo "=== [$(date -u +"%Y-%m-%dT%H:%M:%SZ")] Daily 3D Rollout Starting ==="

# 1. Build & verify next pending model (if any)
/usr/bin/python3 "$ROOT/scripts/generate_daily.py" --limit 1 || true

# 2. Publish up to 8 verified (15/15) models to Gumroad (safe under 10/day cap)
if [[ -n "${GUMROAD_ACCESS_TOKEN:-}" ]]; then
  /usr/bin/python3 "$ROOT/scripts/publish_all_gumroad.py" --limit 8 --publish || true
else
  echo "[SKIP] GUMROAD_ACCESS_TOKEN not set in .env — skipping Gumroad publish."
fi

# 3. Refresh performance dashboard report & public GitHub Pages catalog
/usr/bin/python3 "$ROOT/scripts/track_metrics.py" || true
/usr/bin/python3 "$ROOT/scripts/build_public_site.py" || true

echo "=== [$(date -u +"%Y-%m-%dT%H:%M:%SZ")] Daily 3D Rollout Complete ==="
