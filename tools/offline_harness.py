"""Offline logic harness (NOT pytest). Real code runs; fastapi/pydantic/httpx are stubbed because they were not installable. Does not cover routing, 422 validation or header wiring - run pytest for those."""
import json, os, sys, threading, types, importlib, subprocess, textwrap
from http.server import BaseHTTPRequestHandler, HTTPServer
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, REPO)
for k, v in dict(ADMIN_TOKEN="t", DNS_API_BASE_URL="http://x", DNS_API_TOKEN="t", BRUTE_GENIUS_URL="http://127.0.0.1:8000").items():
    os.environ[k] = v
results = []
def check(name, cond):
    results.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name)

# ---------- 1. REAL: dns_client over real HTTP (requests is installed) ----------
log = []
class H(BaseHTTPRequestHandler):
    def _go(self):
        n = int(self.headers.get("Content-Length", 0)); body = self.rfile.read(n) if n else b""
        log.append((self.command, self.path, self.headers.get("Authorization"), body))
        if "boom" in self.path: self.send_response(500); self.end_headers(); self.wfile.write(b"bad"); return
        if self.command == "DELETE": self.send_response(204); self.end_headers(); return
        out = {"records": [{"id": "r1"}]} if self.command == "GET" else {"id": "r1"}
        b = json.dumps(out).encode(); self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    do_GET = do_POST = do_PATCH = do_DELETE = _go
    def log_message(self, *a): pass
srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
from dns_client import DNSClient, DNSClientError
c = DNSClient(base_url=f"http://127.0.0.1:{srv.server_port}/v1", token="tok")
check("dns: create_record POSTs payload with Bearer auth", c.create_record("z", "a", "a", "1.2.3.4", weight=5) == {"id": "r1"} and log[-1][0] == "POST" and log[-1][2] == "Bearer tok" and json.loads(log[-1][3])["type"] == "A")
check("dns: list_records normalises {'records': [...]}", c.list_records("z", type_="a") == [{"id": "r1"}])
check("dns: update_record PATCHes", c.update_record("z", "r1", ttl=60) == {"id": "r1"} and log[-1][0] == "PATCH")
check("dns: delete_record returns None on 204", c.delete_record("z", "r1") is None)
try: c.update_record("z", "r1"); check("dns: empty update raises", False)
except DNSClientError: check("dns: empty update raises", True)
try: c.list_records("boom"); check("dns: HTTP 500 -> DNSClientError", False)
except DNSClientError: check("dns: HTTP 500 -> DNSClientError", True)

# ---------- 2. brute_genius_mcp: real stdio transport against a fake MCP server (httpx stubbed for import only) ----------
httpx = types.ModuleType("httpx"); httpx.Client = lambda **k: None; httpx.HTTPError = type("HTTPError", (Exception,), {}); sys.modules["httpx"] = httpx
import brute_genius_mcp as bgm
open("/tmp/_fake_mcp_server.py", "w").write(textwrap.dedent('''
    import sys, json
    req = json.loads(sys.stdin.readline())
    a = req["params"]["arguments"]
    print(json.dumps({"jsonrpc":"2.0","id":1,"result":{"content":[{"type":"text","text":json.dumps({"tool":req["params"]["name"],"args":a})}]}}))
'''))
cl = bgm.BruteGeniusClient(base_url="", server_script="/tmp/_fake_mcp_server.py")
r = cl.plan(max_cost_usd=9999)
check("bgm: plan clamps max_cost_usd to 10.00 on the wire", r["args"]["max_cost_usd"] == 10.0 and r["tool"] == "brute_genius_plan")
check("bgm: default DNS space exact", r["args"]["space"] == {"ttl": [60,300,600], "weight": [1,5,10], "failover": ["active-passive","active-active"]})
check("bgm: kill/xpu_probe reach the right tools", cl.kill("p")["tool"] == "brute_genius_kill" and cl.xpu_probe()["tool"] == "xpu_probe")
check("bgm: base_url=\"\" forces stdio even though BRUTE_GENIUS_URL is set", cl.base_url == "" and cl._http is None)
try: bgm.BruteGeniusClient(base_url="", server_script="/nope.py")._call_tool_stdio("x", {}); check("bgm: missing server raises", False)
except bgm.BruteGeniusError: check("bgm: missing server raises", True)

e=bgm.BruteGeniusClient(base_url=None); check("bgm: base_url=None still uses the env URL", e.base_url == "http://127.0.0.1:8000")
# ---------- 3. admin logic: real route functions called directly; fastapi/pydantic STUBBED ----------
fa = types.ModuleType("fastapi")
class HTTPException(Exception):
    def __init__(s, status_code, detail=None): s.status_code, s.detail = status_code, detail
class FastAPI:
    def __init__(s, **k): pass
    def _d(s, *a, **k): return lambda f: f
    get = post = patch = delete = _d
fa.HTTPException, fa.FastAPI = HTTPException, FastAPI
fa.Depends = fa.Header = lambda *a, **k: None
fa.status = types.SimpleNamespace(HTTP_401_UNAUTHORIZED=401, HTTP_402_PAYMENT_REQUIRED=402, HTTP_409_CONFLICT=409, HTTP_201_CREATED=201, HTTP_204_NO_CONTENT=204)
pd = types.ModuleType("pydantic")
def Field(*a, default=None, **k): return default
class BaseModel:
    def __init__(s, **kw):
        for n in getattr(type(s), "__annotations__", {}): setattr(s, n, kw.get(n, getattr(type(s), n, None)))
pd.Field, pd.BaseModel = Field, BaseModel
sys.modules["fastapi"], sys.modules["pydantic"] = fa, pd

class FakeBG:
    def __init__(s, plan): s.plan_ = plan; s.calls = []
    def xpu_probe(s): s.calls.append("probe"); return {}
    def plan(s, **k): s.calls.append("plan"); s.kw = k; return s.plan_
    def launch(s, plan_id, chip=None, nodes=None): s.calls.append("launch"); return {"ok": plan_id}
    def kill(s, plan_id): s.calls.append("kill"); return {"k": plan_id}
def call(fn, *a, **k):
    try: return 200, fn(*a, **k)
    except HTTPException as e: return e.status_code, e.detail
def mod(b):
    m = importlib.import_module(f"builds.build_{b.lower()}.app")
    if hasattr(m, "_approved_plans"): m._approved_plans.clear()
    return m
def setup(b, plan): m = mod(b); m._bg = FakeBG(plan); return m, m._bg

for b in "AB":
    m, f = setup(b, {"plan_id": "p1", "estimated_cost_usd": 2.0}); s, _ = call(m.brute_plan, m.PlanRequest())
    check(f"{b}: plan ok, probe runs before plan", s == 200 and f.calls[:2] == ["probe", "plan"])
    m, f = setup(b, {"plan_id": "p2", "estimated_cost_usd": 55.0}); s, d = call(m.brute_plan, m.PlanRequest())
    check(f"{b}: over ceiling -> 402 with estimate", s == 402 and d["estimated_cost_usd"] == 55.0)
    m, f = setup(b, {"plan_id": "p3", "estimated_cost_usd": 1.0}); m.brute_plan(m.PlanRequest(max_cost_usd=999))
    check(f"{b}: route clamps max_cost to 10 (defence in depth)", f.kw["max_cost_usd"] == 10.0)
    m, f = setup(b, {}); s, _ = call(m.brute_kill, m.KillRequest(plan_id="x"))
    check(f"{b}: kill works with no prior plan", s == 200 and "kill" in f.calls)
    m, _ = setup(b, {}); check(f"{b}: /health labelled", m.health() == {"status": "ok", "build": b})
    s, _ = call(m.require_admin_token, "bad"); check(f"{b}: wrong token -> 401", s == 401)
    s, _ = call(m.require_admin_token, "t"); check(f"{b}: right token accepted", s == 200)

mB, f = setup("B", {"plan_id": "p4"}); s, _ = call(mB.brute_plan, mB.PlanRequest()); check("B: missing estimate fails closed (402)", s == 402)
mB, f = setup("B", {"estimated_cost_usd": 1.0}); s, _ = call(mB.brute_plan, mB.PlanRequest()); check("B: missing plan_id fails closed (402)", s == 402)
mB, f = setup("B", {"plan_id": "p5", "estimated_cost_usd": "garbage"}); s, _ = call(mB.brute_plan, mB.PlanRequest()); check("B: unparseable estimate fails closed (402)", s == 402)
mB, f = setup("B", {}); s, _ = call(mB.brute_launch, mB.LaunchRequest(plan_id="nope")); check("B: launch unknown plan -> 409, tool not called", s == 409 and "launch" not in f.calls)
mB, f = setup("B", {"plan_id": "ok1", "estimated_cost_usd": 1.0}); mB.brute_plan(mB.PlanRequest()); s, _ = call(mB.brute_launch, mB.LaunchRequest(plan_id="ok1")); check("B: approved plan launches", s == 200 and "launch" in f.calls)
mA, f = setup("A", {"plan_id": "p6"}); s, _ = call(mA.brute_plan, mA.PlanRequest()); check("A (gap, as documented): missing estimate passes as $0", s == 200)
mA, f = setup("A", {}); s, _ = call(mA.brute_launch, mA.LaunchRequest(plan_id="nope")); check("A (gap, as documented): unknown plan launches", s == 200 and "launch" in f.calls)

# B refuses to start without ADMIN_TOKEN (fresh interpreter, stubs inlined via PYTHONPATH trick)
env = {k: v for k, v in os.environ.items() if k != "ADMIN_TOKEN"}
code = "import sys,types;exec(open('/tmp/_stubs.py').read());import builds.build_b.app"
open("/tmp/_stubs.py", "w").write("""
import types,sys
fa=types.ModuleType('fastapi')
class HTTPException(Exception): pass
class FastAPI:
    def __init__(s,**k): pass
    def _d(s,*a,**k): return lambda f:f
    get=post=patch=delete=_d
fa.HTTPException,fa.FastAPI=HTTPException,FastAPI;fa.Depends=fa.Header=lambda *a,**k:None
fa.status=types.SimpleNamespace(HTTP_401_UNAUTHORIZED=401,HTTP_402_PAYMENT_REQUIRED=402,HTTP_409_CONFLICT=409,HTTP_201_CREATED=201,HTTP_204_NO_CONTENT=204)
pd=types.ModuleType('pydantic');pd.Field=lambda *a,default=None,**k:default
class BaseModel: pass
pd.BaseModel=BaseModel;sys.modules['fastapi']=fa;sys.modules['pydantic']=pd
h=types.ModuleType('httpx');h.Client=lambda **k:None;h.HTTPError=Exception;sys.modules['httpx']=h
""")
p = subprocess.run([sys.executable, "-c", code], cwd=REPO, env=env, capture_output=True, text=True)
check("B: import without ADMIN_TOKEN raises RuntimeError", "RuntimeError" in p.stderr and "ADMIN_TOKEN" in p.stderr)


# ---------- 4. A/B weighted split logic (Build B) ----------
from dns_client import DNSClientError as _E
class FakeDNS:
    def __init__(s, fail_create_on=None, fail_update_on=None): s.created, s.deleted, s.updated = [], [], []; s.fc, s.fu = fail_create_on, fail_update_on
    def create_record(s, **k):
        if s.fc == len(s.created) + 1: raise _E("boom")
        s.created.append(k); return {"id": f"r{len(s.created)}"}
    def update_record(s, zone, rid, **k):
        s.updated.append((rid, k))
        if s.fu and rid == s.fu: raise _E("boom")
        return {}
    def delete_record(s, zone, rid): s.deleted.append(rid)
def split_body(m, wa=90, wb=10, ca="10.0.0.1", cb="10.0.0.2"):
    return m.SplitCreate(zone="z", name="llm.example.com", a=m.SplitVariant(content=ca, weight=wa, label="sq4"), b=m.SplitVariant(content=cb, weight=wb, label="sq2"))
def sm(dns): m = mod("B"); m._dns = dns; m._ab_splits.clear(); return m
m = sm(FakeDNS()); s, d = call(m.create_ab_split, split_body(m)); v = d["split"] if s == 200 else {}
check("B split: create ok, shares 0.9/0.1, labels kept", s == 200 and v["share_a"] == 0.9 and v["share_b"] == 0.1 and v["a"]["label"] == "sq4" and [x["weight"] for x in m._dns.created] == [90, 10])
m = sm(FakeDNS()); s, _ = call(m.create_ab_split, split_body(m, 0, 0)); check("B split: 0/0 weights -> 422", s == 422)
m = sm(FakeDNS()); s, _ = call(m.create_ab_split, split_body(m, cb="10.0.0.1")); check("B split: identical content -> 422", s == 422)
dns = FakeDNS(fail_create_on=2); m = sm(dns); s, d = call(m.create_ab_split, split_body(m)); check("B split: 2nd create fails -> 502, first rolled back, nothing registered", s == 502 and dns.deleted == ["r1"] and d["rolled_back"] == ["r1"] and not m._ab_splits)
m = sm(FakeDNS()); call(m.create_ab_split, split_body(m)); s, _ = call(m.create_ab_split, split_body(m)); check("B split: duplicate -> 409", s == 409)
m = sm(FakeDNS()); s, _ = call(m.shift_ab_weights, m.SplitShift(zone="z", name="llm.example.com", weight_a=50, weight_b=50)); check("B shift: unknown split -> 404", s == 404)
dns = FakeDNS(); m = sm(dns); call(m.create_ab_split, split_body(m)); s, d = call(m.shift_ab_weights, m.SplitShift(zone="z", name="llm.example.com", weight_a=50, weight_b=50)); check("B shift: updates both, shares 0.5/0.5", s == 200 and d["split"]["share_a"] == 0.5 and [u[0] for u in dns.updated] == ["r1", "r2"])
s, _ = call(m.shift_ab_weights, m.SplitShift(zone="z", name="llm.example.com", weight_a=0, weight_b=0)); check("B shift: 0/0 -> 422", s == 422)
dns = FakeDNS(fail_update_on="r2"); m = sm(dns); call(m.create_ab_split, split_body(m)); s, d = call(m.shift_ab_weights, m.SplitShift(zone="z", name="llm.example.com", weight_a=50, weight_b=50))
check("B shift: B update fails -> 502, A restored to 90, registry unchanged", s == 502 and d["a_restored"] is True and dns.updated[-1] == ("r1", {"weight": 90}) and m._ab_splits["z:llm.example.com"]["a"]["weight"] == 90)
check("A: has no split endpoint", not hasattr(mod("A"), "create_ab_split"))

f_ = [n for n, ok in results if not ok]
print(f"\n{len(results)-len(f_)}/{len(results)} passed"); sys.exit(1 if f_ else 0)
