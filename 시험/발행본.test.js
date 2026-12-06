// 발행본.test.js — 화 나누기 · 발행본 · 숨김 · 꺼내기 · 발행 뒤 갱신을 진짜 크롬과 도구로 본다(관리자용 아님 — 토끼 4컷만 있으면 돈다).
// 토끼 4컷을 임시 폴더에 복사해 쪽을 셋으로 늘리고(같은 그림) 2쪽부터 2화로 나눈다.
// 필요한 것: python3 + Pillow, puppeteer-core 와 크롬. 없으면 건너뛴다.
const path = require("path"), fs = require("fs"), os = require("os"), { execFileSync } = require("child_process");
let puppeteer;
try { puppeteer = require(fs.existsSync(path.join(os.homedir(), "node_modules/puppeteer-core")) ? path.join(os.homedir(), "node_modules/puppeteer-core") : "puppeteer-core"); }
catch (e) { console.log("건너뜀: puppeteer-core 가 없어요."); process.exit(0); }
const CHROME = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/google-chrome", "/usr/bin/chromium"].find(fs.existsSync);
if (!CHROME) { console.log("건너뜀: 크롬이 없어요."); process.exit(0); }

const ROOT = path.resolve(__dirname, "..");
const T = fs.mkdtempSync(path.join(os.tmpdir(), "만화발행본-"));
fs.cpSync(path.join(ROOT, "도구"), path.join(T, "도구"), { recursive: true, filter: s => !s.includes("__pycache__") });
fs.cpSync(path.join(ROOT, "토끼 4컷"), path.join(T, "토끼 4컷"), { recursive: true });
const BOOK = "토끼 4컷", BD = path.join(T, BOOK), PUB = path.join(T, "발행본", BOOK);
const py = (args, opt = {}) => execFileSync("python3", args, { cwd: T, encoding: "utf8", ...opt });
const tool = (n, ...a) => py([path.join(T, "도구", n), ...a]);
const M = code => py(["-c", "import sys; sys.path.insert(0, '도구'); import 만화 as M\n" + code]);
const data = () => JSON.parse(fs.readFileSync(path.join(BD, "만화.json"), "utf8"));

// 화면 말은 보는 사람의 언어를 따른다(도구/교정지틀.html · 발행본틀.html) — 이 시험은 한국어 화면을 본다(크롬 언어와 상관없이).
const 한국어 = async pg => (await pg.createCDPSession()).send("Network.setUserAgentOverride", { userAgent: await pg.browser().userAgent(), acceptLanguage: "ko-KR,ko" });
let pass = 0, fail = 0;
const ok = (c, what) => { if (c) pass++; else { fail++; console.log("✗", what); } };

// 쪽 셋: 1쪽(1화) · 2쪽(2화 「둘째」 시작) · 3쪽(2화)
M(`d = M.load("${BOOK}"); import copy
p = d["pages"][0]; a = copy.deepcopy(p); a["id"] = "2"; a["ep"] = "둘째"; b = copy.deepcopy(p); b["id"] = "3"
d["pages"] += [a, b]; M.save("${BOOK}", d, "시험")`);
ok(M(`print([(e["n"], e["title"], [p["id"] for p in e["pages"]]) for e in M.episodes(M.load("${BOOK}"))])`).trim()
   === "[(1, '', ['1']), (2, '둘째', ['2', '3'])]", "만화.episodes: ep 가 있는 쪽부터 새 화");

// 발행 정보가 없으면 빈 양식을 만들고 멈춘다
let code = 0; try { tool("발행본생성.py", BOOK, "--upto=1"); } catch (e) { code = e.status; }
ok(code === 1 && fs.existsSync(path.join(BD, "발행 정보.md")) && !fs.existsSync(PUB), "발행 정보가 없으면 빈 양식 · 멈춤");
fs.writeFileSync(path.join(BD, "발행 정보.md"), "# 발행 정보\n\n제목: 토끼 <4컷>\n필명: 하늘새\n태그: 개그, 동물\n주소:\n\n## 소개\n\n큰 당근을 찾는 토끼.\n");

const o1 = tool("발행본생성.py", BOOK, "--upto=1", "--hide");
ok(/1화/.test(o1) && !/2화 /.test(o1) && JSON.parse(fs.readFileSync(path.join(PUB, "files.json"), "utf8")).join() === "img/1-1.jpg", "--upto=1: 1화 그림 하나만 " + o1.split("\n")[0]);
ok(JSON.stringify(data().hide) === '["1"]' && /교정지에서 숨김: 1화/.test(o1), "--hide: 1화를 교정지에서 숨김");
ok(JSON.parse(fs.readFileSync(path.join(PUB, "기록.json"), "utf8")).upto === 1, "기록.json: 몇 화까지");
ok(/바뀐 화가 없다/.test(tool("발행본생성.py", BOOK, "--refresh")), "--refresh: 바뀐 화가 없으면 안 쓴다");

// 교정지: 숨긴 1화 쪽은 빠지고, 화 목록 · 첫 쪽 번호가 실린다
tool("교정지생성.py", BOOK, "--out=교정지/" + BOOK);
const D = JSON.parse(fs.readFileSync(path.join(T, "교정지", BOOK, "index.html"), "utf8").match(/const D = (\{.*\});\n/)[1]);
ok(D.pages.map(p => p.id).join() === "2,3" && D.pages[0].epn === 2 && !("epn" in D.pages[1]), "교정지: 숨긴 화의 쪽은 빠지고 2쪽에 2화 번호");
ok(JSON.stringify(D.eps.map(e => [e.n, e.title, e.hidden])) === '[[1,"",true],[2,"둘째",false]]', "교정지: 화 목록 · 숨김 표시");

// 받기: 교정지에서 3쪽에 「여기서 새 화」 · 1화(숨김) 완성본이 바뀌면 발행본 갱신
const DB = path.join(T, "db", "edits"); fs.mkdirSync(DB, { recursive: true });
const pg3 = data().pages[2];
fs.writeFileSync(path.join(DB, "x__3.json"), JSON.stringify({ book: BOOK, pid: "3", base: data().stamp, sent: true, cmd: "화 나누기",
  state: JSON.stringify({ els: pg3.els, panels: pg3.panels, file: pg3.file, refs: pg3.refs || [], refNotes: {}, memo: "", cuts: {}, newAfter: "", ep: "셋째" }) }));
const o2 = tool("받기.py", path.join(T, "db"));
ok(data().pages[2].ep === "셋째" && /바뀐 화가 없다/.test(o2), "받기: 3쪽부터 새 화 · 발행된 1화는 그대로라 발행본은 안 건드림");
M(`d = M.load("${BOOK}"); p = d["pages"][0]; p["els"][0]["text"] = "고친 말!"; M.save("${BOOK}", d, "시험"); M.render("${BOOK}", p)`);
const o3 = tool("발행본생성.py", BOOK, "--refresh");
ok(/발행 뒤 바뀐 화: 1화/.test(o3) && /← 바뀜/.test(o3), "발행 뒤 1화 완성본이 바뀌면 --refresh 가 다시 만든다");
ok(fs.readdirSync(path.join(T, "쓰레기통")).some(f => f.startsWith("발행본 " + BOOK + " img")), "옛 보기용 그림은 쓰레기통으로");
// 받기에 null ep 가 오면 경계를 뺀다
fs.writeFileSync(path.join(DB, "x__3.json"), JSON.stringify({ book: BOOK, pid: "3", base: data().stamp, sent: true, cmd: "화 나누기",
  state: JSON.stringify({ els: pg3.els, panels: pg3.panels, file: pg3.file, refs: pg3.refs || [], refNotes: {}, memo: "", cuts: {}, newAfter: "", ep: null }) }));
tool("받기.py", path.join(T, "db"));
ok(!("ep" in data().pages[2]), "받기: ep 가 null 이면 화 경계를 뺀다");
// 숨김.py
ok(/1화 → 없음/.test(tool("숨김.py", BOOK, "빼기", "1")) && !("hide" in data()), "숨김.py 빼기: 꺼내기");
ok(/없음 → 1-2화/.test(tool("숨김.py", BOOK, "더하기", "1-2")), "숨김.py 더하기 1-2");
code = 0; try { tool("숨김.py", BOOK, "더하기", "9"); } catch (e) { code = e.status; }
ok(code === 1, "없는 화를 숨기려 하면 멈춘다");
tool("교정지생성.py", BOOK, "--out=교정지/" + BOOK);
const D2 = JSON.parse(fs.readFileSync(path.join(T, "교정지", BOOK, "index.html"), "utf8").match(/const D = (\{.*\});\n/)[1]);
ok(D2.pages.map(p => p.id).join() === "2,3", "다 숨기면 마지막 화를 싣는다");
tool("숨김.py", BOOK, "빼기", "1-2");
tool("발행본생성.py", BOOK);                                  // 전부(2화까지)
tool("숨김.py", BOOK, "더하기", "1");
tool("교정지생성.py", BOOK, "--out=교정지/" + BOOK);

(async () => {
  const b = await puppeteer.launch({ executablePath: CHROME, headless: "new" });
  // 발행본 읽기
  for (const w of [375, 1200]) {
    const p = await b.newPage(); await 한국어(p); const errs = [];
    p.on("pageerror", e => errs.push(e.message.split("\n")[0]));
    await p.setViewport({ width: w, height: 800 });
    await p.goto("file://" + path.join(PUB, "index.html")); await p.evaluate(() => localStorage.clear()); await p.reload();
    await new Promise(r => setTimeout(r, 400));
    const c = await p.evaluate(() => ({ h1: document.querySelector(".work h1").textContent, eps: [...document.querySelectorAll(".ep")].map(a => a.textContent),
      cover: !!document.querySelector(".cover") && document.querySelector(".cover").naturalWidth > 0, wide: document.documentElement.scrollWidth > innerWidth }));
    ok(c.h1 === "토끼 <4컷>" && c.cover, w + "px 표지 · 표지 그림 " + JSON.stringify(c));
    ok(JSON.stringify(c.eps) === '["1화1쪽","2화둘째2쪽"]', w + "px 화 목록 " + JSON.stringify(c.eps));
    ok(!c.wide, w + "px 표지가 옆으로 안 밀린다");
    await p.click('.ep[href="#/2"]'); await new Promise(r => setTimeout(r, 600));
    const r = await p.evaluate(() => ({ imgs: [...document.querySelectorAll(".strip img")].map(i => [i.naturalWidth > 0, i.getBoundingClientRect().width <= innerWidth + 1]),
      h1: document.querySelector(".eh h1").textContent, next: document.getElementById("next").getAttribute("aria-disabled"), wide: document.documentElement.scrollWidth > innerWidth }));
    ok(r.imgs.length === 2 && r.imgs.every(([l, fit]) => l && fit) && r.h1 === "둘째", w + "px 2화: 쪽 그림 둘이 세로로 " + JSON.stringify(r));
    ok(r.next === "true" && !r.wide, w + "px 마지막 화 · 옆으로 안 밀림");
    await p.click("#prev"); await new Promise(r => setTimeout(r, 300));
    ok(await p.evaluate(() => location.hash === "#/1" && document.querySelectorAll(".strip img").length === 1), w + "px 이전 화");
    ok(!errs.length, w + "px 오류 없음 " + errs.join(" / "));
    if (w === 375) await p.screenshot({ path: path.join(T, "발행본-375.png") });
    await p.close();
  }
  // 교정지: 쪽 띠 딱지 · 「여기서 새 화」 · 발행 창 · 꺼내기
  const q = await b.newPage(); await 한국어(q); const errs = [];
  q.on("pageerror", e => errs.push(e.message.split("\n")[0]));
  await q.evaluateOnNewDocument(() => { localStorage.clear(); window.__docs = {}; window.__ping = "";
    const db = { collection: () => ({ get: async () => ({ docs: [] }) }), doc: id => ({ set: async v => { window.__docs[id] = v; }, delete: async () => { delete window.__docs[id]; } }) };
    window.claude = { use: async n => n === "db" ? db : n === "comments" ? { canSendToClaude: async () => "available", anchorFor: async () => ({}), sendToClaude: async o => { window.__ping = o.text; } } : null }; });
  await q.setViewport({ width: 1200, height: 900 });
  await q.goto("file://" + path.join(T, "교정지", BOOK, "index.html")); await new Promise(r => setTimeout(r, 600));
  const st = await q.evaluate(() => [...document.querySelectorAll("#strip button")].map(b => [b.dataset.pid, (b.querySelector(".epn") || {}).textContent || ""]));
  ok(JSON.stringify(st) === '[["2","2화"],["3",""]]', "쪽 띠: 숨긴 1화는 없고 2쪽에 「2화」 " + JSON.stringify(st));
  await q.click('#strip [data-pid="3"]'); await new Promise(r => setTimeout(r, 200));
  await q.click("#p-ep"); await new Promise(r => setTimeout(r, 200));
  await q.type("#p-ept", "셋째"); await new Promise(r => setTimeout(r, 1200));
  const s3 = await q.evaluate(() => ({ badge: (document.querySelector('#strip [data-pid="3"] .epn') || {}).textContent, doc: Object.values(window.__docs).map(v => JSON.parse(v.state).ep), cmd: document.getElementById("cmd").value }));
  ok(s3.badge === "새 화" && JSON.stringify(s3.doc) === '["셋째"]', "3쪽 「여기서 새 화」 → 붉은 「새 화」 · db 상태에 ep " + JSON.stringify(s3));
  ok(s3.cmd === "화 나누기", "명령 기본값: 화 나누기 " + s3.cmd);
  await q.click("#pub"); await new Promise(r => setTimeout(r, 200));
  const d = await q.evaluate(() => ({ open: document.getElementById("pdlg").open, opts: [...document.querySelectorAll("#pupto option")].map(o => o.textContent),
    warn: !document.getElementById("pwarn").hidden, hid: [...document.querySelectorAll("#phlist li span")].map(s => s.textContent) }));
  ok(d.open && JSON.stringify(d.opts) === '["1화","2화 · 둘째"]' && d.warn && JSON.stringify(d.hid) === '["1화"]', "발행 창: 화 목록 · 받지 않은 고침 경고 · 숨긴 화 " + JSON.stringify(d));
  await q.select("#pupto", "2"); await q.click("#pgo"); await new Promise(r => setTimeout(r, 300));
  ok(await q.evaluate(() => /^\[만화 발행\] 2화까지 · 교정지에서 숨김 예\n/.test(window.__ping) && /발행본생성.py "토끼 4컷" --upto=2 --hide/.test(window.__ping)), "발행 요청 알림");
  await q.click("#pub"); await q.click("#phlist button"); await new Promise(r => setTimeout(r, 300));
  ok(await q.evaluate(() => /^\[만화 꺼내기\] 1화\n/.test(window.__ping) && /숨김.py "토끼 4컷" 빼기 1/.test(window.__ping)), "꺼내기 알림");
  ok(!errs.length, "교정지 오류 없음 " + errs.join(" / "));
  await q.screenshot({ path: path.join(T, "교정지-화.png") });
  await q.close();
  await b.close();
  console.log(`\n${pass} 통과 · ${fail} 실패   (임시 폴더 ${T})`);
  process.exit(fail ? 1 : 0);
})();
