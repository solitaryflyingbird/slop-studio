// 글자 그림(특별한 말풍선 · 효과음, 2×2 = 4안) 왕복 시험 — node 글자그림.test.js   (puppeteer-core · 맥 크롬)
// 일반판을 임시 폴더에 복사해서 돈다. 코덱스 · OpenAI 는 가짜(시험/가짜codex.py · 가짜curl.py)로 바꾼다 — 사용량도 돈도 안 든다.
// 교정지는 로컬 런타임으로 띄운다(아티팩트 db 와 같은 모양).
const path = require("path"), fs = require("fs"), os = require("os"), { execFileSync, spawn } = require("child_process");
const puppeteer = require(fs.existsSync(path.join(os.homedir(), "node_modules/puppeteer-core")) ? path.join(os.homedir(), "node_modules/puppeteer-core") : "puppeteer-core");
const HERE = path.resolve(__dirname, ".."), R = [path.join(HERE, "로컬 런타임/로컬판.py"), path.resolve(HERE, "../../로컬 런타임/로컬판.py")].find(p => fs.existsSync(p));
const T = fs.mkdtempSync(path.join(process.env.OUT || os.tmpdir(), "글자그림-"));
let pass = 0, fail = 0; const ok = (c, m) => { c ? pass++ : fail++; console.log((c ? "  ✓ " : "  ✗ ") + m); };
const BIN = path.join(T, "bin"); fs.mkdirSync(BIN);
for (const [src, dst] of [["가짜curl.py", "curl"], ["가짜codex.py", "codex"]]) { fs.copyFileSync(path.join(__dirname, src), path.join(BIN, dst)); fs.chmodSync(path.join(BIN, dst), 0o755); }
const BASE_ENV = { ...process.env, PATH: BIN + ":" + process.env.PATH, TMPDIR: T }; delete BASE_ENV.K; delete BASE_ENV["그림"];
const CODEX_ENV = { ...BASE_ENV, CODEX: path.join(BIN, "codex") };          // K 없음 → 코덱스로
const API_ENV = { ...BASE_ENV, K: "가짜" };                                  // K 있음 → API(가짜 curl)
// 슬롭스튜디오: 책은 일반판 것을 그대로 쓰고(SRC), 도구만 이 판의 것(HERE/도구)을 끼운다
// 책: 이 폴더에 그림까지 있으면 제 것, 아니면 일반판(바로 옆 또는 원래 프로젝트). 바탕화면 사본은 그림을 뺐다.
const SRC = [HERE, path.resolve(HERE, "../일반판"), path.join(process.env.SLOP_ORIG || path.join(os.homedir(), "Desktop/작문 api 버전"), "만화 스튜디오/일반판")].find(d => fs.existsSync(path.join(d, "던전 알바/원화")));
if (!SRC) { console.log("건너뜀: 그림 있는 던전 알바 책(원래 일반판)이 없어요. 관리자용 시험이에요(SLOP_ORIG=<원래 프로젝트>)."); process.exit(0); }
const G = path.join(T, "일반판"); fs.cpSync(SRC, G, { recursive: true, filter: s => !/\/(쓰레기통|시험|도구)(\/|$)/.test(s.slice(SRC.length)) });
fs.cpSync(path.join(HERE, "도구"), path.join(G, "도구"), { recursive: true, filter: s => !/__pycache__/.test(s) });
const run = (env, ...a) => execFileSync("python3", a, { encoding: "utf-8", env, cwd: path.join(G, "도구") });
const py = (...a) => run(CODEX_ENV, ...a);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const BOOK = "던전 알바", SITE = path.join(T, "사이트"), PORT = 8781;
const json = () => JSON.parse(fs.readFileSync(path.join(G, BOOK, "만화.json"), "utf-8"));
const publish = () => { py("교정지생성.py", BOOK); py(R, "올리기", path.join(G, "교정지/index.html"), SITE, "--files", path.join(G, "교정지/files.json"), "--force"); };
const clearDb = () => fs.rmSync(path.join(SITE, ".db"), { recursive: true, force: true });
const todoOf = out => JSON.parse(out.slice(out.indexOf("할 일:") + 4, out.lastIndexOf("\n[")));
const diffBox = (a, b) => execFileSync("python3", ["-c", `from PIL import Image, ImageChops as C; import sys; print(list(C.difference(Image.open(sys.argv[1]).convert("RGB"), Image.open(sys.argv[2]).convert("RGB")).getbbox() or []))`, a, b], { encoding: "utf-8" }).trim();
const lastPrompt = () => { const ds = fs.readdirSync(T).filter(d => d.startsWith("codex-그리기-")).map(d => path.join(T, d, "받은 프롬프트.txt")).filter(f => fs.existsSync(f));
  return fs.readFileSync(ds.sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs)[0], "utf-8"); };
// 화면 말은 보는 사람의 언어를 따른다(도구/교정지틀.html · 발행본틀.html) — 이 시험은 한국어 화면을 본다(크롬 언어와 상관없이).
const 한국어 = async pg => (await pg.createCDPSession()).send("Network.setUserAgentOverride", { userAgent: await pg.browser().userAgent(), acceptLanguage: "ko-KR,ko" });
let srv;
(async () => {
  const br = await puppeteer.launch({ executablePath: "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", headless: "new", args: ["--no-sandbox"] });
  try {
    // 기준 그림은 이 판 도구로 처음 상태를 찍은 것(옛 판이 찍어 둔 만화판은 렌더 고침 전 것일 수 있다)
    run(process.env, "-c", "import 만화 as M; d = M.load('" + BOOK + "'); print(M.render('" + BOOK + "', M.page(d, '2'), out_dir='기준판'))");
    const ORIG = path.join(G, BOOK, "기준판/2쪽.png"), FIN = path.join(G, BOOK, "만화판/2쪽.png");
    publish();
    srv = spawn("python3", [R, "띄우기", SITE, "--port", String(PORT), "--host", "127.0.0.1"], { stdio: "ignore" }); await sleep(900);
    const pg = await br.newPage(); await 한국어(pg); await pg.setViewport({ width: 1200, height: 2000 }); const errs = []; pg.on("pageerror", e => errs.push(e.message));
    const open = async pid => { await pg.goto(`http://127.0.0.1:${PORT}/`, { waitUntil: "load" }); await pg.waitForSelector("#strip [data-pid]");
      await pg.click(`#strip [data-pid="${pid}"]`); await sleep(300); };
    const pick = async i => { const b = await pg.$eval(`#ov [data-i="${i}"]`, g => { const r = g.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; });
      await pg.mouse.click(b[0], b[1]); await pg.waitForSelector("#f-text"); };
    const insp = () => pg.$eval("#insp", e => e.textContent);
    const send = async () => { await pg.click("#send"); await sleep(1500); };

    console.log("1) 교정지에서 「특별하게」 적어 보내기");
    await open("2"); await pick(2);   // 2쪽 세 번째 = 효과음 「콰앙!!」
    ok(!!(await pg.$("#f-art")), "효과음을 고르면 「특별하게」 칸");
    await pg.evaluate(() => { const t = document.getElementById("f-art"); t.value = "폭발하며 돌 조각이 튀는 효과음"; t.dispatchEvent(new Event("input", { bubbles: true })); t.dispatchEvent(new Event("change", { bubbles: true })); });
    ok(/4안으로 그립니다/.test(await insp()), "「보내면 4안으로 그립니다」");
    await sleep(1700);
    ok(await pg.$eval("#cmd", s => s.value) === "글자 그림", "명령이 「글자 그림」");
    await send();
    ok(/글자 3「콰앙!!」 그림: 폭발하며/.test(fs.readFileSync(path.join(SITE, ".알림.md"), "utf-8")), "알림 요약에 요청");

    console.log("2) 에이전트: 받기 → 코덱스로 4안 → 다시 발행");
    let todo = todoOf(py("받기.py", path.join(SITE, ".db")));
    ok(todo.length === 1 && todo[0].how === "art" && todo[0]["글자"] === 3, "받기가 할 일 how=art");
    const log1 = py("그리기.py", "글자", BOOK, "2", "3", "explosive lettering with flying rock shards");
    let e = json().pages[1].els[2];
    ok(e.cands && e.cands.length === 4 && e.cands.every(c => c.round === 1 && fs.existsSync(path.join(G, BOOK, "효과음", c.file))), "4안으로 나뉘어 저장: " + (e.cands || []).map(c => c.file).join(", "));
    ok(fs.existsSync(path.join(G, BOOK, "효과음/글자그림 2-3 1회 (4안 원본).png")), "2×2 원본도 남김");
    ok(e.skin && e.skin.file === e.cands[0].file, "첫 안을 골라 둠");
    const xs = e.cands.map(c => c.box[0]), ys = e.cands.map(c => c.box[1]);
    ok(Math.max(...xs) - Math.min(...xs) <= 3 && Math.max(...ys) - Math.min(...ys) <= 3, "네 안이 같은 자리로 돌아감(쪽 좌표) " + xs + " / " + ys);
    const prompt = lastPrompt();
    ok(/2 x 2 grid/.test(prompt) && /save it in the current working directory as 'out.png'/.test(prompt) && /콰앙!!/.test(prompt), "코덱스에 2×2 · 저장 지시 · 원래 글자가 감");
    ok(!/안 남김|시간 초과/.test(log1), "코덱스 한 번에 끝남");
    ok(diffBox(FIN, ORIG) !== "[]", "만화판 2쪽 다시 찍힘");
    clearDb(); publish();

    console.log("3) 교정지에서 후보 고르기");
    await open("2"); await pick(2);
    ok(await pg.$$eval("[data-cand]", b => b.length) === 4, "후보 4개가 보임");
    ok(await pg.$eval('[data-cand][aria-pressed="true"]', b => b.dataset.cand) === e.cands[0].file, "첫 안이 눌려 있음");
    await pg.click(`[data-cand="${e.cands[2].file}"]`); await sleep(1200);
    ok(await pg.$eval('[data-cand][aria-pressed="true"]', b => b.dataset.cand) === e.cands[2].file, "3안을 누르면 그 안이 골라짐");
    await send(); py("받기.py", path.join(SITE, ".db"));
    ok(json().pages[1].els[2].skin.file === e.cands[2].file, "받기 뒤 3안이 쓰임");
    clearDb(); publish();

    console.log("4) 새로 4안 — 옛 안은 남음");
    await open("2"); await pick(2);
    ok(!!(await pg.$("#f-redo")), "「새로 4안」 단추");
    await pg.click("#f-redo"); await sleep(1200);
    ok(/4안으로 그립니다/.test(await insp()) && /앞의 안들은 그대로/.test(await insp()), "다시 그린다는 안내");
    await send();
    todo = todoOf(py("받기.py", path.join(SITE, ".db")));
    ok(todo.length === 1 && todo[0].how === "art", "같은 요청이어도 할 일이 나옴");
    run(API_ENV, "그리기.py", "글자", BOOK, "2", "3", "explosive lettering, round two");   // 이번엔 API(가짜 curl)로
    e = json().pages[1].els[2];
    ok(e.cands.length === 8 && e.cands.filter(c => c.round === 2).length === 4 && !e.redo, "API 로도 4안 · 후보 8개(1회 4 + 2회 4) · redo 지워짐");
    ok(e.cands.slice(0, 4).every(c => fs.existsSync(path.join(G, BOOK, "효과음", c.file))), "1회 안 파일도 그대로");
    clearDb(); publish();
    await open("2"); await pick(2);
    ok(await pg.$$eval("[data-cand]", b => b.length) === 8 && /2회/.test(await insp()) && /1회/.test(await insp()), "교정지에 1회 · 2회 후보가 다 보임");

    console.log("5) 보통 글자로 — 후보는 남음");
    await pg.click("#f-unskin"); await sleep(1200);
    ok(!(await pg.$('#ov [data-i="2"] image')), "미리보기가 보통 글자");
    await send(); py("받기.py", path.join(SITE, ".db"));
    e = json().pages[1].els[2];
    ok(!e.skin && e.cands.length === 8 && e.art, "skin 만 빠지고 후보 · 요청은 남음");
    ok(diffBox(FIN, ORIG) === "[]", "만화판이 원래 그림과 픽셀까지 같음");
    clearDb(); publish();
    await open("2"); await pick(2);
    ok(/후보를 누르면/.test(await insp()) && await pg.$$eval("[data-cand]", b => b.length) === 8, "후보는 그대로 다시 고를 수 있음");

    console.log("5b) 크기 · 기울기를 바꾸면 그림도 비례");
    await pg.click(`[data-cand="${e.cands[0].file}"]`); await sleep(400);
    const imgBox = () => pg.$eval('#ov [data-i="2"] image', i => ({ w: +i.getAttribute("width"), h: +i.getAttribute("height"), x: +i.getAttribute("x"), tf: i.getAttribute("transform") || "" }));
    const s0 = await pg.$eval("#f-size", i => +i.value), b0 = await imgBox();
    await pg.evaluate(v => { const i = document.getElementById("f-size"); i.value = v; i.dispatchEvent(new Event("change", { bubbles: true })); }, Math.round(s0 * 1.5));
    const b1 = await imgBox(), k = Math.round(s0 * 1.5) / s0;
    ok(Math.abs(b1.w / b0.w - k) < 0.01 && Math.abs(b1.h / b0.h - k) < 0.01, `글자 크기 ×${k.toFixed(2)} → 그림 ×${(b1.w / b0.w).toFixed(2)}`);
    await pg.evaluate(() => { const i = document.getElementById("f-rot"); i.value = 20; i.dispatchEvent(new Event("change", { bubbles: true })); });
    const b2 = await imgBox(); const cxy = await pg.evaluate(() => null);
    ok(/rotate\(-20 215 800\)/.test(b2.tf), "기울기 20 → 글자 중심(c)을 축으로 돎: " + b2.tf);
    await sleep(1200); await send(); py("받기.py", path.join(SITE, ".db"));
    e = json().pages[1].els[2];
    // 렌더도 같은 자리 · 크기인지: 파이썬 skin_image 의 회전 전 크기 · 중심을 교정지 값과 견준다
    const pyBox = JSON.parse(py("-c", `import 만화 as M, json, math
d=M.load("${BOOK}"); e=M.page(d,"2")["els"][2]; sx,sy=M.skin_scale(e); dx,dy,w,h=e["skin"]["box"]
print(json.dumps([w*sx, h*sy, e["c"][0]+(dx+w/2)*sx]))`));
    ok(Math.abs(pyBox[0] - b2.w) < 1 && Math.abs(pyBox[1] - b2.h) < 1 && Math.abs(pyBox[2] - (b2.x + b2.w / 2)) < 1, "렌더와 교정지의 크기 · 자리가 같음 " + pyBox.map(Math.round) + " / " + [b2.w, b2.h, b2.x + b2.w / 2].map(Math.round));
    const fin2 = diffBox(FIN, ORIG); ok(fin2 !== "[]", "만화판도 다시 찍힘");
    clearDb(); publish();

    console.log("5c) 옛 판 db 임시 저장본(base 없음)을 불러와도 크기가 따라감");
    {
      const cur = json(), p2 = cur.pages[1], strip = o => { const x = JSON.parse(JSON.stringify(o)); delete x.base; return x; };
      const st = { els: JSON.parse(JSON.stringify(p2.els)), panels: p2.panels, file: p2.file, refs: p2.refs || [], refNotes: p2.refNotes || {}, memo: p2.memo || "", cuts: p2.cuts || {}, newAfter: "" };
      const x = st.els[2]; x.cands = x.cands.map(strip); x.skin = strip(x.cands[1]);
      const id = Buffer.from(BOOK).toString("hex") + "__2", dir = path.join(SITE, ".db/edits"); fs.mkdirSync(dir, { recursive: true });
      fs.writeFileSync(path.join(dir, id + ".json"), JSON.stringify({ data: { book: BOOK, pid: "2", base: cur.stamp, sent: false, cmd: "", t: Date.now(), state: JSON.stringify(st) }, version: 1, t: Date.now() }));
      await open("2"); await pick(2);
      const c0 = await imgBox(), s1 = await pg.$eval("#f-size", i => +i.value);
      await pg.evaluate(v => { const i = document.getElementById("f-size"); i.value = v; i.dispatchEvent(new Event("change", { bubbles: true })); }, s1 * 2);
      const c1 = await imgBox();
      ok(Math.abs(c1.w / c0.w - 2) < 0.01, "base 없는 임시 저장본에서도 크기 ×2 → 그림 ×" + (c1.w / c0.w).toFixed(2));
      await sleep(1200); await send(); py("받기.py", path.join(SITE, ".db"));
      const y = json().pages[1].els[2];
      ok(y.skin.base && y.cands.every(c => c.base), "받기가 빠진 base 를 같은 그림 파일에서 채움");
      clearDb(); publish();
    }

    console.log("5d) 「특별하게」에 스타일 그림 붙이기(글 없이 그림만)");
    {
      const sty = path.join(T, "스타일.png");
      execFileSync("python3", ["-c", `from PIL import Image; Image.new("RGB",(120,80),(30,200,220)).save("${sty}")`]);
      await open("2"); await pick(2);
      await pg.evaluate(() => { const t = document.getElementById("f-art"); t.value = ""; t.dispatchEvent(new Event("input", { bubbles: true })); t.dispatchEvent(new Event("change", { bubbles: true })); });
      ok(!!(await pg.$("#up-art")), "「스타일 그림 올리기」가 있음");
      await (await pg.$("#up-art")).uploadFile(sty); await sleep(800);
      ok(!!(await pg.$('[data-drop="art"] img')) && /4안으로 그립니다/.test(await insp()), "붙인 그림이 보이고 「4안으로 그립니다」");
      await sleep(1200);
      ok(await pg.$eval("#cmd", s => s.value) === "글자 그림", "그림만 붙여도 명령 「글자 그림」");
      await send();
      ok(/스타일 그림 붙임/.test(fs.readFileSync(path.join(SITE, ".알림.md"), "utf-8")), "알림 요약에 「스타일 그림 붙임」");
      const out = py("받기.py", path.join(SITE, ".db")); const td = todoOf(out);
      const aref = json().pages[1].els[2].artRef;
      ok(/^up:/.test(aref || "") && td.length === 1 && td[0].how === "art" && td[0].ref === aref, "받기: artRef 저장 · 할 일에 ref");
      ok(out.includes("받아 둘 올린 그림") && out.includes(aref.slice(3)), "받기가 받아 둘 그림으로 알려 줌");
      const n0 = json().pages[1].els[2].cands.length;
      const miss = (() => { try { py("그리기.py", "글자", BOOK, "2", "3", ""); return ""; } catch (err) { return String(err.stderr || err.message); } })();
      ok(/먼저 받으세요/.test(miss), "그림을 안 받았으면 그리기가 멈춤");
      fs.mkdirSync(path.join(G, BOOK, "참조 올림"), { recursive: true });
      const af = fs.readdirSync(path.join(SITE, ".assets")).find(f => f.startsWith(aref.slice(3) + "."));
      fs.copyFileSync(path.join(SITE, ".assets", af), path.join(G, BOOK, "참조 올림", af));
      py("그리기.py", "글자", BOOK, "2", "3", "");
      const y = json().pages[1].els[2], nw = y.cands.slice(n0);
      ok(nw.length === 4 && nw.every(c => c.ref === aref && c.req === ""), "스타일 그림으로 4안 더 · 안마다 ref 기록");
      ok(/Image 3 is a style reference/.test(lastPrompt()), "코덱스에 세 번째 그림으로 스타일을 줌");
      clearDb(); publish(); await open("2"); await pick(2);
      ok(!/4안으로 그립니다/.test(await insp()) && /스타일 그림/.test(await insp()), "다시 열면 대기 아님 · 회차에 「스타일 그림」");
      clearDb(); publish();
    }

    console.log("6) 말풍선 · 칸 고치기(코덱스)");
    py("-c", `import 만화 as M; d=M.load("${BOOK}"); M.page(d,"1")["els"][4]["art"]="불꽃 풍선"; M.save("${BOOK}", d, "시험")`);
    py("그리기.py", "글자", BOOK, "1", "5", "balloon wreathed in dragon fire");
    const b = json().pages[0].els[4];
    ok(b.cands.length === 4 && b.skin.box[2] > 200 && b.skin.box[3] > 100, "외침 풍선 4안 · 상자 " + b.skin.box);
    ok(b.skin.base && b.skin.base.size === 25 && b.skin.base.text, "그릴 때 기준(base) 저장");
    const sc = JSON.parse(py("-c", `import 만화 as M, json
d=M.load("${BOOK}"); e=M.page(d,"1")["els"][4]; a=M.skin_scale(e); e["size"]=e["size"]*2; b=M.skin_scale(e); e["text"]=e["text"]+"\\n한 줄 더"; c=M.skin_scale(e)
print(json.dumps([a,b,c]))`));
    ok(sc[0][0] === 1 && sc[0][1] === 1 && sc[1][0] > 1.6 && sc[1][1] > 1.6 && sc[2][1] > sc[1][1], "풍선: 그대로면 ×1, 글 크기 ×2 → 풍선 ×" + sc[1].map(n => n.toFixed(2)) + ", 줄이 늘면 세로가 더 늘어남");
    const before = json().pages[0].versions.length;
    py("그리기.py", "칸", BOOK, "1", "1-2", "make the girl look surprised", "fix");
    const v = json().pages[0].versions; ok(v.length === before + 1, "코덱스로 칸 고치기 → 새 판본");
    const bb = JSON.parse(diffBox(path.join(G, BOOK, "원화", json().pages[0].file), path.join(G, BOOK, "원화", v[v.length - 1].file)));
    const cut = json().pages[0].panels.find(c => c.id === "1-2").r;
    ok(bb.length && bb[0] >= cut[0] - 1 && bb[1] >= cut[1] - 1 && bb[2] <= cut[0] + cut[2] + 2 && bb[3] <= cut[1] + cut[3] + 2, "칸 1-2 밖은 그대로(마스크 대신 옮겨 붙임) " + bb + " ⊂ " + cut);
    ok(/x=\d+\.\.\d+, y=\d+\.\.\d+/.test(lastPrompt()), "코덱스에 칸 자리를 말로 알려 줌");
    const bad = (() => { try { py("그리기.py", "글자", BOOK, "1", "1", "x"); return ""; } catch (err) { return String(err.stderr || err.message); } })();
    ok(/만/.test(bad), "내레이션은 거절");
    ok(!errs.length, "페이지 오류 없음 " + errs.join(" | "));
  } finally { await br.close(); if (srv) srv.kill(); }
  console.log(`\n${pass} 통과 · ${fail} 실패   (임시 폴더 ${T})`);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); if (srv) srv.kill(); process.exit(1); });
