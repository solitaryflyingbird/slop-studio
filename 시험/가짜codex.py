#!/usr/bin/env python3
# 가짜 codex exec: -C 폴더에 out.png 를 남긴다. 첫 -i 그림의 마젠타 아닌 곳을 사분면마다 다른 색으로 칠한다(4안 흉내).
import sys, os
from PIL import Image
a = sys.argv[1:]; assert a[0] == "exec", a
work = a[a.index("-C") + 1]; ims = [a[i + 1] for i, x in enumerate(a) if x == "-i"]
prompt = sys.stdin.read()
open(os.path.join(work, "받은 프롬프트.txt"), "w").write(prompt)
if "-o" in a: open(a[a.index("-o") + 1], "w").write("done")
W, H = (1024, 1024)
for o in ("portrait", "landscape", "square"):
    if "(" + o + " " in prompt: W, H = map(int, prompt.split("(" + o + " ", 1)[1].split(")")[0].split("x"))
g = Image.open(ims[0]).convert("RGB").resize((W, H)) if ims else Image.new("RGB", (W, H), (200, 200, 200))
px = g.load(); tints = [(40, 160, 40), (40, 90, 200), (200, 120, 20), (150, 40, 150)]
for y in range(H):
    for x in range(W):
        r, gg, b = px[x, y]
        if not (r > 200 and b > 200 and gg < 60):
            t = tints[(x * 2 // W) + 2 * (y * 2 // H)]; px[x, y] = tuple((c + tc) // 2 for c, tc in zip((r, gg, b), t))
g.resize((W - 2, H + 2)).save(os.path.join(work, "out.png"))     # 크기가 살짝 어긋나 오는 것도 흉내
