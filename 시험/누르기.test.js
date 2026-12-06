// 누르기.test.js — 예시 책(토끼 4컷)으로 교정지를 만들어 진짜 크롬에서 연 뒤, 단추 · 글자 · 칸 · 쪽을 전부 눌러 본다(관리자용).
// 모드마다(글자 · 칸 · 완성) 누른 뒤 새로 생긴 것도 한 번씩 더 누른다. 페이지 스크립트 오류가 하나라도 나면 실패.
// 생성기의 점검(도구/페이지점검.js, 가짜 DOM)보다 무겁지만 진짜 브라우저라 더 정확하다.
// 필요한 것: puppeteer-core 와 크롬. 없으면 건너뛴다.
const path = require("path"), fs = require("fs"), os = require("os"), { execFileSync } = require("child_process");
let puppeteer;
try { puppeteer = require(fs.existsSync(path.join(os.homedir(), "node_modules/puppeteer-core")) ? path.join(os.homedir(), "node_modules/puppeteer-core") : "puppeteer-core"); }
catch (e) { console.log("건너뜀: puppeteer-core 가 없어요."); process.exit(0); }
const CHROME = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/google-chrome", "/usr/bin/chromium"].find(fs.existsSync);
if (!CHROME) { console.log("건너뜀: 크롬이 없어요."); process.exit(0); }

const ROOT = path.resolve(__dirname, "..");
const T = fs.mkdtempSync(path.join(os.tmpdir(), "누르기-"));
fs.cpSync(path.join(ROOT, "도구"), path.join(T, "도구"), { recursive: true });
fs.cpSync(path.join(ROOT, "토끼 4컷"), path.join(T, "토끼 4컷"), { recursive: true });
execFileSync("python3", ["도구/교정지생성.py", "토끼 4컷", "--out=교정지/토끼"], { cwd: T, stdio: "pipe" });
const FILE = path.join(T, "교정지/토끼/index.html");

// 화면 말은 보는 사람의 언어를 따른다(도구/교정지틀.html · 발행본틀.html) — 이 시험은 한국어 화면을 본다(크롬 언어와 상관없이).
const 한국어 = async pg => (await pg.createCDPSession()).send("Network.setUserAgentOverride", { userAgent: await pg.browser().userAgent(), acceptLanguage: "ko-KR,ko" });
const SEL = "button, .tap, input[type=checkbox], summary, svg [data-i], svg [data-h], svg [data-p], svg [data-ph], [data-pid]";
const FIRE = e => { const r = e.getBoundingClientRect(), o = { bubbles: true, cancelable: true, clientX: r.x + r.width / 2, clientY: r.y + r.height / 2, pointerId: 1, isPrimary: true, pointerType: "mouse" };
  for (const t of ["pointerdown", "mousedown", "pointerup", "mouseup"]) e.dispatchEvent(new (t.startsWith("p") ? PointerEvent : MouseEvent)(t, o));
  e.dispatchEvent(new MouseEvent("click", o)); };

(async () => {
  const b = await puppeteer.launch({ executablePath: CHROME, headless: "new" });
  let pass = 0, fail = 0;
  for (const w of [420, 1200]) for (const mode of ["text", "panel", "final"]) {
    const p = await b.newPage(); await 한국어(p); let errs = [];
    p.on("pageerror", e => errs.push(e.message.split("\n")[0])); p.on("dialog", d => d.dismiss());
    await p.evaluateOnNewDocument(() => { localStorage.clear(); window.claude = { use: async () => null };
      HTMLDialogElement.prototype.showModal = function () { this.open = true; }; });
    await p.setViewport({ width: w, height: 900 });
    const load = async () => { await p.goto("file://" + FILE); await new Promise(r => setTimeout(r, 500));
      await p.evaluate((m, F) => { const b = document.querySelector(`.modes [data-m="${m}"]`); if (b) eval("(" + F + ")")(b); }, mode, FIRE.toString()); };
    await load(); const n = await p.evaluate(s => document.querySelectorAll(s).length, SEL);
    for (let i = 0; i < n; i++) {
      await load(); errs = [];
      const label = await p.evaluate((s, i, F) => { const e = document.querySelectorAll(s)[i]; if (!e) return null; eval("(" + F + ")")(e); return (e.textContent || e.id || e.getAttribute("class") || e.tagName).trim().slice(0, 16); }, SEL, i, FIRE.toString());
      await new Promise(r => setTimeout(r, 100));
      const m = await p.evaluate(s => document.querySelectorAll(s).length, SEL);
      for (let j = 0; j < m; j++) await p.evaluate((s, j, F) => { const e = document.querySelectorAll(s)[j]; if (e && !/삭제|지우기|비우기/.test(e.textContent)) eval("(" + F + ")")(e); }, SEL, j, FIRE.toString());
      await new Promise(r => setTimeout(r, 100));
      if (label === null) continue;
      if (errs.length) { fail++; console.log("✗", w + "px", mode, JSON.stringify(label), [...new Set(errs)].join(" / ")); } else pass++;
    }
    await p.close();
  }
  await b.close();
  console.log(`\n${pass} 통과 · ${fail} 실패   (임시 폴더 ${T})`);
  process.exit(fail ? 1 : 0);
})();
