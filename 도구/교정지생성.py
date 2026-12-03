# -*- coding: utf-8 -*-
"""만화.json → 만화 교정지(아티팩트) 폴더를 만든다.
사용: python3 교정지생성.py [책 이름]   (기본: 1화)
      --upto=<쪽 id> 그 쪽까지만 싣는다 · --out=<폴더> 교정지 폴더 이름(기본 교정지, 단편은 따로 낼 때)
출력: <뿌리>/교정지/  — index.html 과 보기용 그림들. 발행 목록은 교정지/files.json.
원본 PNG 는 올리지 않는다. 보기용 JPG 만.

교정지는 만화.json 에서 유도해 매번 새로 만드는 사본이다(동기화 의무 없음). 보기용 그림만 원본이 바뀌었을 때 다시 줄인다
— 그 판단 근거(.srcmap.json: 원본 경로 · 시각 · 크기)는 put() 한 곳에서만 쓴다.
"""
import os, sys, json, hashlib, shutil, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 만화 as M
from PIL import Image

TPL = os.path.dirname(os.path.abspath(__file__)) + "/교정지틀.html"


class Shelf:
    """보기용 그림을 OUT 아래에 줄여 두는 곳. 만든 것(made)과 원본 서명(srcmap)을 같이 든다."""
    def __init__(self, out):
        self.out, self.made = out, []
        try: self.srcmap = json.load(open(out + ".srcmap.json", encoding="utf-8"))
        except Exception: self.srcmap = {}

    def put(self, src, rel, width, fmt="JPEG", q=82, crop_alpha=False):
        """src 그림을 rel 로 줄여 저장. 원본이 바뀌었을 때만 다시 만든다. (가로, 세로) 를 돌려준다."""
        dst = self.out + rel
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        # 원본 경로·날짜·크기를 같이 적어 둔다. 쪽 번호를 밀면(파일 이름만 바꾸면) 날짜는 옛것 그대로라
        # 날짜 비교만으로는 같은 자리에 옛 그림이 남는다 (2026-11-23 '8장 누르면 7장이 보여').
        sig = [os.path.abspath(src), os.path.getmtime(src), os.path.getsize(src), width, q, crop_alpha]
        if not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(src) or self.srcmap.get(rel) != sig:
            self.srcmap[rel] = sig
            im = Image.open(src)
            if crop_alpha:
                im = im.convert("RGBA")
                im = im.crop(im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox())
            if im.width > width:
                im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
            if fmt == "JPEG": im.convert("RGB").save(dst, "JPEG", quality=q, optimize=True, progressive=True)
            else: im.save(dst, "PNG", optimize=True)
        self.made.append(rel)
        with Image.open(dst) as im:
            return im.size

    def bust(self, rel):
        """같은 경로에 그림이 바뀌면 브라우저가 옛 그림을 쥐고 있다(2026-11-23 사용자 '이전 이미지로 보임'). 내용 해시를 꼬리에 붙인다."""
        return rel + "?v=" + hashlib.md5(open(self.out + rel, "rb").read()).hexdigest()[:8]

    def close(self):
        json.dump(sorted(set(self.made)), open(self.out + "files.json", "w"), ensure_ascii=False)
        json.dump(self.srcmap, open(self.out + ".srcmap.json", "w", encoding="utf-8"), ensure_ascii=False)
        return sum(os.path.getsize(self.out + f) for f in set(self.made))


def esc_html(t):
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def page_view(B, p, sh):
    """쪽 하나의 보기 데이터 + 보기용 그림(원화 · 썸네일 · 완성본 · 판본들)."""
    pid = p["id"]
    q = {k: p[k] for k in ("id", "name", "file", "els", "panels", "refs", "refNotes", "cuts", "memo", "ep") if k in p}
    q["draft"] = bool(p.get("draft"))
    q["img"] = "img/%s.jpg" % pid
    sh.put(B + "원화/" + p["file"], q["img"], 1024)
    fin = B + "만화판/" + p["file"]
    has_fin = os.path.exists(fin) and not p.get("draft")
    q["th"] = "th/%s.jpg" % pid
    sh.put(fin if has_fin else B + "원화/" + p["file"], q["th"], 150, q=70)
    if has_fin:
        q["fin"] = "fin/%s.jpg" % pid
        sh.put(fin, q["fin"], 1024)
    vs = []
    for i, v in enumerate(p.get("versions", [])):
        rel = "ver/%s_v%d.jpg" % (pid, i + 1)
        sh.put(B + "원화/" + v["file"], rel, 640, q=78)
        vs.append({"file": v["file"], "note": v.get("note", ""), "src": rel, **({"fit": True} if v.get("fit") else {})})
    q["versions"] = vs
    for k in ("img", "th", "fin"):
        if k in q: q[k] = sh.bust(q[k])
    for v in vs: v["src"] = sh.bust(v["src"])
    return q

def check_page(path):
    """발행 전 점검: 페이지 스크립트를 node 에서 불러 보고, 단 처리기를 전부 불러 본다(도구/페이지점검.js).
    통과하면 아무것도 안 찍는다. node 가 없으면 알리고 넘어간다."""
    js = os.path.join(os.path.dirname(os.path.abspath(__file__)), "페이지점검.js")
    if not shutil.which("node"):
        print("주의: node 가 없어 교정지 점검을 못 했다(발행 전에 눈으로 확인할 것).")
        return
    r = subprocess.run(["node", js, path], capture_output=True, text=True)
    if r.returncode:
        sys.exit((r.stdout or r.stderr).strip() + "\n교정지 점검을 통과하지 못했다. 발행하지 말 것.")

def build(book, upto=None, out_name="교정지"):
    B, data = M.book_dir(book), M.load(book)
    OUT = M.ROOT + out_name + "/"
    sh = Shelf(OUT)
    # 화(2026-12-03): 숨긴 화의 쪽은 싣지 않는다. 다 숨겼으면 마지막 화를 보인다(새 쪽을 이어 붙일 자리가 있어야 한다).
    eps, hid = M.episodes(data), M.hidden_eps(data)
    pg = [p for e in eps if e["n"] not in hid for p in e["pages"]]
    if not pg:
        pg = eps[-1]["pages"]
        print("모든 화가 숨겨져 있어 마지막 %d화를 싣는다(꺼내기: python3 도구/숨김.py \"%s\" 빼기 N)." % (eps[-1]["n"], book))
    if upto: pg = pg[:[p["id"] for p in pg].index(upto) + 1]
    pages = [page_view(B, p, sh) for p in pg]
    multi = len(eps) > 1 or hid or any("ep" in p for p in data["pages"])
    if multi:                                   # 화가 하나뿐인 책은 교정지 데이터를 옛 판과 똑같이 둔다
        first = {e["pages"][0]["id"]: e["n"] for e in eps}
        for q in pages:
            if q["id"] in first: q["epn"] = first[q["id"]]

    refs = {}
    for k, r in data["refs"].items():
        rel = "ref/%s.jpg" % hashlib.md5((k + "|" + r["file"]).encode()).hexdigest()[:8]   # 파일이 바뀌면 새 이름
        sh.put(M.ref_path(book, r["file"]), rel, 480, q=78)
        refs[k] = {"name": r["name"], "src": rel}

    fx = {}
    for i, name in enumerate(data.get("fx", [])):
        rel = "fx/f%d.png" % i
        g = M.fx_image(book, name)              # 렌더(만화.el_img)와 같이 투명 여백을 깎은 비율을 쓴다
        sh.put(B + M.FX_DIR + name, rel, 520, fmt="PNG", crop_alpha=True)
        fx[name] = {"src": sh.bust(rel), "w": g.width, "h": g.height}

    skin = {}   # 글자 그림(e.skin) — 효과음 그림 고르기 목록에는 안 넣는다
    for p in pg:
        for e in p["els"]:
            for sk in ([e["skin"]] if e.get("skin") else []) + (e.get("cands") or []):   # 고른 것 + 4안 후보 전부
                if sk["file"] not in skin and os.path.exists(B + M.SKIN_DIR + sk["file"]):
                    rel = "skin/%s.png" % hashlib.md5(sk["file"].encode()).hexdigest()[:10]
                    sh.put(B + M.SKIN_DIR + sk["file"], rel, 640, fmt="PNG")
                    skin[sk["file"]] = sh.bust(rel)

    view = {"book": book, "title": data["title"], "stamp": data.get("stamp", ""), "format": data["format"],
            "refs": refs, "fx": fx, "skin": skin, "pages": pages}
    if multi:
        view["eps"] = [{"n": e["n"], "title": e["title"], "hidden": e["n"] in hid, "first": e["pages"][0]["id"]} for e in eps]
    js = json.dumps(view, ensure_ascii=False).replace("</", "<\\/")
    html = open(TPL, encoding="utf-8").read().replace("/*DATA*/null", js).replace("{{TITLE}}", esc_html(data.get("work") or data["title"]) + " 만화 교정지")
    open(OUT + "index.html", "w", encoding="utf-8").write(html)
    check_page(OUT + "index.html")
    size = sh.close()
    print("판본", view["stamp"], "쪽", len(pages), "그림", len(set(sh.made)), "용량 %.1fMB" % (size / 1e6), "html %dKB" % (len(html) // 1024))

if __name__ == "__main__":
    a = sys.argv[1:]
    opt = lambda k, d=None: next((x.split("=", 1)[1] for x in a if x.startswith("--" + k + "=")), d)
    args = [x for x in a if not x.startswith(("--upto=", "--out="))]
    build(args[0] if args else "1화", opt("upto"), opt("out", "교정지"))
