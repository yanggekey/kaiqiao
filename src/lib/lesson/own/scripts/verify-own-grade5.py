#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
开窍自有题库（5 年级）自动验算脚本。

独立验算 generate-own-grade5.py 的产出：
  1. schema：知识点与题目的字段、取值、编号格式；
  2. 逐题独立重算答案：按 verify 字段里的数据重新推导答案，与 answer 逐一比对
     （算式用 ast 安全求值并以 Fraction 精确计算，不用 eval；分数、小数、方程、
     面积体积、植树、找次品、统计图等均独立重算）；
  3. 覆盖：每点恰好 4 道题，题号连续无缺；
  4. 先修图：无环、无孤点、全部可从根知识点到达、先修边只指向上游；
  5. 残留扫描：数据文件与 README 里出现任何上游标记即报错。
     （扫描范围是数据文件 own-grade5-*.json 与 own-grade5-README.md；本脚本自身含
     有待查标记的清单文本，故不在扫描范围内。）

用法：
    python3 verify-own-grade5.py                 # 验算上下册（完整批）
    python3 verify-own-grade5.py --volumes 上    # 只验算上册（先行批）
退出码 0 = 全部通过；非 0 = 有失败项（逐项列出）。
"""
import argparse
import ast
import json
import math
import re
import sys
from collections import Counter, defaultdict, deque
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
OWN_DIR = HERE.parent
POINTS_PATH = OWN_DIR / "own-grade5-points.json"
QUESTIONS_PATH = OWN_DIR / "own-grade5-questions.json"
README_PATH = OWN_DIR / "own-grade5-README.md"

ALLOWED_UNITS = {
    "小数乘法", "位置", "可能性", "小数除法", "简易方程", "多边形的面积",
    "数学广角——植树问题", "观察物体（三）", "因数与倍数", "长方体和正方体",
    "分数的意义和性质", "图形的运动（三）", "分数的加法和减法",
    "折线统计图", "数学广角——找次品",
}

# 残留扫描的禁用标记（出现即判为上游残留）。注意：本文件自身含有这份清单，
# 因此扫描范围不包括脚本文件，只包括数据文件与 README。
FORBIDDEN = ["cnm_", "taxonomy", "xiaoyang", "hassanyehiaa", "aifeng",
             "cn-math", "pansgo", "499749204"]

CHOICE_KINDS = {"choice", "choice_dec_compare", "choice_frac_type", "choice_factor",
                "choice_poss", "choice_rotate", "choice_view", "choice_chart",
                "choice_defective", "choice_pos", "equation_set"}
ALL_KINDS = CHOICE_KINDS | {
    "dec_arith", "dec_round", "dec_compare", "equation", "equation_prop",
    "letter", "area", "volume", "prism_edges", "cube_count", "unit_convert",
    "fraction", "frac_div", "frac_equal", "frac_reduce", "frac_common",
    "frac_arith", "frac_arith3", "frac_decimal", "cycle", "pattern_dec",
    "trees", "defective", "chart", "pos_pair", "factor_list", "yesno",
    "cubes_min", "ceil_div", "prime_bound",
}

INT_KINDS = {"trees", "defective", "unit_convert", "cubes_min", "ceil_div",
             "cube_count", "prism_edges", "choice_defective", "choice_factor",
             "prime_bound"}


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
# 精确计算工具（独立实现，与生成器分开写）
# ---------------------------------------------------------------------------

def F(x, d=None):
    if d is not None:
        return Fraction(x, d)
    if isinstance(x, Fraction):
        return x
    if isinstance(x, int):
        return Fraction(x)
    return Fraction(str(x))


def fmt_dec(fr):
    """Fraction 转十进制字符串（只接受有限小数；整数不带小数点）。"""
    fr = Fraction(fr)
    if fr.denominator == 1:
        return str(fr.numerator)
    d = fr.denominator
    twos = fives = 0
    while d % 2 == 0:
        d //= 2
        twos += 1
    while d % 5 == 0:
        d //= 5
        fives += 1
    if d != 1:
        raise ValueError(f"不是有限小数：{fr}")
    k = max(twos, fives)
    scaled = fr.numerator * (10 ** k) // fr.denominator
    neg = scaled < 0
    s = str(abs(scaled)).rjust(k + 1, "0")
    ip, fp = s[:-k], s[-k:].rstrip("0")
    out = ip if not fp else ip + "." + fp
    return ("-" if neg else "") + out


def fmt_frac(fr):
    fr = Fraction(fr)
    if fr.denominator == 1:
        return str(fr.numerator)
    return f"{fr.numerator}/{fr.denominator}"


def fmt_dec_fixed(fr, digits):
    fr = Fraction(fr)
    scale = 10 ** digits
    rounded = (fr * scale * 2 + 1) // 2
    ip, fp = divmod(int(rounded), scale)
    return f"{ip}.{fp:0{digits}d}" if digits > 0 else str(ip)


def eval_frac_expr(expr: str) -> Fraction:
    """安全求值：只允许数字（整数/小数）、+ - * /、括号；结果为精确 Fraction。"""
    tree = ast.parse(expr, mode="eval")

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                raise ValueError("不支持布尔常量")
            if isinstance(node.value, int):
                return Fraction(node.value)
            if isinstance(node.value, float):
                return Fraction(str(node.value))
            raise ValueError(f"不支持的常量：{node.value!r}")
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if right == 0:
                raise ValueError("除数为零")
            return left / right
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        raise ValueError(f"算式含不支持的节点：{ast.dump(node)}")

    return ev(tree)


def letter_to_expr(tpl, values):
    """把 3a+2 这类字母表达式转成可求值的算式字符串。"""
    out = []
    prev_digit = False
    for ch in tpl:
        if ch.isalpha():
            if prev_digit:
                out.append("*")
            out.append(str(values[ch]))
            prev_digit = False
        else:
            out.append(ch)
            prev_digit = ch.isdigit()
    return "".join(out)


ZH_ONES = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九"]


def num_to_zh(n: int) -> str:
    if n == 0:
        return "零"
    if n < 10:
        return ZH_ONES[n]
    if n == 10:
        return "十"
    if n < 20:
        return "十" + ZH_ONES[n - 10]
    tens, rem = divmod(n, 10)
    return ZH_ONES[tens] + "十" + ("" if rem == 0 else ZH_ONES[rem])


def is_prime(n: int) -> bool:
    if n < 2:
        return False
    if n == 2:
        return True
    if n % 2 == 0:
        return False
    i = 3
    while i * i <= n:
        if n % i == 0:
            return False
        i += 2
    return True


def divisors(n: int):
    return [d for d in range(1, n + 1) if n % d == 0]


def repetend(num, den):
    """长除法求循环节。"""
    rem = num % den
    seen = {}
    digits = []
    while rem != 0 and rem not in seen:
        seen[rem] = len(digits)
        rem *= 10
        digits.append(str(rem // den))
        rem %= den
    if rem == 0:
        return ""
    return "".join(digits[seen[rem]:])


def dec_expansion(num, den, ndigits):
    rem = num % den
    out = []
    for _ in range(ndigits):
        rem *= 10
        out.append(str(rem // den))
        rem %= den
    return "".join(out)


def min_weighings(n):
    k = 0
    p = 1
    while p < n:
        p *= 3
        k += 1
    return k


def view_heights(cubes, direction):
    """由小正方体坐标算视图每列高度：front 按 x 分组，left 按 y 分组（从前到后）。"""
    groups = {}
    for x, y, z in cubes:
        key = x if direction == "front" else y
        groups[key] = max(groups.get(key, 0), z + 1)
    return [groups[k] for k in sorted(groups)]


# ---------------------------------------------------------------------------
# 独立重算
# ---------------------------------------------------------------------------

def recompute(q, failures):
    """按 verify 字段独立重算答案；返回 (computed, error_message)。"""
    v = q["verify"]
    kind = v.get("kind")
    try:
        if kind == "dec_arith":
            return fmt_dec(eval_frac_expr(v["expr"])), None
        if kind == "dec_round":
            return fmt_dec_fixed(eval_frac_expr(v["expr"]), v["digits"]), None
        if kind in ("dec_compare", "choice_dec_compare"):
            fa, fb = F(v["a"]), F(v["b"])
            ans = ">" if fa > fb else ("<" if fa < fb else "=")
            if kind == "choice_dec_compare":
                options, correct = v["options"], v["correct"]
                if options[correct] != ans:
                    return None, f"choice_dec_compare 重算得 {ans}，但 correct 指向 {options[correct]}"
            return ans, None
        if kind == "equation":
            form = v["form"]
            a = F(v["a"])
            b = F(v["b"])
            if form == "x+a":
                x = b - a
            elif form == "x-a":
                x = b + a
            elif form == "ax":
                x = b / a
            elif form == "ax+b":
                x = (F(v["c"]) - b) / a
            elif form == "ax-b":
                x = (F(v["c"]) + b) / a
            else:
                return None, f"equation 的 form 非法：{form}"
            return fmt_dec(x), None
        if kind == "equation_set":
            expect = f"{v['a']}x={v['b']}"
            options, correct = v["options"], v["correct"]
            if options[correct] != expect:
                return None, f"equation_set 重算得 {expect}，但 correct 指向 {options[correct]}"
            return options[correct], None
        if kind == "equation_prop":
            return str(v["k"]), None
        if kind == "letter":
            expr = letter_to_expr(v["expr"], {k: val for k, val in v["values"].items()})
            return fmt_dec(eval_frac_expr(expr)), None
        if kind == "area":
            shape = v["shape"]
            if shape == "para":
                return fmt_dec(F(v["b"]) * F(v["h"])), None
            if shape == "tri":
                return fmt_dec(F(v["b"]) * F(v["h"]) / 2), None
            if shape == "trap":
                return fmt_dec((F(v["a"]) + F(v["b"])) * F(v["h"]) / 2), None
            if shape == "combo":
                total = Fraction(0)
                for part in v["parts"]:
                    sign = part.get("sign", 1)
                    if part["shape"] == "rect":
                        total += sign * F(part["l"]) * F(part["w"])
                    elif part["shape"] == "tri":
                        total += sign * F(part["b"]) * F(part["h"]) / 2
                    elif part["shape"] == "trap":
                        total += sign * (F(part["a"]) + F(part["b"])) * F(part["h"]) / 2
                    else:
                        return None, f"area combo 的 part 形状非法：{part['shape']}"
                return fmt_dec(total), None
            return None, f"area 的 shape 非法：{shape}"
        if kind == "volume":
            shape, ask = v["shape"], v["ask"]
            if shape == "cuboid":
                l, w, h = v["l"], v["w"], v["h"]
                if ask == "volume":
                    return str(l * w * h), None
                if ask == "surface":
                    return str(2 * (l * w + l * h + w * h)), None
                if ask == "capacity":
                    return str(l * w * h), None
            if shape == "cube":
                a = v["a"]
                if ask == "volume":
                    return str(a ** 3), None
                if ask == "surface":
                    return str(6 * a * a), None
                if ask == "capacity":
                    return str(a ** 3), None
            return None, f"volume 的 shape/ask 非法：{shape}/{ask}"
        if kind == "prism_edges":
            if v["shape"] == "cuboid":
                return 4 * (v["l"] + v["w"] + v["h"]), None
            if v["shape"] == "cube":
                return 12 * v["a"], None
            return None, f"prism_edges 的 shape 非法：{v['shape']}"
        if kind == "cube_count":
            return {"faces": 6, "edges": 12, "vertices": 8}[v["ask"]], None
        if kind == "unit_convert":
            rates = v["rates"]
            total = v["value"] * rates[v["from"]]
            if total % rates[v["to"]] != 0:
                return None, f"unit_convert 结果不是整数：{v}"
            return total // rates[v["to"]], None
        if kind == "fraction":
            num, den, mode = v["num"], v["den"], v["mode"]
            if not (0 < num <= den):
                return None, f"fraction 分子不合要求：{num}/{den}"
            if mode == "value":
                return f"{num}/{den}", None
            if mode == "read":
                return f"{num_to_zh(den)}分之{num_to_zh(num)}", None
            if mode == "write":
                return f"{num}/{den}", None
            return None, f"fraction 的 mode 非法：{mode}"
        if kind == "frac_div":
            return fmt_frac(F(v["a"], v["b"])), None
        if kind == "choice_frac_type":
            options, correct = v["options"], v["correct"]
            fracs = v["fracs"]
            n, d = fracs[correct]
            ok = (n < d) if v["ask"] == "proper" else (n >= d)
            if not ok:
                return None, f"choice_frac_type 的 correct 不是{('真分数' if v['ask'] == 'proper' else '假分数')}：{options[correct]}"
            return options[correct], None
        if kind == "frac_equal":
            num, den, k, ask = v["num"], v["den"], v["k"], v["ask"]
            if ask == "value":
                return f"{num * k}/{den * k}", None
            if ask == "den":
                return str(den * k), None
            if ask == "num":
                return str(num * k), None
            return None, f"frac_equal 的 ask 非法：{ask}"
        if kind == "frac_reduce":
            return fmt_frac(F(v["num"], v["den"])), None
        if kind == "frac_common":
            import math as _math
            d1, d2 = v["d1"], v["d2"]
            L = d1 * d2 // _math.gcd(d1, d2)
            return f"{v['n1'] * L // d1}/{L} 和 {v['n2'] * L // d2}/{L}", None
        if kind == "frac_arith":
            res = F(v["n1"], v["d1"])
            res = res + F(v["n2"], v["d2"]) if v["op"] == "+" else res - F(v["n2"], v["d2"])
            if res <= 0:
                return None, f"frac_arith 结果不为正：{v} = {res}"
            return fmt_frac(res), None
        if kind == "frac_arith3":
            terms, ops = v["terms"], v["ops"]
            res = F(*terms[0])
            for (n, d), op in zip(terms[1:], ops):
                res = res + F(n, d) if op == "+" else res - F(n, d)
            if res <= 0:
                return None, f"frac_arith3 结果不为正：{v} = {res}"
            return fmt_frac(res), None
        if kind == "frac_decimal":
            if v["dir"] == "f2d":
                return fmt_dec(F(v["num"], v["den"])), None
            if v["dir"] == "d2f":
                return fmt_frac(F(v["value"])), None
            return None, f"frac_decimal 的 dir 非法：{v['dir']}"
        if kind == "cycle":
            rep = repetend(v["num"], v["den"])
            if not rep:
                return None, f"cycle 不是循环小数：{v['num']}/{v['den']}"
            return rep, None
        if kind == "pattern_dec":
            return f"0.{dec_expansion(v['num'], v['den'], 4)}…", None
        if kind == "trees":
            length, spacing = v["length"], v["spacing"]
            if length % spacing != 0:
                return None, f"trees 总长不能被间距整除：{length} / {spacing}"
            k = length // spacing
            delta = {"both": 1, "neither": -1, "one": 0, "closed": 0}[v["mode"]]
            return (k + delta) * v.get("sides", 1), None
        if kind == "defective":
            return min_weighings(v["n"]), None
        if kind == "choice_defective":
            k = min_weighings(v["n"])
            options, correct = v["options"], v["correct"]
            if options[correct] != k:
                return None, f"choice_defective 重算得 {k}，但 correct 指向 {options[correct]}"
            return k, None
        if kind == "chart":
            data, ask = v["data"], v["ask"]
            if ask == "max":
                return max(data, key=lambda m: data[m]), None
            if ask == "min":
                return min(data, key=lambda m: data[m]), None
            if ask == "diff":
                return max(data.values()) - min(data.values()), None
            if ask == "value":
                return data[v["month"]], None
            return None, f"chart 的 ask 非法：{ask}"
        if kind == "choice_chart":
            data, ask = v["data"], v["ask"]
            options, correct = v["options"], v["correct"]
            if ask == "max":
                expect = max(data, key=lambda m: data[m])
            elif ask == "min":
                expect = min(data, key=lambda m: data[m])
            elif ask == "rise":
                months = list(data.keys())
                diffs = [data[months[i + 1]] - data[months[i]] for i in range(len(months) - 1)]
                best = max(range(len(diffs)), key=lambda i: diffs[i])
                if diffs.count(diffs[best]) > 1:
                    return None, f"choice_chart 的 rise 有并列最大值：{diffs}"
                expect = f"{months[best]}到{months[best + 1]}"
            else:
                return None, f"choice_chart 的 ask 非法：{ask}"
            if options[correct] != expect:
                return None, f"choice_chart 重算得 {expect}，但 correct 指向 {options[correct]}"
            return options[correct], None
        if kind == "pos_pair":
            return f"({v['col']}，{v['row']})", None
        if kind == "choice_pos":
            expect = f"({v['col']}，{v['row']})"
            options, correct = v["options"], v["correct"]
            if options[correct] != expect:
                return None, f"choice_pos 重算得 {expect}，但 correct 指向 {options[correct]}"
            return options[correct], None
        if kind == "choice_poss":
            balls, ask = v["balls"], v["ask"]
            options, correct = v["options"], v["correct"]
            if ask == "most":
                expect = max(balls, key=lambda k: balls[k])
            elif ask == "least":
                expect = min(balls, key=lambda k: balls[k])
            elif ask == "impossible":
                expect = next((c for c in options if c not in balls), None)
                if expect is None:
                    return None, "choice_poss 的 impossible 没有不在袋子里的颜色"
            else:
                return None, f"choice_poss 的 ask 非法：{ask}"
            if options[correct] != expect:
                return None, f"choice_poss 重算得 {expect}，但 correct 指向 {options[correct]}"
            return options[correct], None
        if kind == "choice_rotate":
            options, correct = v["options"], v["correct"]
            if v["ask"] == "angle":
                frm, to, direction = v["from"], v["to"], v["dir"]
                if direction == "顺时针":
                    angle = ((to - frm) % 12) * 30
                else:
                    angle = ((frm - to) % 12) * 30
                expect = f"{angle}°"
            elif v["ask"] == "to":
                frm, angle, direction = v["from"], v["angle"], v["dir"]
                steps = angle // 30
                if direction == "顺时针":
                    expect = (frm + steps - 1) % 12 + 1
                else:
                    expect = (frm - steps - 1) % 12 + 1
            else:
                return None, f"choice_rotate 的 ask 非法：{v['ask']}"
            if options[correct] != expect:
                return None, f"choice_rotate 重算得 {expect}，但 correct 指向 {options[correct]}"
            return options[correct], None
        if kind == "choice_factor":
            ask, options, correct = v["ask"], v["options"], v["correct"]
            n, m = v.get("n"), v.get("m")

            def satisfies(opt):
                if ask == "factor":
                    return n % opt == 0 and 1 < opt < n
                if ask == "multiple":
                    return opt % n == 0
                if ask == "multiple10":
                    return opt % 10 == 0
                if ask == "prime":
                    return is_prime(opt)
                if ask == "composite":
                    return (not is_prime(opt)) and opt > 1
                if ask == "common":
                    return n % opt == 0 and m % opt == 0
                if ask == "odd":
                    return opt % 2 == 1
                if ask == "even":
                    return opt % 2 == 0
                return False

            good = [i for i, o in enumerate(options) if satisfies(o)]
            if good != [correct]:
                return None, f"choice_factor（{ask}）满足条件的选项不是唯一的 correct：{good} vs {correct}"
            return options[correct], None
        if kind == "factor_list":
            return "，".join(str(d) for d in divisors(v["n"])), None
        if kind == "prime_bound":
            n, ask = v["n"], v["ask"]
            if ask == "max_prime":
                return max(p for p in range(2, n + 1) if is_prime(p)), None
            if ask == "max_composite":
                return max(c for c in range(4, n + 1) if not is_prime(c)), None
            return None, f"prime_bound 的 ask 非法：{ask}"
        if kind == "yesno":
            rule = v["rule"]
            if rule == "multiple":
                return "是" if v["n"] % v["m"] == 0 else "否", None
            if rule == "prime":
                return "是" if is_prime(v["n"]) else "否", None
            if rule == "odd":
                return "是" if v["n"] % 2 == 1 else "否", None
            if rule == "even":
                return "是" if v["n"] % 2 == 0 else "否", None
            return None, f"yesno 的 rule 非法：{rule}"
        if kind == "choice_view":
            heights = view_heights(v["cubes"], v["dir"])
            expect = "、".join(str(h) for h in heights)
            options, correct = v["options"], v["correct"]
            if options[correct] != expect:
                return None, f"choice_view 重算得 {expect}，但 correct 指向 {options[correct]}"
            return options[correct], None
        if kind == "cubes_min":
            if v["view"] == "front":
                return sum(v["heights"]), None
            if v["view"] == "top":
                return v["cells"], None
            return None, f"cubes_min 的 view 非法：{v['view']}"
        if kind == "ceil_div":
            quotient = F(v["total"]) / F(v["each"])
            if v["mode"] == "ceil":
                return math.ceil(quotient), None
            if v["mode"] == "floor":
                return math.floor(quotient), None
            return None, f"ceil_div 的 mode 非法：{v['mode']}"
        if kind == "choice":
            options, correct = v["options"], v["correct"]
            if not (0 <= correct < len(options)):
                return None, f"choice 的 correct 越界：{correct} / {len(options)}"
            if len(set(map(str, options))) != len(options):
                return None, f"choice 的选项有重复：{options}"
            return options[correct], None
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
        if not re.fullmatch(r"own_g5_\d{3}", pid or ""):
            failures.add(f"知识点 id 格式非法：{pid!r}")
            continue
        by_id[pid] = p
        failures.check(isinstance(p.get("name"), str) and p["name"].strip(),
                       f"{pid} 的 name 为空")
        failures.check(p.get("grade") == 5, f"{pid} 的 grade 不是 5：{p.get('grade')!r}")
        failures.check(p.get("volume") in ("上", "下"),
                       f"{pid} 的 volume 非法：{p.get('volume')!r}")
        failures.check(p.get("volume") in volumes,
                       f"{pid} 的 volume 不在本次验算范围 {sorted(volumes)}：{p.get('volume')!r}")
        failures.check(p.get("unit") in ALLOWED_UNITS,
                       f"{pid} 的 unit 不在 5 年级单元目录里：{p.get('unit')!r}")
        failures.check(isinstance(p.get("description"), str) and len(p["description"].strip()) >= 8,
                       f"{pid} 的 description 为空或过短")
        prereqs = p.get("prerequisites")
        failures.check(isinstance(prereqs, list), f"{pid} 的 prerequisites 不是列表")
        if isinstance(prereqs, list):
            for pre in prereqs:
                failures.check(pre in by_id or pre in [x.get("id") for x in points],
                               f"{pid} 的先修边指向不存在的知识点：{pre}")
                failures.check(pre != pid, f"{pid} 的先修边指向自己")
                if isinstance(pre, str) and re.fullmatch(r"own_g5_\d{3}", pre or ""):
                    failures.check(int(pre[-3:]) < int(pid[-3:]),
                                   f"{pid} 的先修边 {pre} 不是上游知识点（编号必须更小）")
    for volume in volumes:
        n = sum(1 for p in points if p.get("volume") == volume)
        failures.check(n > 0, f"{volume}册没有知识点")
    return by_id


def check_questions(questions, by_id, failures):
    ids = [q.get("id") for q in questions]
    failures.check(len(ids) == len(set(ids)), f"题目 id 有重复：{[x for x, c in Counter(ids).items() if c > 1]}")
    nums = sorted(int(i[-3:]) for i in ids if isinstance(i, str) and re.fullmatch(r"own_g5_q\d{3}", i))
    failures.check(nums == list(range(1, len(questions) + 1)),
                   f"题目 id 不连续（应为 q001～q{len(questions):03d}，实得 {len(nums)} 个有效编号）")
    per_point = Counter()
    stems_by_point = defaultdict(set)
    for q in questions:
        qid = q.get("id", "?")
        if not re.fullmatch(r"own_g5_q\d{3}", qid or ""):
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
        # 答案类型
        ans = q.get("answer")
        if kind in INT_KINDS:
            failures.check(isinstance(ans, int) and not isinstance(ans, bool),
                           f"{qid}（{kind}）的 answer 应为整数：{ans!r}")
        elif kind == "chart":
            ask = (verify or {}).get("ask")
            if ask in ("diff", "value"):
                failures.check(isinstance(ans, int) and not isinstance(ans, bool),
                               f"{qid}（chart/{ask}）的 answer 应为整数：{ans!r}")
            else:
                failures.check(isinstance(ans, str) and ans.strip(),
                               f"{qid}（chart/{ask}）的 answer 应为非空字符串：{ans!r}")
        elif kind == "choice_rotate":
            ask = (verify or {}).get("ask")
            if ask == "to":
                failures.check(isinstance(ans, int) and not isinstance(ans, bool),
                               f"{qid}（choice_rotate/to）的 answer 应为整数：{ans!r}")
            else:
                failures.check(isinstance(ans, str) and ans.strip(),
                               f"{qid}（choice_rotate/angle）的 answer 应为非空字符串：{ans!r}")
        elif kind in CHOICE_KINDS:
            # 选择题答案与选项同类型（整数选项答整数，文字选项答文字）
            opts = q.get("options") or []
            if opts:
                expect_int = isinstance(opts[0], int)
                if expect_int:
                    failures.check(isinstance(ans, int) and not isinstance(ans, bool),
                                   f"{qid}（{kind}）的 answer 应为整数：{ans!r}")
                else:
                    failures.check(isinstance(ans, str) and ans.strip(),
                                   f"{qid}（{kind}）的 answer 应为非空字符串：{ans!r}")
        else:
            failures.check(isinstance(ans, str) and ans.strip(),
                           f"{qid}（{kind}）的 answer 应为非空字符串：{ans!r}")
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
            if not re.fullmatch(r"own_g5_q\d{3}", q.get("id", "")):
                failures.add(f"残留扫描：题目 id 不是自有编号：{q.get('id')!r}")
            if not re.fullmatch(r"own_g5_\d{3}", q.get("point_id", "")):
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
