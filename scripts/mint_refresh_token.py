#!/usr/bin/env python3
"""Refresh Mint MCP OAuth token before expiry (no LLM, runs via cron).

Mint uses OAuth 2.1 PKCE with a public client (token_endpoint_auth_method=none),
so refresh uses only client_id + refresh_token. Token is written back to the
same file Hermes reads: ~/.hermes/mcp-tokens/mint-mcp.json, preserving the
layout expected by hermes_cli/tools/mcp_oauth.py (OAuthToken schema + client_id).
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

TOKEN_PATH = os.path.expanduser("~/.hermes/mcp-tokens/mint-mcp.json")
TOKEN_URL = "https://mcp.mint.gg/oauth/token"
# Refresh if less than this many seconds remain before expiry.
SAFETY_WINDOW = 600  # 10 minutes


def load_tokens():
    with open(TOKEN_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_tokens(tokens):
    os.makedirs(os.path.dirname(TOKEN_PATH), exist_ok=True)
    # Hermes records absolute expires_at; keep relative expires_in + client_id.
    out = dict(tokens)
    if "expires_in" in out and isinstance(out["expires_in"], (int, float)):
        out["expires_at"] = time.time() + int(out["expires_in"])
    with open(TOKEN_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    os.chmod(TOKEN_PATH, 0o600)


def refresh(client_id, refresh_token):
    body = urllib.parse.urlencode({
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": client_id,
    }).encode("utf-8")
    req = urllib.request.Request(
        TOKEN_URL,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def seconds_left(tokens):
    # Prefer stored absolute expires_at, else compute from mtime + expires_in.
    exp_at = tokens.get("expires_at")
    if exp_at:
        return float(exp_at) - time.time()
    exp_in = tokens.get("expires_in")
    if exp_in:
        try:
            mtime = os.path.getmtime(TOKEN_PATH)
            return (mtime + float(exp_in)) - time.time()
        except OSError:
            return float(exp_in)
    return 0.0


def main():
    try:
        tokens = load_tokens()
    except FileNotFoundError:
        print("NO_TOKEN_FILE: %s" % TOKEN_PATH)
        return 1
    except Exception as e:
        print("LOAD_ERR: %s" % e)
        return 1

    left = seconds_left(tokens)
    if left > SAFETY_WINDOW:
        print("OK still_valid remaining=%.0fs (no refresh needed)" % left)
        return 0

    rt = tokens.get("refresh_token")
    cid = tokens.get("client_id")
    if not rt or not cid:
        print("NO_REFRESH_TOKEN: cannot refresh")
        return 1

    try:
        new = refresh(cid, rt)
    except urllib.error.HTTPError as e:
        print("REFRESH_HTTP_ERR %s: %s" % (e.code, e.read().decode("utf-8", "replace")[:300]))
        return 1
    except Exception as e:
        print("REFRESH_ERR: %s" % e)
        return 1

    # Preserve client_id (not always returned on refresh) and merge.
    new["client_id"] = cid
    if "refresh_token" not in new and rt:
        new["refresh_token"] = rt  # some IdPs omit it on rotate; keep old
    save_tokens(new)
    print("REFRESHED new_expires_in=%s scope=%s" % (new.get("expires_in"), new.get("scope")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
