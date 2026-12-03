/** 组卷设置：知识点、题型、难度、题量、错题优先；错题再练卷。 */
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { CHAPTERS } from "./chapters.ts";
import { composeQuestions, defaultCompose, makeRetrySet, sortWrong, wrongOfGrade } from "./compose.ts";
import { makeQuestion } from "./generate.ts";
import { mulberry32 } from "./rng.ts";
import type { Grade, WrongItem } from "./types.ts";

const gradeOf = (id: string) => CHAPTERS.find((c) => c.id === id)!.grade;
function wrongOf(chapterId: string, seed: number, times?: number, at = 1000 + seed): WrongItem {
  const q = makeQuestion(chapterId, 2, mulberry32(seed));
  return { prompt: q.prompt, answer: q.answer, explain: q.explain, chapterId, given: "0", at, mode: q.mode, choices: q.choices, keypad: q.keypad, skill: q.skill, times };
}

describe("组卷", () => {
  it("每个年级默认组 10 / 15 / 20 / 30 道，全部属于本年级且不重复", () => {
    for (const grade of [1, 2, 3, 4, 5, 6] as Grade[]) for (const count of [10, 15, 20, 30]) {
      const r = composeQuestions({ ...defaultCompose(grade), count }, [], mulberry32(grade + count));
      assert.equal(r.questions.length, count, `${grade} 年级 ${count}`);
      assert.ok(r.questions.every((q) => gradeOf(q.chapterId) === grade));
      assert.equal(new Set(r.questions.map((q) => q.prompt)).size, count);
    }
  });
  it("只选了的知识点才出题，未选等于全部", () => {
    const r = composeQuestions({ ...defaultCompose(3), chapterIds: ["mul1", "div1"], count: 20 }, [], mulberry32(1));
    assert.ok(r.questions.every((q) => q.chapterId === "mul1" || q.chapterId === "div1"));
    assert.ok(new Set(r.questions.map((q) => q.chapterId)).size === 2);
    const other = composeQuestions({ ...defaultCompose(3), chapterIds: ["g5eq"], count: 5 }, [], mulberry32(1)); // 非本年级的被忽略
    assert.ok(other.questions.every((q) => gradeOf(q.chapterId) === 3));
  });
  it("题型选“选择题”或“填空题”时尽量只出这种", () => {
    for (const format of ["choice", "keypad"] as const) {
      const r = composeQuestions({ ...defaultCompose(3), format, count: 15 }, [], mulberry32(7));
      assert.equal(r.questions.length, 15);
      assert.ok(r.questions.every((q) => (q.mode === "choice" ? "choice" : "keypad") === format), format);
      assert.deepEqual(r.notes, []);
    }
  });
  it("所选知识点出不了足够的这种题型时，补满并说明", () => {
    const r = composeQuestions({ ...defaultCompose(1), chapterIds: ["g1clock"], format: "keypad", count: 10 }, [], mulberry32(2));
    assert.equal(r.questions.length, 10);
    assert.ok(r.questions.every((q) => q.chapterId === "g1clock"));
  });
  it("难度：基础组和进阶组都能出题", () => {
    for (const level of ["basic", "advanced", "mixed"] as const) {
      assert.equal(composeQuestions({ ...defaultCompose(4), level, count: 10 }, [], mulberry32(3)).questions.length, 10);
    }
  });
  it("错题优先：错得多的先出，原题保留 fromWrong，不够用新题补并说明", () => {
    const list = [wrongOf("mul1", 1, 1, 10), wrongOf("mul1", 2, 3, 5), wrongOf("div1", 3, 2, 7)];
    const r = composeQuestions({ ...defaultCompose(3), wrongFirst: true, count: 6 }, list, mulberry32(4));
    assert.equal(r.fromWrong, 3);
    assert.equal(r.questions.length, 6);
    assert.deepEqual(r.questions.slice(0, 3).map((q) => q.prompt), [list[1]!.prompt, list[2]!.prompt, list[0]!.prompt]);
    assert.ok(r.questions.slice(0, 3).every((q) => q.fromWrong === true));
    assert.ok(r.questions.slice(3).every((q) => !q.fromWrong));
    assert.equal(r.filled, 3);
    assert.ok(r.notes.some((n) => n.includes("只有 3 道")));
    // 错题只取本年级
    const mixed = composeQuestions({ ...defaultCompose(3), wrongFirst: true, count: 4 }, [...list, wrongOf("g5eq", 9, 9)], mulberry32(4));
    assert.equal(mixed.fromWrong, 3);
    // 没有错题
    const none = composeQuestions({ ...defaultCompose(3), wrongFirst: true, count: 4 }, [], mulberry32(4));
    assert.equal(none.fromWrong, 0);
    assert.equal(none.questions.length, 4);
  });
});

describe("错题排序与再练卷", () => {
  it("按错过次数从多到少，同次数最近的在前，没记次数按 1 次，不改原数组", () => {
    const a = wrongOf("mul1", 1, undefined, 30), b = wrongOf("mul1", 2, 2, 10), c = wrongOf("div1", 3, 2, 20), d = wrongOf("mul1", 4, 1, 40);
    const src = [a, b, c, d];
    assert.deepEqual(sortWrong(src), [c, b, d, a]);
    assert.deepEqual(src, [a, b, c, d]);
  });
  it("wrongOfGrade 只留本年级", () => {
    assert.equal(wrongOfGrade([wrongOf("mul1", 1), wrongOf("g5eq", 2)], 3).length, 1);
  });
  it("再练卷：先原题（最多一半、错得多的在前），再同考点新题补满，整卷不重复", () => {
    const list = Array.from({ length: 8 }, (_, i) => wrongOf(i % 2 ? "mul1" : "div1", i + 1, i === 5 ? 4 : 1));
    for (const count of [6, 10, 16, 20]) {
      const { questions, originals } = makeRetrySet(list, count, mulberry32(count));
      assert.equal(questions.length, count);
      assert.ok(originals <= Math.ceil(count / 2) && originals >= 1);
      assert.equal(questions[0]!.prompt, list[5]!.prompt); // 错 4 次的排最前
      assert.ok(questions.slice(0, originals).every((q) => q.fromWrong === true));
      assert.equal(new Set(questions.map((q) => q.prompt)).size, count);
    }
  });
  it("只有 1 道错题也能出满题量", () => {
    const { questions, originals } = makeRetrySet([wrongOf("mul1", 1)], 10, mulberry32(1));
    assert.equal(originals, 1);
    assert.equal(questions.length, 10);
  });
});
