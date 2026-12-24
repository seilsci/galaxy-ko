// 순위컷 화면 시험(지금 자료): 보통 화면·편집 모드(?w=7)가 오류 없이 그려지고 눌리는지, 느린 통신에서 화면이 안 밀리고 과거 기록을 제때 한 번만 받는지
// 언제: docs/index.html을 고친 뒤(push 때 훅이 돌림), PageSpeed 점수 점검(머리말 스크립트 __GK·oldHist·글꼴·main#list 자리), mock_crawl.py --keep 결과를 화면으로 볼 때
// 쓰는 법: [SHOT=/경로/앞이름] node tools/screen_test.js [폴더]   (폴더 = --keep 결과의 docs, 없으면 저장소 docs/. SHOT을 적으면 그림 앞이름-list·trend·edit.png)
// 통과 기준: 마지막 줄 '모두 통과', 종료 코드 0(약 5초). 바깥 주소(글꼴·통계·GitHub)는 막음. 자료를 못 받거나 깨졌을 때와 편집 저장은 page_fail.js(가짜 자료)
const path = require('path'), { openPage, web, eq, stepOf, runAll, nap } = require('./test/page');
const DIR = path.resolve(process.argv.slice(2).find(a => !/^[\d,]+$/.test(a)) || path.join(__dirname, '..', 'docs')), trends = p => p.$$eval('#list button.trend', a => a.length);

// 지금 자료로 화면 하나를 열어 카드·그래프·창을 눌러 보는 묶음
const screen = (name, query) => async log => {
  const W = await web(DIR), P = await openPage({}, { url: W.url, query, width: 390, height: 844, quick: true }), { p } = P, step = stepOf(log, P), cards = () => p.$$eval('#list article.event', a => a.length), shot = k => process.env.SHOT && p.screenshot({ path: process.env.SHOT + '-' + k + '.png' });
  await step(name + ': 진행 중·지난 대회 카드', async () => { if (!await P.idle()) return '안 멎음'; const now = await cards(); if (!query) await shot('list'); await p.click('[data-tab="finished"]'); const past = await cards(); await p.click('[data-tab="active"]'); eq([now > 0, past > 0], [true, true], '[진행 중 ' + now + ', 지난 대회 ' + past + ']'); });
  await step(name + ': 그래프 창이 열리고 편집 칸은 ' + (query ? '보임' : '숨김'), async () => { if (!await trends(p)) return '그래프 단추가 없음(기록 2개 이상인 카드가 없음?)'; await p.click('#list button.trend'); await P.idle(); await shot(query ? 'edit' : 'trend'); eq([await p.isVisible('#tm'), await p.isVisible('#ed')], [true, !!query], '[창, 편집 칸]'); await p.click('#tm-close'); eq(await p.isVisible('#tm'), false, '닫은 뒤'); });
  await step(name + ': 화면 오류 상자 없음', async () => eq(await p.$('#scrErr'), null, '상자'));
  await P.close(); W.close();
};
async function slow(log) {   // 폰, 자료마다 0.9초 늦게. asked = 자료 요청 차례
  const asked = [], late = (f, first) => async (n, u) => { const again = /\?v=/.test(u); asked.push(f + (again ? '?v' : '')); await nap(900); return again ? undefined : first; };
  const site = odd => web(DIR, { 'data.json': late('data'), 'hist_live.json': late('live'), 'hist_old.json': late('old', odd ? '{"v":1,"events":{}} ' : undefined) });
  const visit = async (W, context) => { asked.length = 0; const P = await openPage({}, { url: W.url, context, ctx: { viewport: { width: 412, height: 823 }, isMobile: true, hasTouch: true }, init: () => { window.__cls = 0; new PerformanceObserver(l => l.getEntries().forEach(e => { if (!e.hadRecentInput) window.__cls += e.value; })).observe({ type: 'layout-shift', buffered: true }); } }); await P.idle(); return P; };
  const W = await site(), P = await visit(W), old = () => asked.filter(a => /^old/.test(a));
  await stepOf(log, P)('느린 통신, 새 기기: 화면이 안 밀리고 과거 기록은 다른 자료와 같이 한 번만', async () => { const cls = await P.p.evaluate(() => window.__cls); eq([cls < 0.05, asked.slice().sort(), await trends(P.p) > 0], [true, ['data', 'live', 'old'], true], '[밀림 ' + cls.toFixed(3) + ' < 0.05, 요청, 그래프]'); });
  const Q = await visit(W, P.c); await stepOf(log, Q)('느린 통신, 전에 열었던 기기: 과거 기록은 안 받음', async () => eq([old(), await trends(Q.p) > 0], [[], true], '[과거 기록 요청, 그래프]')); await P.close(); W.close();
  const V = await site(1), R = await visit(V); await stepOf(log, R)('느린 통신, 받은 과거 기록이 지문과 다르면(배포 직후) ?v=로 다시 받음', async () => eq([old(), await trends(R.p) > 0], [['old', 'old?v'], true], '[과거 기록 요청, 그래프]')); await R.close(); V.close();
}
runAll([screen('보통', ''), screen('편집 모드', '?w=7'), slow]);
