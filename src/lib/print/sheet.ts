import { CALC_KIND_LABEL, CALC_KINDS_BY_GRADE, generateCalcSet, type CalcKind } from "../lesson/calc-drill.ts";
import { chapterById } from "../math/chapters.ts";
import { randomRng, type Rng } from "../math/rng.ts";
import type { Grade, Question } from "../math/types.ts";

/**
 * 可打印的题卡 / 试卷（v0.25）。纯前端：生成题目后交给浏览器打印（可另存为 PDF），
 * 不上传、不联网、不加付费服务。题目只来自全览自己的出题器和本机错题本。
 */
export type SheetKind = "calc" | "mixed" | "retry";

export type SheetItem = {
  no: number;
  prompt: string;
  /** 选择题的选项（打印成 A B C D）。 */
  choices?: string[];
  answer: string;
  explain?: string;
  /** 小标签：知识点名称，只放在答案页，题卡上不显示。 */
  label?: string;
  /** 分组标题（例如“再做一遍”“同考点新题”）：与上一题不同时才显示。 */
  section?: string;
};

export type Sheet = {
  /** 卷号：题卡和答案页用同一个，避免拿错答案。 */
  id: string;
  kind: SheetKind;
  title: string;
  grade: Grade;
  items: SheetItem[];
  columns: 1 | 2 | 3;
  /** 每题多留一些笔算空间（高年级或笔算题用）。 */
  workSpace: boolean;
};

export const SHEET_COUNTS = [10, 20, 30, 40, 50] as const;

const LETTERS = ["A", "B", "C", "D"] as const;
export const choiceLetter = (i: number) => LETTERS[i] ?? String(i + 1);

/** 卷号：4 位字母数字，去掉容易看混的 0/O/1/I。 */
export function sheetId(rng: Rng = randomRng()): string {
  const chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  return Array.from({ length: 4 }, () => chars[rng.int(0, chars.length - 1)]).join("");
}

/** 把“a + b = ?”拆成算式和后缀：算式后面留横线给孩子写。非“= ?”结尾的题整句保留。 */
export function splitBlank(prompt: string): { lead: string; tail: string; blank: boolean } {
  const m = /^([\s\S]*?)\s*=\s*\?([\s\S]*)$/.exec(prompt);
  if (m) return { lead: `${m[1]} =`, tail: m[2]!.trim(), blank: true };
  return { lead: prompt, tail: "", blank: true };
}

/** 答案页上的写法：选择题写“B. 24”，其余直接写答案。 */
export function answerText(item: Pick<SheetItem, "answer" | "choices">): string {
  const i = item.choices?.indexOf(item.answer) ?? -1;
  return i >= 0 ? `${choiceLetter(i)}. ${item.answer}` : item.answer;
}

/** 把形如 3/8 的分数拆成分子分母，打印时竖着排；其余文字原样。 */
export function fractionParts(text: string): Array<{ t: "text"; v: string } | { t: "frac"; n: string; d: string }> {
  const out: Array<{ t: "text"; v: string } | { t: "frac"; n: string; d: string }> = [];
  let last = 0;
  for (const m of text.matchAll(/(\d+)\/(\d+)/g)) {
    const start = m.index!, end = start + m[0].length;
    const before = text[start - 1] ?? "", after = text[end] ?? "";
    // 前后紧挨着数字、小数点或另一个斜杠（日期、连分数等）的不当作分数。
    if (/[\d./]/.test(before) || /[\d/]/.test(after)) continue;
    if (start > last) out.push({ t: "text", v: text.slice(last, start) });
    out.push({ t: "frac", n: m[1]!, d: m[2]! });
    last = end;
  }
  if (last < text.length) out.push({ t: "text", v: text.slice(last) });
  return out;
}

export function calcKindsFor(grade: Grade): CalcKind[] { return CALC_KINDS_BY_GRADE[grade]; }

/** 口算 / 计算题卡：沿用全览的计算练习出题器（calc-drill），按年级和勾选的题型出题，同一张卷不出重复算式。 */
export function buildCalcSheet(opts: { grade: Grade; kinds: readonly CalcKind[]; count: number; columns?: 2 | 3; workSpace?: boolean; rng?: Rng }): Sheet {
  const rng = opts.rng ?? randomRng();
  const allowed = new Set(CALC_KINDS_BY_GRADE[opts.grade]);
  const kinds = opts.kinds.filter((k) => allowed.has(k));
  const count = Math.max(1, Math.min(60, Math.round(opts.count)));
  const qs = generateCalcSet(opts.grade, kinds, count, rng, "print", true);
  return {
    id: sheetId(rng), kind: "calc", title: "口算题卡", grade: opts.grade, columns: opts.columns ?? 2, workSpace: opts.workSpace ?? opts.grade >= 4,
    items: qs.map((q, i) => ({ no: i + 1, prompt: q.prompt, answer: q.answer, label: CALC_KIND_LABEL[q.kind] })),
  };
}

/** 把一组 Question 排成试卷。select 的 choices 打印成 A/B/C/D。 */
export function buildQuestionSheet(opts: { kind: Exclude<SheetKind, "calc">; title: string; grade: Grade; questions: readonly Question[]; sections?: ReadonlyArray<{ upTo: number; name: string }>; rng?: Rng }): Sheet {
  const rng = opts.rng ?? randomRng();
  const sectionOf = (i: number) => opts.sections?.find((s) => i < s.upTo)?.name;
  return {
    id: sheetId(rng), kind: opts.kind, title: opts.title, grade: opts.grade, columns: 1, workSpace: false,
    items: opts.questions.map((q, i) => ({
      no: i + 1, prompt: q.prompt, answer: q.answer, explain: q.explain || undefined,
      choices: q.mode === "choice" && q.choices?.length ? q.choices : undefined,
      label: chapterById(q.chapterId).name, section: sectionOf(i),
    })),
  };
}
