import assert from "node:assert/strict";
import { test } from "node:test";
import { classifyShape, countColors, readLabBadges, saveLabBadge, shapeExamples, shapeTests } from "./exploration-labs.ts";

test("分类器能表现样本单一和标签错误，补例和更正后都认对", () => {
  const starter = shapeExamples.slice(0, 3);
  const outcomes = (examples: typeof shapeExamples) => shapeTests.map(card => classifyShape(examples, card));
  assert.equal(classifyShape([], shapeTests[0]), undefined);
  assert.deepEqual(outcomes(starter), ["正方形", "三角形", "正方形"]);
  assert.deepEqual(outcomes(shapeExamples.slice(0, 4)), ["三角形", "三角形", "正方形"]);
  assert.deepEqual(outcomes(shapeExamples), ["三角形", "三角形", "正方形"]);
  const fixed = shapeExamples.map(card => ({ ...card, label: card.shape }));
  assert.deepEqual(outcomes(fixed), shapeTests.map(card => card.shape));
});

test("频数来自当前例子，离线只保存有效徽章", () => {
  assert.deepEqual(countColors(["红", "红", "蓝", "蓝", "蓝"]), { red: 2, blue: 3 });
  const values = new Map<string, string>();
  const store = { getItem: (key: string) => values.get(key) ?? null, setItem: (key: string, value: string) => values.set(key, value) };
  assert.deepEqual(readLabBadges(store), []);
  saveLabBadge(store, "shape");
  saveLabBadge(store, "privacy");
  saveLabBadge(store, "shape");
  assert.deepEqual(readLabBadges(store), ["shape", "privacy"]);
  values.set("quanlan-exploration-badges-v1", '["privacy", "unknown", "privacy"]');
  assert.deepEqual(readLabBadges(store), ["privacy"]);
  assert.deepEqual(saveLabBadge(undefined, "shape"), ["shape"]);
});
