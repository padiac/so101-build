r"""One page to drive the arm: live cameras, buttons, a sentence box and a stop button.

    .venv-win\Scripts\python.exe ui.py          (or double-click 控制台.cmd)

Starts tools/llm/arm_server.py if it is not running (working out which camera is
which first), then opens http://127.0.0.1:8770 in the browser. Buttons run the
skills in tools/llm/tool.py; the sentence box runs robot.py (Claude plans the
steps). One job at a time. STOP freezes the arm at once and ends the job.
"""
import collections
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
COLOURS = [("red", "红", "#e8453c"), ("yellow", "黄", "#e9b500"), ("green", "绿", "#2ea44f"),
           ("blue", "蓝", "#3b78e7"), ("purple", "紫", "#8b5cf6"), ("pink", "粉", "#ec7fa9")]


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
    print("working out which camera is which ...", flush=True)
    subprocess.run([PY, "cams.py", "resolve"], cwd=ROOT)
    m = json.loads((ROOT / "camera_map.json").read_text())
    (ROOT / "logs").mkdir(exist_ok=True)
    log = open(ROOT / "logs" / "arm_server.log", "w")
    subprocess.Popen([PY, "-u", "tools/llm/arm_server.py", "--port", "COM8", "--top", str(m["top"]), "--wrist", str(m["wrist"])],
                     cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(120):
        if arm_up():
            print("arm server ready", flush=True); return
        time.sleep(0.5)
    print("!! the arm server did not start: see logs/arm_server.log", flush=True)


ZH = {"red": "红", "yellow": "黄", "green": "绿", "blue": "蓝", "purple": "紫", "pink": "粉"}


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
    "all_out": ("全部拿出来", [PY, "-u", "tools/llm/cubes.py", "out", "all"]),
    "all_in": ("全部放进碗里", [PY, "-u", "tools/llm/cubes.py", "in", "all"]),
    "spread": ("把碗里的拨散", bot("spread")),
    "home": ("归位", bot("home")),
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
        if self.path.startswith("/frame/"):
            try:
                data = urllib.request.urlopen(ARM + self.path.split("?")[0], timeout=3).read()
                return self.send(200, data, "image/jpeg")
            except Exception:
                return self.send(404, b"", "image/jpeg")
        if self.path == "/board":
            try:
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
        if self.path == "/resume":
            try:
                arm("/resume")
            except Exception:
                pass
            ok = job.run("恢复并归位", bot("home")); return self.send(200, {"ok": ok})
        if self.path == "/run":
            kind = b.get("kind")
            if kind == "say":
                text = (b.get("text") or "").strip()
                if not text:
                    return self.send(200, {"ok": False, "why": "先写一句话"})
                ok = job.run(f"「{text}」", [PY, "-u", "robot.py", text])
            elif kind == "move":
                c, dest = b["colour"], b["dest"]
                name = dict((e, z) for e, z, _ in COLOURS)[c]
                ok = job.run(f"{name}色 → {'桌上' if dest == 'table' else '碗里'}", bot("move", c, dest))
            elif kind in ACTIONS:
                title, cmd = ACTIONS[kind]; ok = job.run(title, cmd)
            else:
                return self.send(400, {"ok": False})
            return self.send(200, {"ok": ok, "why": "" if ok else "上一个任务还没做完"})
        self.send(404, {})


PAGE = """<!doctype html><html lang="zh"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>机械臂控制台</title><style>
:root{--bg:#f6f5f2;--card:#fff;--ink:#1d1d1f;--mut:#6b6b70;--line:#e2e0db;--acc:#2f6fdf}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;background:var(--bg);color:var(--ink)}
header{display:flex;align-items:center;gap:12px;padding:12px 18px;background:var(--card);border-bottom:1px solid var(--line);position:sticky;top:0;z-index:2}
h1{font-size:17px;margin:0;flex:1}#state{color:var(--mut);font-size:13px}
#stop{background:#d93025;color:#fff;border:0;border-radius:10px;padding:12px 26px;font-size:17px;font-weight:700;cursor:pointer}
#stop:active{transform:scale(.97)}main{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:16px;padding:16px;max-width:1400px;margin:auto}
@media(max-width:900px){main{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px}
.cams{display:grid;grid-template-columns:1fr 1fr;gap:8px}.cams img{width:100%;border-radius:8px;background:#222;aspect-ratio:4/3;object-fit:cover}
.cams div{font-size:12px;color:var(--mut)}h2{font-size:14px;margin:0 0 10px;color:var(--mut);font-weight:600}
.row{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px}button{font:inherit;border:1px solid var(--line);background:#fff;border-radius:8px;padding:8px 12px;cursor:pointer}
button:hover{border-color:#bbb}button:disabled{opacity:.45;cursor:not-allowed}
.say{display:flex;gap:8px}.say input{flex:1;font:inherit;padding:10px 12px;border:1px solid var(--line);border-radius:8px}
.say button{background:var(--acc);color:#fff;border-color:var(--acc)}
table{border-collapse:collapse;width:100%}td{padding:4px 2px}td:first-child{width:46px;font-weight:600}
.dot{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}
#log{background:#14161a;color:#d7dae0;border-radius:8px;padding:10px;height:340px;overflow:auto;font:12.5px/1.45 Consolas,monospace;white-space:pre-wrap;margin:0}
.hint{color:var(--mut);font-size:12.5px;margin-top:6px}.chips button{font-size:13px;padding:5px 9px;color:var(--mut)}
.board{display:grid;grid-template-columns:1.2fr 1fr 1fr 1.1fr;gap:16px;padding:16px 16px 0;max-width:1400px;margin:auto}
@media(max-width:1100px){.board{grid-template-columns:1fr 1fr}}
.board ul{margin:0;padding-left:18px}.board li{margin:3px 0}.mut{color:var(--mut);font-size:12.5px}
.need{background:#fff7e0;border-color:#f0d98a}.need li{font-weight:600}.big{font-size:22px;font-weight:700}
.ok{color:#1e7e34}.bad{color:#b3261e}.tier{display:inline-block;font-size:11px;border-radius:4px;padding:0 5px;margin-right:4px;background:#eee}
.t大{background:#fde2e0}.t中{background:#fff0c7}.t小{background:#e8f0fe}
#banner{display:none;background:#fdecea;color:#8a1c12;border:1px solid #f5c2bc;border-radius:10px;padding:10px 14px;margin:12px 16px 0}
</style></head><body>
<header><h1>SO-101 机械臂控制台</h1><span id="state">连接中…</span><button id="stop" onclick="stopNow()">■ 停止</button></header>
<div id="banner"></div>
<div class="board">
<div class="card"><h2>正在做</h2><div id="now" style="font-weight:600"></div><h2 style="margin-top:10px">接下来</h2><ol id="next" style="margin:0;padding-left:20px"></ol><div class="mut" id="upd"></div></div>
<div class="card" id="needcard"><h2>需要你</h2><ul id="needs"></ul></div>
<div class="card"><h2>今天</h2><div id="today"></div></div>
<div class="card"><h2>问题清单（PROBLEMS.md）</h2><div id="probs"></div><div class="mut" id="goal" style="margin-top:8px"></div></div>
</div>
<main>
<section><div class="card"><div class="cams">
<div><img id="top" alt=""><div>头顶相机</div></div><div><img id="wrist" alt=""><div>手腕相机</div></div></div></div>
<div class="card" style="margin-top:16px"><h2>运行记录</h2><pre id="log">（还没有任务）</pre></div></section>
<section>
<div class="card"><h2>说一句话（Claude 来安排步骤，每条几分钟）</h2>
<div class="say"><input id="text" placeholder="比如：把红色和蓝色的放进碗里" onkeydown="if(event.key==='Enter')say()"><button id="go" onclick="say()">执行</button></div>
<div class="row chips" style="margin-top:8px">
<button onclick="fill('把所有方块放进碗里')">把所有方块放进碗里</button><button onclick="fill('清空碗')">清空碗</button>
<button onclick="fill('把红色的拿出来')">把红色的拿出来</button><button onclick="fill('把粉色放到蓝色上面')">把粉色放到蓝色上面（还不稳）</button></div></div>
<div class="card" style="margin-top:16px"><h2>单块（直接执行，最快）</h2><table id="cubes"></table></div>
<div class="card" style="margin-top:16px"><h2>常用</h2><div class="row">
<button onclick="act('all_out')">全部拿出来</button><button onclick="act('all_in')">全部放进碗里</button>
<button onclick="act('spread')">把碗里的拨散</button><button onclick="act('look')">看一眼</button><button onclick="act('home')">归位</button>
<button onclick="resume()">停止后恢复</button></div>
<div class="hint">同一时间只做一件事；运行中其他按钮会变灰。手别伸进工作区。</div></div>
</section></main>
<script>
const C=%COLOURS%;
const T=document.getElementById('cubes');
C.forEach(([e,z,col])=>{T.insertAdjacentHTML('beforeend',`<tr><td><span class="dot" style="background:${col}"></span>${z}</td>
<td><button class="b" onclick="mv('${e}','table')">拿到桌上</button> <button class="b" onclick="mv('${e}','bowl')">放进碗里</button></td></tr>`)});
const post=(p,b)=>fetch(p,{method:'POST',body:JSON.stringify(b||{})}).then(r=>r.json());
function say(){const t=document.getElementById('text').value;post('/run',{kind:'say',text:t}).then(r=>{if(!r.ok)alert(r.why)})}
function fill(t){document.getElementById('text').value=t}
function mv(c,d){post('/run',{kind:'move',colour:c,dest:d}).then(r=>{if(!r.ok)alert(r.why)})}
function act(k){post('/run',{kind:k}).then(r=>{if(!r.ok)alert(r.why)})}
function stopNow(){post('/stop')}
function resume(){post('/resume')}
let busy=false;
function tick(){fetch('/status').then(r=>r.json()).then(s=>{
 busy=s.busy;document.querySelectorAll('section button').forEach(b=>b.disabled=busy);
 const a=s.arm,st=document.getElementById('state'),bn=document.getElementById('banner');
 if(!a){st.textContent='控制服务没连上';bn.style.display='block';bn.textContent='控制服务没有运行。关掉这个页面，重新双击「控制台.cmd」。'}
 else{const tm=(a.temp||[]).length?` · 电机最高 ${Math.max(...a.temp)}°C`:'';
  st.textContent=(s.busy?`正在做：${s.title}（${s.seconds}s）`:'空闲')+` · 夹爪 ${a.gripper}`+tm;
  if(a.frozen){bn.style.display='block';bn.textContent='机械臂已停住：'+a.event+'。检查没问题后点「停止后恢复」。'}else bn.style.display='none'}
 const L=document.getElementById('log');const atEnd=L.scrollTop+L.clientHeight>=L.scrollHeight-20;
 L.textContent=s.lines.length?s.lines.join('\\n'):'（还没有任务）';if(atEnd)L.scrollTop=L.scrollHeight;
}).catch(()=>{document.getElementById('state').textContent='页面后台没响应'})}
function cams(){['top','wrist'].forEach(n=>{const i=new Image();i.onload=()=>document.getElementById(n).src=i.src;i.src='/frame/'+n+'?'+Date.now()})}
const pc=(k,n,lo,hi)=>n?`${k}/${n}（${Math.round(100*k/n)}%，区间 ${Math.round(100*lo)}–${Math.round(100*hi)}%）`:'还没有';
function brd(){fetch('/board').then(r=>r.json()).then(b=>{if(b.error)return;
 const a=b.agenda||{};document.getElementById('now').textContent=a.now||'（空闲）';
 document.getElementById('next').innerHTML=(a.next||[]).map(x=>`<li>${x}</li>`).join('');
 document.getElementById('upd').textContent=a.updated?('更新于 '+a.updated):'';
 const N=b.needs||[];document.getElementById('needs').innerHTML=N.length?N.map(n=>`<li>${n.what} <span class="mut">${n.since||''}</span></li>`).join(''):'<span class="mut">没有，一切正常</span>';
 document.getElementById('needcard').classList.toggle('need',N.length>0);
 const t=b.today;const [gk,gn,gl,gh]=t.grasp,[ok,on,ol,oh]=t.place_on;
 document.getElementById('today').innerHTML=`<div>任务 <b>${t.tasks}</b> 个</div><div>抓取：${pc(gk,gn,gl,gh)}</div><div>放到另一块上：${pc(ok,on,ol,oh)}</div>`+
  (t.median_move_s?`<div>每块中位用时 ${t.median_move_s} 秒</div>`:'')+
  `<div class="mut" style="margin-top:6px">最近：</div><ul class="mut">`+t.recent.slice(0,5).map(r=>`<li><span class="${r.ok?'ok':'bad'}">${r.ok?'✓':'✗'}</span> ${r.when} ${r.cmd}${r.side&&r.side.length?' · '+r.side.join('，'):''}</li>`).join('')+'</ul>';
 document.getElementById('probs').innerHTML=(b.problems||[]).filter(p=>p.tier!=='小'||!/已修/.test(p.status)).slice(0,8).map(p=>`<div><span class="tier t${p.tier}">${p.tier}</span>${p.title}<div class="mut">${p.status}</div></div>`).join('');
 document.getElementById('goal').textContent=b.goal?('目标顺序：'+b.goal):'';
}).catch(()=>{})}
setInterval(tick,1000);setInterval(cams,500);setInterval(brd,5000);tick();cams();brd();
</script></body></html>""".replace("%COLOURS%", json.dumps(COLOURS, ensure_ascii=False))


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
