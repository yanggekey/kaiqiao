/** 郑州全览文化传媒有限公司 保留所有权利（All Rights Reserved）。 */
/** 练一练回归：TopicPractice 的 Hooks 必须全部写在早退之前。
 *  2026-12-01 v0.22.0 预览站故障：小灯笼计时用的 useEffect 写在
 *  “题目未加载/无题/做完”早退之后，首屏 10 个 Hook、加载后 11 个，
 *  React 报 #310（Rendered more hooks than during the previous render），
 *  点任何“练一练 · 4 题”都整页崩掉。入口另有 hasTopicQuestions 把关，
 *  没题的知识点只显示置灰的“暂无题目”。 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { hasTopicQuestions, loadTopicQuestions } from "./taxonomy-questions.ts";

const src = readFileSync(new URL("../../../src/components/lesson/topic-practice.tsx", import.meta.url), "utf8");
const lines = src.split("\n");

describe("练一练 Hooks 顺序", () => {
  it("所有 Hook 调用都在第一个早退之前", () => {
    const start = lines.findIndex((l) => l.includes("export function TopicPractice"));
    assert.ok(start >= 0, "找到 TopicPractice");
    const hookLines = lines
      .map((l, i) => ({ l, i }))
      .filter(({ l, i }) => i > start && /use(State|Effect|Ref|Memo|Callback|Reducer)\s*\(/.test(l))
      .map(({ i }) => i + 1);
    const earlyReturn = lines.findIndex((l, i) => i > start && /^\s*if\s*\(.*\)\s*return\b/.test(l)) + 1;
    assert.ok(earlyReturn > 0, "找到早退");
    assert.ok(hookLines.length > 0, "找到 Hook 调用");
    for (const n of hookLines) assert.ok(n < earlyReturn, `第 ${n} 行的 Hook 在早退（第 ${earlyReturn} 行）之后`);
  });
  it("无题时有空状态文案，不崩溃", () => {
    assert.ok(src.includes("这个知识点还没有题。"), "空题文案");
    assert.ok(src.includes("题目没加载出来，稍后再试。"), "加载失败文案");
  });
});

describe("练一练入口把关", () => {
  it("hasTopicQuestions：一至六年级知识点有题，不存在的没有", async () => {
    assert.equal(hasTopicQuestions("own_g1_001"), true);
    assert.equal(hasTopicQuestions("own_g1_065"), true);
    assert.equal(hasTopicQuestions("own_g2_001"), true);
    assert.equal(hasTopicQuestions("own_g2_076"), true);
    assert.equal(hasTopicQuestions("own_g3_001"), true);
    assert.equal(hasTopicQuestions("own_g3_079"), true);
    assert.equal(hasTopicQuestions("own_g4_078"), true);
    assert.equal(hasTopicQuestions("own_g5_064"), true);
    assert.equal(hasTopicQuestions("own_g6_066"), true);
    assert.equal(hasTopicQuestions("own_g3_080"), false);
    assert.equal(hasTopicQuestions("own_nope_001"), false);
    assert.deepEqual(await loadTopicQuestions("own_nope_001"), []);
  });
});
