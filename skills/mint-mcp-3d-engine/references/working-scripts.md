# Mint MCP — working scripts (verified 2026-07-15)

Endpoint: `https://mcp.mint.gg/mcp` (Streamable HTTP MCP, Bearer OAuth).
Token file: `~/.hermes/mcp-tokens/mint-mcp.json`.

## A. DCR + PKCE auth URL (run once per auth attempt)
```python
import base64, hashlib, secrets, urllib.parse, json, urllib.request
verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b'=').decode()
challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
open("/tmp/mint_pkce.txt","w").write(verifier)  # keep STABLE for this attempt
cid = json.loads(urllib.request.urlopen(urllib.request.Request(
    "https://mcp.mint.gg/oauth/register",
    data=json.dumps({"client_name":"hermes-mint","redirect_uris":["http://127.0.0.1:8731/callback"],
      "grant_types":["authorization_code","refresh_token"],"response_types":["code"],
      "token_endpoint_auth_method":"none",
      "scope":"mint:read mint:generate:start mint:generate:approve mint:assets:read"}).encode(),
    headers={"Content-Type":"application/json"})).read())["client_id"]
params = {"response_type":"code","client_id":cid,"redirect_uri":"http://127.0.0.1:8731/callback",
  "code_challenge":challenge,"code_challenge_method":"S256",
  "scope":"mint:read mint:generate:start mint:generate:approve mint:assets:read","state":"hermes"}
print("AUTH_URL:", "https://mcp.mint.gg/oauth/authorize?"+urllib.parse.urlencode(params))
```

## B. Loopback listener + token exchange (runs on the host)
Open AUTH_URL in a browser on the SAME host that runs the listener. Listener catches `?code=`, exchanges, saves token.
```python
import http.server, socketserver, urllib.parse, threading, json, os
VERIFIER = open("/tmp/mint_pkce.txt").read().strip()
CLIENT_ID = "<from step A>"
RU = "http://127.0.0.1:8731/callback"
TOKEN_URL = "https://mcp.mint.gg/oauth/token"
got = {}; srv = None
def exchange():
    body = urllib.parse.urlencode({"grant_type":"authorization_code","code":got["code"],
        "redirect_uri":RU,"client_id":CLIENT_ID,"code_verifier":VERIFIER}).encode()
    r = urllib.request.urlopen(urllib.request.Request(TOKEN_URL, data=body,
        headers={"Content-Type":"application/x-www-form-urlencoded"}), timeout=20)
    tokens = json.loads(r.read().decode())
    tokens["client_id"] = CLIENT_ID
    os.makedirs(os.path.expanduser("~/.hermes/mcp-tokens"), exist_ok=True)
    p = os.path.expanduser("~/.hermes/mcp-tokens/mint-mcp.json")
    json.dump(tokens, open(p,"w"), indent=2); os.chmod(p, 0o600)
    print("TOKENS_SAVED", p)
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if "code" in q:
            got["code"] = q["code"][0]
            self.send_response(200); self.end_headers(); self.wfile.write(b"OK close tab")
            threading.Thread(target=exchange).start()
        else: self.send_response(400); self.end_headers()
    def log_message(self,*a): pass
srv = socketserver.TCPServer(("127.0.0.1",8731), H); srv.serve_forever()
```

## C. JSON-RPC caller
```python
import json, urllib.request
tok = json.load(open(os.path.expanduser("~/.hermes/mcp-tokens/mint-mcp.json")))["access_token"]
HDR = {"Authorization":f"Bearer {tok}","Content-Type":"application/json",
       "Accept":"application/json, text/event-stream"}
URL="https://mcp.mint.gg/mcp"
def call(method, params=None, idn=1):
    req=urllib.request.Request(URL, data=json.dumps(
        {"jsonrpc":"2.0","id":idn,"method":method,"params":params or {}}).encode(), headers=HDR)
    data=urllib.request.urlopen(req, timeout=60).read().decode()
    for line in data.splitlines():
        if line.startswith("data:"): return json.loads(line[5:].strip())
    return json.loads(data)
# start_model_generation -> wait_for_status(until_stage=final) -> list_asset_artifacts
#   -> get_asset_artifact_manifest -> download cdn.mint.gg with Origin/Referer
```

## D. CDN download (needs headers or 403)
```bash
curl -s -o model.glb "https://cdn.mint.gg/glb/<file>.glb" \
  -H "Origin: https://mint.gg" -H "Referer: https://mint.gg/"
```
