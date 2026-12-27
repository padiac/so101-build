r"""Look through a recorded dataset one episode at a time and mark the bad ones.

LeRobot v3 packs many episodes into each mp4 and parquet file, which makes it
hard to watch one demonstration on its own and decide whether to keep it. This
serves a small page that does exactly that: both cameras of one episode, synced,
with the joint curves underneath and a few automatic warnings that put the
suspicious episodes first.

Nothing is deleted. A mark goes into <dataset>.review.json beside the dataset
folder, e.g. datasets\take_all_out\so101_emptybowl.review.json. Training reads
the episodes marked "drop" from there and leaves them out (training/train_emptybowl.sh),
so a mark can be undone at any time. Physically removing episodes is still
`robot.ps1 drop`, on purpose a separate step.

The warnings are heuristics, not verdicts. Each compares an episode with the
rest of the same dataset (median and MAD), so they adapt to the task:
  - short:   much shorter than usual -- often a recording cut off half way
  - long:    much longer than usual -- usually fumbling, retries
  - pauses:  the arm sat still in the middle of the task for a while
  - grasps:  the gripper closed unusually many or few times
  - jerky:   the commanded motion is unusually rough
  - head / tail: a long still stretch at the start or end (the head is
             trimmed before training anyway; listed for information)

    .\.venv-win\Scripts\python.exe imitation\tools\dataset\review_server.py so101_emptybowl
    .\imitation\robot.ps1 review -Name so101_emptybowl
"""

import argparse
import json
import os
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DATASETS = ROOT / "datasets"
UI = Path(__file__).with_name("review_ui.html")

STILL_DEG = 3.0        # an arm joint further than this from where it started has moved
PAUSE_SPEED = 4.0      # deg/s summed over the arm joints: below this the arm is still
PAUSE_MIN_S = 1.0      # a still stretch shorter than this is not a pause
GRIP_CLOSED = 16.0     # gripper command below this counts as closed (a held cube stops it at 6-15) ...
GRIP_OPEN = 22.0       # ... and must rise above this before the next close counts

_lock = threading.Lock()
_cache: dict[str, dict] = {}


# ---------------------------------------------------------------- datasets

def list_datasets() -> list[dict]:
    """Every dataset under datasets\\, one or two levels deep."""
    out = []
    for info in sorted(DATASETS.glob("*/meta/info.json")) + sorted(DATASETS.glob("*/*/meta/info.json")):
        d = info.parent.parent
        group = d.parent.name if d.parent != DATASETS else ""
        if group == "rollouts" or d.name.endswith("_kept") or "_old_" in d.name:
            continue
        meta = json.loads(info.read_text(encoding="utf-8"))
        out.append({"name": d.name, "group": group, "episodes": meta["total_episodes"]})
    return out


def find_dataset(name: str) -> Path:
    if not re.fullmatch(r"[\w.-]+", name):
        raise ValueError(f"bad dataset name {name!r}")
    flat = DATASETS / name
    if (flat / "meta" / "info.json").exists():
        return flat
    for p in DATASETS.glob(f"*/{name}"):
        if (p / "meta" / "info.json").exists():
            return p
    raise FileNotFoundError(f"no dataset called {name} under {DATASETS}")


def review_file(ds: Path) -> Path:
    return ds.parent / f"{ds.name}.review.json"


def load_marks(ds: Path) -> dict:
    f = review_file(ds)
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    return {"dataset": ds.name, "marks": {}}


def save_marks(ds: Path, data: dict) -> None:
    f = review_file(ds)
    data["drop"] = sorted(int(k) for k, v in data["marks"].items() if v.get("verdict") == "drop")
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, f)


# ---------------------------------------------------------------- metrics

def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """[start, end) of each run of True."""
    if not mask.any():
        return []
    m = np.concatenate([[False], mask, [False]]).astype(np.int8)
    d = np.diff(m)
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


def episode_metrics(state: np.ndarray, action: np.ndarray, fps: float) -> dict:
    arm = state[:, :5]
    n = len(arm)
    dev0 = np.abs(arm - arm[0]).max(axis=1)
    moved = np.where(dev0 > STILL_DEG)[0]
    head = int(moved[0]) if len(moved) else n
    dev1 = np.abs(arm - arm[-1]).max(axis=1)
    moved = np.where(dev1 > STILL_DEG)[0]
    tail_start = int(moved[-1]) + 1 if len(moved) else 0

    speed = np.zeros(n)
    if n > 1:
        speed[1:] = np.abs(np.diff(arm, axis=0)).sum(axis=1) * fps
    # Smooth over ~0.2 s so encoder jitter does not split a pause in two.
    k = max(1, int(fps * 0.2))
    speed = np.convolve(speed, np.ones(k) / k, mode="same")
    pauses = []
    if tail_start > head:
        for a, b in _runs(speed[head:tail_start] < PAUSE_SPEED):
            if (b - a) / fps >= PAUSE_MIN_S:
                pauses.append([round((head + a) / fps, 2), round((head + b) / fps, 2)])

    grip = action[:, 5]
    closes, armed = [], grip[0] > GRIP_OPEN
    for i, g in enumerate(grip):
        if armed and g < GRIP_CLOSED:
            closes.append(round(i / fps, 2))
            armed = False
        elif g > GRIP_OPEN:
            armed = True

    a = action[:, :5]
    rough = float(np.abs(np.diff(a, n=2, axis=0)).mean()) if n > 3 else 0.0

    return {
        "length": n,
        "duration": round(n / fps, 2),
        "head": round(head / fps, 2),
        "tail": round((n - tail_start) / fps, 2),
        "pauses": pauses,
        "pause_s": round(sum(b - a for a, b in pauses), 2),
        "grasps": len(closes),
        "grasp_times": closes,
        "rough": round(rough, 4),
    }


def _robust_z(x: np.ndarray) -> np.ndarray:
    med = np.median(x)
    mad = np.median(np.abs(x - med)) * 1.4826
    if mad < 1e-9:
        mad = max(np.std(x), 1e-9)
    return (x - med) / mad


def add_flags(eps: list[dict]) -> None:
    dur = np.array([e["duration"] for e in eps])
    pause = np.array([e["pause_s"] for e in eps])
    grasp = np.array([e["grasps"] for e in eps], dtype=float)
    rough = np.array([e["rough"] for e in eps])
    z_dur, z_rough = _robust_z(dur), _robust_z(rough)
    med_dur, med_grasp = float(np.median(dur)), float(np.median(grasp))
    for i, e in enumerate(eps):
        f = []
        if dur[i] < 0.5 * med_dur:
            f.append(["short", f"{dur[i]:.0f} 秒，不到通常的一半：残局开局，或录了半截"])
        elif z_dur[i] > 2.5:
            f.append(["long", f"{dur[i]:.0f} 秒，通常 {med_dur:.0f} 秒，可能有反复尝试"])
        if pause[i] >= 3.0:
            f.append(["pauses", f"中途停了 {pause[i]:.1f} 秒（{len(e['pauses'])} 次）"])
        # The closing count includes the close on the way home, so a clean
        # six-cube episode reads 7 on emptybowl.
        if grasp[i] >= med_grasp + 3:
            f.append(["grasps", f"夹爪合了 {int(grasp[i])} 次，通常 {med_grasp:.0f} 次，可能抓空重试"])
        elif med_grasp >= 3 and grasp[i] <= med_grasp - 3:
            f.append(["grasps", f"夹爪只合了 {int(grasp[i])} 次，通常 {med_grasp:.0f} 次：残局开局，或没做完"])
        if z_rough[i] > 3:
            f.append(["jerky", "动作明显比别的抖"])
        if e["head"] > 8:
            f.append(["head", f"开头静止 {e['head']:.1f} 秒（训练前会裁掉）"])
        if e["tail"] > 5:
            f.append(["tail", f"结尾静止 {e['tail']:.1f} 秒"])
        e["flags"] = f
        e["score"] = sum(0.5 if k in ("head", "tail") else 1 for k, _ in f)


def build(name: str) -> dict:
    with _lock:
        if name in _cache:
            return _cache[name]
    ds = find_dataset(name)
    info = json.loads((ds / "meta" / "info.json").read_text(encoding="utf-8"))
    fps = float(info["fps"])
    vkeys = [k for k, v in info["features"].items() if v.get("dtype") == "video"]
    meta = pd.concat([pd.read_parquet(f) for f in sorted((ds / "meta" / "episodes").glob("*/*.parquet"))])
    meta = meta.sort_values("episode_index")
    frames = pd.concat([pd.read_parquet(f, columns=["episode_index", "observation.state", "action"])
                        for f in sorted((ds / "data").glob("*/*.parquet"))])
    state = np.stack(frames["observation.state"].to_numpy()).astype(np.float32)
    action = np.stack(frames["action"].to_numpy()).astype(np.float32)
    epi = frames["episode_index"].to_numpy()
    order = np.argsort(epi, kind="stable")
    state, action, epi = state[order], action[order], epi[order]
    bounds = np.searchsorted(epi, meta["episode_index"].to_numpy(), side="left")
    ends = np.searchsorted(epi, meta["episode_index"].to_numpy(), side="right")

    eps, curves = [], {}
    for (_, row), a, b in zip(meta.iterrows(), bounds, ends):
        i = int(row["episode_index"])
        e = episode_metrics(state[a:b], action[a:b], fps)
        e["index"] = i
        tasks = row.get("tasks")
        e["task"] = str(tasks[0]) if tasks is not None and len(tasks) else ""
        e["videos"] = {}
        for k in vkeys:
            short = k.split(".")[-1]
            e["videos"][short] = {
                "url": f"/video?ds={name}&path=" + info["video_path"].format(
                    video_key=k, chunk_index=int(row[f"videos/{k}/chunk_index"]),
                    file_index=int(row[f"videos/{k}/file_index"])),
                "from": float(row[f"videos/{k}/from_timestamp"]),
                "to": float(row[f"videos/{k}/to_timestamp"]),
            }
        eps.append(e)
        step = max(1, int(round(fps / 10)))          # curves at ~10 Hz is plenty to look at
        curves[i] = {"dt": step / fps,
                     "state": np.round(state[a:b:step], 1).T.tolist(),
                     "grip_cmd": np.round(action[a:b:step, 5], 1).tolist()}
    add_flags(eps)
    names = info["features"]["observation.state"].get("names") or [f"j{j}" for j in range(6)]
    out = {"ds": ds, "name": name, "fps": fps, "episodes": eps, "curves": curves,
           "joint_names": [str(n).replace(".pos", "") for n in names], "group": ds.parent.name}
    with _lock:
        _cache[name] = out
    return out


# ---------------------------------------------------------------- http

class Handler(BaseHTTPRequestHandler):
    default_ds = ""

    def log_message(self, fmt, *args):            # keep the console quiet
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == "/":
                body = UI.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            elif u.path == "/api/datasets":
                self._json({"datasets": list_datasets(), "default": self.default_ds})
            elif u.path == "/api/episodes":
                d = build(q["ds"])
                marks = load_marks(d["ds"])
                self._json({"name": d["name"], "group": d["group"], "fps": d["fps"],
                            "joint_names": d["joint_names"], "episodes": d["episodes"],
                            "marks": marks["marks"],
                            "review_file": str(review_file(d["ds"]).relative_to(ROOT))})
            elif u.path == "/api/curve":
                d = build(q["ds"])
                self._json(d["curves"][int(q["ep"])])
            elif u.path == "/video":
                self._video(find_dataset(q["ds"]), q["path"])
            else:
                self._json({"error": "not found"}, 404)
        except (KeyError, ValueError, FileNotFoundError) as ex:
            self._json({"error": str(ex)}, 400)
        except (ConnectionResetError, BrokenPipeError):
            pass

    def do_POST(self):
        u = urlparse(self.path)
        try:
            n = int(self.headers.get("Content-Length", "0"))
            req = json.loads(self.rfile.read(n) or b"{}")
            if u.path != "/api/mark":
                return self._json({"error": "not found"}, 404)
            ds = find_dataset(req["ds"])
            with _lock:
                data = load_marks(ds)
                ep = str(int(req["ep"]))
                verdict = req.get("verdict")
                note = (req.get("note") or "").strip()
                if verdict in ("drop", "keep") or note:
                    data["marks"][ep] = {"verdict": verdict if verdict in ("drop", "keep") else None,
                                         "note": note}
                else:
                    data["marks"].pop(ep, None)
                save_marks(ds, data)
            self._json({"ok": True, "marks": data["marks"], "drop": data["drop"]})
        except (KeyError, ValueError, FileNotFoundError) as ex:
            self._json({"error": str(ex)}, 400)

    def _video(self, ds: Path, rel: str):
        f = (ds / rel).resolve()
        if ds.resolve() not in f.parents or f.suffix != ".mp4" or not f.exists():
            return self._json({"error": "no such video"}, 404)
        size = f.stat().st_size
        start, end = 0, size - 1
        m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if m:
            if m.group(1):
                start = int(m.group(1))
                if m.group(2):
                    end = min(int(m.group(2)), size - 1)
            elif m.group(2):
                start = max(0, size - int(m.group(2)))
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        with open(f, "rb") as fh:
            fh.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = fh.read(min(1 << 20, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("dataset", nargs="?", default="so101_emptybowl")
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--summary", action="store_true", help="print the warnings and exit")
    a = ap.parse_args()

    if a.summary:
        import sys
        sys.stdout.reconfigure(encoding="utf-8")
        d = build(a.dataset)
        marks = load_marks(d["ds"])["marks"]
        flagged = sorted(d["episodes"], key=lambda e: -e["score"])
        print(f"{d['name']}: {len(d['episodes'])} episodes, "
              f"{sum(1 for e in d['episodes'] if e['flags'])} with warnings")
        for e in flagged:
            if not e["flags"]:
                break
            m = marks.get(str(e["index"]), {}).get("verdict") or ""
            print(f"  #{e['index']:<4} {e['duration']:6.1f}s grasps {e['grasps']:2d} "
                  f"{m:5} " + "; ".join(t for _, t in e["flags"]))
        return 0

    find_dataset(a.dataset)
    Handler.default_ds = a.dataset
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    url = f"http://127.0.0.1:{a.port}/"
    print(f"reviewing {a.dataset} at {url}  (Ctrl+C to stop)")
    threading.Thread(target=build, args=(a.dataset,), daemon=True).start()   # warm the cache
    if not a.no_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
