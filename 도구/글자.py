# -*- coding: utf-8 -*-
"""쪽에 글자(말풍선 · 효과음 · 내레이션 …)를 넣고 완성본(만화판)을 찍는다. 형식은 도구/사용법.md 「글자 넣기」.
사용:
  python3 도구/글자.py <책> <쪽> <글자.json | ->  [--더하기]
  - 글자.json: 글자 목록 [{"t": "say", "text": "…", "c": [x, y], "tail": [x, y]}, …]. - 이면 표준입력.
  - 기본은 그 쪽의 글자를 이 목록으로 갈아 끼운다. --더하기 면 뒤에 붙인다.
  - 좌표는 원화 픽셀(왼쪽 위가 0, 0)이다. 넣은 뒤 만화판을 직접 열어 글자가 그림을 가리지 않는지 본다.
"""
import os, sys, json
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 만화 as M

NEED = {"say": ["text", "c"], "shout": ["text", "c"], "think": ["text", "c"], "sfx": ["text", "c"],
        "big": ["text", "c"], "cap": ["text", "at"], "band": ["text", "y"], "img": ["file", "c", "w"]}


def check(els):
    if not isinstance(els, list):
        raise SystemExit("글자는 목록([...])이어야 해요.")
    bad = []
    for i, e in enumerate(els, 1):
        t = e.get("t") if isinstance(e, dict) else None
        if t not in NEED:
            bad.append("%d번: t 는 %s 중 하나" % (i, " · ".join(NEED)))
            continue
        miss = [k for k in NEED[t] if k not in e]
        if miss:
            bad.append("%d번(%s): %s 가 없어요" % (i, t, ", ".join(miss)))
    if bad:
        raise SystemExit("글자 형식이 틀렸어요. 아무것도 안 썼어요.\n  " + "\n  ".join(bad))


def main(a):
    args = [x for x in a[1:] if not x.startswith("--")]
    if len(args) < 3:
        raise SystemExit(__doc__)
    book, pid, src = args
    els = json.load(sys.stdin if src == "-" else open(src, encoding="utf-8"))
    check(els)
    with M.lock():                      # 읽기 → 저장 사이에 그리기가 판본을 얹지 못하게
        data = M.load(book)
        p = M.page(data, pid)
        p["els"] = (p.get("els") or []) + els if "--더하기" in a else els
        # 저장 전에 한 번 찍어 본다 — 색 이름 같은 틀린 값은 여기서 걸러야 만화.json 이 망가지지 않는다.
        for e in p["els"]:
            if e["t"] == "img" and not os.path.exists(M.book_dir(book) + M.FX_DIR + e["file"]):
                raise SystemExit("효과음 그림 %s 이 %s 에 없어요. 아무것도 안 썼어요." % (e["file"], M.FX_DIR))
        try:
            im = Image.open(M.book_dir(book) + "원화/" + p["file"]).convert("RGB")
            for e in p["els"]:
                M.draw_el(im, e, book)
        except Exception as ex:
            raise SystemExit("글자를 찍다가 걸렸어요(%s: %s). 값을 확인하세요. 아무것도 안 썼어요." % (type(ex).__name__, ex))
        for e in p["els"]:                      # 효과음 그림은 fx 목록에 있어야 교정지에 보인다
            if e["t"] == "img" and e["file"] not in data.setdefault("fx", []):
                data["fx"].append(e["file"])
        p.pop("draft", None)
        print("%s쪽 글자 %d개" % (p["id"], len(p["els"])))
        print("판본", M.save(book, data, "글자"))
    print("만화판 다시 찍음:", M.render(book, p))


if __name__ == "__main__":
    main(sys.argv)
