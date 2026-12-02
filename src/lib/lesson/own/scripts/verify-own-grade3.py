#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
开窍自有题库（3 年级）自动验算脚本。

独立验算 generate-own-grade3.py 的产出：
  1. schema：知识点与题目的字段、取值、编号格式；
  2. 逐题独立重算答案：按 verify 字段里的数据重新推导答案，与 answer 逐一比对
     （算式用 ast 安全求值，不用 eval；读数用独立的中文数字转换；单位换算、
     时间换算、分数、小数、方向、统计表均按各自规则独立重算）；
  3. 覆盖：每点恰好 4 道题，题号连续无缺；
  4. 先修图：无环、无孤点、全部可从根知识点到达、先修边只指向上游；
  5. 残留扫描：数据文件与 README 里出现任何上游标记即报错。
     （扫描范围是数据文件 own-grade3-*.json 与 own-grade3-README.md；
     本脚本自身含有待查标记的清单文本，故不在扫描范围内。）

用法：
    python3 verify-own-grade3.py                 # 验算上下册（完整批）
    python3 verify-own-grade3.py --volumes 上    # 只验算上册（先行批）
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
POINTS_PATH = OWN_DIR / "own-grade3-points.json"
QUESTIONS_PATH = OWN_DIR / "own-grade3-questions.json"
README_PATH = OWN_DIR / "own-grade3-README.md"

ALLOWED_UNITS = {
    "时、分、秒", "万以内的加法和减法（一）", "测量",
    "万以内的加法和减法（二）", "倍的认识", "多位数乘一位数",
    "长方形和正方形", "分数的初步认识", "数学广角——集合",
    "位置与方向（一）", "除数是一位数的除法", "复式统计表",
    "两位数乘两位数", "面积", "年、月、日", "小数的初步认识",
    "数学广角——搭配（二）",
}

# 残留扫描的禁用标记（出现即判为上游残留）。注意：本文件自身含有这份清单，
# 因此扫描范围不包括脚本文件，只包括数据文件与 README。
FORBIDDEN = ["cnm_", "taxonomy", "xiaoyang", "hassanyehiaa", "aifeng",
             "cn-math", "pansgo", "499749204"]

CHOICE_KINDS = {"choice", "choice_count", "choice_clock", "choice_compare",
                "choice_frac_compare", "choice_dec_compare", "choice_sequence"}
ALL_KINDS = CHOICE_KINDS | {
    "arith", "arith_missing", "div", "compare", "sequence", "clock",
    "clock_hms", "place", "read", "write", "time_convert", "elapsed",
    "fraction", "frac_compare", "frac_arith", "unit_convert", "hour24",
    "hour12", "month_days", "decimal_read", "decimal_write",
    "decimal_arith", "dec_compare", "table", "direction", "comb",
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
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult)):
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            return left * right
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        raise ValueError(f"算式含不支持的节点：{ast.dump(node)}")

    return ev(tree)


_ZH_DIGITS = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九"]


def num_to_zh(n: int) -> str:
    """0～99 阿拉伯数字转中文读法（独立实现，供 read / 分数读法 / 小数读法验算）。
    本批实际用到的读数均不超过 99；超出范围直接报错，不猜测。"""
    if not (0 <= n <= 99):
        raise ValueError(f"读数超出验算范围 0～99：{n}")
    if n == 0:
        return "零"
    tens, rem = divmod(n, 10)
    if tens == 0:
        return _ZH_DIGITS[rem]
    if tens == 1:
        return "十" if rem == 0 else "十" + _ZH_DIGITS[rem]
    return _ZH_DIGITS[tens] + "十" + ("" if rem == 0 else _ZH_DIGITS[rem])


def decimal_to_zh(s: str) -> str:
    """一位小数字符串转中文读法，如 "3.5" -> "三点五"（独立实现）。"""
    ip, fp = s.split(".")
    return num_to_zh(int(ip)) + "点" + "".join(_ZH_DIGITS[int(d)] for d in fp)


def tenths_of(s: str) -> int:
    """一位小数字符串转十分之几整数，如 "3.5" -> 35。"""
    ip, fp = s.split(".")
    return int(ip) * 10 + int(fp)


def fmt_time(hour: int, minute: int) -> str:
    if minute == 0:
        return f"{hour}时"
    if minute == 30:
        return f"{hour}时半"
    return f"{hour}时{minute}分"


def fmt_hms(hour: int, minute: int, second: int) -> str:
    if minute == 0 and second == 0:
        return f"{hour}时"
    if second == 0:
        return f"{hour}时{minute}分"
    if minute == 0:
        return f"{hour}时{second}秒"
    return f"{hour}时{minute}分{second}秒"


def fmt_hour12(hour: int, minute: int) -> str:
    """24 时计时法转 12 时计时法（独立实现，与生成器同规则）。"""
    if hour == 0:
        period, h2 = "凌晨", 12
    elif hour == 12:
        period, h2 = "下午", 12
    elif hour >= 18:
        period, h2 = "晚上", hour - 12
    elif hour >= 13:
        period, h2 = "下午", hour - 12
    else:
        period, h2 = "上午", hour
    if minute == 0:
        return f"{period}{h2}时"
    return f"{period}{h2}时{minute}分"


def fmt_hour24(hour: int, minute: int, period: str) -> str:
    """12 时计时法转 24 时计时法（独立实现，与生成器同规则）。"""
    h2 = hour + 12 if period in ("下午", "晚上") and hour != 12 else hour
    if minute == 0:
        return f"{h2}时"
    return f"{h2}时{minute}分"


_OPPOSITE = {"东": "西", "西": "东", "南": "北", "北": "南",
             "东北": "西南", "西南": "东北", "东南": "西北", "西北": "东南"}
_LEFT = {"东": "北", "北": "西", "西": "南", "南": "东"}
_RIGHT = {"东": "南", "南": "西", "西": "北", "北": "东"}


def recompute(q, failures):
    """按 verify 字段独立重算答案；返回 (computed, error_message)。"""
    v = q["verify"]
    kind = v.get("kind")
    try:
        if kind == "arith":
            return eval_expr(v["expr"]), None
        if kind == "div":
            dividend, divisor = v["dividend"], v["divisor"]
            if dividend % divisor != 0:
                return None, f"div 不能整除：{dividend} ÷ {divisor}"
            return dividend // divisor, None
        if kind == "arith_missing":
            op, missing = v["op"], v["missing"]
            a, b, total = v["a"], v["b"], v["total"]
            if missing == "a":
                if op == "+":
                    return total - b, None
                if op == "-":
                    return total + b, None
                if op == "*":
                    if total % b != 0:
                        return None, f"arith_missing 乘法不能整除：{total} ÷ {b}"
                    return total // b, None
                if op == "/":
                    return total * b, None
            if missing == "b":
                if op == "+":
                    return total - a, None
                if op == "-":
                    return a - total, None
                if op == "*":
                    if total % a != 0:
                        return None, f"arith_missing 乘法不能整除：{total} ÷ {a}"
                    return total // a, None
                if op == "/":
                    if a % total != 0:
                        return None, f"arith_missing 除法不能整除：{a} ÷ {total}"
                    return a // total, None
            if missing == "total":
                if op == "+":
                    return a + b, None
                if op == "-":
                    return a - b, None
                if op == "*":
                    return a * b, None
                if op == "/":
                    if a % b != 0:
                        return None, f"arith_missing 除法不能整除：{a} ÷ {b}"
                    return a // b, None
            return None, f"arith_missing 的 op/missing 非法：{op}/{missing}"
        if kind == "compare":
            a, b = v["a"], v["b"]
            return (">" if a > b else ("<" if a < b else "=")), None
        if kind == "sequence":
            terms, missing = v["terms"], v["missing"]
            diffs = {terms[i + 1] - terms[i] for i in range(len(terms) - 1)}
            if len(diffs) != 1:
                return None, f"sequence 的数列不是等差数列：{terms}"
            return terms[missing], None
        if kind == "clock":
            return fmt_time(v["hour"], v["minute"]), None
        if kind == "clock_hms":
            return fmt_hms(v["hour"], v["minute"], v["second"]), None
        if kind == "place":
            if v["ask"] == "value":
                return (v.get("thousands", 0) * 1000 + v.get("hundreds", 0) * 100
                        + v["tens"] * 10 + v["ones"]), None
            if v["ask"] == "thousands":
                return v["num"] // 1000, None
            if v["ask"] == "hundreds":
                return (v["num"] // 100) % 10, None
            if v["ask"] == "tens":
                return v["num"] // 10 % 10, None
            if v["ask"] == "ones":
                return v["num"] % 10, None
            return None, f"place 的 ask 非法：{v['ask']}"
        if kind == "read":
            return num_to_zh(v["num"]), None
        if kind == "write":
            return str(v["num"]), None
        if kind == "time_convert":
            rate = {"秒": 1, "分": 60, "时": 3600}
            total = v["value"] * rate[v["from"]]
            if total % rate[v["to"]] != 0:
                return None, f"time_convert 结果不是整数：{v}"
            return total // rate[v["to"]], None
        if kind == "elapsed":
            return v["end"] - v["start"], None
        if kind == "fraction":
            num, den, mode = v["num"], v["den"], v["mode"]
            if not (0 < num < den):
                return None, f"fraction 分子不小于分母：{num}/{den}"
            if mode == "value":
                return f"{num}/{den}", None
            if mode == "read":
                return f"{num_to_zh(den)}分之{num_to_zh(num)}", None
            if mode == "write":
                return f"{num}/{den}", None
            return None, f"fraction 的 mode 非法：{mode}"
        if kind in ("frac_compare", "choice_frac_compare"):
            n1, d1, n2, d2 = v["n1"], v["d1"], v["n2"], v["d2"]
            left, right = n1 * d2, n2 * d1
            ans = ">" if left > right else ("<" if left < right else "=")
            if kind == "choice_frac_compare":
                options, correct = v["options"], v["correct"]
                if not (0 <= correct < len(options)):
                    return None, f"choice_frac_compare 的 correct 越界：{correct}"
                if options[correct] != ans:
                    return None, f"choice_frac_compare 重算得 {ans}，但 correct 指向 {options[correct]}"
            return ans, None
        if kind == "frac_arith":
            n1, n2, den, op = v["n1"], v["n2"], v["den"], v["op"]
            res = n1 + n2 if op == "+" else n1 - n2
            if op not in ("+", "-"):
                return None, f"frac_arith 的 op 非法：{op}"
            if not (0 < res < den):
                return None, f"frac_arith 结果不在 (0, 1) 区间：{n1}/{den} {op} {n2}/{den} = {res}/{den}"
            return f"{res}/{den}", None
        if kind == "unit_convert":
            rates = v["rates"]
            total = v["value"] * rates[v["from"]]
            if total % rates[v["to"]] != 0:
                return None, f"unit_convert 结果不是整数：{v}"
            return total // rates[v["to"]], None
        if kind == "hour24":
            return fmt_hour24(v["hour"], v["minute"], v["period"]), None
        if kind == "hour12":
            return fmt_hour12(v["hour"], v["minute"]), None
        if kind == "month_days":
            year, month = v["year"], v["month"]
            leap = (year % 4 == 0 and year % 100 != 0) or year % 400 == 0
            days = [31, 29 if leap else 28, 31, 30, 31, 30,
                    31, 31, 30, 31, 30, 31][month - 1]
            return days, None
        if kind == "decimal_read":
            return decimal_to_zh(v["value"]), None
        if kind == "decimal_write":
            if decimal_to_zh(v["value"]) != v["reading"]:
                return None, (f"decimal_write 的 reading 与 value 不符："
                              f"{v['reading']} vs {decimal_to_zh(v['value'])}")
            return v["value"], None
        if kind == "decimal_arith":
            a_t, b_t = tenths_of(v["a"]), tenths_of(v["b"])
            if v["op"] == "+":
                total_t = a_t + b_t
            elif v["op"] == "-":
                total_t = a_t - b_t
            else:
                return None, f"decimal_arith 的 op 非法：{v['op']}"
            if total_t < 0:
                return None, f"decimal_arith 结果为负：{v}"
            return f"{total_t // 10}.{total_t % 10}", None
        if kind in ("dec_compare", "choice_dec_compare"):
            a_t, b_t = tenths_of(v["a"]), tenths_of(v["b"])
            ans = ">" if a_t > b_t else ("<" if a_t < b_t else "=")
            if kind == "choice_dec_compare":
                options, correct = v["options"], v["correct"]
                if not (0 <= correct < len(options)):
                    return None, f"choice_dec_compare 的 correct 越界：{correct}"
                if options[correct] != ans:
                    return None, f"choice_dec_compare 重算得 {ans}，但 correct 指向 {options[correct]}"
            return ans, None
        if kind == "table":
            if v["ask"] not in v["cells"]:
                return None, f"table 的 ask 不在 cells 里：{v['ask']}"
            return v["cells"][v["ask"]], None
        if kind == "direction":
            rel, facing = v["rel"], v["facing"]
            if rel == "opposite":
                return _OPPOSITE[facing], None
            if rel == "left":
                return _LEFT[facing], None
            if rel == "right":
                return _RIGHT[facing], None
            return None, f"direction 的 rel 非法：{rel}"
        if kind == "comb":
            n = v["n"]
            return n * (n - 1) // 2, None
        if kind in ("choice", "choice_count", "choice_clock", "choice_compare",
                    "choice_sequence"):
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
            if kind == "choice_sequence":
                terms, missing = v["terms"], v["missing"]
                diffs = {terms[i + 1] - terms[i] for i in range(len(terms) - 1)}
                if len(diffs) != 1:
                    return None, f"choice_sequence 的数列不是等差数列：{terms}"
                if options[correct] != terms[missing]:
                    return None, f"choice_sequence 重算得 {terms[missing]}，但 correct 指向 {options[correct]}"
                return terms[missing], None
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
        if not re.fullmatch(r"own_g3_\d{3}", pid or ""):
            failures.add(f"知识点 id 格式非法：{pid!r}")
            continue
        by_id[pid] = p
        failures.check(isinstance(p.get("name"), str) and p["name"].strip(),
                       f"{pid} 的 name 为空")
        failures.check(p.get("grade") == 3, f"{pid} 的 grade 不是 3：{p.get('grade')!r}")
        failures.check(p.get("volume") in ("上", "下"),
                       f"{pid} 的 volume 非法：{p.get('volume')!r}")
        failures.check(p.get("volume") in volumes,
                       f"{pid} 的 volume 不在本次验算范围 {sorted(volumes)}：{p.get('volume')!r}")
        failures.check(p.get("unit") in ALLOWED_UNITS,
                       f"{pid} 的 unit 不在 3 年级单元目录里：{p.get('unit')!r}")
        failures.check(isinstance(p.get("description"), str) and len(p["description"].strip()) >= 8,
                       f"{pid} 的 description 为空或过短")
        prereqs = p.get("prerequisites")
        failures.check(isinstance(prereqs, list), f"{pid} 的 prerequisites 不是列表")
        if isinstance(prereqs, list):
            for pre in prereqs:
                failures.check(pre in [x.get("id") for x in points],
                               f"{pid} 的先修边指向不存在的知识点：{pre}")
                failures.check(pre != pid, f"{pid} 的先修边指向自己")
                if isinstance(pre, str) and re.fullmatch(r"own_g3_\d{3}", pre or ""):
                    failures.check(int(pre[-3:]) < int(pid[-3:]),
                                   f"{pid} 的先修边 {pre} 不是上游知识点（编号必须更小）")
    for volume in volumes:
        n = sum(1 for p in points if p.get("volume") == volume)
        failures.check(n > 0, f"{volume}册没有知识点")
    return by_id


def check_questions(questions, by_id, failures):
    ids = [q.get("id") for q in questions]
    failures.check(len(ids) == len(set(ids)), f"题目 id 有重复：{[x for x, c in Counter(ids).items() if c > 1]}")
    nums = sorted(int(i[-3:]) for i in ids if isinstance(i, str) and re.fullmatch(r"own_g3_q\d{3}", i))
    failures.check(nums == list(range(1, len(questions) + 1)),
                   f"题目 id 不连续（应为 q001～q{len(questions):03d}，实得 {len(nums)} 个有效编号）")
    per_point = Counter()
    stems_by_point = defaultdict(set)
    for q in questions:
        qid = q.get("id", "?")
        if not re.fullmatch(r"own_g3_q\d{3}", qid or ""):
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
        # 答案类型：算术/计数/换算类为整数，比较/时间/读数/选择类为字符串
        ans = q.get("answer")
        if kind in ("arith", "arith_missing", "div", "sequence", "place",
                    "choice_count", "choice_sequence", "comb", "month_days",
                    "time_convert", "unit_convert", "elapsed", "table"):
            failures.check(isinstance(ans, int) and not isinstance(ans, bool),
                           f"{qid}（{kind}）的 answer 应为整数：{ans!r}")
        elif kind in ("compare", "clock", "clock_hms", "read", "write",
                      "choice_clock", "choice_compare", "choice_frac_compare",
                      "choice_dec_compare", "fraction", "frac_compare",
                      "frac_arith", "decimal_read", "decimal_write",
                      "decimal_arith", "dec_compare", "hour24", "hour12",
                      "direction"):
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
            if not re.fullmatch(r"own_g3_q\d{3}", q.get("id", "")):
                failures.add(f"残留扫描：题目 id 不是自有编号：{q.get('id')!r}")
            if not re.fullmatch(r"own_g3_\d{3}", q.get("point_id", "")):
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
