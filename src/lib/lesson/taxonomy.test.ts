/** 知识图谱小学数学映射：知识点数量、单元映射有效、每点都有诊断题。 */
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { TAXONOMY_TOPICS, topicsByUnit } from "./taxonomy.ts";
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
