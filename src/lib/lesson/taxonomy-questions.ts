import raw from "./taxonomy-questions.json" with { type: "json" };
import { normalizeAnswer } from "./practice.ts";

/** 图谱题库：每个知识点 4 道固定题（基础 2、标准 1、挑战 1），来自
 *  xiaoyang111222/cn-math-taxonomy v2026.11.27（CC BY-NC 4.0）。
 *  静态导入进课堂包：离线单文件版和 Service Worker 预缓存都只跟静态
 *  依赖，动态 import 的题库块不会被打进离线包。答案已用验算式逐题核过
 *  （见 kaiqiao-study/audit-questions.py）。 */
export interface TaxonomyQuestion {
  id: string;
  topicId: string;
  type: "numeric" | "choice";
  difficulty: "basic" | "standard" | "challenge";
  prompt: string;
  /** 选择题存选项 key（"A"）；填空题存答案本身。余数题写成 "商，余数"。 */
  answer: string;
  explanation: string;
  /** 生成时留下的验算式；概念题为 null。 */
  verify: string | null;
  choices?: { key: string; text: string }[];
}

export const DIFFICULTY_LABEL: Record<TaxonomyQuestion["difficulty"], string> = {
  basic: "基础",
  standard: "标准",
  challenge: "挑战",
};

const DIFFICULTY_ORDER: Record<TaxonomyQuestion["difficulty"], number> = { basic: 0, standard: 1, challenge: 2 };

type RawQuestions = { questions: TaxonomyQuestion[] };

const ALL: TaxonomyQuestion[] = (raw as RawQuestions).questions;

/** 取某知识点的全部题目，按基础 → 标准 → 挑战排好；没有返回 []。 */
export async function loadTopicQuestions(topicId: string): Promise<TaxonomyQuestion[]> {
  return ALL
    .filter((q) => q.topicId === topicId)
    .sort((a, b) => DIFFICULTY_ORDER[a.difficulty] - DIFFICULTY_ORDER[b.difficulty] || (a.id < b.id ? -1 : 1));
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
