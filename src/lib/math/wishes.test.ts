// 郑州全览文化传媒有限公司 保留所有权利（All Rights Reserved）

import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  addWish, clearWishes, confirmWish, creditLantern, declineWish, emptyWishes,
  makeAdultQuestion, requestWish, setPaused, setPin, checkPin, setWeeklyLimit,
  setWishPrice, validWishes, weeklyRedeemed, WISH_PRICES,
} from "./wishes.ts";
import { emptyPersist, parseSave, salvageSave } from "./save.ts";

// 2026-11-30 周一、12-01 周二、12-07 下周一。
const MON = "2026-11-30";
const TUE = "2026-12-01";
const NEXT_MON = "2026-12-07";

function rich(): ReturnType<typeof emptyWishes> {
  let s = emptyWishes();
  s = addWish(s, "一起去公园玩", 5);
  s = addWish(s, "多看一集动画", 3);
  s = creditLantern(s);
  s = creditLantern(s);
  s = creditLantern(s);
  s = creditLantern(s);
  s = creditLantern(s);
  return s; // 余额 5，愿望 2 张
}

describe("愿望券校验", () => {
  it("空状态合法，旧存档没有 wishes 字段时按空加载", () => {
    assert.deepEqual(validWishes(emptyWishes()), emptyWishes());
    const data = emptyPersist();
    const raw = JSON.parse(JSON.stringify(data)) as Record<string, unknown>;
    delete raw.wishes;
    assert.deepEqual(parseSave(raw).wishes, emptyWishes());
  });
  it("形状不对返回 null：价格不在四档、愿望超 6 张、口令不是 4 位数字", () => {
    const badPrice = { ...emptyWishes(), wishes: [{ id: "w1", text: "玩", price: 4, createdAt: 1 }] };
    assert.equal(validWishes(badPrice), null);
    const tooMany = { ...emptyWishes(), wishes: Array.from({ length: 7 }, (_, i) => ({ id: `w${i}`, text: "玩", price: 3, createdAt: 1 })) };
    assert.equal(validWishes(tooMany), null);
    assert.equal(validWishes({ ...emptyWishes(), pin: "123" }), null);
    assert.equal(validWishes({ ...emptyWishes(), weeklyLimit: 8 }), null);
    assert.equal(validWishes({ ...emptyWishes(), balance: -1 }), null);
    assert.equal(validWishes({ ...emptyWishes(), parentNote: "x".repeat(61) }), null);
    assert.equal(validWishes(null), null);
    assert.equal(validWishes("愿望"), null);
  });
  it("parseSave 里 wishes 坏了整份拒绝，salvageSave 跳过坏的 wishes、其余保留", () => {
    const data = emptyPersist();
    const bad = JSON.parse(JSON.stringify(data)) as Record<string, unknown>;
    bad.wishes = { ...emptyWishes(), weeklyLimit: 99 };
    assert.throws(() => parseSave(bad), /存档格式不正确/);
    const salvaged = salvageSave(bad)!;
    assert.deepEqual(salvaged.data.wishes, emptyWishes());
    assert.equal(salvaged.dropped, 1);
    const good = JSON.parse(JSON.stringify({ ...data, wishes: rich() })) as Record<string, unknown>;
    assert.equal(parseSave(good).wishes.balance, 5);
    assert.equal(parseSave(good).wishes.wishes.length, 2);
  });
});

describe("家长写愿望", () => {
  it("最多 6 张，每张最多 12 个字，价格只能是 3/5/7/14", () => {
    let s = emptyWishes();
    for (const price of WISH_PRICES) s = addWish(s, `愿望${price}`, price);
    assert.equal(s.wishes.length, 4);
    assert.throws(() => addWish(s, "这句话一共十三个字呀呀呀呀", 3), /最多 12 个字/);
    assert.throws(() => addWish(s, "  ", 3), /最多 12 个字/);
    assert.throws(() => addWish(s, "玩", 4), /3、5、7、14/);
    s = addWish(s, "第五张", 3);
    s = addWish(s, "第六张", 3);
    assert.throws(() => addWish(s, "第七张", 3), /最多 6 张/);
  });
  it("改价只对新申请生效：已生成的待确认券按冻结时的价格结算", () => {
    let s = rich();
    const wish = s.wishes[0]!;
    s = requestWish(s, wish.id, MON);
    assert.equal(s.pending[0]!.price, 5);
    s = setWishPrice(s, wish.id, 14);
    assert.equal(s.wishes[0]!.price, 14);
    assert.equal(s.pending[0]!.price, 5);
    s = confirmWish(s, s.pending[0]!.id, MON);
    assert.equal(s.balance, 0); // 5 盏冻结后兑现，不再多扣
    assert.equal(s.pending.length, 0);
  });
});

describe("申请、兑现、拒绝", () => {
  it("申请冻结余额：余额减掉价格，生成待确认券", () => {
    const base = rich();
    const s = requestWish(base, base.wishes[0]!.id, MON);
    assert.equal(s.balance, 0);
    assert.equal(s.pending.length, 1);
    assert.equal(s.pending[0]!.text, "一起去公园玩");
    assert.equal(s.pending[0]!.price, 5);
  });
  it("灯不够不能申请，余额不动", () => {
    let s = emptyWishes();
    s = addWish(s, "一起去公园玩", 5);
    s = addWish(s, "多看一集动画", 3);
    s = creditLantern(s);
    s = creditLantern(s);
    s = creditLantern(s);
    assert.equal(s.balance, 3);
    assert.throws(() => requestWish(s, s.wishes[0]!.id, MON), /还差 2 盏灯/);
    const after = requestWish(s, s.wishes[1]!.id, MON);
    assert.equal(after.balance, 0);
    assert.throws(() => requestWish(after, after.wishes[1]!.id, MON), /还差 3 盏灯/);
    assert.equal(after.pending.length, 1);
  });
  it("兑现扣灯：申请时已冻结，确认后余额不再变，本周次数 +1", () => {
    const base = rich();
    let s = requestWish(base, base.wishes[1]!.id, MON);
    assert.equal(s.balance, 2);
    s = confirmWish(s, s.pending[0]!.id, TUE);
    assert.equal(s.balance, 2);
    assert.equal(s.pending.length, 0);
    assert.equal(weeklyRedeemed(s, TUE), 1);
    assert.equal(s.redeemedWeek, MON);
  });
  it("拒绝退回冻结余额，还能留一句话给孩子", () => {
    const base = rich();
    let s = requestWish(base, base.wishes[0]!.id, MON);
    assert.equal(s.balance, 0);
    s = declineWish(s, s.pending[0]!.id, "这周末就去");
    assert.equal(s.balance, 5);
    assert.equal(s.pending.length, 0);
    assert.equal(s.parentNote, "这周末就去");
    assert.ok(s.parentNoteAt > 0);
  });
  it("不留话拒绝时，原来那句话还在", () => {
    const base = rich();
    let t = requestWish(base, base.wishes[0]!.id, MON);
    t = declineWish(t, t.pending[0]!.id, "下次一定");
    t = requestWish(t, t.wishes[0]!.id, MON);
    t = declineWish(t, t.pending[0]!.id);
    assert.equal(t.parentNote, "下次一定");
    assert.equal(t.balance, 5);
  });
});

describe("每周次数与暂停", () => {
  it("每周最多兑换默认 1 次：到上限后不能再申请，自然周一过又能换", () => {
    let s = rich();
    s = creditLantern(s); // 余额 6
    s = requestWish(s, s.wishes[1]!.id, MON);
    s = confirmWish(s, s.pending[0]!.id, MON);
    assert.equal(weeklyRedeemed(s, MON), 1);
    assert.throws(() => requestWish(s, s.wishes[1]!.id, TUE), /这周已经换过啦/);
    // 下周一：次数清零
    assert.equal(weeklyRedeemed(s, NEXT_MON), 0);
    s = requestWish(s, s.wishes[1]!.id, NEXT_MON);
    assert.equal(s.pending.length, 1);
  });
  it("每周上限可改：改成 2 后一周能兑现两次；改小后第二张确认会被拦住", () => {
    let s = setWeeklyLimit(rich(), 2);
    s = creditLantern(s);
    s = creditLantern(s);
    s = requestWish(s, s.wishes[1]!.id, MON);
    s = requestWish(s, s.wishes[1]!.id, MON);
    s = confirmWish(s, s.pending[0]!.id, MON);
    assert.equal(weeklyRedeemed(s, MON), 1);
    s = confirmWish(s, s.pending[0]!.id, MON);
    assert.equal(weeklyRedeemed(s, MON), 2);
    // 已申请两张、确认了一张后把上限改回 1：第二张确认时已到上限
    let t = setWeeklyLimit(rich(), 2);
    t = creditLantern(t);
    t = creditLantern(t);
    t = requestWish(t, t.wishes[1]!.id, MON);
    t = requestWish(t, t.wishes[1]!.id, MON);
    t = confirmWish(t, t.pending[0]!.id, MON);
    t = setWeeklyLimit(t, 1);
    assert.throws(() => confirmWish(t, t.pending[0]!.id, TUE), /次数已经用完/);
    assert.equal(t.pending.length, 1);
    // 上限 0：连申请都不行
    const zero = rich();
    assert.throws(() => requestWish(setWeeklyLimit(zero, 0), zero.wishes[1]!.id, MON), /这周已经换过啦/);
    assert.throws(() => setWeeklyLimit(rich(), 8), /0–7/);
  });
  it("暂停期间孩子不能申请，取消暂停后又能申请", () => {
    const s = setPaused(rich(), true);
    assert.throws(() => requestWish(s, s.wishes[1]!.id, MON), /暂停/);
    const resumed = requestWish(setPaused(s, false), s.wishes[1]!.id, MON);
    assert.equal(resumed.pending.length, 1);
  });
});

describe("清空与点亮攒灯", () => {
  it("清空退回冻结余额，愿望与待确认券全清掉", () => {
    const base = rich();
    let s = requestWish(base, base.wishes[0]!.id, MON);
    assert.equal(s.balance, 0);
    s = clearWishes(s);
    assert.equal(s.balance, 5);
    assert.deepEqual(s.wishes, []);
    assert.deepEqual(s.pending, []);
  });
  it("点亮攒灯：creditLantern 余额 +1", () => {
    assert.equal(creditLantern(emptyWishes()).balance, 1);
    assert.equal(creditLantern(creditLantern(emptyWishes())).balance, 2);
  });
});

describe("口令与大人题进门", () => {
  it("口令 4 位数字：没设置时进不去，设好后只有对的口令能进", () => {
    const s = emptyWishes();
    assert.equal(checkPin(s, "1234"), false);
    assert.throws(() => setPin(s, "123"), /4 位数字/);
    assert.throws(() => setPin(s, "abcd"), /4 位数字/);
    const withPin = setPin(s, "2580");
    assert.equal(checkPin(withPin, "2580"), true);
    assert.equal(checkPin(withPin, "0852"), false);
    assert.equal(checkPin(setPin(withPin, ""), "2580"), false);
  });
  it("大人题每次都算得对：答案与题目一致", () => {
    for (let seed = 1; seed <= 200; seed += 1) {
      const q = makeAdultQuestion(undefined, seed);
      const m = q.text.match(/^(\d+) ([×+\-÷]) (\d+) = ？$/);
      assert.ok(m, q.text);
      const a = Number(m![1]);
      const b = Number(m![3]);
      const op = m![2];
      const expected = op === "×" ? a * b : op === "+" ? a + b : op === "-" ? a - b : a / b;
      assert.equal(q.answer, expected, q.text);
      if (op === "×" || op === "+") assert.ok(a >= 12 && a <= 99, q.text);
      if (op === "÷") assert.ok(Number.isInteger(expected), q.text);
    }
  });
  it("大人题默认随机出题，不用 seed 也能算对", () => {
    for (let i = 0; i < 20; i += 1) {
      const q = makeAdultQuestion();
      assert.ok(Number.isSafeInteger(q.answer) && q.answer > 0, q.text);
    }
  });
});
