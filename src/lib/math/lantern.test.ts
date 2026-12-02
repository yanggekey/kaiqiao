import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  emptyLantern, lanternView, recordAnswer, rollover, setRestDays, validLantern,
  weekLitCount, weekMondayStamp,
} from "./lantern.ts";
import { emptyPersist, parseSave } from "./save.ts";

// 2026-11-30 周一、12-01 周二、12-02 周三、12-03 周四、12-05 周六、12-07 周一、12-14 周一。
const at = (hour: number) => new Date(2026, 11, 1, hour, 0, 0);
function answer(state: ReturnType<typeof emptyLantern>, n: number, day: string, ms = 3000, wrongFixed = false, wrongTotal = 0) {
  let s = state;
  let lit = false;
  for (let i = 0; i < n; i += 1) {
    const r = recordAnswer(s, { today: day, now: at(10), ms, wrongFixed, wrongTotal });
    s = r.state;
    lit = lit || r.litNow;
  }
  return { state: s, lit };
}

describe("小灯笼打卡", () => {
  it("每天 10 道题点亮，9 道不亮", () => {
    const a = answer(emptyLantern(), 9, "2026-12-01");
    assert.equal(a.lit, false);
    assert.equal(a.state.today.counted, 9);
    const b = answer(a.state, 1, "2026-12-01");
    assert.equal(b.lit, true);
    assert.equal(b.state.today.lit, true);
    assert.equal(b.state.total, 1);
    assert.equal(b.state.streak, 1);
    assert.equal(b.state.lit["2026-12-01"], true);
  });
  it("点亮后当天再做不加灯、不加累计", () => {
    const a = answer(emptyLantern(), 10, "2026-12-01");
    const b = answer(a.state, 5, "2026-12-01");
    assert.equal(b.state.total, 1);
    assert.equal(b.state.today.counted, 10);
  });
  it("秒答每天最多算 3 道", () => {
    let s = emptyLantern();
    const fast = answer(s, 4, "2026-12-01", 100);
    assert.equal(fast.state.today.counted, 3);
    assert.equal(fast.state.today.fast, 3);
    assert.equal(fast.lit, false);
    s = fast.state;
    const slow = answer(s, 6, "2026-12-01", 3000);
    assert.equal(slow.state.today.counted, 9);
    assert.equal(slow.lit, false);
    const last = answer(slow.state, 1, "2026-12-01", 3000);
    assert.equal(last.lit, true);
  });
  it("错题本 3 道原题改对就点亮", () => {
    const a = answer(emptyLantern(), 3, "2026-12-01", 3000, true, 5);
    assert.equal(a.lit, true);
    assert.equal(a.state.today.counted, 3);
    assert.equal(a.state.today.wrongFixed, 3);
  });
  it("错题不足 3 道时清掉当天开始的那几道就点亮", () => {
    const a = answer(emptyLantern(), 2, "2026-12-01", 3000, true, 2);
    assert.equal(a.lit, true);
    const b = answer(emptyLantern(), 1, "2026-12-01", 3000, true, 2);
    assert.equal(b.lit, false);
  });
  it("当天开始没有错题时，改对新出的错题不走错题通道", () => {
    const a = answer(emptyLantern(), 1, "2026-12-01", 3000, true, 0);
    assert.equal(a.lit, false);
    assert.equal(a.state.today.wrongFixed, 1);
  });
  it("本周点亮 N/7 与连续天数", () => {
    let s = answer(emptyLantern(), 10, "2026-11-30").state; // 周一
    s = answer(s, 10, "2026-12-01").state; // 周二
    s = answer(s, 10, "2026-12-02").state; // 周三
    assert.equal(weekLitCount(s, "2026-12-02"), 3);
    assert.equal(s.streak, 3);
    assert.equal(s.total, 3);
    assert.equal(weekMondayStamp("2026-12-02"), "2026-11-30");
  });
  it("21:00 后点亮只记文字提示，不庆祝", () => {
    let s = emptyLantern();
    for (let i = 0; i < 10; i += 1) {
      const r = recordAnswer(s, { today: "2026-12-01", now: new Date(2026, 11, 1, 21, 30, 0), ms: 3000, wrongFixed: false, wrongTotal: 0 });
      s = r.state;
    }
    assert.equal(s.today.lit, true);
    assert.equal(s.today.litAfter21, true);
    const view = lanternView(s, "2026-12-01", new Date(2026, 11, 1, 21, 30, 0));
    assert.equal(view.litAfter21, true);
  });
});

describe("护灯罩", () => {
  it("每周一发 1 张，最多存 1 张", () => {
    const s = rollover(emptyLantern(), "2026-11-30", at(10), 0);
    assert.equal(s.shield, 1);
    assert.equal(s.shieldWeek, "2026-11-30");
    const again = rollover(s, "2026-12-07", at(10), 0);
    assert.equal(again.shield, 1);
    assert.equal(again.shieldWeek, "2026-12-07");
  });
  it("缺一天自动耗罩不断串", () => {
    let s = answer(emptyLantern(), 10, "2026-11-30").state; // 周一亮，串 1，罩 1
    assert.equal(s.shield, 1);
    s = answer(s, 10, "2026-12-02").state; // 周二没来，周三再来
    assert.equal(s.shield, 0);
    assert.equal(s.shieldUsedOn, "2026-12-01");
    assert.equal(s.streak, 2);
    assert.deepEqual(s.box, []);
  });
  it("连缺两天只有 1 张罩：第一天用罩，第二天断串进灯笼盒", () => {
    let s = answer(emptyLantern(), 10, "2026-11-30").state;
    s = answer(s, 10, "2026-12-03").state; // 缺周二、周三
    assert.equal(s.shield, 0);
    assert.equal(s.streak, 1);
    assert.deepEqual(s.box, [1]);
    assert.equal(s.total, 2); // 累计不减
  });
  it("断串后累计点亮不受影响", () => {
    let s = answer(emptyLantern(), 10, "2026-11-30").state; // 周一
    s = answer(s, 10, "2026-12-01").state; // 周二，串 2
    s = answer(s, 10, "2026-12-05").state; // 缺周三、周四：周三耗罩，周四断串；周六再来
    assert.equal(s.total, 3);
    assert.equal(s.streak, 1);
    assert.deepEqual(s.box, [2]);
  });
});

describe("家长休息日", () => {
  it("休息日不算断签，也不耗罩", () => {
    let s = emptyLantern();
    s = setRestDays(s, [2]); // 周二休息
    s = answer(s, 10, "2026-11-30").state; // 周一亮
    s = answer(s, 10, "2026-12-02").state; // 周二休息没来，周三再来
    assert.equal(s.shield, 1);
    assert.equal(s.streak, 2);
    assert.deepEqual(s.box, []);
    const view = lanternView(s, "2026-12-01", at(10));
    assert.equal(view.restToday, true);
  });
  it("休息日最多 2 天、不能重复、不能越界", () => {
    assert.throws(() => setRestDays(emptyLantern(), [1, 2, 3]), /最多 2 天/);
    assert.throws(() => setRestDays(emptyLantern(), [1, 1]), /最多 2 天/);
    assert.throws(() => setRestDays(emptyLantern(), [7]), /最多 2 天/);
    assert.deepEqual(setRestDays(emptyLantern(), [6, 0]).restDays, [0, 6]);
  });
});

describe("防刷与日期", () => {
  it("日期倒退时冻结：不计数、不点亮、不发罩", () => {
    const s = answer(emptyLantern(), 10, "2026-12-02").state;
    const r = recordAnswer(s, { today: "2026-12-01", now: at(10), ms: 3000, wrongFixed: false, wrongTotal: 0 });
    assert.equal(r.state, s);
    assert.equal(r.litNow, false);
  });
  it("旧备份没有 lantern 时保持本机原样（空灯笼）", () => {
    const parsed = parseSave({ ...emptyPersist(), lantern: undefined });
    assert.deepEqual(parsed.lantern, emptyLantern());
    const kept = parseSave({ ...emptyPersist(), lantern: { ...emptyLantern(), total: 5, streak: 2, lit: { "2026-12-01": true } } });
    assert.equal(kept.lantern.total, 5);
    assert.equal(kept.lantern.streak, 2);
  });
  it("lantern 形状不对时整份存档拒绝", () => {
    assert.throws(() => parseSave({ ...emptyPersist(), lantern: { ...emptyLantern(), shield: 2 } }), /存档格式不正确/);
    assert.throws(() => parseSave({ ...emptyPersist(), lantern: { ...emptyLantern(), restDays: [1, 2, 3] } }), /存档格式不正确/);
    assert.equal(validLantern(null), null);
    assert.equal(validLantern({ ...emptyLantern(), lit: { "2026-13-01": true } }), null);
  });
});
