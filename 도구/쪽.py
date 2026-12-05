# -*- coding: utf-8 -*-
"""쪽 더하기 · 빼기 — 흰 빈 쪽을 붙이거나 쪽을 책에서 뺀다(2026-12-04). 만화.json 은 잠금 안에서 고친다.
사용:
  python3 도구/쪽.py <책>
      화 · 쪽 목록(쪽 id · 이름 · 판본 수 · 글자 전 여부).
  python3 도구/쪽.py <책> 더하기 <이름,이름,… | 개수> [--뒤=<쪽 id>] [--화=<화 이름>] [--참조=<키,키>]
      흰 빈 쪽(글자 전 draft)을 붙인다. 개수만 주면 이름은 「빈 쪽」. --뒤 를 안 주면 맨 끝.
      --화 를 주면 첫 새 쪽부터 새 화(빈 글이면 이름 없는 화). --참조 는 새 쪽들의 refs(시트 키 · 쪽:<id>).
      쪽 id 는 지금 가장 큰 숫자 id 다음부터 차례로. 그림은 `그리기.py 쪽 <책> <id> "<지시>"` 로 채운다.
  python3 도구/쪽.py <책> 빼기 <쪽 id,…>
      책에서 뺀다. 지우지 않는다 — 뺀 쪽 기록은 쓰레기통/「<책> 뺀 쪽 <시각>.json」, 그림 파일은 원화/ · 만화판/ 에 그대로.
      뺀 쪽이 화의 첫 쪽(ep)이었으면 화 이름을 남은 다음 쪽으로 넘긴다. 숨김(hide)에서도 뺀다.
      다른 쪽이 「쪽:<id>」로 참조하고 있으면 알린다(참조는 그대로 둔다 — 그 쪽을 다시 그릴 때 고친다).
"""
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 만화 as M
from PIL import Image


def listing(book):
    data = M.load(book)
    for e in M.episodes(data):
        print("%d화 %s" % (e["n"], e["title"] or "(이름 없음)"))
        for p in e["pages"]:
            print("   %-6s %-18s 판본 %d%s" % (p["id"], p.get("name", ""), len(p.get("versions", [])), "   · 글자 전" if p.get("draft") else ""))


def next_ids(data, n):
    nums = [int(p["id"]) for p in data["pages"] if p["id"].isdigit()]
    start = max(nums) + 1 if nums else 1
    return [str(start + k) for k in range(n)]


def add(book, names, after=None, ep=None, refs=None):
    """흰 빈 쪽을 붙이고 새 쪽 id 목록을 돌려준다."""
    with M.lock():
        data = M.load(book)
        B = M.book_dir(book)
        ids = next_ids(data, len(names))
        w, h = data["format"]["w"], data["format"]["h"]
        new = []
        for pid, name in zip(ids, names):
            f = "%s쪽.png" % pid
            if os.path.exists(B + "원화/" + f):
                raise SystemExit("원화/%s 가 이미 있어요. 아무것도 안 썼어요." % f)
            new.append({"id": pid, "name": name, "file": f, "els": [], "panels": [], "versions": [],
                        "refs": list(refs or []), "memo": "", "draft": True})
        if ep is not None:
            new[0]["ep"] = ep
        if after is None:
            at = len(data["pages"])
        else:
            at = [p["id"] for p in data["pages"]].index(after) + 1 if after in [p["id"] for p in data["pages"]] else None
            if at is None:
                raise SystemExit("%s쪽이 없어요. 아무것도 안 썼어요." % after)
        os.makedirs(B + "원화", exist_ok=True)
        for p in new:
            Image.new("RGB", (w, h), "white").save(B + "원화/" + p["file"])
        data["pages"][at:at] = new
        print("판본", M.save(book, data, "쪽 더하기"))
    print("새 쪽: %s" % ", ".join("%s(%s)" % (p["id"], p["name"]) for p in new))
    return ids


def remove(book, ids):
    """쪽을 책에서 뺀다(기록은 쓰레기통으로)."""
    with M.lock():
        data = M.load(book)
        have = [p["id"] for p in data["pages"]]
        miss = [i for i in ids if i not in have]
        if miss:
            raise SystemExit("없는 쪽: %s. 아무것도 안 썼어요." % ", ".join(miss))
        if len(ids) >= len(have):
            raise SystemExit("모든 쪽을 뺄 수는 없어요. 아무것도 안 썼어요.")
        out = [p for p in data["pages"] if p["id"] in ids]
        keep = []
        carry = None                       # 뺀 쪽이 화의 첫 쪽이면 그 화 이름을 다음 남은 쪽으로
        for p in data["pages"]:
            if p["id"] in ids:
                if "ep" in p and carry is None:
                    carry = p["ep"]
                continue
            if carry is not None:
                if "ep" not in p:
                    p["ep"] = carry
                carry = None
            keep.append(p)
        data["pages"] = keep
        if data.get("hide"):
            data["hide"] = [h for h in data["hide"] if h not in ids]
            if not data["hide"]:
                data.pop("hide")
        dump = M.trash_path("%s 뺀 쪽 %s.json" % (book, time.strftime("%m%d-%H%M%S")))
        json.dump(out, open(dump, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("판본", M.save(book, data, "쪽 빼기"))
    print("뺀 쪽: %s → 기록 %s (그림 파일은 그대로)" % (", ".join(ids), dump))
    refs = [(p["id"], r) for p in keep for r in p.get("refs", []) if r in ["쪽:" + i for i in ids]]
    if refs:
        print("주의: 뺀 쪽을 참조하는 쪽 — %s. 그 쪽을 다시 그리기 전에 참조를 바꾼다."
              % ", ".join("%s쪽(%s)" % (pid, r) for pid, r in refs))


def main(a):
    args = [x for x in a if not x.startswith("--")]
    opt = dict(x[2:].split("=", 1) for x in a if x.startswith("--") and "=" in x)
    if not args:
        raise SystemExit(__doc__)
    book = args[0]
    if not os.path.exists(M.book_dir(book) + "만화.json"):
        raise SystemExit("책이 없어요: " + book)
    if len(args) == 1:
        return listing(book)
    if len(args) != 3 or args[1] not in ("더하기", "빼기"):
        raise SystemExit(__doc__)
    what = args[2]
    if args[1] == "더하기":
        names = ["빈 쪽"] * int(what) if what.isdigit() else [n.strip() for n in what.split(",") if n.strip()]
        if not names:
            raise SystemExit("붙일 쪽 이름이나 개수를 주세요.")
        refs = [r.strip() for r in opt["참조"].split(",") if r.strip()] if "참조" in opt else None
        add(book, names, opt.get("뒤"), opt.get("화"), refs)
    else:
        remove(book, [i.strip() for i in what.split(",") if i.strip()])


if __name__ == "__main__":
    main(sys.argv[1:])
