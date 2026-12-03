// v0.25 题卡打印 / 自选组卷 / 错题次数与再练卷的浏览器检查：本地 vite preview 打开 dist/，不访问外网。
// 用法：npm run build && npm run test:print（本地可用 CHROMIUM_PATH=/usr/bin/google-chrome）
// 覆盖：打印样式只在“点打印”时生效（body[data-print]），普通 Ctrl+P 不受影响；题卡与答案页分开；
// 题量、卷号、答案页与题卡一致；A4 分页；错题本次数标签与筛选；再练卷预览；无 console error / pageerror / 外网请求。
import assert from 'node:assert/strict';
import { preview } from 'vite';
import { chromium } from 'playwright';

const server = await preview({ preview: { host: '127.0.0.1', port: 0, strictPort: false }, logLevel: 'error' });
const BASE = server.resolvedUrls.local[0];
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined, args: ['--no-sandbox'] });
let passed = 0;
const ok = (name) => { passed++; console.log(`✓ ${name}`); };

const wrong = (chapterId, prompt, answer, times, at) => ({ prompt, answer, explain: `${prompt.replace(' = ?', '')} = ${answer}`, chapterId, given: '0', at, mode: 'keypad', keypad: 'int', ...(times ? { times } : {}) });
const save = { version: 4, selectedGrade: 3, unitStats: {}, dailyByGrade: {}, stars: {}, xp: 0, streak: 0, lastPlayDate: '', lastDaily: '', stats: { answered: 0, correct: 0 }, muted: true, skillStats: {}, sprintBest: 0,
  wrong: [wrong('mul1', '34 × 6 = ?', '204', 3, 1790000003000), wrong('mul1', '27 × 3 = ?', '81', 2, 1790000002000), wrong('div1', '42 ÷ 6 = ?', '7', undefined, 1790000001000)] };

async function open(viewport, storage) {
  const context = await browser.newContext({ viewport, serviceWorkers: 'block', locale: 'zh-CN' });
  const external = [], errors = [];
  await context.route('**/*', (route) => {
    const url = route.request().url();
    if (url.startsWith(BASE) && new URL(url).pathname === '/e') return route.fulfill({ status: 204, body: '' });
    if (url.startsWith(BASE) || url.startsWith('data:') || url.startsWith('blob:')) return route.continue();
    external.push(url); return route.abort();
  });
  if (storage) await context.addInitScript((items) => { if (sessionStorage.getItem('init')) return; sessionStorage.setItem('init', '1'); for (const [k, v] of Object.entries(items)) localStorage.setItem(k, v); }, storage);
  const page = await context.newPage();
  page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(`console: ${m.text()}`); });
  page.setDefaultTimeout(15_000);
  return { page, done: async () => { assert.deepEqual(errors, [], '不应有运行时错误'); assert.deepEqual(external, [], '不应请求外网'); await context.close(); } };
}
const pdfPages = async (page) => (await page.pdf({ format: 'A4', preferCSSPageSize: true, printBackground: true })).toString('latin1').match(/\/Type\s*\/Page[^s]/g)?.length ?? 0;
const display = (page, sel) => page.evaluate((s) => { const e = document.querySelector(s); return e ? getComputedStyle(e).display : 'missing'; }, sel);

try {
  // 1. 口算题卡
  {
    const { page, done } = await open({ width: 1280, height: 900 }, { 'kaiqiao.save.v1': JSON.stringify({ ...save, selectedGrade: 4, wrong: [] }) });
    await page.goto(BASE);
    await page.getByRole('button', { name: '题库' }).first().click();
    await page.getByRole('button', { name: '题卡打印' }).click();
    await page.waitForSelector('.sheet-panel .sheet-preview');
    assert.equal(await page.locator('.sheet-preview .sheet-questions .sheet-item').count(), 20);
    assert.equal(await page.locator('.sheet-preview .sheet-answers .sheet-key li').count(), 20);
    const idQ = (await page.locator('.sheet-preview .sheet-questions .sheet-id').innerText()).trim();
    const idA = (await page.locator('.sheet-preview .sheet-answers .sheet-id').innerText()).trim();
    assert.equal(idQ, idA); assert.match(idQ, /^卷号 [A-Z2-9]{4}$/);
    const stems = await page.locator('.sheet-preview .sheet-questions .sheet-q').allInnerTexts();
    assert.ok(stems.every((t) => /=\s*(（.*）)?$/.test(t.trim().replace(/\n/g, ' '))), '题卡上每道题都应停在“=”，不印答案');
    ok('口算题卡：20 道题、答案页 20 条、卷号一致、题卡不含答案');

    await page.emulateMedia({ media: 'print' });
    assert.equal(await display(page, '.print-root'), 'none', '没点打印时，Ctrl+P 不应换成题卡');
    assert.notEqual(await display(page, '#root'), 'none');
    await page.evaluate(() => { document.body.dataset.print = 'sheet'; });
    assert.equal(await display(page, '.print-root'), 'block');
    assert.equal(await display(page, '#root'), 'none');
    assert.equal(await display(page, '.print-root .sheet-answers'), 'none');
    assert.equal(await pdfPages(page), 1, '20 道题卡只占一页');
    await page.evaluate(() => { document.body.dataset.print = 'answers'; });
    assert.equal(await display(page, '.print-root .sheet-questions'), 'none');
    assert.equal(await pdfPages(page), 1, '答案页只占一页');
    await page.evaluate(() => { document.body.dataset.print = 'both'; });
    assert.equal(await pdfPages(page), 2, '题卡 + 答案页共两页');
    await page.evaluate(() => { delete document.body.dataset.print; });
    ok('打印样式：只在 data-print 时生效；题卡 1 页、答案页 1 页、合并 2 页（A4）');

    await page.emulateMedia({ media: 'screen' });
    await page.getByRole('button', { name: '50 道', exact: true }).click();
    await page.getByRole('button', { name: '3 题', exact: true }).click();
    assert.equal(await page.locator('.sheet-preview .sheet-questions .sheet-item').count(), 50);
    await page.getByRole('button', { name: '换一份' }).click();
    assert.equal(await page.locator('.sheet-preview .sheet-questions .sheet-item').count(), 50);
    ok('换题量、列数、换一份');
    await done();
  }
  // 2. 自选组卷
  {
    const { page, done } = await open({ width: 390, height: 844 }, { 'kaiqiao.save.v1': JSON.stringify(save) });
    await page.goto(BASE);
    await page.getByRole('button', { name: '题库' }).first().click();
    await page.getByRole('button', { name: '自选组卷' }).click();
    await page.waitForSelector('.compose-panel');
    await page.getByRole('button', { name: '乘一位数' }).click();
    await page.getByRole('button', { name: '15 道', exact: true }).click();
    await page.getByRole('button', { name: /先从错题本里抽（本年级 3 道）/ }).click();
    await page.getByRole('button', { name: '打印成卷' }).click();
    await page.waitForSelector('.sheet-panel .sheet-preview');
    assert.equal(await page.locator('.sheet-preview .sheet-questions .sheet-item').count(), 15);
    const text = await page.locator('.sheet-preview .sheet-questions').innerText();
    assert.ok(text.includes('再做一遍') && text.includes('同考点新题'));
    assert.ok(text.indexOf('34 × 6') < text.indexOf('27 × 3'), '错得多的在前');
    assert.ok(!text.includes('42 ÷ 6'), '没选“除一位数”，它的错题不应出现');
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), true, '手机上不应横向溢出');
    ok('自选组卷：知识点、题量、错题优先、分组标题、手机不溢出');
    await page.getByRole('button', { name: /开始练习/ }).click();
    await page.waitForFunction(() => document.body.innerText.includes('自选组卷') && document.body.innerText.includes('1 / 15'), null, { timeout: 15000 });
    ok('自选组卷：开始练习进入 15 道题');
    await done();
  }
  // 3. 错题本：次数、筛选、再练卷
  {
    const { page, done } = await open({ width: 1280, height: 900 }, { 'kaiqiao.save.v1': JSON.stringify(save) });
    await page.goto(BASE);
    await page.getByRole('button', { name: '错题本' }).first().click();
    await page.waitForSelector('.wrong-filters');
    const tags = await page.locator('.wrong-times').allInnerTexts();
    assert.equal(tags.length, 3);
    assert.equal(await page.locator('.wrong-card').count(), 3);
    assert.ok((await page.locator('.wrong-times').allInnerTexts()).includes('错过 3 次'));
    await page.getByRole('button', { name: /错过 2 次以上/ }).click();
    assert.equal(await page.locator('.wrong-card').count(), 2);
    await page.getByRole('button', { name: /只错过 1 次/ }).click();
    assert.equal(await page.locator('.wrong-card').count(), 1);
    await page.getByRole('button', { name: /全部/ }).first().click();
    await page.getByRole('button', { name: '错得多的在前' }).click();
    assert.match(await page.locator('.wrong-card').first().innerText(), /34 × 6/);
    ok('错题本：次数标签、按次数筛选、错得多的在前');
    await page.getByRole('button', { name: /打印再练卷/ }).click();
    await page.waitForSelector('.retry-panel .sheet-preview');
    assert.equal(await page.locator('.retry-panel .sheet-questions .sheet-item').count(), 10);
    assert.match(await page.locator('.retry-panel .sheet-questions .sheet-section').first().innerText(), /再做一遍/);
    ok('错题再练卷：10 道，先原题再新题');
    await done();
  }
  console.log(`题卡打印检查通过：${passed} 项`);
} finally {
  await browser.close();
  await server.close();
}
