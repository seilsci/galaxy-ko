// 편집 모드 저장 시험(2026-12-16): ?w=7 로 기록 점 수정 → 되돌리기 → 대회 이름 수정 → 폰에서 닫기 단추 닿는지.
// 언제: docs/index.html 의 편집 모드(// ===== 편집 모드)·그래프 창(.tm-*)·edits.json 규칙을 고친 뒤. 진짜 GitHub·토큰은 안 씀(가짜 API로 막고 시험).
// 사용: node tools/edit_test.js            (다른 폴더: node tools/edit_test.js /tmp/mock/docs)
// 결과: ✓/✗ 줄, 끝 줄 "편집 시험 OK"(실패면 종료 코드 1). 진짜 저장소 저장은 시험 못 함 → 처음 쓸 땐 사용자가 ?w=7 에서 한 번 저장해 보고 edits.json 커밋 확인.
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
  try {
    const ctx = await browser.newContext({ viewport: { width: 430, height: 700 }, deviceScaleFactor: 1, hasTouch: true, isMobile: true });
    await ctx.addInitScript(() => { try { localStorage.setItem("gh_token", "fake"); } catch (e) {} });
    const page = await ctx.newPage();
    const errs = []; page.on("pageerror", e => errs.push(e.message)); page.on("dialog", d => d.accept());
    let file = { v: 1, log: [] }, sha = "s1", puts = 0;
    await page.route(u => !u.href.startsWith(base), async r => {      // GitHub API 는 가짜, 나머지 바깥 주소는 막음
      const q = r.request();
      if (!q.url().startsWith("https://api.github.com/")) return r.abort();
      if (q.method() === "GET") return r.fulfill({ json: { sha, content: Buffer.from(JSON.stringify(file)).toString("base64") } });
      file = JSON.parse(Buffer.from(JSON.parse(q.postData()).content, "base64").toString()); puts++; sha = "s" + (puts + 1);
      r.fulfill({ json: { content: { sha } } });
    });
    await page.goto(base + "?w=7");
    await page.waitForSelector("button.trend", { timeout: 15000 });
    await page.locator("button.trend").first().tap();
    await page.waitForSelector("#ed", { state: "visible", timeout: 10000 });
    check(true, "편집 패널 보임");
    await page.locator(".ed-row button", { hasText: "수정" }).first().tap();
    await page.locator(".ed-form input[type=number]").first().fill("90000");
    await page.locator(".ed-form button", { hasText: "순위 자동" }).tap();
    await page.locator(".ed-form button.ed-go").tap();
    await page.waitForTimeout(800);
    check(puts >= 1 && file.log.length >= 1, `점 수정 저장(PUT ${puts}번, 이력 ${file.log.length}줄)`);
    const n1 = file.log.length;
    await page.locator(".ed-row button", { hasText: "되돌리기" }).first().tap();
    await page.waitForTimeout(800);
    check(file.log.length > n1 && file.log.at(-1).op === "revert", `되돌리기 이력 추가(op=${file.log.at(-1)?.op})`);
    await page.locator(".ed-sec").first().locator("input[type=text]").fill("편집 시험 이름");
    await page.locator(".ed-sec").first().locator("button.ed-go").tap();
    await page.waitForTimeout(600);
    check(file.log.at(-1)?.op === "event" && (await page.locator("#tm-title").innerText()).includes("편집 시험 이름"), "대회 이름 수정이 제목에 바로 보임");
    await page.evaluate(() => { const b = document.querySelector(".tm-box"); b.scrollTop = b.scrollHeight; });   // 맨 아래로 내려도 ✕가 보여야 함(폰에서 짤렸던 일)
    const box = await page.locator("#tm-close").boundingBox();
    check(box && box.y >= 0 && box.y + box.height <= 700, `맨 아래에서도 닫기 단추가 화면 안(y=${box && Math.round(box.y)})`);
    await page.locator("#tm-close").tap();
    check(await page.evaluate(() => document.getElementById("tm").hidden), "닫기 단추로 닫힘");
    check(errs.length === 0, `화면 오류 ${errs.length}개${errs.length ? ": " + errs.join(" / ") : ""}`);
  } finally { await browser.close(); server.close(); }
  console.log(fail ? `\n편집 시험 실패 ${fail}건` : "\n편집 시험 OK");
  process.exit(fail ? 1 : 0);
})();
