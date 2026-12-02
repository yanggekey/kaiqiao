#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
开窍自有题库（4 年级）自动验算脚本。

独立验算 generate-own-grade4.py 的产出：
  1. schema：知识点与题目的字段、取值、编号格式；
  2. 逐题独立重算答案：按 verify 字段里的数据重新推导答案，与 answer 逐一比对
     （算式用 ast 安全求值，含除法要求整除，不用 eval；大数读数用独立的
     中文数字转换；小数按千分之一为单位的整数运算；单位换算、角度、三角形、
     运算定律、鸡兔同笼、观察物体、统计表均按各自规则独立重算）；
  3. 覆盖：每点恰好 4 道题，题号连续无缺；
  4. 先修图：无环、无孤点、全部可从根知识点到达、先修边只指向上游；
  5. 残留扫描：数据文件与 README 里出现任何上游标记即报错。
     （扫描范围是数据文件 own-grade4-*.json 与 own-grade4-README.md；
     本脚本自身含有待查标记的清单文本，故不在扫描范围内。）

用法：
    python3 verify-own-grade4.py                 # 验算上下册（完整批）
    python3 verify-own-grade4.py --volumes 上    # 只验算上册（先行批）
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
POINTS_PATH = OWN_DIR / "own-grade4-points.json"
QUESTIONS_PATH = OWN_DIR / "own-grade4-questions.json"
README_PATH = OWN_DIR / "own-grade4-README.md"

ALLOWED_UNITS = {
    "大数的认识", "公顷和平方千米", "角的度量", "三位数乘两位数",
    "平行四边形和梯形", "除数是两位数的除法", "条形统计图",
    "数学广角——优化", "四则运算", "观察物体（二）", "运算定律",
    "小数的意义和性质", "三角形", "小数的加法和减法",
    "图形的运动（二）", "平均数与条形统计图", "数学广角——鸡兔同笼",
}

# 残留扫描的禁用标记（出现即判为上游残留）。注意：本文件自身含有这份清单，
# 因此扫描范围不包括脚本文件，只包括数据文件与 README。
FORBIDDEN = ["cnm_", "taxonomy", "xiaoyang", "hassanyehiaa", "aifeng",
             "cn-math", "pansgo", "499749204"]

CHOICE_KINDS = {"choice", "choice_count", "choice_compare",
                "choice_dec_compare", "law"}
ALL_KINDS = CHOICE_KINDS | {
    "arith", "arith_missing", "div", "div_rem", "div_digits", "compare",
    "bignum_read", "bignum_place", "rewrite_unit", "approx",
    "angle_type", "angle_add", "angle_read", "triangle_angle",
    "triangle_side", "triangle_third", "shape_prop",
    "unit_convert", "unit_convert_dec", "area_hectare",
    "decimal_read", "decimal_write", "decimal_arith", "dec_compare",
    "decimal_count", "decimal_unit", "decimal_tail", "decimal_shift",
    "average", "table", "table_extreme", "table_diff",
    "observe", "observe_min", "chick_rabbit", "pancake", "ceil_div",
    "write",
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
    """安全求值：只允许整数、+ - * /、括号；除法要求整除；其余一律拒绝。"""
    tree = ast.parse(expr, mode="eval")

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
            return node.value
        if isinstance(node, ast.BinOp):
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                if right == 0 or left % right != 0:
                    raise ValueError(f"除法不能整除：{left} / {right}")
                return left // right
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        raise ValueError(f"算式含不支持的节点：{ast.dump(node)}")

    return ev(tree)


_ZH_DIGITS = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九"]


def _read_group4(g: int, leading: bool = False) -> str:
    """读一个四位数以内的小节（0～9999；独立实现）。
    十位上的 1 只有在整个数的最高位时读“十”，否则读“一十”。"""
    s = str(g)
    out = ""
    pending_zero = False
    for i, ch in enumerate(s):
        d = int(ch)
        pos = len(s) - 1 - i
        if d == 0:
            if out and any(int(c) != 0 for c in s[i + 1:]):
                pending_zero = True
            continue
        if pending_zero:
            out += "零"
            pending_zero = False
        if d == 1 and pos == 1 and len(s) == 2 and leading:
            out += "十"
        else:
            out += _ZH_DIGITS[d] + ["", "十", "百", "千"][pos]
    return out or "零"


def num_to_zh_big(n: int) -> str:
    """阿拉伯数字转中文读法（0～9999 亿，万进制分节；独立实现）。
    每 4 位一节（个、万、亿）；节内末尾的 0 不读，中间连续的 0 只读一个零；
    低位节不足 1000 且非零时，前面补一个“零”。"""
    if n == 0:
        return "零"
    if n < 0 or n >= 10 ** 12:
        raise ValueError(f"读数超出范围：{n}")
    groups = []
    while n > 0:
        groups.append(n % 10000)
        n //= 10000
    units = ["", "万", "亿"]
    parts = []
    top = len(groups) - 1
    for i in range(top, -1, -1):
        g = groups[i]
        if g == 0:
            continue
        if parts and g < 1000:
            parts.append("零")
        parts.append(_read_group4(g, leading=(i == top)) + units[i])
    return "".join(parts)


def decimal_to_zh(s: str) -> str:
    """小数字符串转中文读法，如 "3.25" -> "三点二五"（独立实现）。"""
    ip, fp = s.split(".")
    return num_to_zh_big(int(ip)) + "点" + "".join(_ZH_DIGITS[int(d)] for d in fp)


def to_thousandths(s: str) -> int:
    """小数字符串转以千分之一为单位的整数，如 "3.25" -> 3250（独立实现）。"""
    if "." in s:
        ip, fp = s.split(".")
        return int(ip) * 1000 + int((fp + "000")[:3])
    return int(s) * 1000


def fmt_thousandths(t: int) -> str:
    """以千分之一为单位的整数转最简小数字符串，如 3250 -> "3.25"（独立实现）。"""
    if t < 0:
        return "-" + fmt_thousandths(-t)
    ip, fp = divmod(t, 1000)
    if fp == 0:
        return str(ip)
    return f"{ip}.{f'{fp:03d}'.rstrip('0')}"


PLACE_EXP = {"千亿": 11, "百亿": 10, "十亿": 9, "亿": 8, "千万": 7, "百万": 6,
             "十万": 5, "万": 4, "千": 3, "百": 2, "十": 1, "个": 0}

SHAPE_PROPS = {
    "平行四边形": {"边": 4, "角": 4, "平行组": 2},
    "梯形": {"边": 4, "角": 4, "平行组": 1},
    "长方形": {"边": 4, "角": 4, "平行组": 2},
    "正方形": {"边": 4, "角": 4, "平行组": 2},
    "三角形": {"边": 3, "角": 3, "平行组": 0},
}

LAW_NAMES = {
    "swap_add": "加法交换律",
    "group_add": "加法结合律",
    "swap_mul": "乘法交换律",
    "group_mul": "乘法结合律",
    "distrib": "乘法分配律",
}


def _law_sides(pattern, a, b, c):
    """按定律模式生成等式两边的算式文本（独立实现，与生成器同规则）。"""
    if pattern == "swap_add":
        return f"{a}+{b}", f"{b}+{a}"
    if pattern == "group_add":
        return f"({a}+{b})+{c}", f"{a}+({b}+{c})"
    if pattern == "swap_mul":
        return f"{a}*{b}", f"{b}*{a}"
    if pattern == "group_mul":
        return f"({a}*{b})*{c}", f"{a}*({b}*{c})"
    if pattern == "distrib":
        return f"({a}+{b})*{c}", f"{a}*{c}+{b}*{c}"
    raise ValueError(f"未知定律模式：{pattern}")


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
        if kind == "div_rem":
            d, dv = v["dividend"], v["divisor"]
            qq, r = divmod(d, dv)
            if r == 0:
                return None, f"div_rem 余数为 0：{d} ÷ {dv}"
            return f"商 {qq} 余 {r}", None
        if kind == "div_digits":
            d, dv = v["dividend"], v["divisor"]
            if d // dv == 0:
                return None, f"div_digits 商为 0：{d} ÷ {dv}"
            return len(str(d // dv)), None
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
        if kind == "bignum_read":
            return num_to_zh_big(v["num"]), None
        if kind == "write":
            return str(v["num"]), None
        if kind == "bignum_place":
            num, place = v["num"], v["place"]
            if place not in PLACE_EXP:
                return None, f"bignum_place 的 place 非法：{place}"
            return (num // 10 ** PLACE_EXP[place]) % 10, None
        if kind == "rewrite_unit":
            num, unit = v["num"], v["unit"]
            if unit == "万":
                if num % 10000 != 0:
                    return None, f"rewrite_unit 不是整万数：{num}"
                return num // 10000, None
            if unit == "亿":
                if num % 100000000 != 0:
                    return None, f"rewrite_unit 不是整亿数：{num}"
                return num // 100000000, None
            return None, f"rewrite_unit 的 unit 非法：{unit}"
        if kind == "approx":
            num, unit = v["num"], v["unit"]
            if unit == "万":
                return (num + 5000) // 10000, None
            if unit == "亿":
                return (num + 50000000) // 100000000, None
            return None, f"approx 的 unit 非法：{unit}"
        if kind == "angle_type":
            deg = v["deg"]
            if deg < 90:
                return "锐角", None
            if deg == 90:
                return "直角", None
            if deg < 180:
                return "钝角", None
            if deg == 180:
                return "平角", None
            if deg == 360:
                return "周角", None
            return None, f"angle_type 的度数非法：{deg}"
        if kind == "angle_add":
            return v["a"] + v["b"], None
        if kind == "angle_read":
            return v["deg"], None
        if kind == "triangle_angle":
            a, b = v["a"], v["b"]
            if a + b >= 180:
                return None, f"triangle_angle 两角之和不小于 180°：{a} + {b}"
            return 180 - a - b, None
        if kind == "triangle_side":
            a, b, c = v["sides"]
            ok = a + b > c and a + c > b and b + c > a
            return ("能" if ok else "不能"), None
        if kind == "triangle_third":
            return v["a"] + v["b"] - 1, None
        if kind == "shape_prop":
            shape, prop = v["shape"], v["prop"]
            if shape not in SHAPE_PROPS or prop not in SHAPE_PROPS[shape]:
                return None, f"shape_prop 的 shape/prop 非法：{shape}/{prop}"
            return SHAPE_PROPS[shape][prop], None
        if kind == "law":
            pattern = v["pattern"]
            if pattern not in LAW_NAMES:
                return None, f"law 的 pattern 非法：{pattern}"
            a, b, c = v["a"], v["b"], v.get("c", 0)
            e1, e2 = _law_sides(pattern, a, b, c)
            if eval_expr(e1) != eval_expr(e2):
                return None, f"law 等式两边不相等：{e1} vs {e2}"
            options, correct = v["options"], v["correct"]
            if not (0 <= correct < len(options)):
                return None, f"law 的 correct 越界：{correct}"
            if options[correct] != LAW_NAMES[pattern]:
                return None, f"law 的 correct 指向 {options[correct]}，应为 {LAW_NAMES[pattern]}"
            return options[correct], None
        if kind == "unit_convert":
            rates = v["rates"]
            total = v["value"] * rates[v["from"]]
            if total % rates[v["to"]] != 0:
                return None, f"unit_convert 结果不是整数：{v}"
            return total // rates[v["to"]], None
        if kind == "unit_convert_dec":
            rates = v["rates"]
            total = to_thousandths(v["value"]) * rates[v["from"]]
            if total % rates[v["to"]] != 0:
                return None, f"unit_convert_dec 结果不是千分之一的整数倍：{v}"
            return fmt_thousandths(total // rates[v["to"]]), None
        if kind == "area_hectare":
            area = v["length"] * v["width"]
            if area % 10000 != 0:
                return None, f"area_hectare 面积不是整公顷：{area}"
            return area // 10000, None
        if kind == "decimal_read":
            return decimal_to_zh(v["value"]), None
        if kind == "decimal_write":
            if decimal_to_zh(v["value"]) != v["reading"]:
                return None, (f"decimal_write 的 reading 与 value 不符："
                              f"{v['reading']} vs {decimal_to_zh(v['value'])}")
            return v["value"], None
        if kind == "decimal_arith":
            a_t = to_thousandths(v["a"])
            b_t = to_thousandths(v["b"])
            if "c" in v:
                c_t = to_thousandths(v["c"])
                ops = v["ops"]
                if len(ops) != 2:
                    return None, f"decimal_arith 三元运算的 ops 非法：{ops}"
                v1 = a_t + b_t if ops[0] == "+" else a_t - b_t
                total_t = v1 + c_t if ops[1] == "+" else v1 - c_t
                if v1 < 0 or total_t < 0:
                    return None, f"decimal_arith 三元运算中间结果为负：{v}"
            else:
                if v["op"] == "+":
                    total_t = a_t + b_t
                elif v["op"] == "-":
                    total_t = a_t - b_t
                else:
                    return None, f"decimal_arith 的 op 非法：{v['op']}"
                if total_t < 0:
                    return None, f"decimal_arith 结果为负：{v}"
            return fmt_thousandths(total_t), None
        if kind in ("dec_compare", "choice_dec_compare"):
            a_t, b_t = to_thousandths(v["a"]), to_thousandths(v["b"])
            ans = ">" if a_t > b_t else ("<" if a_t < b_t else "=")
            if kind == "choice_dec_compare":
                options, correct = v["options"], v["correct"]
                if not (0 <= correct < len(options)):
                    return None, f"choice_dec_compare 的 correct 越界：{correct}"
                if options[correct] != ans:
                    return None, f"choice_dec_compare 重算得 {ans}，但 correct 指向 {options[correct]}"
            return ans, None
        if kind == "decimal_count":
            total = to_thousandths(v["value"])
            per = to_thousandths(v["unit"])
            if total % per != 0:
                return None, f"decimal_count 不能整除：{v['value']} / {v['unit']}"
            return total // per, None
        if kind == "decimal_unit":
            d = len(v["value"].split(".")[1])
            return "0." + "0" * (d - 1) + "1", None
        if kind == "decimal_tail":
            value, mode, n = v["value"], v["mode"], v["n"]
            ip, fp = value.split(".")
            if mode == "add":
                return ip + "." + fp + "0" * n, None
            if mode == "drop":
                if not fp.endswith("0" * n):
                    return None, f"decimal_tail 末尾没有 {n} 个 0：{value}"
                fp2 = fp[:-n]
                return ip if fp2 == "" else ip + "." + fp2, None
            return None, f"decimal_tail 的 mode 非法：{mode}"
        if kind == "decimal_shift":
            value, move, direction = v["value"], v["move"], v["dir"]
            t = to_thousandths(value)
            if direction == "right":
                t = t * 10 ** move
            elif direction == "left":
                if t % 10 ** move != 0:
                    return None, f"decimal_shift 左移不能整除：{value} 左移 {move} 位"
                t = t // 10 ** move
            else:
                return None, f"decimal_shift 的 dir 非法：{direction}"
            return fmt_thousandths(t), None
        if kind == "average":
            vals = v["values"]
            if sum(vals) % len(vals) != 0:
                return None, f"average 不能整除：{vals}"
            return sum(vals) // len(vals), None
        if kind == "table":
            if v["ask"] not in v["cells"]:
                return None, f"table 的 ask 不在 cells 里：{v['ask']}"
            return v["cells"][v["ask"]], None
        if kind == "table_extreme":
            cells, mode = v["cells"], v["mode"]
            vals = list(cells.values())
            if mode == "max":
                if vals.count(max(vals)) != 1:
                    return None, f"table_extreme 最大值不唯一：{cells}"
                return max(cells, key=cells.get), None
            if mode == "min":
                if vals.count(min(vals)) != 1:
                    return None, f"table_extreme 最小值不唯一：{cells}"
                return min(cells, key=cells.get), None
            return None, f"table_extreme 的 mode 非法：{mode}"
        if kind == "table_diff":
            return v["cells"][v["a"]] - v["cells"][v["b"]], None
        if kind == "observe":
            cubes, view = v["cubes"], v["view"]
            if view == "前面":
                return len({(c[0], c[2]) for c in cubes}), None
            if view == "左面":
                return len({(c[1], c[2]) for c in cubes}), None
            if view == "上面":
                return len({(c[0], c[1]) for c in cubes}), None
            return None, f"observe 的 view 非法：{view}"
        if kind == "observe_min":
            return max(v["front"], v["top"]), None
        if kind == "chick_rabbit":
            h, legs, ask = v["heads"], v["legs"], v["ask"]
            if (4 * h - legs) % 2 != 0 or (legs - 2 * h) % 2 != 0:
                return None, f"chick_rabbit 脚数无整数解：头 {h}、脚 {legs}"
            two = (4 * h - legs) // 2
            four = (legs - 2 * h) // 2
            if two < 0 or four < 0:
                return None, f"chick_rabbit 数量为负：头 {h}、脚 {legs}"
            if ask in ("鸡", "摩托车"):
                return two, None
            if ask in ("兔", "汽车"):
                return four, None
            return None, f"chick_rabbit 的 ask 非法：{ask}"
        if kind == "pancake":
            n, m = v["n"], v["m"]
            return n * m if n >= 2 else 2 * m, None
        if kind == "ceil_div":
            total, per = v["total"], v["per"]
            return (total + per - 1) // per, None
        if kind in ("choice", "choice_count", "choice_compare"):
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
            if kind == "choice_compare":
                a, b = v["a"], v["b"]
                c = ">" if a > b else ("<" if a < b else "=")
                if options[correct] != c:
                    return None, f"choice_compare 重算得 {c}，但 correct 指向 {options[correct]}"
                return c, None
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
        if not re.fullmatch(r"own_g4_\d{3}", pid or ""):
            failures.add(f"知识点 id 格式非法：{pid!r}")
            continue
        by_id[pid] = p
        failures.check(isinstance(p.get("name"), str) and p["name"].strip(),
                       f"{pid} 的 name 为空")
        failures.check(p.get("grade") == 4, f"{pid} 的 grade 不是 4：{p.get('grade')!r}")
        failures.check(p.get("volume") in ("上", "下"),
                       f"{pid} 的 volume 非法：{p.get('volume')!r}")
        failures.check(p.get("volume") in volumes,
                       f"{pid} 的 volume 不在本次验算范围 {sorted(volumes)}：{p.get('volume')!r}")
        failures.check(p.get("unit") in ALLOWED_UNITS,
                       f"{pid} 的 unit 不在 4 年级单元目录里：{p.get('unit')!r}")
        failures.check(isinstance(p.get("description"), str) and len(p["description"].strip()) >= 8,
                       f"{pid} 的 description 为空或过短")
        prereqs = p.get("prerequisites")
        failures.check(isinstance(prereqs, list), f"{pid} 的 prerequisites 不是列表")
        if isinstance(prereqs, list):
            for pre in prereqs:
                failures.check(pre in [x.get("id") for x in points],
                               f"{pid} 的先修边指向不存在的知识点：{pre}")
                failures.check(pre != pid, f"{pid} 的先修边指向自己")
                if isinstance(pre, str) and re.fullmatch(r"own_g4_\d{3}", pre or ""):
                    failures.check(int(pre[-3:]) < int(pid[-3:]),
                                   f"{pid} 的先修边 {pre} 不是上游知识点（编号必须更小）")
    for volume in volumes:
        n = sum(1 for p in points if p.get("volume") == volume)
        failures.check(n > 0, f"{volume}册没有知识点")
    return by_id


def check_questions(questions, by_id, failures):
    ids = [q.get("id") for q in questions]
    failures.check(len(ids) == len(set(ids)), f"题目 id 有重复：{[x for x, c in Counter(ids).items() if c > 1]}")
    nums = sorted(int(i[-3:]) for i in ids if isinstance(i, str) and re.fullmatch(r"own_g4_q\d{3}", i))
    failures.check(nums == list(range(1, len(questions) + 1)),
                   f"题目 id 不连续（应为 q001～q{len(questions):03d}，实得 {len(nums)} 个有效编号）")
    per_point = Counter()
    stems_by_point = defaultdict(set)
    for q in questions:
        qid = q.get("id", "?")
        if not re.fullmatch(r"own_g4_q\d{3}", qid or ""):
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
        if kind in ("arith", "arith_missing", "div", "div_digits",
                    "bignum_place", "rewrite_unit", "approx",
                    "angle_add", "angle_read", "triangle_angle",
                    "triangle_third", "shape_prop", "unit_convert",
                    "average", "table_diff", "observe", "observe_min",
                    "chick_rabbit", "pancake", "ceil_div", "decimal_count",
                    "choice_count", "table"):
            failures.check(isinstance(ans, int) and not isinstance(ans, bool),
                           f"{qid}（{kind}）的 answer 应为整数：{ans!r}")
        elif kind in ("compare", "bignum_read", "write", "angle_type",
                      "triangle_side", "decimal_read", "decimal_write",
                      "decimal_arith", "dec_compare", "decimal_unit",
                      "decimal_tail", "decimal_shift", "unit_convert_dec",
                      "table_extreme", "div_rem", "choice_compare",
                      "choice_dec_compare", "law"):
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
            if not re.fullmatch(r"own_g4_q\d{3}", q.get("id", "")):
                failures.add(f"残留扫描：题目 id 不是自有编号：{q.get('id')!r}")
            if not re.fullmatch(r"own_g4_\d{3}", q.get("point_id", "")):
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
