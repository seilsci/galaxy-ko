// 속도·첫 화면 시험(2026-12-16): 느린 통신(JSON 0.9초 지연)·폰 화면에서 ① 화면 밀림(CLS) ② 새 기기/저장된 기기/지문 불일치일 때 과거 기록 요청 순서.
// 언제: docs/index.html 의 머리말 스크립트(window.__GK)·loadAll·oldHist·글꼴·CSS 자리(min-height)를 고친 뒤, 또는 PageSpeed 점수 점검.
// 사용: node tools/perf_test.js            (다른 폴더: node tools/perf_test.js /tmp/mock/docs)
// 결과: ✓/✗ 줄, 끝 줄 "속도 시험 OK". 기준: CLS < 0.05, 새 기기는 data·hist_live·hist_old 가 거의 동시에(지문 틀리면 ?v= 로 한 번 더), 저장된 기기는 hist_old 요청 0번.
const http = require("http"), fs = require("fs"), path = require("path");
const { chromium } = require("playwright");
const DIR = path.resolve(process.argv[2] || path.join(__dirname, "..", "docs"));
const TYPES = { ".html": "text/html; charset=utf-8", ".json": "application/json", ".txt": "text/plain" };
const server = http.createServer((req, res) => {
  const p = path.join(DIR, decodeURIComponent(req.url.split("?")[0]).replace(/^\/+/, "") || "index.html");
  if (!p.startsWith(DIR) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { "content-type": TYPES[path.extname(p)] || "application/octet-stream" });
  fs.createReadStream(p).pipe(res);
});
(async () => {
  await new Promise(r => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}/`;
  const browser = await chromium.launch();
  let fail = 0;
  const check = (ok, msg) => { console.log((ok ? "✓ " : "✗ ") + msg); if (!ok) fail++; };
  // mode: fresh(새 기기) / stale(받은 과거 기록이 지문과 다름) / cached(두 번째 방문)
  const run = async (mode, ctx) => {
    const page = await ctx.newPage();
    const errs = [], log = [], t0 = Date.now();
    page.on("pageerror", e => errs.push(e.message));
    await page.addInitScript(() => { window.__cls = 0; new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__cls += e.value; }).observe({ type: "layout-shift", buffered: true }); });
    await page.route(u => !u.href.startsWith(base), r => r.abort());
    await page.route(base + "**", async r => {
      const m = r.request().url().match(/\/(hist_old\.json(\?v=\w+)?|hist_live\.json|data\.json)/);
      if (!m) return r.continue();
      log.push(m[1].replace(/\?v=\w+/, "?v") + "@" + (Date.now() - t0));
      await new Promise(z => setTimeout(z, 900));
      if (mode === "stale" && m[1] === "hist_old.json") { const resp = await r.fetch(); return r.fulfill({ response: resp, body: (await resp.text()) + " " }); }
      r.continue();
    });
    await page.goto(base);
    await page.waitForTimeout(3500);
    const out = { log, errs, cls: await page.evaluate(() => window.__cls), btn: await page.locator("button.trend").count() };
    await page.close();
    return out;
  };
  try {
    const mk = () => browser.newContext({ viewport: { width: 412, height: 823 }, isMobile: true, hasTouch: true });
    let ctx = await mk();
    const a = await run("fresh", ctx);
    check(a.cls < 0.05, `새 기기 CLS ${a.cls.toFixed(3)} (< 0.05)`);
    check(a.btn > 0 && a.errs.length === 0, `새 기기 그래프 버튼 ${a.btn}개, 화면 오류 ${a.errs.length}개 [${a.log.join(" ")}]`);
    check(a.log.filter(x => x.startsWith("hist_old.json@")).length === 1 && !a.log.some(x => x.startsWith("hist_old.json?v")), "새 기기: 과거 기록 1번만(동시 요청, 재요청 없음)");
    const b = await run("cached", ctx);   // 같은 브라우저 → 저장된 기기
    check(!b.log.some(x => x.startsWith("hist_old")), `저장된 기기: 과거 기록 요청 0번 [${b.log.join(" ")}]`);
    check(b.btn > 0 && b.errs.length === 0, `저장된 기기 그래프 버튼 ${b.btn}개, 화면 오류 ${b.errs.length}개`);
    await ctx.close();
    ctx = await mk();
    const c = await run("stale", ctx);
    check(c.log.some(x => x.startsWith("hist_old.json?v")) && c.btn > 0 && c.errs.length === 0, `지문 불일치: ?v= 로 다시 받음, 그래프 버튼 ${c.btn}개 [${c.log.join(" ")}]`);
    await ctx.close();
  } finally { await browser.close(); server.close(); }
  console.log(fail ? `\n속도 시험 실패 ${fail}건` : "\n속도 시험 OK");
  process.exit(fail ? 1 : 0);
})();
