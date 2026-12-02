#!/usr/bin/env python3
# 같은지 시험용 가짜 codex exec — 가짜codex.py 와 같은 그림을 남기고, 받은 것(프롬프트 · 입력 그림 해시)을 $기록 에 한 줄씩 적는다.
import sys, os, json, hashlib, runpy
a = sys.argv[1:]
ims = [a[i + 1] for i, x in enumerate(a) if x == "-i"]
prompt = sys.stdin.read()
with open(os.environ["기록"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"who": "codex", "prompt": prompt, "inputs": [hashlib.md5(open(p, "rb").read()).hexdigest() for p in ims],
                        "flags": [x for x in a if x.startswith("-") and x not in ("-i", "-C", "-o")]}, ensure_ascii=False) + "\n")
sys.stdin = __import__("io").StringIO(prompt)
runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "가짜codex.py"), run_name="__main__")
