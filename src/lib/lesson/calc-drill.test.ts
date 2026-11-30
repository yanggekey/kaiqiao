/** 计算专练生成器：答案由独立重算核对、年级出题范围、做题流程。 */
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { mulberry32 } from "../math/rng.ts";
import {
  CALC_KINDS_BY_GRADE, checkCalcAnswer, calcFlowAnswer, calcFlowAvgSeconds,
  calcFlowNext, calcFlowStart, generateCalcDrill, type CalcQuestion,
} from "./calc-drill.ts";

function gcd(a: number, b: number): number {
  return b ? gcd(b, a % b) : a;
}

type Rat = { n: number; d: number };

function parseNum(s: string): Rat {
  const frac = /^(\d+)\/(\d+)$/.exec(s);
  if (frac) return { n: Number(frac[1]), d: Number(frac[2]) };
  const dec = /^(\d+)(?:\.(\d+))?$/.exec(s);
  assert.ok(dec, `读不懂数字 ${s}`);
  const fracPart = dec[2] ?? "";
  return { n: Number(dec[1]) * 10 ** fracPart.length + (fracPart ? Number(fracPart) : 0), d: 10 ** fracPart.length };
}

function ratOp(a: Rat, op: string, b: Rat): Rat {
  if (op === "+") return { n: a.n * b.d + b.n * a.d, d: a.d * b.d };
  if (op === "−") return { n: a.n * b.d - b.n * a.d, d: a.d * b.d };
  if (op === "×") return { n: a.n * b.n, d: a.d * b.d };
  return { n: a.n * b.d, d: a.d * b.n }; // ÷
}

function fmtRat(r: Rat, asFraction: boolean): string {
  const g = gcd(Math.abs(r.n), r.d);
  const n = r.n / g, d = r.d / g;
  if (d === 1) return String(n);
  if (asFraction) return `${n}/${d}`;
  // 小数题：分母只含 2、5 因子时可写成有限小数。
  for (const k of [1, 2, 3]) {
    const scale = 10 ** k;
    if (scale % d === 0) {
      const text = ((n * scale) / d / scale).toFixed(k);
      return text.replace(/0+$/, "").replace(/\.$/, "");
    }
  }
  return `${n}/${d}`;
}

/** 独立重算：从题面解析运算式再算一遍，不依赖生成器的答案。 */
function evalPrompt(prompt: string): string {
  const m = /^(\S+) ([+−×÷]) (\S+) = \?/.exec(prompt);
  assert.ok(m, `题面解析失败：${prompt}`);
  const asFraction = (m[1] as string).includes("/") || (m[3] as string).includes("/");
  return fmtRat(ratOp(parseNum(m[1] as string), m[2] as string, parseNum(m[3] as string)), asFraction);
}

function operands(prompt: string): { a: number; op: string; b: number } {
  const m = /^(\d+(?:\.\d+)?) ([+−×÷]) (\d+(?:\.\d+)?) = \?/.exec(prompt);
  assert.ok(m, `题面解析失败：${prompt}`);
  return { a: Number(m[1]), op: m[2] as string, b: Number(m[3]) };
}

describe("计算专练生成器", () => {
  it("多随机种子下答案恒对：独立重算与生成答案一致", () => {
    for (let seed = 1; seed <= 20; seed++) {
      for (let grade = 1; grade <= 6; grade++) {
        const qs = generateCalcDrill(grade as 1 | 2 | 3 | 4 | 5 | 6, 10, mulberry32(seed));
        assert.equal(qs.length, 10, `seed ${seed} 年级 ${grade} 应出 10 道`);
        assert.equal(new Set(qs.map((q) => q.id)).size, 10, "题号不重复");
        for (const q of qs) {
          assert.equal(evalPrompt(q.prompt), q.answer, `seed ${seed} 年级 ${grade}：${q.prompt} 应得 ${q.answer}`);
          assert.ok(checkCalcAnswer(q, q.answer), "自己的答案应判对");
        }
      }
    }
  });
  it("每轮覆盖本年级全部题型", () => {
    for (let grade = 1; grade <= 6; grade++) {
      const qs = generateCalcDrill(grade as 1 | 2 | 3 | 4 | 5 | 6, 10, mulberry32(7));
      const used = new Set(qs.map((q) => q.kind));
      for (const kind of CALC_KINDS_BY_GRADE[grade as 1 | 2 | 3 | 4 | 5 | 6]) {
        assert.ok(used.has(kind), `年级 ${grade} 的 ${kind} 应出现`);
      }
    }
  });
  it("一年级：20 以内加减，结果不超 20、不为负", () => {
    for (const q of generateCalcDrill(1, 10, mulberry32(3))) {
      const { a, op, b } = operands(q.prompt);
      assert.ok(a <= 20 && b <= 20, q.prompt);
      if (op === "+") assert.ok(Number(q.answer) <= 20, q.prompt);
      else assert.ok(Number(q.answer) >= 0, q.prompt);
    }
  });
  it("二年级：表内乘除的乘数 2–9，除法整除、商 2–9", () => {
    for (const q of generateCalcDrill(2, 10, mulberry32(5))) {
      if (q.kind === "mulTable") {
        const { a, b } = operands(q.prompt);
        assert.ok(a >= 2 && a <= 9 && b >= 2 && b <= 9, q.prompt);
      }
      if (q.kind === "divTable") {
        const { a, b } = operands(q.prompt);
        assert.ok(a % b === 0 && Number(q.answer) >= 2 && Number(q.answer) <= 9, q.prompt);
      }
    }
  });
  it("三年级：有一位数乘两位数；四年级：三位数除以一位数的被除数是三位数", () => {
    const g3 = generateCalcDrill(3, 10, mulberry32(11));
    assert.ok(g3.some((q) => q.kind === "mul1x2"));
    for (const q of g3.filter((x) => x.kind === "mul1x2")) {
      const { a, b } = operands(q.prompt);
      assert.ok(a >= 2 && a <= 9 && b >= 11 && b <= 99, q.prompt);
    }
    for (const q of generateCalcDrill(4, 10, mulberry32(13))) {
      if (q.kind === "div3") {
        const { a, b } = operands(q.prompt);
        assert.ok(a >= 100 && a <= 999 && b >= 2 && b <= 9 && a % b === 0, q.prompt);
      }
    }
  });
  it("五年级：两位数乘两位数；六年级：同分母分数答案是最简真分数", () => {
    for (const q of generateCalcDrill(5, 10, mulberry32(17))) {
      if (q.kind === "mul2x2") {
        const { a, b } = operands(q.prompt);
        assert.ok(a >= 11 && a <= 99 && b >= 11 && b <= 99, q.prompt);
      }
    }
    for (const q of generateCalcDrill(6, 10, mulberry32(19))) {
      if (q.kind === "fracAdd") {
        const m = /^(\d+)\/(\d+)$/.exec(q.answer);
        assert.ok(m, q.answer);
        const n = Number(m[1]), d = Number(m[2]);
        assert.ok(n < d && gcd(n, d) === 1, `${q.prompt} 答案 ${q.answer} 应是最简真分数`);
      }
    }
  });
  it("核对答案：3.50 与 3.5 同值、全角数字认、错答案与空输入判错", () => {
    const q: CalcQuestion = { id: "t", prompt: "3.5 + 2.4 = ?", answer: "5.9", kind: "decAdd1" };
    assert.ok(checkCalcAnswer(q, "5.9"));
    assert.ok(checkCalcAnswer(q, "5.90"));
    assert.ok(checkCalcAnswer(q, "５.９"));
    assert.ok(!checkCalcAnswer(q, "5.8"));
    assert.ok(!checkCalcAnswer(q, ""));
    assert.ok(!checkCalcAnswer(q, "  "));
    const f: CalcQuestion = { id: "f", prompt: "1/5 + 2/5 = ?（写成最简分数）", answer: "3/5", kind: "fracAdd" };
    assert.ok(checkCalcAnswer(f, "3/5"));
    assert.ok(!checkCalcAnswer(f, "6/10"));
  });
});

describe("计算专练做题流程", () => {
  it("交卷记对错与用时，重复提交忽略，下一题推进，最后一题进结算", () => {
    let s = calcFlowStart();
    assert.deepEqual(s, { index: 0, correct: 0, timesMs: [], result: null, done: false });
    s = calcFlowAnswer(s, true, 3200);
    assert.equal(s.correct, 1);
    assert.deepEqual(s.timesMs, [3200]);
    assert.equal(s.result, true);
    // 未点下一题就重复交卷：不重复记。
    s = calcFlowAnswer(s, false, 9999);
    assert.equal(s.correct, 1);
    assert.deepEqual(s.timesMs, [3200]);
    s = calcFlowNext(s, 10);
    assert.equal(s.index, 1);
    assert.equal(s.result, null);
    // 未交卷就点下一题：不动。
    assert.deepEqual(calcFlowNext(s, 10), s);
    s = calcFlowAnswer(s, false, 5000);
    assert.equal(s.correct, 1);
    s = calcFlowNext(s, 2);
    assert.equal(s.done, true);
    assert.equal(calcFlowAvgSeconds(s), 4.1);
    assert.equal(calcFlowAvgSeconds(calcFlowStart()), null);
  });
});
