import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { checkTopicAnswer, loadTopicQuestions, topicAnswerText, type TaxonomyQuestion } from "./taxonomy-questions.ts";
import { TAXONOMY_TOPICS } from "./taxonomy.ts";

describe("taxonomy-questions", () => {
  it("数一数有 4 道，按基础→标准→挑战排", async () => {
    const qs = await loadTopicQuestions("own_g1_001");
    assert.equal(qs.length, 4);
    assert.deepEqual(qs.map((q) => q.difficulty), ["basic", "basic", "standard", "challenge"]);
    assert.equal(qs[0].prompt, "篮子里有 4 个香蕉、3 个苹果，一共有几个水果？");
    assert.equal(qs[0].answer, "7");
    assert.equal(qs[0].explanation, "4＋3＝7");
  });
  it("不存在的知识点返回空数组", async () => {
    assert.deepEqual(await loadTopicQuestions("own_nope"), []);
  });
  it("每个知识点恰好 4 道题；每道题都有题干、答案和解析；选择题的选项里有正确答案", async () => {
    for (const t of TAXONOMY_TOPICS) {
      const qs = await loadTopicQuestions(t.id);
      assert.equal(qs.length, 4, `${t.id} 应有 4 道题`);
      for (const q of qs) {
        assert.ok(q.prompt.length > 0);
        assert.ok(q.answer.length > 0);
        assert.ok(q.explanation.length > 0, `${q.id} 应有解析`);
        if (q.type === "choice") {
          assert.ok(q.choices && q.choices.some((c) => c.key === q.answer));
          assert.equal(topicAnswerText(q), q.choices!.find((c) => c.key === q.answer)!.text);
        }
      }
    }
  });
  it("核对：选择题认 key，填空题认规范化文本，余数题中英文逗号都认", () => {
    const choice: TaxonomyQuestion = { id: "x", topicId: "t", type: "choice", difficulty: "basic", prompt: "p", answer: "B", explanation: "e", verify: null, choices: [{ key: "A", text: "1" }, { key: "B", text: "2" }] };
    assert.equal(checkTopicAnswer(choice, "B"), true);
    assert.equal(checkTopicAnswer(choice, "A"), false);
    const fill: TaxonomyQuestion = { id: "y", topicId: "t", type: "numeric", difficulty: "basic", prompt: "p", answer: "2，3", explanation: "e", verify: null };
    assert.equal(checkTopicAnswer(fill, "2,3"), true);
    assert.equal(checkTopicAnswer(fill, "2，3"), true);
    assert.equal(checkTopicAnswer(fill, "2，4"), false);
    assert.equal(checkTopicAnswer(fill, " 2，3 "), true);
  });
});
