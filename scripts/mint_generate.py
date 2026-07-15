#!/usr/bin/env python3
"""Generate a 3D model via Mint MCP and download the GLB.

Usage:
    python3 scripts/mint_generate.py "a futuristic trading workstation desk"

Requires an OAuth token at ~/.hermes/mcp-tokens/mint-mcp.json
(see skills/mint-mcp-3d-engine/references/headless-oauth-recipe.md).
"""
import json, os, sys, time, urllib.parse, urllib.request, re

TOKEN_PATH = os.path.expanduser("~/.hermes/mcp-tokens/mint-mcp.json")
URL = "https://mcp.mint.gg/mcp"
OUT = os.path.expanduser("~/mint_3d")

def call(tok, method, params=None, idn=1):
    hdr = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json",
           "Accept": "application/json, text/event-stream"}
    payload = {"jsonrpc": "2.0", "id": idn, "method": method, "params": params or {}}
    req = urllib.request.Request(URL, data=json.dumps(payload).encode(), headers=hdr)
    r = urllib.request.urlopen(req, timeout=60); data = r.read().decode()
    for line in data.splitlines():
        if line.startswith("data:"):
            return json.loads(line[5:].strip())
    return json.loads(data)

def main():
    prompt = sys.argv[1] if len(sys.argv) > 1 else "a modern minimalist product render"
    tok = json.load(open(TOKEN_PATH))["access_token"]
    res = call(tok, "tools/call", {"name": "start_model_generation",
        "arguments": {"prompt": prompt, "mode": "auto",
                      "display_name_hint": "Generated Model"}}, 10)
    aid = json.loads(res["result"]["content"][0]["text"])["assetId"]
    print("assetId:", aid)
    for _ in range(40):
        s = call(tok, "tools/call", {"name": "wait_for_status", "arguments": {
            "asset_type": "model", "asset_id": aid, "until_stage": "final",
            "timeout_ms": 5000, "poll_interval_ms": 5000}}, 20)
        d = json.loads(s["result"]["content"][0]["text"])
        print("  status:", d.get("status"), "stage:", d.get("assetStage"))
        if d.get("status") == "succeeded" and d.get("assetStage") == "final":
            break
        time.sleep(4)
    man = call(tok, "tools/call", {"name": "get_asset_artifact_manifest",
        "arguments": {"asset_type": "model", "asset_id": aid}}, 31)
    mtxt = man["result"]["content"][0]["text"]
    urls = re.findall(r'"downloadUrl"\s*:\s*"(https://[^"]+)"', mtxt)
    os.makedirs(OUT, exist_ok=True)
    for u in urls:
        fn = os.path.join(OUT, u.split("?")[0].split("/")[-1] or "asset.bin")
        req = urllib.request.Request(u, headers={"Origin": "https://mint.gg",
                                                   "Referer": "https://mint.gg/"})
        data = urllib.request.urlopen(req, timeout=60).read()
        open(fn, "wb").write(data)
        print("SAVED", fn, len(data), "bytes")

if __name__ == "__main__":
    main()
