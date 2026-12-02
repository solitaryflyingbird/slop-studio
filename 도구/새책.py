# -*- coding: utf-8 -*-
"""새 책(한 화)을 만든다. 손으로 만들던 것을 명령 하나로.
사용:
  python3 새책.py <책> [그림 ...] [--work=작품 이름] [--size=1024x1536] [--style="영문 그림 규칙"]
  - --style: 모든 그림 생성 앞에 붙는 작품 그림 규칙(영문). 캐릭터 생김새 · 화풍을 적는다.
  - --이름: 빈 쪽 하나로 시작할 때 그 쪽 이름(기본 「빈 쪽」). 그린 판본 파일 이름과 교정지 제목에 쓰인다.
  - 그림을 주면 그 순서대로 1쪽, 2쪽 … 으로 원화/ 에 복사하고 칸을 자동으로 찾는다(흰 홈 기준).
  - 그림이 없으면 흰 빈 쪽 하나(draft)만 만든다 — 그리기.py 쪽 으로 채운다.
이미 있는 책이면 멈춘다(덮어쓰지 않는다).
"""
import os, sys, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 만화 as M
from PIL import Image

args = [a for a in sys.argv[1:] if not a.startswith("--")]
opt = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--") and "=" in a)
if not args:
    raise SystemExit(__doc__)
book, imgs = args[0], args[1:]
B = M.book_dir(book)
if os.path.exists(B + "만화.json"):
    raise SystemExit("이미 있는 책입니다: " + B)
os.makedirs(B + "원화", exist_ok=True)
w, h = (int(x) for x in opt.get("size", "1024x1536").split("x"))
pages = []
for i, src in enumerate(imgs, 1):
    name = "%d쪽%s" % (i, os.path.splitext(src)[1].lower() or ".png")
    shutil.copy2(src, B + "원화/" + name)
    if i == 1:
        with Image.open(src) as im:
            w, h = im.size
    try:
        rects = M.detect_panels(B + "원화/" + name)
    except Exception as e:
        print("칸 찾기 실패(%s): %s" % (name, e)); rects = []
    pages.append({"id": str(i), "name": os.path.splitext(os.path.basename(src))[0], "file": name, "els": [],
                  "panels": [{"id": "%d-%d" % (i, j), "r": r} for j, r in enumerate(rects, 1)],
                  "versions": [], "refs": [], "memo": ""})
    print("%d쪽 ← %s · 칸 %d" % (i, src, len(rects)))
if not pages:
    Image.new("RGB", (w, h), "white").save(B + "원화/빈 쪽.png")
    pages.append({"id": "1", "name": opt.get("이름", "빈 쪽"), "file": "빈 쪽.png", "els": [], "panels": [], "versions": [], "refs": [], "memo": "", "draft": True})
data = {"work": opt.get("work", ""), "title": book, "format": {"w": w, "h": h, "kind": "쪽"}, "style": opt.get("style", ""), "refs": {}, "fx": [], "pages": pages}
print("판본", M.save(book, data, "새책"), "→", B)
