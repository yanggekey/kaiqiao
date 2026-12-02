/** 郑州全览文化传媒有限公司 保留所有权利（All Rights Reserved）。 */
import raw1 from "./own/own-grade1-questions.json" with { type: "json" };
import raw2 from "./own/own-grade2-questions.json" with { type: "json" };
import raw3 from "./own/own-grade3-questions.json" with { type: "json" };
import raw4 from "./own/own-grade4-questions.json" with { type: "json" };
import raw5 from "./own/own-grade5-questions.json" with { type: "json" };
import raw6 from "./own/own-grade6-questions.json" with { type: "json" };
import { normalizeAnswer } from "./practice.ts";

/** 难度（与题库一致） */
export type Difficulty = "basic" | "standard" | "challenge";

/** 单道题 */
export interface TaxonomyQuestion {
  id: string;
  topicId: string;
  type: "numeric" | "choice";
  difficulty: Difficulty;
  prompt: string;
  /** 选择题存选项 key（"A"）；填空题存答案本身。 */
  answer: string;
  /** 解析（由自有题的 verify 对象合成；合不出来时为空） */
  explanation: string;
  /** 验算式（自有题的结构化 verify 已用于合成解析，此处为 null） */
  verify: string | null;
  /** 自有题 kind（如 "clock"、"classify"）；判分时用它识别时钟题。 */
  kind?: string;
  choices?: { key: string; text: string }[];
}

export const DIFFICULTY_LABEL: Record<Difficulty, string> = {
  basic: "基础",
  standard: "标准",
  challenge: "挑战",
};

const DIFFICULTY_ORDER: Record<Difficulty, number> = { basic: 0, standard: 1, challenge: 2 };

interface OwnVerify {
  kind?: string;
  expr?: string;
  op?: string;
  ops?: string[];
  a?: number | string | null;
  b?: number | string | null;
  c?: number | string | null;
  total?: number | string;
  missing?: string;
  /** decimal_shift：小数点移动位数；ceil_div：每份数（per/each 二选一） */
  move?: number;
  per?: number | string;
  each?: number | string;
  /** area combo：组合图形的各部分；ratio_alloc：按比分配的份数 */
  parts?: { shape: string; l?: number; w?: number; b?: number | string; h?: number | string; sign: number }[] | number[];
  groups?: { label?: string; n?: number }[];
  ask?: string;
  terms?: (string | number)[];
  cycle?: (string | number)[];
  items?: { name?: string; cat?: string }[] | (string | number)[];
  target?: string | number;
  hour?: number;
  minute?: number;
  /** time_diff：起始/结束时刻 */
  h1?: number;
  m1?: number;
  h2?: number;
  m2?: number;
  /** time_add：起始时刻再过 add 分钟 */
  add?: number;
  /** perm2：用于排列的 3 个数字 */
  digits?: number[];
  tens?: number;
  ones?: number;
  /** place：千位/百位（万以内数的认识） */
  thousands?: number;
  hundreds?: number;
  value?: number | string;
  from?: string;
  to?: string | number;
  coins?: number[];
  unit?: string;
  num?: number;
  n?: number;
  rule?: string;
  correct?: number;
  options?: (string | number)[];
  /** 三至六年级新增（字段名与 JSON 的 verify 键一致） */
  dividend?: number;
  divisor?: number;
  start?: number;
  end?: number;
  second?: number;
  period?: string;
  year?: number;
  month?: number | string;
  data?: Record<string, number>;
  /** table：单元格表；cubes_min：从上面看到的正方形个数 */
  cells?: Record<string, number> | number;
  mode?: string;
  shape?: string;
  prop?: string;
  deg?: number;
  values?: number[] | Record<string, number>;
  length?: number;
  spacing?: number;
  /** trees：两侧都栽是 2；triangle_side：三条边长 */
  sides?: number | number[];
  heads?: number;
  legs?: number;
  base?: number;
  rate?: number | string;
  years?: number;
  part?: number;
  whole?: number;
  percent?: number;
  pattern?: string;
  formula?: string;
  l?: number;
  w?: number;
  h?: number;
  d1?: number | string;
  d2?: number | string;
  /** proportion：比例的第四项（其余三项已知时为 null） */
  d?: number | string | null;
  n1?: number;
  n2?: number;
  den?: number;
  k?: number;
  dir?: string;
  rel?: string;
  facing?: string;
  angle?: number;
  dist?: number;
  col?: number;
  row?: number;
  from_col?: number;
  from_row?: number;
  view?: string;
  heights?: number[];
  front?: number;
  top?: number;
  m?: number;
  form?: string;
  balls?: Record<string, number>;
  colors?: number;
  need?: number;
  map_cm?: number;
  scale?: number;
  real_km?: number;
  from_part?: number;
  to_part?: number;
  reading?: string;
}

/** 自有题原始结构（导出供测试构造回归用例）。 */
export interface OwnQuestion {
  id: string;
  point_id: string;
  kind: string;
  stem: string;
  answer: string | number;
  options?: (string | number)[];
  verify?: OwnVerify;
}

const KEYS = ["A", "B", "C", "D", "E", "F"];
const FW_OPS: Record<string, string> = { "+": "＋", "-": "－", "*": "×", "/": "÷", "=": "＝" };
function fw(expr: string): string {
  return expr.replace(/[+\-*/=]/g, (c) => FW_OPS[c] ?? c);
}
const num = (v: unknown): number | null =>
  typeof v === "number" ? v : typeof v === "string" && /^\d+$/.test(v) ? Number(v) : null;

/** 按 kind 从自有题的 verify 对象合成解析；合不出来返回 ""（界面只显示答案）。
 *  导出供测试直接构造回归用例。 */
export function explainOwnQuestion(q: OwnQuestion): string {
  const v = q.verify ?? {};
  const ans = String(q.answer);
  switch (q.kind) {
    case "arith":
      return v.expr ? `${fw(v.expr)}＝${ans}` : "";
    case "arith_missing": {
      if (!v.op || v.total == null) return "";
      if (v.missing === "b") return `${v.a}${fw(v.op)}${ans}＝${v.total}`;
      if (v.missing === "a") return `${ans}${fw(v.op)}${v.b}＝${v.total}`;
      if (v.missing === "total") return `${v.a}${fw(v.op)}${v.b}＝${ans}`;
      return "";
    }
    case "count": {
      const ns = (v.groups ?? []).map((g) => g.n).filter((n) => typeof n === "number");
      if (v.ask === "total" && ns.length > 0) return `${ns.join("＋")}＝${ans}`;
      if (v.ask && v.ask !== "total") return `${v.ask}有 ${ans} 个`;
      return "";
    }
    case "compare":
      return v.a != null && v.b != null ? `${v.a}${ans}${v.b}` : "";
    case "sequence":
      return v.terms && v.terms.length > 0 ? v.terms.join("，") : "";
    case "classify": {
      const items = (v.items ?? []).filter(
        (it): it is { name: string; cat: string } => typeof it === "object" && it !== null && "cat" in it,
      );
      // 按题目指定的类别（verify.ask）取物品：同一组物品里常有多个类别
      // 数量相同（如牙膏盒组长方体、正方体都是 2 个），按数量猜会讲错对象。
      // ask 缺失时不猜，返回 ""。
      const ask = v.ask;
      if (!ask || items.length === 0) return "";
      const names = items.filter((it) => it.cat === ask).map((it) => it.name);
      if (names.length === 0) return "";
      return `${ask}：${names.join("、")}，共 ${ans} 个`;
    }
    case "clock":
    case "choice_clock": {
      if (v.hour == null || v.minute == null) return "";
      const minFace = v.minute === 0 ? 12 : v.minute % 5 === 0 ? v.minute / 5 : null;
      const hourHand = v.minute === 0 ? `时针指着 ${v.hour}` : `时针在 ${v.hour} 和 ${v.hour % 12 + 1} 之间`;
      return minFace == null
        ? `${hourHand}，分针走了 ${v.minute} 分，是 ${ans}`
        : `${hourHand}，分针指着 ${minFace}，是 ${ans}`;
    }
    case "place": {
      if (v.ask === "value") {
        // 位值展开：千/百只列非零位，十/个按原样列（含 0，与一年级输出一致）。
        const parts: string[] = [];
        if (v.thousands) parts.push(`${v.thousands} 个千`);
        if (v.hundreds) parts.push(`${v.hundreds} 个百`);
        if (v.tens != null) parts.push(`${v.tens} 个十`);
        if (v.ones != null) parts.push(`${v.ones} 个一`);
        if (parts.length === 0) return "";
        const joined = parts.length === 1 ? parts[0] : `${parts.slice(0, -1).join("、")}和 ${parts[parts.length - 1]}`;
        return `${joined}合起来是 ${ans}`;
      }
      if (v.ask === "ones" && v.num != null)
        return `${v.num} 是 ${Math.floor(v.num / 10)} 个十和 ${ans} 个一`;
      if (v.ask === "hundreds" && v.num != null) return `${v.num} 的百位是 ${ans}，有 ${ans} 个百`;
      if (v.ask === "thousands" && v.num != null) return `${v.num} 的千位是 ${ans}，有 ${ans} 个千`;
      return "";
    }
    case "pattern":
    case "choice_pattern":
      return v.cycle && v.cycle.length > 0 ? `按 ${v.cycle.join("")} 重复出现，下一个是 ${ans}` : "";
    case "money_convert":
      return v.value != null && v.from && v.to ? `${v.value} ${v.from}＝${ans} ${v.to}` : "";
    case "money_sum":
      return v.coins && v.coins.length > 0 ? `${v.coins.join("＋")}＝${ans} ${v.unit ?? ""}` : "";
    case "read":
      return v.num != null ? `${v.num} 读作 ${ans}` : "";
    case "write": {
      const m = /^(.+?)写作/.exec(q.stem);
      return m ? `${m[1]}写作 ${ans}` : `写作 ${ans}`;
    }
    case "choice":
      // 有 rule 用 rule；没 rule 的（如可能性“可能/不可能/一定”）退回答案本身，不留空解析。
      return v.rule ?? ans;
    case "choice_compare":
      return v.a != null && v.b != null ? `${v.a}${ans}${v.b}` : "";
    case "choice_ordinal": {
      if (v.n == null) return "";
      const dir = v.from === "right" ? "从右往左数" : "从左往右数";
      return `${dir}，第 ${v.n} 个是 ${ans}`;
    }
    case "choice_count":
      return v.target != null ? `数一数，${v.target} 有 ${ans} 个` : "";
    case "choice_sequence":
      return v.terms && v.terms.length > 0 ? v.terms.join("，") : "";
    case "unit_convert":
      return v.value != null && v.from && v.to ? `${v.value} ${v.from}＝${ans} ${v.to}` : "";
    case "time2":
    case "choice_time2": {
      if (v.hour == null || v.minute == null) return "";
      const minFace = v.minute === 0 ? 12 : v.minute % 5 === 0 ? v.minute / 5 : null;
      const hourHand = v.minute === 0 ? `时针指着 ${v.hour}` : `时针在 ${v.hour} 和 ${v.hour % 12 + 1} 之间`;
      return minFace == null
        ? `时针走过 ${v.hour}，分针走了 ${v.minute} 分，是 ${ans}`
        : `时针走过 ${v.hour}，分针指着 ${minFace}，是 ${ans}`;
    }
    case "time_diff":
      return v.h1 != null && v.m1 != null && v.h2 != null && v.m2 != null
        ? `从 ${v.h1}时${v.m1}分到 ${v.h2}时${v.m2}分，经过 ${ans} 分钟`
        : "";
    case "time_add":
      return v.hour != null && v.minute != null && v.add != null
        ? `${v.hour}时${v.minute}分，再过 ${v.add} 分，是 ${ans}`
        : "";
    case "perm2": {
      const digits = v.digits ?? [];
      if (digits.length !== 3) return "";
      return digits.includes(0)
        ? `十位不能是 0，有 2 种选法，个位有 2 种选法，2×2＝${ans}`
        : `十位有 3 种选法，个位有 2 种选法，3×2＝${ans}`;
    }
    case "handshake":
      return v.n != null ? `${v.n} 个小朋友，每两人握一次手，一共 ${ans} 次` : "";
    case "div_rem":
      if (v.dividend != null && v.divisor != null) return `${v.dividend}÷${v.divisor}＝${ans}`;
      return v.a != null && v.b != null ? `${v.a}÷${v.b}＝${ans}` : "";
    case "div_quot": {
      const a = num(v.a);
      const b = num(v.b);
      if (a == null || b == null) return "";
      const q = Math.floor(a / b);
      const r = a % b;
      return r > 0 ? `${a}÷${b}＝${q}……${r}，取商 ${ans}` : `${a}÷${b}＝${q}，取商 ${ans}`;
    }
    case "div_ceil": {
      const a = num(v.a);
      const b = num(v.b);
      if (a == null || b == null) return "";
      const q = Math.floor(a / b);
      const r = a % b;
      return r > 0 ? `${a}÷${b}＝${q}……${r}，${q} 组不够，还要 1 组，共 ${ans} 组` : `${a}÷${b}＝${q}，正好 ${ans} 组`;
    }
    case "approx":
      // 一、二年级 verify 用 to（精确到 100）；三至六年级用 unit（省略万位后面的尾数）。
      if (v.num != null && v.to != null) return `${v.num} 精确到 ${v.to} 是 ${ans}`;
      if (v.num != null && v.unit) return `${v.num} 省略${v.unit}位后面的尾数，约是 ${ans} ${v.unit}`;
      return "";
    // ---- 三至六年级新增题型 ----
    case "angle_add":
      return v.a != null && v.b != null ? `${v.a}°＋${v.b}°＝${ans}°` : "";
    case "angle_read":
      return v.deg != null ? `另一边指着 ${v.deg}°，这个角是 ${ans} 度` : "";
    case "angle_type":
      return v.deg != null ? `${v.deg}° 是 ${ans}` : "";
    case "area": {
      if (v.shape === "para") return v.b != null && v.h != null ? `${v.b}×${v.h}＝${ans}` : "";
      if (v.shape === "tri") return v.b != null && v.h != null ? `${v.b}×${v.h}÷2＝${ans}` : "";
      if (v.shape === "trap") return v.a != null && v.b != null && v.h != null ? `（${v.a}＋${v.b}）×${v.h}÷2＝${ans}` : "";
      if (v.shape === "combo") {
        const parts = (v.parts ?? []) as { shape: string; l?: number; w?: number; b?: number | string; h?: number | string; sign: number }[];
        if (parts.length === 0) return "";
        const strs = parts.map((p, i) => {
          const s = p.shape === "tri" ? `${p.b}×${p.h}÷2` : `${p.l}×${p.w}`;
          return i === 0 ? s : p.sign < 0 ? `－${s}` : `＋${s}`;
        });
        return `${strs.join("")}＝${ans}`;
      }
      return "";
    }
    case "average": {
      const vals = Array.isArray(v.values) ? v.values : [];
      if (vals.length === 0) return "";
      const sum = vals.reduce((s, x) => s + x, 0);
      return `${vals.join("＋")}＝${sum}，${sum}÷${vals.length}＝${ans}`;
    }
    case "bignum_read":
      return v.num != null ? `${v.num} 读作 ${ans}` : "";
    case "ceil_div": {
      const total = v.total != null ? Number(v.total) : null;
      const per = v.per != null ? Number(v.per) : v.each != null ? Number(v.each) : null;
      if (total == null || per == null) return "";
      if (v.mode === "floor") return `${total}÷${per}，商取整是 ${ans}`;
      const quo = Math.floor(total / per);
      const rem = Math.round((total - quo * per) * 100) / 100;
      return rem > 0 ? `${total}÷${per}＝${quo}……${rem}，余下的还要 1，共 ${ans}` : `${total}÷${per}＝${quo}，正好 ${ans}`;
    }
    case "chart": {
      const data = v.data ?? {};
      const entries = Object.entries(data);
      if (entries.length === 0) return "";
      if (v.ask === "max" || v.ask === "min") {
        const [k, val] = entries.reduce((best, cur) => (v.ask === "max" ? cur[1] > best[1] : cur[1] < best[1]) ? cur : best);
        return `${k} ${val} 毫米，${v.ask === "max" ? "最多" : "最少"}的是 ${ans}`;
      }
      if (v.ask === "value" && v.month) return `${v.month}的降水量是 ${ans} 毫米`;
      if (v.ask === "diff") {
        const vals = entries.map(([, x]) => x);
        const mx = Math.max(...vals);
        const mn = Math.min(...vals);
        return `最多 ${mx} 毫米，最少 ${mn} 毫米，相差 ${mx}－${mn}＝${ans} 毫米`;
      }
      return "";
    }
    case "chart_count":
      return v.total != null && v.percent != null ? `${v.total}×${v.percent}%＝${ans}` : "";
    case "chart_rate":
      return v.part != null && v.total != null ? `${v.part}÷${v.total}＝${ans}` : "";
    case "chick_rabbit": {
      if (v.heads == null || v.legs == null) return "";
      // 问 2 只脚/2 个轮子的（鸡、摩托车）：假设全是 4 只脚/4 个轮子的。
      // 问 4 只脚/4 个轮子的（兔、小汽车）：假设全是 2 只脚/2 个轮子的。
      const two = v.ask === "鸡" || v.ask === "摩托车";
      const unit = v.ask === "汽车" || v.ask === "摩托车" ? "个轮子" : "只脚";
      const count = v.ask === "汽车" || v.ask === "摩托车" ? "辆" : "只";
      if (two) return `假设全是 4 ${unit}的，${v.heads}×4＝${v.heads * 4} ${unit}，多了 ${v.heads * 4 - v.legs} ${unit}，每只${v.ask}比 4 ${unit}的少 2 ${unit}，${v.ask}有 ${ans} ${count}`;
      if (v.ask === "兔" || v.ask === "汽车") return `假设全是 2 ${unit}的，${v.heads}×2＝${v.heads * 2} ${unit}，少了 ${v.legs - v.heads * 2} ${unit}，每只${v.ask}比 2 ${unit}的多 2 ${unit}，${v.ask}有 ${ans} ${count}`;
      return "";
    }
    case "choice_chart": {
      const data = v.data ?? {};
      const entries = Object.entries(data);
      if (v.ask === "max" && entries.length > 0) {
        const [k, val] = entries.reduce((best, cur) => (cur[1] > best[1] ? cur : best));
        return `${k} ${val} 毫米，是最多的，${ans} 降水量最多`;
      }
      if (v.ask === "rise") return `降水量上升最快的是 ${ans}`;
      return "";
    }
    case "choice_dec_compare":
      return v.a != null && v.b != null ? `${v.a}${ans}${v.b}` : "";
    case "choice_defective":
    case "defective": {
      const n = v.n;
      const k = num(ans);
      if (n == null || k == null) return "";
      return `3 的 ${k} 次方是 ${3 ** k}，${3 ** k}≥${n}，${k} 次能保证找出次品`;
    }
    case "choice_factor": {
      if (v.ask === "factor") return `${ans} 是 ${v.n} 的因数`;
      if (v.ask === "multiple") return `${ans} 是 ${v.n} 的倍数`;
      if (v.ask === "multiple10") return `${ans} 既是 2 的倍数又是 5 的倍数`;
      if (v.ask === "prime") return `${ans} 是质数`;
      if (v.ask === "composite") return `${ans} 是合数`;
      if (v.ask === "odd") return `${ans} 是奇数`;
      if (v.ask === "even") return `${ans} 是偶数`;
      return "";
    }
    case "choice_frac_compare":
      return v.n1 != null && v.d1 != null && v.n2 != null && v.d2 != null ? `${v.n1}/${v.d1}${ans}${v.n2}/${v.d2}` : "";
    case "choice_frac_type":
      return v.ask === "proper" ? `分子小于分母的是真分数，${ans} 是真分数` : v.ask === "improper" ? `分子大于或等于分母的是假分数，${ans} 是假分数` : "";
    case "choice_pos":
      return v.col != null && v.row != null ? `第 ${v.col} 列第 ${v.row} 行，用数对表示是 ${ans}` : "";
    case "choice_poss": {
      const balls = v.balls ?? {};
      if (v.ask === "impossible") return `盒子里没有${ans}球，摸出${ans}球是不可能的`;
      if (v.ask === "most") return `${ans}球有 ${balls[ans] ?? ""} 个，是最多的，摸出${ans}球的可能性最大`;
      if (v.ask === "least") return `${ans}球有 ${balls[ans] ?? ""} 个，是最少的，摸出${ans}球的可能性最小`;
      return "";
    }
    case "choice_rotate": {
      if (v.ask === "angle") return `指针从 ${v.from} ${v.dir}旋转到 ${v.to}，转了 ${ans}`;
      if (v.ask === "to") return `指针从 ${v.from} ${v.dir}旋转 ${v.angle}°，指向 ${ans}`;
      return "";
    }
    case "choice_view": {
      const dirLabel = v.dir === "front" ? "前面" : v.dir === "left" ? "左面" : v.dir ?? "";
      return `从${dirLabel}看，每列正方形的个数依次是 ${ans}`;
    }
    case "clock_hms": {
      if (v.hour == null || v.minute == null || v.second == null) return "";
      return `时针走过 ${v.hour}，分针指着 ${v.minute / 5}，秒针指着 ${v.second / 5}，是 ${ans}`;
    }
    case "comb":
      return v.n != null ? `${v.n}×${v.n - 1}÷2＝${ans}` : "";
    case "cube_count": {
      const label = v.shape === "cuboid" ? "长方体" : v.shape === "cube" ? "正方体" : "";
      if (v.ask === "faces") return `${label}有 ${ans} 个面`;
      if (v.ask === "edges") return `${label}有 ${ans} 条棱`;
      if (v.ask === "vertices") return `${label}有 ${ans} 个顶点`;
      return "";
    }
    case "cubes_min": {
      if (v.heights && v.heights.length > 0) return `从${v.view ?? "前面"}看每列是 ${v.heights.join("、")} 个，至少需要 ${ans} 个小正方体`;
      if (typeof v.cells === "number") return `从上面看有 ${v.cells} 个正方形，至少需要 ${ans} 个小正方体`;
      return "";
    }
    case "cycle":
      return v.num != null && v.den != null ? `${v.num}/${v.den} 的循环节是 ${ans}` : "";
    case "dec_arith":
      return v.expr ? `${fw(v.expr)}＝${ans}` : "";
    case "dec_compare":
      return v.a != null && v.b != null ? `${v.a}${ans}${v.b}` : "";
    case "dec_round":
      return v.expr && v.digits != null ? `${fw(v.expr)}≈${ans}（保留 ${v.digits} 位小数）` : "";
    case "decimal_arith": {
      if (v.ops && v.ops.length === 2 && v.c != null) return `${v.a}${fw(v.ops[0])}${v.b}${fw(v.ops[1])}${v.c}＝${ans}`;
      return v.a != null && v.op && v.b != null ? `${v.a}${fw(v.op)}${v.b}＝${ans}` : "";
    }
    case "decimal_count":
      return v.value != null && v.unit ? `${v.value} 里面有 ${ans} 个 ${v.unit}` : "";
    case "decimal_read":
      return v.value != null ? `${v.value} 读作 ${ans}` : "";
    case "decimal_shift":
      return v.value != null && v.move != null ? `小数点向${v.dir === "left" ? "左" : "右"}移动 ${v.move} 位，得到 ${ans}` : "";
    case "decimal_tail":
      return v.value != null && v.n != null
        ? v.mode === "drop" ? `把 ${v.value} 末尾的 ${v.n} 个 0 去掉，得到 ${ans}` : `在 ${v.value} 的末尾添上 ${v.n} 个 0，得到 ${ans}`
        : "";
    case "decimal_unit":
      return v.value != null ? `${v.value} 的计数单位是 ${ans}` : "";
    case "decimal_write":
      return v.reading ? `${v.reading}写作 ${ans}` : "";
    case "direction": {
      const opp: Record<string, string> = { "东": "西", "西": "东", "南": "北", "北": "南", "东北": "西南", "西南": "东北", "东南": "西北", "西北": "东南" };
      if (v.rel === "opposite" && v.facing) return `${v.facing}面的反方向是 ${ans}`;
      if ((v.rel === "left" || v.rel === "right") && v.facing) return `面向${v.facing}，${v.rel === "left" ? "左" : "右"}面是 ${ans}`;
      if (v.d1 != null && v.d2 != null && v.angle != null) return `${v.d1}偏${v.d2} ${v.angle}°的反方向是 ${ans}`;
      return "";
    }
    case "div":
      return v.dividend != null && v.divisor != null ? `${v.dividend}÷${v.divisor}＝${ans}` : "";
    case "div_digits":
      return v.dividend != null && v.divisor != null ? `${v.dividend}÷${v.divisor} 的商是 ${ans} 位数` : "";
    case "elapsed": {
      if (v.start == null || v.end == null) return "";
      const fmt = (m: number) => `${Math.floor(m / 60)}时${m % 60}分`;
      return `从 ${fmt(v.start)}到 ${fmt(v.end)}，经过 ${ans} 分钟`;
    }
    case "equation": {
      if (v.form === "x+a") return `x＝${v.b}－${v.a}＝${ans}`;
      if (v.form === "ax") return `x＝${v.b}÷${v.a}＝${ans}`;
      if (v.form === "ax+b") return `x＝（${v.c}－${v.b}）÷${v.a}＝${ans}`;
      return "";
    }
    case "equation_prop":
      return v.k != null && v.op ? `a${fw(v.op)}${v.k}＝b${fw(v.op)}${ans}` : "";
    case "equation_set":
      return v.a != null && v.b != null ? `${v.a}x＝${v.b}，即 ${ans}` : "";
    case "factor_list":
      return v.n != null ? `${v.n} 的全部因数是 ${ans}` : "";
    case "frac_arith": {
      if (v.expr) return `${fw(v.expr)}＝${ans}`;
      if (v.n1 != null && v.n2 != null && v.op) {
        if (v.den != null) return `${v.n1}/${v.den}${fw(v.op)}${v.n2}/${v.den}＝${ans}`;
        if (v.d1 != null && v.d2 != null) return `${v.n1}/${v.d1}${fw(v.op)}${v.n2}/${v.d2}＝${ans}`;
      }
      return "";
    }
    case "frac_arith3": {
      const terms = (v.terms ?? []) as unknown as [number, number][];
      const ops = v.ops ?? [];
      if (terms.length === 3 && ops.length === 2) return `${terms[0][0]}/${terms[0][1]}${fw(ops[0])}${terms[1][0]}/${terms[1][1]}${fw(ops[1])}${terms[2][0]}/${terms[2][1]}＝${ans}`;
      return "";
    }
    case "frac_common":
      return v.n1 != null && v.d1 != null && v.n2 != null && v.d2 != null ? `${v.n1}/${v.d1} 和 ${v.n2}/${v.d2} 通分，结果是 ${ans}` : "";
    case "frac_compare":
      if (v.n1 != null && v.d1 != null && v.n2 != null && v.d2 != null) return `${v.n1}/${v.d1}${ans}${v.n2}/${v.d2}`;
      if (v.a != null && v.b != null) return `${v.a}${ans}${v.b}`;
      return "";
    case "frac_decimal":
      if (v.dir === "f2d") return v.num != null && v.den != null ? `${v.num}/${v.den}＝${ans}` : "";
      if (v.dir === "d2f") return v.value != null ? `${v.value}＝${ans}` : "";
      return "";
    case "frac_div":
      return v.a != null && v.b != null ? `${v.a}÷${v.b}＝${ans}` : "";
    case "frac_equal": {
      if (v.ask === "value") return v.num != null && v.den != null && v.k != null ? `${v.num}/${v.den} 的分子和分母同时乘 ${v.k}，得到 ${ans}` : "";
      if (v.ask === "num") return v.num != null && v.den != null && v.k != null ? `${v.num}/${v.den} 的分子和分母同时乘 ${v.k}，分子是 ${ans}` : "";
      if (v.ask === "den") return v.num != null && v.den != null && v.k != null ? `${v.num}/${v.den} 的分子和分母同时乘 ${v.k}，分母是 ${ans}` : "";
      return "";
    }
    case "frac_missing": {
      if (!v.op || v.total == null) return "";
      if (v.missing === "b") return `${v.a}${fw(v.op)}${ans}＝${v.total}`;
      if (v.missing === "a") return `${ans}${fw(v.op)}${v.b}＝${v.total}`;
      if (v.missing === "total") return `${v.a}${fw(v.op)}${v.b}＝${ans}`;
      return "";
    }
    case "frac_reduce":
      return v.num != null && v.den != null ? `${v.num}/${v.den} 化成最简分数是 ${ans}` : "";
    case "fraction": {
      if (v.mode === "value") return v.den != null ? `平均分成 ${v.den} 份，每份是 ${ans}` : "";
      if (v.mode === "read") return v.num != null && v.den != null ? `${v.num}/${v.den} 读作 ${ans}` : "";
      if (v.mode === "write") return `写作 ${ans}`;
      return "";
    }
    case "hour12":
      return v.hour != null ? `${v.hour} 时用 12 时计时法表示是 ${ans}` : "";
    case "hour24":
      return v.hour != null && v.period ? `${v.period}${v.hour}时${v.minute ? `${v.minute}分` : ""}，用 24 时计时法表示是 ${ans}` : "";
    case "law": {
      if (v.pattern === "swap_add") return `${v.a}＋${v.b}＝${v.b}＋${v.a}，运用了${ans}`;
      if (v.pattern === "group_add") return `（${v.a}＋${v.b}）＋${v.c}＝${v.a}＋（${v.b}＋${v.c}），运用了${ans}`;
      if (v.pattern === "swap_mul") return `${v.a}×${v.b}＝${v.b}×${v.a}，运用了${ans}`;
      if (v.pattern === "group_mul") return `（${v.a}×${v.b}）×${v.c}＝${v.a}×（${v.b}×${v.c}），运用了${ans}`;
      if (v.pattern === "distrib") return `（${v.a}＋${v.b}）×${v.c}＝${v.a}×${v.c}＋${v.b}×${v.c}，运用了${ans}`;
      return "";
    }
    case "letter": {
      const vals = v.values && !Array.isArray(v.values) ? v.values : {};
      const subs = Object.entries(vals).map(([k, x]) => `${k}＝${x}`).join("，");
      return subs ? `把 ${subs} 代入，${fw(v.expr ?? "")}＝${ans}` : "";
    }
    case "month_days":
      return v.year != null && v.month != null ? `${v.year} 年 ${v.month} 月有 ${ans} 天` : "";
    case "observe":
      return v.view ? `从${v.view}看是 ${ans} 个` : "";
    case "observe_min":
      return v.front != null && v.top != null ? `前面能看到 ${v.front} 个，从上面能看到 ${v.top} 个，至少由 ${ans} 个小正方体搭成` : "";
    case "pancake":
      return v.n != null && v.m != null ? `${v.n} 张饼，每面 ${v.m} 分钟，最少需要 ${ans} 分钟` : "";
    case "pattern_dec":
      return v.num != null && v.den != null ? `${v.num}÷${v.den}＝${ans}` : "";
    case "pattern_num": {
      if (v.formula === "odd_sum") return v.n != null ? `从 1 起 ${v.n} 个连续奇数相加，和是 ${v.n}×${v.n}＝${ans}` : "";
      if (v.formula === "linear") return v.a != null && v.b != null && v.n != null ? `第 ${v.n} 个图形有 ${v.a}×${v.n}＋${v.b}＝${ans} 个` : "";
      return "";
    }
    case "percent_convert":
      return v.value != null ? (v.mode === "frac_to_pct" ? `${v.value}≈${ans}` : `${v.value}＝${ans}`) : "";
    case "percent_num": {
      if (v.base == null || v.rate == null) return "";
      const rate = Number(v.rate);
      if (v.mode === "of" || v.mode === "tax") return `${v.base}×${v.rate}%＝${ans}`;
      if (v.mode === "more") return `${v.base}×（1＋${v.rate}%）＝${ans}`;
      if (v.mode === "less") return `${v.base}×（1－${v.rate}%）＝${ans}`;
      if (v.mode === "discount") return `${v.base}×${rate / 10}＝${ans}`;
      if (v.mode === "discount_save") return `${v.base}×（1－${rate / 10}）＝${ans}`;
      if (v.mode === "cheng_more") return `${v.base}×（1＋${rate / 10}）＝${ans}`;
      if (v.mode === "cheng_less") return `${v.base}×（1－${rate / 10}）＝${ans}`;
      if (v.mode === "interest") return `${v.base}×${v.rate}%×${v.years ?? 1}＝${ans}`;
      if (v.mode === "interest_total") return `${v.base}＋${v.base}×${v.rate}%×${v.years ?? 1}＝${ans}`;
      return "";
    }
    case "percent_rate":
      return v.part != null && v.whole != null ? `${v.part}÷${v.whole}＝${ans}` : "";
    case "pigeon": {
      if (v.mode === "atleast" && v.n != null && v.k != null) {
        const quo = Math.floor(v.n / v.k);
        const rem = v.n % v.k;
        return rem > 0 ? `${v.n}÷${v.k}＝${quo}……${rem}，总有一个抽屉里至少有 ${ans} 个` : `${v.n}÷${v.k}＝${quo}，总有一个抽屉里至少有 ${ans} 个`;
      }
      if (v.mode === "draw" && v.colors != null && v.need != null) return `${v.colors} 种颜色，每种先摸 ${v.need - 1} 个是 ${v.colors * (v.need - 1)} 个，再摸 1 个一定有 ${v.need} 个同色，至少摸 ${ans} 个`;
      return "";
    }
    case "pos_pair": {
      if (v.from_col != null && v.from_row != null) return `从（${v.from_col}，${v.from_row}）平移后是 ${ans}`;
      return v.col != null && v.row != null ? `第 ${v.col} 列第 ${v.row} 行，用数对表示是 ${ans}` : "";
    }
    case "prime_bound":
      return v.n != null ? `${v.n} 以内最大的质数是 ${ans}` : "";
    case "prism_edges": {
      if (v.shape === "cuboid") return v.l != null && v.w != null && v.h != null ? `（${v.l}＋${v.w}＋${v.h}）×4＝${ans}` : "";
      if (v.shape === "cube") return v.a != null ? `${v.a}×12＝${ans}` : "";
      return "";
    }
    case "proportion": {
      // 解比例：外项积＝内项积，缺哪项就用其余三项算出来。
      if (v.missing === "a" && v.b != null && v.c != null && v.d != null) return `${v.b}×${v.c}÷${v.d}＝${ans}`;
      if (v.missing === "b" && v.a != null && v.c != null && v.d != null) return `${v.a}×${v.d}÷${v.c}＝${ans}`;
      if (v.missing === "c" && v.a != null && v.b != null && v.d != null) return `${v.a}×${v.d}÷${v.b}＝${ans}`;
      if (v.missing === "d" && v.a != null && v.b != null && v.c != null) return `${v.c}×${v.b}÷${v.a}＝${ans}`;
      return v.a != null && v.b != null && v.c != null ? `${v.a}:${v.b}＝${v.c}:${ans}` : "";
    }
    case "ratio":
      return v.a != null && v.b != null ? `${v.a}:${v.b}＝${ans}` : "";
    case "ratio_alloc": {
      const parts = (v.parts ?? []) as number[];
      if (v.total == null || parts.length === 0 || v.ask == null) return "";
      const sum = parts.reduce((s, x) => s + x, 0);
      const per = Number(v.total) / sum;
      const askIdx = Number(v.ask);
      const who = askIdx === 0 ? "甲" : askIdx === 1 ? "乙" : "";
      return `${parts.join("＋")}＝${sum} 份，每份 ${v.total}÷${sum}＝${per} 个，${who}分到 ${parts[askIdx]}×${per}＝${ans} 个`;
    }
    case "ratio_part":
      return v.value != null && v.from_part != null && v.to_part != null ? `${v.value}÷${v.from_part}×${v.to_part}＝${ans}` : "";
    case "ratio_value":
      return v.a != null && v.b != null ? `${v.a}:${v.b}＝${ans}` : "";
    case "reciprocal":
      return v.value != null ? `${v.value} 的倒数是 ${ans}` : "";
    case "rewrite_unit":
      return v.num != null ? `${v.num}＝${ans} ${v.unit ?? ""}`.trimEnd() : "";
    case "scale":
      return v.map_cm != null && v.scale != null ? `${v.map_cm}×${v.scale}＝${v.map_cm * v.scale} 厘米＝${ans} 米` : "";
    case "scale_rev":
      return v.real_km != null && v.scale != null ? `${v.real_km} 千米＝${v.real_km * 100000} 厘米，${v.real_km * 100000}÷${v.scale}＝${ans} 厘米` : "";
    case "shape_prop": {
      if (v.prop === "边") return `${v.shape}有 ${ans} 条边`;
      if (v.prop === "平行组") return `${v.shape}有 ${ans} 组对边互相平行`;
      if (v.prop === "角") return `${v.shape}有 ${ans} 个角`;
      return v.shape && v.prop ? `${v.shape}的${v.prop}是 ${ans}` : "";
    }
    case "table": {
      const ask = v.ask ?? "";
      const labelMap: Record<string, string> = {
        "g1_football": "三（1）班足球", "g1_basketball": "三（1）班篮球", "g1_pingpong": "三（1）班乒乓球",
        "g2_football": "三（2）班足球", "g2_basketball": "三（2）班篮球", "g2_pingpong": "三（2）班乒乓球",
        "g1_comic": "三（1）班漫画", "g2_comic": "三（2）班漫画", "g1_science": "三（1）班科普", "g2_science": "三（2）班科普",
        "g1_apple": "三（1）班苹果", "g2_apple": "三（2）班苹果", "g1_banana": "三（1）班香蕉", "g2_banana": "三（2）班香蕉",
      };
      const label = labelMap[ask] ?? ask;
      return ask ? `查表可得，${label}是 ${ans}` : "";
    }
    case "table_diff": {
      const cells = v.cells && typeof v.cells === "object" ? v.cells : {};
      return v.a != null && v.b != null && cells[v.a] != null && cells[v.b] != null ? `${v.a}是 ${cells[v.a]}，${v.b}是 ${cells[v.b]}，${cells[v.a]}－${cells[v.b]}＝${ans}` : "";
    }
    case "table_extreme": {
      const cells = v.cells && typeof v.cells === "object" ? v.cells : {};
      return v.mode === "max" ? `${ans}的数量最多，是 ${cells[ans]}` : v.mode === "min" ? `${ans}的数量最少，是 ${cells[ans]}` : "";
    }
    case "time_convert":
      return v.value != null && v.from && v.to ? `${v.value} ${v.from}＝${ans} ${v.to}` : "";
    case "trees": {
      if (v.length == null || v.spacing == null) return "";
      const intervals = v.length / v.spacing;
      const adj = v.mode === "both" ? 1 : v.mode === "neither" ? -1 : 0;
      const perSide = intervals + adj;
      const adjStr = v.mode === "both" ? "＋1" : v.mode === "neither" ? "－1" : "";
      const base = `${v.length}÷${v.spacing}${adjStr}＝${perSide}`;
      return v.sides === 2 ? `${base}，两旁共 ${perSide}×2＝${ans} 棵` : `${base}，一共栽 ${ans} 棵`;
    }
    case "triangle_angle":
      return v.a != null && v.b != null ? `180°－${v.a}°－${v.b}°＝${ans}°` : "";
    case "triangle_side": {
      const sides = Array.isArray(v.sides) ? [...v.sides].sort((x, y) => x - y) : [];
      if (sides.length !== 3) return "";
      return `${sides.join("、")}，${sides[0] + sides[1] > sides[2] ? "两边之和大于第三边" : "两边之和小于第三边"}，${ans}围成三角形`;
    }
    case "triangle_third":
      return v.a != null && v.b != null ? `第三条边要小于 ${v.a}＋${v.b}＝${Number(v.a) + Number(v.b)} 厘米，取整厘米数最长是 ${ans} 厘米` : "";
    case "unit_convert_dec":
      return v.value != null && v.from && v.to ? `${v.value} ${v.from}＝${ans} ${v.to}` : "";
    case "volume": {
      if (v.shape === "cuboid" && v.l != null && v.w != null && v.h != null) {
        if (v.ask === "surface") return `（${v.l}×${v.w}＋${v.l}×${v.h}＋${v.w}×${v.h}）×2＝${ans}`;
        return `${v.l}×${v.w}×${v.h}＝${ans}`;
      }
      if (v.shape === "cube" && v.a != null) {
        if (v.ask === "surface") return `6×${v.a}×${v.a}＝${ans}`;
        return `${v.a}×${v.a}×${v.a}＝${ans}`;
      }
      return "";
    }
    case "yesno": {
      if (v.rule === "multiple" && v.n != null && v.m != null) {
        return v.n % v.m === 0 ? `${v.n}÷${v.m}＝${v.n / v.m}，是 ${v.m} 的倍数` : `${v.n}÷${v.m}＝${Math.floor(v.n / v.m)}……${v.n % v.m}，不是 ${v.m} 的倍数`;
      }
      if (v.rule === "prime" && v.n != null) return `${v.n}${ans === "是" ? "是" : "不是"}质数`;
      if (v.rule === "odd" && v.n != null) return `${v.n}${ans === "是" ? "是" : "不是"}奇数`;
      if (v.rule === "even" && v.n != null) return `${v.n}${ans === "是" ? "是" : "不是"}偶数`;
      return "";
    }
    default:
      return "";
  }
}

/**
 * 自有题库：一至六年级 1712 道（一年级 260 道、二年级 304 道、三年级 316 道、
 * 四年级 312 道、五年级 256 道、六年级 264 道；每点 4 道，
 * 原创编写与程序生成，All Rights Reserved，见 src/lib/lesson/own/own-README.md）。
 * 每点 4 道按点内顺序标难度：前 2 道基础、第 3 道标准、第 4 道挑战（与原
 * “基础 2 / 标准 1 / 挑战 1”结构一致）。静态导入进
 * 课堂包：离线单文件版和 Service Worker 预缓存都只跟静态依赖，动态 import
 * 的题库块不会被打进离线包。
 * 答案已用验算式逐题核过（见 src/lib/lesson/own/scripts/verify-own-grade1.py～
 * verify-own-grade6.py）。
 */
const raw = [
  ...(raw1 as unknown as OwnQuestion[]),
  ...(raw2 as unknown as OwnQuestion[]),
  ...(raw3 as unknown as OwnQuestion[]),
  ...(raw4 as unknown as OwnQuestion[]),
  ...(raw5 as unknown as OwnQuestion[]),
  ...(raw6 as unknown as OwnQuestion[]),
];
const QUESTION_BANK: TaxonomyQuestion[] = (() => {
  const indexInPoint = new Map<string, number>();
  return (raw as unknown as OwnQuestion[]).map((q) => {
    const i = indexInPoint.get(q.point_id) ?? 0;
    indexInPoint.set(q.point_id, i + 1);
    const difficulty: Difficulty = i <= 1 ? "basic" : i === 2 ? "standard" : "challenge";
    const isChoice = q.kind.startsWith("choice");
    const options = (q.options ?? []).map(String);
    const correct = q.verify?.correct;
    return {
      id: q.id,
      topicId: q.point_id,
      difficulty,
      type: isChoice ? "choice" : "numeric",
      prompt: q.stem,
      choices: isChoice ? options.map((text, idx) => ({ key: KEYS[idx] ?? String(idx + 1), text })) : undefined,
      answer: isChoice ? KEYS[correct ?? 0] ?? "A" : String(q.answer),
      explanation: explainOwnQuestion(q),
      verify: null,
      kind: q.kind,
    };
  });
})();

/** 取某知识点的全部题目，按基础 → 标准 → 挑战排好；没有返回 []。 */
export async function loadTopicQuestions(topicId: string): Promise<TaxonomyQuestion[]> {
  return QUESTION_BANK.filter((q) => q.topicId === topicId).sort(
    (a, b) => DIFFICULTY_ORDER[a.difficulty] - DIFFICULTY_ORDER[b.difficulty] || (a.id < b.id ? -1 : 1),
  );
}

/** 同步判断某知识点是否有可练题目（题库是静态导入的，无需异步）。
 *  入口按钮先用它把关：没有题的知识点不给可点的“练一练”按钮，
 *  只显示置灰的“暂无题目”，免得点开空面板。 */
export function hasTopicQuestions(topicId: string): boolean {
  return QUESTION_BANK.some((q) => q.topicId === topicId);
}

/** 正确答案的显示文本：选择题是选项文本，填空题就是答案本身。 */
export function topicAnswerText(q: TaxonomyQuestion): string {
  if (q.type === "choice") return q.choices?.find((c) => c.key === q.answer)?.text ?? q.answer;
  return q.answer;
}

/** 答案是钟面时刻的题型（填空）：clock / time2 / time_add / clock_hms。
 *  choice_clock、choice_time2 是选择题，按选项 key 比较，不走此时钟逻辑。
 *  time_diff（经过几分钟）、time_convert（单位换算）的答案是纯数字时长，
 *  不是钟面时刻，不在此列；hour12 的答案带「上午/下午」时段词，
 *  光秃的数字会丢时段，也不按时钟比较。 */
const CLOCK_KINDS = new Set(["clock", "time2", "time_add", "clock_hms", "hour24"]);

/** 把「4」「4时」「4点」「4:00」「4时0分」「8时半」「8:30」「11时5分10秒」
 *  等写法读成 { h, m, s }；读不懂返回 null。时/分/秒超出范围也返回 null。 */
export function parseClockTime(s: string): { h: number; m: number; s: number } | null {
  const t = s
    .replace(/\s+/g, "")
    .replace(/[０-９]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0xfee0))
    .replace(/：/g, ":");
  let m = /^(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?$/.exec(t);
  if (m) return validClock(Number(m[1]), Number(m[2]), m[3] == null ? 0 : Number(m[3]));
  m = /^(\d{1,2})[时点](\d{1,2})分(\d{1,2})秒$/.exec(t);
  if (m) return validClock(Number(m[1]), Number(m[2]), Number(m[3]));
  m = /^(\d{1,2})[时点](\d{1,2})分$/.exec(t);
  if (m) return validClock(Number(m[1]), Number(m[2]), 0);
  m = /^(\d{1,2})(?:[时点])?半$/.exec(t);
  if (m) return validClock(Number(m[1]), 30, 0);
  m = /^(\d{1,2})[时点]$/.exec(t);
  if (m) return validClock(Number(m[1]), 0, 0);
  m = /^(\d{1,2})$/.exec(t);
  if (m) return validClock(Number(m[1]), 0, 0);
  return null;
}
function validClock(h: number, m: number, s: number): { h: number; m: number; s: number } | null {
  if (h < 0 || h > 23 || m < 0 || m > 59 || s < 0 || s > 59) return null;
  return { h, m, s };
}

/** 核对答案。选择题给的是选项 key；填空题比规范化后的文本，
 *  余数题 "2，3" 里的中文逗号和英文逗号都认；有余数除法 "2……4" 里的省略号
 *  和键盘打出的 "..." 都认（".." 也认）。
 *  时钟题（kind 在 CLOCK_KINDS 里）按（时，分，秒）规范值比较：
 *  「4」「4时」「4点」「4:00」「4时0分」都等于 4时，
 *  「8时半」「8半」「8点半」「8:30」「8时30分」都等于 8时半；
 *  错误值仍判错（「5」≠4时，「8时」≠8时半）。 */
export function checkTopicAnswer(q: TaxonomyQuestion, given: string): boolean {
  if (q.type === "choice") return given.trim() === q.answer;
  const norm = (s: string) =>
    normalizeAnswer(s).replace(/，/g, ",").replace(/、/g, ",").replace(/…+/g, "...").replace(/\.{2,}/g, "...");
  if (q.kind && CLOCK_KINDS.has(q.kind)) {
    const expected = parseClockTime(norm(q.answer));
    const actual = parseClockTime(norm(given));
    if (expected && actual) return expected.h === actual.h && expected.m === actual.m && expected.s === actual.s;
  }
  return norm(given) === norm(q.answer);
}
