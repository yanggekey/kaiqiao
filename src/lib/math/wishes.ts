// 郑州全览文化传媒有限公司 保留所有权利（All Rights Reserved）

import { weekMondayStamp } from "./lantern.ts";
import { mulberry32, randomRng, type Rng } from "./rng.ts";

/**
 * 亲子愿望兑换券（V1）：孩子每天点亮小灯笼攒一盏「可兑换灯」，
 * 家长写愿望、定价格，孩子申请后由家长确认才真正扣灯。
 * 只存本机，不上传、不分享、不收集孩子姓名；不做商城、不发实物、不收地址。
 * 平台不承诺兑现，兑现由家长决定。
 * 这是防孩子误进家长区的门，不是真正的安全边界：口令与大人题都存在本机，
 * 懂行的孩子或拿到设备的人仍能绕过，请家长不要在这里放真正重要的信息。
 */

export const WISH_PRICES = [3, 5, 7, 14] as const;
export const WISH_MAX = 6;
export const WISH_TEXT_MAX = 12;
export const WEEKLY_REDEEM_DEFAULT = 1;
export const WEEKLY_REDEEM_MAX = 7;
export const PARENT_NOTE_MAX = 60;

export type WishPrice = (typeof WISH_PRICES)[number];

export type Wish = {
  id: string;
  text: string;
  price: WishPrice;
  createdAt: number;
};

/** 待确认券：申请时冻结相应余额，价格按冻结时结算，改价只对新申请生效。 */
export type PendingWish = {
  id: string;
  wishId: string;
  text: string;
  price: WishPrice;
  requestedAt: number;
};

export type WishState = {
  /** 可兑换灯：每点亮一次小灯笼 +1，与累计点亮分开记。 */
  balance: number;
  wishes: Wish[];
  pending: PendingWish[];
  /** 暂停全部：暂停期间孩子不能申请。 */
  paused: boolean;
  /** 每周最多兑换次数（自然周，周一到周日），默认 1。 */
  weeklyLimit: number;
  /** 本周已兑现次数。 */
  redeemedThisWeek: number;
  /** redeemedThisWeek 所属周的周一日期；空表示本周还没兑现过。 */
  redeemedWeek: string;
  /** 家长区 4 位数字口令；空表示还没设置。 */
  pin: string;
  /** 家长点「这次先不」时留给孩子的一句话；空表示没有。 */
  parentNote: string;
  parentNoteAt: number;
};

export function emptyWishes(): WishState {
  return {
    balance: 0, wishes: [], pending: [], paused: false,
    weeklyLimit: WEEKLY_REDEEM_DEFAULT, redeemedThisWeek: 0, redeemedWeek: "",
    pin: "", parentNote: "", parentNoteAt: 0,
  };
}

let idCounter = 0;
function newId(prefix: string): string {
  idCounter += 1;
  return `${prefix}${Date.now().toString(36)}${idCounter.toString(36)}${Math.floor(Math.random() * 1296).toString(36)}`;
}

function isStamp(x: unknown): x is string {
  if (x === "") return true;
  if (typeof x !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(x)) return false;
  const date = new Date(`${x}T12:00:00Z`);
  return !Number.isNaN(+date) && date.toISOString().slice(0, 10) === x;
}
function count(x: unknown, max = Number.MAX_SAFE_INTEGER): x is number {
  return typeof x === "number" && Number.isSafeInteger(x) && x >= 0 && x <= max;
}
function rec(x: unknown): x is Record<string, unknown> {
  return !!x && typeof x === "object" && !Array.isArray(x);
}
function isPrice(x: unknown): x is WishPrice {
  return typeof x === "number" && (WISH_PRICES as readonly number[]).includes(x);
}
function isId(x: unknown): x is string {
  return typeof x === "string" && x.length > 0 && x.length <= 40;
}

/** 严格校验：形状不对返回 null。旧存档没有 wishes 字段时由调用方按空处理。 */
export function validWishes(value: unknown): WishState | null {
  if (!rec(value)) return null;
  if (!count(value.balance, 100000)) return null;
  if (!Array.isArray(value.wishes) || value.wishes.length > WISH_MAX) return null;
  if (!Array.isArray(value.pending) || value.pending.length > WISH_MAX) return null;
  if (typeof value.paused !== "boolean") return null;
  if (!count(value.weeklyLimit, WEEKLY_REDEEM_MAX)) return null;
  if (!count(value.redeemedThisWeek, 100)) return null;
  if (!isStamp(value.redeemedWeek)) return null;
  if (typeof value.pin !== "string" || (value.pin !== "" && !/^\d{4}$/.test(value.pin))) return null;
  if (typeof value.parentNote !== "string" || value.parentNote.length > PARENT_NOTE_MAX) return null;
  if (!count(value.parentNoteAt)) return null;
  const wishIds = new Set<string>();
  const wishes: Wish[] = [];
  for (const w of value.wishes) {
    if (!rec(w) || !isId(w.id) || wishIds.has(w.id) || typeof w.text !== "string"
      || w.text.trim().length < 1 || w.text.length > WISH_TEXT_MAX || !isPrice(w.price) || !count(w.createdAt)) return null;
    wishIds.add(w.id);
    wishes.push({ id: w.id, text: w.text, price: w.price, createdAt: w.createdAt });
  }
  const pendingIds = new Set<string>();
  const pending: PendingWish[] = [];
  for (const p of value.pending) {
    if (!rec(p) || !isId(p.id) || pendingIds.has(p.id) || !isId(p.wishId)
      || typeof p.text !== "string" || p.text.trim().length < 1 || p.text.length > WISH_TEXT_MAX
      || !isPrice(p.price) || !count(p.requestedAt)) return null;
    pendingIds.add(p.id);
    pending.push({ id: p.id, wishId: p.wishId, text: p.text, price: p.price, requestedAt: p.requestedAt });
  }
  return {
    balance: value.balance, wishes, pending, paused: value.paused,
    weeklyLimit: value.weeklyLimit, redeemedThisWeek: value.redeemedThisWeek,
    redeemedWeek: value.redeemedWeek as string, pin: value.pin,
    parentNote: value.parentNote, parentNoteAt: value.parentNoteAt,
  };
}

/** 本周已兑现几次（自然周，周一到周日）。 */
export function weeklyRedeemed(state: WishState, today: string): number {
  return state.redeemedWeek === weekMondayStamp(today) ? state.redeemedThisWeek : 0;
}

/** 点亮一次小灯笼，可兑换灯 +1。 */
export function creditLantern(state: WishState): WishState {
  return { ...state, balance: state.balance + 1 };
}

/** 家长写愿望：最多 6 张，每张最多 12 个字，价格只能是 3/5/7/14。形状不对就抛错，不写入。 */
export function addWish(state: WishState, text: string, price: number): WishState {
  const trimmed = text.trim();
  if (trimmed.length < 1 || trimmed.length > WISH_TEXT_MAX) throw new Error(`愿望最多 ${WISH_TEXT_MAX} 个字。`);
  if (!isPrice(price)) throw new Error("价格只能是 3、5、7、14 盏灯。");
  if (state.wishes.length >= WISH_MAX) throw new Error(`愿望最多 ${WISH_MAX} 张，先兑现或清空再写新的。`);
  return { ...state, wishes: [...state.wishes, { id: newId("w"), text: trimmed, price, createdAt: Date.now() }] };
}

/** 改价只对新申请生效：已生成的待确认券按冻结时的价格结算。 */
export function setWishPrice(state: WishState, wishId: string, price: number): WishState {
  if (!isPrice(price)) throw new Error("价格只能是 3、5、7、14 盏灯。");
  if (!state.wishes.some((w) => w.id === wishId)) throw new Error("找不到这张愿望。");
  return { ...state, wishes: state.wishes.map((w) => (w.id === wishId ? { ...w, price } : w)) };
}

/**
 * 孩子申请一张愿望：生成待确认券，同时冻结相应余额。
 * 暂停期间、灯不够、本周已兑现到上限时都不能申请，抛错说明原因，不写入。
 */
export function requestWish(state: WishState, wishId: string, today: string): WishState {
  if (state.paused) throw new Error("家长按了暂停，这周先不换愿望。");
  const wish = state.wishes.find((w) => w.id === wishId);
  if (!wish) throw new Error("找不到这张愿望。");
  if (weeklyRedeemed(state, today) >= state.weeklyLimit) throw new Error("这周已经换过啦，下周再来。");
  if (state.balance < wish.price) throw new Error(`还差 ${wish.price - state.balance} 盏灯，点亮小灯笼再来。`);
  return {
    ...state,
    balance: state.balance - wish.price,
    pending: [...state.pending, { id: newId("p"), wishId: wish.id, text: wish.text, price: wish.price, requestedAt: Date.now() }],
  };
}

/**
 * 家长点「已兑现」：待确认券按冻结时的价格结算，余额已经在申请时冻结，
 * 这里只记一次本周兑现次数。已到本周上限时不能确认，抛错，不写入。
 */
export function confirmWish(state: WishState, pendingId: string, today: string): WishState {
  const pending = state.pending.find((p) => p.id === pendingId);
  if (!pending) throw new Error("找不到这张待确认的券。");
  const monday = weekMondayStamp(today);
  if (state.redeemedWeek === monday ? state.redeemedThisWeek >= state.weeklyLimit : state.weeklyLimit <= 0) {
    throw new Error("这周的兑换次数已经用完啦。");
  }
  return {
    ...state,
    pending: state.pending.filter((p) => p.id !== pendingId),
    redeemedWeek: monday,
    redeemedThisWeek: state.redeemedWeek === monday ? state.redeemedThisWeek + 1 : 1,
  };
}

/** 家长点「这次先不」：退回冻结的余额，可留一句话给孩子。 */
export function declineWish(state: WishState, pendingId: string, note = ""): WishState {
  const pending = state.pending.find((p) => p.id === pendingId);
  if (!pending) throw new Error("找不到这张待确认的券。");
  const trimmed = note.trim().slice(0, PARENT_NOTE_MAX);
  return {
    ...state,
    pending: state.pending.filter((p) => p.id !== pendingId),
    balance: state.balance + pending.price,
    parentNote: trimmed || state.parentNote,
    parentNoteAt: trimmed ? Date.now() : state.parentNoteAt,
  };
}

/** 每周最多兑换次数：0–7，默认 1。 */
export function setWeeklyLimit(state: WishState, limit: number): WishState {
  if (!Number.isInteger(limit) || limit < 0 || limit > WEEKLY_REDEEM_MAX) throw new Error("每周最多兑换 0–7 次。");
  return { ...state, weeklyLimit: limit };
}

/** 暂停全部：暂停期间孩子不能申请。 */
export function setPaused(state: WishState, paused: boolean): WishState {
  return { ...state, paused };
}

/** 清空：清掉全部愿望与待确认券，冻结的余额退回。 */
export function clearWishes(state: WishState): WishState {
  const frozen = state.pending.reduce((n, p) => n + p.price, 0);
  return { ...state, wishes: [], pending: [], balance: state.balance + frozen };
}

/** 设置家长区 4 位数字口令；空字符串表示清除口令。 */
export function setPin(state: WishState, pin: string): WishState {
  if (pin !== "" && !/^\d{4}$/.test(pin)) throw new Error("口令是 4 位数字。");
  return { ...state, pin };
}

export function checkPin(state: WishState, pin: string): boolean {
  return state.pin !== "" && state.pin === pin;
}

/** 大人题：每次现出一道成年人水平的算术题。seed 只用于测试，平时随机出题。 */
export type AdultQuestion = { text: string; answer: number };
export function makeAdultQuestion(rng: Rng = randomRng(), seed?: number): AdultQuestion {
  const r = seed === undefined ? rng : mulberry32(seed);
  const kind = r.pick(["mul", "add", "sub", "div"] as const);
  if (kind === "mul") {
    const a = r.int(12, 99);
    const b = r.int(2, 9);
    return { text: `${a} × ${b} = ？`, answer: a * b };
  }
  if (kind === "add") {
    const a = r.int(12, 99);
    const b = r.int(12, 99);
    return { text: `${a} + ${b} = ？`, answer: a + b };
  }
  if (kind === "sub") {
    const a = r.int(100, 999);
    const b = r.int(12, 99);
    return { text: `${a} - ${b} = ？`, answer: a - b };
  }
  const b = r.int(2, 9);
  const q = r.int(11, 99);
  const a = b * q;
  return { text: `${a} ÷ ${b} = ？`, answer: q };
}
