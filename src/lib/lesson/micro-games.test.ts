import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { mulberry32 } from "../math/rng.ts";
import {
  MICRO_GAME_DAILY_LIMIT,
  MICRO_GAME_QUESTIONS_PER_ROUND,
  MICRO_GAME_ROUND_MS,
  MICRO_GAME_STORAGE_KEY,
  canPlayToday,
  emptyMicroGameRounds,
  gameForTopic,
  loadMicroGameRounds,
  microGameRemainMs,
  microGameTimeUp,
  newFractionTasks,
  newMakeTenTasks,
  newPlaceValueTasks,
  parseMicroGameRounds,
  recordRoundPlayed,
  roundsLeftToday,
  roundsPlayedToday,
  saveMicroGameRounds,
} from "./micro-games.ts";

function fakeStorage() {
  const map = new Map<string, string>();
  return {
    map,
    getItem: (key: string) => map.get(key) ?? null,
    setItem: (key: string, value: string) => { map.set(key, value); },
  };
}

describe("微闯关：知识点绑定", () => {
  it("凑十法三点都绑凑十配对，分数两点都绑切分数", () => {
    assert.equal(gameForTopic("own_g1_032"), "make-ten-pair");
    assert.equal(gameForTopic("own_g1_033"), "make-ten-pair");
    assert.equal(gameForTopic("own_g1_034"), "make-ten-pair");
    assert.equal(gameForTopic("own_g3_037"), "cut-fraction");
    assert.equal(gameForTopic("own_g3_039"), "cut-fraction");
    assert.equal(gameForTopic("own_g1_001"), null);
    assert.equal(gameForTopic(""), null);
  });
});

describe("微闯关：每天 3 轮持久化", () => {
  const today = "2026-12-02";
  it("空存储按 0 轮算，能玩 3 轮", () => {
    const s = loadMicroGameRounds(fakeStorage(), today);
    assert.equal(roundsPlayedToday(s, "make-ten-pair", today), 0);
    assert.equal(roundsLeftToday(s, "make-ten-pair", today), 3);
    assert.equal(canPlayToday(s, "make-ten-pair", today), true);
  });
  it("记一轮就少一轮，记满 3 轮就不能再玩", () => {
    let s = emptyMicroGameRounds(today);
    for (let i = 0; i < 3; i += 1) {
      s = recordRoundPlayed(s, "make-ten-pair", today);
      assert.equal(roundsPlayedToday(s, "make-ten-pair", today), i + 1);
    }
    assert.equal(canPlayToday(s, "make-ten-pair", today), false);
    assert.equal(roundsLeftToday(s, "make-ten-pair", today), 0);
    // 再记也不超过 3 轮
    s = recordRoundPlayed(s, "make-ten-pair", today);
    assert.equal(roundsPlayedToday(s, "make-ten-pair", today), 3);
  });
  it("两款分开计数", () => {
    let s = recordRoundPlayed(emptyMicroGameRounds(today), "make-ten-pair", today);
    assert.equal(roundsPlayedToday(s, "cut-fraction", today), 0);
    assert.equal(canPlayToday(s, "cut-fraction", today), true);
  });
  it("跨天重置：昨天的轮数不带到今天", () => {
    let s = emptyMicroGameRounds("2026-12-01");
    s = recordRoundPlayed(recordRoundPlayed(s, "make-ten-pair", "2026-12-01"), "make-ten-pair", "2026-12-01");
    assert.equal(roundsPlayedToday(s, "make-ten-pair", today), 0);
    assert.equal(canPlayToday(s, "make-ten-pair", today), true);
    s = recordRoundPlayed(s, "make-ten-pair", today);
    assert.equal(s.date, today);
    assert.equal(roundsPlayedToday(s, "make-ten-pair", today), 1);
  });
  it("存取往返：写进存储再读出来轮数不变", () => {
    const storage = fakeStorage();
    let s = recordRoundPlayed(emptyMicroGameRounds(today), "cut-fraction", today);
    saveMicroGameRounds(storage, s);
    assert.equal(storage.map.get(MICRO_GAME_STORAGE_KEY), JSON.stringify(s));
    const back = loadMicroGameRounds(storage, today);
    assert.deepEqual(back, s);
  });
  it("形状不对按空处理：坏 JSON、错日期、未知款、轮数超限", () => {
    assert.equal(parseMicroGameRounds(null), null);
    assert.equal(parseMicroGameRounds("2026-12-02"), null);
    assert.equal(parseMicroGameRounds({ date: "2026-13-02", rounds: {} }), null);
    assert.equal(parseMicroGameRounds({ date: "2026-02-30", rounds: {} }), null);
    assert.equal(parseMicroGameRounds({ date: today, rounds: { "clock-game": 1 } }), null);
    assert.equal(parseMicroGameRounds({ date: today, rounds: { "make-ten-pair": 4 } }), null);
    assert.equal(parseMicroGameRounds({ date: today, rounds: { "make-ten-pair": -1 } }), null);
    assert.equal(parseMicroGameRounds({ date: today, rounds: { "make-ten-pair": 1.5 } }), null);
    assert.equal(parseMicroGameRounds({ date: today }), null);
    const storage = fakeStorage();
    storage.setItem(MICRO_GAME_STORAGE_KEY, "{不是 json");
    assert.deepEqual(loadMicroGameRounds(storage, today), emptyMicroGameRounds(today));
    storage.setItem(MICRO_GAME_STORAGE_KEY, JSON.stringify({ date: today, rounds: { "make-ten-pair": 99 } }));
    assert.deepEqual(loadMicroGameRounds(storage, today), emptyMicroGameRounds(today));
  });
  it("严格校验通过的形状原样读回", () => {
    assert.deepEqual(
      parseMicroGameRounds({ date: today, rounds: { "make-ten-pair": 2, "cut-fraction": 1 } }),
      { date: today, rounds: { "make-ten-pair": 2, "cut-fraction": 1 } },
    );
  });
});

describe("微闯关：每轮 3 道小任务", () => {
  it("每轮算 3 道题", () => {
    assert.equal(MICRO_GAME_QUESTIONS_PER_ROUND, 3);
    assert.equal(MICRO_GAME_DAILY_LIMIT, 3);
  });
  it("凑十配对：3 道题，a 在 5 到 9 之间，a 加 need 正好是 10", () => {
    for (let seed = 0; seed < 20; seed += 1) {
      const tasks = newMakeTenTasks(mulberry32(seed));
      assert.equal(tasks.length, 3);
      const seen = new Set<number>();
      for (const t of tasks) {
        assert.equal(t.kind, "make-ten");
        assert.ok(t.a >= 5 && t.a <= 9);
        assert.equal(t.a + t.need, 10);
        assert.ok(!seen.has(t.a));
        seen.add(t.a);
      }
    }
  });
  it("数位拼一拼：三种零的位置、答案唯一、选项不重复", () => {
    for (let seed = 0; seed < 100; seed++) {
      const tasks = newPlaceValueTasks(mulberry32(seed));
      assert.equal(tasks.length, 3);
      assert.deepEqual(tasks.map(task => task.digits.indexOf(0)), [-1, 1, 2]);
      for (const task of tasks) {
        const [hundreds, tens, ones] = task.digits;
        assert.equal(task.answer, 100 * hundreds + 10 * tens + ones);
        assert.equal(new Set(task.options).size, 3);
        assert.ok(task.options.every(n => n >= 100 && n < 1000));
        assert.equal(task.options.filter(n => n === task.answer).length, 1);
      }
    }
    assert.equal(gameForTopic("own_g2_065"), "place-value");
    const saved = { date: "2026-12-03", rounds: { "place-value": 2 } };
    assert.deepEqual(parseMicroGameRounds(saved), saved);
  });
  it("切分数：先切 1/2，再切 1/几，最后比大小；比大小两边不一样大", () => {
    for (let seed = 0; seed < 20; seed += 1) {
      const tasks = newFractionTasks(mulberry32(seed));
      assert.equal(tasks.length, 3);
      assert.deepEqual(tasks[0], { kind: "cut", parts: 2, take: 1 });
      assert.equal(tasks[1]!.kind, "cut");
      if (tasks[1]!.kind === "cut") {
        assert.ok([3, 4, 6, 8].includes(tasks[1]!.parts));
        assert.equal(tasks[1]!.take, 1);
      }
      const cmp = tasks[2]!;
      assert.equal(cmp.kind, "compare");
      if (cmp.kind === "compare") {
        assert.notEqual(cmp.left.parts, cmp.right.parts);
        // 分子都是 1，分母小的那块大
        const biggerParts = cmp.bigger === "left" ? cmp.left.parts : cmp.right.parts;
        const smallerParts = cmp.bigger === "left" ? cmp.right.parts : cmp.left.parts;
        assert.ok(biggerParts < smallerParts);
      }
    }
  });
});

describe("微闯关：60 秒软计时", () => {
  it("开始剩 60 秒，到点为 0，不会变负", () => {
    assert.equal(microGameRemainMs(1000, 1000), MICRO_GAME_ROUND_MS);
    assert.equal(microGameRemainMs(1000, 1000 + 30_000), 30_000);
    assert.equal(microGameRemainMs(1000, 1000 + 60_000), 0);
    assert.equal(microGameRemainMs(1000, 1000 + 90_000), 0);
  });
  it("59.9 秒没到点，60 秒整到点", () => {
    assert.equal(microGameTimeUp(0, 59_900), false);
    assert.equal(microGameTimeUp(0, 60_000), true);
  });
});
