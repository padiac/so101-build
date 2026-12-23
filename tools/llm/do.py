r"""Plain-language front end for cubes.py, Chinese or English.

    do.py 把所有方块拿出来
    do.py 把红色和蓝色的放进去
    do.py "take the green one out"
    do.py 除了黄色都拿出来
    do.py --dry 把红色的拿出来        only show how it was understood

The words it needs are few, so they are matched directly; no model call. It
refuses a sentence it does not understand rather than guessing.
"""
import re
import sys

NAMES = {"red": "红|red", "yellow": "黄|yellow", "green": "绿|green", "blue": "蓝|blue", "brown": "棕|brown", "peach": "肉|粉|peach"}
OUT = r"拿出|取出|抓出|夹出|拿走|倒空|清空|出来|\bout\b|empty|remove"
IN = r"放进|放入|放回|装进|拿进|进去|回去|\bin\b|\binto\b|\bback\b"
EXCEPT = r"除了|除开|except|but not|不要|别"


def understand(text):
    t = text.lower(); out, into = re.search(OUT, t), re.search(IN, t)
    if bool(out) == bool(into):
        return None
    named = [c for c, p in NAMES.items() if re.search(p, t)]
    if re.search(EXCEPT, t):
        colors = [c for c in NAMES if c not in named] if named else None
    else:
        colors = named or ("all" if re.search(r"所有|全部|都|全|\ball\b|every|空|empty|everything", t) else None)
    return ("out" if out else "in", colors) if colors else None


if __name__ == "__main__":
    dry = "--dry" in sys.argv; extra = [a for a in sys.argv[1:] if a == "--top-only"]
    text = " ".join(a for a in sys.argv[1:] if not a.startswith("--")); plan = understand(text)
    if plan is None:
        sys.exit(f"没听懂: {text!r}. 例: 把红色和蓝色的拿出来 / 把所有方块放进去")
    print("understood:", plan[0], plan[1] if plan[1] == "all" else ",".join(plan[1]))
    if not dry:
        import cubes
        from arm import send
        try:
            cubes.run(*plan)
        finally:
            if not send("state")["frozen"]:
                send("home")
