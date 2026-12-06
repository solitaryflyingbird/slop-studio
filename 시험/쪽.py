# -*- coding: utf-8 -*-
"""쪽 더하기 · 빼기(도구/쪽.py)와 발행본의 바뀐 그림 목록(바뀐그림.json)을 본다.   python3 시험/쪽.py
토끼 4컷을 임시 폴더에 복사해서 돌린다. 크롬 · 코덱스 없이 돈다.
"""
import os, sys, json, shutil, subprocess, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
T = tempfile.mkdtemp(prefix="쪽시험-")
shutil.copytree(os.path.join(ROOT, "도구"), os.path.join(T, "도구"), ignore=shutil.ignore_patterns("__pycache__"))
shutil.copytree(os.path.join(ROOT, "토끼 4컷"), os.path.join(T, "토끼 4컷"))
sys.path.insert(0, os.path.join(T, "도구"))
import 만화 as M
from PIL import Image

book = "토끼 4컷"
B = M.book_dir(book)
ok = fail = 0
def check(name, cond, more=""):
    global ok, fail
    if cond: ok += 1; print("  ✓", name)
    else: fail += 1; print("  ✗", name, more)

def tool(*a, expect=0):
    r = subprocess.run([sys.executable, os.path.join(T, "도구", a[0])] + list(a[1:]), cwd=T, capture_output=True, text=True)
    if r.returncode != expect: print(r.stdout, r.stderr)
    return r

ids = lambda: [p["id"] for p in M.load(book)["pages"]]
pg = lambda pid: M.page(M.load(book), pid)

# ── 더하기 ──
r = tool("쪽.py", book, "더하기", "가,나", "--화=둘째", "--참조=쪽:1")
check("더하기: 끝에 둘", r.returncode == 0 and ids() == ["1", "2", "3"], ids())
check("더하기: 첫 새 쪽부터 새 화", pg("2").get("ep") == "둘째" and "ep" not in pg("3"))
check("더하기: 이름 · draft · 참조", pg("2")["name"] == "가" and pg("3")["name"] == "나" and pg("2")["draft"] and pg("3")["refs"] == ["쪽:1"])
w, h = M.load(book)["format"]["w"], M.load(book)["format"]["h"]
im = Image.open(B + "원화/2쪽.png")
check("더하기: 책 크기의 흰 판", im.size == (w, h) and im.getextrema() == ((255, 255),) * 3, im.size)
check("더하기: 화가 둘로", [e["title"] for e in M.episodes(M.load(book))] == ["", "둘째"])

r = tool("쪽.py", book, "더하기", "1", "--뒤=1")
check("더하기 --뒤: 1쪽 뒤에 끼움 · id 는 겹치지 않게", r.returncode == 0 and ids() == ["1", "4", "2", "3"] and pg("4")["name"] == "빈 쪽", ids())

r = tool("쪽.py", book, "더하기", "다", "--뒤=99", expect=1)
check("더하기: 없는 쪽 뒤면 멈추고 아무것도 안 씀", r.returncode != 0 and ids() == ["1", "4", "2", "3"] and not os.path.exists(B + "원화/5쪽.png"), r.stdout + r.stderr)

# ── 빼기 ──
with M.lock():
    d = M.load(book); M.page(d, "3")["refs"] = ["쪽:2"]; d["hide"] = ["2"]; M.save(book, d, "시험")
r = tool("쪽.py", book, "빼기", "2")
check("빼기: 책에서 빠짐", r.returncode == 0 and ids() == ["1", "4", "3"], ids())
check("빼기: 화 이름이 다음 쪽으로", pg("3").get("ep") == "둘째", pg("3"))
check("빼기: 숨김에서도 빠짐", "hide" not in M.load(book))
check("빼기: 그림 파일은 그대로", os.path.exists(B + "원화/2쪽.png"))
dumps = [f for f in os.listdir(M.TRASH) if f.startswith(book + " 뺀 쪽")]
check("빼기: 기록이 쓰레기통에", len(dumps) == 1 and json.load(open(M.TRASH + dumps[0], encoding="utf-8"))[0]["id"] == "2", dumps)
check("빼기: 참조하는 쪽을 알림", "3쪽(쪽:2)" in r.stdout, r.stdout)
r = tool("쪽.py", book, "빼기", "1,4,3", expect=1)
check("빼기: 모든 쪽은 못 뺌", r.returncode != 0 and ids() == ["1", "4", "3"])

# 잠금: 잠금을 쥐고 있으면 기다린다
before = M.load(book)["stamp"]; time.sleep(1.1)
with M.lock():
    q = subprocess.Popen([sys.executable, os.path.join(T, "도구", "쪽.py"), book, "더하기", "라"], cwd=T, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(2.5)
    check("잠금 동안 저장 안 함", q.poll() is None and M.load(book)["stamp"] == before)
q.communicate()
check("잠금 풀린 뒤 저장", q.returncode == 0 and "5" in ids(), ids())

# ── 바뀐그림.json ──
open(B + "발행 정보.md", "w", encoding="utf-8").write("# 발행 정보\n\n제목: 토끼\n필명: 시험\n태그:\n주소:\n\n## 소개\n\n시험.\n")
OUT = os.path.join(T, "발행본", book) + "/"
changed = lambda: json.load(open(OUT + "바뀐그림.json", encoding="utf-8"))
r = tool("발행본생성.py", book)
check("처음: 모든 그림이 바뀐 그림", r.returncode == 0 and changed() == json.load(open(OUT + "files.json", encoding="utf-8")), r.stdout[-300:])
open(B + "발행 정보.md", "a", encoding="utf-8").write("")
txt = open(B + "발행 정보.md", encoding="utf-8").read().replace("주소:", "주소: https://claude.ai/artifact/시험")
open(B + "발행 정보.md", "w", encoding="utf-8").write(txt)
r = tool("발행본생성.py", book)
check("그대로 다시: 바뀐 그림 없음", r.returncode == 0 and changed() == [] and "바뀐 그림 0장" in r.stdout, r.stdout[-300:])
check("같은 주소로: 바뀐그림.json 목록을 올리라고 안내", "files=바뀐그림.json" in r.stdout, r.stdout[-300:])
p3 = pg("3"); src = B + ("만화판/" if os.path.exists(B + "만화판/" + p3["file"]) else "원화/") + p3["file"]
im = Image.open(src).convert("RGB"); im.paste((255, 0, 0), (0, 0, 80, 80)); im.save(src)
r = tool("발행본생성.py", book)
idx = [p["id"] for e in M.episodes(M.load(book)) for p in e["pages"]].index("3")
want = [f for f in json.load(open(OUT + "files.json", encoding="utf-8"))][idx]
check("한 쪽만 고치면 그 그림만", changed() == [want], (changed(), want))
tool("쪽.py", book, "빼기", "5")
r = tool("발행본생성.py", book)
check("쪽을 빼면 없어진 그림을 알림", "없어진 그림 1장" in r.stdout, r.stdout[-400:])

r = tool("발행본생성.py", book)
check("1초 안에 다시 만들어도 멈추지 않음(옛 그림 옮길 자리가 겹치지 않게)", r.returncode == 0, r.stderr[-300:])

# 올린 것과 견준다 — 만들기만 하고 안 올린 판이 끼어도 그 사이 바뀐 그림이 빠지지 않는다
r = tool("발행본생성.py", book, "--올렸음")
check("--올렸음: 기록", r.returncode == 0 and "올린그림" in json.load(open(OUT + "기록.json", encoding="utf-8")) and changed() == [], r.stdout + r.stderr)
order = [p["id"] for e in M.episodes(M.load(book)) for p in e["pages"]]
files_now = json.load(open(OUT + "files.json", encoding="utf-8"))
def redden(pid, box):
    p = pg(pid); s = B + ("만화판/" if os.path.exists(B + "만화판/" + p["file"]) else "원화/") + p["file"]
    im = Image.open(s).convert("RGB"); im.paste((0, 0, 255), box); im.save(s)
redden("3", (100, 100, 180, 180)); tool("발행본생성.py", book)          # 만들기만 하고 안 올림
redden("1", (0, 0, 60, 60)); r = tool("발행본생성.py", book)
want = sorted([files_now[order.index("3")], files_now[order.index("1")]])
check("안 올린 판이 끼어도 둘 다 바뀐 그림", sorted(changed()) == want, (changed(), want))
check("올린 것과 견줬다고 알림", "마지막으로 올린 것과 견줌" in r.stdout, r.stdout[-300:])
r = tool("발행본생성.py", book)
check("다시 만들어도 올린 기록은 남음", sorted(changed()) == want and "올린그림" in json.load(open(OUT + "기록.json", encoding="utf-8")), changed())

# 같은 1초 안의 두 저장 — 백업이 서로 덮지 않는다
n0 = len([f for f in os.listdir(M.TRASH) if f.startswith("만화.json %s 같은초" % book)])
with M.lock():
    d = M.load(book); M.save(book, d, "같은초"); M.save(book, d, "같은초"); M.save(book, d, "같은초")
n1 = len([f for f in os.listdir(M.TRASH) if f.startswith("만화.json %s 같은초" % book)])
check("저장 백업이 1초 안에서도 덮이지 않음", n1 - n0 == 3, (n0, n1))

# 채택 전 흰 쪽을 참조로 그리면 멈춘다(전엔 흰 그림을 「끝난 쪽」이라며 보냈다, 2026-12-05)
tool("쪽.py", book, "더하기", "흰,그릴")
blank_id, draw_id = ids()[-2:]
with M.lock():
    d = M.load(book); M.page(d, draw_id)["refs"] = ["쪽:" + blank_id]; M.save(book, d, "시험")
env = dict(os.environ, 그림="codex", CODEX=os.path.join(HERE, "가짜codex.py")); env.pop("K", None)
r = subprocess.run([sys.executable, os.path.join(T, "도구", "그리기.py"), "쪽", book, draw_id, "x"], cwd=T, capture_output=True, text=True, env=env)
check("빈 쪽 참조: 그리기가 멈추고 판본 안 붙음", r.returncode != 0 and "빈 쪽" in r.stdout + r.stderr and not pg(draw_id)["versions"], r.stdout + r.stderr)
r = subprocess.run([sys.executable, os.path.join(T, "도구", "그리기.py"), "쪽", book, blank_id, "x"], cwd=T, capture_output=True, text=True, env=env)
subprocess.run([sys.executable, os.path.join(T, "도구", "채택.py"), book, blank_id], cwd=T, capture_output=True)
r = subprocess.run([sys.executable, os.path.join(T, "도구", "그리기.py"), "쪽", book, draw_id, "x"], cwd=T, capture_output=True, text=True, env=env)
check("빈 쪽 참조: 채택한 뒤에는 그려짐", r.returncode == 0 and len(pg(draw_id)["versions"]) == 1, r.stdout + r.stderr)

# 코덱스는 그림 다섯 장까지 — 넘으면 부르지 않고 바로 멈춘다(2026-12-05)
with M.lock():
    d = M.load(book); M.page(d, draw_id)["refs"] = ["쪽:" + blank_id] * 5; M.save(book, d, "시험")
n0 = len(pg(draw_id)["versions"])
r = subprocess.run([sys.executable, os.path.join(T, "도구", "그리기.py"), "쪽", book, draw_id, "x"], cwd=T, capture_output=True, text=True, env=env)
check("코덱스 그림 다섯 장 넘으면 바로 멈춤", r.returncode != 0 and "5장까지만" in r.stdout + r.stderr and len(pg(draw_id)["versions"]) == n0, r.stdout + r.stderr)

print("\n%d 통과 · %d 실패" % (ok, fail))
if fail: print("임시 폴더 남김:", T); sys.exit(1)
shutil.rmtree(T)
