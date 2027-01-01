// 자료를 못 받거나 깨졌을 때의 순위컷 화면(2026-12-22 사용자 "빈 값, 두 곳에서 동시에 저장, 중간에 끊김, 외부 사이트가 응답하지 않을 때")
//   목록: 끊김·오류 상태·HTML·잘린 JSON이 와도 지난 자료나 까닭+다시 불러오기 단추가 보이고, 깨진 답이 기기에 남지 않는지
//   예상 마감: 오차 40%를 넘으면 숫자 대신 '표본 부족'만
//   편집 모드(?w=7, 폰): 점·이름 수정과 되돌리기, 저장이 끊기거나 답만 못 받거나 다른 곳과 겹쳐도 수정 이력에 한 번씩만 들어가는지, 빈 값·0·음수를 안 받는지, 맨 아래로 내려도 닫기 단추가 눌리는지
// 언제: docs/index.html의 받기·기기 저장·편집 모드·그래프 창 위쪽을 고친 뒤(push 때 훅이 돌림). 지금 자료로 평소 화면을 보는 것은 screen_test.js
// 쓰는 법: node tools/page_fail.js   (가짜 대회 4개를 임시 폴더에 만들어 작은 http 서버로 엶. 바깥 주소·GitHub에는 아무것도 안 감)
// 통과 기준: 마지막 줄 '모두 통과', 종료 코드 0
const fs = require('fs'), os = require('os'), path = require('path'), crypto = require('crypto'), { openPage, web, wait, eq, stepOf, runAll } = require('./test/page');
const NOW = '2026-12-20T12:00:00+09:00', T = Date.parse(NOW) / 1000, H = 3600, iso = h => new Date((T + h * H) * 1000).toISOString();
const ev = (id, name, total, o) => Object.assign({ id, src: 'discord', name_ko: name, name_en: name, name_zh: null, status: 'active', total, created_at: iso(-90), updated_at: iso(-1), ends_at: T + 50 * H, tiers: [{ pct: 10, rank: total / 10 }, { pct: 100, rank: total }] }, o);
const EVENTS = [ev(1, '진행 컵', 1000), ev(2, '기록 없는 컵', 500, { ends_at: null }), ev(3, '옛 컵', 3000, { status: 'finished', ends_at: T - 300 * H, updated_at: iso(-300) }), ev(4, '어제 끝난 컵', 2000, { ends_at: T - 20 * H, updated_at: iso(-20) })];
const line = (total, h) => [[T + (h - 5) * H, total - 100, [(total - 100) / 10, total - 100], [10, 100]], [T + h * H, total, [total / 10, total]]];
// 자료 폴더 하나. put(파일, 글) = 바꿔 쓰기, live({번호: 기록}) = 진행 중 기록에 더한 것으로 바꾸기
async function site(events, more) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'gk_pf_')), put = (f, t) => fs.writeFileSync(path.join(dir, f), t), old = JSON.stringify({ v: 1, events: { 3: line(3000, -300) } });
  for (const f of ['index.html', 'version.txt']) fs.copyFileSync(path.join(__dirname, '..', 'docs', f), path.join(dir, f));
  put('data.json', JSON.stringify({ latest_update: iso(-1), events: events || EVENTS, merged: [] })); put('hist_old.json', old);
  const live = add => put('hist_live.json', JSON.stringify({ v: 1, old: crypto.createHash('sha1').update(old).digest('hex').slice(0, 10), events: Object.assign({ 1: line(1000, -1), 4: line(2000, -20) }, more, add) })); live();
  const w = await web(dir); w.put = put; w.live = live; w.end = () => { w.close(); fs.rmSync(dir, { recursive: true, force: true }); }; return w;
}
const BAD = { '서버 오류(503)': 503, 끊김: 0, 'HTML 쪽': '<html>오류</html>', '잘린 JSON': '{"events":[{"id":1', '빈 글': '', null: 'null', '목록 없는 답': '{}' };
const names = p => p.$$eval('#list article.event h2', a => a.map(e => e.textContent)), graphs = p => p.$$eval('#list button.trend', a => a.length), cards = (p, n) => wait(p, n => document.querySelectorAll('#list article.event').length === n, n, 9000);
const open = (w, o) => openPage({}, Object.assign({ url: w.url, now: NOW, flow: true, quick: true }, o)).then(P => { P.p.setDefaultTimeout(5000); return P; });
const clear = p => p.evaluate(() => { localStorage.clear(); sessionStorage.clear(); }), box = p => p.$eval('#list', e => e.innerText);
const ACTIVE = ['진행 컵', '기록 없는 컵'], fin = p => p.click('[data-tab="finished"]');

// 첫 목록 화면: 자료를 못 받거나 깨졌을 때까지
async function list(log) {
  const w = await site(), P = await open(w), { p } = P, step = stepOf(log, P), again = () => p.reload();
  await step('목록: 처음 열면 진행 중·지난 대회와 그래프 단추', async () => {
    if (!await cards(p, 2)) return '카드가 안 나옴'; eq(await names(p), ACTIVE, '진행 중(끝난 시각이 지난 것은 뺌)'); if (!await wait(p, () => document.querySelectorAll('#list button.trend').length === 1)) return '그래프 단추 ' + await graphs(p) + '개';
    eq(await p.$$eval('.tabs .count', a => a.map(e => e.textContent)), ['2', '2'], '탭의 수'); await fin(p); eq([await names(p), await graphs(p)], [['어제 끝난 컵', '옛 컵'], 2], '지난 대회');
  });
  await step('지난 대회: 연도·달 단추로 거르고, 다시 열어도 그대로, 또 누르면 모두', async () => {
    const see = async () => [await names(p), await p.$$eval('#ymp button', a => a.filter(e => e.offsetParent).map(e => e.textContent + (e.getAttribute('aria-pressed') === 'true' ? '✓' : '')).join(' '))], hit = t => p.click('#ymp button:text-is("' + t + '")'), all = ['어제 끝난 컵', '옛 컵', '1월 컵', '작년 컵'];
    const past = (id, name, h) => ev(id, name, 900, { status: 'finished', ends_at: T - h * H, updated_at: iso(-h) }); w.put('data.json', JSON.stringify({ latest_update: iso(-1), events: EVENTS.concat(past(5, '1월 컵', 8000), past(6, '작년 컵', 9000)), merged: [] }));
    await again(); await P.idle(); await fin(p); eq(await see(), [all, '2025 2026'], '처음'); await hit(2026); eq(await see(), [all.slice(0, 3), '2025 2026✓ 1 12'], '2026'); await hit(12); eq(await see(), [all.slice(0, 2), '2025 2026✓ 1 12✓'], '2026·12');
    await again(); await P.idle(); await fin(p); eq(await see(), [all.slice(0, 2), '2025 2026✓ 1 12✓'], '다시 연 뒤'); await hit(2026); eq(await see(), [all, '2025 2026'], '또 누름'); w.put('data.json', JSON.stringify({ latest_update: iso(-1), events: EVENTS, merged: [] }));
  });
  for (const k in BAD) await step('목록: 처음 여는 기기에서 ' + k + ' → 까닭과 다시 불러오기 단추, 누르면 열림', async () => {
    await clear(p); w.bad = { 'data.json': BAD[k] }; await again(); if (!await wait(p, () => document.querySelector('#list .empty button'), null, 9000)) return '단추가 없음: ' + (await box(p)).slice(0, 60);
    if (!/원인: ./.test(await box(p))) return '까닭이 없음'; w.bad = {}; await p.click('#list .empty button'); if (!await cards(p, 2)) return '눌러도 안 나옴'; eq(await names(p), ACTIVE, '카드');
  });
  w.end(); await P.close();
}
async function saved(log) {   // 전에 열어 본 기기(지난 자료가 남아 있음)
  const w = await site(), P = await open(w), { p } = P, step = stepOf(log, P), again = () => p.reload();
  for (const k in BAD) await step('목록: 전에 열었던 기기에서 ' + k + ' → 지난 화면 그대로, 다음에 끊겨도 보임', async () => {
    w.bad = {}; await again(); await cards(p, 2); w.bad = { 'data.json': BAD[k] }; await again(); if (!await cards(p, 2)) return '지난 화면이 안 나옴'; await P.idle(); eq(await names(p), ACTIVE, '카드');
    w.bad = { 'data.json': 404 }; await again(); if (!await cards(p, 2)) return '깨진 답이 기기에 남아 다음에 안 보임';
  });
  w.end(); await P.close();
}
const hist = f => async log => {   // 기록 파일(f)만 못 받음
  const w = await site(), P = await open(w), { p } = P;
  await stepOf(log, P)('목록: ' + f + '을 못 받아도 목록은 나오고, 돌아오면 그래프', async () => {
    for (const k in BAD) {
      await clear(p); w.bad = { [f]: BAD[k] }; await p.reload(); if (!await cards(p, 2)) return k + ': 목록이 안 나옴'; await P.idle(); eq(await names(p), ACTIVE, k);
      w.bad = {}; await p.reload(); await cards(p, 2); await fin(p); if (!await wait(p, () => document.querySelectorAll('#list button.trend').length === 2, null, 4000)) return k + ' 뒤 돌아와도 지난 대회 그래프 단추 ' + await graphs(p) + '개';
    }
  });
  w.end(); await P.close();
};
async function kept(log) {   // 기기에 남기는 자료
  const w = await site(), P = await open(w), { p } = P, step = stepOf(log, P), again = () => p.reload();
  await step('목록: 기기에 남은 자료가 깨져 있어도 열림', async () => {
    for (const t of ['{깨짐', 'null', '[]', '{}', '{"events":null}', '{"events":[null]}']) {
      await p.evaluate(t => { for (const k of ['gk_data', 'gk_live', 'gk_old']) localStorage.setItem(k, t); localStorage.setItem('gk_old_v', 'x'); sessionStorage.setItem('gk_ym', t); }, t); await again(); if (!await cards(p, 2)) return t + ': 안 나옴 ' + (await box(p)).slice(0, 50);
      await p.evaluate(t => localStorage.setItem('gk_data', t), t); w.bad = { 'data.json': 404 }; await again(); if (!await wait(p, () => document.querySelector('#list .empty button'))) return t + ' + 끊김: 단추가 없음 ' + (await box(p)).slice(0, 50); w.bad = {};
    }
  });
  await step('목록: 보던 것과 같은 자료면 기기에 다시 안 쓰고, 바뀐 것만 씀', async () => {
    w.bad = {}; await clear(p); await again(); await cards(p, 2); await wait(p, () => localStorage.getItem('gk_old_v') && localStorage.getItem('gk_live'));
    const wrote = async () => { await p.evaluate(() => { if (window.__set) return window.__set = []; window.__set = []; const f = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { window.__set.push(k); return f.call(this, k, v); }; }); await p.evaluate(() => { loadAll(); }); await P.idle(); return p.evaluate(() => window.__set.sort()); };
    eq(await wrote(), [], '같은 자료'); w.live({ 9: line(100, -1) }); await again(); await cards(p, 2); await wait(p, () => /"9":/.test(localStorage.getItem('gk_live'))); w.live(); const o = w.n['hist_old.json']; eq([await wrote(), w.n['hist_old.json'] - o], [['gk_live'], 0], '기록만 바뀜[기기에 쓴 것, 과거 기록 요청]');
    w.put('data.json', JSON.stringify({ latest_update: iso(0), events: EVENTS, merged: [] })); eq(await wrote(), ['gk_data'], '목록만 바뀜');
  });
  await step('목록: 기기에 남은 과거 기록이 지금 지문의 것이 아니면 새로 받음, 저장이 꽉 차면 지문도 안 바꿈', async () => {
    await p.evaluate(() => { localStorage.setItem('gk_old', '{"v":1,"events":{}}'); localStorage.setItem('gk_old_v', '0123456789'); }); await again(); await cards(p, 2); await fin(p); if (!await wait(p, () => document.querySelectorAll('#list button.trend').length === 2)) return '옛 과거 기록을 그대로 씀';
    const now = await p.evaluate(() => localStorage.getItem('gk_old_v')); await p.evaluate(() => { localStorage.setItem('gk_old', '{"v":1,"events":{}}'); localStorage.setItem('gk_old_v', '0123456789'); });
    const full = await p.evaluate(v => { const f = Storage.prototype.setItem; Storage.prototype.setItem = function (k, x) { if (k === 'gk_old') throw new Error('꽉 참'); return f.call(this, k, x); }; return oldHist(v).then(t => [t.length > 30, localStorage.getItem('gk_old_v')]); }, now); eq(full, [true, '0123456789'], '저장이 꽉 찬 기기[받은 글, 지문]');
  });
  await step('목록: 이름순·한국 시각·쉼표 글자가 브라우저가 만드는 것과 같음', async () => {
    const names = [...new Set(JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'docs', 'data.json'), 'utf8')).events.map(e => e.name_ko))].slice(0, 160).concat(['가 컵', '각 컵', '가z', '나 컵', '컵 2', '컵 10', '컵 a', 'Zebra', 'apple', 'Apple 2', 'apple 10', 'Citroën', 'Citroen', '', ' ', '12', '3']);
    eq(await p.evaluate(a => { const c = new Intl.Collator('ko', { numeric: true, sensitivity: 'base' }), bad = []; for (const x of a) for (const y of a) if (Math.sign(byName(x, y)) !== Math.sign(c.compare(x, y))) bad.push(x + ' / ' + y); return bad.slice(0, 5); }, names), [], '이름순이 다른 짝');
    eq(await p.evaluate(() => { const o = { timeZone: 'Asia/Seoul', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false }, bad = [], t0 = Date.UTC(2025, 11, 30); for (let i = 0; i < 400; i++) { const t = t0 + i * 86399e3 + i * 61e3, d = new Date(t).toISOString(); for (const [f, m] of [[kstFull, 'long'], [kstShort, 'numeric']]) { const x = new Date(t).toLocaleString('ko-KR', Object.assign({ month: m }, o)); if (f(t) !== x || f(d) !== x) bad.push(x + ' / ' + f(t)); } } for (const n of [0, 7, 999, 1000, 12345, 1234567, 1e9, -1234, 0.5, 1234.56]) { const x = new Intl.NumberFormat('ko-KR').format(n); if (pgNum(n) !== x) bad.push(x + ' / ' + pgNum(n)); } return bad.slice(0, 5).concat(kstShort('없음'), kstShort(undefined), kstLabel(1766200000) === kstShort(1766200000e3)); }), ['Invalid Date', 'Invalid Date', true], '한국 시각·쉼표');
  });
  await step('목록: 5분 뒤 돌아오면 새로 받고, 그래프 창이 열려 있으면 닫은 뒤', async () => {
    w.bad = {}; await clear(p); await again(); await cards(p, 2); await wait(p, () => document.querySelector('#list button.trend')); const back = m => p.clock.setSystemTime(new Date(Date.parse(NOW) + m * 6e4)).then(() => p.evaluate(() => window.dispatchEvent(new Event('focus'))));
    w.put('data.json', JSON.stringify({ latest_update: iso(0), events: EVENTS.concat(ev(9, '새 컵', 100)), merged: [] })); await back(3); await P.idle(); eq((await names(p)).length, 2, '3분 뒤'); await p.click('#list button.trend'); await back(9); await P.idle();
    eq((await names(p)).length, 2, '그래프 창이 열린 동안'); await p.click('#tm-close'); if (!await cards(p, 3)) return '닫아도 새로 안 받음'; w.bad = { 'data.json': 404 }; await back(20); await P.idle(); eq((await names(p)).length, 3, '새로 받다 실패하면 보던 화면');
  });
  w.end(); await P.close();
}
async function woke(log) {   // 껐다 켠 탭: 기기에 오래된 자료가 남아 있고 깨어난 직후 통신이 안 됨(2027-01-01 사용자 사진: 19일 전 자료가 그대로)
  const w = await site(), P = await open(w), { p } = P, step = stepOf(log, P), up = () => p.textContent('#updated'), says = re => wait(p, r => new RegExp(r).test(document.getElementById('updated').textContent), re, 9000);
  const fresh = JSON.stringify({ latest_update: iso(0), events: EVENTS.concat(ev(9, '새 컵', 100)), merged: [] }), stale = JSON.stringify({ latest_update: iso(-400), events: EVENTS, merged: [] });
  for (const how of ['끊김', '답 없이 매달림']) await step('껐다 켠 탭: 통신이 ' + how + ' → 새로 받는 중이라고 알리고, 돌아오면 누르지 않아도 새 자료', async () => {
    w.bad = {}; w.put('data.json', stale); await p.reload(); if (!await cards(p, 2)) return '처음 화면이 안 나옴'; await P.idle(); eq(/^데이터 기준/.test(await up()), true, '평소 글'); w.put('data.json', fresh);
    const stuck = []; if (how === '끊김') w.bad = { 'data.json': 0 }; else await p.route('**/data.json', r => { stuck.push(r); });
    await p.evaluate(() => { pgWait.max = 400; loadedAt = 0; document.dispatchEvent(new Event('visibilitychange')); }); if (!await says('^새로 받는 중')) return '알리지 않음: ' + await up(); eq((await names(p)).length, 2, '그동안은 보던 목록');
    await p.waitForTimeout(3500); w.bad = {}; await p.unroute('**/data.json'); if (!await wait(p, () => document.querySelectorAll('#list article.event').length === 3, null, 12000)) return '통신이 돌아와도 옛 자료: ' + await up(); eq(/^데이터 기준/.test(await up()), true, '받은 뒤 글');
  });
  await step('기기 저장이 꽉 차 새 자료를 못 넣으면 오래된 자료를 남기지 않음', async () => {
    eq(await p.evaluate(() => { localStorage.setItem('gk_data', '옛 자료'); const f = Storage.prototype.setItem; Storage.prototype.setItem = function () { throw new Error('꽉 참'); }; LS.set('gk_data', '새 자료'); Storage.prototype.setItem = f; return localStorage.getItem('gk_data'); }), null, '남은 것');
  });
  w.end(); await P.close();
}
async function fore(log) {   // 예상 마감 줄: 진행 중이면 오차 40%까지 숫자, 넘으면 '표본 부족'만(2026-12-23 사용자 "오차가 40퍼 넘으면 그냥 숫자쓰지말고 표본부족")
  const num = e => '예상 마감 약 12,345명 (±' + e + '%)', few = '⚠ 표본 부족', none = '예상 마감 ' + few, CASES = [['작은 오차', 12, 0, [num(12)]], ['비교 대회 적음', 12, 1, [num(12) + ' ' + few]], ['딱 40', 40, 0, [num(40)]], ['41', 41, 0, [none]], ['아주 큼', 165, 1, [none]], ['예상 없음', 0, 0, []]];
  const fc = (err, few) => ({ total: 12345, err, f: 0.3, few: !!few }), end = o => Object.assign({ status: 'finished', ends_at: T - 300 * H, updated_at: iso(-300) }, o);
  const events = CASES.map(([n, err, few], i) => ev(i + 1, n, 1000, err ? { forecast: fc(err, few) } : {})).concat(ev(8, '끝난 컵 1', 10000, end({ forecast_last: fc(165) })), ev(9, '끝난 컵 2', 10000, end({ forecast: fc(165, 1) })));
  const w = await site(events), P = await open(w), { p } = P, step = stepOf(log, P), seen = () => p.$$eval('#list article.event', a => a.map(e => [e.querySelector('h2').textContent, [...e.querySelectorAll('.fc')].map(x => x.textContent)]).sort());
  await step('켜 둔 화면에서 끝 시각이 지나면 새 자료 없이도 지난 대회로 옮겨짐(기다릴 때·돌아올 때)', async () => {
    if (!await cards(p, CASES.length)) return '목록이 안 나옴';   // 그려지기 전에 세면 0개(2027-01-01 한 번 걸림)
    const n = () => p.evaluate(() => [document.querySelectorAll('#list article.event').length, state.events.filter(live).length]), a = await n(), wait1 = await p.evaluate(async () => { const e = state.events.filter(live)[0], was = e.ends_at, real = window.setTimeout; let ms = 0; e.ends_at = Date.now() / 1000 + 60; window.setTimeout = (f, t) => { ms = t; return real(f, 1e6); }; watchEnds(); window.setTimeout = real; const ok = ms > 5e4 && ms < 62e3; e.ends_at = Date.now() / 1000 - 1; document.dispatchEvent(new Event('visibilitychange')); await new Promise(z => real(z, 100)); window.__back = () => { e.ends_at = was; render(); }; return ok; }), b = await n();
    await p.evaluate(() => __back()); eq([wait1, b[0], b[1], (await n())[0]], [true, a[0] - 1, a[1] - 1, a[0]], '[끝나는 때에 맞춰 기다림, 카드, 진행 중, 되돌린 카드]');
  });
  await step('그래프 색: 구간 10개까지 모두 다름', async () => eq(await p.evaluate(() => [PALETTE.length >= 10, new Set(PALETTE).size === PALETTE.length]), [true, true], '[열 개, 모두 다름]'));
  await step('예상 마감: 표본 부족이 붙어도 표가 옆 카드와 같은 높이에서 시작(폰과 PC)', async () => {
    if (!await cards(p, CASES.length)) return '카드가 안 나옴'; const was = p.viewportSize(), out = [];
    for (const width of [412, 1280]) { await p.setViewportSize({ width, height: 800 }); out.push(await p.evaluate(() => { const A = [...document.querySelectorAll('#list article.event')].filter(e => e.querySelector('.fc') && /종료 예정/.test(e.textContent)), F = A.map(e => e.querySelector('.fc')).find(e => e.querySelector('.fcx')), t = F.childNodes[2], old = t.data; t.data = '590,000명'; const r = [new Set(A.map(e => Math.round(e.querySelector('.ladder').getBoundingClientRect().top - e.getBoundingClientRect().top))).size, /표본 부족/.test(F.innerText)]; t.data = old; return r; })); }
    await p.setViewportSize(was); eq(out, [[1, true], [1, true]], '[표 시작 높이 가짓수, 표본 부족이 보임]');
  });
  await step('예상 마감·종료 시각: 폰(412)에서 끝까지 보이고 여섯 자리도 한 줄', async () => {
    if (!await cards(p, CASES.length)) return '카드가 안 나옴'; const was = p.viewportSize(), out = [];
    for (const width of [412]) { await p.setViewportSize({ width, height: 800 }); out.push(await p.evaluate(() => { const E = [...document.querySelectorAll('#list .fc')], L = E.concat(...document.querySelectorAll('#list .ends')), old = E[0].textContent; E[0].textContent = '예상 마감 약 390,000명 (±13%)'; const cut = L.filter(e => e.scrollWidth > e.clientWidth + 1).length, lines = Math.round(E[0].offsetHeight / parseFloat(getComputedStyle(E[0]).fontSize) / 1.5); E[0].textContent = old; return [L.length > 5, cut, lines === 1].join(); })); }
    await p.setViewportSize(was); eq(out, ['true,0,true'], '[폭 412][줄이 있음, 잘린 줄, 한 줄]');
  });
  await step('예상 마감: 오차가 40%를 넘으면 숫자 없이 표본 부족만, 끝난 대회는 그대로', async () => {
    if (!await cards(p, CASES.length)) return '카드가 안 나옴'; eq(await seen(), CASES.map(c => [c[0], c[3]]).sort(), '진행 중');
    await fin(p); if (!await cards(p, 2)) return '지난 대회가 안 나옴'; eq(await seen(), ['끝난 컵 1', '끝난 컵 2'].map(n => [n, ['마감 전 예상 12,345명 (+23.4%)']]), '끝난 대회');
  });
  w.end(); await P.close();
}

async function edit(log) {
  const w = await site(), P = await open(w, { query: '?w=7', height: 700, ctx: { isMobile: true, hasTouch: true }, store: { gh_token: 'fake' } }), { p } = P, step = stepOf(log, P);
  const gh = { log: [], v: 1, how: '', other: null }, b64 = s => Buffer.from(s).toString('base64'); p.on('dialog', d => d.accept());
  await p.route(u => u.hostname === 'api.github.com', async r => {   // 가짜 GitHub: 판 번호(sha)가 맞아야 저장
    const q = r.request(), save = q.method() === 'PUT', how = gh.how, send = (status, json) => r.fulfill({ status, json, headers: { 'access-control-allow-origin': '*' } });
    if (how === '전부 끊김' || save && how === '저장만 끊김') return r.abort('failed'); if (typeof how === 'number' && (save || how === 401)) return send(how, {});
    if (!save) return send(200, { sha: 's' + gh.v, content: b64(JSON.stringify({ v: 1, log: gh.log })) });
    if (gh.other) { gh.log = gh.log.concat(gh.other); gh.other = null; gh.v++; } const b = JSON.parse(q.postData()); if (b.sha !== 's' + gh.v) return send(409, {});
    gh.log = JSON.parse(Buffer.from(b.content, 'base64').toString()).log; gh.v++; if (how === '답만 못 받음') { gh.how = ''; return r.abort('failed'); } send(200, { content: { sha: 's' + gh.v } });
  });
  const msg = () => p.$eval('#ed', e => (e.querySelector('.ed-msg') || {}).textContent || ''), done = () => wait(p, () => { const m = document.querySelector('.ed-msg'); return m && !/저장 중/.test(m.textContent); }), wipe = () => p.evaluate(() => edSay(''));
  const row = (n, t) => p.locator('.ed-sec').nth(n).locator('.ed-row button', { hasText: t }).first(), form = async v => { await row(1, '수정').click(); await p.locator('.ed-form input[type=number]').first().fill(v); await wipeForm(); }, wipeForm = () => p.locator('.ed-form button', { hasText: '순위 자동' }).click(), go = () => p.locator('.ed-form button.ed-go').click();
  await step('편집: 창 열기', async () => { if (!await cards(p, 2) || !await wait(p, () => document.querySelector('#list button.trend'))) return '목록이 안 나옴'; await p.click('#list button.trend'); if (!await wait(p, () => document.querySelectorAll('.ed-row').length === 2)) return '기록 점이 안 보임'; });
  for (const v of ['', '0', '-5', '0.4']) await step('편집: 참가자 수 "' + v + '"은 안 받음', async () => { await wipe(); await row(1, '수정').click(); await p.locator('.ed-form input[type=number]').first().fill(v); await go(); if (!await done()) return '알림이 없음'; eq([/양수로/.test(await msg()), gh.log.length], [true, 0], '[알림, 이력]'); });
  for (const [how, re] of [['전부 끊김', /⚠/], ['저장만 끊김', /⚠/], [500, /500/], [403, /쓰기 권한/], [401, /토큰이 맞지/]]) await step('편집: 저장이 ' + how + ' → 까닭이 보이고 이력은 그대로, 다시 누르면 한 번', async () => {
    const n = gh.log.length; gh.how = how; await wipe(); await form(String(1100 + n)); await go(); if (!await done()) return '저장 중에서 안 끝남'; const m = await msg(); eq([re.test(m), gh.log.length], [true, n], '[알림 ' + m + ', 이력]'); gh.how = ''; eq(await p.locator('.ed-form input[type=number]').first().inputValue(), String(1100 + n), '실패 뒤 적던 값'); await wipe(); await go(); if (!await done()) return '다시 눌러도 안 끝남';
    eq([gh.log.length, gh.log[gh.log.length - 1].to.total], [n + 1, 1100 + n], '이력');
  });
  await step('편집: 저장은 됐는데 답만 못 받음 → 한 번만 들어감', async () => { const n = gh.log.length; gh.how = '답만 못 받음'; await wipe(); await form('1300'); await go(); if (!await done()) return '안 끝남'; if (/⚠/.test(await msg())) { await wipe(); await go(); await done(); } eq(gh.log.length, n + 1, '이력'); });
  await step('편집: 저장을 빨리 두 번 눌러도 한 번, 되돌리기도', async () => {
    const n = gh.log.length, twice = l => l.evaluate(b => { b.click(); b.click(); }); await wipe(); await form('1350'); await twice(p.locator('.ed-form button.ed-go')); if (!await done()) return '안 끝남'; await P.idle(); eq(gh.log.length, n + 1, '이력');
    await wipe(); await twice(row(2, '되돌리기')); if (!await done()) return '안 끝남'; await P.idle(); eq([gh.log.length, gh.log[n + 1].op], [n + 2, 'revert'], '되돌린 뒤 이력');
  });
  await step('편집: 되돌리기의 답만 못 받음 → 되돌린 채로 있음', async () => { const n = gh.log.length; gh.how = '답만 못 받음'; await wipe(); await row(2, '되돌리기').click(); if (!await done()) return '안 끝남'; if (/⚠/.test(await msg())) { await wipe(); await row(2, '되돌리기').click(); await done(); }
    const of = gh.log[gh.log.length - 1].of; eq([gh.log.length, gh.log.filter(e => e.op === 'revert' && e.of === of).length], [n + 1, 1], '[이력, 그 수정의 되돌리기 수]'); });
  await step('편집: 다른 곳에서 먼저 저장했으면 둘 다 남고 번호가 안 겹침', async () => { const n = gh.log.length; gh.other = [{ n: n + 1, at: 1, op: 'event', id: 3, to: { name_ko: '다른 곳' }, prev: { name_ko: '옛 컵' } }]; await wipe(); await form('1400'); await go(); if (!await done()) return '안 끝남'; if (/⚠/.test(await msg())) return await msg();
    eq([gh.log.length, gh.log.map(e => e.n), gh.log[n].to.name_ko, gh.log[n + 1].to.total], [n + 2, gh.log.map((e, i) => i + 1), '다른 곳', 1400], '이력'); });
  await step('편집: 대회 이름을 고치면 창 제목에 바로 보임', async () => { const n = gh.log.length, box = p.locator('.ed-sec').first(); await wipe(); await box.locator('input[type=text]').first().fill('고친 이름'); await box.locator('button.ed-go').click(); if (!await done()) return '안 끝남'; await P.idle(); eq([gh.log.length, gh.log[n].op, /고친 이름/.test(await p.$eval('#tm-title', e => e.innerText))], [n + 1, 'event', true], '[이력, 종류, 제목]'); });
  await step('편집: 토큰이 없으면 저장하지 않고 알림', async () => { const n = gh.log.length; await p.evaluate(() => localStorage.setItem('gh_token', '')); await wipe(); await form('1500'); await go(); await done(); eq([/토큰 설정/.test(await msg()), gh.log.length], [true, n], '[알림, 이력]'); });
  await step('편집: 폰에서 맨 아래로 내려도 닫기 단추가 화면 안에 있고 눌림', async () => { await p.evaluate(() => { const b = document.querySelector('.tm-box'); b.scrollTop = b.scrollHeight; }); const b = await p.locator('#tm-close').boundingBox(); if (!b || b.y < 0 || b.y + b.height > 700) return '화면 밖 y=' + (b && Math.round(b.y)); await p.tap('#tm-close'); eq(await p.isVisible('#tm'), false, '닫힘'); });
  w.end(); await P.close();
}
runAll([list, saved, hist('hist_live.json'), hist('hist_old.json'), kept, woke, fore, edit]);
