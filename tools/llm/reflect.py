"""Look back over the ledger for small failures that keep coming back, and what they cost.

    python tools/llm/reflect.py              # the last 24 hours
    python tools/llm/reflect.py --hours 72
    python tools/llm/reflect.py --all

The owner's idea (2026-12-16/17): after a stretch of work, look back like a person would. Which trivial
things went wrong again and again, how much time did they take, was it ever really the thing it seemed?
The ledger says what happened; this reads it for patterns. It only reports: fixes go through PROBLEMS.md.

Two parts:
1. "Not seen" episodes. A cube leaves every scene the skills return, then comes back. If it comes back
   within 3 cm of where it was last seen, nobody moved it: it was there and the looking failed. Cubes buried
   under a tower are not counted. Each episode is sorted by where the cube was (beside the base, in the bowl,
   on the table) and whether the wrist camera was down then.
2. Failure reasons, with numbers and brackets stripped so the same reason groups together, by count and time.

Writes figures/llm/reflect/<date>.md and prints the same.
"""
import argparse
import collections
import json
import math
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "figures" / "ledger" / "events.jsonl"
OUT = ROOT / "figures" / "llm" / "reflect"
COLS = ["red", "yellow", "green", "blue", "purple", "pink"]
ZH = dict(red="红", yellow="黄", green="绿", blue="蓝", purple="紫", pink="粉")
BASE = (0.0, 0.0)          # the arm's base, in the arm's frame (cm)


def place_of(p):
    """Where a cube was last seen, in words that point at a cause."""
    if p is None:
        return "从没见过"
    if p.get("level"):
        return "叠在别的上面"
    if p["where"] == "bowl":
        return "碗里"
    if math.hypot(p["x"] - BASE[0], p["y"] - BASE[1]) < 19:
        return "底座旁边"
    return "桌上"


def under_another(lp, scene, c):
    """Older ledger lines do not say which cubes are covered: one is, if another stands higher where it was last seen."""
    if lp is None:
        return False
    return any(o != c and p.get("level", 0) > lp.get("level", 0) and math.hypot(p["x"] - lp["x"], p["y"] - lp["y"]) < 3
               for o, p in scene.items())


def reason(text):
    """A failure message with the numbers and details taken out, so repeats group together."""
    t = str(text or "")
    t = re.split(r"[\[{(]", t)[0]
    t = re.sub(r"-?\d+(\.\d+)?", "#", t)
    for c in COLS:
        t = t.replace(c, "X")
    return t.strip()[:90] or "(no reason given)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    ev = [json.loads(l) for l in open(LEDGER, encoding="utf-8")]
    t0 = 0 if a.all else time.time() - a.hours * 3600
    ev = [e for e in ev if e.get("t", 0) >= t0]
    skills = [e for e in ev if e["kind"] == "skill"]
    cam_down = [e["t"] for e in skills if "no fresh frame" in str(e.get("said"))]

    # 1. not-seen episodes
    last, gone, eps = {}, {}, []
    for e in skills:
        sc = e.get("scene") or {}
        if not sc:                                   # a stopped skill returns no scene: no evidence either way
            continue
        for c in COLS:
            if c in sc:
                if c in gone:
                    g = gone.pop(c); lp = g["last"]; p = sc[c]
                    d = math.hypot(p["x"] - lp["x"], p["y"] - lp["y"]) if lp else None
                    eps.append(dict(c=c, t=g["t"], when=g["when"], until=e["when"], n=g["n"], secs=g["secs"],
                                    last=lp, found=p, d=d, cmds=g["cmds"],
                                    cam=any(g["t"] - 120 <= t <= e["t"] for t in cam_down)))
                last[c] = sc[c]
            elif c in (e.get("covered") or {}) or under_another(last.get(c), sc, c):
                continue                                 # buried under a tower: not seen, and rightly so
            elif c in gone:
                g = gone[c]; g["n"] += 1; g["secs"] += e.get("seconds") or 0; g["cmds"].append(e["cmd"])
            else:
                gone[c] = dict(t=e["t"], when=e["when"], n=1, secs=e.get("seconds") or 0, last=last.get(c), cmds=[e["cmd"]])
    false = [x for x in eps if x["d"] is not None and x["d"] < 3]
    moved = [x for x in eps if x not in false]

    L = [f"# 回头看 {time.strftime('%Y-%m-%d %H:%M')}（{'全部' if a.all else f'最近 {a.hours:g} 小时'}，{len(skills)} 次技能）", ""]
    L += ["## 1. “看不到”（不算压在塔下面的）", "",
          f"一共 {len(eps)} 段“某块从场景里消失又回来”。其中 **{len(false)} 段回来时离上次位置不到 3 cm**：没人动过，是没看见。"
          f"其余 {len(moved)} 段确实挪了地方（被碰、被搬，或我自己搬的）。仍没回来：{', '.join(ZH[c] for c in gone) or '无'}。", ""]
    by = collections.defaultdict(list)
    for x in false:
        by[(place_of(x["last"]), x["cam"])].append(x)
    L += ["| 上次在哪 | 当时腕部相机坏了 | 段数 | 期间技能次数 | 期间耗时 |", "|---|---|---|---|---|"]
    for (where, cam), xs in sorted(by.items(), key=lambda kv: -sum(x["n"] for x in kv[1])):
        L.append(f"| {where} | {'是' if cam else '否'} | {len(xs)} | {sum(x['n'] for x in xs)} | {sum(x['secs'] for x in xs) // 60} 分钟 |")
    L += ["", "例子：", ""]
    for (where, cam), xs in by.items():
        for x in sorted(xs, key=lambda x: -x["n"])[:6]:
            lp = x["last"]
            L.append(f"- {x['when'][5:16]} {ZH[x['c']]}，{where}（{lp['x']:.1f}, {lp['y']:.1f}），连续 {x['n']} 次没看见，"
                     f"到 {x['until'][11:16]} 又在 {x['d']:.1f} cm 内看见。期间：{'；'.join(dict.fromkeys(c[:30] for c in x['cmds']))[:160]}")
    # 2. failure reasons
    fails = collections.defaultdict(lambda: [0, 0.0, ""])
    for e in skills:
        if e.get("ok") is False:
            f = fails[reason(e.get("said"))]; f[0] += 1; f[1] += e.get("seconds") or 0; f[2] = e["when"][5:16]
    L += ["", "## 2. 失败原因（同类合并）", "", "| 原因 | 次数 | 耗时 | 最近一次 |", "|---|---|---|---|"]
    for r, (n, s, w) in sorted(fails.items(), key=lambda kv: -kv[1][1])[:15]:
        L.append(f"| {r} | {n} | {s / 60:.0f} 分钟 | {w} |")
    text = "\n".join(L) + "\n"
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{time.strftime('%Y-%m-%d_%H%M')}.md").write_text(text, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
