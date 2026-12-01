import rawTopics from "./taxonomy-primary-math.json" with { type: "json" };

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
  /** 开窍自写的多步解答（仅各单元母题知识点有；末步与诊断题答案一致）。上游数据无此字段。 */
  solution_steps?: string[];
  standards: string[];
  /** 对应的开窍课程单元 id（如 pep24-3a-6）；未挂上的为 null（沪教版特色内容） */
  kaiqiao_unit: string | null;
  match_quality: string;
  match_note: string;
  /** 先修知识点（数据原样是对象数组；strength 是 soft/hard 强弱标注，回溯时不区分，全部同等对待） */
  prerequisites: { id: string; name: string; strength: "soft" | "hard" }[];
}

interface TaxonomyFile {
  source: string;
  stats: Record<string, unknown>;
  topics: TaxonomyTopic[];
}

/**
 * 知识图谱小学数学 294 个知识点：中小学知识图谱 v2026.11.27 数据包，
 * 仅取小学数学并增加开窍单元映射（CC BY-NC 4.0，见 TAXONOMY-MAPPING.md）。
 * 静态导入，随课堂按需加载，不进首屏包。
 */
const data = rawTopics as unknown as TaxonomyFile;
export const TAXONOMY_TOPICS: TaxonomyTopic[] = data.topics;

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
