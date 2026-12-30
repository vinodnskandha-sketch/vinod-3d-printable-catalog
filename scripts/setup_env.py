#!/usr/bin/env python3
"""Interactive helper to write gitignored .env (chmod 600) cleanly without shell quoting issues."""

import getpass
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"


def clean(val: str) -> str:
    return val.strip().strip('"\'\u201c\u201d\u2018\u2019')


def main():
    print("Enter your API credentials (press Enter to skip any optional one):\n")
    gm = clean(getpass.getpass("Gumroad Access Token (hidden): "))
    c_user = clean(input("Cults3D Username [vinodnskandha]: ") or "vinodnskandha")
    c_key = clean(getpass.getpass("Cults3D API Key (hidden): "))
    mmf_user = clean(input("MyMiniFactory Username (optional): "))
    mmf_tok = clean(getpass.getpass("MyMiniFactory OAuth Token (optional, hidden): "))

    lines = []
    if gm:
        lines.append(f'export GUMROAD_ACCESS_TOKEN="{gm}"\n')
    if c_user and c_key:
        lines.append(f'export CULTS3D_API_USER="{c_user}"\n')
        lines.append(f'export CULTS3D_API_KEY="{c_key}"\n')
    if mmf_user:
        lines.append(f'export MMF_USERNAME="{mmf_user}"\n')
    if mmf_tok:
        lines.append(f'export MMF_ACCESS_TOKEN="{mmf_tok}"\n')

    if not lines:
        raise SystemExit("Nothing entered — .env was not modified.")

    ENV_PATH.write_text("".join(lines), encoding="utf-8")
    os.chmod(ENV_PATH, 0o600)
    print(f"\n[OK] Saved {len(lines)} credential entries to {ENV_PATH} (chmod 600).")
    print("Now run:  bash scripts/run_daily_rollout.sh")


if __name__ == "__main__":
    main()
