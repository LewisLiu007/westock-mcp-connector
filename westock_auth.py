#!/usr/bin/env python3
"""腾讯自选股 MCP 独立 OAuth —— 一次性授权 + 自动刷新 token。
用法:
  python3 westock_auth.py register   # 动态注册客户端（已做则跳过）
  python3 westock_auth.py url         # 打印授权 URL（浏览器登录）
  python3 westock_auth.py exchange '<回调URL或code>'  # 用 code 换 token
  python3 westock_auth.py token       # 返回有效 access_token（自动刷新）
"""
import sys, json, os, time, secrets, hashlib, base64, urllib.parse, urllib.request

BASE = "https://stockbuddy.qq.com/cgi/cgi-bin/openai/mcp"
RESOURCE = BASE + "/mcp"
REDIRECT = "workbuddy://workbuddy/mcp/connector:westock-mcp/oauth/callback"
DIR = os.path.dirname(os.path.abspath(__file__))
CLIENT_F = os.path.join(DIR, "client.json")
TOKEN_F = os.path.join(DIR, "token.json")
PEND_F = os.path.join(DIR, "pending.json")

def _post(url, data, form=False):
    if form:
        body = urllib.parse.urlencode(data).encode(); ct = "application/x-www-form-urlencoded"
    else:
        body = json.dumps(data).encode(); ct = "application/json"
    req = urllib.request.Request(url, data=body, headers={"Content-Type": ct, "Accept": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def register():
    if os.path.exists(CLIENT_F):
        return json.load(open(CLIENT_F))
    r = _post(BASE + "/oauth/register", {
        "client_name": "stock-announcements-cron",
        "redirect_uris": [REDIRECT],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    })
    if not r.get("client_id"):
        raise SystemExit("注册失败: " + json.dumps(r.get("error", r), ensure_ascii=False))
    json.dump(r, open(CLIENT_F, "w"))
    os.chmod(CLIENT_F, 0o600)
    return r

def make_url():
    c = register()
    v = secrets.token_urlsafe(48)
    ch = base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()
    st = secrets.token_urlsafe(16)
    json.dump({"verifier": v, "state": st}, open(PEND_F, "w")); os.chmod(PEND_F, 0o600)
    q = urllib.parse.urlencode({
        "response_type": "code", "client_id": c["client_id"], "redirect_uri": REDIRECT,
        "code_challenge": ch, "code_challenge_method": "S256", "state": st,
        "scope": "read", "resource": RESOURCE,
    })
    return BASE + "/oauth/authorize?" + q

def _save_token(t):
    t["obtained_at"] = int(time.time())
    json.dump(t, open(TOKEN_F, "w")); os.chmod(TOKEN_F, 0o600)

def exchange(raw):
    raw = raw.strip()
    if "code=" in raw:
        qs = urllib.parse.urlparse(raw).query or raw.split("?", 1)[-1]
        code = urllib.parse.parse_qs(qs).get("code", [""])[0]
    else:
        code = raw
    if not code:
        raise SystemExit("未找到 code")
    c = json.load(open(CLIENT_F)); p = json.load(open(PEND_F))
    t = _post(BASE + "/oauth/token", {
        "grant_type": "authorization_code", "code": code,
        "redirect_uri": REDIRECT, "client_id": c["client_id"],
        "code_verifier": p["verifier"], "resource": RESOURCE,
    }, form=True)
    if "access_token" not in t:
        raise SystemExit("换取失败: " + json.dumps(t, ensure_ascii=False))
    _save_token(t); os.remove(PEND_F)
    return t

def _refresh():
    c = json.load(open(CLIENT_F)); t = json.load(open(TOKEN_F))
    nt = _post(BASE + "/oauth/token", {
        "grant_type": "refresh_token", "refresh_token": t["refresh_token"],
        "client_id": c["client_id"], "resource": RESOURCE,
    }, form=True)
    if "access_token" not in nt:
        raise SystemExit("刷新失败: " + json.dumps(nt, ensure_ascii=False))
    nt.setdefault("refresh_token", t["refresh_token"])
    _save_token(nt); return nt

def get_token():
    t = json.load(open(TOKEN_F))
    exp = t.get("obtained_at", 0) + int(t.get("expires_in", 3600))
    if time.time() > exp - 120:
        t = _refresh()
    return t["access_token"]

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "token"
    if cmd == "register": print(json.dumps(register(), ensure_ascii=False))
    elif cmd == "url": print(make_url())
    elif cmd == "exchange": print("OK, token saved. scope=" + exchange(sys.argv[2]).get("scope", "?"))
    elif cmd == "token": print(get_token())
    else: raise SystemExit(__doc__)


# === 供 run.py import：调用 MCP 工具 ===
MCP_URL = RESOURCE

def call_tool(name, arguments=None, timeout=30):
    """调用 westock MCP 工具，返回解析后的 inner dict（{ok,data,message}）。"""
    tok = get_token()
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": name, "arguments": arguments or {}}}).encode()
    req = urllib.request.Request(MCP_URL, data=body, method="POST", headers={
        "Authorization": "Bearer " + tok,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode()
    # SSE: 取 data: 行
    line = ""
    for ln in raw.splitlines():
        if ln.startswith("data: "):
            line = ln[6:]
    env = json.loads(line) if line else json.loads(raw)
    if "error" in env:
        raise RuntimeError("MCP error: " + json.dumps(env["error"], ensure_ascii=False))
    txt = env["result"]["content"][0]["text"]
    return json.loads(txt)

def get_holdings(group="持仓"):
    """返回持仓分组股票代码列表，如 ['sh600519', 'hk00700', ...]。"""
    g = call_tool("portfolio_watchlist_groups")
    if not g.get("ok"):
        raise RuntimeError(g.get("message", "groups 查询失败"))
    gid = None
    for it in g["data"]["groups"]:
        if it.get("name") == group:
            gid = it["id"]; break
    if gid is None:
        raise RuntimeError(f"未找到分组「{group}」")
    w = call_tool("portfolio_watchlist", {"group": gid, "limit": 200})
    if not w.get("ok"):
        raise RuntimeError(w.get("message", "watchlist 查询失败"))
    return [x["code"] for x in w["data"]["items"] if x.get("code")]
