/** 郑州全览文化传媒有限公司 保留所有权利（All Rights Reserved）。 */
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { checkTopicAnswer, explainOwnQuestion, loadTopicQuestions, topicAnswerText, type OwnQuestion, type TaxonomyQuestion } from "./taxonomy-questions.ts";
import raw1 from "./own/own-grade1-questions.json" with { type: "json" };
import raw2 from "./own/own-grade2-questions.json" with { type: "json" };
import raw3 from "./own/own-grade3-questions.json" with { type: "json" };
import raw4 from "./own/own-grade4-questions.json" with { type: "json" };
import raw5 from "./own/own-grade5-questions.json" with { type: "json" };
import raw6 from "./own/own-grade6-questions.json" with { type: "json" };
import { TAXONOMY_TOPICS } from "./taxonomy.ts";

/** 按题号取库里的题。 */
async function findById(pointId: string, id: string): Promise<TaxonomyQuestion> {
  const qs = await loadTopicQuestions(pointId);
  const q = qs.find((x) => x.id === id);
  assert.ok(q, `应有题目 ${id}`);
  return q!;
}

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
  it("时钟整点：4时接受等价写法，错误值判错", async () => {
    const q117 = await findById("own_g1_030", "own_g1_q117");
    assert.equal(q117.answer, "4时");
    for (const ok of ["4", "4时", "4点", "4:00", "4：00", "4时0分", " 4时 "]) assert.equal(checkTopicAnswer(q117, ok), true, `${ok} 应判对`);
    for (const bad of ["5", "3时", "4时30分", "4:30", "四时"]) assert.equal(checkTopicAnswer(q117, bad), false, `${bad} 应判错`);
    const q118 = await findById("own_g1_030", "own_g1_q118");
    assert.equal(checkTopicAnswer(q118, "10"), true);
    assert.equal(checkTopicAnswer(q118, "10:00"), true);
    assert.equal(checkTopicAnswer(q118, "9"), false);
  });
  it("时钟半点：8时半接受等价写法，错误值判错", async () => {
    const q121 = await findById("own_g1_031", "own_g1_q121");
    assert.equal(q121.answer, "8时半");
    for (const ok of ["8时半", "8半", "8点半", "8:30", "8：30", "8时30分", "8点30分"]) assert.equal(checkTopicAnswer(q121, ok), true, `${ok} 应判对`);
    for (const bad of ["8时", "8点", "8", "9时半", "8:00", "8时25分", "7时半"]) assert.equal(checkTopicAnswer(q121, bad), false, `${bad} 应判错`);
    const q122 = await findById("own_g1_031", "own_g1_q122");
    assert.equal(checkTopicAnswer(q122, "1:30"), true);
    assert.equal(checkTopicAnswer(q122, "1时"), false);
  });
  it("时钟非整点非半点：9时10分、12时5分按（时，分）比较", async () => {
    const q128 = await findById("own_g2_032", "own_g2_q128");
    assert.equal(q128.answer, "9时10分");
    for (const ok of ["9时10分", "9点10分", "9:10"]) assert.equal(checkTopicAnswer(q128, ok), true, `${ok} 应判对`);
    for (const bad of ["9时", "9:00", "9:01", "10时10分"]) assert.equal(checkTopicAnswer(q128, bad), false, `${bad} 应判错`);
    const q007 = await findById("own_g3_002", "own_g3_q007");
    assert.equal(checkTopicAnswer(q007, "12:05"), true);
    assert.equal(checkTopicAnswer(q007, "12时5分"), true);
    assert.equal(checkTopicAnswer(q007, "12:50"), false);
  });
  it("时钟时分秒：11时5分10秒要分秒都对", async () => {
    const q009 = await findById("own_g3_003", "own_g3_q009");
    assert.equal(q009.answer, "11时5分10秒");
    for (const ok of ["11时5分10秒", "11:05:10"]) assert.equal(checkTopicAnswer(q009, ok), true, `${ok} 应判对`);
    for (const bad of ["11:05", "11时5分", "11:05:11", "11时5分9秒"]) assert.equal(checkTopicAnswer(q009, bad), false, `${bad} 应判错`);
  });
  it("time_add 与 hour24 也按时钟比较", async () => {
    const q135 = await findById("own_g2_034", "own_g2_q135");
    assert.equal(q135.answer, "11时46分");
    assert.equal(checkTopicAnswer(q135, "11:46"), true);
    assert.equal(checkTopicAnswer(q135, "11时20分"), false);
    const q277 = await findById("own_g3_070", "own_g3_q277");
    assert.equal(q277.answer, "21时");
    assert.equal(checkTopicAnswer(q277, "21"), true);
    assert.equal(checkTopicAnswer(q277, "21:00"), true);
    assert.equal(checkTopicAnswer(q277, "9"), false);
  });
  it("时钟选择题仍按选项 key 比较", async () => {
    const q119 = await findById("own_g1_030", "own_g1_q119");
    assert.equal(q119.type, "choice");
    assert.equal(q119.answer, "C");
    assert.equal(checkTopicAnswer(q119, "C"), true);
    assert.equal(checkTopicAnswer(q119, "A"), false);
    assert.equal(checkTopicAnswer(q119, "1时"), false);
  });
  it("非时钟题不受影响：纯数字答案不认带单位的写法", async () => {
    const q7 = (await loadTopicQuestions("own_g1_001"))[0];
    assert.equal(q7.answer, "7");
    assert.equal(checkTopicAnswer(q7, "7"), true);
    assert.equal(checkTopicAnswer(q7, "7时"), false);
    const q133 = await findById("own_g2_034", "own_g2_q133");
    assert.equal(q133.answer, "230");
    assert.equal(checkTopicAnswer(q133, "230"), true);
    assert.equal(checkTopicAnswer(q133, "230分"), false);
    const q013 = await findById("own_g3_004", "own_g3_q013");
    assert.equal(q013.answer, "420");
    assert.equal(checkTopicAnswer(q013, "420"), true);
    assert.equal(checkTopicAnswer(q013, "7分"), false);
  });
  it("没有 kind 的旧题目仍走字符串比较", () => {
    const q: TaxonomyQuestion = { id: "x", topicId: "t", type: "numeric", difficulty: "basic", prompt: "p", answer: "4时", explanation: "e", verify: null };
    assert.equal(checkTopicAnswer(q, "4时"), true);
    assert.equal(checkTopicAnswer(q, "4"), false);
  });
  it("classify 解析按 verify.ask 取类别：q066 正方体、q065 长方体", async () => {
    assert.equal((await findById("own_g1_017", "own_g1_q066")).explanation, "正方体：魔方、骰子，共 2 个");
    assert.equal((await findById("own_g1_017", "own_g1_q065")).explanation, "长方体：牙膏盒、数学书，共 2 个");
  });
  it("classify 回归：两类数量相同时按 ask 取，不按数量猜；ask 缺失返回空", () => {
    const items = [
      { name: "牙膏盒", cat: "长方体" },
      { name: "数学书", cat: "长方体" },
      { name: "魔方", cat: "正方体" },
      { name: "骰子", cat: "正方体" },
      { name: "水杯", cat: "圆柱" },
      { name: "皮球", cat: "球" },
    ];
    const base: OwnQuestion = { id: "r", point_id: "t", kind: "classify", stem: "s", answer: 2, verify: { kind: "classify", items, ask: "正方体" } };
    assert.equal(explainOwnQuestion(base), "正方体：魔方、骰子，共 2 个");
    assert.equal(explainOwnQuestion({ ...base, verify: { kind: "classify", items, ask: "长方体" } }), "长方体：牙膏盒、数学书，共 2 个");
    assert.equal(explainOwnQuestion({ ...base, verify: { kind: "classify", items } }), "");
    assert.equal(explainOwnQuestion({ ...base, verify: { kind: "classify", items, ask: "圆柱" } }), "圆柱：水杯，共 2 个");
  });
  it("扫全库 14 道 classify 题：解析类别与 ask 一致、所列物品确属该类别", async () => {
    const raws = [...(raw1 as unknown as OwnQuestion[]), ...(raw2 as unknown as OwnQuestion[]), ...(raw3 as unknown as OwnQuestion[]), ...(raw4 as unknown as OwnQuestion[]), ...(raw5 as unknown as OwnQuestion[]), ...(raw6 as unknown as OwnQuestion[])];
    const classify = raws.filter((q) => q.kind === "classify");
    assert.equal(classify.length, 14);
    for (const raw of classify) {
      const v = raw.verify ?? {};
      const ask = v.ask;
      assert.ok(ask, `${raw.id} 应有 ask`);
      const items = ((v.items ?? []) as { name: string; cat: string }[]).filter((it) => it.cat === ask);
      assert.ok(items.length > 0, `${raw.id} 的 ${ask} 类应有物品`);
      assert.equal(items.length, Number(raw.answer), `${raw.id} 的 ${ask} 类数量应等于答案`);
      const expected = `${ask}：${items.map((it) => it.name).join("、")}，共 ${raw.answer} 个`;
      const bank = await findById(raw.point_id, raw.id);
      assert.equal(bank.explanation, expected, `${raw.id} 解析应为 ${expected}`);
    }
  });
});
