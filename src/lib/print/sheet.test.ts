/** 可打印题卡：拆空格、分数排版、答案核对、不重复、选题型、卷号。 */
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { CALC_KINDS_BY_GRADE } from "../lesson/calc-drill.ts";
import { mulberry32 } from "../math/rng.ts";
import type { Grade, Question } from "../math/types.ts";
import { answerText, buildCalcSheet, buildQuestionSheet, choiceLetter, fractionParts, sheetId, splitBlank } from "./sheet.ts";

// 独立重算：用有理数核对“a op b = ?”，不依赖出题器内部。
type Rat = { n: bigint; d: bigint };
function num(s: string): Rat {
  const f = /^(\d+)\/(\d+)$/.exec(s);
  if (f) return { n: BigInt(f[1]!), d: BigInt(f[2]!) };
  const m = /^(\d+)(?:\.(\d+))?$/.exec(s)!;
  assert.ok(m, `读不懂 ${s}`);
  const frac = m[2] ?? "";
  return { n: BigInt(m[1]! + frac), d: 10n ** BigInt(frac.length) };
}
const eq = (a: Rat, b: Rat) => a.n * b.d === b.n * a.d;
function solve(prompt: string): Rat {
  const m = /^(\S+) ([+−×÷]) (\S+) = \?/.exec(prompt)!;
  assert.ok(m, `读不懂题目 ${prompt}`);
  const a = num(m[1]!), b = num(m[3]!);
  if (m[2] === "+") return { n: a.n * b.d + b.n * a.d, d: a.d * b.d };
  if (m[2] === "−") return { n: a.n * b.d - b.n * a.d, d: a.d * b.d };
  if (m[2] === "×") return { n: a.n * b.n, d: a.d * b.d };
  return { n: a.n * b.d, d: a.d * b.n };
}

describe("题卡文字处理", () => {
  it("“= ?” 换成算式加横线，分数题的后缀保留", () => {
    assert.deepEqual(splitBlank("12 + 5 = ?"), { lead: "12 + 5 =", tail: "", blank: true });
    assert.deepEqual(splitBlank("1/5 + 2/5 = ?（写成最简分数）"), { lead: "1/5 + 2/5 =", tail: "（写成最简分数）", blank: true });
    assert.equal(splitBlank("一共有几个？").lead, "一共有几个？");
  });
  it("分数竖排只处理孤立的 a/b，日期和连写不动", () => {
    assert.deepEqual(fractionParts("3/8 + 1/8"), [{ t: "frac", n: "3", d: "8" }, { t: "text", v: " + " }, { t: "frac", n: "1", d: "8" }]);
    assert.deepEqual(fractionParts("2026/12/3"), [{ t: "text", v: "2026/12/3" }]);
    assert.deepEqual(fractionParts("没有分数"), [{ t: "text", v: "没有分数" }]);
  });
  it("选择题答案页写字母，其余直接写答案", () => {
    assert.equal(answerText({ answer: "24", choices: ["12", "24", "36"] }), "B. 24");
    assert.equal(answerText({ answer: "17" }), "17");
    assert.equal(choiceLetter(3), "D");
  });
  it("卷号 4 位且不含容易看混的字符", () => {
    for (let i = 0; i < 50; i++) assert.match(sheetId(mulberry32(i)), /^[A-HJ-NP-Z2-9]{4}$/);
  });
});

describe("口算题卡", () => {
  it("1–6 年级各出 50 道，答案与独立重算一致，题型都在本年级范围内", () => {
    for (const grade of [1, 2, 3, 4, 5, 6] as Grade[]) {
      const sheet = buildCalcSheet({ grade, kinds: CALC_KINDS_BY_GRADE[grade], count: 50, rng: mulberry32(grade * 7) });
      assert.equal(sheet.items.length, 50);
      assert.deepEqual(sheet.items.map((i) => i.no), Array.from({ length: 50 }, (_, i) => i + 1));
      for (const item of sheet.items) {
        const want = solve(item.prompt);
        assert.ok(eq(want, num(item.answer)), `${item.prompt} 答案 ${item.answer} 与重算不符`);
      }
    }
  });
  it("同一张卷不出重复算式（题型够多时）", () => {
    for (let seed = 1; seed <= 20; seed++) {
      const sheet = buildCalcSheet({ grade: 4, kinds: CALC_KINDS_BY_GRADE[4], count: 40, rng: mulberry32(seed) });
      assert.equal(new Set(sheet.items.map((i) => i.prompt)).size, 40, `seed ${seed}`);
    }
  });
  it("只出勾选的题型；勾了不属于本年级的题型会被忽略；全不选等于全用", () => {
    const only = buildCalcSheet({ grade: 2, kinds: ["mulTable"], count: 12, rng: mulberry32(3) });
    assert.ok(only.items.every((i) => i.label === "表内乘法" && i.prompt.includes("×")));
    const ignored = buildCalcSheet({ grade: 1, kinds: ["fracAdd", "add20"], count: 10, rng: mulberry32(3) });
    assert.ok(ignored.items.every((i) => i.label === "20以内加法"));
    const none = buildCalcSheet({ grade: 1, kinds: [], count: 10, rng: mulberry32(3) });
    assert.equal(none.items.length, 10);
  });
  it("题量夹在 1–60，同一个种子出同一张卷", () => {
    assert.equal(buildCalcSheet({ grade: 3, kinds: [], count: 999, rng: mulberry32(1) }).items.length, 60);
    assert.equal(buildCalcSheet({ grade: 3, kinds: [], count: 0, rng: mulberry32(1) }).items.length, 1);
    const a = buildCalcSheet({ grade: 3, kinds: [], count: 20, rng: mulberry32(9) });
    const b = buildCalcSheet({ grade: 3, kinds: [], count: 20, rng: mulberry32(9) });
    assert.deepEqual(a, b);
  });
});

describe("试卷排版", () => {
  const qs: Question[] = [
    { id: "a", chapterId: "warmup", prompt: "7 × 8 = ?", explain: "七八五十六", answer: "56", mode: "keypad", keypad: "int" },
    { id: "b", chapterId: "warmup", prompt: "哪个更大？", explain: "比较", answer: "9", mode: "choice", choices: ["3", "9", "5"] },
  ];
  it("选择题带选项，分组标题只在变化处出现", () => {
    const sheet = buildQuestionSheet({ kind: "retry", title: "错题再练卷", grade: 3, questions: qs, sections: [{ upTo: 1, name: "再做一遍" }, { upTo: 99, name: "同考点新题" }], rng: mulberry32(1) });
    assert.equal(sheet.items[0]!.choices, undefined);
    assert.deepEqual(sheet.items[1]!.choices, ["3", "9", "5"]);
    assert.deepEqual(sheet.items.map((i) => i.section), ["再做一遍", "同考点新题"]);
    assert.equal(answerText(sheet.items[1]!), "B. 9");
    assert.equal(sheet.items[0]!.label, "口算热身");
  });
});
