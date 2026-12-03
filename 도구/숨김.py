# -*- coding: utf-8 -*-
"""교정지에서 숨길 화를 고친다 — 만화.json 의 "hide".
사용: python3 도구/숨김.py <책>                 # 화 목록과 숨긴 화
      python3 도구/숨김.py <책> 더하기 1-3,5
      python3 도구/숨김.py <책> 빼기 2          # 「꺼내기」 — 다시 교정지에 나온다
숨김은 교정지에서만 뺀다. 만화.json 의 쪽 · 발행본은 그대로다. 발행하면서 숨기는 일은 발행본생성.py --hide 가 한다.
고친 뒤에는 교정지를 다시 만들어 올려야 화면에 반영된다. 저장은 만화.save()(쓰레기통 백업).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 만화 as M

def parse(spec):
    out = set()
    for part in re.split(r"[,\s]+", spec.strip()):
        if not part: continue
        a, _, b = part.partition("-")
        if not a.isdigit() or (b and not b.isdigit()):
            raise SystemExit("화 번호를 못 읽었어요: %s (예: 1-3,5)" % part)
        out.update(range(int(a), int(b or a) + 1))
    return out

def fmt(nums):
    out, run = [], []
    for n in sorted(nums) + [None]:
        if run and n == run[-1] + 1: run.append(n); continue
        if run: out.append("%d-%d" % (run[0], run[-1]) if len(run) > 1 else str(run[0]))
        run = [n] if n is not None else []
    return ",".join(out) + "화" if out else "없음"

def change(book, add=(), remove=(), why="숨김"):
    """숨김을 고쳐 저장한다(바뀌었을 때만). (전, 후)."""
    with M.lock():                      # 읽기 → 저장 사이에 그리기가 판본을 얹지 못하게
        data = M.load(book)
        before, after = M.set_hidden(data, add, remove)
        if before != after:
            M.save(book, data, why)
    return before, after

def main(a):
    if not a: raise SystemExit(__doc__)
    book = a[0]
    if len(a) == 1:
        data = M.load(book)
        hid = M.hidden_eps(data)
        for e in M.episodes(data):
            print("%3d화 %-16s 쪽 %s%s" % (e["n"], e["title"] or "(이름 없음)", ", ".join(p["id"] for p in e["pages"]), "   · 숨김" if e["n"] in hid else ""))
        return
    if len(a) != 3 or a[1] not in ("더하기", "빼기"): raise SystemExit(__doc__)
    nums = parse(a[2])
    before, after = change(book, add=nums) if a[1] == "더하기" else change(book, remove=nums)
    if before == after:
        print("그대로예요 — 숨긴 화: %s" % fmt(after)); return
    print("숨긴 화: %s → %s" % (fmt(before), fmt(after)))
    print('교정지를 다시 만들어(python3 도구/교정지생성.py "%s" --out="교정지/%s") 그 책 주소에 올려야 화면에 반영돼요.' % (book, book))

if __name__ == "__main__":
    main(sys.argv[1:])
