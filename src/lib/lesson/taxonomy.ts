import rawPoints from "./own/own-grade1-points.json" with { type: "json" };
import rawQuestions from "./own/own-grade1-questions.json" with { type: "json" };
import rawSolutions from "./own/own-model-solutions.json" with { type: "json" };

export interface TaxonomyDiagnosticQuestion {
  question: string;
  answer: string;
}

export interface TaxonomyTopic {
  id: string;
  name: string;
  grade: number;
  semester: "上" | "下";
  chapter: string;
  domain: string;
  type: string;
  description: string;
  mastery_criteria: string[];
  diagnostic_question: TaxonomyDiagnosticQuestion;
  /** 开窍自写的母题多步解答（仅保全后与新诊断题逐字一致的单元母题有；其余退回答案自然分句）。 */
  solution_steps?: string[];
  standards: string[];
  /** 对应的开窍课程单元 id（人教版 2024 新版）；无对应单元的为 null（收进图谱题库“其他知识点”） */
  kaiqiao_unit: string | null;
  match_quality: string;
  match_note: string;
  /** 先修知识点（strength 是 soft/hard 强弱标注，回溯时不区分，全部同等对待） */
  prerequisites: { id: string; name: string; strength: "soft" | "hard" }[];
}

interface OwnPoint {
  id: string;
  name: string;
  grade: number;
  volume: "上" | "下";
  unit: string;
  description: string;
  prerequisites: string[];
}

interface OwnQuestion {
  id: string;
  point_id: string;
  kind: string;
  stem: string;
  answer: string | number;
}

interface OwnSolutions {
  solutions: { unit: string; steps: string[] }[];
}

/**
 * 自有知识图谱：一年级 65 个知识点（原创编写与程序生成，All Rights Reserved，
 * 见 src/lib/lesson/own/own-README.md）。二至六年级自有题库正在分批编写，
 * 暂无数据；对应单元显示暂无状态，不报错。
 * 诊断题取本知识点的第一道自有题（题干与答案）；母题精讲步骤优先用保全的
 * 自写 solution_steps（仅末步与新诊断题答案逐字一致时挂接）。
 */
const POINTS = rawPoints as unknown as OwnPoint[];
const QUESTIONS = rawQuestions as unknown as OwnQuestion[];
const SOLUTIONS = (rawSolutions as unknown as OwnSolutions).solutions;

/**
 * 2012 版单元名 → 人教版 2024 新版单元 id（按内容对应）。
 * 2024 新版一年级没有对应单元的（位置、认识钟表、分类与整理、找规律）
 * 映射为 null：知识点不挂单元，收进图谱题库“其他知识点”，仍可练题与回溯。
 */
const UNIT_2024: Record<string, string | null> = {
  "准备课": "pep24-1a-1",
  "1～5 的认识和加减法": "pep24-1a-2",
  "6～10 的认识和加减法": "pep24-1a-3",
  "认识图形（一）": "pep24-1a-4",
  "11～20 各数的认识": "pep24-1a-5",
  "20 以内的进位加法": "pep24-1a-6",
  "认识图形（二）": "pep24-1b-1",
  "20 以内的退位减法": "pep24-1b-2",
  "100 以内数的认识": "pep24-1b-3",
  "100 以内的加法和减法（一）": "pep24-1b-4",
  "认识人民币": "pep24-1b-7",
  "位置": null,
  "认识钟表": null,
  "分类与整理": null,
  "找规律": null,
};

/** “100 以内的加法和减法（一）”按点拆分：进位/退位/小括号/混合属于笔算单元。 */
const POINT_2024: Record<string, string> = {
  "own_g1_058": "pep24-1b-5",
  "own_g1_060": "pep24-1b-5",
  "own_g1_061": "pep24-1b-5",
  "own_g1_062": "pep24-1b-5",
};

const POINT_BY_ID = new Map(POINTS.map((p) => [p.id, p]));
const FIRST_QUESTION = new Map<string, OwnQuestion>();
for (const q of QUESTIONS) {
  if (!FIRST_QUESTION.has(q.point_id)) FIRST_QUESTION.set(q.point_id, q);
}

function toTopic(p: OwnPoint): TaxonomyTopic {
  const first = FIRST_QUESTION.get(p.id);
  return {
    id: p.id,
    name: p.name,
    grade: p.grade,
    semester: p.volume,
    chapter: p.unit,
    domain: "小学数学",
    type: "知识点",
    description: p.description,
    mastery_criteria: [],
    diagnostic_question: first
      ? { question: first.stem, answer: String(first.answer) }
      : { question: "", answer: "" },
    standards: [],
    kaiqiao_unit: POINT_2024[p.id] ?? UNIT_2024[p.unit] ?? null,
    match_quality: "自有",
    match_note: "自有知识点（原创编写与程序生成）",
    prerequisites: p.prerequisites
      .filter((id) => POINT_BY_ID.has(id))
      .map((id) => ({ id, name: POINT_BY_ID.get(id)!.name, strength: "hard" as const })),
  };
}

export const TAXONOMY_TOPICS: TaxonomyTopic[] = POINTS.map(toTopic);

/**
 * 保全的母题解答挂接到单元母题上：仅当保全步骤的末步与新诊断题答案
 * 逐字一致时挂接（否则步骤答案与题目答案对不上，宁可退回答案分句）。
 * 其余单元的母题解答仍保存在 own-model-solutions.json，待自有母题重写时再配。
 */
{
  const stepsByUnit = new Map(SOLUTIONS.map((s) => [s.unit, s.steps]));
  const byUnit = new Map<string, TaxonomyTopic[]>();
  for (const t of TAXONOMY_TOPICS) {
    if (!t.kaiqiao_unit) continue;
    const list = byUnit.get(t.kaiqiao_unit) ?? [];
    list.push(t);
    byUnit.set(t.kaiqiao_unit, list);
  }
  for (const [unit, steps] of stepsByUnit) {
    const topics = byUnit.get(unit);
    if (!topics || steps.length === 0) continue;
    const model = modelTopic(topics);
    if (model && steps[steps.length - 1] === model.diagnostic_question.answer) {
      model.solution_steps = [...steps];
    }
  }
}

/** 取某一课程单元对应的知识点（按 kaiqiao_unit 匹配）。 */
export function topicsByUnit(unitId: string): TaxonomyTopic[] {
  return TAXONOMY_TOPICS.filter((t) => t.kaiqiao_unit === unitId);
}

const TOPIC_BY_ID = new Map(TAXONOMY_TOPICS.map((t) => [t.id, t]));

/** 按 id 取知识点，不存在返回 undefined。 */
export function topicById(id: string): TaxonomyTopic | undefined {
  return TOPIC_BY_ID.get(id);
}

/**
 * 按先修边拓扑排序：先修点排在前面。
 * 无边时返回原顺序；环内节点按原顺序追加（环安全，不死循环）；
 * 指向集合外的先修点不参与本集合内的排序。
 */
export function topoSortTopics(topics: TaxonomyTopic[]): TaxonomyTopic[] {
  const ids = new Set(topics.map((t) => t.id));
  const done = new Set<string>();
  const out: TaxonomyTopic[] = [];
  let progress = true;
  while (out.length < topics.length && progress) {
    progress = false;
    for (const t of topics) {
      if (done.has(t.id)) continue;
      const pres = t.prerequisites.map((p) => p.id).filter((id) => ids.has(id));
      if (pres.every((id) => done.has(id))) {
        done.add(t.id);
        out.push(t);
        progress = true;
      }
    }
  }
  // 一整轮都没排上（环）：剩余节点按原顺序追加。
  for (const t of topics) if (!done.has(t.id)) out.push(t);
  return out;
}

/** 取本单元的母题：拓扑排序后第一个有诊断题的知识点；没有返回 undefined。 */
export function modelTopic(topics: TaxonomyTopic[]): TaxonomyTopic | undefined {
  return topoSortTopics(topics).find(
    (t) => t.diagnostic_question.question.trim() && t.diagnostic_question.answer.trim(),
  );
}

/** 把诊断题答案按自然分句拆成步骤（按“；”“。”断句）；没有分句时返回单步。 */
export function splitAnswerSteps(answer: string): string[] {
  const parts = answer.split(/[；。]/).map((s) => s.trim()).filter(Boolean);
  return parts.length > 0 ? parts : [answer];
}

/** 母题精讲的步骤：优先用自写的 solution_steps；没有时退回答案自然分句。 */
export function modelSteps(topic: TaxonomyTopic): string[] {
  const steps = (topic.solution_steps ?? []).map((s) => s.trim()).filter(Boolean);
  if (steps.length > 0) return steps;
  return splitAnswerSteps(topic.diagnostic_question.answer);
}

/** 取某知识点的先修 id 列表（按数据原顺序；soft/hard 不区分）。 */
function prereqIds(topic: TaxonomyTopic): string[] {
  return topic.prerequisites.map((p) => p.id);
}

/**
 * 沿先修边广度优先回溯：最近先修点在前，最远在后。
 * 环安全：visited 集合保证同一知识点只出现一次（A→B→A 不死循环）；
 * 不存在的 id 跳过；深度不超过 maxDepth；无先修点返回 []。
 * `topics` 仅供测试注入小图，默认用全量图谱。
 */
export function traceBack(topicId: string, maxDepth = 3, topics: TaxonomyTopic[] = TAXONOMY_TOPICS): TaxonomyTopic[] {
  const byId = topics === TAXONOMY_TOPICS ? TOPIC_BY_ID : new Map(topics.map((t) => [t.id, t]));
  const out: TaxonomyTopic[] = [];
  const visited = new Set<string>([topicId]);
  let frontier: string[] = [topicId];
  for (let depth = 1; depth <= maxDepth && frontier.length > 0; depth++) {
    const next: string[] = [];
    for (const id of frontier) {
      const topic = byId.get(id);
      if (!topic) continue;
      for (const pre of prereqIds(topic)) {
        if (visited.has(pre)) continue;
        visited.add(pre);
        const preTopic = byId.get(pre);
        if (!preTopic) continue;
        out.push(preTopic);
        next.push(pre);
      }
    }
    frontier = next;
  }
  return out;
}
