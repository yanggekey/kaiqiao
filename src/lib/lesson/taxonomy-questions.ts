import raw from "./own/own-grade1-questions.json" with { type: "json" };
import { normalizeAnswer } from "./practice.ts";

/** 难度（与题库一致） */
export type Difficulty = "basic" | "standard" | "challenge";

/** 单道题 */
export interface TaxonomyQuestion {
  id: string;
  topicId: string;
  type: "numeric" | "choice";
  difficulty: Difficulty;
  prompt: string;
  /** 选择题存选项 key（"A"）；填空题存答案本身。 */
  answer: string;
  /** 解析（由自有题的 verify 对象合成；合不出来时为空） */
  explanation: string;
  /** 验算式（自有题的结构化 verify 已用于合成解析，此处为 null） */
  verify: string | null;
  choices?: { key: string; text: string }[];
}

export const DIFFICULTY_LABEL: Record<Difficulty, string> = {
  basic: "基础",
  standard: "标准",
  challenge: "挑战",
};

const DIFFICULTY_ORDER: Record<Difficulty, number> = { basic: 0, standard: 1, challenge: 2 };

interface OwnVerify {
  kind?: string;
  expr?: string;
  op?: string;
  a?: number | string | null;
  b?: number | string | null;
  total?: number;
  missing?: string;
  groups?: { label?: string; n?: number }[];
  ask?: string;
  terms?: (string | number)[];
  cycle?: (string | number)[];
  items?: { name?: string; cat?: string }[] | (string | number)[];
  target?: string | number;
  hour?: number;
  minute?: number;
  tens?: number;
  ones?: number;
  value?: number;
  from?: string;
  to?: string;
  coins?: number[];
  unit?: string;
  num?: number;
  n?: number;
  rule?: string;
  correct?: number;
  options?: (string | number)[];
}

interface OwnQuestion {
  id: string;
  point_id: string;
  kind: string;
  stem: string;
  answer: string | number;
  options?: (string | number)[];
  verify?: OwnVerify;
}

const KEYS = ["A", "B", "C", "D", "E", "F"];
const FW_OPS: Record<string, string> = { "+": "＋", "-": "－", "*": "×", "/": "÷", "=": "＝" };
function fw(expr: string): string {
  return expr.replace(/[+\-*/=]/g, (c) => FW_OPS[c] ?? c);
}
const num = (v: unknown): number | null =>
  typeof v === "number" ? v : typeof v === "string" && /^\d+$/.test(v) ? Number(v) : null;

/** 按 kind 从自有题的 verify 对象合成解析；合不出来返回 ""（界面只显示答案）。 */
function explainOwnQuestion(q: OwnQuestion): string {
  const v = q.verify ?? {};
  const ans = String(q.answer);
  switch (q.kind) {
    case "arith":
      return v.expr ? `${fw(v.expr)}＝${ans}` : "";
    case "arith_missing": {
      if (!v.op || v.total == null) return "";
      if (v.missing === "b") return `${v.a}${fw(v.op)}${ans}＝${v.total}`;
      if (v.missing === "a") return `${ans}${fw(v.op)}${v.b}＝${v.total}`;
      return "";
    }
    case "count": {
      const ns = (v.groups ?? []).map((g) => g.n).filter((n) => typeof n === "number");
      if (v.ask === "total" && ns.length > 0) return `${ns.join("＋")}＝${ans}`;
      if (v.ask && v.ask !== "total") return `${v.ask}有 ${ans} 个`;
      return "";
    }
    case "compare":
      return v.a != null && v.b != null ? `${v.a}${ans}${v.b}` : "";
    case "sequence":
      return v.terms && v.terms.length > 0 ? v.terms.join("，") : "";
    case "classify": {
      const items = (v.items ?? []).filter(
        (it): it is { name: string; cat: string } => typeof it === "object" && it !== null && "cat" in it,
      );
      const n = num(ans);
      if (n == null || items.length === 0) return "";
      const byCat = new Map<string, string[]>();
      for (const it of items) {
        const list = byCat.get(it.cat) ?? [];
        list.push(it.name);
        byCat.set(it.cat, list);
      }
      for (const [cat, names] of byCat) {
        if (names.length === n) return `${cat}：${names.join("、")}，共 ${ans} 个`;
      }
      return "";
    }
    case "clock":
    case "choice_clock": {
      if (v.hour == null || v.minute == null) return "";
      const minFace = v.minute === 0 ? 12 : v.minute % 5 === 0 ? v.minute / 5 : null;
      return minFace == null
        ? `时针指着 ${v.hour}，分针走了 ${v.minute} 分，是 ${ans}`
        : `时针指着 ${v.hour}，分针指着 ${minFace}，是 ${ans}`;
    }
    case "place":
      if (v.ask === "value" && v.tens != null && v.ones != null)
        return `${v.tens} 个十和 ${v.ones} 个一合起来是 ${ans}`;
      if (v.ask === "ones" && v.num != null)
        return `${v.num} 是 ${Math.floor(v.num / 10)} 个十和 ${ans} 个一`;
      return "";
    case "pattern":
    case "choice_pattern":
      return v.cycle && v.cycle.length > 0 ? `按 ${v.cycle.join("")} 重复出现，下一个是 ${ans}` : "";
    case "money_convert":
      return v.value != null && v.from && v.to ? `${v.value} ${v.from}＝${ans} ${v.to}` : "";
    case "money_sum":
      return v.coins && v.coins.length > 0 ? `${v.coins.join("＋")}＝${ans} ${v.unit ?? ""}` : "";
    case "read":
      return v.num != null ? `${v.num} 读作 ${ans}` : "";
    case "write": {
      const m = /^(.+?)写作/.exec(q.stem);
      return m ? `${m[1]}写作 ${ans}` : `写作 ${ans}`;
    }
    case "choice":
      return v.rule ?? "";
    case "choice_compare":
      return v.a != null && v.b != null ? `${v.a}${ans}${v.b}` : "";
    case "choice_ordinal": {
      if (v.n == null) return "";
      const dir = v.from === "right" ? "从右往左数" : "从左往右数";
      return `${dir}，第 ${v.n} 个是 ${ans}`;
    }
    case "choice_count":
      return v.target != null ? `数一数，${v.target} 有 ${ans} 个` : "";
    case "choice_sequence":
      return v.terms && v.terms.length > 0 ? v.terms.join("，") : "";
    default:
      return "";
  }
}

/**
 * 自有题库：一年级 260 道（每点 4 道，原创编写与程序生成，All Rights Reserved，
 * 见 src/lib/lesson/own/own-README.md）。每点 4 道按点内顺序标难度：前 2 道基础、
 * 第 3 道标准、第 4 道挑战（与原“基础 2 / 标准 1 / 挑战 1”结构一致）；
 * 二至六年级暂无数据。静态导入进课堂包：离线单文件版和 Service Worker
 * 预缓存都只跟静态依赖，动态 import 的题库块不会被打进离线包。
 * 答案已用验算式逐题核过（见 kaiqiao-study/scripts/verify-own-grade1.py）。
 */
const QUESTION_BANK: TaxonomyQuestion[] = (() => {
  const indexInPoint = new Map<string, number>();
  return (raw as unknown as OwnQuestion[]).map((q) => {
    const i = indexInPoint.get(q.point_id) ?? 0;
    indexInPoint.set(q.point_id, i + 1);
    const difficulty: Difficulty = i <= 1 ? "basic" : i === 2 ? "standard" : "challenge";
    const isChoice = q.kind.startsWith("choice");
    const options = (q.options ?? []).map(String);
    const correct = q.verify?.correct;
    return {
      id: q.id,
      topicId: q.point_id,
      difficulty,
      type: isChoice ? "choice" : "numeric",
      prompt: q.stem,
      choices: isChoice ? options.map((text, idx) => ({ key: KEYS[idx] ?? String(idx + 1), text })) : undefined,
      answer: isChoice ? KEYS[correct ?? 0] ?? "A" : String(q.answer),
      explanation: explainOwnQuestion(q),
      verify: null,
    };
  });
})();

/** 取某知识点的全部题目，按基础 → 标准 → 挑战排好；没有返回 []。 */
export async function loadTopicQuestions(topicId: string): Promise<TaxonomyQuestion[]> {
  return QUESTION_BANK.filter((q) => q.topicId === topicId).sort(
    (a, b) => DIFFICULTY_ORDER[a.difficulty] - DIFFICULTY_ORDER[b.difficulty] || (a.id < b.id ? -1 : 1),
  );
}

/** 同步判断某知识点是否有可练题目（题库是静态导入的，无需异步）。
 *  入口按钮先用它把关：没有题的知识点不给可点的“练一练”按钮，
 *  只显示置灰的“暂无题目”，免得点开空面板。 */
export function hasTopicQuestions(topicId: string): boolean {
  return QUESTION_BANK.some((q) => q.topicId === topicId);
}

/** 正确答案的显示文本：选择题是选项文本，填空题就是答案本身。 */
export function topicAnswerText(q: TaxonomyQuestion): string {
  if (q.type === "choice") return q.choices?.find((c) => c.key === q.answer)?.text ?? q.answer;
  return q.answer;
}

/** 核对答案。选择题给的是选项 key；填空题比规范化后的文本，
 *  余数题 "2，3" 里的中文逗号和英文逗号都认。 */
export function checkTopicAnswer(q: TaxonomyQuestion, given: string): boolean {
  if (q.type === "choice") return given.trim() === q.answer;
  const norm = (s: string) => normalizeAnswer(s).replace(/，/g, ",").replace(/、/g, ",");
  return norm(given) === norm(q.answer);
}
