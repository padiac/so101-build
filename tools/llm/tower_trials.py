"""Build a tower (four high by default) in the bowl with `move X on:Y`, take it down, again: how steady is it?

    python tools/llm/tower_trials.py 5 green,purple,yellow,blue

The first colour is the base and stays in the bowl; the rest start on the table. Each trial puts them on
one by one, keeps the photo of the finished tower, and takes them back to the table from the top.
A failure is recorded and tidied up (loose cubes in the bowl back to the table); a cube nowhere to be
seen is replaced by a spare one (the owner may be away), and only with too few left does the run stop. One line per trial goes to figures/llm/tower_trials.jsonl."""
import json, os, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "figures" / "llm" / "tower_trials.jsonl"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 5
COLS = (sys.argv[2] if len(sys.argv) > 2 else "green,purple,yellow,blue").split(",")
HOME = tuple(float(v) for v in os.environ.get("TOWER_HOME", "23.5,10.0").split(","))   # where the base stands each round


def bot(*a):
    p = subprocess.run([sys.executable, "tools/llm/tool.py", *a], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    line = next((l for l in p.stdout.splitlines() if l.startswith("{")), "{}")
    try:
        r = json.loads(line)
    except ValueError:
        r = {"ok": False, "said": (p.stdout + p.stderr)[-300:], "scene": {}}
    if "no fresh frame" in str(r.get("said")):
        # A dead camera is a hardware fault (CLAUDE.md): on 2026-12-17 the run went on for four rounds without the
        # wrist, failed each, and swapped in spare cubes for ones it simply could not see. Stop and ask instead.
        # But a stall that clears by itself is not one: 17:42 the top camera gave nothing for ~15 s, reopened and
        # was fine, yet the batch stopped and asked for the wrist cable. Wait, test both, ask only if one stays dead.
        sys.path.insert(0, str(ROOT / "tools" / "llm")); from arm import send
        for _ in range(3):
            time.sleep(30)
            dead = [cam for cam, zh in (("wrist", "腕部"), ("top", "头顶")) if send(f"snap {cam}=1").get("result") != "ok"]
            if not dead:
                print("camera stall cleared by itself", flush=True); return r
        zh = "、".join({"wrist": "腕部", "top": "头顶"}[c] for c in dead)
        board("need", f"{zh}相机一直没画面，测试停了。请看一下{zh}相机的线和 USB 插头")
        print(f"stopped: {'/'.join(dead)} camera", flush=True); sys.exit(2)
    return r


def board(*a):
    subprocess.run([sys.executable, "tools/llm/board.py", *a], cwd=ROOT, capture_output=True)


ZH = dict(red="红", yellow="黄", green="绿", blue="蓝", purple="紫", pink="粉")


def step(text):
    board("step", text)


def rest(seconds, why):
    """A worn-out servo cannot be replaced mid-project (owner, 2026-12-17: "不要一直干"), so the arm
    rests on a schedule too, not only when a motor is already warm."""
    # Say until when: "歇 2 分钟" with nothing moving read as stopped for good (owner, 2026-12-17 18:45).
    step(f"{why}：歇 {seconds // 60} 分钟，{time.strftime('%H:%M', time.localtime(time.time() + seconds))} 接着测（没停，在休息）")
    print("rest", seconds, why, flush=True); time.sleep(seconds)


def cool_down(hot=45, ok=40, most=2700):
    """Hours of squeezing warmed the gripper motor to 60 C and the arm froze mid-grab (2026-12-17 03:02).
    Before a round and before each layer, if any motor is at `hot` or more, rest until all are under `ok`.
    Lowered from 50/45 at the owner's word: overheating must mean a rest, well before the 60 C freeze."""
    sys.path.insert(0, str(ROOT / "tools" / "llm")); from arm import send
    t0, limit = time.time(), hot                           # start resting at `hot`, then wait for `ok`
    while time.time() - t0 < most:
        temp = send("state").get("temp") or [0]
        if max(temp) < limit:
            return
        limit = ok
        step(f"电机 {max(temp)}°C，先歇着降温（降到 {ok}°C 以下再接着测）"); time.sleep(60)


def tidy(scene):
    """Base alone in the bowl, the others on the table. False if a cube is nowhere. A cube under
    another is not missing: taking the tower down from the top brings it back (PROBLEMS.md P12)."""
    covered = {}
    for _ in range(3):
        missing = [c for c in COLS if c not in scene and c not in covered]
        if missing:
            r = bot("look"); scene = r.get("scene", {}); covered = r.get("covered", {})
            missing = [c for c in COLS if c not in scene and c not in covered]
        if missing:
            # The owner may be away: a lost cube (knocked off, leaning on a rim) is replaced by another one
            # seen on the table; a tower needs any len(COLS) cubes, not these ones. Pale pink is the last pick
            # (the wrist misreads it, P8). Only with too few cubes left does the run stop for a person.
            spare = sorted([c for c in scene if c not in COLS and c in ZH and scene[c]["where"] in ("table", "bowl")
                            and not scene[c].get("level")], key=lambda c: (c == "pink", scene[c]["where"] != "table"))
            if len(spare) < len(missing):
                return False, scene
            # Not seen is not lost when the wrist camera is down: it fills in the patch by the base the top camera
            # cannot see. On 2026-12-17 four cubes were "replaced" that were all on the table (owner).
            sys.path.insert(0, str(ROOT / "tools" / "llm")); from arm import send
            if send("snap wrist=1").get("result") != "ok":
                board("need", "腕部相机没画面，测试停了。请看一下腕部相机的线和 USB 插头")
                print("stopped: wrist camera", flush=True); sys.exit(2)
            for m, r_ in zip(missing, spare):
                COLS[COLS.index(m)] = r_
                board("need", f"{ZH[m]}找不到了，已经换成{ZH[r_]}接着测（不急，有空时把{ZH[m]}放回桌子右侧就行）")
                print(f"replaced {m} by {r_}", flush=True)
            continue
        for c in [c for c in scene if c not in COLS and c in ZH and scene[c]["where"] == "bowl"]:
            scene = bot("move", c, "table").get("scene", scene)   # a stray in the bowl (an old base, a fallen one) is in the way
        for _ in range(len(COLS)):                         # top first; a covered one shows once the one on it is off
            up = sorted([c for c in COLS[1:] if c in scene and scene[c]["where"] == "bowl"], key=lambda c: -scene[c].get("level", 0))
            if not up:
                break
            # The one stacked first goes where the stacking grip works; the rest aside, so that area stays free
            # for them to be carried into one at a time (three at once did not fit, 2026-12-17).
            scene = bot("move", up[0], "table" if up[0] == COLS[1] else "aside").get("scene", scene)
        if COLS[0] in scene and scene[COLS[0]]["where"] != "bowl":
            scene = bot("move", COLS[0], f"at:{HOME[0]},{HOME[1]}").get("scene", scene)   # square to the arm, like the layers
        covered = {}
        b = scene.get(COLS[0])
        if b and b["where"] == "bowl" and ((b["x"] - HOME[0]) ** 2 + (b["y"] - HOME[1]) ** 2) ** 0.5 > 2.0:
            # Each round pushed the base a little (P13); by the tenth it was 3 cm off and a layer did not stay.
            # Start every round from the same place, as a single build would.
            step(f"底座{ZH[COLS[0]]}被前几轮推开了，先挪回碗里原来的位置")
            scene = bot("move", COLS[0], f"at:{HOME[0]},{HOME[1]}").get("scene", scene)
        if all(c in scene for c in COLS) and scene[COLS[0]]["where"] == "bowl" and all(scene[c]["where"] == "table" for c in COLS[1:]):
            return True, scene
    return False, scene


T_START = time.time()
# Starting means the cameras work (preflight passed, the owner fixed what was asked): an old camera request
# left on the panel would say otherwise (2026-12-17 18:35).
sys.path.insert(0, str(ROOT / "tools" / "llm"))
from arm import send as _send  # noqa: E402
if all(_send(f"snap {c}=1").get("result") == "ok" for c in ("wrist", "top")):
    board("done-need", "相机")
scene = bot("look").get("scene", {})
for i in range(N):
    board("now", f"叠{len(COLS)}层稳定性测试{('（去掉：' + os.environ['SO101_SKIP'] + '）') if os.environ.get('SO101_SKIP') else ''} 第 {i + 1}/{N} 轮：{'、'.join(ZH[c] for c in COLS)}（从下到上）")
    cool_down()
    step(f"准备第 {i + 1} 轮：把上一轮的塔从上往下拆掉，方块放回桌上（{ZH[COLS[0]]}留在碗里当底座）")
    ok, scene = tidy(scene)
    if not ok:
        board("need", f"叠{len(COLS)}层测试停了：看不到 {'、'.join(ZH[c] for c in COLS if c not in scene) or '某块'}，或收拾不回原样。请把方块放回桌子右侧（{ZH[COLS[0]]}放碗里）")
        print("stopped: could not set up", flush=True); break
    t0 = time.time(); steps = []; layers = 1
    for under, c in zip(COLS, COLS[1:]):
        cool_down()
        r = bot("move", c, f"on:{under}"); scene = r.get("scene", scene)
        steps.append({"move": f"{c} on {under}", "ok": r.get("ok"), "said": str(r.get("said"))[:200], "s": r.get("seconds")})
        print(i + 1, c, "on", under, r.get("ok"), r.get("seconds"), str(r.get("said"))[:120], flush=True)
        if not r.get("ok"):
            break
        layers += 1
    step(f"第 {i + 1} 轮叠到了 {layers} 层，拍照记下" + ("；接着拆掉，开始下一轮" if i + 1 < N else ""))
    if layers == len(COLS):
        shutil.copy(ROOT / "figures" / "llm" / "look.jpg", ROOT / "figures" / "llm" / f"tower4_{time.strftime('%m%d_%H%M%S')}.jpg")
    rec = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), "trial": i + 1, "cols": COLS, "layers": layers,
           "skip": os.environ.get("SO101_SKIP", ""), "home": HOME,
           "ok": layers == len(COLS), "seconds": round(time.time() - t0), "steps": steps}
    with open(OUT, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print("TRIAL", i + 1, "layers", layers, "ok", rec["ok"], rec["seconds"], "s", flush=True)
    if i + 1 < N:                                          # duty cycle: about 4 min of work, 2 min off; a long break every 3 rounds
        rest(900 if (i + 1) % 3 == 0 else 120, f"第 {i + 1} 轮做完，电机按时休息")
ok, scene = tidy(scene)
done = [json.loads(l) for l in open(OUT, encoding="utf-8")][-N:]
board("now", f"叠{len(COLS)}层测试结束：{sum(d['ok'] for d in done)}/{len(done)} 轮叠成{len(COLS)}层")
# Look back over this batch for small things that kept going wrong (reflect.py; the owner's idea, 2026-12-17)
subprocess.run([sys.executable, "tools/llm/reflect.py", "--hours", f"{(time.time() - T_START) / 3600 + 0.1:.2f}"], cwd=ROOT)
