# -*- coding: utf-8 -*-
"""만화 교정지에서 보낸 고침을 만화.json 에 넣고, 글자 · 칸이 바뀐 쪽은 만화판을 다시 찍는다.
사용: python3 받기.py <edits.json | db 폴더>
  edits.json: ArtifactData 로 읽은 edits 컬렉션 문서들의 data 를 모은 목록 [{book, pid, base, sent, cmd, state}, ...]
  db 폴더   : <폴더>/edits/*.json (ArtifactData list 를 out_dir 로 받은 것, 로컬판 .db)
보낸(sent) 문서만 처리한다. 생성이 필요한 것(칸 고치기, 쪽 다시, 새 쪽, 글자 그림 how=art → 그리기.py 글자)은 '할 일'로만 출력한다 — 그리기.py 로 따로.
처리한 문서 id 를 마지막 줄에 JSON 으로 출력한다(교정지 db 에서 지울 것).

짜임: 문서 읽기(read_docs) → 쪽마다 합치기(merge) · 할 일 뽑기(todos) → 책마다 저장 · 다시 찍기.
"""
import os, sys, json, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 만화 as M

def read_docs(arg):
    if not os.path.isdir(arg):
        return json.load(open(arg, encoding="utf-8"))
    docs = []
    for f in sorted(glob.glob(os.path.join(arg, "edits", "*.json"))):
        o = json.load(open(f, encoding="utf-8"))
        d = o.get("data", o) if isinstance(o, dict) else o
        d["_id"] = os.path.basename(f)[:-5]
        docs.append(d)
    return docs

def fill_skin_base(p, st):
    """옛 교정지에서 온 고침은 글자 그림의 base(크기 기준)가 빠져 있을 수 있다 — 지금 json 의 같은 그림 파일에서 채운다."""
    bases = {c["file"]: c["base"] for x in p["els"] for c in [x.get("skin")] + (x.get("cands") or []) if c and c.get("base")}
    for x in st["els"]:
        for c in [x.get("skin")] + (x.get("cands") or []):
            if c and not c.get("base") and c["file"] in bases: c["base"] = bases[c["file"]]

def merge(p, st):
    """교정지 상태 st 를 쪽 p 에 넣는다. 완성본을 다시 찍어야 하면 True (판본 채택 · 글자 · 칸 모양이 바뀜)."""
    changed = st["els"] != p["els"]
    if st["file"] != p["file"]:
        print("%s쪽 판본 채택: %s → %s" % (p["id"], p["file"], st["file"]))
        p["file"] = st["file"]
        changed = True
    fill_skin_base(p, st)
    changed = changed or st["els"] != p["els"] or st["panels"] != p["panels"]
    p["els"], p["panels"], p["refs"] = st["els"], st["panels"], st["refs"]
    p["refNotes"] = st.get("refNotes") or {}
    p["cuts"] = st.get("cuts") or {}
    p["memo"] = st.get("memo", "")
    if "ep" in st:                  # 「여기서 새 화」(2026-12-03) — 값은 화 이름, null 이면 화 경계를 뺀다. 완성본과는 상관없다
        if st["ep"] is None: p.pop("ep", None)
        else: p["ep"] = st["ep"]
    return changed

def missing_uploads(book, p):
    """교정지에서 올린 그림(up:<id>) 가운데 아직 '참조 올림/'에 받아 두지 않은 것."""
    keys = p["refs"] + [x for c in p["cuts"].values() for x in (c.get("refs") or [])] + [x.get("artRef") or "" for x in p["els"]]
    return [u for u in sorted({r[3:] for r in keys if r.startswith("up:")}) if not glob.glob(M.book_dir(book) + "참조 올림/" + u + ".*")]

def todos(book, d, p, st):
    """그려야 할 것: 메모 단 칸 · 그릴 차례인 글자 그림 · 쪽 다시 · 새 쪽."""
    out, pid, cmd = [], d["pid"], d.get("cmd")
    for cid, c in (st.get("cuts") or {}).items():
        if (c.get("memo") or "").strip():
            out.append({"book": book, "pid": pid, "칸": cid, "how": c.get("how", "fix"), "memo": c["memo"].strip(), "refs": c.get("refs") or st["refs"], "cmd": cmd})
    for i, e in enumerate(p["els"]):
        if M.art_pending(e):
            aref = e.get("artRef") or ""
            out.append({"book": book, "pid": pid, "글자": i + 1, "how": "art", "t": e["t"], "text": e.get("text", ""), "memo": (e.get("art") or "").strip(),
                        **({"ref": aref} if aref else {}), "cmd": cmd})
    if cmd == "쪽 다시 그리기" and p["memo"].strip():
        out.append({"book": book, "pid": pid, "칸": None, "how": "page", "memo": p["memo"].strip(), "refs": st["refs"], "cmd": cmd})
    if (st.get("newAfter") or "").strip():
        out.append({"book": book, "pid": pid, "칸": None, "how": "newpage", "memo": st["newAfter"].strip(), "refs": st["refs"], "cmd": cmd})
    return out

def main(arg):
    done, todo, by_book = [], [], {}
    for d in read_docs(arg):
        if d.get("sent"): by_book.setdefault(d["book"], []).append(d)
    for book, ds in by_book.items():
        with M.lock():                  # 읽기 → 저장 사이에 그리기가 판본을 얹지 못하게
            data = M.load(book)
            rerender = []
            for d in ds:
                st = json.loads(d["state"])
                p = M.page(data, d["pid"])
                if d.get("base") != data.get("stamp"):
                    print("주의: %s %s쪽은 판본 %s 에서 고친 것(지금 %s)" % (book, d["pid"], d.get("base"), data.get("stamp")))
                changed = merge(p, st)
                need = missing_uploads(book, p)
                if need:
                    print("받아 둘 올린 그림(Artifact read path=<id>, out_dir=%s참조 올림):" % M.book_dir(book), need)
                if changed and (p["els"] or os.path.exists(M.book_dir(book) + "만화판/" + p["file"])):
                    if p["els"]:
                        p.pop("draft", None)
                    rerender.append(p)
                todo += todos(book, d, p, st)
                done.append(d.get("_id") or (book.encode().hex() + "__" + d["pid"]))
            print("판본", M.save(book, data, "받기"))
        for p in rerender:
            M.render(book, p)
            print("만화판 다시 찍음:", p["id"], p["file"])
        # 발행한 적이 있으면 같은 범위로 발행본을 다시 만들어 본다 — 발행한 화를 꺼내 고쳤으면 발행본도 간다(2026-12-03 사용자).
        if os.path.exists(M.ROOT + "발행본/" + book + "/기록.json"):
            import 발행본생성
            발행본생성.make(book, refresh=True)
    print("할 일:", json.dumps(todo, ensure_ascii=False, indent=1))
    print(json.dumps(done, ensure_ascii=False))

if __name__ == "__main__":
    main(sys.argv[1])
