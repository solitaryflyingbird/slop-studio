# -*- coding: utf-8 -*-
"""만화 스튜디오 · 슬롭스튜디오 공용 모듈 — 책(만화.json) 하나와 그것을 다루는 기저 동사들.

한 문장: 도구는 책의 쪽을 교정지에서 온 고침 · 그리기 요청대로 바꾸고, 원화 위에 칸과 글자를 얹어 완성본을 찍는다.

원본(SSOT)은 책 폴더의 `만화.json` 하나. 나머지(만화판/ 완성본, 교정지/)는 전부 거기서 유도해 매번 새로 만든다.
  pages[]: 쪽. id, name, file(채택한 원화), els(글자층), panels(칸), versions(판본), refs, refNotes, cuts, memo, draft,
           ep(있으면 이 쪽부터 새 화 · 값은 화 이름)
  hide   : 교정지에서 숨긴 화(그 화에 든 쪽 id 하나씩). 없으면 키도 없다
  els[]  : t = cap / say / shout / think / big / band / sfx / img
좌표는 원화 픽셀 기준(쪽은 1024x1536). 형식은 일반판 · API판과 같다(바꾸지 않는다).

기저 동사 (모든 도구가 이것들의 합성):
  책      load · save · page · book_dir · ref_path
  화      episodes · hidden_eps · set_hidden (쪽의 "ep" 로 화를 나누고, data["hide"] 로 교정지에서 숨긴다)
  칸      panel_shape · panel_at · poly_mask · frame_line · fit_xform · compose_panels · layout_guide
  글자    draw_el (글자 하나) — say_mask · stamp · draw_text · skin_image 를 쓴다
  찍기    render = compose_panels → draw_el × 글자 수 → 만화판/ 저장
  요청    art_pending (글자 그림을 그릴 차례인가 — 교정지 artPending 과 같은 규칙)
  찾기    detect_panels (흰 홈으로 칸 사각형)

교정지(JS)에 같은 셈이 하나 더 있다: say_geom↔sayGeom · skin_scale↔skinScale · fit_xform↔layoutSvg · border_w↔BW · art_pending↔artPending.
브라우저와 PIL 로 나뉜 물리적 경계라 하나로 못 합친다. 동기화 지점은 시험/짝맞춤.test.js 하나 — 두 쪽에 같은 입력을 넣어 같은 값이 나오는지 본다.
"""
import os, json, math, random, shutil, time, fcntl, hashlib, tempfile, contextlib
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

# 이 도구 폴더의 한 칸 위가 책 폴더들의 뿌리. 다른 작품에 쓰려면 폴더를 통째로 복사한다.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/"
TRASH = ROOT + "쓰레기통/"
GOTH = "/System/Library/Fonts/AppleSDGothicNeo.ttc"
MYEONG = "/System/Library/Fonts/Supplemental/AppleMyungjo.ttf"
W_IDX = {"regular": 0, "medium": 2, "semibold": 4, "bold": 6, "extrabold": 14, "heavy": 16}
FX_DIR = "효과음/"          # 효과음 그림(els img)과 글자 그림(e.skin)이 같이 사는 곳
SKIN_DIR = FX_DIR
SAY_T = ("say", "shout", "think")
DEF_SIZE = {"say": 34, "shout": 34, "think": 34, "sfx": 60, "big": 120}


# ── 책 ─────────────────────────────────────────────────
def book_dir(book):
    return ROOT + book + "/"

def load(book):
    return json.load(open(book_dir(book) + "만화.json", encoding="utf-8"))

def trash_path(name):
    """쓰레기통 안의 겹치지 않는 경로. 이름에 초 단위 시각을 넣어도 1초 안에 두 번이면 겹쳐
    앞 백업을 덮거나(복사) 멈췄다(옮기기) — 있으면 「 (2)」 「 (3)」 …을 붙인다(2026-12-04)."""
    os.makedirs(TRASH, exist_ok=True)
    stem, ext = os.path.splitext(name) if os.path.splitext(name)[1] in (".bak", ".json", ".png", ".jpg") else (name, "")
    path, k = TRASH + name, 2
    while os.path.exists(path):
        path, k = TRASH + "%s (%d)%s" % (stem, k, ext), k + 1
    return path

def backup(src, name):
    """지우지 않는다: 덮어쓰기 전에 쓰레기통으로 복사."""
    shutil.copy2(src, trash_path(name))

@contextlib.contextmanager
def lock():
    """만화.json 을 읽고 고쳐 쓰는 동안 잡는 잠금(이 폴더 하나에 하나). load → 고침 → save 를 통째로 이 안에서 한다.
    그리기가 몇 분 걸려 그린 판본을 얹는 사이 다른 도구가 옛 내용으로 덮어쓰지 않게(2026-12-04). 겹쳐 잡지 않는다(같은 프로세스에서도 막힌다)."""
    path = os.path.join(tempfile.gettempdir(), "slop-그리기-%s.lock" % hashlib.md5(ROOT.encode()).hexdigest()[:8])
    with open(path, "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)

def save(book, data, why="고침"):
    """만화.json 을 쓰는 유일한 길. 쓰레기통 백업 → 임시 파일 → 바꿔치기."""
    p = book_dir(book) + "만화.json"
    if os.path.exists(p):
        backup(p, "만화.json %s %s %s.bak" % (book, why, time.strftime("%m%d-%H%M%S")))
    data["stamp"] = "%x" % (int(time.time()) & 0xffffff)
    tmp = p + ".tmp"
    json.dump(data, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, p)
    return data["stamp"]

def ref_path(book, f):
    """참조 그림 경로. 절대 경로는 그대로, 상대 경로(API판에서 내보낸 책의 '참조/…')는 책 폴더 기준."""
    return f if os.path.isabs(f) else book_dir(book) + f

def blank(p):
    """아직 그림이 없는 쪽인가 — 글자 전(draft)인데 채택한 원화가 판본이 아니다(쪽 더하기 · 새책의 흰 쪽, 그렸지만 채택 전)."""
    return bool(p.get("draft")) and p["file"] not in [v["file"] for v in p.get("versions") or []]

def page(data, pid):
    for p in data["pages"]:
        if p["id"] == pid:
            return p
    raise KeyError(pid)


# ── 화 ─────────────────────────────────────────────────
# 쪽을 화로 묶는다(2026-12-03). 쪽에 "ep" 가 있으면 그 쪽부터 새 화이고, 값은 화 이름(빈 글이면 이름 없음).
# 첫 쪽은 늘 1화의 시작이다. 번호는 쪽 순서대로 매긴다 — 화 경계는 원고가 정한다(슬롭라이터의 비트 구분선과 같은 생각).
# 숨김: data["hide"] = [쪽 id, …] — 그 쪽이 든 화를 교정지에서 뺀다. 화 번호가 아니라 쪽 id 로 적어서,
# 앞에 새 화를 끼워 번호가 밀려도 숨긴 화가 그대로다. 숨김은 교정지에서만이다 — 만화.json · 발행본은 그대로다.
def episodes(data):
    """[{n, title, pages}] — pages 는 data["pages"] 의 쪽 그대로."""
    eps = []
    for i, p in enumerate(data["pages"]):
        if i == 0 or "ep" in p:
            eps.append({"n": len(eps) + 1, "title": (p.get("ep") or "").strip(), "pages": []})
        eps[-1]["pages"].append(p)
    return eps

def hidden_eps(data):
    """숨긴 화 번호들."""
    hid = set(data.get("hide") or [])
    return {e["n"] for e in episodes(data) if any(p["id"] in hid for p in e["pages"])}

def set_hidden(data, add=(), remove=()):
    """화 번호로 숨김을 고친다. (전, 후) 화 번호 집합을 돌려준다. 저장은 부르는 쪽이 save() 로."""
    eps = {e["n"]: e for e in episodes(data)}
    bad = [n for n in list(add) + list(remove) if n not in eps]
    if bad:
        raise SystemExit("없는 화예요: %s (이 책은 %d화까지)" % (", ".join(map(str, bad)), len(eps)))
    before = hidden_eps(data)
    hid = [h for h in (data.get("hide") or []) if not any(h in [p["id"] for p in eps[n]["pages"]] for n in remove)]
    for n in add:
        if n not in hidden_eps(dict(data, hide=hid)):
            hid.append(eps[n]["pages"][0]["id"])
    if hid: data["hide"] = hid
    else: data.pop("hide", None)
    return before, hidden_eps(data)


# ── 칸 ─────────────────────────────────────────────────
# 교정지 「칸 → 모양 바꾸기」. 칸마다
#   r   [x,y,w,h]: 칸 상자. q 가 있으면 q 를 감싸는 상자(교정지가 q 와 함께 고친다 — 형식 호환 때문에 저장은 둔다)
#   src [x,y,w,h]: 이 칸 그림을 원화의 어디서 가져오나(모양 바꾸기를 켤 때의 r)
#   q   [[x,y]×4]: 사다리꼴 틀(왼위 · 오위 · 오아래 · 왼아래). 없으면 r 직사각형
#   v   {s}: 더 키우기(1 이상). 1 = 틀에 꼭 맞음
# src 가 있는 칸만 다시 짠다: src · 새 틀 자리를 하얗게 → 그림(src 의 테두리 안쪽)을 틀 상자에 꽉 차게 키워 틀 모양으로 오려 붙임 → 틀 선.
def panel_shape(c):
    if c.get("q"): return [tuple(v) for v in c["q"]]
    x, y, w, h = c["r"]; return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]

def bbox(pts):
    xs, ys = [v[0] for v in pts], [v[1] for v in pts]
    return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)

def panel_at(p, pt):
    """pt 가 든 첫 칸의 상자(r), 없으면 None."""
    x, y = pt
    return next((c["r"] for c in p.get("panels", []) if c["r"][0] <= x <= c["r"][0] + c["r"][2] and c["r"][1] <= y <= c["r"][1] + c["r"][3]), None)

def border_w(W):
    return max(3, round(W / 200))

def poly_mask(size, shapes):
    """여러 다각형 안쪽만 255 인 마스크."""
    m = Image.new("L", size, 0); d = ImageDraw.Draw(m)
    for sh in shapes: d.polygon(sh, fill=255)
    return m

def frame_line(d, c, width):
    sh = panel_shape(c); d.line(sh + [sh[0]], fill="black", width=width, joint="curve")

def fit_xform(c, W):
    """(원화에서 잘라 올 상자, 배율 k, 붙일 왼위 x, y) — 교정지 layoutSvg 와 같은 셈."""
    x, y, w, h = c["src"]; ins = border_w(W) * 2
    ix, iy, iw, ih = x + ins, y + ins, max(1, w - 2 * ins), max(1, h - 2 * ins)
    fx, fy, fw, fh = bbox(panel_shape(c))
    k = max(fw / iw, fh / ih) * max(1, (c.get("v") or {}).get("s", 1) or 1)
    return (ix, iy, iw, ih), k, fx + fw / 2 - k * iw / 2, fy + fh / 2 - k * ih / 2

def compose_panels(im, p):
    ps = [c for c in p.get("panels", []) if c.get("src")]
    if not ps: return im
    W, H = im.size
    out = im.copy(); d = ImageDraw.Draw(out)
    for c in ps:
        x, y, w, h = c["src"]; d.rectangle([x, y, x + w, y + h], fill="white"); d.polygon(panel_shape(c), fill="white")
    for c in ps:
        (ix, iy, iw, ih), k, px, py = fit_xform(c, W)
        piece = im.crop((round(ix), round(iy), round(ix + iw), round(iy + ih)))
        piece = piece.resize((max(1, round(iw * k)), max(1, round(ih * k))), Image.LANCZOS)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        layer.paste(piece, (round(px), round(py)))
        out.paste(layer.convert("RGB"), (0, 0), ImageChops.multiply(poly_mask((W, H), [panel_shape(c)]), layer.split()[3]))
    for c in ps: frame_line(d, c, border_w(W))
    return out

def layout_guide(p, size):
    """칸 배치도: 흰 바탕에 틀 선만. 쪽 다시 그릴 때 이 배치를 따르게 준다."""
    g = Image.new("RGB", size, "white"); d = ImageDraw.Draw(g)
    for c in p.get("panels", []): frame_line(d, c, border_w(size[0]) * 2)
    return g


# ── 글자 ── 옛 letter2.py 와 같은 결과(옮긴 뒤 픽셀 비교로 확인) ──
_fc = {}
def font(kind, size):
    key = (kind, size)
    if key not in _fc:
        _fc[key] = ImageFont.truetype(MYEONG, size) if kind == "myeong" else ImageFont.truetype(GOTH, size, index=W_IDX[kind])
    return _fc[key]

def measure(text, f, lead):
    lines = text.split("\n")
    ws = []
    for ln in lines:
        b = f.getbbox(ln or " ")
        ws.append(b[2] - b[0])
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * lead)
    return lines, max(ws), lh * len(lines) - (lh - (asc + desc)), lh, ws

def draw_text(d, text, cx, cy, f, lead=1.18, fill="black", stroke=0, sfill="white", align="c"):
    lines, tw, th, lh, ws = measure(text, f, lead)
    y = cy - th / 2
    for ln, w in zip(lines, ws):
        b = f.getbbox(ln or " ")
        x = cx - w / 2 - b[0] if align == "c" else cx - tw / 2 - b[0]
        d.text((x, y), ln, font=f, fill=fill, stroke_width=stroke, stroke_fill=sfill)
        y += lh

def stamp(im, mask, border, fill=(255, 255, 255), line=(0, 0, 0), shadow=False):
    """마스크 모양을 테두리 두께만큼 부풀려 선으로, 안을 fill 로 찍는다."""
    big = mask.filter(ImageFilter.MaxFilter(border * 2 + 1)) if border else mask
    if shadow:
        sh = big.filter(ImageFilter.GaussianBlur(6))
        im.paste((0, 0, 0), (5, 7), sh.point(lambda v: v * 0.35))
    im.paste(line, (0, 0), big)
    im.paste(fill, (0, 0), mask)

def star(cx, cy, rx, ry, n, rnd, hi, lo, phase=0.0):
    """뾰족한 별 모양 꼭짓점 n*2 개. 바깥 꼭짓점 배율 = hi(rnd), 안쪽 = lo."""
    pts = []
    for i in range(n * 2):
        a = math.pi * 2 * i / (n * 2) + phase
        k = hi(rnd) if i % 2 == 0 else lo
        pts.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
    return pts

def tail_poly(cx, cy, rx, ry, tx, ty, base=0.22):
    ang = math.atan2(ty - cy, tx - cx)
    p1 = (cx + rx * 0.75 * math.cos(ang - base), cy + ry * 0.75 * math.sin(ang - base))
    p2 = (cx + rx * 0.75 * math.cos(ang + base), cy + ry * 0.75 * math.sin(ang + base))
    return [p1, (tx, ty), p2]

def circle(d, x, y, r):
    d.ellipse([x - r, y - r, x + r, y + r], fill=255)

def say_geom(e):
    """말풍선 반지름(rx, ry)과 글꼴. 글 · 크기 · 굵기 · 여백으로 정해진다."""
    f = font(e.get("w", "bold"), e.get("size", 34))
    lines, tw, th, lh, _ = measure(e["text"], f, 1.18)
    rx = tw / 2 * 1.30 + e.get("pad", 26)
    ry = th / 2 * 1.42 + e.get("pad", 26) * 0.8
    return max(rx, ry * 1.05), ry, f

def say_mask(e, size):
    """말풍선 모양 마스크(꼬리 포함)와 테두리 두께, 글꼴."""
    rx, ry, f = say_geom(e)
    cx, cy = e["c"]
    m = Image.new("L", size, 0); md = ImageDraw.Draw(m)
    kind = e["t"]
    if kind == "shout":
        md.polygon(star(cx, cy, rx, ry, e.get("spikes", 22), random.Random(e["text"]), lambda r: 1.28 + r.uniform(-0.06, 0.12), 0.98), fill=255)
    else:
        md.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=255)
    if kind == "think":
        for i in range(14):
            a = math.pi * 2 * i / 14
            circle(md, cx + rx * 0.92 * math.cos(a), cy + ry * 0.92 * math.sin(a), min(rx, ry) * 0.36)
    if e.get("tail"):
        tx, ty = e["tail"]
        if kind == "think":
            for j, s in enumerate((0.55, 0.78, 0.93)):
                circle(md, cx + (tx - cx) * s, cy + (ty - cy) * s, 16 - j * 5)
        else:
            md.polygon(tail_poly(cx, cy, rx, ry, tx, ty, e.get("tw", 0.20)), fill=255)
    return m, (3 if kind != "shout" else 4), f

# ── 글자 그림(skin) ── 교정지 「특별하게」에 적은 것(e.art · e.artRef)을 그리기.py 글자 가 4안으로 그려 효과음/ 에 두고 e.cands 에 쌓는다.
#   e.skin = 고른 안 하나 {"file", "box": [dx, dy, w, h] (e.c 기준, 쪽 픽셀), "req", "ref"?, "round", "base"}
#   말풍선: 그림이 모양을 대신하고 글은 그 위에 찍는다. 효과음 · 강조 글자: 그림이 글자까지 전부(rot 은 렌더 때 돌린다).
def skin_scale(e):
    """그린 때(skin.base)보다 지금 크기가 얼마나 바뀌었나 (sx, sy). 말풍선은 풍선 반지름 비, 효과음 · 강조 글자는 글자 크기 비."""
    b = e["skin"].get("base")
    if not b: return 1.0, 1.0
    if e["t"] in SAY_T:
        rx, ry, _ = say_geom(e); rx0, ry0, _ = say_geom(dict(e, **b))
        return rx / rx0, ry / ry0
    k = e.get("size", DEF_SIZE[e["t"]]) / b["size"]
    return k, k

def skin_base(e):
    """그릴 때 붙여 두는 기준. 나중에 크기 · 글이 바뀌면 이것과 견준다."""
    b = {"size": e.get("size", DEF_SIZE[e["t"]]), "text": e["text"]}
    for k in ("w", "pad"):
        if k in e: b[k] = e[k]
    return b

def skin_image(book, e):
    """글자 그림을 지금 크기 · 기울기에 맞춰 (그림, 붙일 왼쪽 위). 크기는 c 를 기준으로 늘고, 기울기도 c 를 축으로 돈다(교정지 미리보기와 같음)."""
    sk = e["skin"]; dx, dy, w, h = sk["box"]
    sx, sy = skin_scale(e)
    g = Image.open(book_dir(book) + SKIN_DIR + sk["file"]).convert("RGBA").resize((max(1, round(w * sx)), max(1, round(h * sy))), Image.LANCZOS)
    cx, cy = e["c"]
    ox, oy = (dx + w / 2) * sx, (dy + h / 2) * sy        # c 에서 그림 가운데까지
    rot = e.get("rot", 0) if e["t"] not in SAY_T else 0
    if rot:
        g = g.rotate(rot, expand=True, resample=Image.BICUBIC)
        t = math.radians(rot)                              # 화면에서 반시계로 rot 도
        ox, oy = ox * math.cos(t) + oy * math.sin(t), -ox * math.sin(t) + oy * math.cos(t)
    return g, (int(round(cx + ox - g.width / 2)), int(round(cy + oy - g.height / 2)))

def has_skin(e, book):
    return bool(e.get("skin")) and os.path.exists(book_dir(book) + SKIN_DIR + e["skin"]["file"])

def art_pending(e):
    """글자 그림을 그릴 차례인가. 요청 = 적은 글(art) + 붙인 스타일 그림(artRef). 같은 요청으로 그린 안이 있으면 아니다(redo 면 또)."""
    art, ref = (e.get("art") or "").strip(), e.get("artRef") or ""
    if not art and not ref: return False
    return bool(e.get("redo")) or not any((c.get("req") or "") == art and (c.get("ref") or "") == ref for c in (e.get("cands") or []) + [e.get("skin") or {}])

def paste_rgba(im, g, xy):
    base = im.convert("RGBA"); lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); lay.paste(g, xy, g)
    base.alpha_composite(lay); im.paste(base.convert("RGB"))

def el_say(im, e, book=None):
    """말풍선 · 외침 · 속말. book 을 주면(그림이 있을 때) 글자 그림이 풍선 모양을 대신한다."""
    m, border, f = say_mask(e, im.size)
    if e.get("skin") and book: paste_rgba(im, *skin_image(book, e))
    else: stamp(im, m, border)
    cx, cy = e["c"]
    draw_text(ImageDraw.Draw(im), e["text"], cx, cy + e.get("dy", 0), f)

def el_cap(im, e):
    f = font(e.get("font", "bold"), e.get("size", 30))
    lines, tw, th, lh, ws = measure(e["text"], f, e.get("lead", 1.32))
    pd = e.get("pad", (26, 20))
    px, py = pd if isinstance(pd, (list, tuple)) else (pd, pd)
    w, h = tw + px * 2, th + py * 2
    x, y = e["at"]
    anchor = e.get("anchor", "lt")
    if anchor[0] == "r": x -= w
    if anchor[0] == "c": x -= w / 2
    if anchor[1] == "b": y -= h
    if anchor[1] == "c": y -= h / 2
    dark = e.get("dark", False)
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rectangle([x, y, x + w, y + h], fill=255)
    if dark: stamp(im, m, 2, fill=(14, 14, 18), line=(245, 245, 245))
    else: stamp(im, m, 2, fill=(253, 252, 248), shadow=e.get("shadow", False))
    d = ImageDraw.Draw(im)
    yy = y + py
    for ln, lw in zip(lines, ws):
        b = f.getbbox(ln or " ")
        xx = (x + w / 2 - lw / 2 - b[0]) if e.get("align", "c") == "c" else x + px - b[0]
        d.text((xx, yy), ln, font=f, fill=(240, 240, 240) if dark else (20, 20, 24))
        yy += lh

def el_big(im, e):
    f = font(e.get("w", "heavy"), e.get("size", 120))
    cx, cy = e["c"]
    lines, tw, th, lh, _ = measure(e["text"], f, 1.05)
    if e.get("burst"):
        pts = star(cx, cy, tw / 2 * 1.25 + 30, th / 2 * 1.5 + 30, 18, random.Random(e["text"] + "b"), lambda r: 1.35 + r.uniform(-0.1, 0.2), 0.92, 0.1)
        stamp(im, poly_mask(im.size, [pts]), 4)
    if e.get("lines"):
        rnd = random.Random(e["text"] + "l")
        lay = Image.new("L", im.size, 0); ld = ImageDraw.Draw(lay)
        r0 = max(tw, th) * 0.62
        x0, y0, x1, y1 = e.get("clip", (0, 0, im.width, im.height))
        for i in range(90):
            a = rnd.uniform(0, math.pi * 2)
            r1 = r0 + rnd.uniform(0, 30)
            r2 = r1 + rnd.uniform(60, 220)
            wd = rnd.uniform(0.004, 0.012)
            ld.polygon([(cx + r1 * math.cos(a), cy + r1 * math.sin(a) * 0.7),
                        (cx + r2 * math.cos(a - wd), cy + r2 * math.sin(a - wd) * 0.7),
                        (cx + r2 * math.cos(a + wd), cy + r2 * math.sin(a + wd) * 0.7)], fill=255)
        clipm = Image.new("L", im.size, 0); ImageDraw.Draw(clipm).rectangle([x0, y0, x1, y1], fill=255)
        im.paste(tuple(e.get("lcol", (255, 255, 255))), (0, 0), ImageChops.multiply(lay, clipm))
    sh = Image.new("L", im.size, 0)
    draw_text(ImageDraw.Draw(sh), e["text"], cx + 6, cy + 8, f, 1.05, fill=255, stroke=e.get("stroke", 9), sfill=255)
    im.paste((0, 0, 0), (0, 0), sh.filter(ImageFilter.GaussianBlur(5)).point(lambda v: v * 0.5))
    draw_text(ImageDraw.Draw(im), e["text"], cx, cy, f, 1.05, fill=tuple(e.get("fill", (255, 255, 255))),
              stroke=e.get("stroke", 9), sfill=tuple(e.get("sfill", (12, 12, 16))))

def el_band(im, e):
    y0, y1 = e["y"]
    d = ImageDraw.Draw(im)
    x0, x1 = e.get("x", (0, im.width))
    d.rectangle([x0, y0, x1, y1], fill=(8, 8, 10))
    draw_text(d, e["text"], (x0 + x1) / 2, (y0 + y1) / 2, font(e.get("font", "bold"), e.get("size", 32)), fill=(240, 240, 240))

def el_sfx(im, e):
    f = font(e.get("w", "heavy"), e.get("size", 60))
    st = e.get("stroke", 6)
    lines, tw, th, lh, ws = measure(e["text"], f, 1.18)          # 교정지(meas · lead 1.18)와 같은 셈
    pad = st + 12
    lay = Image.new("RGBA", (int(tw + pad * 2), int(th + pad * 2)), (0, 0, 0, 0))
    draw_text(ImageDraw.Draw(lay), e["text"], lay.width / 2, lay.height / 2, f, lead=1.18,
              fill=tuple(e.get("fill", (255, 255, 255))), stroke=st, sfill=tuple(e.get("sfill", (12, 12, 16))))
    lay = lay.rotate(e.get("rot", 0), expand=True, resample=Image.BICUBIC)
    cx, cy = e["c"]
    im.paste(lay, (int(cx - lay.width / 2), int(cy - lay.height / 2)), lay)

def fx_image(book, name):
    """효과음 그림 — 투명 여백을 깎아서(교정지 미리보기와 같은 비율)."""
    g = Image.open(book_dir(book) + FX_DIR + name).convert("RGBA")
    return g.crop(g.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox())

def el_img(im, e, book):
    g = fx_image(book, e["file"])
    w = e["w"]; h = round(g.height * w / g.width)
    g = g.resize((w, h), Image.LANCZOS)
    if e.get("rot"):
        g = g.rotate(e["rot"], expand=True, resample=Image.BICUBIC)
    cx, cy = e["c"]
    base = im.convert("RGBA")
    base.alpha_composite(g, (int(cx - g.width / 2), int(cy - g.height / 2)))
    im.paste(base.convert("RGB"))

PLAIN = {"cap": el_cap, "big": el_big, "band": el_band, "sfx": el_sfx}   # 글자 그림 없이 찍는 것

def draw_el(im, e, book=None):
    """글자 하나를 im 에 찍는다. book 이 있으면 효과음 그림 · 글자 그림(skin)을 그 책 폴더에서 찾는다."""
    t = e["t"]
    if t == "img": return el_img(im, e, book)
    skinned = book is not None and has_skin(e, book)
    if t in SAY_T: el_say(im, e, book if skinned else None)
    elif skinned: paste_rgba(im, *skin_image(book, e))        # sfx · big
    else: PLAIN[t](im, e)


# ── 찍기 ───────────────────────────────────────────────
def render(book, p, out_dir="만화판"):
    """원화 → 칸 짜기 → 글자층을 얹어 out_dir/ 에 저장. 만화판/ 의 같은 이름 파일은 쓰레기통에 먼저 백업."""
    B = book_dir(book)
    im = compose_panels(Image.open(B + "원화/" + p["file"]).convert("RGB"), p)
    for e in p["els"]: draw_el(im, e, book)
    os.makedirs(B + out_dir, exist_ok=True)
    out = B + out_dir + "/" + p["file"]
    if os.path.exists(out) and out_dir == "만화판":
        backup(out, "만화판 %s %s %s" % (book, time.strftime("%m%d-%H%M%S"), p["file"].replace("/", "·")))   # 하위 폴더 판본도 백업되게
    im.save(out)
    return out


# ── 칸 찾기 ────────────────────────────────────────────
def detect_panels(path, white=232, gap_frac=0.985, min_gap=6, min_side=90):
    """흰 홈(가로·세로로 거의 하얀 줄)을 따라 쪽을 재귀로 잘라 칸 사각형을 찾는다.
    인물이 테두리를 넘는 곳은 홈이 끊겨 칸이 합쳐질 수 있다. 그럴 땐 교정지에서 칸을 손으로 고친다."""
    im = Image.open(path).convert("L")
    S = 4
    sm = im.resize((im.width // S, im.height // S), Image.BOX)
    W, H = sm.size
    px = sm.load()
    wt = [[1 if px[x, y] >= white else 0 for x in range(W)] for y in range(H)]
    row = lambda y, x0, x1: sum(wt[y][x0:x1])
    col = lambda x, y0, y1: sum(wt[y][x] for y in range(y0, y1))

    def gaps(vals, n):
        out, run = [], None
        for i, v in enumerate(vals):
            if v >= gap_frac * n:
                if run is None: run = i
            else:
                if run is not None and i - run >= max(1, min_gap // S): out.append((run, i))
                run = None
        if run is not None: out.append((run, len(vals)))
        return out

    def cut_segments(g, lo, hi):
        # 홈 사이의 내용 구간. 양 끝 여백 홈은 버린다.
        bounds, cur = [], lo
        for a, b in g:
            a += lo; b += lo
            if a - cur > 0: bounds.append((cur, a))
            cur = b
        if hi - cur > 0: bounds.append((cur, hi))
        return [(a, b) for a, b in bounds if (b - a) * S >= min_side]

    def split(x0, y0, x1, y1, depth=0):
        w, h = x1 - x0, y1 - y0
        if depth > 6 or w * S < min_side or h * S < min_side:
            return [(x0, y0, x1, y1)]
        segs = cut_segments(gaps([row(y, x0, x1) for y in range(y0, y1)], w), y0, y1)
        if len(segs) > 1: return [r for a, b in segs for r in split(x0, a, x1, b, depth + 1)]
        segs = cut_segments(gaps([col(x, y0, y1) for x in range(x0, x1)], h), x0, x1)
        if len(segs) > 1: return [r for a, b in segs for r in split(a, y0, b, y1, depth + 1)]
        return [(x0, y0, x1, y1)]

    out = []
    for x0, y0, x1, y1 in split(0, 0, W, H):
        # 가장자리 흰 여백 깎기
        while y0 < y1 - 1 and row(y0, x0, x1) >= gap_frac * (x1 - x0): y0 += 1
        while y1 - 1 > y0 and row(y1 - 1, x0, x1) >= gap_frac * (x1 - x0): y1 -= 1
        while x0 < x1 - 1 and col(x0, y0, y1) >= gap_frac * (y1 - y0): x0 += 1
        while x1 - 1 > x0 and col(x1 - 1, y0, y1) >= gap_frac * (y1 - y0): x1 -= 1
        if (x1 - x0) * S >= min_side and (y1 - y0) * S >= min_side:
            out.append([x0 * S, y0 * S, (x1 - x0) * S, (y1 - y0) * S])
    out.sort(key=lambda r: (r[1] // 60, r[0]))
    return out
