// 언어.test.js — 교정지 · 발행본의 화면 말이 보는 사람의 언어(ko · en · ja · zh)를 따르는지, 클로드에게 가는 것은 한국어 그대로인지 본다.
//   1) 두 틀(도구/교정지틀.html · 발행본틀.html)의 말 사전: 키마다 네 언어가 다 있고 {0} 자리가 같다 · 틀이 쓰는 키가 사전에 다 있다
//   2) 크롬 언어 en · ja · zh 로 교정지 · 발행본을 열면 그 언어로 나온다 · 페이지 오류 없음 · 화면 틀에 한글이 안 남는다(책 내용 빼고)
//   3) en 화면에서 보낸 알림 · db 문서 · 발행 알림이 ko 화면에서 보낸 것과 바이트까지 같다 · 문서와 db 에 언어가 안 실린다
//   4) 머리의 언어 고르기: 바로 바뀌고, 다시 열어도 남고, 저장이 막혀도 페이지는 돈다
// 토끼 4컷만 있으면 돈다. 필요한 것: python3 + Pillow, puppeteer-core 와 크롬. 없으면 건너뛴다.
const path = require("path"), fs = require("fs"), os = require("os"), { execFileSync } = require("child_process");
let puppeteer;
try { puppeteer = require(fs.existsSync(path.join(os.homedir(), "node_modules/puppeteer-core")) ? path.join(os.homedir(), "node_modules/puppeteer-core") : "puppeteer-core"); }
catch (e) { console.log("건너뜀: puppeteer-core 가 없어요."); process.exit(0); }
const CHROME = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/google-chrome", "/usr/bin/chromium"].find(fs.existsSync);
if (!CHROME) { console.log("건너뜀: 크롬이 없어요."); process.exit(0); }

const ROOT = path.resolve(__dirname, "..");
let pass = 0, fail = 0;
const ok = (c, what) => { if (c) pass++; else { fail++; console.log("✗", what); } };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const LANGS = ["ko", "en", "ja", "zh"];

// ── 1) 사전 ───────────────────────────────────────────────
const dictOf = html => JSON.parse(html.slice(html.indexOf("/*I18N*/") + 8, html.indexOf("/*/I18N*/")));
const DICT = {};
for (const f of ["교정지틀.html", "발행본틀.html"]) {
  const html = fs.readFileSync(path.join(ROOT, "도구", f), "utf8"), d = DICT[f] = dictOf(html);
  const bad = Object.entries(d).filter(([k, v]) => !Array.isArray(v) || v.length !== 4 || v.some(s => typeof s !== "string") || !v[0]
    || new Set(v.map(s => JSON.stringify((s.match(/\{\d\}/g) || []).sort()))).size !== 1);
  ok(Object.keys(d).length > 10 && !bad.length, `${f}: 키 ${Object.keys(d).length}개 모두 네 언어 · 같은 자리표 ${bad.map(b => b[0]).join(",")}`);
  const used = new Set([...html.matchAll(/\bt\(\s*"([A-Za-z0-9]+)"/g), ...html.matchAll(/data-t(?:-html|-aria|-title)?="([A-Za-z0-9]+)"/g)].map(m => m[1]));
  for (const m of html.matchAll(/\bt\(([^()]*\?[^()]*)\)/g)) for (const q of m[1].matchAll(/[?:]\s*"([A-Za-z0-9]+)"/g)) used.add(q[1]);   // t(a ? "x" : "y")
  const miss = [...used].filter(k => !(k in d));
  ok(used.size > 5 && !miss.length, `${f}: 틀이 쓰는 키 ${used.size}개가 사전에 있다 ${miss.join(",")}`);
}
const TP = DICT["교정지틀.html"], TR = DICT["발행본틀.html"];
const L = (d, k, lang, ...a) => d[k][LANGS.indexOf(lang)].replace(/\{(\d)\}/g, (m, i) => a[i]);

// ── 책 준비: 토끼 4컷을 쪽 셋 · 화 둘로(발행본.test.js 와 같은 모양), 1화는 발행 뒤 숨김 ──
const T = fs.mkdtempSync(path.join(os.tmpdir(), "언어-"));
fs.cpSync(path.join(ROOT, "도구"), path.join(T, "도구"), { recursive: true, filter: s => !s.includes("__pycache__") });
fs.cpSync(path.join(ROOT, "토끼 4컷"), path.join(T, "토끼 4컷"), { recursive: true });
const BOOK = "토끼 4컷", PUB = path.join(T, "발행본", BOOK, "index.html"), PROOF = path.join(T, "교정지", BOOK, "index.html");
const py = args => execFileSync("python3", args, { cwd: T, encoding: "utf8" });
py(["-c", `import sys; sys.path.insert(0, '도구'); import 만화 as M, copy
d = M.load("${BOOK}"); p = d["pages"][0]; a = copy.deepcopy(p); a["id"] = "2"; a["ep"] = "둘째"; b = copy.deepcopy(p); b["id"] = "3"
d["pages"] += [a, b]; M.save("${BOOK}", d, "시험")`]);
fs.writeFileSync(path.join(T, BOOK, "발행 정보.md"), "# 발행 정보\n\n제목: 토끼 <4컷>\n필명: 하늘새\n태그: 개그, 동물\n주소:\n\n## 소개\n\n큰 당근을 찾는 토끼.\n");
py([path.join(T, "도구/발행본생성.py"), BOOK]);                       // 생성기 안의 점검(페이지점검.js)도 여기서 돈다
py([path.join(T, "도구/숨김.py"), BOOK, "더하기", "1"]);
py([path.join(T, "도구/교정지생성.py"), BOOK, "--out=교정지/" + BOOK]);

// 3) 문서에 언어가 안 실린다 — 생성한 html 에 고른 언어 · html lang 이 없다
for (const [name, f] of [["교정지", PROOF], ["발행본", PUB]]) {
  const s = fs.readFileSync(f, "utf8");
  ok(!/<html[^>]*\blang=/i.test(s) && !/"lang"\s*:/.test(s) && !/slop-studio:lang"\s*[:=]\s*"/.test(s), name + " 문서에 언어 값이 없다");
}

// 크롬 언어 흉내 — navigator.languages 를 바꾼다
const lang = async (pg, acc) => (await pg.createCDPSession()).send("Network.setUserAgentOverride", { userAgent: await pg.browser().userAgent(), acceptLanguage: acc });
const ACC = { ko: "ko-KR,ko", en: "en-US,en", ja: "ja-JP,ja", zh: "zh-CN,zh" };
// 가짜 런타임: db 문서 · 보낸 알림 · 자기 재발행(있으면 안 됨)을 기록한다. 첫 로드에만 저장소를 비운다.
const MOCK = () => {
  if (!sessionStorage.getItem("__init")) { try { localStorage.clear(); } catch (e) {} sessionStorage.setItem("__init", "1"); }
  window.__docs = {}; window.__pings = []; window.__pub = 0;
  const db = { collection: () => ({ get: async () => ({ docs: [] }) }), doc: id => ({ set: async v => { window.__docs[id] = v; }, delete: async () => { delete window.__docs[id]; } }) };
  const art = { publish: async () => { window.__pub++; return {}; } };
  window.claude = { use: async n => n === "db" ? db : n === "comments" ? { canSendToClaude: async () => "available", anchorFor: async () => ({}), sendToClaude: async o => { window.__pings.push(o.text); } } : n === "artifact" || n === "self" ? art : null };
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
};
const FIRE = e => { const r = e.getBoundingClientRect(), o = { bubbles: true, cancelable: true, clientX: r.x + r.width / 2, clientY: r.y + r.height / 2, pointerId: 1, isPrimary: true, pointerType: "mouse" };
  for (const t of ["pointerdown", "pointerup"]) e.dispatchEvent(new PointerEvent(t, o)); e.dispatchEvent(new MouseEvent("click", o)); };

// 교정지 화면 틀의 글(글자 · placeholder · aria-label · title)을 모은다 — 책 내용(제목 · 쪽 이름 · 대사 · 화 이름 · 판본 메모 · 파일 이름)은 뺀다.
const CHROME_TEXT = () => {
  const out = [], roots = [".top", "#strip", ".bar", "#insp", "#pdlg", "#hint", "#toast"].map(s => document.querySelector(s)).filter(Boolean);
  for (const r of roots) {
    const w = document.createTreeWalker(r, NodeFilter.SHOW_TEXT);
    for (let n; (n = w.nextNode());) { const p = n.parentElement; if (p.closest("textarea,#lang,#ttl,script,style")) continue; out.push(n.nodeValue); }
    r.querySelectorAll("[placeholder],[aria-label],[title]").forEach(e => { if (e.closest("#lang")) return; ["placeholder", "aria-label", "title"].forEach(a => e.hasAttribute(a) && out.push(e.getAttribute(a))); });
  }
  const content = new Set([D.title, D.book, D.stamp]);
  D.pages.forEach(p => { content.add(p.name); content.add(p.file); if (p.ep) content.add(p.ep);
    p.els.forEach(e => { if (e.text) { content.add(e.text); e.text.split("\n").forEach(x => content.add(x)); } });
    (p.versions || []).forEach(v => { content.add(v.note); content.add(v.file); }); });
  (D.eps || []).forEach(e => content.add(e.title)); Object.values(D.refs).forEach(r => content.add(r.name)); Object.keys(D.fx).forEach(n => content.add(n));
  let s = out.join("\n");
  [...content].filter(Boolean).sort((a, b) => b.length - a.length).forEach(c => { s = s.split(c).join(""); });
  return (s.match(/[^\n]*[가-힣][^\n]*/g) || []);
};

(async () => {
  const b = await puppeteer.launch({ executablePath: CHROME, headless: "new" });
  const open = async (file, acc, extra) => {
    const pg = await b.newPage(); const errs = [];
    pg.on("pageerror", e => errs.push(e.message.split("\n")[0])); pg.on("dialog", d => d.dismiss());
    await pg.setViewport({ width: 1200, height: 900 });
    await lang(pg, acc); await pg.evaluateOnNewDocument(MOCK); if (extra) await pg.evaluateOnNewDocument(extra);
    await pg.goto("file://" + file); await sleep(600);
    return { pg, errs };
  };

  // ── 2) 교정지: en · ja · zh ──
  for (const lg of ["en", "ja", "zh"]) {
    const { pg, errs } = await open(PROOF, ACC[lg]);
    const s = await pg.evaluate(() => ({ lang: document.documentElement.lang, title: document.title, send: document.getElementById("send").textContent, pick: document.getElementById("lang").value,
      modes: [...document.querySelectorAll(".modes button")].map(b => b.textContent), pub: document.getElementById("pub").textContent,
      cmds: [...document.querySelectorAll("#cmd option")].map(o => [o.value, o.textContent]), status: document.getElementById("status").textContent,
      badge: (document.querySelector("#strip .epn") || {}).textContent }));
    ok(s.lang === lg && s.pick === lg && s.title === L(TP, "docTitle", lg, BOOK), `${lg} 교정지: 언어 ${s.lang} · 고르기 ${s.pick} · 탭 제목 ${s.title}`);
    ok(s.send === L(TP, "send", lg) && s.pub === L(TP, "pub", lg) && s.status === L(TP, "stNone", lg) && s.badge === L(TP, "epN", lg, 2), `${lg} 교정지: 보내기 · 발행 · 상태 · 화 딱지 ${JSON.stringify([s.send, s.pub, s.status, s.badge])}`);
    ok(JSON.stringify(s.modes) === JSON.stringify(["modeText", "modePanel", "modeFinal"].map(k => L(TP, k, lg))), `${lg} 교정지: 보기 단추 ${s.modes}`);
    ok(s.cmds.every(([v, t]) => /[가-힣]/.test(v) && !/[가-힣]/.test(t)) && s.cmds[0][0] === "글자 확정" && s.cmds[0][1] === L(TP, "cmdLetter", lg), `${lg} 교정지: 명령 이름은 그 언어 · 값은 한국어 ${JSON.stringify(s.cmds.slice(0, 2))}`);
    // 화면마다 틀 글 모으기: 글자(고른 것 있음) · 칸(고른 것 있음) · 완성본 · 발행 창
    let left = await pg.evaluate(CHROME_TEXT);
    await pg.evaluate(F => { eval("(" + F + ")")(document.querySelector('#ov [data-i="0"]')); }, FIRE.toString()); await sleep(150);
    ok(await pg.$("#f-text") !== null, `${lg} 교정지: 글자를 누르면 고른 글자 칸`);
    left = left.concat(await pg.evaluate(CHROME_TEXT));
    await pg.evaluate(F => { const f = eval("(" + F + ")"); f(document.querySelector('.modes [data-m="panel"]')); }, FIRE.toString()); await sleep(150);
    await pg.evaluate(F => { const e = document.querySelector("#ov [data-p]"); if (e) eval("(" + F + ")")(e); }, FIRE.toString()); await sleep(150);
    await pg.evaluate(() => { const b = document.getElementById("c-lay"); if (b) b.click(); }); await sleep(150);   // 칸 모양 켬 → 사다리꼴 · 크기 줄
    left = left.concat(await pg.evaluate(CHROME_TEXT));
    await pg.evaluate(F => { eval("(" + F + ")")(document.querySelector('.modes [data-m="final"]')); }, FIRE.toString()); await sleep(150);
    await pg.click("#pub"); await sleep(150);
    left = left.concat(await pg.evaluate(CHROME_TEXT));
    const dlg = await pg.evaluate(() => ({ opts: [...document.querySelectorAll("#pupto option")].map(o => o.textContent), hid: [...document.querySelectorAll("#phlist li")].map(l => l.textContent) }));
    ok(dlg.opts[1] === L(TP, "epN", lg, 2) + " · 둘째" && dlg.hid[0] === L(TP, "epN", lg, 1) + L(TP, "restore", lg), `${lg} 발행 창: 화 목록 · 꺼내기 ${JSON.stringify(dlg)}`);
    ok(!left.length, `${lg} 교정지: 화면 틀에 한글이 안 남는다 ${JSON.stringify([...new Set(left)].slice(0, 6))}`);
    ok(!errs.length, `${lg} 교정지: 오류 없음 ${errs.join(" / ")}`);
    await pg.close();
  }

  // ── 3) en 화면에서 보낸 것 = ko 화면에서 보낸 것 ──
  const run = async lg => {
    const { pg, errs } = await open(PROOF, ACC[lg]);
    await pg.click('#strip [data-pid="3"]'); await sleep(150);
    await pg.click("#p-ep"); await sleep(150);
    await pg.type("#p-ept", "셋째"); await pg.type("#p-memo", "밤으로 바꿔 주세요");
    await pg.evaluate(() => { const b = document.querySelector('[data-add="say"]'); b.click(); });                   // 새 말풍선(기본 글은 화면 말)
    await pg.evaluate(() => { const t = document.getElementById("f-text"); t.value = "새 대사"; t.dispatchEvent(new Event("input", { bubbles: true })); });
    await pg.select("#cmd", "쪽 다시 그리기"); await sleep(1700);                                                       // 값(한국어)으로 고른다
    const cmd = await pg.evaluate(() => document.getElementById("cmd").value);
    await pg.click("#send"); await sleep(800);
    const press = sel => pg.evaluate(s => document.querySelector(s).click(), sel);         // 창이 아래 띠에 가려도 누른다
    await press("#pub"); await pg.select("#pupto", "2"); await press("#pgo"); await sleep(300);
    await press("#pub"); await press("#phlist button"); await sleep(300);
    const r = await pg.evaluate(() => ({ pings: window.__pings, docs: Object.fromEntries(Object.entries(window.__docs).map(([k, v]) => [k, Object.assign({}, v, { t: 0 })])),
      pub: window.__pub, toast: document.getElementById("toast").textContent, ls: Object.keys(localStorage) }));
    r.cmd = cmd; r.errs = errs; await pg.close(); return r;
  };
  const ko = await run("ko"), en = await run("en");
  ok(ko.pings.length === 3 && /^\[만화 보내기\] 명령: /.test(ko.pings[0]) && /^\[만화 발행\] 2화까지/.test(ko.pings[1]) && /^\[만화 꺼내기\] 1화/.test(ko.pings[2]), "ko: 보내기 · 발행 · 꺼내기 알림 셋");
  ok(JSON.stringify(en.pings) === JSON.stringify(ko.pings), "en 화면의 알림 셋이 ko 와 바이트까지 같다\n  ko " + JSON.stringify(ko.pings[0]) + "\n  en " + JSON.stringify(en.pings[0]));
  ok(en.cmd === "쪽 다시 그리기" && ko.cmd === en.cmd && Object.keys(en.docs).length === 1 && JSON.stringify(en.docs) === JSON.stringify(ko.docs),
     `en 화면의 db 문서(명령 · 상태)가 ko 와 같다 ${en.cmd}\n  ko ${JSON.stringify(ko.docs).slice(0, 300)}\n  en ${JSON.stringify(en.docs).slice(0, 300)}`);
  ok(Object.values(en.docs).every(v => JSON.stringify(Object.keys(v)) === JSON.stringify(["book", "pid", "base", "sent", "cmd", "t", "state"])) && !/"lang"|slop-studio:lang/.test(JSON.stringify(en.docs)), "db 문서에 언어가 안 실린다");
  ok(en.pub === 0 && ko.pub === 0, "교정지는 스스로 다시 발행하지 않는다(문서에 언어가 들어갈 길이 없다)");
  ok(en.toast === L(TP, "sent", "en") && ko.toast === L(TP, "sent", "ko"), `알림 뒤 안내는 화면 말로 ${JSON.stringify([en.toast, ko.toast])}`);
  ok(!en.errs.length && !ko.errs.length, "보내기 오류 없음 " + en.errs.concat(ko.errs).join(" / "));
  // 명령 이름을 다른 말로 적어도(대소문자 무관) 한국어 값으로 — 아니면 그대로
  {
    const { pg } = await open(PROOF, ACC.en);
    const c = await pg.evaluate(() => [canonCmd("accept LETTERING"), canonCmd("ページ描き直し"), canonCmd("分话"), canonCmd("글자 그림"), canonCmd("뭔가 다른 것")]);
    ok(JSON.stringify(c) === JSON.stringify(["글자 확정", "쪽 다시 그리기", "화 나누기", "글자 그림", "뭔가 다른 것"]), "명령 동의어 → 한국어 값 " + JSON.stringify(c));
    await pg.close();
  }

  // ── 4) 언어 고르기 ──
  {
    const { pg, errs } = await open(PROOF, "fr-FR,fr");
    ok(await pg.evaluate(() => document.documentElement.lang) === "en", "그 밖의 언어(fr)는 영어");
    await pg.select("#lang", "ja"); await sleep(200);
    const a = await pg.evaluate(() => ({ send: document.getElementById("send").textContent, status: document.getElementById("status").textContent, h2: document.querySelector("#insp h2").textContent, ls: localStorage.getItem("slop-studio:lang") }));
    ok(a.send === L(TP, "send", "ja") && a.status === L(TP, "stNone", "ja") && a.ls === "ja" && a.h2.startsWith(L(TP, "addText", "ja")), "고르기 → 바로 일본어 · 이 브라우저에 기억 " + JSON.stringify(a));
    await pg.reload(); await sleep(600);
    const re = await pg.evaluate(() => [document.documentElement.lang, document.getElementById("send").textContent, document.getElementById("lang").value]);
    ok(re[0] === "ja" && re[1] === L(TP, "send", "ja") && re[2] === "ja", "다시 열어도 일본어 " + re);
    await pg.select("#lang", "ko"); await sleep(200);
    ok(JSON.stringify(await pg.evaluate(() => [document.getElementById("send").textContent, document.title])) === JSON.stringify(["클로드에게 보내기", BOOK + " 만화 교정지"]), "고르기 → 한국어로 돌아옴(탭 제목도 옛 그대로)");
    ok(!errs.length, "고르기 오류 없음 " + errs.join(" / "));
    await pg.close();
  }
  {
    const block = () => { Object.defineProperty(window, "localStorage", { get() { throw new Error("막힘"); } }); };
    const { pg, errs } = await open(PROOF, ACC.zh, block);
    const a = await pg.evaluate(() => document.getElementById("send").textContent);
    await pg.select("#lang", "en"); await sleep(200);
    const c = await pg.evaluate(() => document.getElementById("send").textContent);
    ok(a === L(TP, "send", "zh") && c === L(TP, "send", "en") && !errs.length, `저장소가 막혀도 돈다 ${a} → ${c} ${errs.join(" / ")}`);
    await pg.close();
  }

  // ── 2) 발행본: en · ja · zh ──
  const READER_TEXT = () => {
    const out = [];
    for (const r of [document.querySelector(".top"), document.getElementById("main"), document.getElementById("bot")]) {
      const w = document.createTreeWalker(r, NodeFilter.SHOW_TEXT);
      for (let n; (n = w.nextNode());) if (!n.parentElement.closest("#lang,.av,[hidden]")) out.push(n.nodeValue);   // .av = 필명 첫 글자(내용)
      r.querySelectorAll("[aria-label],[alt]").forEach(e => { if (!e.closest("#lang")) ["aria-label", "alt"].forEach(a => e.hasAttribute(a) && out.push(e.getAttribute(a))); });
    }
    const content = [META.title, META.author, META.intro, ...(META.tags || []), ...EPS.map(e => e.t), "큰 당근"].filter(Boolean);
    let s = out.join("\n"); content.sort((a, b) => b.length - a.length).forEach(c => { s = s.split(c).join(""); });
    return s.match(/[^\n]*[가-힣][^\n]*/g) || [];
  };
  for (const lg of ["en", "ja", "zh"]) {
    const { pg, errs } = await open(PUB, ACC[lg]);
    const c = await pg.evaluate(() => ({ lang: document.documentElement.lang, k: document.querySelector(".work .k").textContent, cta: document.querySelector(".cta a").textContent,
      eps: [...document.querySelectorAll(".ep")].map(a => [a.querySelector(".n").textContent, a.querySelector(".s").textContent]), sort: document.querySelector(".lh button").textContent }));
    ok(c.lang === lg && c.cta === L(TR, "startFrom", lg, 1) && c.sort === L(TR, "sortAsc", lg) && c.k.startsWith(L(TR, "comic", lg) + " · " + L(TR, "epCount", lg, 2)), `${lg} 발행본 표지 ${JSON.stringify(c)}`);
    ok(JSON.stringify(c.eps) === JSON.stringify([[L(TR, "epN", lg, 1), L(TR, "pageCountOne", lg, 1)], [L(TR, "epN", lg, 2), L(TR, "pageCount", lg, 2)]]), `${lg} 발행본 화 목록 ${JSON.stringify(c.eps)}`);
    let left = await pg.evaluate(READER_TEXT);
    await pg.click('.ep[href="#/2"]'); await sleep(400);
    const r = await pg.evaluate(() => ({ sub: document.getElementById("hsub").textContent, fin: (document.querySelector(".end .fin") || {}).textContent, prev: document.getElementById("prev").textContent,
      alt: document.querySelector(".strip img").alt, title: document.title }));
    ok(r.sub === L(TR, "epN", lg, 2) + " · 둘째" && r.fin === L(TR, "fin", lg) && r.prev === "‹" + L(TR, "prevEp", lg) && r.alt === L(TR, "pageAlt", lg, 2, 1, "큰 당근") && r.title.startsWith(L(TR, "epN", lg, 2)), `${lg} 발행본 읽기 ${JSON.stringify(r)}`);
    left = left.concat(await pg.evaluate(READER_TEXT));
    ok(!left.length, `${lg} 발행본: 화면 틀에 한글이 안 남는다 ${JSON.stringify([...new Set(left)].slice(0, 6))}`);
    ok(!errs.length, `${lg} 발행본 오류 없음 ${errs.join(" / ")}`);
    await pg.close();
  }
  {
    const { pg, errs } = await open(PUB, ACC.ko);
    ok(await pg.evaluate(() => document.querySelector(".cta a").textContent) === "1화부터 보기", "ko 발행본은 옛 글 그대로");
    await pg.select("#lang", "zh"); await sleep(200);
    const a = await pg.evaluate(() => ({ cta: document.querySelector(".cta a").textContent, nav: document.getElementById("list").textContent, ls: localStorage.getItem("slop-studio:lang"), mem: Object.keys(localStorage) }));
    ok(a.cta === L(TR, "startFrom", "zh", 1) && a.nav === "≡" + L(TR, "list", "zh") && a.ls === "zh", "발행본 고르기 → 바로 중국어 · 기억 " + JSON.stringify(a));
    await pg.reload(); await sleep(500);
    ok(await pg.evaluate(() => document.querySelector(".cta a").textContent) === L(TR, "startFrom", "zh", 1), "발행본 다시 열어도 중국어");
    ok(!errs.length, "발행본 고르기 오류 없음 " + errs.join(" / "));
    await pg.close();
  }
  await b.close();
  console.log(`\n${pass} 통과 · ${fail} 실패   (임시 폴더 ${T})`);
  process.exit(fail ? 1 : 0);
})();
