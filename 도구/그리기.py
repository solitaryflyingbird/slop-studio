# -*- coding: utf-8 -*-
"""교정지에서 온 그리기 요청을 처리한다. 열쇠는 환경변수 K 로만 받는다. 파일에 쓰지 않는다.
사용:
  python3 그리기.py 칸 <책> <쪽> <칸id> "<지시(영문 프롬프트)>" [fix|new]
  python3 그리기.py 쪽 <책> <쪽> "<지시>" [칸,칸]   — 칸 모양을 바꿨으면 배치도대로. 칸을 주면 그 칸들만 새 틀에 맞춰 바꿔 끼움
  python3 그리기.py 새쪽 <책> <앞 쪽> "<지시>"        — 앞 쪽 그림체로 그 뒤에 새 쪽(draft, 칸 자동)
  python3 그리기.py 시트 <책> <참조 키> "<이름>" "<지시>" — 맨바닥에서 캐릭터 시트를 그려 refs 에 넣음(참조/<키>.png)
  python3 그리기.py 글자 <책> <쪽> <글자 번호(1부터)> "<지시>" — 말풍선 · 효과음 · 강조 글자 하나를 2×2 = 4안으로 그려 나눈다(e.cands, 첫 안을 e.skin)
그리는 쪽: K 가 있으면 OpenAI API, 없으면 코덱스(codex exec, ChatGPT 로그인). 그림=api|codex 로 고정 가능.
결과는 원화/ 에 새 판본 파일로 저장하고 만화.json 의 versions 에 붙인다(채택은 교정지에서 사용자가).
- 칸 fix : 지금 채택된 원화에서 그 칸 사각형만 마스크로 열어 고친다. 나머지는 그대로.
- 칸 new : 같은 방식이되 칸 안을 새 장면으로 다시 그리라고 지시한다.
- 쪽     : 지금 원화를 첫 그림으로 주고 쪽 전체를 지시대로 다시 그린다.
참조(refs): 캐릭터 시트 키(A, S, 견본) 또는 '쪽:<id>'(그 쪽의 채택 원화).

짜임 — 명령 다섯은 모두 같은 동사 다섯의 합성이다:
  참조 모으기(ref_files) → 프롬프트 짓기(*_prompt) → 그리기(draw / draw_new) → [일부만 붙이기(paste_where)] → 판본 붙이기(add_version)
"""
import os, sys, io, json, glob, base64, subprocess, tempfile, time, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 만화 as M
from PIL import Image, ImageDraw

# 그리는 쪽: K(OpenAI 키)가 있으면 API, 없으면 코덱스(`codex exec`, ChatGPT 로그인 — 키 없이 Codex 사용량으로).
#   그림=api|codex 로 직접 고를 수 있다. 코덱스는 `codex exec` 에 그림 파일을 붙여 부른다.
K = os.environ.get("K", "")
ENGINE = os.environ.get("그림") or ("api" if K else "codex")
CODEX = os.environ.get("CODEX") or shutil.which("codex") or os.path.expanduser("~/.local/bin/codex")
MODEL = os.environ.get("MODEL", "gpt-image-2.6-sunburst")
CODEX_MAX_IMAGES = 5     # 코덱스 그림 도구가 한 번에 받는 그림 수(바탕 그림 포함)
# 깔끔한 선·잡음 금지 — 모든 생성에 붙인다.
# 작품마다 붙일 그림 규칙(머리 모양 등)은 만화.json 의 "style" 칸(영문)에 적는다.
CLEAN = ("Crisp, stable line art with clean cel shading. No melting or wavering edges, no stray hair strands flying everywhere, "
         "no tiny sparkles, particles or smeared detail; keep the background orderly. ")
NO_TEXT = CLEAN + ("There is NO text of any kind: no speech balloons, no captions, no letters, no numbers, no sound effects, no watermark. "
           "Lettering is added later by hand. Everyone fully and modestly dressed.")

def no_text(data):
    """쪽 그림 프롬프트 꼬리: 책의 그림 규칙(style) + NO_TEXT."""
    return data["style"].strip() + " " + NO_TEXT if data.get("style") else NO_TEXT

def png_bytes(im):
    b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()

def open_png(png):
    return Image.open(io.BytesIO(png)).convert("RGB")


# ── 참조 모으기 ──────────────────────────────────────────
def ref_files(book, data, refs, notes=None):
    """참조 키 → [(파일, 설명)]. 키: 캐릭터 시트(A, S, 견본) / '쪽:<id>' / 'up:<자산 id>'(교정지에서 올린 그림, '참조 올림/'에 받아 둔 것).
    notes[키] 가 있으면 '무엇을 볼지'를 설명에 붙인다. 사용자가 쓴 한국어 그대로 붙이니 프롬프트에 영어로 풀어 쓰는 것은 호출하는 쪽 몫."""
    out, notes = [], notes or {}
    for r in refs:
        if r.startswith("쪽:"):
            q = M.page(data, r[2:])
            if M.blank(q):   # 채택 전 흰 쪽을 「끝난 쪽」이라며 보내던 자리(2026-12-05)
                raise SystemExit("참조 %s 는 아직 빈 쪽이에요(그린 판본을 채택하지 않음). 먼저 채택하거나 참조에서 빼요." % r)
            f, d = M.book_dir(book) + "원화/" + q["file"], "an earlier finished page of this same manga"
        elif r.startswith("up:"):
            fs = glob.glob(M.book_dir(book) + "참조 올림/" + r[3:] + ".*")
            if not fs: raise SystemExit("올린 그림을 먼저 받으세요: " + r)
            f, d = fs[0], "a reference image supplied by the author"
        elif r in data["refs"]:
            f, d = M.ref_path(book, data["refs"][r]["file"]), data["refs"][r]["name"]
        else:
            continue
        if notes.get(r): d += " — use it ONLY for: " + notes[r]
        out.append((f, d))
    return out

def ref_note(refs, first):
    """'Image n is …' 줄. first = 첫 참조 그림의 번호."""
    return " ".join("Image %d is %s." % (i + first, n) for i, (_, n) in enumerate(refs))

def files(refs):
    return [f for f, _ in refs]


# ── 그리기(엔진) ─────────────────────────────────────────
def call_codex(images, prompt, size):
    """codex exec 로 한 장. 입력 그림은 -i 로 붙이고, 프롬프트는 표준입력. 저장된 파일이 있으면 성공."""
    if len(images) > CODEX_MAX_IMAGES:   # 코덱스 그림 도구가 거절한다 — 몇 분 기다려 두 번 실패하던 것을 바로 멈춘다(2026-12-05)
        raise SystemExit("코덱스는 그림을 %d장까지만 받아요. 지금 %d장(바탕 1 + 참조 %d) — 그 쪽 참조(refs)를 줄여요."
                         % (CODEX_MAX_IMAGES, len(images), len(images) - 1))
    work = tempfile.mkdtemp(prefix="codex-그리기-")
    W_, H_ = map(int, size.split("x"))
    orient = "square" if W_ == H_ else ("landscape" if W_ > H_ else "portrait")
    head = ("Generate ONE image (%s %s) with your image generation tool, then save it in the current working directory as 'out.png'. "
            "Do not modify or create any other file. Pass the attached images to the image generation tool as input images, in order.\n\n" % (orient, size))
    pf = os.path.join(work, "prompt.txt"); open(pf, "w", encoding="utf-8").write(head + prompt + "\n")
    cmd = [CODEX, "exec", "--skip-git-repo-check", "-s", "workspace-write", "-C", work]
    for i, im in enumerate(images):      # 이름의 쉼표 · 공백 걱정 없게 복사해서 붙인다
        dst = os.path.join(work, "in%d%s" % (i, os.path.splitext(im)[1] or ".png")); shutil.copy(im, dst); cmd += ["-i", dst]
    cmd += ["-o", os.path.join(work, "last.txt"), "-"]
    for n in range(2):
        try:
            subprocess.run(cmd, stdin=open(pf, encoding="utf-8"), capture_output=True, timeout=1500)
        except subprocess.TimeoutExpired:
            print("코덱스 시간 초과, 다시"); continue
        out = os.path.join(work, "out.png")
        if os.path.exists(out):
            g = Image.open(out).convert("RGB")
            if g.size != (W_, H_): g = g.resize((W_, H_), Image.LANCZOS)   # 크기가 어긋나 오면 맞춘다
            return png_bytes(g)
        last = open(os.path.join(work, "last.txt"), encoding="utf-8").read()[-300:] if os.path.exists(os.path.join(work, "last.txt")) else ""
        if "usage limit" in last.lower() or "사용량" in last:   # 한도는 다시 해도 안 풀린다
            raise SystemExit("코덱스 사용량 한도: " + last.strip()[:200])
        print("코덱스가 그림을 안 남김, 다시:", last.strip())
    raise SystemExit("코덱스 실패 (작업 폴더 %s)" % work)

FATAL = {"invalid_api_key", "expired_secret_key", "insufficient_quota", "billing_hard_limit_reached", "account_deactivated"}

def call_openai(cmd):
    """curl 로 OpenAI 이미지 API 를 두 번까지. 성공하면 PNG 바이트."""
    for _ in range(2):
        p = subprocess.run(cmd, capture_output=True)
        try: d = json.loads(p.stdout.decode("utf-8", "replace"))
        except Exception: d = {"error": "응답 해석 실패 (curl %d): %s" % (p.returncode, p.stdout[:200])}
        if "data" in d: return base64.b64decode(d["data"][0]["b64_json"])
        if isinstance(d.get("error"), dict) and d["error"].get("code") in FATAL:   # 키 · 결제 문제는 다시 보내도 같다
            raise SystemExit("실패: " + str(d["error"].get("message"))[:300])
        print("다시 보냄:", str(d.get("error"))[:200]); time.sleep(5)
    raise SystemExit("실패: " + str(d.get("error"))[:300])

def draw_new(prompt, size):
    """입력 그림 없이 새로 그린다(images/generations)."""
    if ENGINE == "codex": return call_codex([], prompt, size)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        f.write(json.dumps({"model": MODEL, "prompt": prompt, "size": size, "quality": "high", "n": 1})); bf = f.name
    try:
        return call_openai(["curl", "-s", "--max-time", "480", "https://api.openai.com/v1/images/generations", "-H", "Authorization: Bearer " + K,
                            "-H", "Content-Type: application/json", "--data-binary", "@" + bf])
    finally:
        os.unlink(bf)

def draw(images, prompt, size, mask=None):
    """입력 그림(첫 장 = 고칠 쪽)을 보고 그린다. mask(RGBA, 투명한 곳 = 고칠 곳)를 주면 그곳만 바뀐다."""
    if ENGINE == "codex":
        if not mask: return call_codex(images, prompt, size)
        # 코덱스는 마스크를 못 받는다: 쪽 전체를 받아 마스크의 투명한 곳(고칠 칸)만 원래 그림에 옮겨 붙인다.
        new = open_png(call_codex(images, prompt, size))
        keep = Image.open(mask).convert("RGBA").getchannel("A").resize(new.size)    # 255 = 그대로 둘 곳
        return png_bytes(paste_where(Image.open(images[0]).convert("RGB").resize(new.size), new, keep.point(lambda v: 255 - v)))
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write(prompt); pf = f.name
    cmd = ["curl", "-s", "--max-time", "480", "https://api.openai.com/v1/images/edits", "-H", "Authorization: Bearer " + K,
           "-F", "model=" + MODEL, "-F", "size=" + size, "-F", "quality=high"]
    # curl -F 는 파일 이름의 쉼표 · 세미콜론을 구분자로 읽는다(판본 이름 「(1차, 쪽 다시)」에서 curl 26). 안전한 이름으로 복사해 보낸다.
    safe = tempfile.mkdtemp()
    for i, im in enumerate(images):
        ext = (os.path.splitext(im)[1] or ".png").lower()
        dst = os.path.join(safe, "i%d%s" % (i, ext)); shutil.copy(im, dst)
        # curl 은 .webp 의 형식을 몰라 application/octet-stream 으로 보내고 API 가 거절한다(2026-12-04) — 형식을 적어 보낸다
        mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}.get(ext)
        cmd += ["-F", "image[]=@" + dst + (";type=" + mime if mime else "")]
    if mask: cmd += ["-F", "mask=@" + mask]
    cmd += ["-F", "prompt=<" + pf]
    try:
        return call_openai(cmd)
    finally:
        os.unlink(pf)

def paste_where(base, new, m):
    """m 이 하얀 곳만 new 로 바꾼 base."""
    base.paste(new, (0, 0), m); return base


# ── 판본 붙이기 ──────────────────────────────────────────
def write_new(folder, names, data):
    """names 중 아직 없는 첫 이름으로 쓴다(없을 때만 만드는 열기라 동시에 돌아도 둘이 같은 파일을 잡지 않는다). 쓴 이름."""
    for name in names:
        try:
            with open(folder + name, "xb") as f: f.write(data)
            return name
        except FileExistsError:
            continue
    raise SystemExit("새 파일 이름을 못 찾았어요: " + folder)

def add_version(book, p, png, note):
    n = len(p.get("versions", [])) + 1
    vname = lambda n: "%s쪽 %s (%d차, %s).png" % (p["id"], p["name"].replace("/", "·"), n, note[:24].replace("/", "·"))
    name = write_new(M.book_dir(book) + "원화/", (vname(k) for k in range(n, n + 99)), png)   # 같은 쪽을 동시에 그린 판을 덮지 않게
    p.setdefault("versions", []).append({"file": name, "note": "%d차 · %s" % (n, note[:40])})
    print("새 판본:", name)
    return name


# ── 명령: 칸 · 쪽 · 새쪽 · 시트 ──────────────────────────
def cmd_panel(book, data, p, src, refs, cid, instr, how="fix"):
    """칸 하나 고치기(fix) / 새로(new). 원화에서 그 칸 자리(모양을 바꾼 칸은 src)만 연다."""
    W, H = Image.open(src).size
    c = next(c for c in p["panels"] if c["id"] == cid)
    cut = (p.get("cuts") or {}).get(cid) or {}
    if cut.get("refs"):
        refs = ref_files(book, data, cut["refs"], cut.get("refNotes") or p.get("refNotes"))
    x, y, w, h = c.get("src") or c["r"]
    mask = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    ImageDraw.Draw(mask).rectangle([x, y, x + w, y + h], fill=(0, 0, 0, 0))   # 투명한 곳만 다시 그린다
    mp = tempfile.mkdtemp() + "/mask.png"; mask.save(mp)
    if ENGINE == "codex":   # 마스크 대신 칸 자리를 말로. 결과에서 그 칸만 옮겨 붙인다(draw 참고).
        head = ("Image 1 is a finished full-color manga page (%dx%d). Reproduce the page with the same layout, and change ONLY the panel whose box is "
                "x=%d..%d, y=%d..%d pixels from the top-left; that panel is all that will be used." % (W, H, x, x + w, y, y + h))
    else:
        head = "Image 1 is a finished full-color manga page. Edit ONLY the transparent area of the mask (one panel); keep every other panel, the panel borders and the gutters exactly as they are."
    body = ("Redraw this panel as a NEW image of the following scene, same art style and coloring as the rest of the page: " if how == "new"
            else "Fix this panel as follows, keeping its composition unless told otherwise: ") + instr
    png = draw([src] + files(refs), head + " " + ref_note(refs, 2) + "\n\n" + body + "\n\n" + no_text(data), "%dx%d" % (W, H), mp)
    add_version(book, p, png, "칸 %s %s" % (cid, "새로" if how == "new" else "고침"))

def cmd_page(book, data, p, src, refs, instr, only_ids=None):
    """쪽 다시. 칸 모양을 바꿨으면(src 칸이 있으면) 지금 짠 쪽 + 배치도를 주고 그 배치대로. only_ids 면 그 칸들만 새 틀에 바꿔 끼운다."""
    W, H = Image.open(src).size
    lay = any(c.get("src") for c in p.get("panels", []))
    ims = [src]
    if lay:
        tmp = tempfile.mkdtemp()
        M.compose_panels(Image.open(src).convert("RGB"), p).save(tmp + "/now.png"); M.layout_guide(p, (W, H)).save(tmp + "/layout.png")
        ims = [tmp + "/now.png", tmp + "/layout.png"]
    head = "Image 1 is the current version of this full-color manga page. Redraw the whole page following the notes below, keeping the series' art style and paneling feel."
    if lay:
        head += (" Image 2 is the panel layout to follow: draw the page with EXACTLY these panel borders — same positions and shapes, including slanted "
                 "(trapezoid) panels — and keep the gutters between them white. Fit each panel's content from Image 1 into its new frame.")
    only = [c for c in p["panels"] if c["id"] in only_ids] if only_ids and lay else []
    if only:
        head += (" Only these panels will be used, so put your effort there and redraw each so its content fills its NEW frame naturally "
                 "(extend the background, re-frame the characters; same scene, characters and moment as now): "
                 + "; ".join("panel %s with corners %s" % (c["id"], ", ".join("(%d,%d)" % tuple(v) for v in M.panel_shape(c))) for c in only) + ".")
    png = draw(ims + files(refs), head + " " + ref_note(refs, 1 + len(ims)) + "\n\n" + instr + "\n\n" + no_text(data), "%dx%d" % (W, H))
    if only:    # 이 칸들만 새 틀 모양대로 바꿔 끼우고, 바꾼 칸들의 틀 선을 다시 긋는다
        now = paste_where(Image.open(tmp + "/now.png").convert("RGB"), open_png(png).resize((W, H), Image.LANCZOS), M.poly_mask((W, H), [M.panel_shape(c) for c in only]))
        d = ImageDraw.Draw(now)
        for c in p["panels"]:
            if c.get("src"): M.frame_line(d, c, M.border_w(W))
        png = png_bytes(now)
    add_version(book, p, png, ("칸 %s 새 틀로" % ",".join(c["id"] for c in only)) if only else "쪽 다시 · 칸 배치" if lay else "쪽 다시")
    if lay: p["versions"][-1]["fit"] = True                 # 칸 배치대로 그린 판 — 채택하면 교정지가 안 그림 크기(v)를 푼다

def cmd_newpage(book, data, p, src, refs, instr):
    """앞 쪽 그림체로 그 뒤에 새 쪽(draft, 칸 자동 찾기)."""
    W, H = Image.open(src).size
    head = ("Image 1 is the previous page of this same full-color manga. Draw the NEXT page as a brand-new page with new panels, matching Image 1's "
            "art style, coloring, character designs and paneling feel. Do not copy Image 1's composition.")
    png = draw([src] + files(refs), head + " " + ref_note(refs, 2) + "\n\nThe new page shows: " + instr + "\n\n" + no_text(data), "%dx%d" % (W, H))
    pid, ids = p["id"], {q["id"] for q in data["pages"]}
    B = M.book_dir(book)
    cands = ([str(int(pid) + 1)] if pid.isdigit() else []) + [pid + "-" + str(k) for k in range(2, 99)]
    name = write_new(B + "원화/", ("%s쪽.png" % i for i in cands if i not in ids), png)   # 동시에 그린 새 쪽과 파일이 겹치지 않게
    nid = name[:-len("쪽.png")]
    np_ = {"id": nid, "name": instr.split(".")[0][:20], "file": name, "els": [], "versions": [{"file": name, "note": "1차 · 새 쪽"}],
           "panels": [{"id": "%s-%d" % (nid, j), "r": r} for j, r in enumerate(M.detect_panels(B + "원화/" + name), 1)],
           "refs": list(p.get("refs", [])), "refNotes": dict(p.get("refNotes") or {}), "memo": "", "draft": True}
    data["pages"].insert(data["pages"].index(p) + 1, np_)
    print("새 쪽:", nid, name, "칸", len(np_["panels"]))

def cmd_sheet(book, data, key, name, instr):
    """맨바닥에서 캐릭터 시트 → 참조/<키>.png, refs[키]."""
    style = (data.get("style") or "").strip()
    png = draw_new("Character reference sheet for a full-color Korean webtoon/manga: " + instr + " Show the same character as a full-body front view, "
                   "a 3/4 view, and two or three facial expressions, on a plain white background. " + style + " " + CLEAN +
                   "No text, no labels, no letters.", "1536x1024")
    B = M.book_dir(book)
    os.makedirs(B + "참조", exist_ok=True)
    open(B + "참조/" + key + ".png", "wb").write(png)
    data.setdefault("refs", {})[key] = {"file": "참조/" + key + ".png", "name": name}
    print("시트:", B + "참조/" + key + ".png")


# ── 명령: 글자 (글자 그림 4안) ───────────────────────────
MAG = (255, 0, 255)
GRID_IN = 0.84     # 2×2 한 칸 안에서 밑그림이 차지하는 비율(나머지는 꾸밈이 삐져나올 마젠타 틈)

def key_out(g):
    """마젠타 바탕을 투명으로. 모델이 투명 바탕을 직접 주면 그 알파도 살린다. (그림, 남은 곳 bbox)"""
    import numpy as np
    g = g.convert("RGBA")
    a = np.asarray(g).astype(np.int16)
    r, gg, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    mag = np.clip((np.minimum(r, b) - gg - 60) * 2.5, 0, 255)          # 마젠타다울수록 큼
    alpha = np.minimum(al, 255 - mag).astype(np.uint8)
    out = np.asarray(g).copy(); out[..., 3] = alpha
    edge = (alpha > 0) & (alpha < 250)                                   # 가장자리 마젠타 번짐 덜기
    for ch in (0, 2):
        c = out[..., ch].astype(np.int16); c[edge] = np.minimum(c[edge], gg[edge] + 40); out[..., ch] = c.astype(np.uint8)
    g = Image.fromarray(out)
    return g, g.getchannel("A").point(lambda v: 255 if v > 16 else 0).getbbox()

def plain_canvas(e, size):
    """글자를 꾸밈 없이(기울기 0) 마젠타 바탕에 찍은 쪽 크기 그림, 그리고 마젠타가 아닌 곳의 상자."""
    import numpy as np
    plain = {k: v for k, v in e.items() if k not in ("skin", "cands", "art", "artRef", "redo")}; plain["rot"] = 0
    canvas = Image.new("RGB", size, MAG)
    if e["t"] in M.SAY_T:
        m, border, _ = M.say_mask(plain, size); M.stamp(canvas, m, border)
    else:
        M.draw_el(canvas, plain)
    a = np.asarray(canvas).astype(np.int16)
    return canvas, Image.fromarray(((np.abs(a - np.array(MAG)).sum(-1) > 30) * 255).astype(np.uint8)).getbbox()

def skin_prompt(e, instr, sref, style):
    ref_rule = ("Image 3 is a style reference supplied by the author: copy its lettering / balloon style — letter shapes, stroke, texture, colors, "
                "outline and effects — as closely as possible. Do NOT copy its words, characters or scenery. ") if sref else ""
    grid_rule = ("Image 1 is a 2 x 2 grid: the SAME item repeated four times on a flat pure magenta (#FF00FF) background. "
                 "Make FOUR DIFFERENT variations, one in each quadrant, each a distinct take on the request (different shapes, textures, effects). "
                 "Each variation stays centered in its own quadrant, about the same size as the original there, and must not touch or cross into the other quadrants. "
                 "Keep wide pure magenta gaps between the four. Everything that is not part of a design stays flat, uniform pure magenta: no gradient, "
                 "no shadow on the background, no scenery, no frames or dividing lines. Do not use magenta or pink inside the designs. "
                 "Image 2 is the comic panel they will sit on: " + ("keep the designs readable on it. " if sref else "match its line weight and color palette. ") + ref_rule)
    if e["t"] in M.SAY_T:
        return (grid_rule + "The item is a plain comic balloon (black outline, white fill). Redesign the balloon itself as a special, expressive manga balloon: " + instr + "\n"
                "Keep the tail pointing the same way. The interior of every balloon must stay a clean, light, mostly empty area — black lettering is added later. "
                "Do NOT write any text, letters or symbols. " + style)
    return (grid_rule + "The item is the Korean sound-effect lettering “" + e["text"].replace("\n", " ") + "”. Redraw it as hand-drawn manga sound-effect lettering: " + instr + "\n"
            "In every variation keep EXACTLY these Korean characters, in the same order and spelling, clearly legible. "
            "You may change letter shapes, thickness, perspective, color and outline and add effects attached to the letters. No other text. " + style)

def make_skin(book, data, p, src, idx, instr):
    """글자 하나를 2×2 = 4안으로 한 번에 그려 나눈다. 안은 모두 e.cands 에 쌓고(지우지 않음) 첫 안을 e.skin 으로 고른다."""
    e = p["els"][idx]
    if e["t"] not in ("say", "shout", "think", "sfx", "big"):
        raise SystemExit("글자 그림은 말풍선 · 외침 · 속말 · 효과음 글자 · 강조 글자만")
    W, H = Image.open(src).size
    canvas, (x0, y0, x1, y1) = plain_canvas(e, (W, H))
    mg = int(max(x1 - x0, y1 - y0) * 0.06) + 8
    x0, y0, x1, y1 = x0 - mg, y0 - mg, x1 + mg, y1 + mg
    cw, ch = x1 - x0, y1 - y0
    ar = cw / ch                                             # 2×2 는 한 칸과 같은 비율
    size, (tw, th) = ("1024x1024", (1024, 1024)) if 0.75 <= ar <= 1.33 else (("1536x1024", (1536, 1024)) if ar > 1 else ("1024x1536", (1024, 1536)))
    cellw, cellh = tw // 2, th // 2
    inw, inh = cellw * GRID_IN, cellh * GRID_IN
    sc = min(inw / cw, inh / ch)
    pw, ph = inw / sc, inh / sc                              # 한 칸 안쪽이 덮는 쪽 영역(쪽 픽셀)
    X0, Y0 = (x0 + x1) / 2 - pw / 2, (y0 + y1) / 2 - ph / 2
    region = Image.new("RGB", (round(pw), round(ph)), MAG)
    region.paste(canvas.crop((max(0, round(X0)), max(0, round(Y0)), min(W, round(X0 + pw)), min(H, round(Y0 + ph)))), (max(0, -round(X0)), max(0, -round(Y0))))
    region = region.resize((round(inw), round(inh)), Image.LANCZOS)
    ox, oy = (cellw - region.width) // 2, (cellh - region.height) // 2
    grid = Image.new("RGB", (tw, th), MAG)
    for q in range(4):
        grid.paste(region, ((q % 2) * cellw + ox, (q // 2) * cellh + oy))
    tmp = tempfile.mkdtemp(); grid.save(tmp + "/plain.png")
    ctxbox = M.panel_at(p, e["c"])
    if ctxbox: cb = (max(0, ctxbox[0]), max(0, ctxbox[1]), min(W, ctxbox[0] + ctxbox[2]), min(H, ctxbox[1] + ctxbox[3]))
    else: cb = (max(0, x0 - 200), max(0, y0 - 200), min(W, x1 + 200), min(H, y1 + 200))
    Image.open(src).convert("RGB").crop(cb).save(tmp + "/panel.png")
    sref = ref_files(book, data, [e["artRef"]]) if e.get("artRef") else []   # 교정지 「특별하게」에 붙인 스타일 그림
    if not instr.strip() and not sref: raise SystemExit("글자 그림: 지시나 스타일 그림 중 하나는 있어야 해요")
    instr = instr.strip() or "in the style of Image 3"
    out = open_png(draw([tmp + "/plain.png", tmp + "/panel.png"] + files(sref), skin_prompt(e, instr, sref, (data.get("style") or "").strip()), size)).resize((tw, th), Image.LANCZOS)
    B = M.book_dir(book); os.makedirs(B + M.SKIN_DIR, exist_ok=True)
    cands = e.setdefault("cands", [])
    rnd = 1 + max([c.get("round", 0) for c in cands] or [0])
    k = pw / inw                                             # 생성 픽셀 → 쪽 픽셀
    out.save(B + M.SKIN_DIR + "글자그림 %s-%d %d회 (4안 원본).png" % (p["id"], idx + 1, rnd))
    new = []
    for q in range(4):
        cx0, cy0 = (q % 2) * cellw, (q // 2) * cellh
        g, bb = key_out(out.crop((cx0, cy0, cx0 + cellw, cy0 + cellh)))
        if not bb or (bb[2] - bb[0]) * (bb[3] - bb[1]) < 0.02 * cellw * cellh:
            print("  %d안 비어서 건너뜀" % (q + 1)); continue
        g = g.crop(bb)
        name = "글자그림 %s-%d %d회 %s.png" % (p["id"], idx + 1, rnd, "가나다라"[q])
        g.save(B + M.SKIN_DIR + name)
        gx0 = X0 + (bb[0] - ox) * k; gy0 = Y0 + (bb[1] - oy) * k
        new.append({"file": name, "box": [round(gx0 - e["c"][0]), round(gy0 - e["c"][1]), round(g.width * k), round(g.height * k)],
                    "req": (e.get("art") or ("" if sref else instr)).strip(), "round": rnd, "base": M.skin_base(e), **({"ref": e["artRef"]} if e.get("artRef") else {})})
        print("  %d안:" % (q + 1), B + M.SKIN_DIR + name)
    if not new: raise SystemExit("4안이 모두 비었어요(바탕만 옴)")
    cands.extend(new)
    e["skin"] = dict(new[0]); e.pop("redo", None)
    print("글자 그림 %d회: %d안 — 첫 안을 골라 둠(교정지에서 바꿈)" % (rnd, len(new)))


# ── 얹기 ────────────────────────────────────────────────
def commit(book, kind, data, p, a, nver):
    """그린 결과를 **지금의** 만화.json 에 얹어 저장한다. 그리는 몇 분 사이에 다른 그리기 · 받기가 저장했을 수 있다
    (여러 쪽을 동시에 그릴 때). 처음 읽은 data 를 통째로 쓰면 그 사이의 저장이 사라지므로, 잠근 채 다시 읽어 이번 결과만 옮긴다."""
    with M.lock():
        fresh = M.load(book)
        if kind == "시트":
            fresh.setdefault("refs", {})[a[3]] = data["refs"][a[3]]
            print("판본", M.save(book, fresh, "시트")); return
        try:
            fp = M.page(fresh, p["id"])
        except KeyError:
            raise SystemExit("그리는 사이에 %s쪽이 없어졌어요. 그린 그림은 원화/ 에 남아 있어요." % p["id"])
        if kind in ("칸", "쪽"):
            fp.setdefault("versions", []).extend(p["versions"][nver:])
        elif kind == "새쪽":
            np_ = data["pages"][data["pages"].index(p) + 1]
            ids = {q["id"] for q in fresh["pages"]}
            if np_["id"] in ids:                       # 같은 쪽 뒤에 동시에 새 쪽을 그렸으면 id 를 비켜 준다
                nid = next(p["id"] + "-" + str(k) for k in range(2, 99) if p["id"] + "-" + str(k) not in ids)
                for j, c in enumerate(np_["panels"], 1): c["id"] = "%s-%d" % (nid, j)
                np_["id"] = nid
            fresh["pages"].insert(fresh["pages"].index(fp) + 1, np_)
        elif kind == "글자":
            i = int(a[4]) - 1
            fp["els"][i] = p["els"][i]
            if not fp.get("draft"):
                print("만화판 다시 찍음:", M.render(book, fp))
        print("판본", M.save(book, fresh, "그리기"))


# ── 시작 ────────────────────────────────────────────────
def main(a):
    if len(a) < 3: raise SystemExit(__doc__)   # 인자 없이 부르면 쓰는 법을 보인다(전엔 IndexError)
    kind, book = a[1], a[2]
    data = M.load(book)
    if kind == "시트":
        cmd_sheet(book, data, a[3], a[4], a[5])
        commit(book, kind, data, None, a, 0); return
    p = M.page(data, a[3])
    src = M.book_dir(book) + "원화/" + p["file"]
    refs = ref_files(book, data, p.get("refs", []), p.get("refNotes"))
    run = {"칸": lambda: cmd_panel(book, data, p, src, refs, a[4], a[5], a[6] if len(a) > 6 else "fix"),
           "쪽": lambda: cmd_page(book, data, p, src, refs, a[4], a[5].split(",") if len(a) > 5 else None),
           "새쪽": lambda: cmd_newpage(book, data, p, src, refs, a[4]),
           "글자": lambda: make_skin(book, data, p, src, int(a[4]) - 1, a[5] if len(a) > 5 else "")}
    if kind not in run: raise SystemExit("종류는 칸 / 쪽 / 새쪽 / 시트 / 글자")
    nver = len(p.get("versions", []))
    run[kind]()
    commit(book, kind, data, p, a, nver)

if __name__ == "__main__":
    main(sys.argv)
