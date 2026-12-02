/** 郑州全览文化传媒有限公司 保留所有权利（All Rights Reserved）。 */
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
  it("二年级：认识厘米有 4 道，按基础→标准→挑战排", async () => {
    const qs = await loadTopicQuestions("own_g2_001");
    assert.equal(qs.length, 4);
    assert.deepEqual(qs.map((q) => q.difficulty), ["basic", "basic", "standard", "challenge"]);
    assert.equal(qs[0].prompt, "下面哪个物体的长度大约是 1 厘米？");
    assert.equal(qs[0].answer, "B");
    assert.equal(qs[0].explanation, "小指甲盖的宽度大约是 1 厘米，铅笔大约 18 厘米，课桌大约 70 厘米高。");
  });
  it("二年级新题型解析都能合成", async () => {
    const find = async (pointId: string, prompt: string) => {
      const qs = await loadTopicQuestions(pointId);
      const q = qs.find((x) => x.prompt === prompt);
      assert.ok(q, `应有题目 ${prompt}`);
      return q!;
    };
    assert.equal((await find("own_g2_003", "1 米 = （ ）厘米")).explanation, "1 米＝100 厘米");
    assert.equal((await find("own_g2_032", "钟面上时针走过 9，分针指着 2，是（ ）。")).explanation, "时针走过 9，分针指着 2，是 9时10分");
    assert.equal((await find("own_g2_033", "钟面上时针走过 8，分针指着 5，是（ ）。")).explanation, "时针走过 8，分针指着 5，是 8时25分");
    assert.equal((await find("own_g2_034", "从 7时50分 到 11时40分 经过了（ ）分钟。")).explanation, "从 7时50分到 11时40分，经过 230 分钟");
    assert.equal((await find("own_g2_034", "小明 11时20分 从家出发，走了 26 分钟，到学校是（ ）。")).explanation, "11时20分，再过 26 分，是 11时46分");
    assert.equal((await find("own_g2_036", "用 1、2、3 三个数字可以组成（ ）个不同的两位数。")).explanation, "十位有 3 种选法，个位有 2 种选法，3×2＝6");
    assert.equal((await find("own_g2_037", "3 个小朋友每两人握一次手，一共握（ ）次手。")).explanation, "3 个小朋友，每两人握一次手，一共 3 次");
    assert.equal((await find("own_g2_059", "14 ÷ 5 = （ ）……（ ）")).explanation, "14÷5＝2……4");
    assert.equal((await find("own_g2_063", "一共有 16 名同学，每 5 人一组，至少需要分几组？")).explanation, "16÷5＝3……1，3 组不够，还要 1 组，共 4 组");
    assert.equal((await find("own_g2_069", "290 的近似数是（ ）（精确到 100）。")).explanation, "290 精确到 100 是 300");
  });
  it("三年级：认识钟面有 4 道，按基础→标准→挑战排", async () => {
    const qs = await loadTopicQuestions("own_g3_001");
    assert.equal(qs.length, 4);
    assert.deepEqual(qs.map((q) => q.difficulty), ["basic", "basic", "standard", "challenge"]);
    assert.equal(qs[0].prompt, "钟面上有（ ）个大格。");
    assert.equal(qs[0].answer, "B");
    assert.equal(qs[0].explanation, "钟面上有 12 个大格。");
  });
  it("三至六年级新题型解析都能合成", async () => {
    const find = async (pointId: string, prompt: string) => {
      const qs = await loadTopicQuestions(pointId);
      const q = qs.find((x) => x.prompt === prompt);
      assert.ok(q, `应有题目 ${prompt}`);
      return q!;
    };
    assert.equal((await find("own_g5_028", "一条长 150 米的小路，每隔 10 米栽一棵树，两端都栽，一共栽（ ）棵")).explanation, "150÷10＋1＝16，一共栽 16 棵");
    assert.equal((await find("own_g6_001", "9/10 × 5 = （ ）")).explanation, "(9÷10)×5＝9/2");
    assert.equal((await find("own_g6_016", "求比值：5:3 = （ ）")).explanation, "5:3＝5/3");
    assert.equal((await find("own_g5_018", "当 a = 2 时，2a+5 =（ ）")).explanation, "把 a＝2 代入，2a＋5＝9");
  });
  it("全量 1712 道题：428 个知识点每点 4 道", async () => {
    let total = 0;
    for (const t of TAXONOMY_TOPICS) total += (await loadTopicQuestions(t.id)).length;
    assert.equal(total, 1712);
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
    const rem: TaxonomyQuestion = { id: "z", topicId: "t", type: "numeric", difficulty: "basic", prompt: "p", answer: "2……4", explanation: "e", verify: null };
    assert.equal(checkTopicAnswer(rem, "2……4"), true);
    assert.equal(checkTopicAnswer(rem, "2...4"), true);
    assert.equal(checkTopicAnswer(rem, "2..4"), true);
    assert.equal(checkTopicAnswer(rem, "2……3"), false);
    assert.equal(checkTopicAnswer(rem, "2.4"), false);
  });
});
