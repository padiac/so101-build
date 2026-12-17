r"""A short video of what the top camera saw while a skill ran, for looking back at a failure.

Used by tool.py: `with Clip("move red table"):` records 5 frames a second from the arm server's
live frame into figures/llm/clips/<task id>/<time>_<command>.mp4. About 9 MB a minute; retention.py
deletes clips after 14 days unless PROBLEMS.md refers to them. Nothing here may stop the arm.
"""
import re
import threading
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
DIR = HERE.parents[1] / "figures" / "llm" / "clips"
FPS = 5


class Clip:
    def __init__(self, name, run=None, camera="top"):
        import ledger
        self.path = DIR / (run or ledger.run_id()) / (time.strftime("%H%M%S_") + re.sub(r"[^\w]+", "_", name)[:40] + ".mp4")
        self.camera, self.stop, self.n = camera, threading.Event(), 0

    def __enter__(self):
        self.t = threading.Thread(target=self.run, daemon=True); self.t.start(); return self

    def __exit__(self, *exc):
        self.stop.set(); self.t.join(timeout=3)

    def run(self):
        out = None
        try:
            while not self.stop.is_set():
                t = time.time()
                try:
                    buf = urllib.request.urlopen(f"http://127.0.0.1:8765/frame/{self.camera}", timeout=2).read()
                    f = cv2.imdecode(np.frombuffer(buf, np.uint8), cv2.IMREAD_COLOR)
                except Exception:
                    f = None
                if f is not None:
                    if out is None:
                        self.path.parent.mkdir(parents=True, exist_ok=True)
                        out = cv2.VideoWriter(str(self.path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (f.shape[1], f.shape[0]))
                    cv2.putText(f, time.strftime("%H:%M:%S"), (8, 20), 0, 0.5, (255, 255, 255), 1)
                    out.write(f); self.n += 1
                self.stop.wait(max(0.0, 1 / FPS - (time.time() - t)))
        except Exception as x:
            print(f"[clip] stopped: {x}", flush=True)
        finally:
            if out is not None:
                out.release()
