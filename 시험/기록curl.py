#!/usr/bin/env python3
# 같은지 시험용 가짜 OpenAI(curl) — edits 는 가짜curl.py 와 같은 그림, generations 는 회색 한 장. 받은 것을 $기록 에 적는다.
import sys, os, json, hashlib, base64, io, runpy
from PIL import Image
a = sys.argv[1:]
md5 = lambda p: hashlib.md5(open(p, "rb").read()).hexdigest()
rec = {"who": "curl", "url": next(x for x in a if x.startswith("https://")),
       "auth": next((a[i + 1] for i, x in enumerate(a) if x == "-H" and a[i + 1].startswith("Authorization")), "")}
if "images/generations" in rec["url"]:
    body = json.load(open(next(a[i + 1] for i, x in enumerate(a) if x == "--data-binary")[1:], encoding="utf-8"))
    rec["body"] = body
else:
    fields = [a[i + 1] for i, x in enumerate(a) if x == "-F"]
    # 그림의 「;type=…」(2026-12-04 .webp 거절 고침)은 파일 이름이 아니다 — 떼고 내용 해시만 적는다. 옛 도구는 안 붙여 기록이 같아진다.
    fields = [f.split(";type=", 1)[0] if "=@" in f else f for f in fields]
    rec["fields"] = [f if "=@" not in f and "=<" not in f else f.split("=", 1)[0] + "=" + (md5(f.split("=@", 1)[1]) if "=@" in f else open(f.split("=<", 1)[1], encoding="utf-8").read()) for f in fields]
with open(os.environ["기록"], "a", encoding="utf-8") as f:
    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
if "images/generations" in rec["url"]:
    W, H = map(int, rec["body"]["size"].split("x")); b = io.BytesIO(); Image.new("RGB", (W, H), (170, 170, 170)).save(b, "PNG")
    print(json.dumps({"data": [{"b64_json": base64.b64encode(b.getvalue()).decode()}]}))
else:
    sys.argv = ["curl"] + a
    runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "가짜curl.py"), run_name="__main__")
