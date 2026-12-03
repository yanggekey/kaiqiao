import { entryGrade } from "../lib/math/entry-grade.ts";
import { REVIEW_CONTENT_KEY, REVIEW_SCHEDULE_KEY, emptyReview, exposeReview, enqueueReview, dueReviews, finishReview, parseReview, reviewId, linkGroup, type ReviewData } from "../lib/math/review.ts";
import { unitById } from "../lib/math/units.ts";
import { recordActivity } from "../lib/activity.ts";
import { create } from "zustand";
import { CHAPTERS, DAILY_COUNT, DRILL_COUNT, QUESTIONS_PER_LEVEL, SPRINT_COUNT, SPRINT_SECONDS } from "../lib/math/chapters.ts";
import { isCorrect, starsFor } from "../lib/math/grade.ts";
import {
  makeDailySet,
  makeLevelSet,
  makeMixedSet,
  makeSimilar,
  makeReviewSet,
} from "../lib/math/generate.ts";
import {
  isLevelUnlocked,
  shiftStamp,
  starKey,
  todayStamp,
  unlockedChapterIds,
} from "../lib/math/progress.ts";
import { randomRng } from "../lib/math/rng.ts";
import { composeQuestions, makeRetrySet, sortWrong, type ComposeConfig } from "../lib/math/compose.ts";
import { SKILL_DRILL, inferSkill, isSkillId, touchSkill, type SkillId } from "../lib/math/skills.ts";
import type { AnswerLog, Grade, PlayKind, Question, Screen, WrongItem } from "../lib/math/types.ts";

import { ACTIVITY_KEY, activityForBackup } from "../lib/activity.ts";
import { CLASS_LOG_KEY, classLogForBackup } from "../lib/lesson/class-log.ts";
import { recordAnswer, rollover, setRestDays as setLanternRestDays, type LanternState } from "../lib/math/lantern.ts";
import { MICRO_GAME_QUESTIONS_PER_ROUND } from "../lib/lesson/micro-games.ts";
import {
  addWish as addWishToState, clearWishes as clearWishesState, confirmWish as confirmWishState,
  creditLantern as creditLanternWishes, declineWish as declineWishState, requestWish as requestWishState,
  setPaused as setPausedWishesState, setPin as setPinState, setWeeklyLimit as setWeeklyLimitState,
  setWishPrice as setWishPriceState,
} from "../lib/math/wishes.ts";
import { SAVE_KEY, SAVE_VERSION, TOPUP_KEY, UNREADABLE_KEY, emptyPersist, parseSave, parseTopup, salvageSave, type BackupExtras, type PersistShape } from "../lib/math/save.ts";
import { safeLocalStorage } from "../lib/safe-storage.ts";

type Session = {
  kind: PlayKind;
  dueReview?: boolean;
  chapterId?: string;
  unitId?: string;
  assessment?: boolean;
  advanced?: boolean;
  level?: number;
  questions: Question[];
  index: number;
  combo: number;
  maxCombo: number;
  logs: AnswerLog[];
  shownAt: number;
  startedAt: number;
  feedback: null | { ok: boolean; given: string };
  retried: boolean;
  skill?: SkillId;
  /** 自选组卷的设置：结算页“再来一份”按同样设置重新出题。 */
  custom?: ComposeConfig;
};

type Duel = {
  remain: number;
  npcScore: number;
  npcAcc: number;
  npcDelay: number;
};

type MathState = PersistShape & {
  reviewData: ReviewData;
  startDueReview: () => void;
  revealReview: (id: string) => void;
  screen: Screen;
  session: Session | null;
  duel: Duel | null;
  sprintRemain: number;
  lastStars: number;
  storageError: string | null;
  storageBlocked: boolean;
  /** 存档容错读取后的说明（不是错误，不阻止保存） */
  storageNotice: string | null;
  /** 恢复备份后加一，让仍挂在页面上的一周记录、课堂汇总重新读取。 */
  archiveEpoch: number;
  /** 点一次导航加一：同一页内再点也能让页面回到目录（例如课堂里再点“课堂”）。 */
  navNonce: number;
  /** 小灯笼刚点亮时的一次性提示（不进存档）。celebrate 为 false 表示 21:00 后，只给文字提示。 */
  lanternEvent: null | { type: "lit"; celebrate: boolean; sessionStartedAt: number };
  /** 计算专练、图谱练一练等不走 store 会话的提交，也记进小灯笼。ms 是这道题的作答毫秒数。 */
  recordLanternSubmission: (input: { ms: number; wrongFixed?: boolean; now?: Date }) => void;
  /** 微闯关一轮完成：按 3 道题走同一条小灯笼记分路径（不发星星、不进错题本）。ms 是本轮实际用时毫秒数。 */
  recordMicroGameRound: (input: { ms: number; now?: Date }) => void;
  /** 家长设每周固定休息日（最多 2 天）。 */
  setRestDays: (days: number[]) => void;
  /** 愿望券：家长写愿望（最多 6 张，价格 3/5/7/14）。无效输入不写入。 */
  addWish: (text: string, price: number) => void;
  /** 愿望券：改价只对新申请生效。 */
  setWishPrice: (wishId: string, price: number) => void;
  /** 愿望券：孩子申请一张。成功返回 null，失败返回原因（灯不够、暂停、本周已换过）。 */
  requestWish: (wishId: string) => string | null;
  /** 愿望券：家长点「已兑现」。成功返回 null，失败返回原因。 */
  confirmWish: (pendingId: string) => string | null;
  /** 愿望券：家长点「这次先不」，退回冻结余额，可留一句话给孩子。 */
  declineWish: (pendingId: string, note?: string) => void;
  /** 愿望券：每周最多兑换次数（0–7，默认 1）。 */
  setWeeklyLimit: (limit: number) => void;
  /** 愿望券：暂停全部，暂停期间孩子不能申请。 */
  setPausedWishes: (paused: boolean) => void;
  /** 愿望券：清空全部愿望与待确认券，冻结的余额退回。 */
  clearWishes: () => void;
  /** 愿望券：设置家长区 4 位数字口令（空字符串清除）。 */
  setWishPin: (pin: string) => void;
  dismissLanternEvent: () => void;
  setGrade: (grade: Grade) => void;
  /** 只改练习年级，不动当前页面与进行中的练习：供课堂页切年级时同步顶栏用。setGrade 会回首页、清掉进行中的练习，课堂内切年级不能用它。 */
  setGradeQuiet: (grade: Grade) => void;
  restore: (data: PersistShape, extras?: BackupExtras | null) => boolean;
  hydrate: () => void;
  persist: () => void;
  setMuted: (muted: boolean) => void;
  go: (screen: Screen) => void;
  startLevel: (chapterId: string, level: number) => void;
  startDaily: () => void;
  startTopic: (chapterId: string, advanced?: boolean) => void;
  startUnit: (unitId: string, assessment?: boolean) => void;
  startReview: () => void;
  startCustom: (config: ComposeConfig) => void;
  startRetry: (count: number) => void;
  startDuel: () => void;
  startSprint: () => void;
  startDrill: (skill?: SkillId) => void;
  submit: (given: string) => boolean;
  advance: () => void;
  tickDuel: (dt: number) => void;
  tickSprint: (dt: number) => void;
  abandon: () => void;
  clearWrong: () => void;
};

function slicePersist(s: PersistShape): PersistShape {
  return {
    version: SAVE_VERSION,
    unitStats: s.unitStats,
    selectedGrade: s.selectedGrade,
    dailyByGrade: s.dailyByGrade,
    stars: s.stars,
    xp: s.xp,
    streak: s.streak,
    lastPlayDate: s.lastPlayDate,
    lastDaily: s.lastDaily,
    wrong: s.wrong,
    stats: s.stats,
    muted: s.muted,
    skillStats: s.skillStats,
    sprintBest: s.sprintBest,
    lantern: s.lantern,
    wishes: s.wishes,
  };
}

function touchStreak(s: PersistShape): PersistShape {
  const today = todayStamp();
  if (s.lastPlayDate === today) return s;
  const streak = s.lastPlayDate === shiftStamp(today, -1) ? s.streak + 1 : 1;
  return { ...s, lastPlayDate: today, streak };
}

function pushWrong(list: WrongItem[], item: WrongItem): WrongItem[] {
  // 同一道题再错：次数在原来的基础上 +1（没记过次数的旧记录按 1 次算）。
  const prev = list.find((w) => w.prompt === item.prompt && w.chapterId === item.chapterId);
  const times = Math.min(999, (prev ? (prev.times ?? 1) : 0) + 1);
  const next = [{ ...item, times }, ...list.filter((w) => w !== prev)];
  return next.slice(0, 40);
}

function closeSession(s: MathState, session: Session): Partial<MathState> {
  const correct = session.logs.filter((l) => l.ok).length;
  const avg =
    session.logs.length === 0
      ? 0
      : session.logs.reduce((n, l) => n + l.ms, 0) / session.logs.length;
  const earned = session.kind === "campaign" ? starsFor(correct, session.logs.length, avg) : 0;
  let stars = s.stars;
  if (session.kind === "campaign" && session.chapterId && session.level) {
    const key = starKey(session.chapterId, session.level);
    const prev = stars[key] ?? 0;
    if (earned > prev) stars = { ...stars, [key]: earned };
  }
  let lastDaily = s.lastDaily;
  const sprintBest = session.kind === "sprint" ? Math.max(s.sprintBest, correct) : s.sprintBest;
  let next: PersistShape = {
    ...slicePersist(s),
    stars,
    sprintBest,
    xp: s.xp + correct * 10 + session.maxCombo * 2,
  };
  if (session.kind === "daily" && session.logs.length > 0) {
    lastDaily = todayStamp();
    next.dailyByGrade = { ...s.dailyByGrade, [s.selectedGrade]: lastDaily };
  }
  if (session.kind === "unit" && session.unitId && session.logs.length) {
    const previous = s.unitStats[session.unitId];
    next.unitStats = { ...s.unitStats, [session.unitId]: { completed: (previous?.completed ?? 0) + 1, correct, total: session.logs.length, at: Date.now(), mode: session.assessment ? "check" : "practice" } };
  }
  next = session.logs.length ? touchStreak({ ...next, lastDaily }) : next;
  return {
    ...next,
    lastStars: earned,
    screen: "result",
    session: { ...session, feedback: null },
    sprintRemain: 0,
  };
}

function newSession(kind: PlayKind, questions: Question[], extra?: Partial<Session>): Session {
  const now = performance.now();
  return {
    kind,
    questions,
    index: 0,
    combo: 0,
    maxCombo: 0,
    logs: [],
    shownAt: now,
    startedAt: now,
    feedback: null,
    retried: false,
    ...extra,
  };
}

/** 把读不懂的原始存档另存到 UNREADABLE_KEY（已有不同内容时加时间戳），写后读回确认；失败返回 null。 */
function keepUnreadableCopy(raw: string): string | null {
  try {
    const existing = localStorage.getItem(UNREADABLE_KEY);
    if (existing === raw) return UNREADABLE_KEY;
    const key = existing === null ? UNREADABLE_KEY : `${UNREADABLE_KEY}-${Date.now()}`;
    localStorage.setItem(key, raw);
    return localStorage.getItem(key) === raw ? key : null;
  } catch { return null; }
}

export const useMath = create<MathState>((set, get) => ({
  ...emptyPersist(),
  reviewData: emptyReview(),
  screen: "home",
  session: null,
  duel: null,
  sprintRemain: 0,
  lastStars: 0,
  lanternEvent: null,
  storageError: null,
  storageBlocked: false,
  storageNotice: null,
  archiveEpoch: 0,
  navNonce: 0,
  hydrate: () => {
    const apply = (data: PersistShape) => {
      const content = localStorage.getItem(REVIEW_CONTENT_KEY);
      const schedule = localStorage.getItem(REVIEW_SCHEDULE_KEY);
      let reviewData = parseReview({ content: JSON.parse(content ?? '{}'), schedule: JSON.parse(schedule ?? '{}') });
      for (const q of data.wrong) reviewData = enqueueReview(reviewData, q, Date.now());
      // 进应用先翻日结算：护灯罩、断串、发罩都在这里算一次，首页直接显示最新状态。
      const lantern = rollover(data.lantern, todayStamp(), new Date(), data.wrong.length);
      set({ ...data, lantern, reviewData, storageError: null, storageBlocked: false, storageNotice: null });
    };
    let raw: string | null;
    try { raw = localStorage.getItem(SAVE_KEY); } catch {
      set({ storageError: "浏览器不允许读取本机存储（可能是隐私模式或禁用了网站数据）。当前练习不会保存。", storageBlocked: true, storageNotice: null });
      return;
    }
    if (!raw) { try { apply(emptyPersist()); } catch { set({ storageError: "复习存档无法读取，已保护原数据。请先导出原始存档。", storageBlocked: true }); } return; }
    let json: unknown = undefined;
    try { json = JSON.parse(raw); } catch { /* 不是合法 JSON，下面按损坏处理 */ }
    try {
      apply(parseSave(json));
      return;
    } catch { /* 严格校验没通过，尝试容错读取 */ }
    // 容错读取：先把原始存档另存一份（写入并读回确认），成功后才使用能识别的部分；另存失败就保持只读保护。
    const salvaged = json === undefined ? null : salvageSave(json);
    const copied = salvaged ? keepUnreadableCopy(raw) : null;
    if (salvaged && copied) {
      try { apply(salvaged.data); } catch { set({ storageError: "复习存档无法读取，已保护原数据。", storageBlocked: true }); return; }
      set({ ...salvaged.data, storageError: null, storageBlocked: false,
        storageNotice: `存档里有 ${salvaged.dropped} 条记录无法识别，已跳过，其余记录照常使用。原始存档已在本浏览器另存一份，没有删除。` });
      return;
    }
    set({ storageError: "无法读取原存档，已保护原数据。当前练习暂不保存，请先在学情页下载原存档或恢复有效备份。", storageBlocked: true, storageNotice: null });
  },
  persist: () => {
    if (get().storageBlocked) return;
    try {
      const writes: [string, string][] = [
        [SAVE_KEY, JSON.stringify(slicePersist(get()))],
        [REVIEW_CONTENT_KEY, JSON.stringify(get().reviewData.content)],
        [REVIEW_SCHEDULE_KEY, JSON.stringify(get().reviewData.schedule)],
      ];
      const previous = writes.map(([key]) => [key, localStorage.getItem(key)] as const);
      try {
        for (const [key, value] of writes) localStorage.setItem(key, value);
        for (const [key, value] of writes) if (localStorage.getItem(key) !== value) throw new Error("readback");
      } catch (error) {
        for (const [key, value] of previous) {
          try { if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value); } catch { /* 保留内存数据与错误提示以便导出 */ }
        }
        throw error;
      }
      if (get().storageError) set({ storageError: null });
    } catch {
      set({ storageError: "浏览器未能保存进度。请在学情页导出备份，避免关闭后丢失。" });
    }
  },
  recordLanternSubmission: (input) => {
    const s = get();
    const now = input.now ?? new Date();
    const res = recordAnswer(s.lantern, { today: todayStamp(now), now, ms: input.ms, wrongFixed: input.wrongFixed ?? false, wrongTotal: s.wrong.length });
    if (res.state === s.lantern && !res.litNow) return;
    // 点亮一次小灯笼，可兑换灯 +1：一天只会点亮一次，所以无论练题还是微闯关点亮，余额都只 +1。
    const wishes = res.litNow ? creditLanternWishes(s.wishes) : s.wishes;
    set({ lantern: res.state, wishes, lanternEvent: res.litNow ? { type: "lit", celebrate: now.getHours() < 21, sessionStartedAt: s.session?.startedAt ?? 0 } : s.lanternEvent });
    get().persist();
  },
  recordMicroGameRound: (input) => {
    // 一轮算 3 道题：同一条小灯笼记分路径走 3 次（秒答防刷、点亮判定都由它管）。
    const now = input.now ?? new Date();
    for (let i = 0; i < MICRO_GAME_QUESTIONS_PER_ROUND; i += 1) {
      get().recordLanternSubmission({ ms: input.ms, wrongFixed: false, now });
    }
  },
  setRestDays: (days) => {
    try {
      const lantern = setLanternRestDays(get().lantern, days);
      set({ lantern });
      get().persist();
    } catch { /* 无效选择不写入 */ }
  },
  addWish: (text, price) => {
    try {
      set({ wishes: addWishToState(get().wishes, text, price) });
      get().persist();
    } catch { /* 无效输入不写入 */ }
  },
  setWishPrice: (wishId, price) => {
    try {
      set({ wishes: setWishPriceState(get().wishes, wishId, price) });
      get().persist();
    } catch { /* 无效输入不写入 */ }
  },
  requestWish: (wishId) => {
    try {
      set({ wishes: requestWishState(get().wishes, wishId, todayStamp()) });
      get().persist();
      return null;
    } catch (error) { return error instanceof Error ? error.message : "现在还不能申请。"; }
  },
  confirmWish: (pendingId) => {
    try {
      set({ wishes: confirmWishState(get().wishes, pendingId, todayStamp()) });
      get().persist();
      return null;
    } catch (error) { return error instanceof Error ? error.message : "现在还不能确认。"; }
  },
  declineWish: (pendingId, note = "") => {
    try {
      set({ wishes: declineWishState(get().wishes, pendingId, note) });
      get().persist();
    } catch { /* 找不到就不写入 */ }
  },
  setWeeklyLimit: (limit) => {
    try {
      set({ wishes: setWeeklyLimitState(get().wishes, limit) });
      get().persist();
    } catch { /* 无效输入不写入 */ }
  },
  setPausedWishes: (paused) => {
    set({ wishes: setPausedWishesState(get().wishes, paused) });
    get().persist();
  },
  clearWishes: () => {
    set({ wishes: clearWishesState(get().wishes) });
    get().persist();
  },
  setWishPin: (pin) => {
    try {
      set({ wishes: setPinState(get().wishes, pin) });
      get().persist();
    } catch { /* 不是 4 位数字不写入 */ }
  },
  dismissLanternEvent: () => set({ lanternEvent: null }),
  setGrade: (grade) => {
    if (![1, 2, 3, 4, 5, 6].includes(grade)) return;
    set({ selectedGrade: grade, session: null, duel: null, sprintRemain: 0, screen: get().screen === "map" ? "map" : "home" });
    get().persist();
  },
  setGradeQuiet: (grade) => {
    if (![1, 2, 3, 4, 5, 6].includes(grade)) return;
    set({ selectedGrade: grade });
    get().persist();
  },
  restore: (data, extras = null) => {
    const revert = (prev: Record<string, string | null>) => {
      for (const [key, value] of Object.entries(prev)) {
        try {
          if (value == null) localStorage.removeItem(key);
          else localStorage.setItem(key, value);
        } catch { /* 回滚失败时只保留错误提示 */ }
      }
    };
    try {
      const checked = parseSave(data);
      const extrasChecked = extras ? { classLog: classLogForBackup(extras.classLog), activity: activityForBackup(extras.activity) } : null;
      let reviewData = extras?.review ? parseReview(extras.review) : emptyReview();
      for (const q of checked.wrong) reviewData = enqueueReview(reviewData, q, Date.now());
      const writes: [string, string][] = [[SAVE_KEY, JSON.stringify(checked)], [REVIEW_CONTENT_KEY, JSON.stringify(reviewData.content)], [REVIEW_SCHEDULE_KEY, JSON.stringify(reviewData.schedule)]];
      if (extrasChecked) writes.push([CLASS_LOG_KEY, JSON.stringify(extrasChecked.classLog)], [ACTIVITY_KEY, JSON.stringify(extrasChecked.activity)]);
      if (extras?.topup) writes.push([TOPUP_KEY, JSON.stringify(parseTopup(extras.topup))]);
      const prev: Record<string, string | null> = {};
      for (const [key] of writes) prev[key] = localStorage.getItem(key);
      try {
        for (const [key, value] of writes) localStorage.setItem(key, value);
        for (const [key, value] of writes) if (localStorage.getItem(key) !== value) throw new Error("readback");
      } catch (error) {
        revert(prev);
        throw error;
      }
      set({ ...checked, lantern: rollover(checked.lantern, todayStamp(), new Date(), checked.wrong.length), reviewData, session: null, duel: null, sprintRemain: 0, screen: "report", storageError: null, storageBlocked: false, storageNotice: null, archiveEpoch: get().archiveEpoch + 1 });
      return true;
    } catch {
      set({ storageError: "恢复失败，原有记录未被替换。请检查文件或浏览器存储空间。" });
      return false;
    }
  },
  setMuted: (muted) => {
    set({ muted });
    get().persist();
  },
  go: (screen) => set({ screen, session: null, duel: null, sprintRemain: 0, navNonce: get().navNonce + 1, lanternEvent: null }),
  startLevel: (chapterId, level) => {
    const chapter = CHAPTERS.find((c) => c.id === chapterId);
    if (!chapter || !isLevelUnlocked(get().stars, chapterId, level)) return;
    set({ selectedGrade: chapter.grade });
    const questions = makeLevelSet(chapterId, level, QUESTIONS_PER_LEVEL, randomRng());
    set({
      screen: "play",
      lastStars: 0,
      session: newSession("campaign", questions, { chapterId, level }),
      duel: null,
      sprintRemain: 0,
    });
  },
  startTopic: (chapterId, advanced = false) => {
    const chapter = CHAPTERS.find(c => c.id === chapterId && c.grade === get().selectedGrade);
    if (!chapter) return;
    const rng = randomRng();
    const questions = Array.from({length:8},(_,i)=>makeLevelSet(chapterId, (advanced ? 5 : 1) + i%4, 1, rng)[0]!);
    set({ screen: "play", lastStars: 0, session: newSession("topic", questions, {chapterId,advanced}), duel: null, sprintRemain: 0 });
  },
  startUnit: (unitId, assessment = false) => {
    const unit = unitById(unitId);
    if (!unit) return;
    const rng = randomRng();
    const count = assessment ? 12 : 8;
    const questions = Array.from({ length: count }, (_, i) => makeLevelSet(unit.chapterId, i % 8 + 1, 1, rng)[0]!);
    set({ selectedGrade: 3, screen: "play", lastStars: 0, session: newSession("unit", questions, { chapterId: unit.chapterId, unitId, assessment }), duel: null, sprintRemain: 0 });
  },
  startDaily: () => {
    const ids = unlockedChapterIds(get().stars, get().selectedGrade);
    const stats = get().stats;
    const acc = stats.answered ? stats.correct / stats.answered : 0.5;
    set({
      screen: "play",
      lastStars: 0,
      session: newSession("daily", makeDailySet(ids, gradeWrong(get()), DAILY_COUNT, randomRng(), acc)),
      duel: null,
      sprintRemain: 0,
    });
  },
  revealReview: (id) => { set({ reviewData: exposeReview(get().reviewData, id, Date.now()) }); get().persist(); },
  startDueReview: () => {
    const s = get();
    const ids = dueReviews(s.reviewData, s.selectedGrade);
    if (!ids.length) { set({ screen: "review", session: null }); return; }
    const questions = ids.map(id => { const w = s.reviewData.content[id]; return { ...w, id, mode: w.mode ?? (w.choices ? "choice" : "keypad"), fromWrong: true } as Question; });
    set({ screen: "play", lastStars: 0, session: newSession("review", questions, { dueReview: true }), duel: null, sprintRemain: 0 });
  },
  startReview: () => {
    const wrong = gradeWrong(get());
    if (!wrong.length) {
      set({ screen: "review" });
      return;
    }
    set({
      screen: "play",
      lastStars: 0,
      session: newSession("review", makeReviewSet(sortWrong(wrong), randomRng())),
      duel: null,
      sprintRemain: 0,
    });
  },
  startCustom: (config) => {
    const s = get();
    const cfg = { ...config, grade: s.selectedGrade };
    const { questions } = composeQuestions(cfg, gradeWrong(s), randomRng());
    if (!questions.length) return;
    set({ screen: "play", lastStars: 0, session: newSession("custom", questions, { custom: cfg }), duel: null, sprintRemain: 0 });
  },
  startRetry: (count) => {
    const wrong = gradeWrong(get());
    if (!wrong.length) { set({ screen: "review" }); return; }
    const { questions } = makeRetrySet(wrong, count, randomRng());
    set({ screen: "play", lastStars: 0, session: newSession("review", questions), duel: null, sprintRemain: 0 });
  },
  startDuel: () => {
    const ids = unlockedChapterIds(get().stars, get().selectedGrade);
    const q = makeMixedSet(ids, 40, randomRng());
    set({
      screen: "duel",
      lastStars: 0,
      session: newSession("duel", q),
      duel: { remain: 60, npcScore: 0, npcAcc: 0, npcDelay: 2.6 },
      sprintRemain: 0,
    });
  },
  startSprint: () => {
    const q = makeMixedSet(unlockedChapterIds(get().stars, get().selectedGrade), SPRINT_COUNT, randomRng());
    set({
      screen: "play",
      lastStars: 0,
      session: newSession("sprint", q),
      duel: null,
      sprintRemain: SPRINT_SECONDS,
    });
  },
  startDrill: (skill) => {
    const s = get();
    const picked = skill ?? gradeWrong(s).find((w) => isSkillId(w.skill))?.skill as SkillId | undefined;
    const recent = gradeWrong(s).find((w) => w.skill === picked);
    const suggested = picked ? SKILL_DRILL[picked] : undefined;
    const target = recent ? { chapterId: recent.chapterId, level: 4 }
      : suggested && CHAPTERS.some((c) => c.id === suggested.chapterId && c.grade === s.selectedGrade) ? suggested
      : { chapterId: unlockedChapterIds(s.stars, s.selectedGrade)[0]!, level: 3 };
    const canTarget = !!picked && (recent || suggested?.chapterId === target.chapterId);
    const rng = randomRng();
    const questions = Array.from({ length: DRILL_COUNT }, () => makeSimilar({ chapterId: target.chapterId, skill: canTarget ? picked : undefined }, rng));
    set({
      screen: "play",
      lastStars: 0,
      session: newSession("drill", questions, { chapterId: target.chapterId, level: target.level, skill: canTarget ? picked : undefined }),
      duel: null,
      sprintRemain: 0,
    });
  },
  submit: (given) => {
    const session = get().session;
    if (!session || session.feedback || !["play", "duel"].includes(get().screen) || !given.trim()) return false;
    const q = session.questions[session.index];
    if (!q) return false;
    const ok = isCorrect(q, given);
    { const store = safeLocalStorage(); if (store) recordActivity(store, ok); }
    const ms = Math.max(200, performance.now() - session.shownAt);
    const combo = ok ? session.combo + 1 : 0;
    const skill = q.skill ?? inferSkill(q);
    const logs = [...session.logs, { prompt: q.prompt, given, ok, ms, skill }];
    let wrong = get().wrong;
    if (!ok) {
      wrong = pushWrong(wrong, {
        prompt: q.prompt,
        answer: q.answer,
        explain: q.explain,
        chapterId: q.chapterId,
        given,
        at: Date.now(),
        trap: q.trap,
        skill,
        mode: q.mode,
        choices: q.choices,
        keypad: q.keypad,
      });
    } else {
      wrong = wrong.filter((w) => w.prompt !== q.prompt || w.chapterId !== q.chapterId);
    }
    let reviewData = get().reviewData;
    if (session.dueReview) reviewData = finishReview(reviewData, reviewId(q), ok, Date.now());
    else if (!ok || session.retried || session.kind === "review" || session.kind === "drill") {
      reviewData = enqueueReview(reviewData, { ...q, skill, given, at: Date.now() }, Date.now(), q.linkGroupId ?? linkGroup({ ...q, skill }));
    }
    if (!session.dueReview) reviewData = exposeReview(reviewData, reviewId(q), Date.now());
    const skillStats = touchSkill(get().skillStats, skill, ok, ms, session.retried || session.kind === "review" || session.kind === "drill");
    // 小灯笼：限时对决和 90 秒挑战不计；其余练习、错题回炉、对症练都算。
    // 错题原题重做答对（review 会话里 fromWrong 的题）走错题通道。
    let lantern = get().lantern;
    let lanternEvent = get().lanternEvent;
    let wishes = get().wishes;
    if (session.kind !== "duel" && session.kind !== "sprint") {
      const now = new Date();
      const res = recordAnswer(lantern, { today: todayStamp(now), now, ms, wrongFixed: ok && session.kind === "review" && q.fromWrong === true, wrongTotal: get().wrong.length });
      lantern = res.state;
      // 点亮一次小灯笼，可兑换灯 +1：一天只会点亮一次，所以练题点亮也只 +1。
      if (res.litNow) {
        lanternEvent = { type: "lit", celebrate: now.getHours() < 21, sessionStartedAt: session.startedAt };
        wishes = creditLanternWishes(wishes);
      }
    }
    set({
      wrong,
      reviewData,
      skillStats,
      lantern,
      lanternEvent,
      wishes,
      stats: { answered: get().stats.answered + 1, correct: get().stats.correct + (ok ? 1 : 0) },
      session: {
        ...session,
        combo,
        maxCombo: Math.max(session.maxCombo, combo),
        logs,
        questions: session.dueReview ? session.questions.filter((item, i) => i <= session.index || reviewData.schedule[reviewId(item)]?.dueAt <= Date.now()) : session.questions,
        feedback: { ok, given },
      },
    });
    get().persist();
    return ok;
  },
  advance: () => {
    const s = get();
    const session = s.session;
    if (!session || !session.feedback || !["play", "duel"].includes(s.screen)) return;
    const nextIndex = session.index + 1;
    if (session.kind === "duel") {
      if (!s.duel || s.duel.remain <= 0) {
        set({ screen: "result", session: { ...session, feedback: null } });
        return;
      }
      set({
        session: {
          ...session,
          index: nextIndex % session.questions.length,
          shownAt: performance.now(),
          feedback: null,
        },
      });
      return;
    }
    if (session.kind === "sprint") {
      if (s.sprintRemain <= 0 || nextIndex >= session.questions.length) {
        const patch = closeSession(s, session);
        set(patch);
        get().persist();
        return;
      }
      set({
        session: {
          ...session,
          index: nextIndex,
          shownAt: performance.now(),
          feedback: null,
        },
      });
      return;
    }
    if (nextIndex >= session.questions.length) {
      if (!session.dueReview && !session.retried && !(session.kind === "unit" && session.assessment)) {
        const missed = session.logs.filter((l) => !l.ok);
        const rng = randomRng();
        const extras: Question[] = [];
        for (const m of missed) {
          const src = session.questions.find((q) => q.prompt === m.prompt);
          extras.push({ ...makeSimilar({ chapterId: src?.chapterId ?? session.questions[0]!.chapterId, skill: src?.skill, prompt: m.prompt }, rng, [...session.questions, ...extras]), linkGroupId: src ? linkGroup({ ...src, skill: src.skill ?? inferSkill(src) }) : undefined });
        }
        if (extras.length > 0) {
          set({
            session: {
              ...session,
              questions: [...session.questions, ...extras],
              index: nextIndex,
              shownAt: performance.now(),
              feedback: null,
              retried: true,
            },
          });
          return;
        }
      }
      const patch = closeSession(s, session);
      set(patch);
      get().persist();
      return;
    }
    set({
      session: {
        ...session,
        index: nextIndex,
        shownAt: performance.now(),
        feedback: null,
      },
    });
  },
  tickDuel: (dt) => {
    const s = get();
    if (!s.duel || !s.session || s.screen !== "duel" || !Number.isFinite(dt) || dt <= 0) return;
    const remain = Math.max(0, s.duel.remain - dt);
    let npcScore = s.duel.npcScore;
    let npcAcc = s.duel.npcAcc + dt;
    let npcDelay = s.duel.npcDelay;
    if (remain > 0 && npcAcc >= npcDelay) {
      npcAcc = 0;
      npcDelay = 2.1 + Math.random() * 1.4;
      if (Math.random() < 0.78) npcScore += 1;
    }
    if (remain <= 0) {
      const session = s.session;
      const patch = closeSession(
        { ...s, duel: { ...s.duel, remain: 0, npcScore } },
        session,
      );
      set({
        ...patch,
        duel: { remain: 0, npcScore, npcAcc: 0, npcDelay },
      });
      get().persist();
      return;
    }
    set({ duel: { remain, npcScore, npcAcc, npcDelay } });
  },
  tickSprint: (dt) => {
    const s = get();
    if (!s.session || s.session.kind !== "sprint" || s.screen !== "play" || !Number.isFinite(dt) || dt <= 0) return;
    const remain = Math.max(0, s.sprintRemain - dt);
    if (remain <= 0) {
      const patch = closeSession({ ...s, sprintRemain: 0 }, s.session);
      set(patch);
      get().persist();
      return;
    }
    set({ sprintRemain: remain });
  },
  abandon: () => {
    set({ screen: "home", session: null, duel: null, sprintRemain: 0 });
    get().persist();
  },
  clearWrong: () => {
    set({ wrong: get().wrong.filter((w) => CHAPTERS.find((c) => c.id === w.chapterId)?.grade !== get().selectedGrade) });
    get().persist();
  },
}));

export function gradeWrong(s: Pick<PersistShape, "wrong" | "selectedGrade">): WrongItem[] {
  const ids = new Set(CHAPTERS.filter((c) => c.grade === s.selectedGrade).map((c) => c.id));
  return s.wrong.filter((w) => ids.has(w.chapterId));
}

/** Run once at entry, after hydration; persist just like a manual grade change. */
export function applyEntryGrade(search: string, hash = ""): void {
  const grade = entryGrade(search, hash);
  if (grade !== null) useMath.getState().setGrade(grade);
}
