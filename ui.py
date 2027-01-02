r"""One page to drive the arm: live cameras, buttons, a sentence box and a stop button.

    .venv-win\Scripts\python.exe ui.py          (or double-click 控制台.cmd)
    ... --robot=cart                              the cart: head camera, driving buttons
    ... --fake                                    simulated motors, to try things without a robot

Starts tools/llm/arm_server.py if it is not running (working out which camera is
which first), then opens http://127.0.0.1:8770 in the browser. Buttons run the
skills in tools/llm/tool.py; the sentence box runs robot.py (Claude plans the
steps). One job at a time. STOP freezes the arm at once and ends the job.
"""
import collections
import importlib
import json
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools" / "llm"))
import ledger  # noqa: E402
import board  # noqa: E402
PY = sys.executable
ARM = "http://127.0.0.1:8765"
PORT = int(next((a.split("=")[1] for a in sys.argv if a.startswith("--port=")), 8770))
ROBOT = next((a.split("=")[1] for a in sys.argv if a.startswith("--robot=")), "desk")
FAKE = "--fake" in sys.argv
from palette import CUBES, ZH  # noqa: E402
COLOURS = [(c, zh, css) for c, (zh, css, _) in CUBES.items()]


def arm(path, body=None, timeout=5):
    req = urllib.request.Request(ARM + path, json.dumps(body or {}).encode(), method="POST")
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def arm_up():
    try:
        arm("/state", timeout=2); return True
    except Exception:
        return False


def start_arm():
    if arm_up():
        return
    more = ["--robot", ROBOT] + (["--fake"] if FAKE else [])
    if ROBOT == "desk" and not FAKE:                       # the cart's cameras are in robots/cart.json
        print("working out which camera is which ...", flush=True)
        subprocess.run([PY, "cams.py", "resolve"], cwd=ROOT)
        m = json.loads((ROOT / "camera_map.json").read_text())
        more += ["--top", str(m["top"]), "--wrist", str(m["wrist"])]
    (ROOT / "logs").mkdir(exist_ok=True)
    log = open(ROOT / "logs" / "arm_server.log", "w")
    subprocess.Popen([PY, "-u", "tools/llm/arm_server.py", *more],
                     cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(120):
        if arm_up():
            print("arm server ready", flush=True); return
        time.sleep(0.5)
    print("!! the arm server did not start: see logs/arm_server.log", flush=True)




def floor_map(w=1200, h=600):
    """The map roam.py keeps, as a PNG: always the same way up (the way the cart faced when the map was begun), the cart as an arrow,
    the places in places.json as numbers. Only reads files: nothing is asked of the robot."""
    import cv2
    import numpy as np
    f = ROOT / "figures/llm/roam.npz"; s = np.load(f); g, at = s["g"], s["at"]; n = len(g); cell = 5.                 # cm, as in roam.py
    j = f.with_name("places.json"); spots = [[*p["at"][:2], k] for k, p in json.loads(j.read_text(encoding="utf-8")).items()] if j.exists() else []
    of = lambda x, y: np.array([x, y]) / cell + n / 2                                                                 # cm -> cell
    k = np.vstack([np.argwhere(g > 0), [of(*p[:2]) for p in [at, *spots]]]); lo, hi = k.min(0) - 8, k.max(0) + 9; mid = (lo + hi) / 2
    px = min(h / (hi - lo)[0], w / (hi - lo)[1], 12.); to = lambda c: (int(w / 2 - (c[1] - mid[1]) * px), int(h / 2 - (c[0] - mid[0]) * px))
    v, u = np.mgrid[0:h, 0:w]; a, b = np.floor(mid[0] - (v - h / 2) / px).astype(int), np.floor(mid[1] - (u - w / 2) / px).astype(int); ok = (a >= 0) & (a < n) & (b >= 0) & (b < n)
    im = np.array([[58, 50, 46], [238, 234, 230], [70, 70, 225]], np.uint8)[np.where(ok, g[a.clip(0, n - 1), b.clip(0, n - 1)], 0)]
    for i, p in enumerate(spots, 1):
        c = to(of(*p[:2])); cv2.circle(im, c, 11, (40, 140, 30), -1, cv2.LINE_AA); cv2.putText(im, p[2] if p[2].isascii() else str(i), (c[0] + 14, c[1] + 6), 0, .6, (40, 140, 30), 2, cv2.LINE_AA)
    t = np.radians(at[2]); d, e = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)])                 # ahead, left
    box = np.array([to(of(*(at[:2] + d * x + e * y))) for x, y in ((14, 32), (14, -32), (-20, -32), (-20, 32))]); cv2.polylines(im, [box], True, (200, 110, 20), 3, cv2.LINE_AA)
    cv2.arrowedLine(im, to(of(*at[:2])), to(of(*(at[:2] + d * 55))), (200, 110, 20), 4, cv2.LINE_AA, tipLength=.35)
    m = int(100 / cell * px); cv2.line(im, (w - 30 - m, h - 25), (w - 30, h - 25), (255, 255, 255), 3); cv2.putText(im, "1 m", (w - 30 - m, h - 35), 0, .6, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.putText(im, time.strftime("%m-%d %H:%M", time.localtime(f.stat().st_mtime)), (20, h - 20), 0, .6, (255, 255, 255), 1, cv2.LINE_AA)
    return cv2.imencode(".png", im)[1].tobytes()


def readable(line):
    """A skill's JSON result as one line a person can read; anything else unchanged."""
    try:
        d = json.loads(line)
    except ValueError:
        return line
    if not isinstance(d, dict) or "ok" not in d:
        return line
    sc = d.get("scene") or {}
    where = lambda w: "、".join(ZH.get(c, c) + (f"(第{p['level'] + 1}层)" if p.get("level") else "") for c, p in sc.items() if p["where"] == w) or "无"
    head = ("✅ " if d["ok"] else "❌ ") + d.get("said", "")
    tail = f"（{d['seconds']} 秒）" if d.get("seconds") is not None else ""
    return head + tail + (f"\n   碗里：{where('bowl')}　桌上：{where('table')}" if sc else "")


class Job:
    def __init__(self):
        self.p, self.title, self.lines, self.started, self.code = None, "", collections.deque(maxlen=400), 0.0, None
        self.lock = threading.Lock()

    def busy(self):
        return self.p is not None and self.p.poll() is None

    def run(self, title, cmd):
        with self.lock:
            if self.busy():
                return False
            self.title, self.started, self.code = title, time.time(), None
            self.lines.clear(); self.lines.append(f"▶ {title}")
            self.p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                      text=True, encoding="utf-8", errors="replace", env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
            threading.Thread(target=self.pump, daemon=True).start()
            return True

    def pump(self):
        for line in self.p.stdout:
            line = line.rstrip()
            if not line or "WARN" in line or "triton" in line:
                continue
            if line.startswith(("Traceback", "  File ", "    ")) or set(line.strip()) <= set("~^ "):
                continue                                   # a crash: keep only its last line
            if "frozen:" in line and "stop command" in line:
                line = "■ 已按停止键，机械臂锁住了"
            self.lines.append(readable(line))
        self.code = self.p.wait()
        self.lines.append(f"■ 结束（{time.time() - self.started:.0f} 秒）" + ("" if self.code == 0 else f"，退出码 {self.code}"))

    def cancel(self):
        if self.busy():
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.p.pid)], capture_output=True)
            self.lines.append("■ 已中止")
        (ROOT / "tools" / "llm" / "tool.lock").unlink(missing_ok=True)


job = Job()


def bot(*args):
    return [PY, "-u", "tools/llm/tool.py", *args]


ACTIONS = {
    "look": ("看一眼", bot("look")),
    "all_out": ("全部拿出来", bot("all_out")),
    "all_in": ("全部放进碗里", bot("all_in")),
    "spread": ("把碗里的拨散", bot("spread")),
    "home": ("归位", bot("home")),
    "around": ("左中右各看一眼", bot("around")),
    "put_in": ("把桌上的方块放进碗里", bot("put_in")),
    "take_out": ("把碗里的方块拿出来", bot("take_out")),
}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, kind="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            return self.send(200, PAGE, "text/html; charset=utf-8")
        if self.path.startswith("/frame/map"):             # drawn here, from the file roam.py writes
            try:
                return self.send(200, floor_map(), "image/png")
            except Exception:                              # no map yet, or just being written
                return self.send(404, b"", "image/png")
        if self.path.startswith("/frame/"):
            try:
                data = urllib.request.urlopen(ARM + self.path.split("?")[0] + "?small", timeout=3).read()
                return self.send(200, data, "image/jpeg")
            except Exception:
                return self.send(404, b"", "image/jpeg")
        if self.path == "/board":
            try:
                importlib.reload(board)                    # board.py changes show without restarting the console
                return self.send(200, board.board())
            except Exception as x:
                return self.send(200, {"error": str(x)})
        if self.path == "/status":
            try:
                s = arm("/state", timeout=2)
            except Exception:
                s = None
            return self.send(200, {"arm": s, "busy": job.busy(), "title": job.title, "lines": list(job.lines)[-80:],
                                   "seconds": round(time.time() - job.started) if job.busy() else None})
        self.send(404, {})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0); b = json.loads(self.rfile.read(n) or b"{}")
        if self.path == "/stop":                           # never waits: the arm freezes first, then the job ends
            try:
                arm("/stop")
            except Exception:
                pass
            ledger.record("event", what="stop pressed", job=job.title if job.busy() else None)
            job.cancel(); return self.send(200, {"ok": True})
        if self.path == "/hold":                           # a held driving button, repeated by the page
            try:
                return self.send(200, {"ok": not job.busy() and arm("/hold", b, timeout=2)["result"] == "ok"})
            except Exception:
                return self.send(200, {"ok": False})
        if self.path == "/resume":
            try:
                arm("/resume")
            except Exception:
                pass
            if ROBOT.startswith("cart_arm"):
                threading.Thread(target=lambda: arm("/home", timeout=60), daemon=True).start(); return self.send(200, {"ok": True})
            ok = job.run("恢复并归位", bot("home")); return self.send(200, {"ok": ok})
        if self.path == "/run":
            kind = b.get("kind")
            if ROBOT == "cart_arms" and kind == "head":      # the head turns by itself, no program needed: to a place (pan, tilt) or a step from where it is (dp, dt)
                try:
                    if job.busy():
                        return self.send(200, {"ok": False, "why": "上一个任务还没做完"})
                    c = arm("/state")["cart"]
                    if c["frozen"]:
                        return self.send(200, {"ok": False, "why": "小车停住了，先点「停止后恢复」"})
                    to = {"pan": float(b.get("pan", c["pan"] + b.get("dp", 0))), "tilt": float(b.get("tilt", c["tilt"] + b.get("dt", 0)))}
                except Exception:
                    return self.send(200, {"ok": False, "why": "控制服务没连上"})
                threading.Thread(target=lambda: arm("/head", to, timeout=40), daemon=True).start(); return self.send(200, {"ok": True})
            if ROBOT.startswith("cart_arm") and kind not in ("say", "look", "home", "put_in", "take_out", "stack", "shapes"):   # the others are measured for the desk
                return self.send(200, {"ok": False, "why": "小车上还不会这个，现在只能用下面那几个按钮"})
            if kind == "say":
                text = (b.get("text") or "").strip()
                if not text:
                    return self.send(200, {"ok": False, "why": "先写一句话"})
                ok = job.run(f"「{text}」", [PY, "-u", "robot.py", text])
            elif kind == "move":
                c, dest = b["colour"], b["dest"]
                name = dict((e, z) for e, z, _ in COLOURS)[c]
                ok = job.run(f"{name}色 → {'桌上' if dest == 'table' else '碗里'}", bot("move", c, dest))
            elif kind == "head":
                ok = job.run("转头", bot("look", str(float(b["pan"])), str(float(b["tilt"]))))
            elif kind in ACTIONS:
                if ROBOT == "cart_arms" and kind in ("put_in", "take_out", "stack", "shapes") and not job.busy():      # what the hands know about the table was measured with the head this way
                    try:
                        r = arm("/head", {"pan": 0, "tilt": 38}, timeout=40)["result"]
                    except Exception:
                        r = "no answer"
                    if r != "ok":
                        return self.send(200, {"ok": False, "why": "头没能转回看桌面的位置：" + r})
                title, cmd = ACTIONS[kind]; ok = job.run(title, cmd)
            else:
                return self.send(400, {"ok": False})
            return self.send(200, {"ok": ok, "why": "" if ok else "上一个任务还没做完"})
        self.send(404, {})


PAGE = """<!doctype html><html lang="zh"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>机械臂控制台</title><style>
:root{--bg:#f4f6fa;--bg2:#eef2f7;--card:#ffffff;--card2:#ffffff;--ink:#172033;--ink2:#374151;--mut:#64748b;--dim:#94a3b8;
 --line:rgba(15,23,42,.08);--line2:rgba(15,23,42,.15);--acc:#3b6ef5;--acc2:#2557e0;
 --green:#16a34a;--amber:#d97706;--red:#dc2626;--radius:14px;
 --font:"PingFang SC","Microsoft YaHei UI","Microsoft YaHei","Noto Sans CJK SC","Source Han Sans SC",system-ui,-apple-system,"Segoe UI",sans-serif}
*{box-sizing:border-box}html{color-scheme:light;font-size:14px}
body{margin:0;zoom:.9;font:14px/1.55 var(--font);color:var(--ink);background:var(--bg);min-height:100vh;
 background-image:radial-gradient(1200px 520px at 12% -10%,rgba(59,110,245,.07),transparent 60%),radial-gradient(900px 480px at 100% 0,rgba(22,163,74,.05),transparent 60%);
 background-attachment:fixed;-webkit-font-smoothing:antialiased;font-variant-numeric:tabular-nums}
::selection{background:rgba(59,110,245,.2)}
::-webkit-scrollbar{width:8px;height:8px}::-webkit-scrollbar-thumb{background:rgba(15,23,42,.16);border-radius:8px}::-webkit-scrollbar-track{background:transparent}
/* ---------- header ---------- */
header{position:sticky;top:0;z-index:5;display:flex;align-items:center;gap:20px;padding:12px 32px;
 background:rgba(255,255,255,.86);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);border-bottom:1px solid var(--line)}
.brand{display:flex;align-items:center;gap:14px;flex:1;min-width:0}
.logo{width:38px;height:38px;border-radius:11px;display:grid;place-items:center;flex:none;
 background:linear-gradient(145deg,#eaf0ff,#dbe5ff);border:1px solid rgba(59,110,245,.25);box-shadow:0 4px 12px rgba(59,110,245,.12)}
h1{font-size:18px;margin:0;font-weight:650;letter-spacing:.02em;white-space:nowrap}
.sub{font-size:11.5px;color:var(--mut);letter-spacing:.06em;margin-top:1px}
.statebox{display:flex;align-items:center;gap:10px;padding:7px 14px;border-radius:999px;background:var(--bg2);border:1px solid var(--line);max-width:52vw;min-width:0}
.live{--c:var(--green);width:9px;height:9px;border-radius:50%;flex:none;background:var(--c);box-shadow:0 0 0 4px color-mix(in srgb,var(--c) 22%,transparent)}
body:has(#go:disabled) .live{--c:var(--acc)}
body:has(#banner[style*="block"]) .live{--c:var(--red)}
#state{color:var(--ink2);font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#stop{display:inline-flex;align-items:center;gap:10px;flex:none;color:#fff;border:0;border-radius:14px;padding:14px 38px;
 font:700 19px/1 var(--font);letter-spacing:.12em;cursor:pointer;
 background:linear-gradient(180deg,#ff5a4f,#d92a1e);
 box-shadow:0 0 0 1px rgba(255,120,110,.55) inset,0 0 0 4px rgba(240,82,74,.18),0 10px 28px rgba(230,50,40,.45);transition:transform .08s,filter .12s}
#stop:hover{filter:brightness(1.08)}#stop:active{transform:scale(.97)}
#banner{display:none;width:min(1656px,calc(100% - 64px));margin:18px auto 0;padding:14px 20px 14px 52px;border-radius:14px;position:relative;
 background:#fef2f2;border:1px solid rgba(220,38,38,.35);color:#991b1b;font-weight:600}
#banner::before{content:"!";position:absolute;left:18px;top:50%;transform:translateY(-50%);width:22px;height:22px;border-radius:50%;
 background:var(--red);color:#fff;display:grid;place-items:center;font-size:14px;font-weight:800}
.wrap{max-width:1720px;margin:auto;padding:0 32px}
.eyebrow{display:flex;align-items:center;gap:10px;margin:22px 0 10px;font-size:12px;letter-spacing:.16em;color:var(--dim);font-weight:600}
.eyebrow::after{content:"";flex:1;height:1px;background:linear-gradient(90deg,var(--line2),transparent)}
/* ---------- cards ---------- */
.card{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:18px 20px;
 box-shadow:0 2px 10px rgba(15,23,42,.04),0 1px 2px rgba(15,23,42,.03)}
h2{display:flex;align-items:center;gap:9px;font-size:13.5px;margin:0 0 14px;color:var(--ink2);font-weight:600;letter-spacing:.04em}
h2::before{content:"";width:4px;height:14px;border-radius:2px;background:var(--acc);opacity:.85}
.mut{color:var(--mut);font-size:12.5px}
/* ---------- progress board ---------- */
.board{display:grid;grid-template-columns:1.1fr .95fr 1.25fr 1.2fr;gap:18px;align-items:stretch}
@media(max-width:1300px){.board{grid-template-columns:1fr 1fr}}
@media(max-width:700px){.board{grid-template-columns:1fr}}
#now{font-size:16px;font-weight:650;color:var(--ink);line-height:1.5;padding-left:20px;position:relative}
#now::before{content:"";position:absolute;left:2px;top:.55em;width:8px;height:8px;border-radius:50%;background:var(--green);box-shadow:0 0 0 4px rgba(60,207,122,.16)}
#next{list-style:none;counter-reset:n;margin:0;padding:0}
#next li{counter-increment:n;position:relative;padding:7px 0 7px 32px;color:var(--ink2);border-top:1px solid var(--line)}
#next li:first-child{border-top:0}
#next li::before{content:counter(n);position:absolute;left:0;top:8px;width:21px;height:21px;border-radius:7px;display:grid;place-items:center;
 font-size:11.5px;font-weight:700;color:var(--acc2);background:rgba(91,140,255,.12);border:1px solid rgba(91,140,255,.25)}
#upd{margin-top:12px;font-size:12px;color:var(--dim)}
#needs{margin:0;padding:0;list-style:none}
#needs li{padding:9px 0;border-top:1px solid var(--line)}#needs li:first-child{border-top:0;padding-top:0}
#needcard:not(.need) #needs .mut{display:flex;align-items:center;gap:8px;color:var(--mut);font-size:13.5px}
#needcard:not(.need) #needs .mut::before{content:"\\2713";width:22px;height:22px;border-radius:50%;display:grid;place-items:center;font-size:12px;
 color:var(--green);background:rgba(60,207,122,.12);border:1px solid rgba(60,207,122,.3)}
.need{background:linear-gradient(180deg,#fffbeb,#fffdf5);border:1.5px solid rgba(217,119,6,.65);
 box-shadow:0 0 0 4px rgba(217,119,6,.1),0 10px 28px rgba(217,119,6,.12)}
.need h2{color:#b45309;font-size:15px}
.need h2::before{content:"!";width:20px;height:20px;border-radius:50%;background:var(--amber);color:#fff;display:grid;place-items:center;
 font-size:13px;font-weight:900;opacity:1;animation:ping 1.6s ease-out infinite}
@keyframes ping{0%{box-shadow:0 0 0 0 rgba(217,119,6,.5)}100%{box-shadow:0 0 0 10px rgba(217,119,6,0)}}
.need #needs li{font-weight:650;color:#78350f;font-size:14.5px;border-top-color:rgba(217,119,6,.2)}
.need #needs li .mut{font-weight:400;color:#92400e}
.stats{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.tile{background:var(--bg2);border:1px solid var(--line);border-radius:12px;padding:12px 14px 13px;min-width:0}
.tl{font-size:12px;color:var(--mut);letter-spacing:.04em}
.tv{font-size:26px;font-weight:700;line-height:1.25;color:var(--ink);letter-spacing:-.01em}
.tv small{font-size:13px;font-weight:500;color:var(--mut);margin-left:3px;letter-spacing:0}
.tv.none{font-size:16px;color:var(--dim);font-weight:500;line-height:1.95}
.ts{font-size:11.5px;color:var(--mut);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.bar{position:relative;height:4px;border-radius:4px;background:rgba(15,23,42,.08);margin-top:9px;overflow:hidden}
.bar i{position:absolute;top:0;bottom:0;border-radius:4px}
.bar .rng{background:rgba(122,162,255,.28)}
.bar .val{left:0;background:linear-gradient(90deg,#4b7bf0,var(--acc2));box-shadow:0 0 10px rgba(91,140,255,.5)}
.rhead{margin:16px 0 6px;font-size:12px;color:var(--dim);letter-spacing:.1em}
.recent{list-style:none;margin:0;padding:0}
.recent li{display:flex;gap:9px;padding:6px 0;border-top:1px solid var(--line);font-size:12.5px;color:var(--ink2);line-height:1.5}
.recent li:first-child{border-top:0}
.recent .mk{flex:none;width:18px;height:18px;border-radius:5px;display:grid;place-items:center;font-size:11px;font-weight:800;margin-top:1px}
.recent .ok{color:var(--green);background:rgba(60,207,122,.12)}.recent .bad{color:var(--red);background:rgba(240,82,74,.12)}
.recent .rt{color:var(--dim);margin-right:6px}.recent .sd{color:var(--mut)}
.ok{color:var(--green)}.bad{color:var(--red)}
#probs{max-height:390px;overflow:auto;margin-right:-8px;padding-right:8px}
#probs>div{padding:10px 0;border-top:1px solid var(--line);color:var(--ink);font-size:13.5px;line-height:1.55}
#probs>div:first-child{border-top:0;padding-top:0}
#probs .mut{margin-top:3px;line-height:1.55}
.tier{display:inline-block;font-size:11px;font-weight:700;border-radius:6px;padding:0 7px;margin-right:8px;line-height:19px;vertical-align:1px;border:1px solid transparent}
.t大{background:rgba(220,38,38,.09);color:#b91c1c;border-color:rgba(220,38,38,.25)}
.t中{background:rgba(217,119,6,.1);color:#b45309;border-color:rgba(217,119,6,.25)}
.t小{background:rgba(59,110,245,.1);color:#1d4ed8;border-color:rgba(59,110,245,.25)}
#goal:empty{display:none}#goal{margin-top:14px;padding-top:12px;border-top:1px dashed var(--line2);color:var(--mut);font-size:12.5px}
/* ---------- main ---------- */
main{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:18px;align-items:start;padding-bottom:40px}
@media(max-width:1000px){main{grid-template-columns:1fr}}
section>.card+.card{margin-top:18px}
.cams{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.cam{position:relative;margin:0;border-radius:12px;overflow:hidden;background:#05070b;border:1px solid var(--line2);
 box-shadow:0 0 0 1px rgba(0,0,0,.5),0 10px 26px rgba(0,0,0,.45)}
.cam img{display:block;width:100%;aspect-ratio:4/3;object-fit:cover;background:radial-gradient(circle at 50% 45%,#141a27,#06080d)}
#map{aspect-ratio:2/1}.cam:has(#map){grid-column:1/-1}
.cam figcaption{position:absolute;left:10px;top:10px;display:flex;align-items:center;gap:7px;padding:4px 10px 4px 9px;border-radius:999px;
 font-size:12px;font-weight:600;color:#eef1f7;background:rgba(8,10,16,.62);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);border:1px solid rgba(255,255,255,.12)}
.cam figcaption::before{content:"";width:7px;height:7px;border-radius:50%;background:var(--red);box-shadow:0 0 6px rgba(240,82,74,.9)}
#log{background:#f8fafc;color:#1e293b;border:1px solid var(--line2);border-radius:12px;padding:14px 16px;height:360px;overflow:auto;
 font:12.5px/1.65 "Cascadia Mono",Consolas,"Microsoft YaHei UI",monospace;white-space:pre-wrap;margin:0}
button{font:inherit;color:var(--ink);background:var(--bg2);border:1px solid var(--line2);border-radius:10px;padding:9px 15px;cursor:pointer;
 transition:background .12s,border-color .12s,color .12s}
button:hover{background:#e2e8f0;border-color:rgba(15,23,42,.25)}
button:active{transform:translateY(1px)}
button:disabled{opacity:.42;cursor:not-allowed;transform:none}
button:disabled:hover{background:var(--bg2);border-color:var(--line2)}
.row{display:flex;gap:8px;flex-wrap:wrap}
.say{display:flex;gap:10px}
.say input{flex:1;min-width:0;font:inherit;font-size:14.5px;color:var(--ink);padding:11px 15px;background:#ffffff;border:1px solid var(--line2);border-radius:12px;outline:none;transition:border-color .12s,box-shadow .12s}
.say input::placeholder{color:var(--dim)}
.say input:focus{border-color:rgba(91,140,255,.7);box-shadow:0 0 0 4px rgba(91,140,255,.16)}
#go{padding:0 26px;font-weight:650;color:#fff;border:0;background:linear-gradient(180deg,#6e98ff,#4775ec);box-shadow:0 6px 18px rgba(71,117,236,.35)}
#go:hover{filter:brightness(1.08)}
.chips{margin-top:12px}
.chips button{font-size:12.5px;padding:5px 12px;border-radius:999px;color:var(--mut);background:transparent;border-color:var(--line2)}
.chips button:hover{color:var(--ink);border-color:rgba(91,140,255,.5);background:rgba(91,140,255,.08)}
#cubes{display:grid;grid-template-columns:1fr 1fr;gap:8px 12px;width:100%}#cubes tbody{display:contents}
@media(max-width:1500px){#cubes{grid-template-columns:1fr}}
#cubes tr{display:flex;align-items:center;gap:10px;padding:7px 8px 7px 12px;border-radius:12px;background:var(--bg2);border:1px solid var(--line)}
#cubes td{padding:0}#cubes td:first-child{flex:1;font-weight:650;white-space:nowrap}
#cubes td:last-child{display:flex;gap:6px}
#cubes .b{padding:6px 12px;font-size:13px}
.dot{display:inline-block;width:14px;height:14px;border-radius:4px;margin-right:9px;vertical-align:-2px;box-shadow:0 0 0 1px rgba(255,255,255,.18) inset,0 0 10px rgba(255,255,255,.08)}
.acts{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.acts button{padding:12px 10px}
.acts .warn{color:#b45309;border-color:rgba(217,119,6,.35);background:rgba(217,119,6,.08)}
.acts .warn:hover{background:rgba(217,119,6,.15);border-color:rgba(217,119,6,.55)}
.hint{display:flex;gap:8px;align-items:flex-start;color:var(--mut);font-size:12.5px;margin-top:14px;padding:10px 12px;border-radius:10px;background:var(--bg2);border:1px solid var(--line)}
.hint::before{content:"i";flex:none;width:16px;height:16px;border-radius:50%;display:grid;place-items:center;font:700 10.5px/1 Georgia,serif;color:var(--acc2);border:1px solid rgba(122,162,255,.5);margin-top:2px}
@media(max-width:900px){header{padding:12px 16px;gap:12px;flex-wrap:wrap}.wrap{padding:0 16px}.statebox{order:3;max-width:none;flex-basis:100%}#banner{width:calc(100% - 32px)}.sub{display:none}}
</style></head><body>
<header>
<div class="brand"><div class="logo"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#2557e0" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 21h9"/><path d="M8.5 21v-4"/><circle cx="8.5" cy="15" r="2"/><path d="M9.8 13.6 14 8.5"/><circle cx="15" cy="7.3" r="1.6"/><path d="M16.4 6.6 20 6"/><path d="M20 6l-.6 3.2M20 6l1.8 2.6"/></svg></div>
<div><h1>SO-101 机械臂控制台</h1><div class="sub">ROBOT ARM CONSOLE</div></div></div>
<div class="statebox"><span class="live"></span><span id="state">连接中…</span></div>
<button id="stop" onclick="stopNow()">■ 停止</button></header>
<div id="banner"></div>
<div class="wrap">
<div class="eyebrow">进度</div>
<div class="board">
<div class="card"><h2>正在做</h2><div id="live"></div><div id="step" class="mut" style="margin-top:8px;font-size:15px"></div><div class="mut" style="margin-top:12px;font-size:13px">计划：<span id="now"></span></div><div id="storyhead" class="mut" style="margin-top:10px;font-size:13px"></div><ul id="story" style="max-height:260px;overflow:auto;margin:6px 0 0;padding:0 0 0 14px;list-style:none;border-left:2px solid var(--acc);font-size:14px;line-height:1.6"></ul><h2 style="margin-top:20px">接下来</h2><ol id="next"></ol><div class="mut" id="upd"></div></div>
<div class="card" id="needcard"><h2>需要你</h2><ul id="needs"></ul></div>
<div class="card"><h2>今天</h2><div id="today"></div></div>
<div class="card"><h2>Issues（ISSUES.md）</h2><div id="probs"></div><div class="mut" id="goal"></div></div>
</div>
<div class="eyebrow">控制</div>
<main>
<section><div class="card"><div class="cams">
%CAMS%</div></div>
<div class="card"><h2>运行记录</h2><pre id="log">（还没有任务）</pre></div></section>
<section>
<div class="card"><h2>说一句话（Claude 来安排步骤，每条几分钟）</h2>
<div class="say"><input id="text" placeholder="比如：把红色和蓝色的放进碗里" onkeydown="if(event.key==='Enter')say()"><button id="go" onclick="say()">执行</button></div>
<div class="row chips">
<button onclick="fill('把所有方块放进碗里')">把所有方块放进碗里</button><button onclick="fill('清空碗')">清空碗</button>
<button onclick="fill('把红色的拿出来')">把红色的拿出来</button><button onclick="fill('把肉色放到蓝色上面')">把肉色放到蓝色上面（还不稳）</button></div></div>
%CARD%
<div class="card"><h2>常用</h2><div class="row acts">
%ACTS%<button onclick="act('look')">看一眼</button><button onclick="act('home')">归位</button>
<button class="warn" onclick="resume()">停止后恢复</button></div>
<div class="hint">同一时间只做一件事；运行中其他按钮会变灰。手别伸进工作区。</div></div>
</section></main>
</div>
<script>
const C=%COLOURS%;
const T=document.getElementById('cubes');
if(T)C.forEach(([e,z,col])=>{T.insertAdjacentHTML('beforeend',`<tr><td><span class="dot" style="background:${col}"></span>${z}</td>
<td><button class="b" onclick="mv('${e}','table')">拿到桌上</button> <button class="b" onclick="mv('${e}','bowl')">放进碗里</button></td></tr>`)});
const post=(p,b)=>fetch(p,{method:'POST',body:JSON.stringify(b||{})}).then(r=>r.json());
function say(){const t=document.getElementById('text').value;post('/run',{kind:'say',text:t}).then(r=>{if(!r.ok)alert(r.why)})}
function fill(t){document.getElementById('text').value=t}
function mv(c,d){post('/run',{kind:'move',colour:c,dest:d}).then(r=>{if(!r.ok)alert(r.why)})}
function act(k){post('/run',{kind:k}).then(r=>{if(!r.ok)alert(r.why)})}
function stopNow(){post('/stop')}
function resume(){post('/resume')}
let busy=false,held=null;
function hold(x,t){letgo();const go=()=>post('/hold',{x:x,turn:t}).then(r=>{if(!r.ok)letgo()});go();held=setInterval(go,200)}
function letgo(){if(held){clearInterval(held);held=null;post('/hold',{x:0,turn:0})}}
document.querySelectorAll('[data-hold]').forEach(b=>{const [x,t]=b.dataset.hold.split(',').map(Number);b.onpointerdown=()=>hold(x,t)});
['pointerup','pointercancel','blur'].forEach(e=>window.addEventListener(e,letgo));
function head(p,t){post('/run',{kind:'head',pan:p,tilt:t}).then(r=>{if(!r.ok)alert(r.why)})}
function turn(p,t){post('/run',{kind:'head',dp:p,dt:t}).then(r=>{if(!r.ok)alert(r.why)})}
function tick(){fetch('/status').then(r=>r.json()).then(s=>{
 busy=s.busy;document.querySelectorAll('section button').forEach(b=>b.disabled=busy);
 const a=s.arm,st=document.getElementById('state'),bn=document.getElementById('banner');
 if(!a){st.textContent='控制服务没连上';bn.style.display='block';bn.textContent='控制服务没有运行。关掉这个页面，重新双击「控制台.cmd」。'}
 else{const tm=(a.temp||[]).length?` · 电机最高 ${Math.max(...a.temp)}°C`:'';
  const V=window.LIVE||{};   // commands from a test script run outside this page count too, and so do its rests
  st.textContent=(s.busy?`正在做：${s.title}（${s.seconds}s）`:V.command?`在执行：${V.command.say}`:V.story?`进行中 · ${V.story.now}`:V.rest?`休息中，${V.rest.until} 接着测`:'空闲')+` · 夹爪 ${a.gripper}`+tm;
  if(a.frozen){bn.style.display='block';bn.textContent='机械臂已停住：'+a.event+'。检查没问题后点「停止后恢复」。'}else bn.style.display='none'}
 const L=document.getElementById('log');const atEnd=L.scrollTop+L.clientHeight>=L.scrollHeight-20;
 L.textContent=s.lines.length?s.lines.join('\\n'):'（还没有任务）';if(atEnd)L.scrollTop=L.scrollHeight;
}).catch(()=>{document.getElementById('state').textContent='页面后台没响应'})}
const fetching={};
function cams(){if(document.hidden)return;%CAMLIST%.forEach(n=>{if(fetching[n])return;fetching[n]=1;const i=new Image();i.onerror=()=>fetching[n]=0;i.onload=()=>{fetching[n]=0;document.getElementById(n).src=i.src};i.src='/frame/'+n+'?'+Date.now()})}
const pc=(k,n,lo,hi)=>n?`${k}/${n}（${Math.round(100*k/n)}%，区间 ${Math.round(100*lo)}–${Math.round(100*hi)}%）`:'还没有';
const tile=(lab,k,n,lo,hi)=>{const p=n?Math.round(100*k/n):0;return `<div class="tile" title="${lab}：${pc(k,n,lo,hi)}"><div class="tl">${lab}</div>`+
 (n?`<div class="tv">${p}<small>%</small></div><div class="ts">${k}/${n} · 区间 ${Math.round(100*lo)}–${Math.round(100*hi)}%</div>`:`<div class="tv none">还没有</div><div class="ts">&nbsp;</div>`)+
 `<div class="bar">`+(n?`<i class="rng" style="left:${100*lo}%;width:${100*(hi-lo)}%"></i>`:'')+`<i class="val" style="width:${p}%"></i></div></div>`};
function brd(){fetch('/board').then(r=>r.json()).then(b=>{if(b.error)return;
 const a=b.agenda||{};document.getElementById('now').textContent=a.now||'（没写）';
 const S=b.story,sh=document.getElementById('storyhead'),sl=document.getElementById('story');
 if(S){sh.textContent=`过程 · ${Math.floor(S.seconds/60)} 分 ${S.seconds%60} 秒`+(S.done?' · 已结束':` · ${S.now}`+(S.idle>20?`，停了 ${S.idle} 秒`:''));
  const end=sl.scrollTop+sl.clientHeight>=sl.scrollHeight-30;sl.replaceChildren(...S.events.map(e=>{const d=document.createElement('li');d.textContent=e.x;d.title=e.t;d.style.marginBottom=e.k==='say'?'2px':'6px';if(e.k==='do'){d.className='mut';d.style.fontSize='13px'}if(e.k==='bad')d.style.color='var(--red)';if(e.k==='ok')d.style.color='var(--green)';return d}));if(end)sl.scrollTop=sl.scrollHeight}
 else{sh.textContent='';sl.replaceChildren()}
 const L=b.live||{},C=L.command,M=L.llm;let h='';window.LIVE=L;L.story=S&&!S.done?S:null;
 if(M)h+=`<div>语言模型在做：${M.task||''}<span class="mut">（${M.seconds}s，已发 ${M.n||0} 条命令）</span></div>`+(M.goal?`<div class="mut">目标：${M.goal}</div>`:'')+(M.said&&!C?`<div class="mut">刚说：${M.said}</div>`:'');
 if(C)h+=`<div>手臂在执行：${C.say}<span class="mut">（${C.seconds}s · ${C.cmd}）</span></div>`;
 else if(L.rest)h+=`<div>⏸ 休息中（没停）：${L.rest.why}</div><div class="mut">${L.rest.until} 接着测，还剩约 ${L.rest.left} 分钟</div>`;
 document.getElementById('live').innerHTML=h||(L.story?'':'<span class="mut">空闲：没有命令在运行</span>');
 document.getElementById('step').textContent=C&&C.step?('这一步：'+C.step):'';
 document.getElementById('next').innerHTML=(a.next||[]).map(x=>`<li>${x}</li>`).join('');
 document.getElementById('upd').textContent=a.updated?('更新于 '+a.updated):'';
 const N=b.needs||[];document.getElementById('needs').innerHTML=N.length?N.map(n=>`<li>${n.what} <span class="mut">${n.since||''}</span></li>`).join(''):'<span class="mut">没有，一切正常</span>';
 document.getElementById('needcard').classList.toggle('need',N.length>0);
 const t=b.today;const [gk,gn,gl,gh]=t.grasp,[ok,on,ol,oh]=t.place_on;
 document.getElementById('today').innerHTML=`<div class="stats"><div class="tile"><div class="tl">任务</div><div class="tv">${t.tasks}<small>个</small></div></div>`+
  (t.median_move_s?`<div class="tile"><div class="tl">每块中位用时</div><div class="tv">${t.median_move_s}<small>秒</small></div></div>`:'')+
  tile('抓取',gk,gn,gl,gh)+tile('放到另一块上',ok,on,ol,oh)+`</div>`+
  `<div class="rhead">最近：</div><ul class="recent">`+t.recent.slice(0,5).map(r=>`<li><span class="mk ${r.ok?'ok':'bad'}">${r.ok?'✓':'✗'}</span><span><span class="rt">${r.when}</span>${r.cmd}${r.side&&r.side.length?'<span class="sd"> · '+r.side.join('，')+'</span>':''}</span></li>`).join('')+'</ul>';
 document.getElementById('probs').innerHTML=(b.problems||[]).filter(p=>p.tier!=='小'||!/已修/.test(p.status)).slice(0,8).map(p=>`<div><span class="tier t${p.tier}">${p.tier}</span>${p.title}<div class="mut">${p.status}</div></div>`).join('');
 document.getElementById('goal').textContent=b.goal?('目标顺序：'+b.goal):'';
}).catch(()=>{})}
setInterval(tick,1000);setInterval(cams,500);setInterval(brd,2000);tick();cams();brd();
</script></body></html>"""
CAMS = {"desk": {"top": "头顶相机", "wrist": "手腕相机"}, "cart": {"head": "头部相机", "left_wrist": "左手腕", "right_wrist": "右手腕"},
        "cart_arms": {"head": "头部相机", "depth": "深度图（越红越高）", "left_wrist": "左手腕", "right_wrist": "右手腕",
                      "map": "地图（白=能走，红=有东西，黑=没看过，蓝箭头=小车，绿=记住的东西）"},
        "cart_arm": {"head": "头部相机", "depth": "深度图（越红越高）", "wrist": "手腕相机（在用的手臂）", "other_wrist": "手腕相机（另一条手臂）"}}[ROBOT.replace("_2", "")]
CUBE_CARD = '<div class="card"><h2>单块（直接执行，最快）</h2><table id="cubes"></table></div>'
CUBE_ACTS = """<button onclick="act('all_out')">全部拿出来</button><button onclick="act('all_in')">全部放进碗里</button>
<button onclick="act('spread')">把碗里的拨散</button>"""
CART_ARM_ACTS = """<button onclick="act('take_out')">把方块拿出来</button><button onclick="act('put_in')">把方块放进碗里</button>
<button onclick="act('stack')">把方块叠起来</button><button onclick="act('shapes')">把形状块放进坑里</button>"""
DRIVE_CARD = """<div class="card"><h2>开车（按住才走，松手就停）</h2><div class="row acts">
<button data-hold="0,25">↶ 左转</button><button data-hold="0.1,0">↑ 前进</button><button data-hold="0,-25">↷ 右转</button>
<span></span><button data-hold="-0.1,0">↓ 后退</button><span></span></div>
<h2 style="margin-top:18px">头</h2><div class="row acts">
<button onclick="head(60,20)">看左边</button><button onclick="head(0,0)">看正前</button><button onclick="head(-60,20)">看右边</button>
<button onclick="head(0,45)">低头看地</button><button onclick="act('around')">左中右各看一眼</button></div></div>"""
on_cart = ROBOT == "cart"
if ROBOT == "cart_arms":
    DRIVE_CARD = DRIVE_CARD[:DRIVE_CARD.index('<h2 style="margin-top:18px">')] + """<h2 style="margin-top:18px">头部相机（点一下转 20 度）</h2><div class="row acts">
<button onclick="turn(20,0)">← 向左</button><button onclick="turn(0,-20)">↑ 抬头</button><button onclick="turn(-20,0)">→ 向右</button>
<button onclick="head(0,0)">看正前</button><button onclick="turn(0,20)">↓ 低头</button><button onclick="head(0,38)">看桌面</button></div></div>"""
for k, v in {"%COLOURS%": json.dumps(COLOURS, ensure_ascii=False), "%CAMLIST%": json.dumps(list(CAMS)),
             "%CAMS%": "".join(f'<figure class="cam"><img id="{n}" alt=""><figcaption>{z}</figcaption></figure>' for n, z in CAMS.items()),
             "%CARD%": DRIVE_CARD if on_cart or ROBOT == "cart_arms" else CUBE_CARD if ROBOT == "desk" else "", "%ACTS%": CUBE_ACTS if ROBOT == "desk" else "" if on_cart else CART_ARM_ACTS}.items():
    PAGE = PAGE.replace(k, v)
if on_cart:                                                # its sentences are about rooms, not cubes
    a, b = PAGE.index('<div class="row chips">'), PAGE.index(DRIVE_CARD)
    PAGE = PAGE[:a] + """<div class="row chips"><button onclick="fill('看看周围有什么')">看看周围有什么</button><button onclick="fill('开到冰箱前面')">开到冰箱前面</button></div></div>\n""" + PAGE[b:]
    PAGE = PAGE.replace("比如：把红色和蓝色的放进碗里", "比如：开到桌子旁边")


def main():
    start_arm()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    url = f"http://127.0.0.1:{PORT}"
    print(f"控制台：{url}   （关掉这个窗口就会停止）", flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
