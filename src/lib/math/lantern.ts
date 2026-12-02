import { shiftStamp } from "./progress.ts";

/**
 * 小灯笼打卡（V1 ①）：每天提交 10 道题，或把错题本里 3 道原题重做答对，
 * 就点亮当日灯笼。按努力算，不按正确率算；当天再做不加灯。
 * 所有日期都用 todayStamp() 的北京时间日期（yyyy-mm-dd）。
 */
export const LANTERN_DAILY_TARGET = 10;
export const LANTERN_WRONG_TARGET = 3;
/** 少于 1.5 秒的秒答，每天最多算 3 道进 10 题。 */
export const LANTERN_FAST_MS = 1500;
export const LANTERN_FAST_CAP = 3;
/** 点亮记录只保留最近 120 天；灯笼盒最多留 10 条。 */
export const LANTERN_KEEP_DAYS = 120;
export const LANTERN_BOX_LIMIT = 10;

export type LanternDay = {
  date: string;
  counted: number;
  fast: number;
  wrongFixed: number;
  wrongAtDayStart: number;
  lit: boolean;
  /** 21:00 之后点亮：不播庆祝动画，只提示早点休息。 */
  litAfter21: boolean;
};

export type LanternState = {
  /** 已点亮的日期。 */
  lit: Record<string, true>;
  /** 累计点亮，永不减。 */
  total: number;
  /** 当前灯笼串（连续点亮天数）。 */
  streak: number;
  /** 灯笼盒：断掉的灯笼串长度，最新在前。 */
  box: number[];
  /** 手里护灯罩张数（0 或 1）。 */
  shield: number;
  /** 最近一次发罩那周的周一日期；空表示还没发过。 */
  shieldWeek: string;
  /** 家长定的每周固定休息日：0=周日 … 6=周六，最多 2 个。 */
  restDays: number[];
  today: LanternDay;
  /** 最近一次用罩守住串的日期；空表示没有。 */
  shieldUsedOn: string;
};

export function emptyLantern(): LanternState {
  return {
    lit: {}, total: 0, streak: 0, box: [], shield: 0, shieldWeek: "", restDays: [],
    today: { date: "", counted: 0, fast: 0, wrongFixed: 0, wrongAtDayStart: 0, lit: false, litAfter21: false },
    shieldUsedOn: "",
  };
}

export function weekdayOf(stamp: string): number {
  const [y, m, d] = stamp.split("-").map(Number);
  return new Date(y ?? 2026, (m ?? 1) - 1, d ?? 1).getDay();
}

/** 所在周的周一日期。 */
export function weekMondayStamp(stamp: string): string {
  return shiftStamp(stamp, -((weekdayOf(stamp) + 6) % 7));
}

function daysBetween(a: string, b: string): number {
  return Math.round((Date.parse(`${b}T12:00:00Z`) - Date.parse(`${a}T12:00:00Z`)) / 86400000);
}

function freshDay(date: string, wrongTotal: number): LanternDay {
  return { date, counted: 0, fast: 0, wrongFixed: 0, wrongAtDayStart: wrongTotal, lit: false, litAfter21: false };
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

/** 严格校验：形状不对返回 null。旧存档没有 lantern 字段时由调用方保留本机原样（即空灯笼）。 */
export function validLantern(value: unknown): LanternState | null {
  if (!rec(value)) return null;
  if (!rec(value.lit) || Object.keys(value.lit).length > 366) return null;
  for (const [k, v] of Object.entries(value.lit)) if (!isStamp(k) || k === "" || v !== true) return null;
  if (!count(value.total, 100000) || !count(value.streak, 10000)) return null;
  if (!Array.isArray(value.box) || value.box.length > LANTERN_BOX_LIMIT
    || !value.box.every((n) => count(n, 10000) && n >= 1)) return null;
  if (value.shield !== 0 && value.shield !== 1) return null;
  if (!isStamp(value.shieldWeek) || !isStamp(value.shieldUsedOn)) return null;
  if (!Array.isArray(value.restDays) || value.restDays.length > 2
    || !value.restDays.every((d) => Number.isInteger(d) && d >= 0 && d <= 6)
    || new Set(value.restDays).size !== value.restDays.length) return null;
  const t = value.today;
  if (!rec(t) || !isStamp(t.date) || !count(t.counted, 1000) || !count(t.fast, 1000)
    || !count(t.wrongFixed, 1000) || !count(t.wrongAtDayStart, 40)
    || typeof t.lit !== "boolean" || typeof t.litAfter21 !== "boolean") return null;
  return {
    lit: { ...value.lit } as Record<string, true>,
    total: value.total, streak: value.streak, box: [...value.box],
    shield: value.shield, shieldWeek: value.shieldWeek as string,
    restDays: [...(value.restDays as number[])].sort((a, b) => a - b),
    today: {
      date: t.date as string, counted: t.counted as number, fast: t.fast as number,
      wrongFixed: t.wrongFixed as number, wrongAtDayStart: t.wrongAtDayStart as number,
      lit: t.lit as boolean, litAfter21: t.litAfter21 as boolean,
    },
    shieldUsedOn: value.shieldUsedOn as string,
  };
}

/**
 * 翻日结算：把上次记录的日期到今天之间的每一天过一遍。
 * 某天没点亮时：休息日跳过；有罩就耗一张罩；都没用就断串（串长收进灯笼盒）。
 * 新的一周发一张罩，最多存 1 张。日期倒退（改了手机时间）时原样返回，不点亮、不发罩。
 */
export function rollover(state: LanternState, today: string, now: Date, wrongTotal: number): LanternState {
  void now;
  if (!state.today.date) {
    const monday = weekMondayStamp(today);
    return { ...state, shield: 1, shieldWeek: monday, today: freshDay(today, wrongTotal) };
  }
  if (today < state.today.date) return state;
  if (today === state.today.date) return state;
  let next: LanternState = { ...state, lit: { ...state.lit }, box: [...state.box] };
  const gap = daysBetween(state.today.date, today);
  if (gap > 366) {
    // 隔太久没来：串只断一次，罩只耗一张。
    if (next.streak > 0) { next.box = [next.streak, ...next.box].slice(0, LANTERN_BOX_LIMIT); next.streak = 0; }
    if (next.shield === 1) { next.shield = 0; next.shieldUsedOn = shiftStamp(today, -1); }
  } else {
    for (let d = shiftStamp(state.today.date, 1); d < today; d = shiftStamp(d, 1)) {
      if (next.lit[d]) continue;
      if (next.restDays.includes(weekdayOf(d))) continue;
      if (next.shield === 1) { next.shield = 0; next.shieldUsedOn = d; continue; }
      if (next.streak > 0) { next.box = [next.streak, ...next.box].slice(0, LANTERN_BOX_LIMIT); next.streak = 0; }
    }
  }
  const oldest = shiftStamp(today, -(LANTERN_KEEP_DAYS - 1));
  for (const k of Object.keys(next.lit)) if (k < oldest) delete next.lit[k];
  const monday = weekMondayStamp(today);
  if (next.shieldWeek !== monday) { next.shield = 1; next.shieldWeek = monday; }
  next = { ...next, today: freshDay(today, wrongTotal) };
  return next;
}

/**
 * 记一次提交。ms 是这道题从出题到提交的毫秒数（秒答每天最多算 3 道）。
 * wrongFixed 表示这次答对的是错题本原题（review 会话里 fromWrong 的题）。
 * 点亮后返回 litNow，调用方据此播庆祝（21:00 后只给文字提示）。
 */
export function recordAnswer(
  state: LanternState,
  input: { today: string; now: Date; ms: number; wrongFixed: boolean; wrongTotal: number },
): { state: LanternState; litNow: boolean } {
  const rolled = rollover(state, input.today, input.now, input.wrongTotal);
  if (rolled.today.date !== input.today) return { state, litNow: false };
  if (rolled.today.lit) return { state: rolled, litNow: false };
  const t = { ...rolled.today };
  if (input.ms < LANTERN_FAST_MS) {
    if (t.fast < LANTERN_FAST_CAP) { t.fast += 1; t.counted += 1; }
  } else {
    t.counted += 1;
  }
  if (input.wrongFixed) t.wrongFixed += 1;
  const lightByCount = t.counted >= LANTERN_DAILY_TARGET;
  const lightByWrong = t.wrongFixed >= LANTERN_WRONG_TARGET
    || (t.wrongAtDayStart > 0 && t.wrongAtDayStart < LANTERN_WRONG_TARGET && t.wrongFixed >= t.wrongAtDayStart);
  if (!lightByCount && !lightByWrong) return { state: { ...rolled, today: t }, litNow: false };
  t.lit = true;
  t.litAfter21 = input.now.getHours() >= 21;
  return {
    state: { ...rolled, today: t, lit: { ...rolled.lit, [input.today]: true }, total: rolled.total + 1, streak: rolled.streak + 1 },
    litNow: true,
  };
}

/** 本周已点亮几盏（周一到周日）。 */
export function weekLitCount(state: LanternState, today: string): number {
  const monday = weekMondayStamp(today);
  let n = 0;
  for (let i = 0; i < 7; i += 1) if (state.lit[shiftStamp(monday, i)]) n += 1;
  return n;
}

const WEEK_LABELS = ["一", "二", "三", "四", "五", "六", "日"];

export function weekDays(state: LanternState, today: string): { stamp: string; lit: boolean; isToday: boolean; isRest: boolean; label: string }[] {
  const monday = weekMondayStamp(today);
  return Array.from({ length: 7 }, (_, i) => {
    const stamp = shiftStamp(monday, i);
    return { stamp, lit: !!state.lit[stamp], isToday: stamp === today, isRest: state.restDays.includes(weekdayOf(stamp)), label: WEEK_LABELS[i]! };
  });
}

/** 首页卡片用的派生数据。state.today 不是今天时按“今天还没开始”显示。 */
export function lanternView(state: LanternState, today: string, now: Date) {
  const t = state.today.date === today ? state.today : freshDay(today, 0);
  return {
    weekLit: weekLitCount(state, today),
    total: state.total,
    streak: state.streak,
    shield: state.shield,
    litToday: t.lit,
    litAfter21: t.litAfter21,
    countedToday: t.counted,
    remainingToday: Math.max(0, LANTERN_DAILY_TARGET - t.counted),
    wrongFixedToday: t.wrongFixed,
    restToday: state.restDays.includes(weekdayOf(today)),
    shieldUsedYesterday: state.shieldUsedOn === shiftStamp(today, -1),
    boxLatest: state.box[0] ?? null,
    boxCount: state.box.length,
    weekDays: weekDays(state, today),
    hour: now.getHours(),
  };
}

/** 家长设每周固定休息日：最多 2 天。形状不对就抛错，不写入。 */
export function setRestDays(state: LanternState, days: number[]): LanternState {
  if (days.length > 2 || new Set(days).size !== days.length
    || days.some((d) => !Number.isInteger(d) || d < 0 || d > 6)) {
    throw new Error("休息日最多 2 天，请选择周一到周日。");
  }
  return { ...state, restDays: [...days].sort((a, b) => a - b) };
}
