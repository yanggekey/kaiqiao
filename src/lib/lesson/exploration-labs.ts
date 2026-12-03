export const labIDs = ["shape", "privacy", "check", "sample", "next", "float", "heat", "contour"] as const;
export type LabId = typeof labIDs[number];
export type Shape = "三角形" | "正方形" | "圆形";
export type Color = "红" | "蓝";
export type ShapeExample = { id: string; shape: Shape; color: Color; label: Shape };
export const shapeExamples: ShapeExample[] = [
  { id: "triangle-a", shape: "三角形", color: "红", label: "三角形" },
  { id: "triangle-b", shape: "三角形", color: "红", label: "三角形" },
  { id: "square", shape: "正方形", color: "蓝", label: "正方形" },
  { id: "triangle-blue", shape: "三角形", color: "蓝", label: "三角形" },
  { id: "circle", shape: "圆形", color: "红", label: "三角形" },
];
export const shapeTests = [shapeExamples[3], shapeExamples[4], shapeExamples[2]];

export function classifyShape(examples: ShapeExample[], test: Pick<ShapeExample, "shape" | "color">): Shape | undefined {
  // 玩具分类器按「形状、颜色各有多大区分力」决定先用哪项匹配，最后从例子的标签投票。
  const groups = new Map<Shape, Set<Color>>();
  for (const { shape, color } of examples) {
    const colors = groups.get(shape) ?? new Set<Color>();
    colors.add(color);
    groups.set(shape, colors);
  }
  const shapeFirst = [...groups.values()].some(colors => colors.size > 1);
  const matches = examples.map(example => ({
    label: example.label,
    score: (example.shape === test.shape ? (shapeFirst ? 2 : 1) : 0) + (example.color === test.color ? (shapeFirst ? 1 : 2) : 0),
  }));
  const best = Math.max(...matches.map(x => x.score));
  if (best <= 0) return undefined;
  const votes = new Map<Shape, number>();
  for (const { label, score } of matches) if (score === best) votes.set(label, (votes.get(label) ?? 0) + 1);
  return [...votes].sort((a, b) => b[1] - a[1])[0]?.[0];
}

export function countColors(values: Color[]) {
  const red = values.filter(x => x === "红").length;
  return { red, blue: values.length - red };
}

type Storage = Pick<globalThis.Storage, "getItem" | "setItem">;
const key = "quanlan-exploration-badges-v1";

export function readLabBadges(storage: Storage | null | undefined): LabId[] {
  try {
    const value: unknown = JSON.parse(storage?.getItem(key) ?? "[]");
    return Array.isArray(value) ? labIDs.filter(id => value.includes(id)) : [];
  } catch { return []; }
}

export function saveLabBadge(storage: Storage | null | undefined, badge: LabId): LabId[] {
  const next = [...new Set([...readLabBadges(storage), badge])];
  try { storage?.setItem(key, JSON.stringify(next)); } catch { /* 暂时不能保存，仍可完成实验 */ }
  return next;
}
