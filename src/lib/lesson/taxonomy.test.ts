/** 知识图谱小学数学映射：知识点数量、单元映射有效、每点都有诊断题。 */
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { TAXONOMY_TOPICS, modelSteps, modelTopic, splitAnswerSteps, topoSortTopics, topicsByUnit, topicById, traceBack, type TaxonomyTopic } from "./taxonomy.ts";
import { PEP_MATH, PEP_MATH_2012 } from "./curriculum.ts";

function allUnitIds(): Set<string> {
  const ids = new Set<string>();
  for (const edition of [PEP_MATH, PEP_MATH_2012]) {
    for (const units of Object.values(edition.catalog)) {
      for (const u of units ?? []) ids.add(u.id);
    }
  }
  return ids;
}

describe("知识图谱小学数学映射", () => {
  it("共 294 个知识点，8 个未挂上单元", () => {
    assert.equal(TAXONOMY_TOPICS.length, 294);
    assert.equal(TAXONOMY_TOPICS.filter((t) => !t.kaiqiao_unit).length, 8);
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
  it("三年级单元能查到知识点", () => {
    const sample = TAXONOMY_TOPICS.find((t) => t.kaiqiao_unit?.startsWith("pep24-3a-"));
    assert.ok(sample, "应有三年级上册的映射");
    assert.ok(topicsByUnit(sample.kaiqiao_unit!).length > 0);
  });
});

describe("诊断回溯 traceBack", () => {
  it("topicById 能按 id 取到知识点，不存在返回 undefined", () => {
    assert.equal(topicById("cnm_p079")?.name, "认识几分之一");
    assert.equal(topicById("不存在的知识点"), undefined);
  });
  it("链条顺序近→远：认识几分之一的回溯先出直接先修点，再出更远的", () => {
    // cnm_p079 的先修：cnm_p043、cnm_p278；再往前是 cnm_p038、cnm_p263、cnm_p264，最后是 cnm_p012。
    assert.deepEqual(traceBack("cnm_p079").map((t) => t.id), ["cnm_p043", "cnm_p278", "cnm_p038", "cnm_p263", "cnm_p264", "cnm_p012"]);
  });
  it("多先修点：只回溯一层时，两个直接先修点都在", () => {
    assert.deepEqual(traceBack("cnm_p079", 1).map((t) => t.id), ["cnm_p043", "cnm_p278"]);
  });
  it("深度上限：maxDepth 越小链条越短，0 层返回空", () => {
    assert.equal(traceBack("cnm_p079", 1).length, 2);
    assert.equal(traceBack("cnm_p079", 2).length, 5);
    assert.equal(traceBack("cnm_p079", 3).length, 6);
    assert.deepEqual(traceBack("cnm_p079", 0), []);
    assert.deepEqual(traceBack("cnm_p079"), traceBack("cnm_p079", 3));
  });
  it("无先修点返回空", () => {
    assert.deepEqual(traceBack("cnm_p001"), []);
  });
  it("不存在的 id 返回空", () => {
    assert.deepEqual(traceBack("不存在的知识点"), []);
  });
  it("菱形去重：同一先修点只出现一次", () => {
    // cnm_p043 既是 cnm_p079 的直接先修点，也是经 cnm_p278 到达的先修点。
    const ids = traceBack("cnm_p079").map((t) => t.id);
    assert.equal(ids.filter((id) => id === "cnm_p043").length, 1);
    assert.equal(new Set(ids).size, ids.length);
    // cnm_p001 经 cnm_p009 的两条分支都能到达，只出现一次。
    const ids9 = traceBack("cnm_p009").map((t) => t.id);
    assert.equal(ids9.filter((id) => id === "cnm_p001").length, 1);
  });
  it("环安全：小图里 A→B→C→B 不死循环，A→B→A 不重复", () => {
    const mini = (id: string, prereqIds: string[]): TaxonomyTopic => ({
      id, name: id, grade: 3, semester: "上", chapter: "", domain: "", type: "",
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
    id, name, grade: 3, semester: "上", chapter: "", domain: "", type: "",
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
  it("真实单元：pep24-3a-8（分数的初步认识）的排序遵守先修边", () => {
    const tops = topicsByUnit("pep24-3a-8");
    assert.equal(tops.length, 5);
    const sorted = topoSortTopics(tops);
    assert.deepEqual(sorted.map((t) => t.name), ["认识二分之一", "认识几分之一", "认识几分之几", "简单的分数大小比较", "同分母分数的加减法"]);
    for (const t of sorted) {
      const pos = sorted.findIndex((x) => x.id === t.id);
      for (const p of t.prerequisites.map((x) => x.id)) {
        const pPos = sorted.findIndex((x) => x.id === p);
        if (pPos >= 0) assert.ok(pPos < pos, `${t.name} 应排在先修点 ${p} 之后`);
      }
    }
  });
  it("母题选取：取排序后第一个有诊断题的点；没有诊断题时返回 undefined", () => {
    const tops = topicsByUnit("pep24-3a-8");
    assert.equal(modelTopic(tops)?.name, "认识二分之一");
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
  it("母题步骤：优先用自写的 solution_steps，末步与诊断题答案一致", () => {
    const tops = topicsByUnit("pep24-3a-8");
    const topic = modelTopic(tops)!;
    assert.deepEqual(modelSteps(topic), ["平均分成 2 份，每份是 2 份中的 1 份", "1/2"]);
    const bare = { ...topic, solution_steps: undefined };
    assert.deepEqual(modelSteps(bare), ["1/2"]);
  });
  it("全部 90 个单元母题都有至少两步解答，末步即诊断题答案", () => {
    const units = [...new Set(TAXONOMY_TOPICS.map((t) => t.kaiqiao_unit).filter(Boolean))];
    assert.equal(units.length, 90);
    for (const unit of units) {
      const topic = modelTopic(topicsByUnit(unit!));
      assert.ok(topic, `单元 ${unit} 没有母题`);
      const steps = modelSteps(topic!);
      assert.ok(steps.length >= 2, `母题 ${topic!.id} 只有 ${steps.length} 步`);
      assert.equal(steps[steps.length - 1], topic!.diagnostic_question.answer);
      assert.ok(steps.every((s) => s.trim().length > 0), `母题 ${topic!.id} 有空步骤`);
    }
  });
});
