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

async function captureCard(page, root) {
  return page.locator(root).evaluate((card) => {
    const text = (selector) => card.querySelector(selector).textContent.trim();
    const allText = (selector) => [...card.querySelectorAll(selector)].map((el) => el.textContent.trim());
    return {
      questionId: text('.sheet-questions .sheet-id'),
      answerId: text('.sheet-answers .sheet-id'),
      questions: allText('.sheet-questions .sheet-item'),
      answers: allText('.sheet-answers .sheet-key li'),
    };
  });
}

async function checkPrintCopies(page, columns, roomy) {
  const preview = '.sheet-preview';
  const copy = '.print-root';
  const content = await captureCard(page, preview);
  assert.match(content.questionId, /^卷号 [A-Z2-9]{4}$/);
  assert.equal(content.questionId, content.answerId);
  assert.equal(content.questions.length, 20);
  assert.equal(content.answers.length, 20);
  for (const root of [preview, copy]) {
    const grid = page.locator(`${root} .sheet-grid`);
    assert.equal(await grid.evaluate((el, n) => el.classList.contains(`cols-${n}`), columns), true);
    assert.equal(await grid.evaluate((el) => el.classList.contains('roomy')), roomy);
  }
  await page.emulateMedia({ media: 'print' });
  try {
    for (const [label, part] of [['打印题卡', 'sheet'], ['打印答案页', 'answers'], ['题卡 + 答案页', 'both']]) {
      const before = await page.evaluate(() => window.printCalls);
      await page.getByRole('button', { name: label, exact: true }).click();
      assert.equal(await page.evaluate(() => window.printCalls), before + 1, label);
      assert.equal(await page.locator('body').getAttribute('data-print'), part);
      assert.equal(await page.locator(`${copy} .sheet-questions`).isVisible(), part !== 'answers');
      assert.equal(await page.locator(`${copy} .sheet-answers`).isVisible(), part !== 'sheet');
      assert.deepEqual(await captureCard(page, copy), content, `${label}：打印副本与预览一致`);
      await page.evaluate(() => window.dispatchEvent(new Event('afterprint')));
      assert.equal(await page.locator('body').getAttribute('data-print'), null);
    }
  } finally {
    await page.emulateMedia({ media: 'screen' });
  }
  return content;
}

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
  // 改版式时，预览和打印应保留同一份卷；主动换卷时则应生成新卷。
  const layoutFailures = [];
  for (const [width, height] of [[1280, 900], [390, 844]]) {
    const { page, done } = await open({ width, height }, { 'kaiqiao.save.v1': JSON.stringify({ ...save, selectedGrade: 4, wrong: [] }) });
    await page.addInitScript(() => {
      // 可复现两次抽题，并避免随机卷号碰巧重复。
      let seed = 5245154;
      Math.random = () => {
        seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
        return seed / 4294967296;
      };
      window.printCalls = 0;
      window.print = () => { window.printCalls += 1; };
    });
    await page.goto(BASE);
    await page.getByRole('button', { name: '题库' }).first().click();
    await page.getByRole('button', { name: '题卡打印' }).click();
    await page.locator('.print-root').waitFor({ state: 'attached' });

    const original = await checkPrintCopies(page, 2, true);
    await page.getByRole('button', { name: '3 题', exact: true }).click();
    const wider = await checkPrintCopies(page, 3, true);
    await page.getByRole('button', { name: '每题多留一些空白', exact: true }).click();
    const tighter = await checkPrintCopies(page, 3, false);
    for (const [label, before, after] of [['只改列数', original, wider], ['只切换笔算留白', wider, tighter]]) {
      const questionsChanged = before.questions.filter((text, i) => text !== after.questions[i]).length;
      const answersChanged = before.answers.filter((text, i) => text !== after.answers[i]).length;
      const report = `${width}px ${label}：${before.questionId} → ${after.questionId}，变更题目 ${questionsChanged}/20、答案 ${answersChanged}/20，预览与三种打印副本一致`;
      if (before.questionId !== after.questionId || before.answerId !== after.answerId || questionsChanged || answersChanged) {
        layoutFailures.push(report);
        console.error(`✗ ${report}`);
      } else {
        ok(report);
      }
    }

    await page.getByRole('button', { name: '换一份', exact: true }).click();
    const replaced = await checkPrintCopies(page, 3, false);
    assert.notEqual(replaced.questionId, tighter.questionId);
    assert.notDeepEqual(replaced.questions, tighter.questions);
    assert.notDeepEqual(replaced.answers, tighter.answers);
    ok(`${width}px 换一份：${tighter.questionId} → ${replaced.questionId}，题目和答案更新，预览与三种打印副本一致`);
    await done();
  }
  assert.deepEqual(layoutFailures, [], '改版式不应更换题目、答案或卷号');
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
