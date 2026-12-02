#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
开窍自有题库（6 年级）自动验算脚本。

独立验算 generate-own-grade6.py 的产出：
  1. schema：知识点与题目的字段、取值、编号格式；
  2. 逐题独立重算答案：按 verify 字段里的数据重新推导答案，与 answer 逐一比对
     （分数/小数表达式用 ast 安全求值，不用 eval；小数按十进制字面值转换）；
  3. 覆盖：每点恰好 4 道题，题号连续无缺；
  4. 先修图：无环、无孤点、全部可从根知识点到达、先修边只指向上游；
  5. 残留扫描：数据文件与 README 里出现任何上游标记即报错。
     （扫描范围是数据文件 own-grade6-*.json 与 own-grade6-README.md；
     本脚本自身含有待查标记的清单文本，故不在扫描范围内。）

用法：
    python3 verify-own-grade6.py                 # 验算上下册（完整批）
    python3 verify-own-grade6.py --volumes 上    # 只验算上册（先行批）
退出码 0 = 全部通过；非 0 = 有失败项（逐项列出）。
"""
import argparse
import ast
import json
import re
import sys
from collections import Counter, defaultdict, deque
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
OWN_DIR = HERE.parent
POINTS_PATH = OWN_DIR / "own-grade6-points.json"
QUESTIONS_PATH = OWN_DIR / "own-grade6-questions.json"
README_PATH = OWN_DIR / "own-grade6-README.md"

ALLOWED_UNITS = {
    "分数乘法", "位置与方向（二）", "分数除法", "比", "圆", "百分数（一）",
    "扇形统计图", "数学广角——数与形", "负数", "百分数（二）",
    "圆柱与圆锥", "比例", "数学广角——鸽巢问题", "整理和复习",
}

# 残留扫描的禁用标记（出现即判为上游残留）。注意：本文件自身含有这份清单，
# 因此扫描范围不包括脚本文件，只包括数据文件与 README。
FORBIDDEN = ["cnm_", "taxonomy", "xiaoyang", "hassanyehiaa", "aifeng",
             "cn-math", "pansgo", "499749204"]

CHOICE_KINDS = {"choice"}
ALL_KINDS = CHOICE_KINDS | {
    "frac_arith", "frac_missing", "frac_compare", "reciprocal",
    "ratio", "ratio_value", "ratio_alloc", "ratio_part",
    "dec_arith", "percent_num", "percent_rate", "percent_convert",
    "proportion", "scale", "scale_rev", "chart_count", "chart_rate",
    "pigeon", "pattern_num", "direction", "arith", "compare",
}
INT_KINDS = {"arith", "ratio_alloc", "ratio_part", "proportion", "scale",
             "scale_rev", "chart_count", "pigeon", "pattern_num"}
NUMERIC_KINDS = {"dec_arith", "percent_num"}
STR_KINDS = {"frac_arith", "frac_missing", "frac_compare", "reciprocal",
             "ratio", "ratio_value", "percent_rate", "percent_convert",
             "chart_rate", "direction", "compare"}


class Failures:
    def __init__(self):
        self.items = []

    def add(self, msg):
        self.items.append(msg)

    def check(self, cond, msg):
        if not cond:
            self.add(msg)
        return cond

    def ok(self):
        return not self.items


# ---------------------------------------------------------------------------
# 独立重算（与生成器各自独立实现）
# ---------------------------------------------------------------------------

def eval_frac_expr(expr: str) -> Fraction:
    """安全求值：只允许整数、小数、+ - * /、括号；其余一律拒绝。
    小数按十进制字面值转换，不用二进制浮点。"""
    tree = ast.parse(expr, mode="eval")

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
                and not isinstance(node.value, bool):
            return Fraction(Decimal(str(node.value)))
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            return left / right
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        raise ValueError(f"算式含不支持的节点：{ast.dump(node)}")

    return ev(tree)


def fmt_frac(fr) -> str:
    fr = Fraction(fr)
    if fr.denominator == 1:
        return str(fr.numerator)
    return f"{fr.numerator}/{fr.denominator}"


def frac_of(x):
    if isinstance(x, Fraction):
        return x
    if isinstance(x, int):
        return Fraction(x)
    return Fraction(str(x))


def fmt_percent(rate) -> str:
    p = Fraction(rate) * 100
    if p.denominator == 1:
        return f"{p.numerator}%"
    if (p * 10).denominator == 1:
        return f"{float(p):.1f}%"
    return f"{float(p):.2f}%"


def decimal_str(fr) -> str:
    fr = Fraction(fr)
    if fr.denominator == 1:
        return str(fr.numerator)
    n = fr.denominator
    twos = fives = 0
    while n % 2 == 0:
        n //= 2
        twos += 1
    while n % 5 == 0:
        n //= 5
        fives += 1
    if n != 1:
        return fmt_frac(fr)
    k = max(twos, fives)
    scaled = abs(fr) * (10 ** k)
    s = str(scaled.numerator).rjust(k + 1, "0")
    out = s[:-k] + "." + s[-k:]
    return ("-" if fr < 0 else "") + out


def recompute(q, failures):
    """按 verify 字段独立重算答案；返回 (computed, error_message)。"""
    v = q["verify"]
    kind = v.get("kind")
    try:
        if kind == "frac_arith":
            return fmt_frac(eval_frac_expr(v["expr"])), None
        if kind == "arith":
            r = eval_frac_expr(v["expr"])
            if r.denominator != 1:
                return None, f"arith 的结果不是整数：{v['expr']} = {r}"
            return r.numerator, None
        if kind == "dec_arith":
            return eval_frac_expr(v["expr"]), None
        if kind == "frac_missing":
            op, missing = v["op"], v["missing"]
            a = None if v["a"] is None else frac_of(v["a"])
            b = None if v["b"] is None else frac_of(v["b"])
            total = frac_of(v["total"])
            if missing == "a":
                if op == "+":
                    return fmt_frac(total - b), None
                if op == "-":
                    return fmt_frac(total + b), None
                if op == "*":
                    return fmt_frac(total / b), None
                return fmt_frac(total * b), None
            if missing == "b":
                if op == "+":
                    return fmt_frac(total - a), None
                if op == "-":
                    return fmt_frac(a - total), None
                if op == "*":
                    return fmt_frac(total / a), None
                return fmt_frac(a / total), None
            if missing == "total":
                if op == "+":
                    return fmt_frac(a + b), None
                if op == "-":
                    return fmt_frac(a - b), None
                if op == "*":
                    return fmt_frac(a * b), None
                return fmt_frac(a / b), None
            return None, f"frac_missing 的 missing 取值非法：{missing}"
        if kind == "frac_compare":
            a, b = frac_of(v["a"]), frac_of(v["b"])
            return (">" if a > b else ("<" if a < b else "=")), None
        if kind == "reciprocal":
            return fmt_frac(Fraction(1, 1) / frac_of(v["value"])), None
        if kind == "ratio":
            fa, fb = frac_of(v["a"]), frac_of(v["b"])
            r = fa / fb
            return f"{r.numerator}:{r.denominator}", None
        if kind == "ratio_value":
            fa, fb = frac_of(v["a"]), frac_of(v["b"])
            return fmt_frac(fa / fb), None
        if kind == "ratio_alloc":
            total, parts, ask = v["total"], v["parts"], v["ask"]
            s = sum(parts)
            if (total * parts[ask]) % s != 0:
                return None, f"ratio_alloc 结果不是整数：{v}"
            return total * parts[ask] // s, None
        if kind == "ratio_part":
            value, fp, tp = v["value"], v["from_part"], v["to_part"]
            if (value * tp) % fp != 0:
                return None, f"ratio_part 结果不是整数：{v}"
            return value * tp // fp, None
        if kind == "percent_num":
            base = Fraction(v["base"])
            rate = frac_of(v["rate"])
            mode = v["mode"]
            if mode == "of":
                r = base * rate / 100
            elif mode == "more":
                r = base * (1 + rate / 100)
            elif mode == "less":
                r = base * (1 - rate / 100)
            elif mode == "discount":
                r = base * rate / 10
            elif mode == "discount_save":
                r = base * (10 - rate) / 10
            elif mode == "cheng_more":
                r = base * (10 + rate) / 10
            elif mode == "cheng_less":
                r = base * (10 - rate) / 10
            elif mode == "tax":
                r = base * rate / 100
            elif mode == "interest":
                r = base * rate / 100 * v["years"]
            elif mode == "interest_total":
                r = base * (1 + rate / 100 * v["years"])
            else:
                return None, f"percent_num 的 mode 非法：{mode}"
            return r, None
        if kind == "percent_rate":
            return fmt_percent(Fraction(v["part"], v["whole"])), None
        if kind == "percent_convert":
            mode = v["mode"]
            if mode == "dec_to_pct":
                return fmt_percent(frac_of(v["value"])), None
            if mode == "frac_to_pct":
                return fmt_percent(frac_of(v["value"])), None
            if mode == "pct_to_dec":
                return decimal_str(Fraction(int(v["value"]), 100)), None
            if mode == "pct_to_frac":
                return fmt_frac(Fraction(int(v["value"]), 100)), None
            return None, f"percent_convert 的 mode 非法：{mode}"
        if kind == "proportion":
            a = None if v["a"] is None else frac_of(v["a"])
            b = None if v["b"] is None else frac_of(v["b"])
            c = None if v["c"] is None else frac_of(v["c"])
            d = None if v["d"] is None else frac_of(v["d"])
            missing = v["missing"]
            if missing == "a":
                r = b * c / d
            elif missing == "b":
                r = a * d / c
            elif missing == "c":
                r = a * d / b
            elif missing == "d":
                r = b * c / a
            else:
                return None, f"proportion 的 missing 非法：{missing}"
            if r.denominator == 1:
                return r.numerator, None
            return fmt_frac(r), None
        if kind == "scale":
            return v["map_cm"] * v["scale"] // 100, None
        if kind == "scale_rev":
            if (v["real_km"] * 100000) % v["scale"] != 0:
                return None, f"scale_rev 结果不是整数：{v}"
            return v["real_km"] * 100000 // v["scale"], None
        if kind == "chart_count":
            if (v["total"] * v["percent"]) % 100 != 0:
                return None, f"chart_count 结果不是整数：{v}"
            return v["total"] * v["percent"] // 100, None
        if kind == "chart_rate":
            return fmt_percent(Fraction(v["part"], v["total"])), None
        if kind == "pigeon":
            if v["mode"] == "atleast":
                return (v["n"] - 1) // v["k"] + 1, None
            if v["mode"] == "draw":
                return (v["need"] - 1) * v["colors"] + 1, None
            return None, f"pigeon 的 mode 非法：{v['mode']}"
        if kind == "pattern_num":
            if v["formula"] == "odd_sum":
                return v["n"] * v["n"], None
            if v["formula"] == "linear":
                a, b, n, terms = v["a"], v["b"], v["n"], v["terms"]
                for i, t in enumerate(terms):
                    if t != a * (i + 1) + b:
                        return None, f"pattern_num 的 terms 与 a、b 不一致：{terms} vs a={a} b={b}"
                return a * n + b, None
            return None, f"pattern_num 的 formula 非法：{v['formula']}"
        if kind == "direction":
            rev = {"东": "西", "西": "东", "南": "北", "北": "南"}
            d1, d2, angle = v["d1"], v["d2"], v["angle"]
            if "dist" in v:
                return f"{rev[d1]}偏{rev[d2]} {angle}°方向 {v['dist']} 米处", None
            return f"{rev[d1]}偏{rev[d2]} {angle}°", None
        if kind == "compare":
            a, b = v["a"], v["b"]
            return (">" if a > b else ("<" if a < b else "=")), None
        if kind == "choice":
            options, correct = v["options"], v["correct"]
            if not (0 <= correct < len(options)):
                return None, f"choice 的 correct 越界：{correct} / {len(options)}"
            if len(set(map(str, options))) != len(options):
                return None, f"choice 的选项有重复：{options}"
            return options[correct], None
        return None, f"未知 verify kind：{kind}"
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
        return None, f"verify 字段缺失或非法：{e}（{v}）"


# ---------------------------------------------------------------------------
# 逐项检查
# ---------------------------------------------------------------------------

def check_points(points, volumes, failures):
    ids = [p.get("id") for p in points]
    failures.check(len(ids) == len(set(ids)), f"知识点 id 有重复：{[x for x, c in Counter(ids).items() if c > 1]}")
    by_id = {}
    for p in points:
        pid = p.get("id", "")
        if not re.fullmatch(r"own_g6_\d{3}", pid or ""):
            failures.add(f"知识点 id 格式非法：{pid!r}")
            continue
        by_id[pid] = p
        failures.check(isinstance(p.get("name"), str) and p["name"].strip(),
                       f"{pid} 的 name 为空")
        failures.check(p.get("grade") == 6, f"{pid} 的 grade 不是 6：{p.get('grade')!r}")
        failures.check(p.get("volume") in ("上", "下"),
                       f"{pid} 的 volume 非法：{p.get('volume')!r}")
        failures.check(p.get("volume") in volumes,
                       f"{pid} 的 volume 不在本次验算范围 {sorted(volumes)}：{p.get('volume')!r}")
        failures.check(p.get("unit") in ALLOWED_UNITS,
                       f"{pid} 的 unit 不在 6 年级单元目录里：{p.get('unit')!r}")
        failures.check(isinstance(p.get("description"), str) and len(p["description"].strip()) >= 8,
                       f"{pid} 的 description 为空或过短")
        prereqs = p.get("prerequisites")
        failures.check(isinstance(prereqs, list), f"{pid} 的 prerequisites 不是列表")
        if isinstance(prereqs, list):
            for pre in prereqs:
                failures.check(pre in [x.get("id") for x in points],
                               f"{pid} 的先修边指向不存在的知识点：{pre}")
                failures.check(pre != pid, f"{pid} 的先修边指向自己")
                if isinstance(pre, str) and re.fullmatch(r"own_g6_\d{3}", pre or ""):
                    failures.check(int(pre[-3:]) < int(pid[-3:]),
                                   f"{pid} 的先修边 {pre} 不是上游知识点（编号必须更小）")
    for volume in volumes:
        n = sum(1 for p in points if p.get("volume") == volume)
        failures.check(n > 0, f"{volume}册没有知识点")
    return by_id


def check_questions(questions, by_id, failures):
    ids = [q.get("id") for q in questions]
    failures.check(len(ids) == len(set(ids)), f"题目 id 有重复：{[x for x, c in Counter(ids).items() if c > 1]}")
    nums = sorted(int(i[-3:]) for i in ids if isinstance(i, str) and re.fullmatch(r"own_g6_q\d{3}", i))
    failures.check(nums == list(range(1, len(questions) + 1)),
                   f"题目 id 不连续（应为 q001～q{len(questions):03d}，实得 {len(nums)} 个有效编号）")
    per_point = Counter()
    stems_by_point = defaultdict(set)
    for q in questions:
        qid = q.get("id", "?")
        if not re.fullmatch(r"own_g6_q\d{3}", qid or ""):
            failures.add(f"题目 id 格式非法：{qid!r}")
            continue
        pid = q.get("point_id")
        failures.check(pid in by_id, f"{qid} 的 point_id 不存在：{pid}")
        if pid in by_id:
            per_point[pid] += 1
        kind = q.get("kind")
        failures.check(kind in ALL_KINDS, f"{qid} 的 kind 非法：{kind!r}")
        stem = q.get("stem")
        failures.check(isinstance(stem, str) and stem.strip(), f"{qid} 的 stem 为空")
        if isinstance(stem, str):
            failures.check(stem not in stems_by_point[pid], f"{pid} 内有重复题干：{stem!r}")
            stems_by_point[pid].add(stem)
        failures.check("answer" in q and q["answer"] is not None and q["answer"] != "",
                       f"{qid} 的 answer 缺失")
        verify = q.get("verify")
        failures.check(isinstance(verify, dict), f"{qid} 的 verify 不是对象")
        if isinstance(verify, dict):
            failures.check(verify.get("kind") == kind,
                           f"{qid} 的 verify.kind 与 kind 不一致：{verify.get('kind')!r} vs {kind!r}")
        if kind in CHOICE_KINDS:
            options = q.get("options")
            failures.check(isinstance(options, list) and len(options) >= 2,
                           f"{qid} 是选择题但 options 缺失或不足 2 个")
            if isinstance(options, list):
                failures.check(len(set(map(str, options))) == len(options),
                               f"{qid} 的 options 有重复：{options}")
                failures.check(q.get("answer") in options,
                               f"{qid} 的 answer 不在 options 里：{q.get('answer')!r} vs {options}")
        else:
            failures.check("options" not in q,
                           f"{qid} 不是选择题但带了 options")
        # 答案类型：整数类为整数，小数类为整数或小数，分数/文字类为字符串
        ans = q.get("answer")
        if kind in INT_KINDS:
            failures.check(isinstance(ans, int) and not isinstance(ans, bool),
                           f"{qid}（{kind}）的 answer 应为整数：{ans!r}")
        elif kind in NUMERIC_KINDS:
            failures.check((isinstance(ans, (int, float)) and not isinstance(ans, bool)),
                           f"{qid}（{kind}）的 answer 应为整数或小数：{ans!r}")
        elif kind in STR_KINDS:
            failures.check(isinstance(ans, str) and ans.strip(),
                           f"{qid}（{kind}）的 answer 应为非空字符串：{ans!r}")
        elif kind == "choice":
            failures.check((isinstance(ans, int) and not isinstance(ans, bool)) or
                           (isinstance(ans, str) and ans.strip()),
                           f"{qid}（choice）的 answer 应为整数或非空字符串：{ans!r}")
        # 独立重算
        if isinstance(verify, dict) and kind in ALL_KINDS:
            computed, err = recompute(q, failures)
            if err:
                failures.add(f"{qid}（{kind}）重算失败：{err}")
            elif kind in NUMERIC_KINDS:
                # 小数答案：按十进制字面值比对，避免二进制浮点误差
                if Fraction(Decimal(str(ans))) != computed:
                    failures.add(f"{qid}（{kind}）答案不符：重算得 {computed!r}，answer 是 {ans!r}；题干：{stem!r}")
            elif str(computed) != str(ans):
                failures.add(f"{qid}（{kind}）答案不符：重算得 {computed!r}，answer 是 {ans!r}；题干：{stem!r}")
    for pid in by_id:
        failures.check(per_point[pid] == 4,
                       f"{pid} 的题目不是 4 道：{per_point[pid]} 道")
    return per_point


def check_graph(points, failures):
    by_id = {p["id"]: p for p in points}
    edges = [(pre, p["id"]) for p in points for pre in p.get("prerequisites", [])]
    in_deg = Counter()
    out_deg = Counter()
    for a, b in edges:
        out_deg[a] += 1
        in_deg[b] += 1
    for pid in by_id:
        failures.check(in_deg[pid] + out_deg[pid] >= 1, f"{pid} 是孤点（没有任何先修边）")
    # 拓扑排序判环
    indeg = {pid: in_deg[pid] for pid in by_id}
    queue = deque([pid for pid in by_id if indeg[pid] == 0])
    seen = 0
    children = defaultdict(list)
    for a, b in edges:
        children[a].append(b)
    while queue:
        cur = queue.popleft()
        seen += 1
        for nxt in children[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    failures.check(seen == len(by_id),
                   f"先修图有环（拓扑排序只走完 {seen}/{len(by_id)} 个点）")
    # 全部可从根到达
    roots = [pid for pid in by_id if in_deg[pid] == 0]
    failures.check(len(roots) >= 1, "先修图没有根知识点")
    reached = set()
    stack = list(roots)
    while stack:
        cur = stack.pop()
        if cur in reached:
            continue
        reached.add(cur)
        stack.extend(children[cur])
    missing = sorted(set(by_id) - reached)
    failures.check(not missing, f"有知识点无法从根到达：{missing}")
    return len(edges), roots


def check_residual(failures):
    targets = [POINTS_PATH, QUESTIONS_PATH, README_PATH]
    for path in targets:
        if not path.exists():
            failures.add(f"缺失文件：{path}")
            continue
        text = path.read_text(encoding="utf-8")
        low = text.lower()
        for marker in FORBIDDEN:
            if marker in low:
                failures.add(f"残留扫描：{path.name} 含有禁用标记 {marker!r}")
    # 额外：题目 id 与知识点 id 必须全部是自有编号
    if QUESTIONS_PATH.exists():
        qs = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))
        for q in qs:
            if not re.fullmatch(r"own_g6_q\d{3}", q.get("id", "")):
                failures.add(f"残留扫描：题目 id 不是自有编号：{q.get('id')!r}")
            if not re.fullmatch(r"own_g6_\d{3}", q.get("point_id", "")):
                failures.add(f"残留扫描：point_id 不是自有编号：{q.get('point_id')!r}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--volumes", default="上,下",
                    help="本次验算的册次，逗号分隔，如 --volumes 上")
    args = ap.parse_args()
    volumes = {v.strip() for v in args.volumes.split(",") if v.strip()}
    failures = Failures()

    if not POINTS_PATH.exists():
        print(f"缺失文件：{POINTS_PATH}")
        return 1
    if not QUESTIONS_PATH.exists():
        print(f"缺失文件：{QUESTIONS_PATH}")
        return 1
    try:
        points = json.loads(POINTS_PATH.read_text(encoding="utf-8"))
        questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"JSON 解析失败：{e}")
        return 1
    failures.check(isinstance(points, list), "知识点文件顶层不是列表")
    failures.check(isinstance(questions, list), "题目文件顶层不是列表")
    if not failures.ok():
        print("FAIL")
        for item in failures.items:
            print(" -", item)
        return 1

    by_id = check_points(points, volumes, failures)
    check_questions(questions, by_id, failures)
    n_edges, roots = check_graph(points, failures)
    check_residual(failures)

    n_points = len(points)
    n_q = len(questions)
    kinds = Counter(q.get("kind") for q in questions)
    print(f"知识点：{n_points} 个（上 {sum(1 for p in points if p.get('volume') == '上')} / "
          f"下 {sum(1 for p in points if p.get('volume') == '下')}）")
    print(f"先修边：{n_edges} 条；根知识点：{len(roots)} 个（{', '.join(sorted(roots))}）")
    print(f"题目：{n_q} 道；题型分布：{dict(sorted(kinds.items()))}")
    print(f"残留扫描：{len(FORBIDDEN)} 个禁用标记 × 3 个文件，{'无命中' if not any('残留扫描' in i for i in failures.items) else '有命中'}")
    if failures.ok():
        print("PASS：全部检查通过（schema、逐题重算、覆盖、先修图、残留扫描）")
        return 0
    print(f"FAIL：{len(failures.items)} 项失败")
    for item in failures.items:
        print(" -", item)
    return 1


if __name__ == "__main__":
    sys.exit(main())
