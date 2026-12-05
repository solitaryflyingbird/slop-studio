# -*- coding: utf-8 -*-
"""만화.json → 읽기 전용 **발행본** 폴더(교정지와 따로 된 아티팩트). 2026-12-03.
사용: python3 도구/발행본생성.py <책> [--upto=N] [--hide] [--refresh]
      python3 도구/발행본생성.py <책> --올렸음   — 같은 주소에 올린 뒤 그때의 그림 지문을 기록.json 에 적는다(다음 바뀐그림.json 의 기준)
  --upto=N   1화부터 N화까지(안 주면 전부). 화는 쪽의 "ep"(여기서 새 화)로 나뉜다 — 만화.episodes
  --hide     실은 화를 교정지에서 숨긴다(만화.json "hide", 숨김.py 와 같은 일)
  --refresh  지난번과 같은 범위로 다시 만들어, 발행 뒤 바뀐 화가 있을 때만 쓰고 알린다(받기.py 가 끝에 부른다)
출력: 발행본/<책>/ — index.html · img/(보기용 jpg) · files.json(발행 목록) · 바뀐그림.json(마지막으로 올린 것과 다른 그림만) · 기록.json(범위 · 화마다 지문 · 올린 그림 지문)
표지(제목 · 필명 · 태그 · 소개 · 주소)는 <책>/발행 정보.md. 없으면 빈 양식을 만들고 멈춘다.
그림은 만화판/(글자 얹은 완성본)을 쓰고, 없으면 원화를 쓴다. 읽기는 세로 스크롤(쪽이 위아래로 이어진다).

**이 스크립트는 발행하지 않는다.** 끝에 발행할 주소와 방법을 찍는다.
"""
import os, sys, re, json, hashlib, html as H, shutil, subprocess, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 만화 as M
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
TPL = os.path.join(HERE, "발행본틀.html")
INFO = "발행 정보.md"
WIDTH = 1080                    # 보기용 그림 폭(폰 화면 2배 정도)

INFO_BLANK = """# 발행 정보

발행본 표지에 실린다. `도구/발행본생성.py` 가 읽는다. 필명 · 주소가 있어 저장소에는 올리지 않는다(.gitignore).

제목:
필명:
태그:
주소:

## 소개

작품 소개를 여기에 적는다. 몇 줄이든 된다.
"""


def read_info(book):
    path = M.book_dir(book) + INFO
    if not os.path.exists(path):
        open(path, "w", encoding="utf-8").write(INFO_BLANK)
        raise SystemExit("「%s/%s」 가 없어서 빈 양식을 만들었어요. 제목 · 필명 · 태그 · 소개를 채운 뒤 다시 돌리세요." % (book, INFO))
    s = open(path, encoding="utf-8-sig").read()
    head, _, intro = s.partition("\n## 소개")
    kv = dict((m.group(1), m.group(2).strip()) for m in re.finditer(r"^(제목|필명|태그|주소):[ \t]*(.*)$", head, re.M))
    info = {"title": kv.get("제목", ""), "author": kv.get("필명", ""), "url": kv.get("주소", ""),
            "tags": [t.strip().lstrip("#") for t in re.split(r"[,，·]", kv.get("태그", "")) if t.strip().lstrip("#")],
            "intro": [p.strip() for p in intro.strip().split("\n\n") if p.strip() and p.strip() != "작품 소개를 여기에 적는다. 몇 줄이든 된다."]}
    miss = [k for k, v in (("제목", info["title"]), ("필명", info["author"])) if not v]
    if miss:
        raise SystemExit("「%s/%s」 에 %s을 채운 뒤 다시 돌리세요." % (book, INFO, " · ".join(miss)))
    if info["url"] and not re.match(r"^https://claude\.ai/(code/)?artifact/", info["url"]):
        raise SystemExit("「%s/%s」 의 주소가 아티팩트 링크가 아니에요: %s" % (book, INFO, info["url"]))
    return info


def src_of(B, p):
    """그 쪽의 보여 줄 그림 — 만화판(완성본)이 있으면 그것, 없으면 원화."""
    fin = B + "만화판/" + p["file"]
    return fin if os.path.exists(fin) else B + "원화/" + p["file"]


def md5(path):
    return hashlib.md5(open(path, "rb").read()).hexdigest()


def prints(B, eps):
    """화마다 지문 — 이름 · 쪽 순서 · 그림이 한 픽셀이라도 바뀌면 달라진다."""
    return {str(e["n"]): hashlib.sha1(json.dumps([e["title"], [(p["id"], md5(src_of(B, p))) for p in e["pages"]]]).encode()).hexdigest()[:10]
            for e in eps}


def js_json(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def check(path):
    js = os.path.join(HERE, "페이지점검.js")
    if not shutil.which("node"):
        print("주의: node 가 없어 발행본 점검을 못 했다(발행 전에 눈으로 확인할 것)."); return
    s = open(path, encoding="utf-8").read()
    i = s.index("\n<script>\n") + len("\n<script>\n")
    d = tempfile.mkdtemp(); jsp = os.path.join(d, "page.js")
    open(jsp, "w", encoding="utf-8").write(s[i:s.rindex("</script>")])
    for cmd in (["node", "--check", jsp], ["node", js, path]):
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            raise SystemExit((r.stdout or r.stderr).strip()[:1200] + "\n발행본 점검을 통과하지 못했다. 발행하지 말 것.")


def make(book, upto=0, hide=False, refresh=False):
    B, data = M.book_dir(book), M.load(book)
    OUT = M.ROOT + "발행본/" + book + "/"
    rec_path = OUT + "기록.json"
    rec = None
    if refresh:
        if not os.path.exists(rec_path): return
        rec = json.load(open(rec_path, encoding="utf-8"))
        upto = rec["upto"]
    info = read_info(book)
    alleps = M.episodes(data)
    eps = [e for e in alleps if not upto or e["n"] <= upto]
    if upto and upto > len(alleps):
        print("  ! %d화까지라고 했지만 이 책은 %d화까지예요." % (upto, len(alleps)))
    fp = prints(B, eps)
    changed = []
    if rec is not None:
        changed = sorted(int(k) for k in set(fp) | set(rec.get("eps", {})) if fp.get(k) != rec["eps"].get(k))
        if not changed:
            print("발행본: %s %d화까지 바뀐 화가 없다 — 다시 올리지 않는다." % (book, upto)); return

    old = {}                                    # 지난번 그림의 지문 — 다시 올릴 때 바뀐 그림만 보내려고(2026-12-04)
    prev = json.load(open(rec_path, encoding="utf-8")) if os.path.exists(rec_path) else {}
    posted = prev.get("올린그림")                # --올렸음 으로 적어 둔, 실제로 올린 그림의 지문
    if posted is not None:
        old = dict(posted)
    elif os.path.isdir(OUT + "img"):            # 올린 기록이 없으면 직전에 만든 판과 견준다(만들기만 하고 안 올린 판이 끼면 빠질 수 있다)
        old = {"img/" + n: md5(OUT + "img/" + n) for n in os.listdir(OUT + "img") if n.endswith(".jpg")}
    if os.path.isdir(OUT + "img"):              # 옛 보기용 그림은 쓰레기통으로(지우지 않는다)
        shutil.move(OUT + "img", M.trash_path("발행본 %s img %s" % (book, time.strftime("%m%d-%H%M%S"))))
    os.makedirs(OUT + "img", exist_ok=True)
    files, book_eps, drafts = [], [], []
    for e in eps:
        ps = []
        for i, p in enumerate(e["pages"]):
            src = src_of(B, p)
            if p.get("draft") or not os.path.exists(B + "만화판/" + p["file"]):
                drafts.append("%d화 %s쪽" % (e["n"], p["id"]))
            im = Image.open(src).convert("RGB")
            if im.width > WIDTH:
                im = im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS)
            rel = "img/%d-%d.jpg" % (e["n"], i + 1)
            im.save(OUT + rel, "JPEG", quality=85, optimize=True, progressive=True)
            files.append(rel)
            ps.append({"src": rel + "?v=" + md5(OUT + rel)[:8], "w": im.width, "h": im.height, "alt": "%d화 %d쪽 %s" % (e["n"], i + 1, p.get("name", ""))})
        book_eps.append({"n": e["n"], "t": e["title"], "pages": ps})
    meta = {"v": 1, "kind": "comic", "maker": "slop-studio", "title": info["title"], "author": info["author"], "tags": info["tags"],
            "intro": "\n\n".join(info["intro"]), "episodes": len(book_eps), "last": book_eps[-1]["n"],
            "pages": sum(len(e["pages"]) for e in book_eps), "cover": book_eps[0]["pages"][0]["src"], "updated": time.strftime("%Y-%m-%d")}
    tpl = open(TPL, encoding="utf-8").read()
    for k in ("%TITLE%", "%META%", "%BOOK%"):
        if tpl.count(k) != 1: raise SystemExit("발행본틀.html 에 %s 가 %d번 있어요(하나여야 한다)." % (k, tpl.count(k)))
    doc = tpl.replace("%TITLE%", H.escape(info["title"])).replace("%META%", js_json(meta)).replace("%BOOK%", js_json({"eps": book_eps}))
    open(OUT + "index.html", "w", encoding="utf-8").write(doc)
    json.dump(files, open(OUT + "files.json", "w", encoding="utf-8"), ensure_ascii=False)
    new_imgs = [f for f in files if old.get(f) != md5(OUT + f)]
    gone = sorted(set(old) - set(files))
    json.dump(new_imgs, open(OUT + "바뀐그림.json", "w", encoding="utf-8"), ensure_ascii=False)
    check(OUT + "index.html")
    rec_out = {"upto": book_eps[-1]["n"], "eps": fp, "made": time.strftime("%Y-%m-%d %H:%M")}
    if posted is not None:
        rec_out["올린그림"] = posted
    json.dump(rec_out, open(rec_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    size = sum(os.path.getsize(OUT + f) for f in files) + len(doc.encode())
    print("발행본: %s — 「%s」 %s · %d화 · %d쪽 · %.1fMB" % (OUT, meta["title"], meta["author"], len(book_eps), meta["pages"], size / 1e6))
    for e in book_eps:
        print("  %3d화 %-16s %d쪽%s" % (e["n"], e["t"] or "", len(e["pages"]), "   ← 바뀜" if e["n"] in changed else ""))
    if drafts:
        print("  ! 글자를 얹은 완성본이 없어 원화를 실은 쪽: %s" % ", ".join(drafts))
    print("  점검 통과")
    if old:
        print("  바뀐 그림 %d장%s (%s)" % (len(new_imgs), (": " + ", ".join(new_imgs)) if new_imgs else " — 그림은 그대로, index.html 만 올리면 된다",
                                         "마지막으로 올린 것과 견줌" if posted is not None else "직전에 만든 판과 견줌 — 올린 뒤 --올렸음 으로 기록해 두면 다음엔 올린 것과 견준다"))
        if gone:
            print("  없어진 그림 %d장: %s — 올릴 때 files 에 {경로: null} 로 지운다(남겨 둬도 안 보인다)" % (len(gone), ", ".join(gone)))
    if hide:
        with M.lock():                  # 그림을 만드는 사이의 저장을 덮지 않게 다시 읽어 숨김만 얹는다
            fresh = M.load(book)
            before, after = M.set_hidden(fresh, add=[e["n"] for e in eps])
            if before != after:
                M.save(book, fresh, "발행 숨김")
            print('\n교정지에서 숨김: %s화 — 교정지를 다시 만들어(python3 도구/교정지생성.py "%s" --out="교정지/%s") 그 책 교정지 주소에도 올린다.'
                  % (",".join(map(str, sorted(after))), book, book))
    if changed:
        print("\n발행 뒤 바뀐 화: %s — 발행본을 같은 주소로 다시 올린다." % ", ".join("%d화" % n for n in changed))
    how = "Artifact publish file_path=발행본/%s/index.html, root=발행본/%s, files=files.json 의 목록" % (book, book)
    if info["url"]:
        how = how.replace("files=files.json 의 목록", "files=바뀐그림.json 의 목록(올린 적 있는 그림은 서버에 남는다)")
        print("\n발행: 같은 주소로 — %s, url=%s (capabilities 는 넘기지 않는다)" % (how, info["url"]))
        print('올린 뒤: python3 도구/발행본생성.py "%s" --올렸음' % book)
    else:
        print("\n발행: 처음이다 — %s (url 없이). capabilities 는 필요 없다.\n돌아온 주소를 「%s/%s」 의 `주소:` 에 적어 두면 다음부터 같은 주소로 간다." % (how, book, INFO))


def posted_now(book):
    """지금 발행본 폴더의 그림 지문을 「올린 그림」으로 적는다 — 같은 주소에 올린 직후에 부른다."""
    OUT = M.ROOT + "발행본/" + book + "/"
    rec_path = OUT + "기록.json"
    if not os.path.exists(OUT + "files.json"):
        raise SystemExit("발행본이 아직 없어요: " + OUT)
    files = json.load(open(OUT + "files.json", encoding="utf-8"))
    rec = json.load(open(rec_path, encoding="utf-8")) if os.path.exists(rec_path) else {}
    rec["올린그림"] = {f: md5(OUT + f) for f in files}
    rec["올림"] = time.strftime("%Y-%m-%d %H:%M")
    json.dump(rec, open(rec_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump([], open(OUT + "바뀐그림.json", "w", encoding="utf-8"))
    print("올린 그림 %d장을 기록했다 — 다음 바뀐그림.json 은 이것과 견준다." % len(files))


if __name__ == "__main__":
    a = sys.argv[1:]
    args = [x for x in a if not x.startswith("--")]
    if not args: raise SystemExit(__doc__)
    up = next((x.split("=", 1)[1] for x in a if x.startswith("--upto=")), "0")
    if not up.isdigit(): raise SystemExit("--upto=N 은 화 번호예요.")
    if "--올렸음" in a:
        posted_now(args[0])
    else:
        make(args[0], int(up), "--hide" in a, "--refresh" in a)
