import { CHAPTERS } from "./chapters.ts";
import { makeMixedSet, makeQuestion, makeSimilar, wrongToQuestion } from "./generate.ts";
import { randomRng, type Rng } from "./rng.ts";
import type { Grade, Question, WrongItem } from "./types.ts";

/**
 * 练习前的组卷设置（v0.25）：选知识点、题型、难度、题量，可选“错题优先”。
 * 题目只来自全览自己的出题器（generate.ts）和本机错题本，不引入任何外部题库。
 * 纯函数，不读写存档；屏幕练习与打印成卷共用同一套组卷逻辑。
 */
export type ComposeFormat = "any" | "choice" | "keypad";
export type ComposeLevel = "basic" | "advanced" | "mixed";
export type ComposeConfig = {
  grade: Grade;
  /** 选中的知识点（章节 id）。空数组表示本年级全部知识点。 */
  chapterIds: string[];
  format: ComposeFormat;
  level: ComposeLevel;
  count: number;
  /** 错题优先：先从本年级错题本里抽（错得多的在前），不够再用同考点新题补齐。 */
  wrongFirst: boolean;
};

export const COMPOSE_COUNTS = [10, 15, 20, 30] as const;
export const COMPOSE_FORMAT_LABEL: Record<ComposeFormat, string> = { any: "都要", choice: "选择题", keypad: "填空题" };
export const COMPOSE_LEVEL_LABEL: Record<ComposeLevel, string> = { basic: "基础", advanced: "进阶", mixed: "混合" };

export const defaultCompose = (grade: Grade): ComposeConfig => ({ grade, chapterIds: [], format: "any", level: "mixed", count: 10, wrongFirst: false });

export type ComposeResult = {
  questions: Question[];
  /** 来自错题本的原题数。 */
  fromWrong: number;
  /** 用同考点新题补上的数量（错题不够时）。 */
  filled: number;
  /** 需要对家长说明的情况（题型不够、错题不够等）。 */
  notes: string[];
};

const modeOf = (q: Question): "choice" | "keypad" => (q.mode === "choice" ? "choice" : "keypad");
const fits = (q: Question, format: ComposeFormat) => format === "any" || modeOf(q) === format;
const levelOf = (level: ComposeLevel, rng: Rng) => (level === "basic" ? rng.int(1, 4) : level === "advanced" ? rng.int(5, 8) : rng.int(1, 8));

/** 错题排序：错过次数多的在前，同样次数时最近错的在前。稳定、不改原数组。 */
export function sortWrong(list: readonly WrongItem[]): WrongItem[] {
  return list.map((w, i) => ({ w, i })).sort((a, b) => (b.w.times ?? 1) - (a.w.times ?? 1) || b.w.at - a.w.at || a.i - b.i).map((x) => x.w);
}

/** 本年级的错题（按章节所属年级过滤）。 */
export function wrongOfGrade(list: readonly WrongItem[], grade: Grade): WrongItem[] {
  const ids = new Set(CHAPTERS.filter((c) => c.grade === grade).map((c) => c.id));
  return list.filter((w) => ids.has(w.chapterId));
}

export function composeQuestions(cfg: ComposeConfig, wrong: readonly WrongItem[], rng: Rng = randomRng()): ComposeResult {
  const gradeIds = CHAPTERS.filter((c) => c.grade === cfg.grade).map((c) => c.id);
  const picked = cfg.chapterIds.filter((id) => gradeIds.includes(id));
  const pool = picked.length ? picked : gradeIds;
  const count = Math.max(1, Math.min(60, Math.round(cfg.count)));
  const out: Question[] = [];
  const seen = new Set<string>();
  const notes: string[] = [];
  let fromWrong = 0;

  if (cfg.wrongFirst) {
    for (const item of sortWrong(wrongOfGrade(wrong, cfg.grade))) {
      if (out.length >= count) break;
      if (!pool.includes(item.chapterId) || seen.has(item.prompt)) continue;
      const q = wrongToQuestion(item);
      if (!q || !fits(q, cfg.format)) continue;
      seen.add(q.prompt);
      out.push(q);
      fromWrong += 1;
    }
    if (fromWrong < count) notes.push(fromWrong ? `错题本里只有 ${fromWrong} 道符合，其余用同考点新题补上。` : "错题本里暂时没有符合的题，全部用同考点新题。");
  }

  // 轮流从所选知识点各取题；某个知识点出不出想要的题型就跳过它，避免死循环。
  const filledStart = out.length;
  const blocked = new Set<string>();
  let guard = count * 40;
  for (let i = 0; out.length < count && guard-- > 0; i += 1) {
    const live = pool.filter((id) => !blocked.has(id));
    if (!live.length) break;
    const id = live[i % live.length]!;
    let q: Question | null = null;
    for (let attempt = 0; attempt < 14; attempt += 1) {
      const cand = makeQuestion(id, levelOf(cfg.level, rng), rng);
      if (seen.has(cand.prompt)) continue;
      if (fits(cand, cfg.format)) { q = cand; break; }
    }
    if (!q) { blocked.add(id); continue; }
    seen.add(q.prompt);
    out.push(q);
  }
  if (out.length < count) {
    // 所选知识点出不出足够的这类题型：放宽题型补满，并如实告诉家长。
    notes.push(`所选知识点里「${COMPOSE_FORMAT_LABEL[cfg.format]}」不够多，其余用另一种题型补上。`);
    const loose = Math.max(count * 6, 30);
    for (let i = 0; out.length < count && i < loose; i += 1) {
      const cand = makeQuestion(pool[i % pool.length]!, levelOf(cfg.level, rng), rng);
      if (seen.has(cand.prompt)) continue;
      seen.add(cand.prompt);
      out.push(cand);
    }
  }
  return { questions: out, fromWrong, filled: out.length - filledStart, notes };
}

/** 错题再练卷：先把错过的原题再做一遍（错得多的在前，最多约一半），再用同考点新题补到题量。 */
export function makeRetrySet(wrong: readonly WrongItem[], count: number, rng: Rng = randomRng()): { questions: Question[]; originals: number } {
  const sorted = sortWrong(wrong);
  const total = Math.max(2, Math.min(40, Math.round(count)));
  const out: Question[] = [];
  const seen = new Set<string>();
  for (const item of sorted) {
    if (out.length >= Math.ceil(total / 2)) break;
    const q = wrongToQuestion(item);
    if (!q || seen.has(q.prompt)) continue;
    seen.add(q.prompt);
    out.push(q);
  }
  const originals = out.length;
  const pool = sorted.length ? sorted : [];
  for (let i = 0; out.length < total && pool.length && i < total * 8; i += 1) {
    const q = makeSimilar(pool[i % pool.length]!, rng);
    if (seen.has(q.prompt)) continue;
    seen.add(q.prompt);
    out.push(q);
  }
  if (out.length < total && pool.length) out.push(...makeMixedSet([...new Set(pool.map((w) => w.chapterId))], total - out.length, rng));
  return { questions: out, originals };
}
