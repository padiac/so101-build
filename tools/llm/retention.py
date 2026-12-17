r"""Old photos and videos make way; the numbers and the problem descriptions stay.

    python tools\llm\retention.py            what would be deleted (nothing is touched)
    python tools\llm\retention.py --apply    delete it, and note in the ledger what went

Tiers:
- Kept for good: the ledger (figures/ledger), PROBLEMS.md, NEXT.md, and every file PROBLEMS.md or
  NEXT.md mentions by path or by task id (evidence of an open or fixed problem).
- Hot, 14 days: everything under figures/llm/clips, figures/llm/steps/<task>, figures/llm/runs,
  figures/llm/brain.
- After 14 days: a task's clips and step photos go. For a task that failed, two key frames are kept
  (the check photos, shrunk to half size) for another 60 days, so a problem can still be looked at.
- Before anything is deleted, the ledger gets one "archive" record with what went and how big it was.
Training datasets (datasets/) are not touched here.
"""
import json
import re
import shutil
import sys
import time
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import ledger  # noqa: E402

ROOT = HERE.parents[1]
LLM = ROOT / "figures" / "llm"
HOT_DAYS, KEY_DAYS = 14, 60
KEY = ("check_top", "check_wrist", "3_opened_wrist")


def pinned():
    """Task ids and file names that the problem list or the goals page point to."""
    text = "".join((ROOT / f).read_text(encoding="utf-8") for f in ("PROBLEMS.md", "NEXT.md") if (ROOT / f).exists())
    return set(re.findall(r"\b\d{4}_\d{6}(?:_[0-9a-f]{4})?\b", text)) | set(re.findall(r"[\w./-]+\.(?:jpg|mp4|jsonl)", text))


def failed_runs():
    bad = set()
    for e in ledger.read(("skill", "grasp", "task_end")):
        if e.get("ok") is False:
            bad.add(e["run"])
    return bad


def plan(now=None):
    now = now or time.time(); pins = pinned(); bad = failed_runs(); out = []
    age = lambda p: (now - p.stat().st_mtime) / 86400
    is_pinned = lambda p: p.name in pins or any(part in pins for part in p.parts) or str(p.relative_to(ROOT)).replace("\\", "/") in pins
    for top in ("clips", "steps"):
        for d in sorted((LLM / top).glob("*")):
            if not d.is_dir() or is_pinned(d):
                continue
            files = [f for f in d.rglob("*") if f.is_file()]
            if not files or min(age(f) for f in files) < HOT_DAYS:
                continue
            for f in files:
                key = top == "steps" and d.name in bad and any(k in f.name for k in KEY) and not f.name.startswith("small_")
                if key and age(f) < KEY_DAYS:
                    out.append(("shrink", f))
                elif not (f.name.startswith("small_") and age(f) < KEY_DAYS):
                    out.append(("delete", f))
    for pat in ("runs/*.jpg", "brain/*.jsonl"):
        for f in LLM.glob(pat):
            if age(f) >= HOT_DAYS and not is_pinned(f):
                out.append(("delete", f))
    return out


def apply(steps):
    gone = sum(f.stat().st_size for a, f in steps if a == "delete")
    ledger.record("archive", deleted=sum(a == "delete" for a, _ in steps), shrunk=sum(a == "shrink" for a, _ in steps),
                  mb=round(gone / 1e6, 1), rule=f"hot {HOT_DAYS} d, key frames of failures {KEY_DAYS} d, pinned kept")
    for a, f in steps:
        if a == "shrink":
            im = cv2.imread(str(f))
            if im is not None:
                cv2.imwrite(str(f.with_name("small_" + f.name)), cv2.resize(im, None, fx=0.5, fy=0.5), [cv2.IMWRITE_JPEG_QUALITY, 80])
        f.unlink(missing_ok=True)
    for top in ("clips", "steps"):
        for d in (LLM / top).glob("*"):
            if d.is_dir() and not any(d.rglob("*")):
                shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    s = plan()
    mb = sum(f.stat().st_size for _, f in s) / 1e6
    print(f"{sum(a == 'delete' for a, _ in s)} to delete, {sum(a == 'shrink' for a, _ in s)} to shrink, {mb:.1f} MB")
    if "--apply" in sys.argv:
        apply(s); print("done")
    else:
        for a, f in s[:20]:
            print(f"  {a:6s} {f.relative_to(ROOT)}")
