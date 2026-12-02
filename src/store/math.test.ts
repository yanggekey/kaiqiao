import assert from "node:assert/strict";
import { afterEach, beforeEach, describe, it } from "node:test";
import { useMath } from "./math.ts";
import { CHAPTERS } from "../lib/math/chapters.ts";
import { makeQuestion } from "../lib/math/generate.ts";
import { mulberry32 } from "../lib/math/rng.ts";
import { emptyPersist, SAVE_KEY } from "../lib/math/save.ts";
import type { Grade } from "../lib/math/types.ts";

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
function answer(ok = true) {
  const s = state().session!;
  state().submit(ok ? s.questions[s.index].answer : "错误答案");
}
function finish() {
  let guard = 100;
  while (state().screen === "play" && guard-- > 0) { answer(); state().advance(); }
  assert.ok(guard > 0);
}

describe("练习状态与计分", () => {
  it("每日、限时、对决、对症练都使用所选年级", () => {
    for (const grade of [1, 2, 3, 4, 5, 6] as Grade[]) {
      state().setGrade(grade);
      for (const start of [state().startDaily, state().startSprint, state().startDuel, () => state().startDrill("add-carry")]) {
        start();
        assert.ok(state().session!.questions.length > 0);
        assert.ok(state().session!.questions.every((q) => CHAPTERS.find((c) => c.id === q.chapterId)?.grade === grade));
      }
    }
  });
  it("不能跳过未作答题、提交空白或重复提交", () => {
    state().startDaily();
    state().advance();
    assert.equal(state().session!.index, 0);
    assert.equal(state().submit("  "), false);
    assert.equal(state().stats.answered, 0);
    answer(); answer();
    assert.equal(state().stats.answered, 1);
  });
  it("中途退出保留已答记录，但不计通关、经验、打卡", () => {
    state().startLevel("warmup", 1);
    answer(false);
    state().go("home");
    assert.equal(state().stats.answered, 1);
    assert.equal(state().wrong.length, 1);
    assert.equal(state().session, null);
    assert.equal(state().streak, 0);
    assert.equal(state().xp, 0);
    assert.deepEqual(state().stars, {});
    state().hydrate();
    assert.equal(state().stats.answered, 1);
  });
  it("通关仅结算一次，成绩页不能继续提交或推进", () => {
    state().startLevel("warmup", 1); finish();
    assert.equal(state().stats.answered, 8);
    assert.equal(state().streak, 1);
    assert.ok(state().stars["warmup:1"] > 0);
    const xp = state().xp;
    state().advance(); state().advance(); answer();
    assert.equal(state().xp, xp);
    assert.equal(state().stats.answered, 8);
  });
  it("每日完成按年级记录，换年级不会冒充完成", () => {
    state().setGrade(1); state().startDaily(); finish();
    assert.ok(state().dailyByGrade["1"]);
    state().setGrade(5);
    assert.equal(state().dailyByGrade["5"], undefined);
  });
  it("课堂内切年级只同步练习年级，不回首页、不清进行中的练习", () => {
    state().setGrade(3); state().go("class"); state().startDaily();
    assert.equal(state().screen, "play");
    assert.ok(state().session);
    state().setGradeQuiet(4);
    assert.equal(state().selectedGrade, 4);
    assert.equal(state().screen, "play");
    assert.ok(state().session);
    assert.equal(JSON.parse(storage.get(SAVE_KEY)!).selectedGrade, 4);
    state().setGradeQuiet(7 as Grade);
    assert.equal(state().selectedGrade, 4);
  });
  it("空白限时结束不计打卡，大时间间隔立即结算且不重复", () => {
    state().startSprint(); state().tickSprint(500);
    assert.equal(state().screen, "result");
    assert.equal(state().streak, 0);
    state().startSprint(); answer(); state().tickSprint(500);
    const xp = state().xp;
    state().tickSprint(500); state().advance();
    assert.equal(state().stats.answered, 1);
    assert.equal(state().xp, xp);
    assert.equal(state().streak, 1);
  });
  it("锁住的章节不会被直接启动", () => {
    state().startLevel("wan", 8);
    assert.equal(state().session, null);
  });
  it("清错题和回炉只处理当前年级", () => {
    const q1 = makeQuestion("g1add", 1, mulberry32(1));
    const q5 = makeQuestion("g5pct", 1, mulberry32(2));
    useMath.setState({ wrong: [{ ...q1, given: "x", at: 1 }, { ...q5, given: "x", at: 2 }], selectedGrade: 5 });
    state().startReview();
    assert.ok(state().session!.questions.every((q) => CHAPTERS.find((c) => c.id === q.chapterId)?.grade === 5));
    state().go("home"); state().clearWrong();
    assert.equal(state().wrong.length, 1);
    assert.equal(state().wrong[0].chapterId, "g1add");
  });
});

describe("存储故障保护", () => {
  it("损坏原存档不会被自动覆盖", () => {
    storage.set(SAVE_KEY, "broken-data"); state().hydrate();
    assert.equal(state().storageBlocked, true);
    state().setGrade(4);
    assert.equal(storage.get(SAVE_KEY), "broken-data");
  });
  it("写入失败会提示，恢复失败保持内存原进度", () => {
    Object.defineProperty(globalThis, "localStorage", { configurable: true, value: {
      setItem: () => { throw new Error("QuotaExceededError"); }, getItem: () => null,
    } });
    useMath.setState({ xp: 90 }); state().persist();
    assert.ok(state().storageError);
    assert.equal(state().restore(emptyPersist()), false);
    assert.equal(state().xp, 90);
  });
  it("恢复会取消当前练习，并存入校验后的数据", () => {
    state().startDaily();
    assert.equal(state().restore({ ...emptyPersist(), selectedGrade: 6, xp: 100 }), true);
    assert.equal(state().session, null);
    assert.equal(state().screen, "report");
    state().hydrate();
    assert.equal(state().xp, 100);
    assert.equal(state().selectedGrade, 6);
  });
});

describe("知识单元练习与自测", () => {
  it("从其他年级进入会切到三年级，自测固定12题且只结算一次", () => {
    state().setGrade(1);state().startUnit('u-frac',true);
    assert.equal(state().selectedGrade,3);
    assert.equal(state().session!.questions.length,12);
    answer(false);state().advance();finish();
    const result=state().unitStats['u-frac'];
    assert.equal(result.total,12);assert.equal(result.correct,11);assert.equal(result.mode,'check');assert.equal(result.completed,1);
    state().advance();assert.equal(state().unitStats['u-frac'].completed,1);
    state().hydrate();assert.deepEqual(state().unitStats['u-frac'],result);
  });
  it("练习答错后会加练，单元成绩保留加练后的真实题数", () => {
    state().startUnit('u-clock');answer(false);state().advance();finish();
    assert.equal(state().unitStats['u-clock'].total,9);
    assert.equal(state().unitStats['u-clock'].correct,8);
    assert.equal(state().unitStats['u-clock'].mode,'practice');
  });
  it("中途退出不虚报单元完成，未知单元不启动", () => {
    state().startUnit('missing');assert.equal(state().session,null);
    state().startUnit('u-frac');answer(false);state().go('learn');
    assert.deepEqual(state().unitStats,{});assert.equal(state().stats.answered,1);assert.equal(state().wrong.length,1);
  });
});

describe("自由知识点练习",()=>{
  it("各年级新模块可以直接练8题，但不越级出题或赠送闯关星星",()=>{
    for(const [grade,id] of [[1,'g1money'],[2,'g2remainder'],[4,'g4geometry'],[5,'g5volume'],[6,'g6solid']] as const) {
      state().setGrade(grade);state().startTopic(id,true);
      assert.equal(state().session!.questions.length,8);
      assert.ok(state().session!.questions.every(q=>q.chapterId===id));
      assert.equal(state().session!.advanced,true);finish();assert.deepEqual(state().stars,{});
      assert.equal(state().screen,'result');
    }
  });
  it("跨年级与未知专项无法启动，中途退出保留错题而不虚报完成",()=>{
    state().setGrade(1);state().startTopic('g6solid');assert.equal(state().session,null);
    state().startTopic('missing');assert.equal(state().session,null);
    state().startTopic('g1money');answer(false);state().go('map');
    assert.equal(state().wrong.length,1);assert.equal(state().streak,0);assert.equal(state().xp,0);
    state().hydrate();assert.equal(state().wrong[0].chapterId,'g1money');
  });
});

describe("首答与巩固分列", () => {
  it("错后追加仅计巩固，重复提交不多计，读档保留分列", () => {
    state().startLevel("warmup", 1);
    answer(false); state().advance();
    while (!state().session!.retried) { answer(); state().advance(); }
    const sum = (key: "firstSeen" | "firstCorrect" | "retrySeen" | "retryCorrect") =>
      Object.values(state().skillStats).reduce((n, s) => n + (s[key] ?? 0), 0);
    assert.equal(sum("firstSeen"), 8);
    assert.equal(sum("firstCorrect"), 7);
    assert.equal(sum("retrySeen"), 0);
    answer(); answer(); state().advance();
    assert.equal(sum("retrySeen"), 1);
    assert.equal(sum("retryCorrect"), 1);
    state().hydrate();
    assert.equal(sum("firstSeen"), 8);
    assert.equal(sum("retrySeen"), 1);
  });
  it("对症练计入巩固", () => {
    state().startDrill(); answer();
    const stats = Object.values(state().skillStats);
    assert.equal(stats.reduce((n, s) => n + (s.firstSeen ?? 0), 0), 0);
    assert.equal(stats.reduce((n, s) => n + (s.retrySeen ?? 0), 0), 1);
  });
});

describe("小灯笼打卡（store 集成）", () => {
  // 答题用时取自 performance.now：测试里把时钟钉住，每次慢答前进 3 秒，
  // 快答则不前进（ms 只有 200 毫秒下限），正好覆盖秒答防刷。
  let fakeNow = 1_000_000;
  const realNow = globalThis.performance.now.bind(globalThis.performance);
  beforeEach(() => { fakeNow = 1_000_000; (globalThis.performance as { now: () => number }).now = () => fakeNow; });
  afterEach(() => { (globalThis.performance as { now: () => number }).now = realNow; });
  const answerSlow = (ok = true) => { fakeNow += 3000; answer(ok); };

  it("每日练习 10 道慢答点亮当日灯笼", () => {
    state().startDaily();
    for (let i = 0; i < 10; i += 1) { answerSlow(); state().advance(); }
    assert.equal(state().lantern.today.lit, true);
    assert.equal(state().lantern.total, 1);
    assert.equal(state().lantern.streak, 1);
    assert.equal(state().lanternEvent?.type, "lit");
    assert.equal(state().lanternEvent?.sessionStartedAt, state().session?.startedAt);
  });
  it("10 道快答只算 3 道，不点亮；再慢答 7 道才亮", () => {
    state().startDaily();
    for (let i = 0; i < 10; i += 1) { answer(); state().advance(); }
    assert.equal(state().lantern.today.counted, 3);
    assert.equal(state().lantern.today.lit, false);
    state().startDaily();
    for (let i = 0; i < 7; i += 1) { answerSlow(); state().advance(); }
    assert.equal(state().lantern.today.counted, 10);
    assert.equal(state().lantern.today.lit, true);
  });
  it("错题本 3 道原题改对就点亮", () => {
    useMath.setState({
      wrong: [
        { prompt: "1 + 1 = ?", answer: "2", explain: "想一想", given: "3", chapterId: "warmup", at: 1 },
        { prompt: "2 + 2 = ?", answer: "4", explain: "想一想", given: "5", chapterId: "warmup", at: 2 },
        { prompt: "3 + 3 = ?", answer: "6", explain: "想一想", given: "7", chapterId: "warmup", at: 3 },
      ],
    });
    state().startReview();
    assert.ok(state().session!.questions.slice(0, 3).every((q) => q.fromWrong));
    for (let i = 0; i < 3; i += 1) { answerSlow(); state().advance(); }
    assert.equal(state().lantern.today.wrongFixed, 3);
    assert.equal(state().lantern.today.lit, true);
    assert.equal(state().wrong.length, 0);
  });
  it("对决和 90 秒挑战不计入小灯笼", () => {
    state().startDuel();
    for (let i = 0; i < 10; i += 1) { answerSlow(); state().advance(); }
    assert.equal(state().lantern.today.counted, 0);
    assert.equal(state().lantern.today.lit, false);
    state().startSprint();
    for (let i = 0; i < 5; i += 1) { answerSlow(); state().advance(); }
    assert.equal(state().lantern.today.counted, 0);
  });
  it("家长休息日最多 2 天，无效选择不写入", () => {
    state().setRestDays([2]);
    assert.deepEqual(state().lantern.restDays, [2]);
    state().setRestDays([1, 2, 3]);
    assert.deepEqual(state().lantern.restDays, [2]);
    state().setRestDays([0, 6]);
    assert.deepEqual(state().lantern.restDays, [0, 6]);
  });
  it("灯笼进存档：hydrate 后保留，旧存档没有时为空", () => {
    state().startDaily();
    for (let i = 0; i < 10; i += 1) { answerSlow(); state().advance(); }
    state().hydrate();
    assert.equal(state().lantern.today.lit, true);
    assert.equal(state().lantern.total, 1);
    const raw = JSON.parse(storage.get(SAVE_KEY)!);
    delete raw.lantern;
    storage.set(SAVE_KEY, JSON.stringify(raw));
    state().hydrate();
    assert.equal(state().lantern.total, 0);
    assert.equal(state().lantern.today.lit, false);
  });
  it("微闯关一轮按 3 道题记进小灯笼：4 轮慢答点亮", () => {
    // 每轮 20 秒（慢答），3 轮攒 9 道，第 4 轮第 1 道就点亮，多余的不重复算
    for (let round = 0; round < 3; round += 1) {
      state().recordMicroGameRound({ ms: 20_000 });
      assert.equal(state().lantern.today.counted, (round + 1) * 3);
      assert.equal(state().lantern.today.lit, false);
    }
    state().recordMicroGameRound({ ms: 20_000 });
    assert.equal(state().lantern.today.counted, 10);
    assert.equal(state().lantern.today.lit, true);
    assert.equal(state().lantern.total, 1);
  });
  it("微闯关不发星星、不进错题本、不计答题数", () => {
    const before = { stars: state().stars, xp: state().xp, wrong: state().wrong.length, answered: state().stats.answered };
    state().recordMicroGameRound({ ms: 20_000 });
    assert.deepEqual(state().stars, before.stars);
    assert.equal(state().xp, before.xp);
    assert.equal(state().wrong.length, before.wrong);
    assert.equal(state().stats.answered, before.answered);
    assert.equal(state().lantern.today.counted, 3);
  });
  it("微闯关秒答也走同一条防刷：每天最多算 3 道", () => {
    state().recordMicroGameRound({ ms: 100 });
    assert.equal(state().lantern.today.counted, 3);
    state().recordMicroGameRound({ ms: 100 });
    assert.equal(state().lantern.today.counted, 3);
    assert.equal(state().lantern.today.lit, false);
  });
});
