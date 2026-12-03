# -*- coding: utf-8 -*-
"""같은지 시험 — 슬롭스튜디오(리팩토링 판)가 일반판(옛 판)과 똑같이 도는지 본다.   python3 같은지.py [--keep] [--old=<도구 폴더>]

방법(차분 시험):
  1. 일반판의 책들(1화 · 던전 알바)을 임시 폴더 두 곳(옛/ · 새/)에 똑같이 복사하고, 도구/ 만 각 판의 것으로 끼운다.
  2. 코덱스 · OpenAI 는 가짜(기록codex.py · 기록curl.py) — 같은 입력이면 같은 그림을 주고, 받은 프롬프트 · 입력 그림 해시를 기록한다.
  3. 두 쪽에서 같은 시나리오(아래 STEPS)를 차례로 돌린다: 교정지 만들기 · 그리기 다섯 종류 × 코덱스/API · 받기(고침 문서) · 새 책 · 모든 쪽 완성본 · 칸 찾기.
  4. 견준다 — 단계마다 종료 코드 · 화면 출력 · 가짜 엔진이 받은 것, 끝나고 나서 책 폴더 전체(만화.json · 원화 · 만화판 · 효과음 · 교정지)를 바이트까지.
     PNG 가 바이트로 다르면 픽셀로 한 번 더 보고, 다른 자리 상자를 알려 준다.
일부러 걸러 내는 것(원래 매번 달라지는 값):
  - 만화.json 의 "stamp"(저장 시각) 와 그것이 찍힌 곳(화면 출력 「판본 xxx」, 교정지 html 의 "stamp"/「판본 xxx」)
  - 임시 폴더 경로(옛/ · 새/ 뿌리)
  - 쓰레기통/ 백업 파일 이름의 시각(이름에서 시각을 뺀 목록으로 견줌)
  - 교정지/.srcmap.json 의 원본 시각(키 목록만 견줌)
"""
import os, sys, json, re, shutil, subprocess, tempfile, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
NEW_TOOLS = os.path.join(os.path.dirname(HERE), "도구")
OLD_ROOT = next((p for p in (os.path.join(os.path.dirname(os.path.dirname(HERE)), "일반판"),
                             os.path.join(os.environ.get("SLOP_ORIG") or os.path.expanduser("~/Desktop/작문 api 버전"), "만화 스튜디오", "일반판")) if os.path.isdir(p)), "")   # 사본이면 원래 자리의 일반판(관리자용)
OLD_TOOLS = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--old=")), os.path.join(OLD_ROOT, "도구"))
KEEP = "--keep" in sys.argv
if not os.path.isfile(os.path.join(OLD_TOOLS, "그리기.py")) or not os.path.isdir(os.path.join(OLD_ROOT, "던전 알바", "원화")):
    print("건너뜀: 견줄 옛 판이 없어요. 이 시험은 원래 일반판을 가진 관리자용이에요(SLOP_ORIG=<원래 프로젝트> 또는 --old 로 줄 수 있어요).")
    sys.exit(0)
T = tempfile.mkdtemp(prefix="같은지-")

# 사람이 정해 결과를 일부러 바꾼 것. 임시 폴더의 옛 도구 사본에만 대서 「옛 판 + 결정 = 새 판」을 바이트로 본다.
DECISIONS = [
    # 2026-12-02 스크립트 오류를 화면 아래 띠로 띄운다(조용히 그림 · 글이 사라지지 않게).
    ("교정지틀.html", '<script>\nconst D = /*DATA*/null;\n', '<script>\n// 스크립트 오류는 숨기지 않고 화면 아래에 띄운다 — 조용히 글이 사라지면 사람이 까닭을 모른다 (2026-12-02).\nif (typeof window.addEventListener === "function") window.addEventListener("error", ev => { try { let d = document.getElementById("jserr"); if (!d) { d = document.createElement("div"); d.id = "jserr"; d.setAttribute("role", "alert"); d.style.cssText = "position:fixed;left:8px;right:8px;bottom:8px;z-index:99999;background:#7a1f1f;color:#fff;padding:10px 12px;border-radius:8px;font:14px/1.5 system-ui,sans-serif;white-space:pre-wrap"; document.body.appendChild(d); } d.textContent = "교정지 스크립트 오류 — 화면이 덜 그려졌을 수 있어요. 이 글을 클로드에게 알려 주세요.\\n" + (ev.message || "") + (ev.lineno ? " (" + ev.lineno + "줄)" : ""); } catch (e) {} });\nconst D = /*DATA*/null;\n'),
    # 2026-12-03 점검 고침: 효과음 글자 가운데 · pad 숫자 · 쪽 이름 「/」 · 글자를 다 지워도 만화판 다시 찍기.
    ('만화.py',
     '    f = font(e.get("w", "heavy"), e.get("size", 60))\n    lay = Image.new("RGBA", (int(f.size * len(e["text"]) * 1.3) + 80, int(f.size * 1.8)), (0, 0, 0, 0))\n    d = ImageDraw.Draw(lay)\n    d.text((40, 20), e["text"], font=f, fill=tuple(e.get("fill", (255, 255, 255))), stroke_width=e.get("stroke", 6),\n           stroke_fill=tuple(e.get("sfill", (12, 12, 16))))\n',
     '    f = font(e.get("w", "heavy"), e.get("size", 60))\n    st = e.get("stroke", 6)\n    lines, tw, th, lh, ws = measure(e["text"], f, 1.18)          # 교정지(meas · lead 1.18)와 같은 셈\n    pad = st + 12\n    lay = Image.new("RGBA", (int(tw + pad * 2), int(th + pad * 2)), (0, 0, 0, 0))\n    draw_text(ImageDraw.Draw(lay), e["text"], lay.width / 2, lay.height / 2, f, lead=1.18,\n              fill=tuple(e.get("fill", (255, 255, 255))), stroke=st, sfill=tuple(e.get("sfill", (12, 12, 16))))\n'),
    ('만화.py',
     '    px, py = e.get("pad", (26, 20))\n',
     '    pd = e.get("pad", (26, 20))\n    px, py = pd if isinstance(pd, (list, tuple)) else (pd, pd)\n'),
    ('그리기.py',
     '    name = "%s쪽 %s (%d차, %s).png" % (p["id"], p["name"], n, note[:24].replace("/", "·"))\n',
     '    name = "%s쪽 %s (%d차, %s).png" % (p["id"], p["name"].replace("/", "·"), n, note[:24].replace("/", "·"))\n'),
    ('받기.py',
     '        if changed_els and p["els"]:\n            p.pop("draft", None)\n            rerender.append(p)\n',
     '        if changed_els and (p["els"] or os.path.exists(M.book_dir(book) + "만화판/" + p["file"])):\n            if p["els"]:\n                p.pop("draft", None)\n            rerender.append(p)\n'),
    # 2026-12-03 발행 · 화 나누기 · 숨김: 교정지 틀에 「여기서 새 화」 · 발행 창이 붙었다. 틀은 통째로 새 판의 것을 쓴다
    # (「옛 생성기 + 새 틀 = 새 생성기 + 새 틀」 — 화가 하나뿐이고 숨김이 없는 책은 생성기 데이터가 옛 판과 같아야 한다).
    # 틀 안의 동작은 시험/누르기.test.js · 시험/발행본.test.js 가 본다.
    ("교정지틀.html", None, None),
]

def decide(tools_dir):
    for f, a, b in DECISIONS:
        p = os.path.join(tools_dir, f)
        if a is None:                # 통째로 새 판의 파일을 쓴다(틀처럼 고친 자리가 많을 때)
            shutil.copy2(os.path.join(NEW_TOOLS, f), p)
            continue
        s = open(p, encoding="utf-8").read()
        if s.count(a) != 1:
            if s.count(b) == 1:      # 옛 판에도 이미 같은 고침이 들어갔다
                continue
            raise SystemExit("결정을 옛 판 %s 에 댈 자리를 못 찾았다" % f)
        open(p, "w", encoding="utf-8").write(s.replace(a, b))

def setup(side, tools):
    root = os.path.join(T, side); G = os.path.join(root, "판")
    shutil.copytree(OLD_ROOT, G, ignore=lambda d, names: [n for n in names if n in ("쓰레기통", "시험", "도구", "__pycache__")])
    shutil.copytree(tools, os.path.join(G, "도구"), ignore=shutil.ignore_patterns("__pycache__"))
    if side == "옛" and "--raw" not in sys.argv: decide(os.path.join(G, "도구"))
    b = os.path.join(root, "bin"); os.makedirs(b)
    for src, dst in (("기록codex.py", "codex"), ("기록curl.py", "curl")):
        shutil.copy(os.path.join(HERE, src), os.path.join(b, dst)); os.chmod(os.path.join(b, dst), 0o755)
    for f in ("가짜codex.py", "가짜curl.py"): shutil.copy(os.path.join(HERE, f), os.path.join(b, f))
    os.makedirs(os.path.join(root, "tmp"))
    env = {k: v for k, v in os.environ.items() if k not in ("K", "그림", "MODEL", "CODEX")}
    env.update(PATH=b + ":" + os.environ["PATH"], TMPDIR=os.path.join(root, "tmp"), CODEX=os.path.join(b, "codex"), 기록=os.path.join(root, "기록.jsonl"))
    return {"root": root, "G": G, "env": env}

SIDES = {"옛": setup("옛", OLD_TOOLS), "새": setup("새", NEW_TOOLS)}

def norm(s, side):
    s = s.replace(SIDES[side]["root"], "<뿌리>").replace(T, "<임시>")
    s = re.sub(r"판본 [0-9a-f]{1,6}\b", "판본 <stamp>", s)
    s = re.sub(r"(판본 \S+ 에서 고친 것\(지금 )[0-9a-f]+", r"\1<stamp>", s)
    s = re.sub(r"codex-그리기-[A-Za-z0-9_]+", "codex-그리기-<임시>", s)
    return s

# ── 고침 문서(교정지 「보내기」가 db 에 남기는 것) ── 두 쪽 모두 같은 원본 json 에서 만든다
def docs():
    J = {b: json.load(open(os.path.join(OLD_ROOT, b, "만화.json"), encoding="utf-8")) for b in ("1화", "던전 알바")}
    st = lambda p, **k: dict({"els": p["els"], "panels": p["panels"], "file": p["file"], "refs": p.get("refs", []), "refNotes": p.get("refNotes") or {},
                              "memo": p.get("memo", ""), "cuts": p.get("cuts") or {}, "newAfter": ""}, **k)
    D = J["던전 알바"]; p1, p2, p3, p4 = D["pages"]
    out = []
    # 2쪽: 글 고침 · 칸 옮김 · 갖가지 글자(띠 · 강조 · 효과음 그림 · 기운 효과음 · 속말 꼬리 · 어두운 내레이션) · 글자 그림 요청 · 칸 메모 · 쪽 다시 · 새 쪽
    els = json.loads(json.dumps(p2["els"]))
    els[0]["text"] += "!"; els[1]["art"] = "번개 치는 테두리"; els[2]["rot"] = 12
    els += [{"t": "band", "text": "그날 밤", "y": [10, 70]},
            {"t": "big", "text": "쾅", "c": [500, 700], "burst": True, "lines": True, "size": 110},
            {"t": "img", "file": "글자그림 1-4 1회 가.png", "w": 220, "c": [700, 300], "rot": 15},
            {"t": "think", "text": "설마…\n진짜?", "c": [300, 1200], "tail": [380, 1320]},
            {"t": "cap", "text": "다음 날", "at": [1000, 1500], "anchor": "rb", "dark": True, "align": "l"},
            {"t": "sfx", "text": "두근", "c": [800, 1000], "art": "", "artRef": "up:없는그림"}]
    pans = json.loads(json.dumps(p2["panels"])); pans[0]["r"][0] += 6
    cuts = {"2-2": {"how": "new", "memo": "make it rain", "refs": ["하은"]}, "2-4": (p2.get("cuts") or {}).get("2-4") or {"how": "fix", "memo": ""}}
    out.append(("d2", {"book": "던전 알바", "pid": "2", "base": "old", "sent": True, "cmd": "쪽 다시 그리기",
                      "state": json.dumps(st(p2, els=els, panels=pans, cuts=cuts, memo="밤 장면으로", newAfter="사장이 문을 연다"), ensure_ascii=False)}))
    # 1쪽: 판본 되돌림(앞 판 채택) · 올린 그림 참조 · 글자 그림 크기 바꿈(base 없는 옛 고침 흉내)
    els1 = json.loads(json.dumps(p1["els"])); els1[3]["size"] = int(els1[3].get("size", 60) * 1.4); els1[3]["skin"] = {k: v for k, v in els1[3]["skin"].items() if k != "base"}
    els1[3]["rot"] = -8; els1[1]["text"] = "고친 말"
    out.append(("d1", {"book": "던전 알바", "pid": "1", "base": D.get("stamp"), "sent": True, "cmd": "칸 확정",
                      "state": json.dumps(st(p1, els=els1, refs=p1.get("refs", []) + ["up:올림1"]), ensure_ascii=False)}))
    # 3쪽: 칸 모양 바꾸기(사다리꼴 + 더 키우기) → 완성본 다시 짜기
    pans3 = json.loads(json.dumps(p3["panels"])); c = pans3[0]; x, y, w, h = c["r"]
    c["src"] = [x, y, w, h]; c["q"] = [[x, y], [x + w, y], [x + w - 120, y + h], [x, y + h]]; c["v"] = {"s": 1.2}
    out.append(("d3", {"book": "던전 알바", "pid": "3", "base": D.get("stamp"), "sent": True, "cmd": "칸 확정", "state": json.dumps(st(p3, panels=pans3), ensure_ascii=False)}))
    # 4쪽: 보내지 않은 문서(무시돼야 함)
    out.append(("d4", {"book": "던전 알바", "pid": "4", "base": D.get("stamp"), "sent": False, "cmd": "", "state": json.dumps(st(p4, memo="안 보냄"), ensure_ascii=False)}))
    # 1화: 빈 쪽에 글자 하나
    q = J["1화"]["pages"][0]
    out.append(("e1", {"book": "1화", "pid": "1", "base": J["1화"].get("stamp"), "sent": True, "cmd": "글자 확정",
                      "state": json.dumps(st(q, els=[{"t": "say", "text": "안녕", "c": [500, 500], "tail": [560, 640]}]), ensure_ascii=False)}))
    return out

def write_db(side):
    d = os.path.join(SIDES[side]["root"], "db", "edits"); os.makedirs(d, exist_ok=True)
    for i, (n, doc) in enumerate(docs()):
        json.dump({"data": doc}, open(os.path.join(d, "%d_%s.json" % (i, n)), "w", encoding="utf-8"), ensure_ascii=False)
    return os.path.dirname(d)

PY_RENDER_ALL = ("import sys, json; sys.path.insert(0, '.'); import 만화 as M\n"
                 "for b in ('1화', '던전 알바'):\n  d = M.load(b)\n  for p in d['pages']: print(M.render(b, p, '전부찍기'))\n"
                 "import glob\nfor f in sorted(glob.glob(M.ROOT + '*/원화/*.png')): print(f.split('/판/')[1], M.detect_panels(f))\n")
SKIN_SET = ("import sys; sys.path.insert(0, '.'); import 만화 as M\n"
            "d = M.load('던전 알바'); p = M.page(d, '2'); p['els'][1]['art'] = ''; p['els'][1]['artRef'] = 'up:올림1'\n"
            "M.save('던전 알바', d, '시험')\n")

API = {"K": "가짜열쇠"}
STEPS = [
    ("교정지 던전 알바", ["교정지생성.py", "던전 알바"], {}),
    ("교정지 1화 --upto --out", ["교정지생성.py", "1화", "--upto=1", "--out=단편"], {}),
    ("칸 고침 (코덱스)", ["그리기.py", "칸", "던전 알바", "2", "2-1", "make him louder"], {}),
    ("칸 새로 (코덱스, 칸 참조)", ["그리기.py", "칸", "던전 알바", "1", "1-1", "new scene", "new"], {}),
    ("칸 고침 (src 칸)", ["그리기.py", "칸", "던전 알바", "1", "1-3", "fix hands", "fix"], {}),
    ("쪽 다시 (배치 없음)", ["그리기.py", "쪽", "던전 알바", "2", "night time"], {}),
    ("쪽 다시 (칸 배치)", ["그리기.py", "쪽", "던전 알바", "1", "same scene"], {}),
    ("쪽 다시 (칸들만)", ["그리기.py", "쪽", "던전 알바", "1", "same scene", "1-2,1-4"], {}),
    ("새쪽", ["그리기.py", "새쪽", "던전 알바", "4", "The hero leaves. Rain."], {}),
    ("시트 (코덱스)", ["그리기.py", "시트", "던전 알바", "손님", "손님 A", "a tall knight"], {}),
    ("글자 말풍선 (코덱스)", ["그리기.py", "글자", "던전 알바", "2", "2", "spiky electric"], {}),
    ("글자 효과음 (코덱스)", ["그리기.py", "글자", "던전 알바", "2", "3", "dripping slime letters"], {}),
    ("글자 빈 지시 → 멈춤", ["그리기.py", "글자", "던전 알바", "3", "1", ""], {}),
    ("글자 못 그리는 종류 → 멈춤", ["그리기.py", "글자", "던전 알바", "3", "4", "x"], {}),
    ("칸 고침 (API)", ["그리기.py", "칸", "던전 알바", "3", "3-2", "brighter"], API),
    ("쪽 다시 (API, 칸 배치)", ["그리기.py", "쪽", "던전 알바", "1", "api page"], API),
    ("새쪽 (API, 1화 빈 쪽)", ["그리기.py", "새쪽", "1화", "1", "Opening shot."], API),
    ("시트 (API)", ["그리기.py", "시트", "1화", "A", "주인공", "short hair girl"], API),
    ("글자 강조 (API)", ["그리기.py", "글자", "던전 알바", "4", "2", "metal"], API),
    ("그림=codex 고정(K 있어도)", ["그리기.py", "칸", "던전 알바", "4", "4-1", "x"], dict(API, **{"그림": "codex"})),
    ("모르는 종류 → 멈춤", ["그리기.py", "그림판", "던전 알바", "1", "x"], {}),
    ("받기", ["받기.py", "<DB>"], {}),
    ("받기 (같은 문서 한 번 더)", ["받기.py", "<DB>"], {}),
    ("글자에 스타일 그림만 붙임", ["-c", SKIN_SET], {}),
    ("글자 스타일 그림 (받기 전)", ["그리기.py", "글자", "던전 알바", "2", "2", ""], {}),
    ("올린 그림 받아 둠", ["<UP>"], {}),
    ("글자 스타일 그림", ["그리기.py", "글자", "던전 알바", "2", "2", ""], {}),
    ("교정지 다시", ["교정지생성.py", "던전 알바"], {}),
    ("새책 (그림 둘)", ["새책.py", "새 책", "<IMG1>", "<IMG2>", "--work=시험작"], {}),
    ("새책 (빈 쪽, 크기)", ["새책.py", "빈 책", "--size=800x1200"], {}),
    ("새책 (이미 있음 → 멈춤)", ["새책.py", "빈 책"], {}),
    ("모든 쪽 찍기 · 칸 찾기", ["-c", PY_RENDER_ALL], {}),
]

def run_step(side, args, extra):
    S = SIDES[side]; env = dict(S["env"], **extra)
    if args == ["<UP>"]:
        d = os.path.join(S["G"], "던전 알바", "참조 올림"); os.makedirs(d, exist_ok=True)
        shutil.copy(os.path.join(S["G"], "던전 알바", "참조", "사장.png"), os.path.join(d, "올림1.png"))
        return 0, "", ""
    a = [x.replace("<DB>", os.path.join(S["root"], "db")).replace("<IMG1>", os.path.join(OLD_ROOT, "던전 알바", "원화", "2쪽.png"))
          .replace("<IMG2>", os.path.join(OLD_ROOT, "던전 알바", "원화", "3쪽.png")) for x in args]
    p = subprocess.run(["python3"] + a, cwd=os.path.join(S["G"], "도구"), env=env, capture_output=True, text=True)
    return p.returncode, norm(p.stdout, side), norm(p.stderr, side)

def tree(side):
    G = SIDES[side]["G"]; out = {}
    for dp, dn, fn in os.walk(G):
        dn[:] = [d for d in dn if d not in ("도구",)]
        for f in fn:
            rel = os.path.relpath(os.path.join(dp, f), G)
            if rel.startswith("쓰레기통/"):
                out.setdefault("쓰레기통(시각 뺀 이름)", []).append(re.sub(r"\d{4}-\d{6}", "<시각>", rel)); continue
            out[rel] = os.path.join(dp, f)
    if "쓰레기통(시각 뺀 이름)" in out: out["쓰레기통(시각 뺀 이름)"] = sorted(out["쓰레기통(시각 뺀 이름)"])
    return out

def content(rel, path, side):
    if not isinstance(path, str): return json.dumps(path, ensure_ascii=False)
    raw = open(path, "rb").read()
    if rel.endswith("만화.json"):
        d = json.loads(raw); d.pop("stamp", None); return json.dumps(d, ensure_ascii=False, sort_keys=True)
    if rel.endswith(".srcmap.json"):
        return json.dumps(sorted(json.loads(raw)), ensure_ascii=False)
    if rel.endswith(".html"):
        s = raw.decode("utf-8"); s = re.sub(r'"stamp": "[0-9a-f]*"', '"stamp": "<stamp>"', s); return norm(s, side)
    return raw

def png_diff(a, b):
    from PIL import Image, ImageChops
    A, B = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    if A.size != B.size: return "크기 %s vs %s" % (A.size, B.size)
    bb = ImageChops.difference(A, B).getbbox()
    return None if not bb else "픽셀 다름 %s" % (bb,)

def first_diff(a, b):
    a, b = (x.decode("utf-8", "replace") if isinstance(x, bytes) else x for x in (a, b))
    la, lb = a.splitlines(), b.splitlines()
    for i, (x, y) in enumerate(zip(la, lb)):
        if x != y:
            k = next((j for j in range(min(len(x), len(y))) if x[j] != y[j]), min(len(x), len(y)))
            return "%d째 줄 %d째 글자\n      옛: …%s…\n      새: …%s…" % (i + 1, k + 1, x[max(0, k - 60):k + 80], y[max(0, k - 60):k + 80])
    return "줄 수 %d vs %d" % (len(la), len(lb))

def records(side):
    f = SIDES[side]["env"]["기록"]
    return open(f, encoding="utf-8").read().splitlines() if os.path.exists(f) else []

passed = failed = 0
def ok(cond, msg, detail=""):
    global passed, failed
    if cond: passed += 1; print("  ✓ " + msg)
    else: failed += 1; print("  ✗ " + msg + (("\n    " + detail) if detail else ""))

print("옛 도구:", OLD_TOOLS, "\n새 도구:", NEW_TOOLS, "\n임시:", T)
for s in SIDES: write_db(s)
print("1) 단계마다: 종료 코드 · 화면 출력 · 가짜 엔진이 받은 것")
for name, args, extra in STEPS:
    n0 = {s: len(records(s)) for s in SIDES}
    r = {s: run_step(s, args, extra) for s in SIDES}
    rec = {s: records(s)[n0[s]:] for s in SIDES}
    with open(os.path.join(SIDES["옛"]["root"], "출력.txt"), "a", encoding="utf-8") as f: f.write("## %s (코드 %s)\n%s%s\n" % (name, r["옛"][0], r["옛"][1], r["옛"][2][-400:]))
    same = r["옛"] == r["새"] and rec["옛"] == rec["새"]
    detail = ""
    if not same:
        if r["옛"][0] != r["새"][0]: detail = "종료 코드 %s vs %s\n    옛 stderr: %s\n    새 stderr: %s" % (r["옛"][0], r["새"][0], r["옛"][2][-600:], r["새"][2][-600:])
        elif r["옛"][1] != r["새"][1]: detail = "출력 " + first_diff(r["옛"][1], r["새"][1])
        elif r["옛"][2] != r["새"][2]: detail = "stderr " + first_diff(r["옛"][2], r["새"][2])
        else: detail = "엔진이 받은 것 " + first_diff("\n".join(rec["옛"]), "\n".join(rec["새"]))
    ok(same, "%s  (코드 %s, 엔진 호출 %d)" % (name, r["옛"][0], len(rec["옛"])), detail)

print("2) 끝난 뒤 책 폴더 전체")
ta, tb = tree("옛"), tree("새")
ok(sorted(ta) == sorted(tb), "파일 목록 같음 (%d개)" % len(ta), "옛에만: %s\n    새에만: %s" % (sorted(set(ta) - set(tb))[:10], sorted(set(tb) - set(ta))[:10]))
bad = []
for rel in sorted(set(ta) & set(tb)):
    a, b = content(rel, ta[rel], "옛"), content(rel, tb[rel], "새")
    if a == b: continue
    if rel.lower().endswith(".png") or rel.lower().endswith(".jpg"):
        d = png_diff(ta[rel], tb[rel])
        if d is None and rel.lower().endswith(".jpg"): continue
        bad.append("%s: %s" % (rel, d or "바이트만 다름(픽셀은 같음)"))
    else:
        bad.append("%s: %s" % (rel, first_diff(a, b)))
ok(not bad, "내용 모두 같음 (만화.json · 원화 · 만화판 · 효과음 · 교정지 · 참조)", "\n    ".join(bad[:15]))

print("\n%d 통과 · %d 실패" % (passed, failed))
if KEEP or failed: print("임시 폴더 남김:", T)
else: shutil.rmtree(T)
sys.exit(1 if failed else 0)
