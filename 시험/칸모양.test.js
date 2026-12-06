// 칸 모양(사다리꼴 틀 · 안 그림은 틀에 꽉 차게, 크기만 키움) 왕복 시험 — node 칸모양.test.js   (puppeteer-core · 맥 크롬, 코덱스는 가짜)
const path = require("path"), fs = require("fs"), os = require("os"), { execFileSync, spawn } = require("child_process");
const puppeteer = require(fs.existsSync(path.join(os.homedir(), "node_modules/puppeteer-core")) ? path.join(os.homedir(), "node_modules/puppeteer-core") : "puppeteer-core");
const HERE = path.resolve(__dirname, ".."), R = [path.join(HERE, "로컬 런타임/로컬판.py"), path.resolve(HERE, "../../로컬 런타임/로컬판.py")].find(p => fs.existsSync(p));
const T = fs.mkdtempSync(path.join(process.env.OUT || os.tmpdir(), "칸모양-"));
let pass = 0, fail = 0; const ok = (c, m) => { c ? pass++ : fail++; console.log((c ? "  ✓ " : "  ✗ ") + m); };
const BIN = path.join(T, "bin"); fs.mkdirSync(BIN);
fs.copyFileSync(path.join(__dirname, "가짜codex.py"), path.join(BIN, "codex")); fs.chmodSync(path.join(BIN, "codex"), 0o755);
const ENV = { ...process.env, PATH: BIN + ":" + process.env.PATH, TMPDIR: T, CODEX: path.join(BIN, "codex") }; delete ENV.K; delete ENV["그림"];
// 슬롭스튜디오: 책은 일반판 것을 그대로 쓰고(SRC), 도구만 이 판의 것(HERE/도구)을 끼운다
// 책: 이 폴더에 그림까지 있으면 제 것, 아니면 일반판(바로 옆 또는 원래 프로젝트). 바탕화면 사본은 그림을 뺐다.
const SRC = [HERE, path.resolve(HERE, "../일반판"), path.join(process.env.SLOP_ORIG || path.join(os.homedir(), "Desktop/작문 api 버전"), "만화 스튜디오/일반판")].find(d => fs.existsSync(path.join(d, "던전 알바/원화")));
if (!SRC) { console.log("건너뜀: 그림 있는 던전 알바 책(원래 일반판)이 없어요. 관리자용 시험이에요(SLOP_ORIG=<원래 프로젝트>)."); process.exit(0); }
const G = path.join(T, "일반판"); fs.cpSync(SRC, G, { recursive: true, filter: s => !/\/(쓰레기통|시험|도구)(\/|$)/.test(s.slice(SRC.length)) });
fs.cpSync(path.join(HERE, "도구"), path.join(G, "도구"), { recursive: true, filter: s => !/__pycache__/.test(s) });
const py = (...a) => execFileSync("python3", a, { encoding: "utf-8", env: ENV, cwd: path.join(G, "도구") });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const BOOK = "던전 알바", SITE = path.join(T, "사이트"), PORT = 8782;
const json = () => JSON.parse(fs.readFileSync(path.join(G, BOOK, "만화.json"), "utf-8"));
const publish = () => { py("교정지생성.py", BOOK); py(R, "올리기", path.join(G, "교정지/index.html"), SITE, "--files", path.join(G, "교정지/files.json"), "--force"); };
const clearDb = () => fs.rmSync(path.join(SITE, ".db"), { recursive: true, force: true });
const px = (f, x, y) => JSON.parse(execFileSync("python3", ["-c", `from PIL import Image; import sys, json; print(json.dumps(Image.open(sys.argv[1]).convert("RGB").getpixel((int(sys.argv[2]), int(sys.argv[3])))))`, f, String(x), String(y)], { encoding: "utf-8" }));
const lastPrompt = () => { const ds = fs.readdirSync(T).filter(d => d.startsWith("codex-그리기-")).map(d => path.join(T, d, "받은 프롬프트.txt")).filter(f => fs.existsSync(f));
  return fs.readFileSync(ds.sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs)[0], "utf-8"); };
// 화면 말은 보는 사람의 언어를 따른다(도구/교정지틀.html · 발행본틀.html) — 이 시험은 한국어 화면을 본다(크롬 언어와 상관없이).
const 한국어 = async pg => (await pg.createCDPSession()).send("Network.setUserAgentOverride", { userAgent: await pg.browser().userAgent(), acceptLanguage: "ko-KR,ko" });
let srv;
(async () => {
  const br = await puppeteer.launch({ executablePath: "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", headless: "new", args: ["--no-sandbox"] });
  try {
    publish();
    srv = spawn("python3", [R, "띄우기", SITE, "--port", String(PORT), "--host", "127.0.0.1"], { stdio: "ignore" }); await sleep(900);
    const pg = await br.newPage(); await 한국어(pg); await pg.setViewport({ width: 1200, height: 2400 }); const errs = []; pg.on("pageerror", e => errs.push(e.message));
    const scr = (x, y) => pg.evaluate((x, y) => { const p = new DOMPoint(x, y).matrixTransform(document.getElementById("ov").getScreenCTM()); return [p.x, p.y]; }, x, y);
    const dragP = async (from, by) => { const a = await scr(...from), b = await scr(from[0] + by[0], from[1] + by[1]);
      await pg.mouse.move(...a); await pg.mouse.down(); for (let k = 1; k <= 6; k++) await pg.mouse.move(a[0] + (b[0] - a[0]) * k / 6, a[1] + (b[1] - a[1]) * k / 6); await pg.mouse.up(); await sleep(200); };
    const open = async pid => { await pg.goto(`http://127.0.0.1:${PORT}/`, { waitUntil: "load" }); await pg.waitForSelector("#strip [data-pid]");
      await pg.click(`#strip [data-pid="${pid}"]`); await sleep(300); await pg.click('.modes [data-m="panel"]'); await sleep(200); };
    const click = async id => { await pg.click("#" + id); await sleep(150); };
    const P0 = json().pages[1].panels[0], [x, y, w, h] = P0.r;

    console.log("1) 교정지: 칸 2-1 사다리꼴 + 안 그림 110%");
    await open("2"); await pg.mouse.click(...(await scr(x + w / 2, y + h / 2))); await sleep(200);
    ok(!!(await pg.$("#c-lay")) && !(await pg.$("#c-trap")), "「모양 바꾸기」만 먼저 보임");
    await click("c-lay"); await click("c-trap");
    ok((await pg.$$('[data-ph^="v"]')).length === 4, "사다리꼴: 꼭짓점 넷");
    await dragP([x + w, y + h], [-150, 0]);
    await click("c-zi"); await click("c-zi");
    ok(await pg.$eval("#c-zv", i => +i.value) === 110, "안 그림 크기 110%");
    ok(!(await pg.$("#c-inner")), "안 그림 옮기기는 없음");
    await click("c-zo"); await click("c-zo"); await click("c-zo");
    ok(await pg.$eval("#c-zv", i => +i.value) === 100, "100% 아래로는 안 줄어듦(꽉 참이 바닥)");
    await click("c-zi"); await click("c-zi");
    await dragP([x + w / 2, y + h / 2], [40, 0]); await dragP([x + w / 2 + 40, y + h / 2], [-40, 0]);
    const st = await pg.evaluate(() => ED["2"].panels[0]);
    ok(st.src && st.src.join() === P0.r.join() && st.q[2][0] === x + w - 150 && JSON.stringify(st.v) === '{"s":1.1}', "상태: src · q · v " + JSON.stringify([st.q[2], st.v]));
    ok(st.r.join() === [x, y, w, h].join(), "r = 틀을 감싸는 상자");
    const svg = await pg.$eval("#ov", e => e.innerHTML);
    ok(/clipPath id="lq0"/.test(svg) && (m => m && Math.abs(+m[1] - Math.max(w / (w - 20), h / (h - 20)) * 1.1) < 0.01)(svg.match(/matrix\(([\d.]+) 0 0 /)), "미리보기: 틀에 꽉 차게 × 1.1");
    await pg.click('.modes [data-m="text"]'); await sleep(200);
    ok(/clipPath id="lq0"/.test(await pg.$eval("#ov", e => e.innerHTML)), "글자 모드에서도 바뀐 칸이 보임");
    await sleep(1500);
    ok(await pg.$eval("#cmd", s => s.value) === "칸 확정", "명령 「칸 확정」");
    await pg.click("#send"); await sleep(1500);
    ok(/칸 2-1 모양 사다리꼴 안 그림 110%/.test(fs.readFileSync(path.join(SITE, ".알림.md"), "utf-8")), "알림 요약");

    console.log("2) 받기 → 완성본에 찍힘");
    const out = py("받기.py", path.join(SITE, ".db"));
    const c = json().pages[1].panels[0];
    ok(c.src && c.q && c.v && c.v.s === 1.1, "만화.json 에 src · q · v");
    ok(/만화판 다시 찍음: 2/.test(out), "2쪽 다시 찍음");
    const FIN = path.join(G, BOOK, "만화판", json().pages[1].file);
    const wpx = px(FIN, x + w - 40, y + h - 30);
    ok(wpx.every(v => v > 245), "틀 밖(잘린 모서리)은 하얗게 " + wpx);
    const inPx = px(FIN, x + 12, y + h / 2);
    ok(!inPx.every(v => v > 245), "틀 안쪽 가장자리까지 그림이 참(흰 띠 없음) " + inPx);
    const bpx = px(FIN, Math.round(x + w - 75), Math.round(y + h / 2));
    ok(bpx.every(v => v < 80), "기운 틀 선 " + bpx);
    clearDb();

    console.log("3) 칸 고치기 · 쪽 다시(배치대로)");
    py("그리기.py", "칸", BOOK, "2", "2-1", "make him louder", "fix");
    ok(lastPrompt().includes(`x=${c.src[0]}..${c.src[0] + c.src[2]}`), "칸 고치기는 원화의 src 자리");
    py("그리기.py", "쪽", BOOK, "2", "same scene");
    ok(/panel layout to follow/.test(lastPrompt()), "쪽 다시: 배치도를 둘째 그림으로");
    const vs = json().pages[1].versions; ok(vs[vs.length - 1].fit === true && /칸 배치/.test(vs[vs.length - 1].note), "그 판에 fit 표시");

    console.log("4) 교정지: 배치대로 그린 판 채택 → 안 그림 옮김 풀림 · 끄면 원래 칸");
    publish(); await open("2");
    await pg.mouse.click(...(await scr(x + w / 3, y + h / 2))); await sleep(200);
    await pg.click(`[data-ver="${vs[vs.length - 1].file}"]`); await sleep(200);
    const s2 = await pg.evaluate(() => ED["2"].panels[0]);
    ok(!s2.v && s2.src.join() === [x, y, w, h].join() && s2.q, "v 지우고 src = 틀 상자, q 는 그대로");
    await pg.mouse.click(...(await scr(x + w / 3, y + h / 2))); await sleep(200);
    await click("c-lay");
    const s3 = await pg.evaluate(() => ED["2"].panels[0]);
    ok(!s3.src && !s3.q && !s3.v && s3.r.join() === [x, y, w, h].join(), "「모양 바꾸기」 끄면 원래 칸");
    ok(!errs.length, "페이지 오류 없음 " + errs.join(" | "));
  } finally { await br.close(); if (srv) srv.kill(); }
  console.log(`\n${pass} 통과 · ${fail} 실패   (임시 폴더 ${T})`);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); if (srv) srv.kill(); process.exit(1); });
