import type { Grade } from "../math/types.ts";
import type { Rng } from "../math/rng.ts";

/**
 * 计算专练：每轮 10 道程序生成的口算/笔算/速算题。
 * 题目由程序生成、答案由构造时算出（不写静态题库）；
 * 检查只用规范化后的文本比对加数值相等，不依赖 practice.ts
 * （避免把随堂练习的大模块拉进主包）。
 */
export type CalcKind =
  | "add20" | "sub20" | "mulTable" | "divTable" | "add100" | "sub100" | "mul1x2"
  | "add1000" | "sub1000" | "mul2x1" | "div3" | "decAdd1"
  | "add10000" | "sub10000" | "mul2x2" | "divBig" | "decMul1"
  | "decAdd2" | "fracAdd";

export interface CalcQuestion {
  id: string;
  prompt: string;
  answer: string;
  kind: CalcKind;
}

export const CALC_KIND_LABEL: Record<CalcKind, string> = {
  add20: "20以内加法", sub20: "20以内减法", mulTable: "表内乘法", divTable: "表内除法",
  add100: "100以内加法", sub100: "100以内减法", mul1x2: "一位数乘两位数",
  add1000: "三位数加法", sub1000: "三位数减法", mul2x1: "两位数乘一位数",
  div3: "三位数除以一位数", decAdd1: "一位小数加减",
  add10000: "四位数加法", sub10000: "四位数减法", mul2x2: "两位数乘两位数",
  divBig: "多位数除以一位数", decMul1: "一位小数乘法",
  decAdd2: "两位小数加减", fracAdd: "同分母分数加减",
};

/** 各年级的出题范围（按教材进度类推）：一年级 20 以内加减、二年级表内乘除、
 *  三年级百以内加减与表内乘除，其余年级逐步加深。 */
export const CALC_KINDS_BY_GRADE: Record<Grade, CalcKind[]> = {
  1: ["add20", "sub20"],
  2: ["mulTable", "divTable", "add100", "sub100"],
  3: ["add100", "sub100", "mulTable", "divTable", "mul1x2"],
  4: ["add1000", "sub1000", "mul2x1", "div3", "decAdd1"],
  5: ["add10000", "sub10000", "mul2x2", "divBig", "decMul1"],
  6: ["decAdd2", "decMul1", "fracAdd", "add10000", "divBig"],
};

function gcd(a: number, b: number): number {
  return b ? gcd(b, a % b) : a;
}

/** 十分位整数转小数文本，末尾 0 去掉（如 59 → "5.9"，50 → "5"）。 */
function fmtTenths(tenths: number): string {
  if (tenths % 10 === 0) return String(tenths / 10);
  const sign = tenths < 0 ? "-" : "";
  const abs = Math.abs(tenths);
  return `${sign}${Math.floor(abs / 10)}.${abs % 10}`;
}

/** 百分位整数转小数文本，末尾 0 去掉（如 305 → "3.05"，350 → "3.5"）。 */
function fmtHundredths(h: number): string {
  if (h % 100 === 0) return String(h / 100);
  if (h % 10 === 0) return fmtTenths(h / 10);
  const sign = h < 0 ? "-" : "";
  const abs = Math.abs(h);
  return `${sign}${Math.floor(abs / 100)}.${String(abs % 100).padStart(2, "0")}`;
}

function makeOne(kind: CalcKind, rng: Rng): { prompt: string; answer: string } {
  switch (kind) {
    case "add20": {
      const a = rng.int(1, 19), b = rng.int(1, 20 - a);
      return { prompt: `${a} + ${b} = ?`, answer: String(a + b) };
    }
    case "sub20": {
      const a = rng.int(2, 20), b = rng.int(1, a);
      return { prompt: `${a} − ${b} = ?`, answer: String(a - b) };
    }
    case "mulTable": {
      const a = rng.int(2, 9), b = rng.int(2, 9);
      return { prompt: `${a} × ${b} = ?`, answer: String(a * b) };
    }
    case "divTable": {
      const d = rng.int(2, 9), q = rng.int(2, 9);
      return { prompt: `${d * q} ÷ ${d} = ?`, answer: String(q) };
    }
    case "add100": {
      const a = rng.int(11, 89), b = rng.int(11, 100 - a);
      return { prompt: `${a} + ${b} = ?`, answer: String(a + b) };
    }
    case "sub100": {
      const a = rng.int(21, 100), b = rng.int(11, a - 1);
      return { prompt: `${a} − ${b} = ?`, answer: String(a - b) };
    }
    case "mul1x2": {
      const a = rng.int(2, 9), b = rng.int(11, 99);
      return { prompt: `${a} × ${b} = ?`, answer: String(a * b) };
    }
    case "add1000": {
      const a = rng.int(101, 999), b = rng.int(101, 999);
      return { prompt: `${a} + ${b} = ?`, answer: String(a + b) };
    }
    case "sub1000": {
      const a = rng.int(101, 999), b = rng.int(101, a);
      return { prompt: `${a} − ${b} = ?`, answer: String(a - b) };
    }
    case "mul2x1": {
      const a = rng.int(11, 99), b = rng.int(2, 9);
      return { prompt: `${a} × ${b} = ?`, answer: String(a * b) };
    }
    case "div3": {
      const d = rng.int(2, 9);
      const q = Math.max(rng.int(12, 99), Math.ceil(100 / d));
      return { prompt: `${d * q} ÷ ${d} = ?`, answer: String(q) };
    }
    case "decAdd1": {
      const a = rng.int(1, 99), b = rng.int(1, 99);
      return { prompt: `${fmtTenths(a)} + ${fmtTenths(b)} = ?`, answer: fmtTenths(a + b) };
    }
    case "add10000": {
      const a = rng.int(1001, 9999), b = rng.int(1001, 9999);
      return { prompt: `${a} + ${b} = ?`, answer: String(a + b) };
    }
    case "sub10000": {
      const a = rng.int(1001, 9999), b = rng.int(1001, a);
      return { prompt: `${a} − ${b} = ?`, answer: String(a - b) };
    }
    case "mul2x2": {
      const a = rng.int(11, 99), b = rng.int(11, 99);
      return { prompt: `${a} × ${b} = ?`, answer: String(a * b) };
    }
    case "divBig": {
      const d = rng.int(2, 9), q = rng.int(101, 999);
      return { prompt: `${d * q} ÷ ${d} = ?`, answer: String(q) };
    }
    case "decMul1": {
      const a = rng.int(11, 99), b = rng.int(2, 9);
      return { prompt: `${fmtTenths(a)} × ${b} = ?`, answer: fmtTenths(a * b) };
    }
    case "decAdd2": {
      const a = rng.int(1, 999), b = rng.int(1, 999);
      return { prompt: `${fmtHundredths(a)} + ${fmtHundredths(b)} = ?`, answer: fmtHundredths(a + b) };
    }
    case "fracAdd": {
      // 同分母分数相加，和是最简真分数（分子和小于分母、互质）。
      let d = 5, n1 = 1, n2 = 2;
      for (let tries = 0; tries < 20; tries++) {
        const dd = rng.int(2, 9), a = rng.int(1, dd - 1), b = rng.int(1, dd - 1 - a);
        if (a + b < dd && gcd(a + b, dd) === 1) { d = dd; n1 = a; n2 = b; break; }
      }
      return { prompt: `${n1}/${d} + ${n2}/${d} = ?（写成最简分数）`, answer: `${n1 + n2}/${d}` };
    }
  }
}

/** 按指定题型生成一组计算题（题型轮流出，每种都练到）。
 *  unique 为 true 时同一组里不出完全相同的算式（题卡打印用；先尝试换题，题型太窄时才允许重复）。
 *  不传 unique 时与历史行为完全一致（同一 RNG 序列出同样的题）。 */
export function generateCalcSet(grade: Grade, kinds: readonly CalcKind[], count: number, rng: Rng, tag = "0", unique = false): CalcQuestion[] {
  const pool = kinds.length ? kinds : CALC_KINDS_BY_GRADE[grade];
  const order = rng.shuffle(pool);
  const out: CalcQuestion[] = [];
  const seen = new Set<string>();
  for (let i = 0; i < count; i++) {
    const kind = order[i % order.length] as CalcKind;
    let made = makeOne(kind, rng);
    for (let tries = 0; unique && seen.has(made.prompt) && tries < 40; tries++) made = makeOne(kind, rng);
    seen.add(made.prompt);
    out.push({ id: `calc-g${grade}-${tag}-${i}`, prompt: made.prompt, answer: made.answer, kind });
  }
  return out;
}

/** 生成一轮计算专练（默认 10 道）：本年级的题型轮流出，每种都练到。 */
export function generateCalcDrill(grade: Grade, count = 10, rng: Rng, tag = "0"): CalcQuestion[] {
  return generateCalcSet(grade, CALC_KINDS_BY_GRADE[grade], count, rng, tag);
}

/** 规范化计算题答案：全角转半角、去空格、小数末尾 0 去掉。 */
export function normalizeCalcAnswer(s: string): string {
  return s.replace(/\s+/g, "").replace(/[０-９]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0xfee0)).replace(/。/g, ".").replace(/(\.\d*?)0+$/, "$1").replace(/\.$/, "");
}

/** 核对计算题答案：规范化后相等，或都是数字且数值相等（3.50 与 3.5 同值）。 */
export function checkCalcAnswer(q: CalcQuestion, given: string): boolean {
  const g = normalizeCalcAnswer(given);
  if (!g) return false;
  if (g === normalizeCalcAnswer(q.answer)) return true;
  const gn = Number(g), an = Number(q.answer);
  return Number.isFinite(gn) && Number.isFinite(an) && gn === an;
}

/** 一轮专练的做题流程（纯状态机，组件只负责渲染与计时）。 */
export interface CalcFlow {
  index: number;
  correct: number;
  timesMs: number[];
  result: boolean | null;
  done: boolean;
}

export function calcFlowStart(): CalcFlow {
  return { index: 0, correct: 0, timesMs: [], result: null, done: false };
}

/** 交卷：只记第一次提交（重复提交忽略），记对错与用时。 */
export function calcFlowAnswer(s: CalcFlow, ok: boolean, ms: number): CalcFlow {
  if (s.result !== null || s.done) return s;
  return { ...s, result: ok, correct: s.correct + (ok ? 1 : 0), timesMs: [...s.timesMs, ms] };
}

/** 下一题：最后一题交卷后进入结算。 */
export function calcFlowNext(s: CalcFlow, total: number): CalcFlow {
  if (s.result === null || s.done) return s;
  if (s.index + 1 >= total) return { ...s, done: true };
  return { ...s, index: s.index + 1, result: null };
}

/** 平均每题秒数（保留一位小数）；没做题返回 null。 */
export function calcFlowAvgSeconds(s: CalcFlow): number | null {
  if (s.timesMs.length === 0) return null;
  return Math.round(s.timesMs.reduce((a, b) => a + b, 0) / s.timesMs.length / 100) / 10;
}
