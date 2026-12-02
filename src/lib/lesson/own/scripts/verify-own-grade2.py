#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
开窍自有题库（2 年级）自动验算脚本。

独立验算 generate-own-grade2.py 的产出：
  1. schema：知识点与题目的字段、取值、编号格式；
  2. 逐题独立重算答案：按 verify 字段里的数据重新推导答案，与 answer 逐一比对
     （算式用 ast 安全求值，不用 eval；读数用独立的中文数字转换）；
  3. 覆盖：每点恰好 4 道题，题号连续无缺；
  4. 先修图：无环、无孤点、全部可从根知识点到达、先修边只指向上游；
  5. 残留扫描：数据文件与 README 里出现任何上游标记即报错。
     （扫描范围是数据文件 own-grade2-*.json 与 own-grade2-README.md；本脚本自身含
     有待查标记的清单文本，故不在扫描范围内。）

用法：
    python3 verify-own-grade2.py                 # 验算上下册（完整批）
    python3 verify-own-grade2.py --volumes 上    # 只验算上册（先行批）
退出码 0 = 全部通过；非 0 = 有失败项（逐项列出）。
"""
import argparse
import ast
import json
import re
import sys
from collections import Counter, defaultdict, deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
OWN_DIR = HERE.parent
POINTS_PATH = OWN_DIR / "own-grade2-points.json"
QUESTIONS_PATH = OWN_DIR / "own-grade2-questions.json"
README_PATH = OWN_DIR / "own-grade2-README.md"

ALLOWED_UNITS = {
    "长度单位", "100 以内的加法和减法（二）", "角的初步认识",
    "表内乘法（一）", "观察物体（一）", "表内乘法（二）", "认识时间",
    "数学广角——搭配（一）", "数据收集整理", "表内除法（一）",
    "图形的运动（一）", "表内除法（二）", "混合运算", "有余数的除法",
    "万以内数的认识", "克和千克", "数学广角——推理",
}

# 残留扫描的禁用标记（出现即判为上游残留）。注意：本文件自身含有这份清单，
# 因此扫描范围不包括脚本文件，只包括数据文件与 README。
FORBIDDEN = ["cnm_", "taxonomy", "xiaoyang", "hassanyehiaa", "aifeng",
             "cn-math", "pansgo", "499749204", "own_g1"]

CHOICE_KINDS = {"choice", "choice_count", "choice_clock", "choice_compare",
                "choice_ordinal", "choice_sequence", "choice_classify",
                "choice_pattern", "choice_time2"}
ALL_KINDS = CHOICE_KINDS | {
    "arith", "arith_missing", "compare", "count", "sequence", "clock",
    "money_sum", "money_convert", "money_exchange", "place", "read",
    "write", "pattern", "classify", "time2", "time_add", "time_diff",
    "div_rem", "div_quot", "div_ceil", "unit_convert", "perm2",
    "handshake", "approx",
}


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
# 独立重算
# ---------------------------------------------------------------------------

def eval_expr(expr: str) -> int:
    """安全求值：只允许整数、+ - *、括号；其余一律拒绝。"""
    tree = ast.parse(expr, mode="eval")

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
            return node.value
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if right == 0 or left % right != 0:
                raise ValueError(f"算式含不整除的除法：{expr}")
            return left // right
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        raise ValueError(f"算式含不支持的节点：{ast.dump(node)}")

    return ev(tree)


def num_to_zh(n: int) -> str:
    """0～10000 阿拉伯数字转中文读法（独立实现，供 read 题验算）。

    逐位处理：千/百/十/个，中间的 0 读一个“零”，末尾的 0 不读。
    """
    if not (0 <= n <= 10000):
        raise ValueError(f"num_to_zh 超出范围：{n}")
    if n == 0:
        return "零"
    if n == 10000:
        return "一万"
    digits = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九"]
    units = [(1000, "千"), (100, "百"), (10, "十"), (1, "")]
    out = ""
    started = False  # 是否已写出非零位
    zero_pending = False  # 前一位是 0，且后面还有非零位
    for value, unit in units:
        d = (n // value) % 10
        if d == 0:
            if started:
                zero_pending = True
            continue
        if zero_pending:
            out += "零"
            zero_pending = False
        if value == 10 and d == 1 and not started:
            out += "十"
        else:
            out += digits[d] + unit
        started = True
    return out


def fmt_time(hour: int, minute: int) -> str:
    if minute == 0:
        return f"{hour}时"
    if minute == 30:
        return f"{hour}时半"
    return f"{hour}时{minute}分"


def recompute(q, failures):
    """按 verify 字段独立重算答案；返回 (computed, error_message)。"""
    v = q["verify"]
    kind = v.get("kind")
    try:
        if kind == "arith":
            return eval_expr(v["expr"]), None
        if kind == "arith_missing":
            op, missing = v["op"], v["missing"]
            a, b, total = v["a"], v["b"], v["total"]
            if op == "*":
                if missing == "a":
                    if total % b != 0:
                        return None, f"arith_missing 乘法不整除：{v}"
                    return total // b, None
                if missing == "b":
                    if total % a != 0:
                        return None, f"arith_missing 乘法不整除：{v}"
                    return total // a, None
                if missing == "total":
                    return a * b, None
            if op == "/":
                if missing == "a":
                    return total * b, None
                if missing == "b":
                    if a % total != 0:
                        return None, f"arith_missing 除法不整除：{v}"
                    return a // total, None
                if missing == "total":
                    if a % b != 0:
                        return None, f"arith_missing 除法不整除：{v}"
                    return a // b, None
            if missing == "a":
                return (total - b) if op == "+" else (total + b), None
            if missing == "b":
                return (total - a) if op == "+" else (a - total), None
            if missing == "total":
                return (a + b) if op == "+" else (a - b), None
            return None, f"arith_missing 的 missing 取值非法：{missing}"
        if kind == "compare":
            a, b = v["a"], v["b"]
            return (">" if a > b else ("<" if a < b else "=")), None
        if kind == "count":
            groups = {g["label"]: g["n"] for g in v["groups"]}
            if v["ask"] == "total":
                return sum(groups.values()), None
            if v["ask"] in groups:
                return groups[v["ask"]], None
            return None, f"count 的 ask 不在 groups 里：{v['ask']}"
        if kind == "sequence":
            terms, missing = v["terms"], v["missing"]
            diffs = {terms[i + 1] - terms[i] for i in range(len(terms) - 1)}
            if len(diffs) != 1:
                return None, f"sequence 的数列不是等差数列：{terms}"
            return terms[missing], None
        if kind == "clock":
            return fmt_time(v["hour"], v["minute"]), None
        if kind == "money_sum":
            return sum(v["coins"]), None
        if kind == "money_convert":
            rate = {"元": 100, "角": 10, "分": 1}
            total = v["value"] * rate[v["from"]]
            if total % rate[v["to"]] != 0:
                return None, f"money_convert 结果不是整数：{v}"
            return total // rate[v["to"]], None
        if kind == "money_exchange":
            rate = {"元": 100, "角": 10, "分": 1}
            total = v["from_value"] * rate[v["from_unit"]]
            each = v["to_value"] * rate[v["to_unit"]]
            if total % each != 0:
                return None, f"money_exchange 结果不是整数：{v}"
            return total // each, None
        if kind == "place":
            if v["ask"] == "value":
                return (v.get("thousands", 0) * 1000 + v.get("hundreds", 0) * 100
                        + v.get("tens", 0) * 10 + v.get("ones", 0)), None
            if v["ask"] == "thousands":
                return v["num"] // 1000, None
            if v["ask"] == "hundreds":
                return v["num"] // 100, None
            if v["ask"] == "tens":
                return (v["num"] // 10) % 10, None
            if v["ask"] == "ones":
                return v["num"] % 10, None
            return None, f"place 的 ask 非法：{v['ask']}"
        if kind == "read":
            return num_to_zh(v["num"]), None
        if kind == "write":
            return str(v["num"]), None
        if kind == "pattern":
            cycle, shown = v["cycle"], v["shown"]
            return cycle[shown % len(cycle)], None
        if kind == "classify":
            return sum(1 for it in v["items"] if it["cat"] == v["ask"]), None
        if kind == "div_rem":
            if v["a"] % v["b"] == 0:
                return None, f"div_rem 没有余数：{v}"
            q, r = divmod(v["a"], v["b"])
            return f"{q}……{r}", None
        if kind == "div_quot":
            if v["a"] % v["b"] == 0:
                return None, f"div_quot 没有余数：{v}"
            return v["a"] // v["b"], None
        if kind == "div_ceil":
            if v["a"] % v["b"] == 0:
                return None, f"div_ceil 没有余数：{v}"
            return v["a"] // v["b"] + 1, None
        if kind == "time2":
            return fmt_time(v["hour"], v["minute"]), None
        if kind == "time_add":
            total = v["hour"] * 60 + v["minute"] + v["add"]
            h2 = total // 60
            m2 = total % 60
            if h2 > 12:
                h2 -= 12
            if h2 == 0:
                h2 = 12
            return fmt_time(h2, m2), None
        if kind == "time_diff":
            return (v["h2"] * 60 + v["m2"]) - (v["h1"] * 60 + v["m1"]), None
        if kind == "unit_convert":
            total = v["value"] * v["rates"][v["from"]]
            if total % v["rates"][v["to"]] != 0:
                return None, f"unit_convert 结果不是整数：{v}"
            return total // v["rates"][v["to"]], None
        if kind == "perm2":
            digits = v["digits"]
            return sum(len(digits) - 1 for d in digits if d != 0), None
        if kind == "handshake":
            n = v["n"]
            return n * (n - 1) // 2, None
        if kind == "approx":
            to = v["to"]
            return (v["num"] + to // 2) // to * to, None
        if kind in ("choice", "choice_count", "choice_clock", "choice_compare",
                    "choice_ordinal", "choice_sequence", "choice_classify",
                    "choice_pattern", "choice_time2"):
            options, correct = v["options"], v["correct"]
            if not (0 <= correct < len(options)):
                return None, f"choice 的 correct 越界：{correct} / {len(options)}"
            if len(set(map(str, options))) != len(options):
                return None, f"choice 的选项有重复：{options}"
            if kind == "choice":
                return options[correct], None
            if kind == "choice_count":
                n = sum(1 for it in v["items"] if it == v["target"])
                if options[correct] != n:
                    return None, f"choice_count 重算得 {n}，但 correct 指向 {options[correct]}"
                return n, None
            if kind == "choice_clock":
                t = fmt_time(v["hour"], v["minute"])
                if options[correct] != t:
                    return None, f"choice_clock 重算得 {t}，但 correct 指向 {options[correct]}"
                return t, None
            if kind == "choice_compare":
                a, b = v["a"], v["b"]
                c = ">" if a > b else ("<" if a < b else "=")
                if options[correct] != c:
                    return None, f"choice_compare 重算得 {c}，但 correct 指向 {options[correct]}"
                return c, None
            if kind == "choice_ordinal":
                items, n = v["items"], v["n"]
                target = items[n - 1] if v["from"] == "left" else items[-n]
                if options[correct] != target:
                    return None, f"choice_ordinal 重算得 {target}，但 correct 指向 {options[correct]}"
                return target, None
            if kind == "choice_sequence":
                terms, missing = v["terms"], v["missing"]
                diffs = {terms[i + 1] - terms[i] for i in range(len(terms) - 1)}
                if len(diffs) != 1:
                    return None, f"choice_sequence 的数列不是等差数列：{terms}"
                if options[correct] != terms[missing]:
                    return None, f"choice_sequence 重算得 {terms[missing]}，但 correct 指向 {options[correct]}"
                return terms[missing], None
            if kind == "choice_classify":
                n = sum(1 for it in v["items"] if it["cat"] == v["ask"])
                if options[correct] != n:
                    return None, f"choice_classify 重算得 {n}，但 correct 指向 {options[correct]}"
                return n, None
            if kind == "choice_pattern":
                cycle, shown = v["cycle"], v["shown"]
                nxt = cycle[shown % len(cycle)]
                if options[correct] != nxt:
                    return None, f"choice_pattern 重算得 {nxt}，但 correct 指向 {options[correct]}"
                return nxt, None
            if kind == "choice_time2":
                t = fmt_time(v["hour"], v["minute"])
                if options[correct] != t:
                    return None, f"choice_time2 重算得 {t}，但 correct 指向 {options[correct]}"
                return t, None
        return None, f"未知 verify kind：{kind}"
    except (KeyError, TypeError, ValueError) as e:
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
        if not re.fullmatch(r"own_g2_\d{3}", pid or ""):
            failures.add(f"知识点 id 格式非法：{pid!r}")
            continue
        by_id[pid] = p
        failures.check(isinstance(p.get("name"), str) and p["name"].strip(),
                       f"{pid} 的 name 为空")
        failures.check(p.get("grade") == 2, f"{pid} 的 grade 不是 2：{p.get('grade')!r}")
        failures.check(p.get("volume") in ("上", "下"),
                       f"{pid} 的 volume 非法：{p.get('volume')!r}")
        failures.check(p.get("volume") in volumes,
                       f"{pid} 的 volume 不在本次验算范围 {sorted(volumes)}：{p.get('volume')!r}")
        failures.check(p.get("unit") in ALLOWED_UNITS,
                       f"{pid} 的 unit 不在 2 年级单元目录里：{p.get('unit')!r}")
        failures.check(isinstance(p.get("description"), str) and len(p["description"].strip()) >= 8,
                       f"{pid} 的 description 为空或过短")
        prereqs = p.get("prerequisites")
        failures.check(isinstance(prereqs, list), f"{pid} 的 prerequisites 不是列表")
        if isinstance(prereqs, list):
            for pre in prereqs:
                failures.check(pre in by_id or pre in [x.get("id") for x in points],
                               f"{pid} 的先修边指向不存在的知识点：{pre}")
                failures.check(pre != pid, f"{pid} 的先修边指向自己")
                if isinstance(pre, str) and re.fullmatch(r"own_g2_\d{3}", pre or ""):
                    failures.check(int(pre[-3:]) < int(pid[-3:]),
                                   f"{pid} 的先修边 {pre} 不是上游知识点（编号必须更小）")
    for volume in volumes:
        n = sum(1 for p in points if p.get("volume") == volume)
        failures.check(n > 0, f"{volume}册没有知识点")
    return by_id


def check_questions(questions, by_id, failures):
    ids = [q.get("id") for q in questions]
    failures.check(len(ids) == len(set(ids)), f"题目 id 有重复：{[x for x, c in Counter(ids).items() if c > 1]}")
    nums = sorted(int(i[-3:]) for i in ids if isinstance(i, str) and re.fullmatch(r"own_g2_q\d{3}", i))
    failures.check(nums == list(range(1, len(questions) + 1)),
                   f"题目 id 不连续（应为 q001～q{len(questions):03d}，实得 {len(nums)} 个有效编号）")
    per_point = Counter()
    stems_by_point = defaultdict(set)
    for q in questions:
        qid = q.get("id", "?")
        if not re.fullmatch(r"own_g2_q\d{3}", qid or ""):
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
            failures.check(verify.get("kind") == kind or
                           (kind == "arith" and verify.get("kind") == "arith"),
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
        # 答案类型：算术/计数类为整数，比较/时间/读数/选择类为字符串
        ans = q.get("answer")
        if kind in ("arith", "arith_missing", "count", "sequence", "place",
                    "money_sum", "money_convert", "money_exchange", "classify",
                    "choice_count", "choice_sequence", "choice_classify",
                    "div_quot", "div_ceil", "time_diff", "unit_convert",
                    "perm2", "handshake", "approx"):
            failures.check(isinstance(ans, int) and not isinstance(ans, bool),
                           f"{qid}（{kind}）的 answer 应为整数：{ans!r}")
        elif kind in ("compare", "clock", "read", "write", "pattern",
                      "choice_clock", "choice_compare", "choice_time2",
                      "choice_ordinal", "choice_pattern",
                      "time2", "time_add", "div_rem"):
            failures.check(isinstance(ans, str) and ans.strip(),
                           f"{qid}（{kind}）的 answer 应为非空字符串：{ans!r}")
        elif kind == "choice":
            # 通用选择题的答案可以是数字（如“钟面上有（ ）个数”）或文字
            failures.check((isinstance(ans, int) and not isinstance(ans, bool)) or
                           (isinstance(ans, str) and ans.strip()),
                           f"{qid}（choice）的 answer 应为整数或非空字符串：{ans!r}")
        # 独立重算
        if isinstance(verify, dict) and kind in ALL_KINDS:
            computed, err = recompute(q, failures)
            if err:
                failures.add(f"{qid}（{kind}）重算失败：{err}")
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
            if not re.fullmatch(r"own_g2_q\d{3}", q.get("id", "")):
                failures.add(f"残留扫描：题目 id 不是自有编号：{q.get('id')!r}")
            if not re.fullmatch(r"own_g2_\d{3}", q.get("point_id", "")):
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
