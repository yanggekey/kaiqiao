/** 郑州全览文化传媒有限公司 保留所有权利（All Rights Reserved）。 */
import rawPoints1 from "./own/own-grade1-points.json" with { type: "json" };
import rawPoints2 from "./own/own-grade2-points.json" with { type: "json" };
import rawPoints3 from "./own/own-grade3-points.json" with { type: "json" };
import rawPoints4 from "./own/own-grade4-points.json" with { type: "json" };
import rawPoints5 from "./own/own-grade5-points.json" with { type: "json" };
import rawPoints6 from "./own/own-grade6-points.json" with { type: "json" };
import rawQuestions1 from "./own/own-grade1-questions.json" with { type: "json" };
import rawQuestions2 from "./own/own-grade2-questions.json" with { type: "json" };
import rawQuestions3 from "./own/own-grade3-questions.json" with { type: "json" };
import rawQuestions4 from "./own/own-grade4-questions.json" with { type: "json" };
import rawQuestions5 from "./own/own-grade5-questions.json" with { type: "json" };
import rawQuestions6 from "./own/own-grade6-questions.json" with { type: "json" };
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
  /** 开窍自写的母题多步解答（仅逐题核对并绑定诊断题编号的单元母题有，见 verified_for；其余退回答案自然分句）。 */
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
  /** verified_for：已逐题核对的诊断题编号（own_gN_qNNN）；未核对为 null，一律不挂接。 */
  solutions: { unit: string; steps: string[]; verified_for: string | null }[];
}

/**
 * 自有知识图谱：一至六年级 428 个知识点（一年级 65 个、二年级 76 个、
 * 三年级 79 个、四年级 78 个、五年级 64 个、六年级 66 个；先修边 494 条，
 * 原创编写与程序生成，All Rights Reserved，见 src/lib/lesson/own/own-README.md）。
 * 诊断题取本知识点的第一道自有题（题干与答案）；母题精讲步骤优先用保全的
 * 自写 solution_steps，但只挂接逐题核对过的解答：解答的 verified_for 须等于
 * 该单元母题的诊断题编号（own_gN_qNNN），且末步与诊断题答案逐字一致。
 * 未核对（verified_for 为 null）或题号不符的解答一律不挂接，退回答案分句。
 * 逐题核对方法见 own-model-solutions.json 的 verify_note：逐条读解答的每一步，
 * 确认每一步讲的对象、步骤与所绑诊断题一一对应，通过后把 verified_for 填上题号。
 */
const POINTS = [
  ...(rawPoints1 as unknown as OwnPoint[]),
  ...(rawPoints2 as unknown as OwnPoint[]),
  ...(rawPoints3 as unknown as OwnPoint[]),
  ...(rawPoints4 as unknown as OwnPoint[]),
  ...(rawPoints5 as unknown as OwnPoint[]),
  ...(rawPoints6 as unknown as OwnPoint[]),
];
const QUESTIONS = [
  ...(rawQuestions1 as unknown as OwnQuestion[]),
  ...(rawQuestions2 as unknown as OwnQuestion[]),
  ...(rawQuestions3 as unknown as OwnQuestion[]),
  ...(rawQuestions4 as unknown as OwnQuestion[]),
  ...(rawQuestions5 as unknown as OwnQuestion[]),
  ...(rawQuestions6 as unknown as OwnQuestion[]),
];
const SOLUTIONS = (rawSolutions as unknown as OwnSolutions).solutions;

/**
 * 2012 版单元名 → 人教版 2024 新版单元 id（按内容对应）。
 * 一年级：2024 新版没有对应单元的（位置、认识钟表、分类与整理、找规律）
 * 映射为 null：知识点不挂单元，收进图谱题库“其他知识点”，仍可练题与回溯。
 * 二年级：2024 新版把表内乘除提前、删掉了角的初步认识、观察物体、图形的
 * 运动、混合运算、克和千克和两个数学广角单元；100 以内的加法和减法（二）
 * 在 2024 新版二年级也没有对应单元（其内容归入一年级下册 100 以内加减法
 * 单元，不跨年级挂接）。以上 8 个单元共 31 个点映射为 null，同样收进
 * “其他知识点”。数据收集整理对 2024 新版“分类与整理”（即数据收集单元）。
 * 三年级：2024 新版三年级上册只剩观察物体、混合运算、毫米分米和千米、
 * 多位数乘一位数、线和角、分数的初步认识 6 个教学单元（另有两个综合实践
 * 和 1 个选学数学广角）；时、分、秒、万以内的加法和减法（一）（二）、
 * 倍的认识、两位数乘两位数、集合、位置与方向（一）在 2024 新版三年级
 * 已无对应单元（内容或下放到低年级、或移到四年级），不跨年级挂接，
 * 共 30 个点为 null。长方形和正方形后置到三年级下册（三下“长方形和
 * 正方形（周长）”），同年级跨册挂接；复式统计表对三下“数据的收集与
 * 整理”；年、月、日对三下综合实践“年、月、日的秘密”（与一年级认识
 * 人民币对下册综合实践“欢乐购物街”同例）；搭配（二）对三上选学
 * “数学广角——搭配问题”。
 * 四年级：2024 新版四年级上册删掉了公顷和平方千米（移到五年级上册
 * 多边形的面积）、除数是两位数的除法、数学广角——优化，不跨年级挂接，
 * 共 12 个点为 null；大数的认识对“万以上数的认识”，三位数乘两位数对
 * “多位数乘两位数”。四年级下册 2024 新版 2027 年春季才启用，现行
 * 沿用 2012 旧版目录（见 curriculum.ts 的 fallback），下册 9 个单元
 * 映射到 pep-（2012）单元 id，待新版目录公布后再改 pep24。
 * 五年级：2024 新版五年级上册删掉了位置（移到六年级上册确定位置）、
 * 数学广角——植树问题，不跨年级挂接；简易方程只保留用字母表示数和
 * 等式的性质（解方程已调整到初中），解方程的两点另见 POINT_2024；
 * 五年级下册同四年级下册，沿用 2012 目录映射到 pep- 单元 id。
 * 六年级：2024 新版六年级上册删掉了比、扇形统计图、数学广角——数与形，
 * 不跨年级挂接，共 11 个点为 null（圆单元里的“扇形的认识”是图形不是
 * 统计图，不硬挂）；百分数（一）对“百分数”。六年级下册同上，沿用
 * 2012 目录映射到 pep- 单元 id。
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
  "长度单位": "pep24-2a-5",
  "表内乘法（一）": "pep24-2a-2",
  "表内除法（一）": "pep24-2a-3",
  "表内乘法（二）": "pep24-2a-7",
  "表内除法（二）": "pep24-2a-7",
  "认识时间": "pep24-2b-1",
  "数据收集整理": "pep24-2a-1",
  "有余数的除法": "pep24-2b-2",
  "万以内数的认识": "pep24-2b-4",
  "100 以内的加法和减法（二）": null,
  "角的初步认识": null,
  "观察物体（一）": null,
  "数学广角——搭配（一）": null,
  "图形的运动（一）": null,
  "混合运算": null,
  "克和千克": null,
  "数学广角——推理": null,
  // 三年级（2012 版 17 个单元）：挂上 10 个单元共 49 个点，null 7 个单元共 30 个点。
  "时、分、秒": null,
  "万以内的加法和减法（一）": null,
  "测量": "pep24-3a-3",
  "万以内的加法和减法（二）": null,
  "倍的认识": null,
  "多位数乘一位数": "pep24-3a-5",
  "长方形和正方形": "pep24-3b-3",
  "分数的初步认识": "pep24-3a-8",
  "数学广角——集合": null,
  "位置与方向（一）": null,
  "除数是一位数的除法": "pep24-3b-2",
  "复式统计表": "pep24-3b-5",
  "两位数乘两位数": null,
  "面积": "pep24-3b-4",
  "年、月、日": "pep24-3b-6",
  "小数的初步认识": "pep24-3b-7",
  "数学广角——搭配（二）": "pep24-3a-10",
  // 四年级上册（2012 版 8 个单元）：挂上 5 个单元共 25 个点，null 3 个单元共 12 个点。
  "大数的认识": "pep24-4a-1",
  "公顷和平方千米": null,
  "角的度量": "pep24-4a-3",
  "三位数乘两位数": "pep24-4a-4",
  "平行四边形和梯形": "pep24-4a-6",
  "除数是两位数的除法": null,
  "条形统计图": "pep24-4a-7",
  "数学广角——优化": null,
  // 四年级下册：2024 新版未出，沿用 2012 目录（pep- id），9 个单元 41 个点全挂上。
  "四则运算": "pep-4b-1",
  "观察物体（二）": "pep-4b-2",
  "运算定律": "pep-4b-3",
  "小数的意义和性质": "pep-4b-4",
  "三角形": "pep-4b-5",
  "小数的加法和减法": "pep-4b-6",
  "图形的运动（二）": "pep-4b-7",
  "平均数与条形统计图": "pep-4b-8",
  "数学广角——鸡兔同笼": "pep-4b-9",
  // 五年级上册（2012 版 7 个单元）：挂上 5 个单元共 22 个点（简易方程 5 点中 2 点另见 POINT_2024），null 2 个单元共 7 个点。
  // “位置”与一年级同名同为 null，共用上面已有的 "位置": null 一条，不重复写。
  "小数乘法": "pep24-5a-2",
  "小数除法": "pep24-5a-3",
  "可能性": "pep24-5a-8",
  "简易方程": "pep24-5a-5",
  "多边形的面积": "pep24-5a-6",
  "数学广角——植树问题": null,
  // 五年级下册：2024 新版未出，沿用 2012 目录（pep- id），8 个单元 33 个点全挂上。
  "观察物体（三）": "pep-5b-1",
  "因数与倍数": "pep-5b-2",
  "长方体和正方体": "pep-5b-3",
  "分数的意义和性质": "pep-5b-4",
  "图形的运动（三）": "pep-5b-5",
  "分数的加法和减法": "pep-5b-6",
  "折线统计图": "pep-5b-7",
  "数学广角——找次品": "pep-5b-8",
  // 六年级上册（2012 版 8 个单元）：挂上 5 个单元共 26 个点，null 3 个单元共 11 个点。
  "分数乘法": "pep24-6a-2",
  "位置与方向（二）": "pep24-6a-1",
  "分数除法": "pep24-6a-3",
  "比": null,
  "圆": "pep24-6a-5",
  "百分数（一）": "pep24-6a-7",
  "扇形统计图": null,
  "数学广角——数与形": null,
  // 六年级下册：2024 新版未出，沿用 2012 目录（pep- id），6 个单元 29 个点全挂上。
  "负数": "pep-6b-1",
  "百分数（二）": "pep-6b-2",
  "圆柱与圆锥": "pep-6b-3",
  "比例": "pep-6b-4",
  "数学广角——鸽巢问题": "pep-6b-5",
  "整理和复习": "pep-6b-6",
};

/** “100 以内的加法和减法（一）”按点拆分：进位/退位/小括号/混合属于笔算单元。
 * “测量”按点拆分：认识吨、质量单位的换算属于三上综合实践“曹冲称象的
 * 故事”（称重情境学质量单位），其余长度单位点属于“毫米、分米和千米”。
 * “简易方程”按点拆分：解简易方程、列方程解决问题在 2024 新版五年级上册
 * 已无对应单元（解方程已调整到初中），映射为 null；用字母表示数、运算
 * 定律和计算公式、等式的性质仍属“用字母表示数和数量关系”单元。
 * POINT_2024 的值可为 null（按点不挂单元），查表时须用 in 判存在，不能用 ??。 */
const POINT_2024: Record<string, string | null> = {
  "own_g1_058": "pep24-1b-5",
  "own_g1_060": "pep24-1b-5",
  "own_g1_061": "pep24-1b-5",
  "own_g1_062": "pep24-1b-5",
  "own_g3_015": "pep24-3a-4",
  "own_g3_016": "pep24-3a-4",
  "own_g5_021": null,
  "own_g5_022": null,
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
    kaiqiao_unit: p.id in POINT_2024 ? POINT_2024[p.id] : (UNIT_2024[p.unit] ?? null),
    match_quality: "自有",
    match_note: "自有知识点（原创编写与程序生成）",
    prerequisites: p.prerequisites
      .filter((id) => POINT_BY_ID.has(id))
      .map((id) => ({ id, name: POINT_BY_ID.get(id)!.name, strength: "hard" as const })),
  };
}

export const TAXONOMY_TOPICS: TaxonomyTopic[] = POINTS.map(toTopic);

/**
 * 母题挂接的判定（Bug 3）：保全的母题解答只能挂到它逐题核对过的那道诊断题上。
 * 仅当以下两条同时成立时才挂接：
 * ① 解答的 verified_for 非空，且等于该单元母题的诊断题编号（own_gN_qNNN）；
 * ② 解答末步与该诊断题答案逐字一致。
 * 只比答案不够：两道不同的题可能碰巧答案相同（如诊断题问牙膏盒、解答讲积木盒，
 * 答案都是“长方体”），必须用题号绑定。任一条件不成立都不挂接，母题精讲退回
 * splitAnswerSteps 的答案自然分句。diagnosticQuestionId 取 FIRST_QUESTION 里
 * 该母题第一道自有题的 id。
 */
export function attachModelSolution(
  solution: { steps: string[]; verified_for: string | null },
  model: TaxonomyTopic | undefined,
  diagnosticQuestionId: string | undefined,
): boolean {
  if (!model || !diagnosticQuestionId) return false;
  if (!solution.verified_for || solution.verified_for !== diagnosticQuestionId) return false;
  if (solution.steps.length === 0) return false;
  return solution.steps[solution.steps.length - 1] === model.diagnostic_question.answer;
}

/**
 * 保全的母题解答挂接到单元母题上：仅挂接逐题核对并绑定了诊断题编号的解答。
 * 其余单元的母题解答仍保存在 own-model-solutions.json，逐题核对（填 verified_for）后恢复挂接。
 */
{
  const solutionByUnit = new Map(SOLUTIONS.map((s) => [s.unit, s]));
  const byUnit = new Map<string, TaxonomyTopic[]>();
  for (const t of TAXONOMY_TOPICS) {
    if (!t.kaiqiao_unit) continue;
    const list = byUnit.get(t.kaiqiao_unit) ?? [];
    list.push(t);
    byUnit.set(t.kaiqiao_unit, list);
  }
  for (const [unit, solution] of solutionByUnit) {
    const topics = byUnit.get(unit);
    if (!topics) continue;
    const model = modelTopic(topics);
    if (!model) continue;
    const diagnosticQuestionId = FIRST_QUESTION.get(model.id)?.id;
    if (attachModelSolution(solution, model, diagnosticQuestionId)) {
      model.solution_steps = [...solution.steps];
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
