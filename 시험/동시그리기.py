# -*- coding: utf-8 -*-
"""동시 그리기 시험 — 그리기.py 여러 개를 한꺼번에 돌려도 서로의 결과가 사라지지 않는지 본다.   python3 시험/동시그리기.py
(2026-12-03: 그리기.py 는 처음 읽은 만화.json 을 몇 분 뒤 통째로 써서, 동시에 돌린 다른 그리기의 판본을 지웠다.)
토끼 4컷을 임시 폴더에 복사해 쪽을 하나 더 붙이고, 느린 가짜 codex(2초)로 아래를 한꺼번에 돌린다:
  1쪽 쪽 다시 ×2 · 2쪽 쪽 다시 · 1쪽 뒤 새쪽 ×2 · 시트 하나
"""
import os, sys, json, shutil, subprocess, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
T = tempfile.mkdtemp(prefix="동시그리기-")
shutil.copytree(os.path.join(ROOT, "도구"), os.path.join(T, "도구"), ignore=shutil.ignore_patterns("__pycache__"))
shutil.copytree(os.path.join(ROOT, "토끼 4컷"), os.path.join(T, "토끼 4컷"))
sys.path.insert(0, os.path.join(T, "도구"))
import 만화 as M

book = "토끼 4컷"
d = M.load(book)
p2 = json.loads(json.dumps(d["pages"][0])); p2.update(id="2", name="둘째", els=[], versions=[])
for j, c in enumerate(p2["panels"], 1): c["id"] = "2-%d" % j
d["pages"].append(p2); M.save(book, d, "시험")

BIN = os.path.join(T, "bin"); os.makedirs(BIN)
slow = os.path.join(BIN, "codex")
open(slow, "w").write("#!/bin/sh\nsleep 2\nexec %s %s \"$@\"\n" % (sys.executable, json.dumps(os.path.join(HERE, "가짜codex.py"), ensure_ascii=False)))
os.chmod(slow, 0o755)
env = dict(os.environ, CODEX=slow); env.pop("K", None); env.pop("그림", None)

runs = [["쪽", book, "1", "night"], ["쪽", book, "1", "rain"], ["쪽", book, "2", "snow"],
        ["새쪽", book, "1", "Next A."], ["새쪽", book, "1", "Next B."], ["시트", book, "R", "토끼", "a rabbit"]]
ps = [subprocess.Popen([sys.executable, os.path.join(T, "도구", "그리기.py")] + r, cwd=T, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for r in runs]
outs = [p.communicate()[0] for p in ps]

ok = fail = 0
def check(name, cond, more=""):
    global ok, fail
    if cond: ok += 1; print("  ✓", name)
    else: fail += 1; print("  ✗", name, more)

for r, p, o in zip(runs, ps, outs):
    check("끝남: " + " ".join(r[:3]), p.returncode == 0, o[-400:])
d = M.load(book)
pg = {p["id"]: p for p in d["pages"]}
v1 = [v["file"] for v in pg["1"]["versions"]]
check("1쪽 판본 둘이 다 남음", len(v1) == len(set(v1)) == len(M.load(book)["pages"][0]["versions"]) and len(v1) >= 2, v1)
check("1쪽 두 판은 다른 파일", all(os.path.exists(M.book_dir(book) + "원화/" + f) for f in v1) and len(set(v1)) == len(v1), v1)
check("2쪽 판본 남음", len(pg["2"]["versions"]) == 1, pg["2"]["versions"])
news = [p for p in d["pages"] if p["id"] not in ("1", "2")]
check("새쪽 둘 다 들어감", len(news) == 2, [p["id"] for p in d["pages"]])
check("새쪽 id · 파일 겹치지 않음", len({p["id"] for p in news}) == 2 and len({p["file"] for p in news}) == 2, [(p["id"], p["file"]) for p in news])
check("새쪽 칸 id 가 쪽 id 를 따름", all(c["id"].startswith(p["id"] + "-") for p in news for c in p["panels"]))
check("시트 들어감", "R" in d["refs"], list(d["refs"]))
check("1쪽 글자 그대로", d["pages"][0]["els"] == json.load(open(os.path.join(ROOT, book, "만화.json"), encoding="utf-8"))["pages"][0]["els"])

# 2026-12-04: 글자 · 채택 · 숨김도 같은 잠금 안에서 읽고 쓴다 — 잠금을 쥐고 있으면 저장하지 못하고 기다려야 한다.
import time
gl = os.path.join(T, "글자시험.json")
json.dump([{"t": "say", "text": "잠금 시험", "c": [300, 300]}], open(gl, "w", encoding="utf-8"), ensure_ascii=False)
for name, args in (("글자", ["글자.py", book, "2", gl]), ("채택", ["채택.py", book, "2"]), ("숨김", ["숨김.py", book, "더하기", "1"])):
    before = M.load(book)["stamp"]
    with M.lock():
        q = subprocess.Popen([sys.executable, os.path.join(T, "도구", args[0])] + args[1:], cwd=T, env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        time.sleep(2.5)
        check(name + ": 잠금 동안 저장 안 함", q.poll() is None and M.load(book)["stamp"] == before)
    out = q.communicate()[0]
    check(name + ": 잠금 풀린 뒤 저장", q.returncode == 0 and M.load(book)["stamp"] != before, out[-300:])
    time.sleep(1.1)                                   # stamp 는 초 단위라 다음 비교가 섞이지 않게
print("\n%d 통과 · %d 실패" % (ok, fail))
if fail: print("임시 폴더 남김:", T); sys.exit(1)
shutil.rmtree(T)
