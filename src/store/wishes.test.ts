// 郑州全览文化传媒有限公司 保留所有权利（All Rights Reserved）

import assert from "node:assert/strict";
import { afterEach, beforeEach, describe, it } from "node:test";
import { useMath } from "./math.ts";
import { emptyPersist, SAVE_KEY } from "../lib/math/save.ts";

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

describe("愿望券（store 集成）", () => {
  // 答题用时取自 performance.now：测试里把时钟钉住，每次慢答前进 3 秒。
  let fakeNow = 1_000_000;
  const realNow = globalThis.performance.now.bind(globalThis.performance);
  beforeEach(() => { fakeNow = 1_000_000; (globalThis.performance as { now: () => number }).now = () => fakeNow; });
  afterEach(() => { (globalThis.performance as { now: () => number }).now = realNow; });
  const answerSlow = (ok = true) => { fakeNow += 3000; answer(ok); };
  const lightByPractice = () => {
    state().startDaily();
    for (let i = 0; i < 10; i += 1) { answerSlow(); state().advance(); }
    assert.equal(state().lantern.today.lit, true);
  };
  /** 指定日期记 10 道慢答，点亮那天的灯笼、余额 +1。 */
  const lightOn = (dayOffset: number) => {
    const day = new Date();
    day.setDate(day.getDate() + dayOffset);
    for (let i = 0; i < 10; i += 1) state().recordLanternSubmission({ ms: 3000, now: day });
  };

  it("练题点亮小灯笼，可兑换灯 +1；当天再练不多加", () => {
    assert.equal(state().wishes.balance, 0);
    lightByPractice();
    assert.equal(state().wishes.balance, 1);
    assert.equal(state().lantern.total, 1);
    state().startDaily();
    for (let i = 0; i < 10; i += 1) { answerSlow(); state().advance(); }
    assert.equal(state().lantern.total, 1);
    assert.equal(state().wishes.balance, 1);
  });

  it("微闯关点亮小灯笼，可兑换灯 +1；不点亮时不加", () => {
    state().recordMicroGameRound({ ms: 20_000 });
    assert.equal(state().lantern.today.counted, 3);
    assert.equal(state().wishes.balance, 0);
    state().recordMicroGameRound({ ms: 20_000 });
    state().recordMicroGameRound({ ms: 20_000 });
    assert.equal(state().wishes.balance, 0);
    state().recordMicroGameRound({ ms: 20_000 });
    assert.equal(state().lantern.today.lit, true);
    assert.equal(state().wishes.balance, 1);
    state().recordMicroGameRound({ ms: 20_000 });
    assert.equal(state().wishes.balance, 1);
  });

  it("申请、兑现、拒绝走 store：冻结、扣灯、退回都对", () => {
    lightByPractice(); // 余额 1
    state().addWish("一起去公园玩", 5);
    state().addWish("多看一集动画", 3);
    const cheap = state().wishes.wishes[1]!;
    assert.equal(state().requestWish(cheap.id), "还差 2 盏灯，点亮小灯笼再来。");
    assert.equal(state().wishes.pending.length, 0);
    // 再攒两天，每天点亮 +1
    lightOn(1);
    assert.equal(state().wishes.balance, 2);
    lightOn(2);
    assert.equal(state().wishes.balance, 3);
    assert.equal(state().requestWish(cheap.id), null);
    assert.equal(state().wishes.balance, 0);
    assert.equal(state().wishes.pending.length, 1);
    assert.equal(state().confirmWish(state().wishes.pending[0]!.id), null);
    assert.equal(state().wishes.balance, 0);
    assert.equal(state().wishes.pending.length, 0);
  });

  it("拒绝退回冻结余额，家长留的话孩子能看到", () => {
    lightByPractice();
    state().addWish("多看一集动画", 3);
    const wish = state().wishes.wishes[0]!;
    lightOn(1);
    lightOn(2);
    assert.equal(state().wishes.balance, 3);
    assert.equal(state().requestWish(wish.id), null);
    assert.equal(state().wishes.balance, 0);
    state().declineWish(state().wishes.pending[0]!.id, "这周末就去");
    assert.equal(state().wishes.balance, 3);
    assert.equal(state().wishes.pending.length, 0);
    assert.equal(state().wishes.parentNote, "这周末就去");
  });

  it("每周次数、暂停、改价、清空走 store", () => {
    lightByPractice();
    state().addWish("多看一集动画", 3);
    const wish = state().wishes.wishes[0]!;
    state().setPausedWishes(true);
    assert.match(state().requestWish(wish.id) ?? "", /暂停/);
    state().setPausedWishes(false);
    // 余额 1 不够：改价到 3 也不行，验证改价本身生效
    state().setWishPrice(wish.id, 5);
    assert.equal(state().wishes.wishes[0]!.price, 5);
    state().setWishPrice(wish.id, 3);
    assert.equal(state().wishes.wishes[0]!.price, 3);
    // 清空退回冻结余额：先攒够再申请再清空
    lightOn(1);
    lightOn(2);
    assert.equal(state().requestWish(wish.id), null);
    assert.equal(state().wishes.balance, 0);
    state().clearWishes();
    assert.equal(state().wishes.balance, 3);
    assert.deepEqual(state().wishes.wishes, []);
    assert.deepEqual(state().wishes.pending, []);
    // 每周次数与口令
    state().setWeeklyLimit(2);
    assert.equal(state().wishes.weeklyLimit, 2);
    state().setWeeklyLimit(99);
    assert.equal(state().wishes.weeklyLimit, 2);
    state().setWishPin("123");
    assert.equal(state().wishes.pin, "");
    state().setWishPin("2580");
    assert.equal(state().wishes.pin, "2580");
  });

  it("愿望券进存档：hydrate 后保留，旧存档没有 wishes 时为空", () => {
    lightByPractice();
    state().addWish("多看一集动画", 3);
    state().setWishPin("2580");
    state().hydrate();
    assert.equal(state().wishes.balance, 1);
    assert.equal(state().wishes.wishes.length, 1);
    assert.equal(state().wishes.pin, "2580");
    const raw = JSON.parse(storage.get(SAVE_KEY)!);
    delete raw.wishes;
    storage.set(SAVE_KEY, JSON.stringify(raw));
    state().hydrate();
    assert.equal(state().wishes.balance, 0);
    assert.deepEqual(state().wishes.wishes, []);
    assert.equal(state().wishes.pin, "");
    // 灯笼本身不受影响
    assert.equal(state().lantern.total, 1);
  });
});
