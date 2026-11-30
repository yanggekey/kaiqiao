/** 知识图谱小学数学映射：知识点数量、单元映射有效、每点都有诊断题。 */
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { TAXONOMY_TOPICS, topicsByUnit, topicById, traceBack, type TaxonomyTopic } from "./taxonomy.ts";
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
