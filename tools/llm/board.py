r"""What the console's progress panel shows: what is being done, what needs a person, how today
went, and the problem list. ui.py serves it as /board.

    python tools\llm\board.py                          print it
    python tools\llm\board.py now "P3: stacking on the table, round 2"
    python tools\llm\board.py next "P10: keep the arm clear of standing towers" "Three Men's Morris"
    python tools\llm\board.py need "yellow and purple fell beside the bowl: please put them back"
    python tools\llm\board.py done-need 相机           clear a request once it is dealt with (text, number or all)

Claude Code writes the agenda (figures/llm/agenda.json) as it works; everything else is read from
the ledger, the last look and ISSUES.md / NEXT.md.
"""
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import ledger  # noqa: E402

ROOT = HERE.parents[1]
AGENDA = ROOT / "figures" / "llm" / "agenda.json"
SEEN = ROOT / "figures" / "llm" / "seen.json"
COLOURS = ["red", "yellow", "green", "blue", "purple", "pink"]
ZH = {"red": "红", "yellow": "黄", "green": "绿", "blue": "蓝", "purple": "紫", "pink": "粉"}


def agenda():
    try:
        return json.loads(AGENDA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"now": "", "next": [], "needs": [], "updated": None}


def save(a):
    a["updated"] = time.strftime("%F %T"); AGENDA.parent.mkdir(parents=True, exist_ok=True)
    AGENDA.write_text(json.dumps(a, ensure_ascii=False, indent=1), encoding="utf-8")


def step(text):
    """The small step the arm is on now, shown under 正在做 for three minutes: from the console a careful
    preparation (a nip, a look from above) looked like picking a cube up and putting it back for no reason."""
    try:
        a = agenda(); a["step"], a["step_t"] = text, time.time(); save(a)
    except OSError:
        pass


ZHC = dict(red="红", yellow="黄", green="绿", blue="蓝", purple="紫", pink="粉")


def say_cmd(cmd):
    """A bot command in plain Chinese."""
    w = cmd.split()
    if not w:
        return cmd
    if w[0] == "move" and len(w) >= 3:
        c, d = ZHC.get(w[1], w[1]), w[2]
        if d.startswith("on:"):
            return f"把{c}放到{ZHC.get(d[3:], d[3:])}上"
        return f"把{c}" + {"table": "拿到桌上", "bowl": "放进碗里"}.get(d, f"放到 {d}")
    return {"look": "看一眼场景", "home": "归位", "state": "读手臂状态", "spread": "拨散碗里的方块"}.get(w[0], cmd) \
        if len(w) == 1 else ("叠塔：" + "、".join(ZHC.get(c, c) for c in w[1].split(",")) if w[0] == "stack" else cmd)


def live():
    """What is really running, read from the running things themselves (not from the agenda,
    which is a plan someone wrote): the arm command holding the lock, and the language model's task."""
    out = {}; now = time.time()
    lock = ROOT / "tools" / "llm" / "tool.lock"
    try:
        d = json.loads(lock.read_text())
        if now - lock.stat().st_mtime < 600:
            out["command"] = {"cmd": d["cmd"], "say": say_cmd(d["cmd"]), "seconds": round(now - d["t"])}
            a = agenda()
            if a.get("step") and a.get("step_t", 0) >= d["t"] - 1:
                out["command"]["step"] = a["step"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    # Resting between rounds (tower_trials.rest / cool_down): no command holds the lock, and the panel said
    # "空闲：没有命令在运行"; the owner took the test for stopped (2026-12-17 18:52). Say it is a rest, and until when.
    if "command" not in out:
        try:
            a = agenda(); s = a.get("step", ""); t0 = a.get("step_t", 0)
            m = re.search(r"歇 (\d+) 分钟", s)
            end = t0 + int(m.group(1)) * 60 if m else (t0 + 75 if "降温" in s else 0)
            if now < end + 30:
                out["rest"] = {"why": re.split(r"[：，]", s)[0], "until": time.strftime("%H:%M", time.localtime(end)),
                               "left": max(0, round((end - now) / 60, 1))}
        except (OSError, ValueError, TypeError):
            pass
    f = ROOT / "figures" / "llm" / "live.json"
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        if now - d.get("t", 0) < 900:
            out["llm"] = {k: d.get(k) for k in ("task", "goal", "last", "said", "state", "n")}
            out["llm"]["seconds"] = round(now - d.get("t0", now))
            if d.get("last", "").startswith(".\\bot.ps1"):
                out["llm"]["last_say"] = say_cmd(d["last"].split(".\\bot.ps1", 1)[1].strip())
    except (OSError, ValueError):
        pass
    return out


def needs():
    """Things only a person can fix, found automatically, plus the ones Claude Code asked for."""
    out = []
    try:
        d = json.loads(SEEN.read_text())
        try:                                               # put under another cube by the arm itself: covered, not lost
            puts = json.loads((ROOT / "figures" / "llm" / "own_puts.json").read_text())
        except (OSError, ValueError):
            puts = {}
        covered = set()                                    # under a seen cube, and under that one, and so on
        for c in [c for c in puts if c in d["cubes"]]:
            while c in puts and puts[c].get("on") and puts[c]["on"] not in covered:
                c = puts[c]["on"]; covered.add(c)
        covered |= set(d.get("covered", {}))                # what look() inferred: vanished where another cube now stands
        gone = [c for c in COLOURS if c not in d["cubes"] and c not in covered]
        # Not seen once is not lost. A look back over two days (reflect.py, 2026-12-17) found 30 cubes "gone" that came
        # back within 3 cm, nobody having moved them; most were missed for one or two looks. Ask a person only
        # when a cube has not been seen for 10 minutes, and say where it was last.
        try:
            last = json.loads((ROOT / "figures" / "llm" / "last_seen.json").read_text())
        except (OSError, ValueError):
            last = {}
        long_gone = [c for c in gone if time.time() - last.get(c, {}).get("t", 0) > 600]
        if long_gone:
            where = "；".join(f"{ZH[c]}上次在{'碗里' if last[c]['where'] == 'bowl' else '桌上'}（{last[c]['x']:.0f}, {last[c]['y']:.0f}）"
                             f"，{time.strftime('%H:%M', time.localtime(last[c]['t']))}" for c in long_gone if c in last)
            out.append({"what": f"十分钟以上没看见 {'、'.join(ZH[c] for c in long_gone)}" + (f"（{where}）" if where else "") +
                                "：可能被碰出了工作区。如果在桌边、碗和底座之间，请放回碗右边的空地",
                        "since": time.strftime("%H:%M", time.localtime(d["t"])), "auto": True})
    except (OSError, ValueError, KeyError):
        pass
    ok_since = max([e["t"] for e in ledger.read(("skill",)) if e.get("ok")] or [0])
    for e in ledger.read(("alert",))[-3:]:
        if e["t"] > ok_since:                              # gone once a command has worked since
            out.append({"what": "硬件：" + "；".join(e.get("problems", [])), "since": e["when"][11:16], "auto": True})
    for i, n in enumerate(agenda().get("needs", [])):
        out.append({"what": n["what"], "since": n.get("since", ""), "auto": False, "i": i})
    return out


def today():
    day = time.strftime("%F"); ev = [e for e in ledger.read() if e["when"].startswith(day)]
    g = [e for e in ev if e["kind"] == "grasp"]
    on = [e for e in g if e.get("skill") == "move on"]
    plain = [e for e in g if e.get("skill") != "move on" and e.get("skill") != "stack"]
    rate = lambda xs: (sum(bool(e.get("ok")) for e in xs), len(xs), *ledger.wilson(sum(bool(e.get("ok")) for e in xs), len(xs)))
    secs = sorted(e["seconds"] for e in ev if e["kind"] == "skill" and e.get("ok") and str(e.get("cmd", "")).startswith("move") and "on:" not in e.get("cmd", ""))
    recent = [dict(when=e["when"][11:16], cmd=e.get("cmd"), ok=e.get("ok"), said=(e.get("said") or "")[:90])
              for e in ev if e["kind"] == "skill" and e.get("cmd") not in ("look", "state", "home")][-8:]
    side = {}
    for e in g:
        for s in e.get("side_effects") or []:
            side.setdefault(e["run"], []).append(s)
    for r, e in zip(recent, [e for e in ev if e["kind"] == "skill" and e.get("cmd") not in ("look", "state", "home")][-8:]):
        r["side"] = side.get(e["run"], [])
    days = {}
    for e in ledger.read(("grasp",)):
        d = days.setdefault(e["when"][:10], [0, 0]); d[0] += bool(e.get("ok")); d[1] += 1
    return {"tasks": sum(e["kind"] == "task_start" for e in ev), "grasp": rate(plain), "place_on": rate(on),
            "median_move_s": secs[len(secs) // 2] if secs else None, "recent": recent[::-1],
            "days": [(k, *v) for k, v in sorted(days.items())[-7:]]}


def problems():
    text = (ROOT / "ISSUES.md").read_text(encoding="utf-8") if (ROOT / "ISSUES.md").exists() else ""
    out, tier = [], None
    for block in re.split(r"\n(?=## |### )", text):
        h = block.splitlines()[0]
        if h.startswith("## "):
            tier = h[3:].strip(); continue
        if h.startswith("### ") and tier in ("大", "中", "小"):
            st = re.search(r"- 状态：(.+)", block)
            out.append({"tier": tier, "title": h[4:].strip(), "status": st.group(1).strip() if st else ""})
    return out


def goal():
    text = (ROOT / "NEXT.md").read_text(encoding="utf-8") if (ROOT / "NEXT.md").exists() else ""
    m = re.search(r"\*\*建议顺序\*\*：(.+)", text)
    return m.group(1).strip() if m else ""


def auto_clear_cube_needs():
    """Drop stale 'put/find cube back' requests once cubes are visible/covered in seen.json,
    and expire old needs so stale requests never pile up."""
    try:
        d = json.loads(SEEN.read_text(encoding="utf-8"))
        vis = set(d.get("cubes", {}).keys()) | set(d.get("covered", {}).keys())
    except (OSError, ValueError):
        vis = set()
    now = time.time()
    latest_rev = max((p.stat().st_mtime for p in (ROOT / "figures" / "llm" / "review").glob("*.md")), default=0.0)
    ag = agenda(); kept = []
    for n in ag.get("needs", []):
        txt = n.get("what", "")
        ts = float(n.get("ts", 0) or 0)
        if any(w in txt for w in ("放回", "拨回", "找回", "掉桌", "掉下桌", "底座旁", "边缘", "线缆")):
            mentioned = {c for c, zh in ZH.items() if c in txt.lower() or zh in txt}
            if (mentioned and mentioned.issubset(vis)) or (not mentioned and len(vis) >= 6):
                continue
        if txt.startswith("复盘失败：") and latest_rev > ts:
            continue
        ttl = 24 * 3600 if txt.startswith("复盘：") else 4 * 3600
        if ts and (now - ts) > ttl:
            continue
        kept.append(n)
    if len(kept) != len(ag.get("needs", [])):
        ag["needs"] = kept; save(ag)


def board():
    auto_clear_cube_needs()
    out = {"live": live(), "agenda": agenda(), "needs": needs(), "today": today(), "problems": problems(), "goal": goal()}
    try:
        import next_job
        out["next_job"] = next_job.decide(snap=False)
    except Exception:
        pass
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(json.dumps(board(), ensure_ascii=False, indent=1)); sys.exit()
    ag = agenda()
    if a[0] == "now":
        ag["now"] = " ".join(a[1:])
    elif a[0] == "next":
        ag["next"] = a[1:]
    elif a[0] == "need":
        ag.setdefault("needs", []).append({"what": " ".join(a[1:]), "since": time.strftime("%H:%M"), "ts": time.time()})
    elif a[0] == "step":
        ag["step"], ag["step_t"] = " ".join(a[1:]), time.time()
    elif a[0] == "done-need":
        # By number, by a piece of its text, or "all". By number alone a stale request once stayed up while
        # another was cleared in its place (2026-12-17 18:35, the owner saw it), so prefer the text.
        k = " ".join(a[1:])
        ag["needs"] = [n for i, n in enumerate(ag.get("needs", []))
                       if not (k == "all" or (k.isdigit() and i == int(k)) or (not k.isdigit() and k in n["what"]))]
    save(ag); print(json.dumps(ag, ensure_ascii=False, indent=1))
