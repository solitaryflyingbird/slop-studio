# -*- coding: utf-8 -*-
"""그린 판본 하나를 그 쪽의 원화로 채택한다. 교정지에서 판본을 눌러 고르는 것과 같은 일을 명령으로 한다.
사용:
  python3 도구/채택.py <책> <쪽> [판본]   [--칸찾기] [--이름=쪽 이름]
  - 판본: versions 의 파일 이름, 또는 1부터 센 번호. 안 주면 맨 마지막(방금 그린) 판본.
  - 칸: 쪽에 칸이 없거나 아직 빈 쪽(draft)이었으면 새 원화에서 칸을 자동으로 찾는다. --칸찾기 를 주면 늘 다시 찾는다.
  - 「칸 배치대로」 그린 판(fit)이면 교정지와 같게 모양 바꾼 칸의 src 를 새 틀 상자로 맞춘다.
  - --이름: 쪽 이름을 바꾼다(교정지에 「1쪽 <이름>」으로 뜬다).
  - 글자가 있으면 완성본(만화판)을 다시 찍는다. 글자가 아직 없으면 「글자 전」(draft) 표시가 남고, 도구/글자.py 로 글자를 넣을 때 풀린다.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 만화 as M


def pick(p, which):
    vs = p.get("versions") or []
    if not vs:
        raise SystemExit("%s쪽에 판본이 없어요. 먼저 그리기.py 로 그려요." % p["id"])
    if which is None:
        return vs[-1]
    if which.isdigit() and 1 <= int(which) <= len(vs):
        return vs[int(which) - 1]
    for v in vs:
        if v["file"] == which:
            return v
    raise SystemExit("판본을 못 찾았어요: %s\n있는 판본:\n%s" % (which, "\n".join("  %d. %s" % (i, v["file"]) for i, v in enumerate(vs, 1))))


def adopt(book, data, p, v, redetect=False):
    old, was_blank = p["file"], p.get("draft") or not p.get("panels")
    p["file"] = v["file"]
    if v.get("fit"):
        for c in p.get("panels") or []:
            if c.get("src"):
                c["src"] = list(M.bbox(M.panel_shape(c)))
                c.pop("v", None)
    if redetect or was_blank:
        rects = M.detect_panels(M.book_dir(book) + "원화/" + p["file"])
        p["panels"] = [{"id": "%s-%d" % (p["id"], j), "r": r} for j, r in enumerate(rects, 1)]
        print("칸 %d개를 찾았어요." % len(rects))
    print("%s쪽 판본 채택: %s → %s" % (p["id"], old, p["file"]))


def main(a):
    args = [x for x in a[1:] if not x.startswith("--")]
    if len(args) < 2:
        raise SystemExit(__doc__)
    book, pid = args[0], args[1]
    with M.lock():                      # 읽기 → 저장 사이에 그리기가 판본을 얹지 못하게
        data = M.load(book)
        p = M.page(data, pid)
        adopt(book, data, p, pick(p, args[2] if len(args) > 2 else None), "--칸찾기" in a)
        name = next((x.split("=", 1)[1] for x in a if x.startswith("--이름=")), None)
        if name:
            p["name"] = name
        if p.get("els"):
            p.pop("draft", None)
        print("판본", M.save(book, data, "채택"))
    if p.get("els"):
        print("만화판 다시 찍음:", M.render(book, p))


if __name__ == "__main__":
    main(sys.argv)
