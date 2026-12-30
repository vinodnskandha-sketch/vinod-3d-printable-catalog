#!/usr/bin/env python3
"""One-step local OAuth2 helper for MyMiniFactory API v2.

1. In MyMiniFactory Developer App settings (https://www.myminifactory.com/settings/developer),
   set Redirect URI to: http://127.0.0.1:8791/callback
2. Run:
   python3 scripts/mmf_oauth_helper.py
3. Approve in your browser — this script catches the callback, exchanges the code
   for a real OAuth Bearer access token, and saves it to gitignored .env.mmf (chmod 600).
"""

import argparse
import base64
import getpass
import json
import os
import secrets
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUTH_URL = "https://auth.myminifactory.com/web/authorize"
TOKEN_URL = "https://auth.myminifactory.com/v1/oauth/tokens"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--redirect-uri", help="Override redirect URI (default: http://127.0.0.1:<port>/callback)")
    args = parser.parse_args()

    redirect_uri = args.redirect_uri or f"http://127.0.0.1:{args.port}/callback"
    client_id = (os.environ.get("MMF_CLIENT_ID") or input("Enter MMF Client ID (Client Key): ")).strip()
    client_secret = (os.environ.get("MMF_CLIENT_SECRET") or getpass.getpass("Enter MMF Client Secret (hidden): ")).strip()
    username = (os.environ.get("MMF_USERNAME") or input("Enter your MMF profile username (optional): ")).strip()

    if not client_id or not client_secret:
        raise SystemExit("Client ID and Client Secret are both required.")

    state = secrets.token_urlsafe(16)
    auth_params = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "state": state,
        }
    )
    full_auth_url = f"{AUTH_URL}?{auth_params}"
    result = {"code": None, "error": None}

    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "error" in qs:
                result["error"] = qs["error"][0]
                msg = f"Authorization failed: {result['error']}"
            elif qs.get("state", [None])[0] != state:
                result["error"] = "state_mismatch"
                msg = "State mismatch — please retry."
            elif "code" in qs:
                result["code"] = qs["code"][0]
                msg = "MyMiniFactory authorized! You can close this tab and return to your terminal."
            else:
                result["error"] = "missing_code"
                msg = "No authorization code received."

            body = f"<html><body style='font-family:sans-serif;padding:40px'><h2>{msg}</h2></body></html>".encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt, *args):
            return

    server = HTTPServer(("127.0.0.1", args.port), CallbackHandler)
    print(f"\nOpening MyMiniFactory authorization in your browser...\nIf it does not open automatically, visit:\n{full_auth_url}\n")
    print(f"Waiting for callback on {redirect_uri} ...")
    webbrowser.open(full_auth_url)

    server.handle_request()
    server.server_close()

    if result["error"] or not result["code"]:
        raise SystemExit(f"OAuth callback failed: {result['error']}")

    form = urllib.parse.urlencode(
        {
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
            "code": result["code"],
        }
    ).encode("utf-8")

    basic = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
    req = urllib.request.Request(
        TOKEN_URL,
        data=form,
        headers={
            "Authorization": f"Basic {basic}",
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "printable-3d-factory/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            token_data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"Token exchange failed (HTTP {exc.code}): {body[:400]}")

    access_token = token_data.get("access_token")
    if not access_token:
        raise SystemExit(f"No access_token in response: {json.dumps(token_data)}")

    env_path = ROOT / ".env.mmf"
    lines = [f'export MMF_ACCESS_TOKEN="{access_token}"\n']
    if username:
        lines.append(f'export MMF_USERNAME="{username}"\n')
    env_path.write_text("".join(lines), encoding="utf-8")
    os.chmod(env_path, 0o600)

    print(f"\n[OK] Saved MyMiniFactory OAuth Bearer token to {env_path} (chmod 600, gitignored).")
    print("Run these two lines to load it and verify all 3 platforms live:")
    print(f"  source {env_path}")
    print("  python3 scripts/track_metrics.py")


if __name__ == "__main__":
    main()
