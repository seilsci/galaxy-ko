// 화면 시험(2026-12-16): docs/index.html을 작은 http 서버로 열어 화면 오류 0·카드·탭·그래프 창·편집 모드(?w=7)를 확인한다.
// 언제: docs/index.html을 고친 뒤 push 전에(tools/stamp_version.py 전후 아무 때나). 바깥 주소(글꼴·통계·GitHub API)는 막고 시험함.
// 사용: node tools/screen_test.js            → 저장소 docs/ 로 시험
//       node tools/screen_test.js /tmp/mock/docs  → 다른 폴더(예: tools/mock_crawl.py --keep 결과)로 시험
// 결과: 단계마다 ✓/✗, 그림 /tmp/gk_list.png·/tmp/gk_trend.png·/tmp/gk_edit.png, 끝 줄 "화면 시험 OK"(실패면 종료 코드 1).
const http = require("http");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const DIR = path.resolve(process.argv[2] || path.join(__dirname, "..", "docs"));
if (!fs.existsSync(path.join(DIR, "index.html"))) { console.log(`✗ ${DIR}에 index.html 없음(mock_crawl.py --keep 결과면 최신 도구로 다시 만들기)`); process.exit(1); }
const TYPES = { ".html": "text/html; charset=utf-8", ".json": "application/json", ".txt": "text/plain", ".png": "image/png", ".svg": "image/svg+xml" };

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
    for (const [label, url] of [["일반", base], ["편집 모드", base + "?w=7"]]) {
      const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
      const errs = [];
      page.on("pageerror", e => errs.push(e.message));
      await page.route(u => !u.href.startsWith(base), r => r.abort());   // 바깥 주소는 막음
      await page.goto(url);
      await page.waitForSelector("#list article.event", { timeout: 15000 }).catch(() => {});
      const n = await page.locator("#list article.event").count();
      check(n > 0, `[${label}] 진행 중 카드 ${n}개`);
      if (label === "일반") await page.screenshot({ path: "/tmp/gk_list.png" });
      await page.click('[data-tab="finished"]');
      const nf = await page.locator("#list article.event").count();
      check(nf > 0, `[${label}] 지난 대회 탭 카드 ${nf}개`);
      await page.click('[data-tab="active"]');
      const btn = page.locator("button.trend").first();
      if (await btn.count()) {
        await btn.click();
        await page.waitForSelector("#tm:not([hidden])", { timeout: 10000 }).catch(() => {});
        check(await page.locator("#tm").isVisible(), `[${label}] 그래프 창 열림`);
        if (label === "편집 모드") {
          check(await page.locator("#ed").isVisible(), `[${label}] 편집 패널 보임`);
          await page.screenshot({ path: "/tmp/gk_edit.png" });
        } else {
          check(!(await page.locator("#ed").isVisible()), `[${label}] 편집 패널 숨김`);
          await page.screenshot({ path: "/tmp/gk_trend.png" });
        }
        await page.click("#tm-close");
      } else {
        check(false, `[${label}] 그래프 버튼 없음(기록 2개 이상인 카드가 없음?)`);
      }
      check(!(await page.locator("#scrErr").count()), `[${label}] 화면 오류 상자 없음`);
      check(errs.length === 0, `[${label}] 화면 오류 ${errs.length}개${errs.length ? ": " + errs.join(" / ") : ""}`);
      await page.close();
    }
  } finally {
    await browser.close();
    server.close();
  }
  console.log(fail ? `\n화면 시험 실패 ${fail}건` : "\n화면 시험 OK (그림: /tmp/gk_list.png, /tmp/gk_trend.png, /tmp/gk_edit.png)");
  process.exit(fail ? 1 : 0);
})();
