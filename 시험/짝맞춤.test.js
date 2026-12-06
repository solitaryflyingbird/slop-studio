// 짝맞춤 시험 — 파이썬(만화.py, 완성본)과 교정지 JS(미리보기)가 같은 셈을 하는지. node 짝맞춤.test.js   (puppeteer-core · 맥 크롬)
// 브라우저와 PIL 로 나뉜 물리적 경계라 셈이 두 벌일 수밖에 없다. 그 두 벌의 유일한 동기화 지점이 이 시험이다:
//   fit_xform ↔ layoutSvg · border_w ↔ BW · panel_shape ↔ shapeOf · skin_scale ↔ skinScale · art_pending ↔ artPending · DEF_SIZE ↔ skinScale 기본값
// 한쪽 셈을 고치면 여기서 깨진다. 말풍선 크기(say_geom ↔ sayGeom)는 글꼴(산돌고딕 PIL ↔ 브라우저)이 달라 비율만 느슨하게 본다.
const path = require("path"), fs = require("fs"), os = require("os"), { execFileSync, spawn } = require("child_process");
const puppeteer = require(fs.existsSync(path.join(os.homedir(), "node_modules/puppeteer-core")) ? path.join(os.homedir(), "node_modules/puppeteer-core") : "puppeteer-core");
const HERE = path.resolve(__dirname, ".."), R = [path.join(HERE, "로컬 런타임/로컬판.py"), path.resolve(HERE, "../../로컬 런타임/로컬판.py")].find(p => fs.existsSync(p));
// 책: 이 폴더에 그림까지 있으면 제 것, 아니면 일반판(바로 옆 또는 원래 프로젝트). 바탕화면 사본은 그림을 뺐다.
const SRC = [HERE, path.resolve(HERE, "../일반판"), path.join(process.env.SLOP_ORIG || path.join(os.homedir(), "Desktop/작문 api 버전"), "만화 스튜디오/일반판")].find(d => fs.existsSync(path.join(d, "던전 알바/원화")));
if (!SRC) { console.log("건너뜀: 그림 있는 던전 알바 책(원래 일반판)이 없어요. 관리자용 시험이에요(SLOP_ORIG=<원래 프로젝트>)."); process.exit(0); }
const T = fs.mkdtempSync(path.join(process.env.OUT || os.tmpdir(), "짝맞춤-"));
let pass = 0, fail = 0; const ok = (c, m) => { c ? pass++ : fail++; console.log((c ? "  ✓ " : "  ✗ ") + m); };
const G = path.join(T, "판"); fs.cpSync(SRC, G, { recursive: true, filter: s => !/\/(쓰레기통|시험|도구)(\/|$)/.test(s.slice(SRC.length)) });
fs.cpSync(path.join(HERE, "도구"), path.join(G, "도구"), { recursive: true, filter: s => !/__pycache__/.test(s) });
const py = (...a) => execFileSync("python3", a, { encoding: "utf-8", cwd: path.join(G, "도구") });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const BOOK = "던전 알바", SITE = path.join(T, "사이트"), PORT = 8783;

// ── 같은 입력 ──
const W = 1024;
const PANELS = [
  { r: [4, 4, 1016, 450], src: [4, 4, 1016, 450] },                                                       // 모양만 켬
  { r: [4, 460, 636, 479], src: [4, 460, 640, 440], q: [[4, 460], [640, 460], [480, 939], [4, 892]] },   // 사다리꼴
  { r: [492, 460, 528, 532], src: [652, 460, 368, 470], q: [[652, 460], [1020, 460], [1020, 992], [492, 940]], v: { s: 1.35 } },
  { r: [4, 902, 1016, 630], src: [4, 1000, 300, 200], q: [[4, 902], [1020, 1002], [1020, 1532], [4, 1532]], v: { s: 1 } },
  { r: [100, 100, 20, 20], src: [100, 100, 10, 10] },                                                    // 테두리보다 작은 src
];
const SKINS = [
  { t: "sfx", text: "쿵", c: [300, 300], size: 84, skin: { file: "x", box: [-50, -40, 100, 80], base: { size: 60, text: "쿵" } } },
  { t: "sfx", text: "쿵", c: [300, 300], skin: { file: "x", box: [-50, -40, 100, 80], base: { size: 42, text: "쿵" } } },
  { t: "big", text: "쾅", c: [300, 300], skin: { file: "x", box: [-50, -40, 100, 80], base: { size: 100, text: "쾅" } } },
  { t: "big", text: "쾅", c: [300, 300], size: 150, skin: { file: "x", box: [0, 0, 1, 1] } },             // base 없음 → 1, 1
  { t: "say", text: "안녕하세요\n반가워요", c: [400, 400], size: 40, skin: { file: "x", box: [0, 0, 1, 1], base: { size: 34, text: "안녕하세요\n반가워요" } } },
  { t: "think", text: "음…", c: [400, 400], pad: 40, skin: { file: "x", box: [0, 0, 1, 1], base: { size: 34, text: "음…" } } },
];
const ARTS = [
  {}, { art: "  " }, { art: "번개" }, { art: "번개", cands: [{ req: "번개" }] }, { art: "번개 ", skin: { req: "번개" } },
  { art: "번개", cands: [{ req: "번개" }], redo: true }, { artRef: "up:a" }, { artRef: "up:a", cands: [{ req: "", ref: "up:a" }] },
  { artRef: "up:a", cands: [{ ref: "up:a" }] }, { art: "번개", artRef: "up:a", cands: [{ req: "번개" }] },
  { art: "번개", artRef: "up:a", cands: [{ req: "번개", ref: "up:a" }] }, { art: "", artRef: "", cands: [] },
];

const PYCODE = `
import sys, json; sys.path.insert(0, ".")
import 만화 as M
I = json.load(sys.stdin); W = I["W"]
fit = []
for c in I["panels"]:
    (ix, iy, iw, ih), k, px, py = M.fit_xform(c, W)
    fit.append({"k": k, "tx": px - k * ix, "ty": py - k * iy, "shape": [list(v) for v in M.panel_shape(c)]})
print(json.dumps({"bw": M.border_w(W), "fit": fit, "skin": [list(M.skin_scale(e)) for e in I["skins"]],
                  "pend": [M.art_pending(e) for e in I["arts"]], "def": M.DEF_SIZE}))`;

// 화면 말은 보는 사람의 언어를 따른다(도구/교정지틀.html · 발행본틀.html) — 이 시험은 한국어 화면을 본다(크롬 언어와 상관없이).
const 한국어 = async pg => (await pg.createCDPSession()).send("Network.setUserAgentOverride", { userAgent: await pg.browser().userAgent(), acceptLanguage: "ko-KR,ko" });
let srv;
(async () => {
  const br = await puppeteer.launch({ executablePath: "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", headless: "new", args: ["--no-sandbox"] });
  try {
    py("교정지생성.py", BOOK);
    py(R, "올리기", path.join(G, "교정지/index.html"), SITE, "--files", path.join(G, "교정지/files.json"), "--force");
    srv = spawn("python3", [R, "띄우기", SITE, "--port", String(PORT), "--host", "127.0.0.1"], { stdio: "ignore" }); await sleep(900);
    const pg = await br.newPage(); await 한국어(pg); const errs = []; pg.on("pageerror", e => errs.push(e.message));
    await pg.goto(`http://127.0.0.1:${PORT}/`, { waitUntil: "load" }); await pg.waitForSelector("#strip [data-pid]");
    await pg.evaluate(() => document.fonts.ready);
    const P = JSON.parse(execFileSync("python3", ["-c", PYCODE], { encoding: "utf-8", cwd: path.join(G, "도구"), input: JSON.stringify({ W, panels: PANELS, skins: SKINS, arts: ARTS }) }));
    const J = await pg.evaluate((panels, skins, arts) => {
      const fit = panels.map(c => { const svg = layoutSvg({ panels: [c] }, "x.png"), m = svg.match(/matrix\(([-\d.e]+) 0 0 ([-\d.e]+) ([-\d.e]+) ([-\d.e]+)\)/);
        return { k: +m[1], tx: +m[3], ty: +m[4], shape: shapeOf(c) }; });
      return { W, bw: BW, fit, skin: skins.map(e => skinScale(e)), pend: arts.map(e => artPending(e)),
               def: { sfx: skinScale({ t: "sfx", skin: { base: { size: 1 } } })[0], big: skinScale({ t: "big", skin: { base: { size: 1 } } })[0] } };
    }, PANELS, SKINS, ARTS);
    const near = (a, b, eps) => Math.abs(a - b) <= eps;

    console.log("1) 칸 틀 · 그림 맞추기");
    ok(J.W === W, `교정지 쪽 폭 ${J.W}`);
    ok(J.bw === P.bw, `틀 선 두께 BW ${J.bw} = border_w ${P.bw}`);
    PANELS.forEach((c, i) => {
      const a = J.fit[i], b = P.fit[i];
      ok(JSON.stringify(a.shape) === JSON.stringify(b.shape), `칸 ${i + 1} 틀 모양 같음`);
      ok(near(a.k, b.k, 1e-9) && near(a.tx, b.tx, 1e-6) && near(a.ty, b.ty, 1e-6), `칸 ${i + 1} 배율 · 자리 같음 (k ${a.k.toFixed(4)} / ${b.k.toFixed(4)}, tx ${a.tx.toFixed(2)} / ${b.tx.toFixed(2)})`);
    });
    console.log("2) 글자 그림 크기 따라가기");
    SKINS.forEach((e, i) => {
      const [jx, jy] = J.skin[i], [px, py] = P.skin[i], say = ["say", "shout", "think"].includes(e.t), eps = say ? 0.03 : 1e-12;
      ok(near(jx, px, eps) && near(jy, py, eps), `${e.t} ${say ? "(글꼴 달라 ±3%)" : ""} ${jx.toFixed(4)},${jy.toFixed(4)} / ${px.toFixed(4)},${py.toFixed(4)}`);
    });
    ok(J.def.sfx === P.def.sfx && J.def.big === P.def.big, `기본 글자 크기 sfx ${J.def.sfx} · big ${J.def.big}`);
    console.log("3) 글자 그림 그릴 차례(받기 ↔ 교정지)");
    ARTS.forEach((e, i) => ok(J.pend[i] === P.pend[i], `${JSON.stringify(e)} → ${J.pend[i]}`));
    ok(!errs.length, "페이지 오류 없음 " + errs.join(" | "));
  } finally { await br.close(); if (srv) srv.kill(); }
  console.log(`\n${pass} 통과 · ${fail} 실패   (임시 폴더 ${T})`);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); if (srv) srv.kill(); process.exit(1); });
