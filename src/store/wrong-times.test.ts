/** v0.25：错题记次数、自选组卷与错题再练卷的状态流转，以及存档兼容。 */
import assert from "node:assert/strict";
import { beforeEach, describe, it } from "node:test";
import { useMath } from "./math.ts";
import { defaultCompose } from "../lib/math/compose.ts";
import { emptyPersist, parseSave, SAVE_KEY, SAVE_VERSION } from "../lib/math/save.ts";

let storage: Map<string, string>;
beforeEach(() => {
  storage = new Map();
  Object.defineProperty(globalThis, "localStorage", { configurable: true, value: {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => storage.set(key, value),
  } });
  useMath.setState({ ...useMath.getInitialState(), ...emptyPersist() }, true);
});
const state = () => useMath.getState();
const answer = (ok: boolean) => { const s = state().session!; state().submit(ok ? s.questions[s.index]!.answer : "错误答案"); };
const advance = () => state().advance();

describe("错题记次数", () => {
  it("第一次答错记 1 次，同一道题再错累加，答对后移出", () => {
    state().setGrade(3);
    state().startLevel("warmup", 1);
    const q = state().session!.questions[0]!;
    answer(false);
    assert.equal(state().wrong[0]!.times, 1);
    // 再做同一道题：直接构造同题的再次出错
    useMath.setState({ session: { ...state().session!, questions: [q, ...state().session!.questions.slice(1)], index: 0, feedback: null } });
    answer(false);
    const same = state().wrong.filter((w) => w.prompt === q.prompt);
    assert.equal(same.length, 1);
    assert.equal(same[0]!.times, 2);
    useMath.setState({ session: { ...state().session!, index: 0, feedback: null } });
    answer(true);
    assert.equal(state().wrong.some((w) => w.prompt === q.prompt), false);
  });
  it("没有次数的旧错题再错一次记 2 次", () => {
    state().setGrade(3);
    state().startLevel("warmup", 1);
    const q = state().session!.questions[0]!;
    useMath.setState({ wrong: [{ prompt: q.prompt, answer: q.answer, explain: q.explain, chapterId: q.chapterId, given: "0", at: 1 }] });
    answer(false);
    assert.equal(state().wrong[0]!.times, 2);
  });
  it("次数随存档保存、读回；旧存档没有次数照常读取；坏的次数被忽略而不是拒收整份存档", () => {
    state().setGrade(3);
    state().startLevel("warmup", 1);
    answer(false);
    const saved = JSON.parse(storage.get(SAVE_KEY)!);
    assert.equal(saved.wrong[0].times, 1);
    assert.equal(parseSave(saved).wrong[0]!.times, 1);
    const old = { ...saved, wrong: [{ ...saved.wrong[0], times: undefined }] };
    assert.equal(parseSave(JSON.parse(JSON.stringify(old))).wrong[0]!.times, undefined);
    for (const bad of [0, -3, 1.5, "2", null, 5000]) {
      const r = parseSave({ ...saved, version: SAVE_VERSION, wrong: [{ ...saved.wrong[0], times: bad }] });
      assert.equal(r.wrong.length, 1);
      assert.equal(r.wrong[0]!.times, undefined);
    }
  });
  it("主动再练把错得多的排在前面", () => {
    state().setGrade(3);
    state().startLevel("warmup", 1);
    const [a, b] = state().session!.questions;
    const mk = (q: typeof a, times: number, at: number) => ({ prompt: q!.prompt, answer: q!.answer, explain: q!.explain, chapterId: q!.chapterId, given: "0", at, mode: q!.mode, choices: q!.choices, keypad: q!.keypad, times });
    useMath.setState({ session: null, wrong: [mk(a, 1, 200), mk(b, 3, 100)] });
    state().startReview();
    assert.equal(state().session!.questions[0]!.prompt, b!.prompt);
  });
});

describe("自选组卷与错题再练卷", () => {
  it("startCustom 按设置出题，结算后可按同样设置再来一份", () => {
    state().setGrade(4);
    state().startCustom({ ...defaultCompose(4), count: 15, chapterIds: ["g4ops"] });
    const s = state().session!;
    assert.equal(state().screen, "play");
    assert.equal(s.kind, "custom");
    assert.equal(s.questions.length, 15);
    assert.ok(s.questions.every((q) => q.chapterId === "g4ops"));
    assert.equal(s.custom!.count, 15);
  });
  it("startCustom 的年级以当前练习年级为准", () => {
    state().setGrade(2);
    state().startCustom({ ...defaultCompose(6), count: 10 });
    assert.equal(state().session!.custom!.grade, 2);
  });
  it("startRetry 没有错题时回错题本，有错题时按题量出卷、原题标记 fromWrong", () => {
    state().setGrade(3);
    state().startRetry(10);
    assert.equal(state().screen, "review");
    state().startLevel("warmup", 1);
    answer(false); advance(); answer(false);
    state().go("home");
    state().startRetry(6);
    const s = state().session!;
    assert.equal(s.kind, "review");
    assert.equal(s.questions.length, 6);
    assert.ok(s.questions[0]!.fromWrong);
  });
  it("自选组卷答错会进错题本并记 1 次", () => {
    state().setGrade(3);
    state().startCustom({ ...defaultCompose(3), count: 10 });
    answer(false);
    assert.equal(state().wrong.length, 1);
    assert.equal(state().wrong[0]!.times, 1);
  });
});
