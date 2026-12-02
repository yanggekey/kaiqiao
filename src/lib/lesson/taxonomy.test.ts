/** 郑州全览文化传媒有限公司 保留所有权利（All Rights Reserved）。 */
/** 自有知识图谱（一至六年级）：知识点数量、单元映射有效、每点都有诊断题。 */
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { TAXONOMY_TOPICS, attachModelSolution, modelSteps, modelTopic, splitAnswerSteps, topoSortTopics, topicsByUnit, topicById, traceBack, type TaxonomyTopic } from "./taxonomy.ts";
import { PEP_MATH, PEP_MATH_2012 } from "./curriculum.ts";
import rawSolutions from "./own/own-model-solutions.json" with { type: "json" };

function allUnitIds(): Set<string> {
  const ids = new Set<string>();
  for (const edition of [PEP_MATH, PEP_MATH_2012]) {
    for (const units of Object.values(edition.catalog)) {
      for (const u of units ?? []) ids.add(u.id);
    }
  }
  return ids;
}

const byName = (name: string): TaxonomyTopic => {
  const t = TAXONOMY_TOPICS.find((x) => x.name === name);
  assert.ok(t, `应有知识点 ${name}`);
  return t!;
};

describe("自有知识图谱（一至六年级）", () => {
  it("共 428 个知识点，104 个未挂上对应单元（收进“其他知识点”）", () => {
    assert.equal(TAXONOMY_TOPICS.length, 428);
    assert.equal(TAXONOMY_TOPICS.filter((t) => !t.kaiqiao_unit).length, 104);
  });
  it("一年级 65 个知识点，11 个未挂上 2024 新版单元（收进“其他知识点”）", () => {
    const g1 = TAXONOMY_TOPICS.filter((t) => t.grade === 1);
    assert.equal(g1.length, 65);
    assert.equal(g1.filter((t) => !t.kaiqiao_unit).length, 11);
  });
  it("二年级 76 个知识点，31 个未挂上 2024 新版单元（收进“其他知识点”）", () => {
    const g2 = TAXONOMY_TOPICS.filter((t) => t.grade === 2);
    assert.equal(g2.length, 76);
    assert.equal(g2.filter((t) => !t.kaiqiao_unit).length, 31);
  });
  it("三年级 79 个知识点，30 个未挂上 2024 新版单元（收进“其他知识点”）", () => {
    const g3 = TAXONOMY_TOPICS.filter((t) => t.grade === 3);
    assert.equal(g3.length, 79);
    assert.equal(g3.filter((t) => !t.kaiqiao_unit).length, 30);
  });
  it("四年级 78 个知识点，12 个未挂上 2024 新版单元（收进“其他知识点”）", () => {
    const g4 = TAXONOMY_TOPICS.filter((t) => t.grade === 4);
    assert.equal(g4.length, 78);
    assert.equal(g4.filter((t) => !t.kaiqiao_unit).length, 12);
  });
  it("五年级 64 个知识点，9 个未挂上 2024 新版单元（收进“其他知识点”）", () => {
    const g5 = TAXONOMY_TOPICS.filter((t) => t.grade === 5);
    assert.equal(g5.length, 64);
    assert.equal(g5.filter((t) => !t.kaiqiao_unit).length, 9);
  });
  it("六年级 66 个知识点，11 个未挂上 2024 新版单元（收进“其他知识点”）", () => {
    const g6 = TAXONOMY_TOPICS.filter((t) => t.grade === 6);
    assert.equal(g6.length, 66);
    assert.equal(g6.filter((t) => !t.kaiqiao_unit).length, 11);
  });
  it("有映射的单元都在课程目录里", () => {
    const ids = allUnitIds();
    for (const t of TAXONOMY_TOPICS) {
      if (t.kaiqiao_unit) assert.ok(ids.has(t.kaiqiao_unit), `${t.id} 映射到不存在的单元 ${t.kaiqiao_unit}`);
    }
  });
  it("每个知识点都有诊断题", () => {
    for (const t of TAXONOMY_TOPICS) {
      assert.ok(t.diagnostic_question.question.trim().length > 0, t.id);
      assert.ok(t.diagnostic_question.answer.trim().length > 0, t.id);
    }
  });
  it("一年级单元能查到知识点", () => {
    const sample = TAXONOMY_TOPICS.find((t) => t.kaiqiao_unit?.startsWith("pep24-1a-"));
    assert.ok(sample, "应有一年级上册的映射");
    assert.ok(topicsByUnit(sample.kaiqiao_unit!).length > 0);
  });
  it("二年级单元能查到知识点", () => {
    assert.equal(topicsByUnit("pep24-2a-2").length, 7);
    assert.equal(topicsByUnit("pep24-2b-4").length, 7);
    assert.equal(topicsByUnit("pep24-2a-1").length, 3);
  });
  it("三至六年级单元能查到知识点", () => {
    assert.equal(topicsByUnit("pep24-3a-5").length, 6);
    assert.equal(topicsByUnit("pep24-3b-2").length, 6);
    assert.equal(topicsByUnit("pep24-3b-4").length, 6);
    assert.equal(topicsByUnit("pep24-3a-4").length, 2);
    assert.equal(topicsByUnit("pep24-4a-1").length, 7);
    assert.equal(topicsByUnit("pep-4b-4").length, 6);
    assert.equal(topicsByUnit("pep24-5a-3").length, 6);
    assert.equal(topicsByUnit("pep24-5a-5").length, 3);
    assert.equal(topicsByUnit("pep-5b-4").length, 7);
    assert.equal(topicsByUnit("pep24-6a-2").length, 6);
    assert.equal(topicsByUnit("pep-6b-3").length, 7);
  });
  it("按点拆分：吨的两点挂上三上综合实践“曹冲称象的故事”，解方程的两点不挂单元", () => {
    assert.equal(topicById("own_g3_015")?.kaiqiao_unit, "pep24-3a-4");
    assert.equal(topicById("own_g3_016")?.kaiqiao_unit, "pep24-3a-4");
    assert.equal(topicById("own_g5_021")?.kaiqiao_unit, null);
    assert.equal(topicById("own_g5_022")?.kaiqiao_unit, null);
    assert.equal(topicById("own_g5_018")?.kaiqiao_unit, "pep24-5a-5");
  });
  it("四、五、六年级下册沿用 2012 目录：下册知识点挂在 pep- 单元上", () => {
    assert.equal(topicsByUnit("pep-4b-1").length, 6);
    assert.equal(topicsByUnit("pep-5b-2").length, 5);
    assert.equal(topicsByUnit("pep-6b-6").length, 4);
  });
  it("三至六年级都有知识点", () => {
    for (const grade of [3, 4, 5, 6]) {
      assert.ok(TAXONOMY_TOPICS.filter((t) => t.grade === grade).length > 0);
    }
  });
});

describe("诊断回溯 traceBack", () => {
  it("topicById 能按 id 取到知识点，不存在返回 undefined", () => {
    assert.equal(topicById(byName("认识 1～5").id)?.name, "认识 1～5");
    assert.equal(topicById("不存在的知识点"), undefined);
  });
  it("链条顺序近→远：1～5 的加法的回溯先出直接先修点，再出更远的", () => {
    // 1～5 的加法 → 1～5 的分成 → 认识 1～5 → 数一数。
    assert.deepEqual(traceBack(byName("1～5 的加法").id).map((t) => t.name), ["1～5 的分成", "认识 1～5", "数一数"]);
  });
  it("多先修点：只回溯一层时，两个直接先修点都在", () => {
    assert.deepEqual(traceBack(byName("连加、连减").id, 1).map((t) => t.name), ["6～10 的加法", "6～10 的减法"]);
  });
  it("深度上限：maxDepth 越小链条越短，0 层返回空", () => {
    const add = byName("1～5 的加法").id;
    assert.equal(traceBack(add, 1).length, 1);
    assert.equal(traceBack(add, 2).length, 2);
    assert.equal(traceBack(add, 3).length, 3);
    assert.deepEqual(traceBack(add, 0), []);
    assert.deepEqual(traceBack(add), traceBack(add, 3));
  });
  it("二年级链条：6 的乘法口诀回溯 3 层是 5、4、3 的乘法口诀", () => {
    assert.deepEqual(traceBack(byName("6 的乘法口诀").id).map((t) => t.name), ["5 的乘法口诀", "4 的乘法口诀", "3 的乘法口诀"]);
  });
  it("无先修点返回空", () => {
    assert.deepEqual(traceBack(byName("数一数").id), []);
  });
  it("不存在的 id 返回空", () => {
    assert.deepEqual(traceBack("不存在的知识点"), []);
  });
  it("菱形去重：同一先修点只出现一次", () => {
    // 6～10 的加法既是连加、连减的直接先修点，也是经 6～10 的减法到达的先修点。
    const ids = traceBack(byName("连加、连减").id).map((t) => t.name);
    assert.equal(ids.filter((n) => n === "6～10 的加法").length, 1);
    assert.equal(new Set(ids).size, ids.length);
  });
  it("环安全：小图里 A→B→C→B 不死循环，A→B→A 不重复", () => {
    const mini = (id: string, prereqIds: string[]): TaxonomyTopic => ({
      id, name: id, grade: 1, semester: "上", chapter: "", domain: "", type: "",
      description: "", mastery_criteria: [], diagnostic_question: { question: "?", answer: "!" },
      standards: [], kaiqiao_unit: null, match_quality: "", match_note: "",
      prerequisites: prereqIds.map((pid) => ({ id: pid, name: pid, strength: "hard" as const })),
    });
    const cyclic: TaxonomyTopic[] = [
      mini("A", ["B"]), mini("B", ["C"]), mini("C", ["B"]),
    ];
    assert.deepEqual(traceBack("A", 3, cyclic).map((t) => t.id), ["B", "C"]);
    const selfCycle: TaxonomyTopic[] = [mini("A", ["B"]), mini("B", ["A"])];
    assert.deepEqual(traceBack("A", 3, selfCycle).map((t) => t.id), ["B"]);
    // 注入的小图里不存在的先修 id 跳过。
    const dangling: TaxonomyTopic[] = [mini("A", ["丢了的点", "B"]), mini("B", [])];
    assert.deepEqual(traceBack("A", 3, dangling).map((t) => t.id), ["B"]);
  });
});

describe("单元讲义 topoSortTopics / modelTopic / splitAnswerSteps", () => {
  const mini = (id: string, prereqIds: string[], name = id): TaxonomyTopic => ({
    id, name, grade: 1, semester: "上", chapter: "", domain: "", type: "",
    description: "", mastery_criteria: ["掌握标准"], diagnostic_question: { question: `问 ${name}`, answer: `答 ${name}` },
    standards: [], kaiqiao_unit: null, match_quality: "", match_note: "",
    prerequisites: prereqIds.map((pid) => ({ id: pid, name: pid, strength: "hard" as const })),
  });
  const order = (topics: TaxonomyTopic[]) => topoSortTopics(topics).map((t) => t.id);

  it("无先修边时返回原顺序", () => {
    const tops = [mini("a", []), mini("b", []), mini("c", [])];
    assert.deepEqual(order(tops), ["a", "b", "c"]);
  });
  it("先修点排在前面，且不破坏其余相对顺序", () => {
    const tops = [mini("a", ["c"]), mini("b", []), mini("c", [])];
    assert.deepEqual(order(tops), ["b", "c", "a"]);
  });
  it("环安全：环内节点按原顺序追加，不死循环", () => {
    const tops = [mini("a", ["b"]), mini("b", ["a"]), mini("c", [])];
    assert.deepEqual(order(tops), ["c", "a", "b"]);
  });
  it("指向集合外的先修点不影响本集合内的排序", () => {
    const tops = [mini("a", ["外面的点"]), mini("b", [])];
    assert.deepEqual(order(tops), ["a", "b"]);
  });
  it("真实单元：pep24-1a-2（1～5 的认识和加减法）的排序遵守先修边", () => {
    const tops = topicsByUnit("pep24-1a-2");
    assert.equal(tops.length, 7);
    const sorted = topoSortTopics(tops);
    assert.deepEqual(sorted.map((t) => t.name), ["认识 1～5", "比大小", "第几", "1～5 的分成", "1～5 的加法", "1～5 的减法", "认识 0"]);
    for (const t of sorted) {
      const pos = sorted.findIndex((x) => x.id === t.id);
      for (const p of t.prerequisites.map((x) => x.id)) {
        const pPos = sorted.findIndex((x) => x.id === p);
        if (pPos >= 0) assert.ok(pPos < pos, `${t.name} 应排在先修点 ${p} 之后`);
      }
    }
  });
  it("真实单元：pep24-2a-2（1～6 的表内乘法）的排序遵守先修边", () => {
    const tops = topicsByUnit("pep24-2a-2");
    assert.equal(tops.length, 7);
    const sorted = topoSortTopics(tops);
    assert.deepEqual(sorted.map((t) => t.name), ["乘法的含义", "2 的乘法口诀", "3 的乘法口诀", "4 的乘法口诀", "5 的乘法口诀", "6 的乘法口诀", "乘加、乘减"]);
    for (const t of sorted) {
      const pos = sorted.findIndex((x) => x.id === t.id);
      for (const p of t.prerequisites.map((x) => x.id)) {
        const pPos = sorted.findIndex((x) => x.id === p);
        if (pPos >= 0) assert.ok(pPos < pos, `${t.name} 应排在先修点 ${p} 之后`);
      }
    }
  });
  it("母题选取：取排序后第一个有诊断题的点；没有诊断题时返回 undefined", () => {
    const tops = topicsByUnit("pep24-1a-2");
    assert.equal(modelTopic(tops)?.name, "认识 1～5");
    const noDiag = [mini("a", [])];
    noDiag[0].diagnostic_question = { question: "", answer: "" };
    assert.equal(modelTopic(noDiag), undefined);
    assert.equal(modelTopic([]), undefined);
  });
  it("答案分句：无分句返回单步，有分句按“；”“。”拆", () => {
    assert.deepEqual(splitAnswerSteps("把整体平均分成了几份"), ["把整体平均分成了几份"]);
    assert.deepEqual(splitAnswerSteps("先算 3×4＝12；再算 12＋5＝17。"), ["先算 3×4＝12", "再算 12＋5＝17"]);
    assert.deepEqual(splitAnswerSteps(""), [""]);
  });
  it("母题步骤：未逐题核对的保全解答一律不挂接，退回答案分句（Bug 3）", () => {
    // 认识图形（一）单元的母题是“认识长方体”：诊断题问牙膏盒（own_g1_q049），
    // 保全步骤第一步却讲积木盒，末步“长方体”只是碰巧与答案相同；该解答未经核对
    // （verified_for 为 null），现在不挂接，母题精讲退回答案分句。
    const tops = topicsByUnit("pep24-1a-4");
    const topic = modelTopic(tops)!;
    assert.equal(topic.name, "认识长方体");
    assert.equal(topic.diagnostic_question.question, "牙膏盒是（ ）。");
    assert.equal(topic.solution_steps, undefined);
    assert.deepEqual(modelSteps(topic), ["长方体"]);
  });
  it("保全的 90 个单元母题解答原样在册，每条两步、无空步骤、初始全部未核对", () => {
    const sols = (rawSolutions as { solutions: { unit: string; steps: string[]; verified_for: string | null }[] }).solutions;
    assert.equal(sols.length, 90);
    for (const s of sols) {
      assert.equal(s.steps.length, 2, `单元 ${s.unit} 应有 2 步`);
      assert.ok(s.steps.every((x) => x.trim().length > 0), `单元 ${s.unit} 有空步骤`);
      assert.equal(s.verified_for, null, `单元 ${s.unit} 初始应未核对（verified_for 为 null）`);
    }
  });
  it("未核对的解答一律不挂接：全库没有任何 topic 挂上 solution_steps（Bug 3a）", () => {
    const attached = TAXONOMY_TOPICS.filter((t) => t.solution_steps && t.solution_steps.length > 0);
    assert.equal(attached.length, 0, "初始 90 条解答全部未核对，全库应无挂接");
    // 原先挂接的 4 处（认识长方体、整十整百数乘一位数、认识复式统计表、百分数的意义与读写）现全部退回答案分句。
    for (const name of ["认识长方体", "整十、整百数乘一位数（口算）", "认识复式统计表", "百分数的意义与读写"]) {
      const t = byName(name);
      assert.equal(t.solution_steps, undefined, `${name} 应退回答案分句`);
      assert.deepEqual(modelSteps(t), splitAnswerSteps(t.diagnostic_question.answer));
    }
  });
});

describe("母题挂接须经逐题核对绑定（Bug 3）", () => {
  const mini = (id: string, question: string, answer: string): TaxonomyTopic => ({
    id, name: id, grade: 1, semester: "上", chapter: "", domain: "", type: "",
    description: "", mastery_criteria: [], diagnostic_question: { question, answer },
    standards: [], kaiqiao_unit: "pep24-1a-4", match_quality: "", match_note: "",
    prerequisites: [],
  });
  // 审计实例的保全解答：第一步讲积木盒，末步“长方体”。
  const jimuSteps = ["积木盒子有 6 个面，相对的面一样", "长方体"];

  it("(b) 注入一条 verified 绑定后，对应单元正确挂接", () => {
    // 诊断题 own_g1_q049 问牙膏盒，答案“长方体”；解答经逐题核对绑定到该题。
    const topic = mini("own_g1_013", "牙膏盒是（ ）。", "长方体");
    const solution = { steps: ["牙膏盒有平平的长方形面", "长方体"], verified_for: "own_g1_q049" };
    assert.equal(attachModelSolution(solution, topic, "own_g1_q049"), true);
    topic.solution_steps = [...solution.steps];
    assert.deepEqual(modelSteps(topic), ["牙膏盒有平平的长方形面", "长方体"]);
  });
  it("(c) 回归：答案相同但题号未绑定的解答不得挂接（牙膏盒/积木盒情形）", () => {
    const topic = mini("own_g1_013", "牙膏盒是（ ）。", "长方体");
    // 末步与答案逐字一致，但 verified_for 为 null（未核对）：不挂接。
    assert.equal(attachModelSolution({ steps: jimuSteps, verified_for: null }, topic, "own_g1_q049"), false);
    // verified_for 绑的是另一道题（数学书是 own_g1_q050，答案同样是“长方体”）：也不挂接。
    assert.equal(attachModelSolution({ steps: jimuSteps, verified_for: "own_g1_q050" }, topic, "own_g1_q049"), false);
    // 两种情形下母题精讲都退回答案分句。
    assert.deepEqual(modelSteps(topic), ["长方体"]);
  });
  it("(d) 末步与答案不一致的已绑定解答也不挂接", () => {
    const topic = mini("own_g1_013", "牙膏盒是（ ）。", "长方体");
    // 题号绑定正确，但末步“正方体”与答案“长方体”不一致：不挂接。
    const solution = { steps: ["牙膏盒有平平的长方形面", "正方体"], verified_for: "own_g1_q049" };
    assert.equal(attachModelSolution(solution, topic, "own_g1_q049"), false);
    assert.deepEqual(modelSteps(topic), ["长方体"]);
  });
  it("无母题或无诊断题编号时不挂接", () => {
    const topic = mini("own_g1_013", "牙膏盒是（ ）。", "长方体");
    const solution = { steps: ["牙膏盒有平平的长方形面", "长方体"], verified_for: "own_g1_q049" };
    assert.equal(attachModelSolution(solution, undefined, "own_g1_q049"), false);
    assert.equal(attachModelSolution(solution, topic, undefined), false);
    assert.equal(attachModelSolution({ steps: [], verified_for: "own_g1_q049" }, topic, "own_g1_q049"), false);
  });
});
