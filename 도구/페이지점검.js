// 페이지점검.js — 생성한 교정지 html 의 스크립트를 node 에서 굴려 본다. 의존성 없음.
// 사용: node 페이지점검.js <교정지.html>      (통과하면 아무것도 안 찍고 0, 걸리면 까닭을 찍고 1)
//
// 왜 있나: 처음 화면만 띄워 보는 점검은 「눌러야 도는 코드」를 한 번도 안 돌린다.
// 2026-12-02 번호를 눌러 고침 칸을 열 때만 도는 줄이 없는 변수(fd)를 가리켜 화면이 멈췄는데,
// 발행 전 점검도 시험도 못 잡았다. 그래서 페이지가 단 이벤트 처리기를 전부 모아 몇 바퀴 직접 불러 본다.
//
// 가짜 DOM 이라 「없는 값에 접근」 같은 TypeError 는 가짜 탓일 수 있어 세지 않는다.
// 처리기 안에서 세는 것은 가짜와 상관없는 것뿐이다: ReferenceError(없는 변수 · 선언 전 사용).
// (처리기 안의 SyntaxError 는 JSON.parse 처럼 가짜 값 탓일 수 있어 세지 않는다. 코드 문법 오류는 불러오기에서 잡힌다.)
// 처음 실행(불러오기)에서 나는 오류는 종류를 가리지 않고 센다.
"use strict";
const fs = require("fs"), vm = require("vm");

const html = fs.readFileSync(process.argv[2], "utf8");
const a = html.indexOf("\n<script>\n"), b = html.lastIndexOf("</script>");
if (a < 0 || b < a) { console.log("점검 실패: <script> 를 못 찾았다"); process.exit(1); }
const JS = html.slice(a + "\n<script>\n".length, b);

const bad = new Set();
const COUNT = new Set(["ReferenceError"]);
const note = (where, e) => { if (e && COUNT.has(e.name)) bad.add(`${where}: ${e.name}: ${e.message}`); };

function run(useValue) {
  const H = [], T = [];
  const listen = (ev, fn) => { if (typeof fn === "function" && H.length < 20000) H.push([ev, fn]); };
  const mk = () => new Proxy(function () {}, {
    get(t, k) {
      if (k === "addEventListener") return listen;
      if (k === "then") return undefined;                 // await 해도 멈추지 않게
      if (k === Symbol.toPrimitive) return () => "";
      if (k === Symbol.iterator) return [][Symbol.iterator].bind([]);
      if (k === "length") return 0;
      if (k === "textContent" || k === "innerHTML" || k === "value" || k === "tagName") return "";
      return mk();
    },
    set() { return true }, apply() { return mk() }, construct() { return mk() }, has() { return true },
  });
  const many = () => [mk()];                               // forEach 로 처리기를 다는 코드도 돌게 하나는 준다
  const doc = new Proxy({
    createElement: () => mk(), createElementNS: () => mk(), createTextNode: () => mk(),
    querySelector: () => mk(), querySelectorAll: many, getElementById: () => mk(),
    getElementsByClassName: many, getElementsByTagName: many,
    addEventListener: listen, body: mk(), documentElement: mk(), head: mk(), activeElement: mk(),
    readyState: "complete", visibilityState: "visible", hidden: false,
    fonts: { ready: Promise.resolve(), load: async () => [], check: () => true, addEventListener() {} },
  }, { get(t, k) { return k in t ? t[k] : mk(); } });
  const store = {};
  const g = {
    document: doc, navigator: mk(), location: mk(), history: mk(), screen: mk(),
    localStorage: { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: k => { delete store[k]; }, clear() {} },
    sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    claude: { use: async n => (useValue ? mk() : null) },
    setTimeout: (f) => { if (typeof f === "function") T.push(f); return T.length; }, clearTimeout() {},
    setInterval: (f) => { if (typeof f === "function") T.push(f); return T.length; }, clearInterval() {},
    requestAnimationFrame: (f) => { if (typeof f === "function") T.push(f); return T.length; }, cancelAnimationFrame() {},
    queueMicrotask: f => Promise.resolve().then(f),
    matchMedia: () => ({ matches: false, addEventListener() {}, addListener() {} }),
    getComputedStyle: () => mk(), alert() {}, confirm: () => false, prompt: () => null,
    ResizeObserver: function () { return mk(); }, MutationObserver: function () { return mk(); },
    IntersectionObserver: function () { return mk(); },
    DOMPoint: function () { return mk(); }, Image: function () { return mk(); },
    Blob: function () { return mk(); }, FileReader: function () { return mk(); },
    fetch: async () => mk(), CSS: { escape: s => String(s) },
    TextEncoder, TextDecoder, URL, console: { log() {}, warn() {}, error() {}, info() {} },
    addEventListener: listen, removeEventListener() {}, dispatchEvent() {},
    innerWidth: 1200, innerHeight: 900, devicePixelRatio: 2,
  };
  g.window = g; g.self = g; g.globalThis = g;
  const ctx = vm.createContext(g);
  const flush = () => { for (let n = 0; n < 2000 && T.length; n++) { const f = T.shift(); try { const r = f(0); if (r && r.catch) r.catch(e => note("타이머", e)); } catch (e) { note("타이머", e); } } };

  try { vm.runInContext(JS, ctx, { filename: "page.js" }); }
  catch (e) { bad.add(`불러오기: ${e.name}: ${e.message}`); return; }
  flush();
  // 처리기를 세 바퀴 부른다. 한 바퀴에서 연 칸 · 바꾼 모드가 다음 바퀴의 새 처리기를 만든다.
  const ev = mk();
  for (let round = 1; round <= 3; round++) {
    const seen = new Set();
    for (const [type, fn] of H.slice()) {
      const key = type + "\u0000" + fn.toString();
      if (seen.has(key)) continue;
      seen.add(key);
      try { const r = fn.call(mk(), ev); if (r && r.catch) r.catch(e => note(`${type} 처리기`, e)); }
      catch (e) { note(`${type} 처리기(${round}바퀴): ${fn.toString().slice(0, 60).replace(/\s+/g, " ")}`, e); }
      flush();
    }
  }
}

process.on("unhandledRejection", e => note("비동기", e));
run(false);   // 런타임 기능이 없을 때(null)
run(true);    // 런타임 기능이 있을 때
setImmediate(() => setImmediate(() => {
  if (bad.size) { console.log("점검 실패 — 페이지 스크립트 오류:\n  " + [...bad].slice(0, 12).join("\n  ")); process.exit(1); }
}));
