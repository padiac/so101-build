"""Build a tower (four high by default) in the bowl again and again: how steady is it?

    python tools/llm/tower_trials.py 5 green,purple,yellow,blue

Each round runs `tool.py stack`, the same command the planner (robot.py) uses, so what is tested is what
is shown: it takes the last tower down, puts the base at its place and stacks layer by layer. This script
adds only what a test needs: a lost cube is replaced by a spare one (the owner may be away), motors rest on
a schedule, and one line per round goes to figures/llm/tower_trials.jsonl."""
import json, os, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "figures" / "llm" / "tower_trials.jsonl"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 5
COLS = (sys.argv[2] if len(sys.argv) > 2 else "green,purple,yellow,blue").split(",")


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


def all_there():
    """Every cube of the tower somewhere (seen, or under another). A lost one (knocked off, leaning on a rim)
    is replaced by a spare seen on the table: the owner may be away, and a tower needs any len(COLS) cubes.
    Pale pink is the last pick (the wrist misreads it, P8). False if too few are left."""
    r = bot("look"); scene, covered = r.get("scene", {}), r.get("covered", {})
    missing = [c for c in COLS if c not in scene and c not in covered]
    if not missing:
        return True
    spare = sorted([c for c in scene if c not in COLS and c in ZH and scene[c]["where"] in ("table", "bowl")
                    and not scene[c].get("level")], key=lambda c: (c == "pink", scene[c]["where"] != "table"))
    if len(spare) < len(missing):
        return False
    # Not seen is not lost when the wrist camera is down: it fills in the patch by the base the top camera
    # cannot see. On 2026-12-17 four cubes were "replaced" that were all on the table (owner).
    if send("snap wrist=1").get("result") != "ok":
        board("need", "腕部相机没画面，测试停了。请看一下腕部相机的线和 USB 插头")
        print("stopped: wrist camera", flush=True); sys.exit(2)
    for m, r_ in zip(missing, spare):
        COLS[COLS.index(m)] = r_
        board("need", f"{ZH[m]}找不到了，已经换成{ZH[r_]}接着测（不急，有空时把{ZH[m]}放回桌子右侧就行）")
        print(f"replaced {m} by {r_}", flush=True)
    return True


T_START = time.time()
sys.path.insert(0, str(ROOT / "tools" / "llm"))
from arm import send  # noqa: E402
# Starting means the cameras work (preflight passed, the owner fixed what was asked): an old camera request
# left on the panel would say otherwise (2026-12-17 18:35).
if all(send(f"snap {c}=1").get("result") == "ok" for c in ("wrist", "top")):
    board("done-need", "相机")
for i in range(N):
    board("now", f"叠{len(COLS)}层稳定性测试 第 {i + 1}/{N} 轮：{'、'.join(ZH[c] for c in COLS)}（从下到上）")
    cool_down()
    if not all_there():
        board("need", f"叠{len(COLS)}层测试停了：方块不够了。请把方块放回桌子右侧")
        print("stopped: too few cubes", flush=True); break
    # The same command the planner uses for a tower (tool.tower): it takes the last tower down, puts the base
    # at its place and stacks layer by layer. Tests and demos run one code path (the 21:46 demo did not).
    t0 = time.time(); r = bot("stack", ",".join(COLS)); layers = r.get("layers") or 0
    steps = [{"said": str(r.get("said"))[:300], "s": r.get("seconds")}]
    print(i + 1, "stack", r.get("ok"), r.get("seconds"), str(r.get("said"))[:160], flush=True)
    step(f"第 {i + 1} 轮叠到了 {layers} 层，拍照记下" + ("；下一轮开始时会先拆掉" if i + 1 < N else ""))
    if layers == len(COLS):
        shutil.copy(ROOT / "figures" / "llm" / "look.jpg", ROOT / "figures" / "llm" / f"tower4_{time.strftime('%m%d_%H%M%S')}.jpg")
    rec = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), "trial": i + 1, "cols": COLS, "layers": layers,
           "ok": layers == len(COLS), "seconds": round(time.time() - t0), "steps": steps}
    with open(OUT, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print("TRIAL", i + 1, "layers", layers, "ok", rec["ok"], rec["seconds"], "s", flush=True)
    if i + 1 < N:                                          # duty cycle: about 4 min of work, 2 min off; a long break every 3 rounds
        rest(900 if (i + 1) % 3 == 0 else 120, f"第 {i + 1} 轮做完，电机按时休息")
done = [json.loads(l) for l in open(OUT, encoding="utf-8")][-N:]
board("now", f"叠{len(COLS)}层测试结束：{sum(d['ok'] for d in done)}/{len(done)} 轮叠成{len(COLS)}层")
# An independent review after every batch: another agent digs through the attempts database, photos and code
# for what is big and what is being over-dug (review.py; the owner, 2026-12-17: the worker cannot judge itself).
board("step", "这一批做完了：独立复盘代理在查数据（不动手臂）")
subprocess.run([sys.executable, "tools/llm/review.py", "--hours", "24"], cwd=ROOT)
