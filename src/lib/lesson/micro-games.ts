/**
 * 微闯关小游戏（v0.24.0）：凑十配对、数位拼一拼、切分数。
 *
 * 每款每天最多玩 3 轮，每轮 3 道小任务，60 秒软计时：到点只说
 * 「做到这里就很好」，不判失败、不扣分。做完一轮按 3 道题走同一条
 * 小灯笼记分路径（见 store/math.ts 的 recordMicroGameRound），
 * 不发星星、不进错题本。
 *
 * 每天玩了几轮存在自己独立的 localStorage 键里，不碰 save.ts。
 * 形状不对就按空处理，不让坏数据卡住游戏。
 *
 * 郑州全览文化传媒有限公司 保留所有权利（All Rights Reserved）
 */

import type { Rng } from "../math/rng.ts";

/** 每天每款最多玩的轮数。 */
export const MICRO_GAME_DAILY_LIMIT = 3;
/** 每轮算几道题（进小灯笼计数）。 */
export const MICRO_GAME_QUESTIONS_PER_ROUND = 3;
/** 每轮软计时：60 秒。 */
export const MICRO_GAME_ROUND_SECONDS = 60;
export const MICRO_GAME_ROUND_MS = MICRO_GAME_ROUND_SECONDS * 1000;
/** 每天玩了几轮的存储键（独立于复习存档 save.ts）。 */
export const MICRO_GAME_STORAGE_KEY = "kaiqiao-micro-games-v1";

export type MicroGameId = "make-ten-pair" | "place-value" | "cut-fraction";

export const MICRO_GAME_IDS: MicroGameId[] = ["make-ten-pair", "place-value", "cut-fraction"];

export type MicroGameMeta = {
  id: MicroGameId;
  /** 按钮和标题上写的名字。 */
  title: string;
  /** 玩法一句话，小学生能听懂。 */
  intro: string;
  /** 绑定的自有知识点 id。 */
  topicIds: string[];
};

export const MICRO_GAMES: Record<MicroGameId, MicroGameMeta> = {
  "make-ten-pair": {
    id: "make-ten-pair",
    title: "凑十配对",
    intro: "把圆片拖进十格框，凑满 10。",
    topicIds: ["own_g1_032", "own_g1_033", "own_g1_034"],
  },
  "place-value": {
    id: "place-value",
    title: "数位拼一拼",
    intro: "看百位、十位和个位，选出它们组成的数。",
    topicIds: ["own_g2_065"],
  },
  "cut-fraction": {
    id: "cut-fraction",
    title: "切分数",
    intro: "把蛋糕平均切开，拿一块放到盘子里。",
    topicIds: ["own_g3_037", "own_g3_039"],
  },
};

/** 某个知识点有没有对应的微闯关；没有返回 null。 */
export function gameForTopic(topicId: string): MicroGameId | null {
  for (const id of MICRO_GAME_IDS) {
    if (MICRO_GAMES[id].topicIds.includes(topicId)) return id;
  }
  return null;
}

// ———————————— 每天玩了几轮 ————————————

export type MicroGameRounds = {
  date: string;
  rounds: Partial<Record<MicroGameId, number>>;
};

export function emptyMicroGameRounds(date: string): MicroGameRounds {
  return { date, rounds: {} };
}

function isStamp(x: unknown): x is string {
  if (typeof x !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(x)) return false;
  const date = new Date(`${x}T12:00:00Z`);
  return !Number.isNaN(+date) && date.toISOString().slice(0, 10) === x;
}

/** 严格校验：形状不对返回 null，调用方按空处理。 */
export function parseMicroGameRounds(value: unknown): MicroGameRounds | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const v = value as Record<string, unknown>;
  if (!isStamp(v.date)) return null;
  if (!v.rounds || typeof v.rounds !== "object" || Array.isArray(v.rounds)) return null;
  const rounds: Partial<Record<MicroGameId, number>> = {};
  for (const [k, n] of Object.entries(v.rounds as Record<string, unknown>)) {
    if (!MICRO_GAME_IDS.includes(k as MicroGameId)) return null;
    if (typeof n !== "number" || !Number.isSafeInteger(n) || n < 0 || n > MICRO_GAME_DAILY_LIMIT) return null;
    rounds[k as MicroGameId] = n;
  }
  return { date: v.date as string, rounds };
}

type StorageLike = Pick<Storage, "getItem" | "setItem">;

export function loadMicroGameRounds(storage: StorageLike | undefined | null, today: string): MicroGameRounds {
  if (!storage) return emptyMicroGameRounds(today);
  let raw: string | null = null;
  try { raw = storage.getItem(MICRO_GAME_STORAGE_KEY); } catch { return emptyMicroGameRounds(today); }
  if (!raw) return emptyMicroGameRounds(today);
  let json: unknown;
  try { json = JSON.parse(raw); } catch { return emptyMicroGameRounds(today); }
  return parseMicroGameRounds(json) ?? emptyMicroGameRounds(today);
}

export function saveMicroGameRounds(storage: StorageLike | undefined | null, state: MicroGameRounds): void {
  if (!storage) return;
  try { storage.setItem(MICRO_GAME_STORAGE_KEY, JSON.stringify(state)); } catch { /* 存不下也不卡住游戏 */ }
}

/** 今天这款已经玩了几轮（日期对不上就是新的一天，按 0 算）。 */
export function roundsPlayedToday(state: MicroGameRounds, gameId: MicroGameId, today: string): number {
  if (state.date !== today) return 0;
  return state.rounds[gameId] ?? 0;
}

export function roundsLeftToday(state: MicroGameRounds, gameId: MicroGameId, today: string): number {
  return Math.max(0, MICRO_GAME_DAILY_LIMIT - roundsPlayedToday(state, gameId, today));
}

export function canPlayToday(state: MicroGameRounds, gameId: MicroGameId, today: string): boolean {
  return roundsLeftToday(state, gameId, today) > 0;
}

/** 记一轮已玩（开局就记，超时、提前退出也算一轮）。跨天从 0 重新记。 */
export function recordRoundPlayed(state: MicroGameRounds, gameId: MicroGameId, today: string): MicroGameRounds {
  const base = state.date === today ? state : emptyMicroGameRounds(today);
  const played = Math.min(MICRO_GAME_DAILY_LIMIT, (base.rounds[gameId] ?? 0) + 1);
  return { date: today, rounds: { ...base.rounds, [gameId]: played } };
}

// ———————————— 每轮 3 道小任务 ————————————

export type MakeTenTask = { kind: "make-ten"; a: number; need: number };

export type FractionCutTask = { kind: "cut"; parts: number; take: 1 };
export type FractionCompareTask = {
  kind: "compare";
  left: { parts: number; shaded: 1 };
  right: { parts: number; shaded: 1 };
  bigger: "left" | "right";
};
export type FractionTask = FractionCutTask | FractionCompareTask;

/** 凑十配对：3 道题，十格框里先放 a 个红圆片，再拖 need 个蓝圆片凑满 10。 */
export function newMakeTenTasks(rng: Rng): MakeTenTask[] {
  return rng.shuffle([5, 6, 7, 8, 9]).slice(0, MICRO_GAME_QUESTIONS_PER_ROUND).map((a) => ({ kind: "make-ten" as const, a, need: 10 - a }));
}

/** 切分数：先切 1/2，再切 1/几，最后比一比 1/几和 1/几谁大（进阶：分数的大小比较）。 */
export function newFractionTasks(rng: Rng): FractionTask[] {
  const second = rng.pick([3, 4, 6, 8] as const);
  const pairs: [number, number][] = [[2, 3], [2, 4], [3, 4], [3, 6], [4, 6]];
  const [p, q] = rng.pick(pairs);
  const leftBigger = rng.chance(0.5);
  const compare: FractionCompareTask = leftBigger
    ? { kind: "compare", left: { parts: p, shaded: 1 }, right: { parts: q, shaded: 1 }, bigger: "left" }
    : { kind: "compare", left: { parts: q, shaded: 1 }, right: { parts: p, shaded: 1 }, bigger: "right" };
  return [
    { kind: "cut", parts: 2, take: 1 },
    { kind: "cut", parts: second, take: 1 },
    compare,
  ];
}

export type PlaceValueTask = {
  kind: "place";
  digits: [number, number, number];
  answer: number;
  options: number[];
};

/** 一轮分别练习没有 0、中间有 0 和末尾有 0 的三位数。 */
export function newPlaceValueTasks(rng: Rng): PlaceValueTask[] {
  return [null, 1, 2].map((zero) => {
    const [a, b, c] = rng.shuffle([1, 2, 3, 4, 5, 6, 7, 8, 9]);
    const tens = zero === 1 ? 0 : b;
    const ones = zero === 2 ? 0 : c;
    const answer = a * 100 + tens * 10 + ones;
    return {
      kind: "place",
      digits: [a, tens, ones],
      answer,
      options: rng.shuffle([answer, a * 100 + ones * 10 + tens, (tens || ones) * 100 + a * 10]),
    };
  });
}

export function newMicroGameTasks(gameId: MicroGameId, rng: Rng) {
  switch (gameId) {
    case "make-ten-pair": return newMakeTenTasks(rng);
    case "place-value": return newPlaceValueTasks(rng);
    case "cut-fraction": return newFractionTasks(rng);
  }
}

// ———————————— 60 秒软计时 ————————————

/** 还剩多少毫秒（到点为 0，不会变负）。 */
export function microGameRemainMs(startedAtMs: number, nowMs: number): number {
  return Math.max(0, MICRO_GAME_ROUND_MS - (nowMs - startedAtMs));
}

export function microGameTimeUp(startedAtMs: number, nowMs: number): boolean {
  return microGameRemainMs(startedAtMs, nowMs) <= 0;
}
