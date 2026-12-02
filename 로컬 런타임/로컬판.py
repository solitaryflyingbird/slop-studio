#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""로컬판 — claude.ai 아티팩트 없이 교정지(작문 · 만화 일반판)를 돌리는 작은 런타임.

Claude Code 판은 교정지를 아티팩트로 발행하고, 페이지가 claude.use(...) 로 아티팩트 기능을 쓴다.
Codex(또는 아무 에이전트)에는 그 기능이 없으니, 이 서버가 같은 모양을 흉내 낸다:
  artifact.publish(html)       → 사이트/index.html 을 새 판으로 (판 비교로 충돌 거절, 옛 판은 .판본/)
  comments.sendToClaude({text}) → 사이트/.알림.md 에 한 줄 + 서버 콘솔에 찍기
  db  (doc/collection get·set·update·delete) → 사이트/.db/<컬렉션>/<문서>.json  ({"data":…, "version":n})
  assets.upload(blob)          → 사이트/.assets/<id>.<확장자>, 주소 /_blob/<id>

명령 (표준 라이브러리만):
  python3 로컬판.py 띄우기 <사이트> [--port 8765] [--host 127.0.0.1]
                                                          폰 · 브라우저가 여는 서버. 사람이 터미널에서 켜 둔다(기본은 같은 와이파이에서 열림)
  python3 로컬판.py 올리기 <html> <사이트> [--files 목록.json] [--force]
                                                          = 아티팩트 발행. 마지막으로 받은 뒤 페이지가 새로 저장했으면 거절
  python3 로컬판.py 받기 <사이트> <저장할 html>           = 아티팩트 read(index.html). 받은 판을 「봤다」로 적는다
  python3 로컬판.py 알림 <사이트> [--all]                 안 읽은 보내기 알림
  python3 로컬판.py db <사이트> list <컬렉션>             = ArtifactData list  (받기.py 에는 <사이트>/.db 를 그대로 준다)
  python3 로컬판.py db <사이트> delete <컬렉션> <문서>    = ArtifactData delete
"""
import hashlib, http.server, json, mimetypes, os, re, shutil, socket, socketserver, sys, time, uuid

def sha(path):
    try: return hashlib.sha1(open(path, "rb").read()).hexdigest()[:12]
    except FileNotFoundError: return ""

def now(): return time.strftime("%Y-%m-%d %H:%M:%S")

SAFE = re.compile(r"^[0-9A-Za-z_\-.~:@+]{1,200}$")
def db_path(site, path):
    segs = path.strip("/").split("/")
    if not segs or len(segs) > 15 or not all(SAFE.match(s) and s not in (".", "..") for s in segs):
        raise ValueError("bad path")
    return os.path.join(site, ".db", *segs)

# ── 페이지에 심는 흉내 ───────────────────────────────────
SHIM = r"""
(() => {
  const j = async (url, body) => { const r = await fetch(url, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
    const d = await r.json().catch(() => ({})); if (!r.ok) { const e = new Error(d.error || ("HTTP " + r.status)); e.code = d.code || "unavailable"; throw e; } return d; };
  let BASE = document.documentElement.dataset.localVersion || "";
  const snap = (path, v) => ({ id: path.split("/").pop(), exists: !!v, version: v ? v.version : 0, data: () => v ? JSON.parse(JSON.stringify(v.data)) : undefined });
  const doc = path => ({ id: path.split("/").pop(), path,
    get: async () => snap(path, (await j("/_db", { op: "get", path })).doc),
    set: async data => { await j("/_db", { op: "set", path, data }); },
    update: async data => { await j("/_db", { op: "update", path, data }); },
    delete: async () => { await j("/_db", { op: "delete", path }); } });
  const collection = path => ({ path, doc: id => doc(path + "/" + id),
    get: async () => { const d = await j("/_db", { op: "list", path }); const docs = d.docs.map(x => snap(path + "/" + x.id, x)); return { docs, size: docs.length, empty: !docs.length }; },
    where() { return this; }, orderBy() { return this; }, limit() { return this; } });
  const NS = {
    artifact: { publish: async html => { const d = await j("/_publish", { html, base: BASE }); BASE = d.version; setTimeout(() => location.reload(), 250); return { version: d.version }; } },
    comments: { canSendToClaude: async () => "available", anchorFor: async el => ({ kind: "element", id: el && el.id || "" }),
      sendToClaude: async ({ text }) => { await j("/_notify", { text }); return { ok: true }; }, openComposer: async () => {} },
    db: { doc, collection },
    assets: { upload: async blob => { const r = await fetch("/_upload", { method: "POST", headers: { "content-type": blob.type || "application/octet-stream", "x-name": encodeURIComponent(blob.name || "") }, body: blob });
        const d = await r.json(); if (!r.ok) { const e = new Error(d.error); e.code = d.code || "upload_failed"; throw e; } return d; },
      list: async () => (await (await fetch("/_assets")).json()),
      delete: async id => { await j("/_assets_delete", { id }); } },
    user: { isOwner: async () => true, canEdit: async () => true, can: async () => true, id: async () => "local", me: async () => ({ id: "local", name: "나" }), profiles: async ids => Object.fromEntries(ids.map(i => [i, { id: i, name: "나" }])) },
  };
  NS.self = NS.artifact;
  window.claude = Object.freeze({ use: async name => NS[name] || null });
  // 다른 곳(다른 탭 · 에이전트 올리기)에서 새 판이 오면 새로 고친다 — 아티팩트처럼.
  setInterval(async () => { try { const v = (await (await fetch("/_version", { cache: "no-store" })).json()).version;
    if (BASE && v && v !== BASE && !document.querySelector("textarea:focus,input:focus")) location.reload(); } catch (e) {} }, 4000);
})();
"""

SKELETON = '<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover"><style>body{margin:0}</style></head><body>'

def page_with_shim(site):
    p = os.path.join(site, "index.html")
    html = open(p, encoding="utf-8").read()
    tag = '<script>document.documentElement.dataset.localVersion=%s;%s</script>' % (json.dumps(sha(p)), SHIM)
    if re.match(r"\s*<!doctype", html, re.I):
        # 문서 머리 맨 앞(charset 바로 뒤)에 심는다 — 페이지 스크립트보다 먼저 돌아야 한다
        m = re.search(r"<meta[^>]+charset[^>]*>", html[:2000], re.I)
        at = m.end() if m else re.match(r"\s*<!doctype[^>]*>", html, re.I).end()
        return html[:at] + tag + html[at:]
    # 조각(아티팩트용, <title> 부터 시작)이면 뼈대를 씌운다 — 아티팩트가 하는 것처럼
    return SKELETON + tag + html + "</body></html>"

class H(http.server.SimpleHTTPRequestHandler):
    site = "."
    def log_message(self, fmt, *a):
        if not self.path.startswith(("/_version",)): sys.stderr.write("  %s %s\n" % (now()[11:], fmt % a))
    def end_headers(self):
        self.send_header("Cache-Control", "no-store"); super().end_headers()
    def send_json(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("content-type", "application/json; charset=utf-8"); self.send_header("content-length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def body(self):
        n = int(self.headers.get("content-length") or 0)
        if n > 60 * 1024 * 1024: raise ValueError("too big")
        return self.rfile.read(n)
    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            b = page_with_shim(self.site).encode()
            self.send_response(200); self.send_header("content-type", "text/html; charset=utf-8"); self.send_header("content-length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        if path == "/_version": return self.send_json(200, {"version": sha(os.path.join(self.site, "index.html"))})
        if path == "/_assets":
            d = os.path.join(self.site, ".assets"); items = []
            for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
                if f.endswith(".json"): continue
                items.append({"id": f.rsplit(".", 1)[0], "url": "/_blob/" + f.rsplit(".", 1)[0], "sizeBytes": os.path.getsize(os.path.join(d, f))})
            return self.send_json(200, {"assets": items, "usage": {}})
        if path.startswith("/_blob/"):
            aid = path[7:]
            if not SAFE.match(aid): return self.send_error(404)
            d = os.path.join(self.site, ".assets")
            for f in os.listdir(d) if os.path.isdir(d) else []:
                if f.rsplit(".", 1)[0] == aid and not f.endswith(".json"):
                    b = open(os.path.join(d, f), "rb").read()
                    self.send_response(200); self.send_header("content-type", mimetypes.guess_type(f)[0] or "application/octet-stream"); self.send_header("content-length", str(len(b))); self.end_headers(); self.wfile.write(b); return
            return self.send_error(404)
        if any(seg.startswith(".") for seg in path.split("/") if seg): return self.send_error(404)
        return super().do_GET()
    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            if path == "/_upload":
                data = self.body(); ct = self.headers.get("content-type", "application/octet-stream").split(";")[0]
                ext = (mimetypes.guess_extension(ct) or ".bin").replace(".jpe", ".jpg")
                aid = uuid.uuid4().hex
                d = os.path.join(self.site, ".assets"); os.makedirs(d, exist_ok=True)
                open(os.path.join(d, aid + ext), "wb").write(data)
                name = __import__("urllib.parse").parse.unquote(self.headers.get("x-name", ""))
                json.dump({"name": name, "t": now(), "type": ct}, open(os.path.join(d, aid + ".json"), "w"), ensure_ascii=False)
                print("[올림] %s %s (%d바이트)" % (aid, name, len(data)), flush=True)
                return self.send_json(200, {"id": aid, "url": "/_blob/" + aid, "sizeBytes": len(data), "contentType": ct})
            req = json.loads(self.body() or b"{}")
            if path == "/_publish":
                p = os.path.join(self.site, "index.html")
                if req.get("base") != sha(p): return self.send_json(409, {"code": "conflict", "error": "더 새 판이 있습니다"})
                html = req.get("html") or ""
                if not re.match(r"\s*<!doctype", html, re.I): return self.send_json(400, {"code": "bad_document", "error": "문서는 doctype 으로 시작해야 합니다"})
                bk = os.path.join(self.site, ".판본"); os.makedirs(bk, exist_ok=True)
                shutil.copy2(p, os.path.join(bk, time.strftime("%m%d-%H%M%S") + " 페이지가 덮기 전.html"))
                tmp = p + ".tmp"; open(tmp, "w", encoding="utf-8").write(html); os.replace(tmp, p)
                print("[새 판] 페이지가 저장함 → %s" % sha(p), flush=True)
                return self.send_json(200, {"version": sha(p)})
            if path == "/_notify":
                text = str(req.get("text", ""))[:8000]
                with open(os.path.join(self.site, ".알림.md"), "a", encoding="utf-8") as f:
                    f.write("\n## %s\n\n%s\n" % (now(), text))
                print("\n[보내기 알림] %s\n%s\n" % (now(), text), flush=True)
                return self.send_json(200, {"ok": True})
            if path == "/_assets_delete":
                d = os.path.join(self.site, ".assets"); aid = req.get("id", "")
                if SAFE.match(aid):
                    for f in os.listdir(d) if os.path.isdir(d) else []:
                        if f.rsplit(".", 1)[0] == aid: os.remove(os.path.join(d, f))
                return self.send_json(200, {"ok": True})
            if path == "/_db":
                op, fp = req.get("op"), db_path(self.site, req.get("path", ""))
                if op == "list":
                    docs = []
                    if os.path.isdir(fp):
                        for f in sorted(os.listdir(fp)):
                            if f.endswith(".json"):
                                v = json.load(open(os.path.join(fp, f), encoding="utf-8")); v["id"] = f[:-5]; docs.append(v)
                    return self.send_json(200, {"docs": docs})
                fp += ".json"
                cur = json.load(open(fp, encoding="utf-8")) if os.path.exists(fp) else None
                if op == "get": return self.send_json(200, {"doc": cur})
                if op == "delete":
                    if cur: os.remove(fp)
                    return self.send_json(200, {"ok": True})
                if op in ("set", "update"):
                    data = req.get("data") or {}
                    if op == "update" and cur: data = dict(cur["data"], **data)
                    os.makedirs(os.path.dirname(fp), exist_ok=True)
                    tmp = fp + ".tmp"; json.dump({"data": data, "version": (cur or {}).get("version", 0) + 1, "t": now()}, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1); os.replace(tmp, fp)
                    return self.send_json(200, {"ok": True})
            return self.send_json(404, {"code": "not_found", "error": "없는 길"})
        except Exception as e:
            return self.send_json(400, {"code": "bad_request", "error": str(e)})

def serve(site, port, host="0.0.0.0"):
    if not os.path.exists(os.path.join(site, "index.html")): raise SystemExit("먼저 올리세요: python3 로컬판.py 올리기 <html> " + site)
    H.site = site
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    try: ip = socket.gethostbyname(socket.gethostname())
    except Exception: ip = "<맥 IP>"
    import functools
    with socketserver.ThreadingTCPServer((host, port), functools.partial(H, directory=os.path.abspath(site))) as s:
        print("로컬판 서버: http://localhost:%d/   (같은 와이파이의 폰: http://%s:%d/)" % (port, ip, port))
        print("보내기 알림은 여기 찍히고 %s 에 쌓입니다. 끄려면 Ctrl+C." % os.path.join(site, ".알림.md"), flush=True)
        s.serve_forever()

# ── 에이전트 쪽 명령 ─────────────────────────────────────
def seen_file(site): return os.path.join(site, ".에이전트가 본 판")

def publish(src, site, files=None, force=False):
    os.makedirs(site, exist_ok=True)
    p = os.path.join(site, "index.html")
    seen = open(seen_file(site)).read().strip() if os.path.exists(seen_file(site)) else ""
    if os.path.exists(p) and sha(p) != seen and not force:
        raise SystemExit("거절: 마지막으로 받은 뒤 페이지에서 새로 저장했습니다(지금 %s, 본 판 %s). 먼저 「받기」로 새 판을 보세요. 버려도 되면 --force." % (sha(p), seen or "없음"))
    if os.path.exists(p):
        bk = os.path.join(site, ".판본"); os.makedirs(bk, exist_ok=True)
        shutil.copy2(p, os.path.join(bk, time.strftime("%m%d-%H%M%S") + " 올리기 전.html"))
    shutil.copy2(src, p + ".tmp"); os.replace(p + ".tmp", p)
    n = 0
    if files:
        base = os.path.dirname(os.path.abspath(src))
        for rel in json.load(open(files, encoding="utf-8")):
            dst = os.path.join(site, rel); os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(os.path.join(base, rel), dst); n += 1
    open(seen_file(site), "w").write(sha(p))
    print("올림: 판 %s%s" % (sha(p), " · 그림 %d" % n if n else ""))

def fetch(site, dst):
    p = os.path.join(site, "index.html")
    shutil.copy2(p, dst); open(seen_file(site), "w").write(sha(p))
    print("받음: 판 %s → %s" % (sha(p), dst))

def notices(site, show_all=False):
    f = os.path.join(site, ".알림.md")
    if not os.path.exists(f): print("알림 없음"); return
    text = open(f, encoding="utf-8").read(); mark = os.path.join(site, ".알림 읽은 자리")
    pos = 0 if show_all or not os.path.exists(mark) else int(open(mark).read() or 0)
    new = text.encode("utf-8")[pos:].decode("utf-8", "ignore")
    print(new.strip() or "새 알림 없음"); open(mark, "w").write(str(len(text.encode("utf-8"))))

def main(a):
    if len(a) < 2: raise SystemExit(__doc__)
    cmd, site = a[0], a[1]
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    if cmd == "띄우기": serve(site, int(opt("--port", 8765)), opt("--host", "0.0.0.0"))
    elif cmd == "올리기": publish(a[1], a[2], opt("--files"), "--force" in a)
    elif cmd == "받기": fetch(site, a[2])
    elif cmd == "알림": notices(site, "--all" in a)
    elif cmd == "db":
        op, coll = a[2], a[3]
        if op == "list":
            d = db_path(site, coll); out = []
            for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
                if f.endswith(".json"): v = json.load(open(os.path.join(d, f), encoding="utf-8")); out.append({"id": f[:-5], "version": v.get("version"), "data": v.get("data")})
            print(json.dumps(out, ensure_ascii=False, indent=1))
        elif op == "delete":
            fp = db_path(site, coll + "/" + a[4]) + ".json"
            if os.path.exists(fp): os.remove(fp); print("지움:", a[4])
    else: raise SystemExit(__doc__)

if __name__ == "__main__":
    main(sys.argv[1:])
