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
  standards: string[];
  /** 对应的开窍课程单元 id（如 pep24-3a-6）；未挂上的为 null（沪教版特色内容） */
  kaiqiao_unit: string | null;
  match_quality: string;
  match_note: string;
  prerequisites: string[];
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
