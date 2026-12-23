"""The cubes in use: names, and what the pages and messages call them. Changing the set of cubes means this
file, the colour ranges in vision.py, and "cube" / "size" in cameras.json (cm: real edge / edge as the cameras fit it).

Since 2026-12-22: six plain 3.9 cm cubes. Before: six 3.42 cm cubes with ? marks (purple and pink instead of
brown and peach), which is why older records name those.
"""
#        name      Chinese  web colour  how to recognise it, for the language model
CUBES = {"red":    ("红",   "#e2553a", "orange-red; 红, 橙, 橙红"),
         "brown":  ("棕",   "#7d3f36", "dark reddish brown; 棕, 棕红, 深红"),
         "yellow": ("黄",   "#b0803a", "amber, the colour of wood; 黄, 木黄, 木色"),
         "green":  ("绿",   "#17a067", "green; 绿"),
         "blue":   ("蓝",   "#22389a", "dark blue; 蓝"),
         "peach":  ("肉色", "#eeb497", "pale skin colour; 肉色, 粉, 浅橙")}
NAMES = list(CUBES)
ZH = {c: d[0] for c, d in CUBES.items()}
