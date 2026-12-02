#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
开窍自有题库（4 年级）生成器。

依据：人教版小学数学 4 年级上下册公开课标单元目录（2012 版）＋原创/程序生成。
全部文字、题干、答案均为本脚本原创编写或由本脚本按规则程序生成；不含任何
第三方题库、知识图谱数据。

用法：
    python3 generate-own-grade4.py --volume shang   # 只生成上册（先行批）
    python3 generate-own-grade4.py --volume all     # 生成上下册（完整批）
输出：../own-grade4-points.json、../own-grade4-questions.json（相对本脚本所在目录的父目录）
生成是确定性的：同一版本脚本＋同一参数，输出完全相同（随机数种子由知识点编号派生）。
验算：生成后必须用 verify-own-grade4.py 独立验算，100% 通过才算完成。
"""
import argparse
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OWN_DIR = HERE.parent

# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------

def rng_for(point_id: str, spec_index: int) -> random.Random:
    """由知识点编号派生的确定性随机数种子。"""
    num = int(point_id.split("_")[-1])
    return random.Random(num * 1000 + spec_index)


def sample(rng: random.Random, spec):
    """spec 可以是具体值、(lo, hi) 区间元组或候选列表。"""
    if isinstance(spec, list):
        return rng.choice(spec)
    if isinstance(spec, tuple) and len(spec) == 2 and all(isinstance(x, int) for x in spec):
        return rng.randint(spec[0], spec[1])
    return spec


def make_options(rng: random.Random, correct, distractors):
    """构造选择题选项：正确答案＋干扰项，洗牌后返回 (options, correct_index)。
    要求：正确答案与干扰项互不相同，干扰项之间也互不相同。"""
    pool = [correct]
    for d in distractors:
        if d not in pool:
            pool.append(d)
    if len(pool) < 2:
        raise ValueError(f"选项不足：correct={correct!r} distractors={distractors!r}")
    rng.shuffle(pool)
    return pool, pool.index(correct)


_ZH_DIGITS = "零一二三四五六七八九"


def _read_group4(g: int, leading: bool = False) -> str:
    """读一个四位数以内的小节（0～9999）。
    十位上的 1 只有在整个数的最高位时读“十”，否则读“一十”
    （如 10 读“十”，1010 读“一千零一十”，10010 读“一万零一十”）。"""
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
    """阿拉伯数字转中文读法（0～9999 亿，万进制分节；生成题干用；验算脚本有独立实现）。
    规则：每 4 位一节（个、万、亿）；节内末尾的 0 不读，中间连续的 0 只读一个零；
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


def to_thousandths(s: str) -> int:
    """小数字符串转以千分之一为单位的整数，如 "3.25" -> 3250，"12" -> 12000。"""
    if "." in s:
        ip, fp = s.split(".")
        return int(ip) * 1000 + int((fp + "000")[:3])
    return int(s) * 1000


def fmt_thousandths(t: int) -> str:
    """以千分之一为单位的整数转最简小数字符串，如 3250 -> "3.25"，3000 -> "3"。"""
    if t < 0:
        return "-" + fmt_thousandths(-t)
    ip, fp = divmod(t, 1000)
    if fp == 0:
        return str(ip)
    return f"{ip}.{f'{fp:03d}'.rstrip('0')}"


def fmt_places(value_int: int, places: int) -> str:
    """按指定小数位数格式化整数值，如 (325, 2) -> "3.25"，(320, 2) -> "3.20"。"""
    unit = 10 ** places
    return f"{value_int // unit}.{value_int % unit:0{places}d}"


def decimal_to_zh(s: str) -> str:
    """小数转中文读法，如 "3.25" -> "三点二五"，"0.05" -> "零点零五"。"""
    ip, fp = s.split(".")
    return num_to_zh_big(int(ip)) + "点" + "".join(_ZH_DIGITS[int(d)] for d in fp)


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
LAW_OPTIONS = ["加法交换律", "加法结合律", "乘法交换律", "乘法结合律", "乘法分配律"]


# ---------------------------------------------------------------------------
# 词库与应用题模板（原创编写）
# ---------------------------------------------------------------------------

# 三位数乘两位数应用题模板（a 为三位数，b 为两位数）
WORD_TEMPLATES_MUL_BIG = [
    "每箱装 {a} 个零件，{b} 箱一共装了几个零件？",
    "一辆卡车一次运 {a} 袋大米，运 {b} 次一共运了几袋大米？",
    "一个仓库每天运出 {a} 箱货物，{b} 天一共运出几箱货物？",
    "一本字典有 {a} 页，{b} 本字典一共有几页？",
]
# 除数是两位数的除法应用题模板（a = b × 商，保证整除）
WORD_TEMPLATES_DIV_BIG = [
    "把 {a} 千克苹果装进每袋 {b} 千克的袋子，可以装几袋？",
    "有 {a} 支铅笔，每 {b} 支装一盒，可以装几盒？",
    "一根绳子长 {a} 米，每 {b} 米剪一段，可以剪几段？",
    "学校买来 {a} 本练习本，平均分给 {b} 个班，每个班分几本？",
]
# 小数加法应用题模板（a、b 为两位小数）
WORD_TEMPLATES_DEC_ADD = [
    "一支钢笔 {a} 元，一本笔记本 {b} 元，买这两样东西一共要几元？",
    "小红买一本书花了 {a} 元，买一个文具盒花了 {b} 元，一共花了几元？",
    "一根绳子长 {a} 米，另一根绳子长 {b} 米，两根绳子一共长几米？",
]
# 小数减法应用题模板（a > b）
WORD_TEMPLATES_DEC_SUB = [
    "一根绳子长 {a} 米，用去 {b} 米，还剩几米？",
    "小明有 {a} 元，买书花了 {b} 元，还剩几元？",
    "一桶油重 {a} 千克，用去 {b} 千克，还剩几千克？",
]
# 等边三角形周长应用题模板
WORD_TEMPLATES_PERIM_TRIANGLE = [
    "等边三角形的边长是 {a} 厘米，它的周长是多少厘米？",
    "一个等边三角形的边长是 {a} 分米，它的周长是多少分米？",
]

WORD_BANK = {
    "mul_big": (WORD_TEMPLATES_MUL_BIG, "*"),
    "div_big": (WORD_TEMPLATES_DIV_BIG, "/"),
    "dec_add": (WORD_TEMPLATES_DEC_ADD, "dec_add"),
    "dec_sub": (WORD_TEMPLATES_DEC_SUB, "dec_sub"),
    "perim_triangle": (WORD_TEMPLATES_PERIM_TRIANGLE, "tri_perim"),
}

# ---------------------------------------------------------------------------
# 运算数约束检查与采样
# ---------------------------------------------------------------------------

def _check_arith_constraints(a, b, op, p):
    """按约束检查一对运算数是否可用；返回 True/False。"""
    if op == "+":
        s = a + b
        if "max_sum" in p and s > p["max_sum"]:
            return False
        if "min_sum" in p and s < p["min_sum"]:
            return False
        if "max_result" in p and s > p["max_result"]:
            return False
        if "min_result" in p and s < p["min_result"]:
            return False
    elif op == "-":
        if a < b:
            return False
        d = a - b
        if "max_result" in p and d > p["max_result"]:
            return False
        if "min_result" in p and d < p["min_result"]:
            return False
    elif op == "*":
        v = a * b
        if "max_result" in p and v > p["max_result"]:
            return False
        if "min_result" in p and v < p["min_result"]:
            return False
        if p.get("constraint") in ("no_carry32", "carry32"):
            # 三位数乘两位数：逐位乘积与部分积相加是否进位
            b0, b1 = b % 10, b // 10
            no_carry = True
            for ch in str(a):
                if int(ch) * b0 >= 10 or int(ch) * b1 >= 10:
                    no_carry = False
            # 部分积相加的进位检查（第二部分积要错一位再加：p0 + p1×10）
            p0, p1 = a * b0, a * b1
            carry = 0
            x, y = p0, p1 * 10
            while x > 0 or y > 0:
                if (x % 10) + (y % 10) + carry >= 10:
                    no_carry = False
                    carry = 1
                else:
                    carry = 0
                x //= 10
                y //= 10
            if p["constraint"] == "no_carry32" and not no_carry:
                return False
            if p["constraint"] == "carry32" and no_carry:
                return False
    return True


def _sample_pair(rng, p):
    """按参数采样一对运算数（a, b），满足全部约束；最多试 500 次。"""
    op = p["op"]
    for _ in range(500):
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        if _check_arith_constraints(a, b, op, p):
            return a, b
    raise ValueError(f"无法采样满足约束的运算数：{p}")


# ---------------------------------------------------------------------------
# 出题构造器
# ---------------------------------------------------------------------------

def q_arith(point_id, rng, p):
    """加减法填空：题干为算式，答案为得数；verify 存算式文本。"""
    op = p["op"]
    a, b = _sample_pair(rng, p)
    ans = a + b if op == "+" else a - b
    return {"point_id": point_id, "kind": "arith",
            "stem": f"{a} {op} {b} = （ ）", "answer": ans,
            "verify": {"kind": "arith", "expr": f"{a}{op}{b}"}}


def q_mul(point_id, rng, p):
    """乘法填空：题干用 ×，verify 存 * 算式。"""
    a, b = _sample_pair(rng, {**p, "op": "*"})
    ans = a * b
    return {"point_id": point_id, "kind": "arith",
            "stem": f"{a} × {b} = （ ）", "answer": ans,
            "verify": {"kind": "arith", "expr": f"{a}*{b}"}}


def q_div(point_id, rng, p):
    """除法填空：由除数×商反推被除数，保证整除。"""
    for _ in range(500):
        d = sample(rng, p["divisor"])
        qv = sample(rng, p["quotient"])
        dividend = d * qv
        if "max_dividend" in p and dividend > p["max_dividend"]:
            continue
        if "min_dividend" in p and dividend < p["min_dividend"]:
            continue
        return {"point_id": point_id, "kind": "div",
                "stem": f"{dividend} ÷ {d} = （ ）", "answer": qv,
                "verify": {"kind": "div", "dividend": dividend, "divisor": d}}
    raise ValueError(f"无法采样满足约束的除法：{p}")


def q_div_rem(point_id, rng, p):
    """有余数的除法：余数大于 0，答案写“商几余几”。"""
    for _ in range(500):
        d = sample(rng, p["dividend"])
        v = sample(rng, p["divisor"])
        if d % v == 0:
            continue
        q, r = divmod(d, v)
        if q == 0:
            continue
        return {"point_id": point_id, "kind": "div_rem",
                "stem": f"{d} ÷ {v} = （ ）", "answer": f"商 {q} 余 {r}",
                "verify": {"kind": "div_rem", "dividend": d, "divisor": v}}
    raise ValueError(f"无法采样有余数的除法：{p}")


def q_div_digits(point_id, rng, p):
    """商是几位数：答案为商的位数。"""
    d = sample(rng, p["dividend"])
    v = sample(rng, p["divisor"])
    q = d // v
    if q == 0:
        raise ValueError(f"商为 0：{d} ÷ {v}")
    return {"point_id": point_id, "kind": "div_digits",
            "stem": f"{d} ÷ {v} 的商是（ ）位数。", "answer": len(str(q)),
            "verify": {"kind": "div_digits", "dividend": d, "divisor": v}}


def q_missing(point_id, rng, p):
    """求未知数：采样两个运算数算出得数，把其中一个挖空。支持 + - * / 四种运算。"""
    op = p["op"]
    missing = p["missing"]
    for _ in range(500):
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        if op == "+":
            total = a + b
        elif op == "-":
            if a < b:
                continue
            total = a - b
        elif op == "*":
            total = a * b
        elif op == "/":
            qv = sample(rng, p["quotient"]) if "quotient" in p else None
            if qv is None:
                continue
            a = b * qv
            total = qv
        else:
            raise ValueError(f"未知运算：{op}")
        if "max_sum" in p and total > p["max_sum"]:
            continue
        if "min_sum" in p and total < p["min_sum"]:
            continue
        if "max_result" in p and total > p["max_result"]:
            continue
        if "min_result" in p and total < p["min_result"]:
            continue
        op_sym = {"+": "+", "-": "-", "*": "×", "/": "÷"}[op]
        if missing == "b":
            stem = f"{a} {op_sym} （ ） = {total}"
        elif missing == "a":
            stem = f"（ ） {op_sym} {b} = {total}"
        else:
            stem = f"{a} {op_sym} {b} = （ ）"
        ans = b if missing == "b" else (a if missing == "a" else total)
        verify = {"kind": "arith_missing", "op": op,
                  "a": None if missing == "a" else a,
                  "b": None if missing == "b" else b,
                  "total": total, "missing": missing}
        return {"point_id": point_id, "kind": "arith_missing",
                "stem": stem, "answer": ans, "verify": verify}
    raise ValueError(f"无法采样满足约束的求未知数：{p}")


def q_compare(point_id, rng, p, as_choice=False):
    """比大小：填＞、＜或＝。as_choice=True 时改为三选一。"""
    for _ in range(200):
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        if a == b and rng.random() < 0.75:
            continue
        break
    ans = ">" if a > b else ("<" if a < b else "=")
    if as_choice:
        options, correct = make_options(rng, ans, [">", "<", "="])
        return {"point_id": point_id, "kind": "choice_compare",
                "stem": f"在○里填上＞、＜或＝：{a} ○ {b}", "options": options,
                "answer": ans,
                "verify": {"kind": "choice_compare", "a": a, "b": b,
                           "options": options, "correct": correct}}
    return {"point_id": point_id, "kind": "compare",
            "stem": f"在○里填上＞、＜或＝：{a} ○ {b}", "answer": ans,
            "verify": {"kind": "compare", "a": a, "b": b}}


def q_choice(point_id, rng, p):
    """通用选择题：题干、正确答案、干扰项、判断规则（规则供人工审计）。"""
    options, correct = make_options(rng, p["correct"], p["distractors"])
    return {"point_id": point_id, "kind": "choice",
            "stem": p["stem"], "options": options, "answer": p["correct"],
            "verify": {"kind": "choice", "options": options, "correct": correct,
                       "rule": p.get("rule", "")}}


def q_choice_count_gen(point_id, rng, p):
    """数图形个数（三选一/四选一）：题干用图形名称列出，数出目标图形个数。"""
    if "items" in p:
        items = list(p["items"])
    else:
        items = [rng.choice(p["pool"]) for _ in range(sample(rng, p["n"]))]
    target = p["target"]
    ans = items.count(target)
    shown = "、".join(items)
    stem = f"数一数：{shown}，{target}有（ ）个。"
    distractors = [x for x in (ans - 1, ans + 1, ans + 2, ans - 2) if x >= 0 and x != ans]
    options, correct = make_options(rng, ans, distractors[:3])
    return {"point_id": point_id, "kind": "choice_count",
            "stem": stem, "options": options, "answer": ans,
            "verify": {"kind": "choice_count", "items": items, "target": target,
                       "options": options, "correct": correct}}


def q_mixed(point_id, rng, p):
    """四则混合运算：按模板采样算式，验算脚本用抽象语法树按运算顺序求值。
    模板：A a+b÷c；B a-b×c；C (a-b)×c；D a×b+c×d；E a÷(b+c)；
    F a+b×c-d；G (a+b)×c；H a-(b-c)；I (a+b)+c；J a+(b+c)；
    K (a×b)×c；L a×(b×c)；M a-b-c。"""
    pat = p["pattern"]
    for _ in range(500):
        if pat == "A":
            a = sample(rng, p.get("a", (50, 200)))
            b = sample(rng, p.get("b", (20, 90)))
            c = sample(rng, p.get("c", (2, 9)))
            if b % c != 0:
                continue
            expr, stem, ans = f"{a}+{b}/{c}", f"{a} + {b} ÷ {c} = （ ）", a + b // c
        elif pat == "B":
            a = sample(rng, p.get("a", (100, 300)))
            b = sample(rng, p.get("b", (2, 9)))
            c = sample(rng, p.get("c", (10, 20)))
            if a <= b * c:
                continue
            expr, stem, ans = f"{a}-{b}*{c}", f"{a} - {b} × {c} = （ ）", a - b * c
        elif pat == "C":
            a = sample(rng, p.get("a", (50, 150)))
            b = sample(rng, p.get("b", (10, 40)))
            c = sample(rng, p.get("c", (2, 9)))
            if a <= b:
                continue
            expr, stem, ans = f"({a}-{b})*{c}", f"({a} - {b}) × {c} = （ ）", (a - b) * c
        elif pat == "D":
            a = sample(rng, p.get("a", (2, 9)))
            b = sample(rng, p.get("b", (10, 20)))
            c = sample(rng, p.get("c", (2, 9)))
            d = sample(rng, p.get("d", (10, 20)))
            expr, stem, ans = f"{a}*{b}+{c}*{d}", f"{a} × {b} + {c} × {d} = （ ）", a * b + c * d
        elif pat == "E":
            b = sample(rng, p.get("b", (2, 9)))
            c = sample(rng, p.get("c", (2, 9)))
            k = sample(rng, p.get("k", (5, 30)))
            a = (b + c) * k
            expr, stem, ans = f"{a}/({b}+{c})", f"{a} ÷ ({b} + {c}) = （ ）", k
        elif pat == "F":
            a = sample(rng, p.get("a", (50, 200)))
            b = sample(rng, p.get("b", (2, 9)))
            c = sample(rng, p.get("c", (10, 20)))
            d = sample(rng, p.get("d", (10, 50)))
            if a + b * c <= d:
                continue
            expr, stem, ans = f"{a}+{b}*{c}-{d}", f"{a} + {b} × {c} - {d} = （ ）", a + b * c - d
        elif pat == "G":
            a = sample(rng, p.get("a", (10, 50)))
            b = sample(rng, p.get("b", (10, 50)))
            c = sample(rng, p.get("c", (2, 9)))
            expr, stem, ans = f"({a}+{b})*{c}", f"({a} + {b}) × {c} = （ ）", (a + b) * c
        elif pat == "H":
            a = sample(rng, p.get("a", (100, 300)))
            b = sample(rng, p.get("b", (20, 80)))
            c = sample(rng, p.get("c", (5, 19)))
            if b <= c:
                continue
            expr, stem, ans = f"{a}-({b}-{c})", f"{a} - ({b} - {c}) = （ ）", a - (b - c)
        elif pat == "I":
            a = sample(rng, p.get("a", (10, 99)))
            b = sample(rng, p.get("b", (10, 99)))
            c = sample(rng, p.get("c", (10, 99)))
            expr, stem, ans = f"({a}+{b})+{c}", f"({a} + {b}) + {c} = （ ）", a + b + c
        elif pat == "J":
            a = sample(rng, p.get("a", (10, 99)))
            b = sample(rng, p.get("b", (10, 99)))
            c = sample(rng, p.get("c", (10, 99)))
            expr, stem, ans = f"{a}+({b}+{c})", f"{a} + ({b} + {c}) = （ ）", a + b + c
        elif pat == "K":
            a = sample(rng, p.get("a", (2, 9)))
            b = sample(rng, p.get("b", (2, 9)))
            c = sample(rng, p.get("c", (10, 99)))
            expr, stem, ans = f"({a}*{b})*{c}", f"({a} × {b}) × {c} = （ ）", a * b * c
        elif pat == "L":
            a = sample(rng, p.get("a", (2, 9)))
            b = sample(rng, p.get("b", (2, 9)))
            c = sample(rng, p.get("c", (10, 99)))
            expr, stem, ans = f"{a}*({b}*{c})", f"{a} × ({b} × {c}) = （ ）", a * b * c
        elif pat == "M":
            a = sample(rng, p.get("a", (100, 300)))
            b = sample(rng, p.get("b", (20, 80)))
            c = sample(rng, p.get("c", (5, 19)))
            if a - b - c <= 0:
                continue
            expr, stem, ans = f"{a}-{b}-{c}", f"{a} - {b} - {c} = （ ）", a - b - c
        else:
            raise ValueError(f"未知混合运算模板：{pat}")
        return {"point_id": point_id, "kind": "arith",
                "stem": stem, "answer": ans,
                "verify": {"kind": "arith", "expr": expr}}
    raise ValueError(f"无法采样混合运算：{p}")


def q_friendly(point_id, rng, p):
    """简便计算：凑整的算式（凑百、25×4、125×8、凑十再乘）。
    form：add100 / mul254 / mul1258 / distrib10。"""
    form = p["form"]
    if form == "add100":
        a = sample(rng, (10, 90))
        b = 100 - a
        c = sample(rng, (10, 99))
        expr, stem, ans = f"({a}+{b})+{c}", f"({a} + {b}) + {c} = （ ）", 100 + c
    elif form == "mul254":
        c = sample(rng, (2, 9))
        expr, stem, ans = f"25*4*{c}", f"25 × 4 × {c} = （ ）", 100 * c
    elif form == "mul1258":
        c = sample(rng, (2, 9))
        expr, stem, ans = f"125*8*{c}", f"125 × 8 × {c} = （ ）", 1000 * c
    elif form == "distrib10":
        a = sample(rng, (1, 9))
        b = 10 - a
        c = sample(rng, (10, 99))
        expr, stem, ans = f"({a}+{b})*{c}", f"({a} + {b}) × {c} = （ ）", 10 * c
    else:
        raise ValueError(f"未知简便计算形式：{form}")
    return {"point_id": point_id, "kind": "arith",
            "stem": stem, "answer": ans,
            "verify": {"kind": "arith", "expr": expr}}

# ---------------------------------------------------------------------------
# 大数的认识
# ---------------------------------------------------------------------------

def q_bignum_read(point_id, rng, p):
    """大数的读法：答案为中文读法。"""
    num = sample(rng, p["num"])
    return {"point_id": point_id, "kind": "bignum_read",
            "stem": f"{num} 读作（ ）。", "answer": num_to_zh_big(num),
            "verify": {"kind": "bignum_read", "num": num}}


def q_bignum_write(point_id, rng, p):
    """大数的写法：题干给中文读法，答案为阿拉伯数字（字符串）。"""
    num = sample(rng, p["num"])
    reading = num_to_zh_big(num)
    return {"point_id": point_id, "kind": "write",
            "stem": f"{reading}写作（ ）。", "answer": str(num),
            "verify": {"kind": "write", "num": num}}


def q_bignum_place(point_id, rng, p):
    """大数的数位：某一位上的数字是几。"""
    num = sample(rng, p["num"])
    places = [pl for pl in p["places"] if PLACE_EXP[pl] < len(str(num))]
    if not places:
        raise ValueError(f"大数数位没有可用数位：{num} / {p['places']}")
    place = rng.choice(places)
    ans = (num // 10 ** PLACE_EXP[place]) % 10
    return {"point_id": point_id, "kind": "bignum_place",
            "stem": f"{num} 这个数，{place}位上的数字是（ ）。", "answer": ans,
            "verify": {"kind": "bignum_place", "num": num, "place": place}}


def q_rewrite_unit(point_id, rng, p):
    """改写成用“万”或“亿”作单位的数：只用于整万、整亿数。"""
    unit = p["unit"]
    k = sample(rng, p["k"])
    num = k * 10000 if unit == "万" else k * 100000000
    return {"point_id": point_id, "kind": "rewrite_unit",
            "stem": f"{num} = （ ）{unit}。", "answer": k,
            "verify": {"kind": "rewrite_unit", "num": num, "unit": unit}}


def q_approx(point_id, rng, p):
    """求近似数：四舍五入到万位或亿位，答案为约等于的万数或亿数。"""
    unit = p["unit"]
    num = sample(rng, p["num"])
    if unit == "万":
        ans = (num + 5000) // 10000
    else:
        ans = (num + 50000000) // 100000000
    return {"point_id": point_id, "kind": "approx",
            "stem": f"{num} 省略{unit}位后面的尾数，约是（ ）{unit}。", "answer": ans,
            "verify": {"kind": "approx", "num": num, "unit": unit}}


def q_bignum_extreme(point_id, rng, p):
    """大数比大小（选择题）：从 4 个数中选最大或最小的。"""
    nums = rng.sample(range(p["lo"], p["hi"] + 1), 4)
    mode = p["mode"]
    correct = max(nums) if mode == "max" else min(nums)
    word = "最大" if mode == "max" else "最小"
    options, idx = make_options(rng, correct, [n for n in nums if n != correct])
    ordered = sorted(nums, reverse=(mode == "max"))
    rule = f"从大到小排列：" + "＞".join(str(n) for n in sorted(nums, reverse=True)) + f"，{word}的是 {correct}。"
    return {"point_id": point_id, "kind": "choice",
            "stem": f"下面各数中，{word}的是（ ）。", "options": options,
            "answer": correct,
            "verify": {"kind": "choice", "options": options, "correct": idx, "rule": rule}}


# ---------------------------------------------------------------------------
# 角与三角形
# ---------------------------------------------------------------------------

def q_angle_read(point_id, rng, p):
    """量角器读数：角的一边与 0° 刻度线重合，另一边指着几度。"""
    deg = sample(rng, p["deg"])
    return {"point_id": point_id, "kind": "angle_read",
            "stem": f"量角器上，角的一边与 0° 刻度线重合，另一边指着 {deg}°，这个角是（ ）度。",
            "answer": deg,
            "verify": {"kind": "angle_read", "deg": deg}}


def q_angle_add(point_id, rng, p):
    """两个角拼起来：度数相加。"""
    a = sample(rng, p["a"])
    b = sample(rng, p["b"])
    return {"point_id": point_id, "kind": "angle_add",
            "stem": f"把一个 {a}° 的角和一个 {b}° 的角拼在一起，拼成的角是（ ）°。",
            "answer": a + b,
            "verify": {"kind": "angle_add", "a": a, "b": b}}


def angle_kind(deg: int) -> str:
    """按度数判断角的种类。"""
    if deg < 90:
        return "锐角"
    if deg == 90:
        return "直角"
    if deg < 180:
        return "钝角"
    if deg == 180:
        return "平角"
    return "周角"


def q_angle_type(point_id, rng, p):
    """角的分类：按度数判断是锐角、直角、钝角、平角还是周角。"""
    deg = sample(rng, p["deg"])
    return {"point_id": point_id, "kind": "angle_type",
            "stem": f"一个角是 {deg}°，它是（ ）。", "answer": angle_kind(deg),
            "verify": {"kind": "angle_type", "deg": deg}}


def q_triangle_angle(point_id, rng, p):
    """求三角形的第三个角：180° 减去已知的两个角。"""
    a = sample(rng, p["a"])
    b = sample(rng, p["b"])
    if a + b >= 180:
        raise ValueError(f"三角形两角之和不小于 180°：{a} + {b}")
    stem = p.get("stem", "一个三角形的两个角分别是 {a}° 和 {b}°，第三个角是（ ）°。")
    return {"point_id": point_id, "kind": "triangle_angle",
            "stem": stem.format(a=a, b=b), "answer": 180 - a - b,
            "verify": {"kind": "triangle_angle", "a": a, "b": b}}


def q_triangle_side(point_id, rng, p):
    """三角形的三边关系：任意两边之和大于第三边，才能围成三角形。"""
    mode = p["mode"]
    for _ in range(500):
        a = sample(rng, p.get("a", (2, 9)))
        b = sample(rng, p.get("b", (2, 9)))
        if mode == "yes":
            lo = abs(a - b) + 1
            hi = a + b - 1
            if lo > hi:
                continue
            c = rng.randint(lo, hi)
        else:
            c = a + b + sample(rng, (1, 3))
        ok = a + b > c and a + c > b and b + c > a
        if (mode == "yes") != ok:
            continue
        return {"point_id": point_id, "kind": "triangle_side",
                "stem": f"三条线段分别长 {a} 厘米、{b} 厘米、{c} 厘米，它们（ ）围成一个三角形。",
                "answer": "能" if ok else "不能",
                "verify": {"kind": "triangle_side", "sides": [a, b, c]}}
    raise ValueError(f"无法采样三边关系：{p}")


def q_triangle_third(point_id, rng, p):
    """三角形第三条边最长是多少（取整厘米数）：小于两边之和。"""
    a = sample(rng, p["a"])
    b = sample(rng, p["b"])
    return {"point_id": point_id, "kind": "triangle_third",
            "stem": f"一个三角形的两条边分别是 {a} 厘米和 {b} 厘米，第三条边最长是（ ）厘米（取整厘米数）。",
            "answer": a + b - 1,
            "verify": {"kind": "triangle_third", "a": a, "b": b}}


def q_shape_prop(point_id, rng, p):
    """图形的边、角、对边平行组数。"""
    shape, prop = p["shape"], p["prop"]
    ans = SHAPE_PROPS[shape][prop]
    if prop == "边":
        stem = f"{shape}有（ ）条边。"
    elif prop == "角":
        stem = f"{shape}有（ ）个角。"
    else:
        stem = f"{shape}有（ ）组对边互相平行。"
    return {"point_id": point_id, "kind": "shape_prop",
            "stem": stem, "answer": ans,
            "verify": {"kind": "shape_prop", "shape": shape, "prop": prop}}


# ---------------------------------------------------------------------------
# 运算定律
# ---------------------------------------------------------------------------

def _law_equation(pattern, a, b, c):
    """按定律模式生成等式两边的算式文本（× 号，供题干用）。"""
    if pattern == "swap_add":
        return f"{a} + {b} = {b} + {a}"
    if pattern == "group_add":
        return f"({a} + {b}) + {c} = {a} + ({b} + {c})"
    if pattern == "swap_mul":
        return f"{a} × {b} = {b} × {a}"
    if pattern == "group_mul":
        return f"({a} × {b}) × {c} = {a} × ({b} × {c})"
    if pattern == "distrib":
        return f"({a} + {b}) × {c} = {a} × {c} + {b} × {c}"
    raise ValueError(f"未知定律模式：{pattern}")


def q_law(point_id, rng, p):
    """运算定律辨认：给出等式，从五种定律中选出运用了哪一条。"""
    pattern = p["pattern"]
    a = sample(rng, p["a"])
    b = sample(rng, p["b"])
    c = sample(rng, p.get("c", 0)) if "c" in p else 0
    eq = _law_equation(pattern, a, b, c)
    correct = LAW_NAMES[pattern]
    options, idx = make_options(rng, correct,
                                [x for x in LAW_OPTIONS if x != correct])
    verify = {"kind": "law", "pattern": pattern, "a": a, "b": b,
              "options": options, "correct": idx}
    if "c" in p:
        verify["c"] = c
    return {"point_id": point_id, "kind": "law",
            "stem": f"{eq}，运用了（ ）。", "options": options, "answer": correct,
            "verify": verify}

# ---------------------------------------------------------------------------
# 小数
# ---------------------------------------------------------------------------

def q_decimal_read(point_id, rng, p):
    """小数的读法：整数部分按整数读，小数部分按数字依次读。"""
    value = sample(rng, p["values"])
    return {"point_id": point_id, "kind": "decimal_read",
            "stem": f"{value} 读作（ ）。", "answer": decimal_to_zh(value),
            "verify": {"kind": "decimal_read", "value": value}}


def q_decimal_write(point_id, rng, p):
    """小数的写法：中文读法写作阿拉伯数字。"""
    value = sample(rng, p["values"])
    reading = decimal_to_zh(value)
    return {"point_id": point_id, "kind": "decimal_write",
            "stem": f"{reading}写作（ ）。", "answer": value,
            "verify": {"kind": "decimal_write", "value": value, "reading": reading}}


def q_decimal_arith(point_id, rng, p):
    """小数的加减法：以 10 的 -places 次方为单位的整数运算，避免浮点误差。
    题干按 places 位格式化，答案是最简小数。"""
    op = p["op"]
    places = p.get("places", 2)
    unit = 10 ** places
    for _ in range(500):
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        if op == "-":
            if a < b:
                a, b = b, a
            total = a - b
        else:
            total = a + b
        if "max_result" in p and total > p["max_result"]:
            continue
        if "min_result" in p and total < p["min_result"]:
            continue
        a_s, b_s = fmt_places(a, places), fmt_places(b, places)
        ans = fmt_thousandths(total * 10 ** (3 - places))
        return {"point_id": point_id, "kind": "decimal_arith",
                "stem": f"{a_s} {op} {b_s} = （ ）", "answer": ans,
                "verify": {"kind": "decimal_arith", "a": a_s, "b": b_s, "op": op}}
    raise ValueError(f"无法采样小数运算：{p}")


def q_decimal_arith3(point_id, rng, p):
    """小数加减混合运算：三个两位小数，按从左往右的顺序算。"""
    ops = p["ops"]
    friendly = p.get("friendly") == "add"
    for _ in range(500):
        if friendly:
            a = sample(rng, (100, 900))
            b = 2000 - a
            c = sample(rng, (10, 999))
        else:
            a = sample(rng, p["a"])
            b = sample(rng, p["b"])
            c = sample(rng, p["c"])
        v1 = a + b if ops[0] == "+" else a - b
        v2 = v1 + c if ops[1] == "+" else v1 - c
        if v1 < 0 or v2 < 0:
            continue
        a_s, b_s, c_s = fmt_places(a, 2), fmt_places(b, 2), fmt_places(c, 2)
        ans = fmt_thousandths(v2 * 10)
        return {"point_id": point_id, "kind": "decimal_arith",
                "stem": f"{a_s} {ops[0]} {b_s} {ops[1]} {c_s} = （ ）", "answer": ans,
                "verify": {"kind": "decimal_arith", "a": a_s, "b": b_s,
                           "c": c_s, "ops": ops}}
    raise ValueError(f"无法采样小数混合运算：{p}")


def q_dec_compare(point_id, rng, p, as_choice=False):
    """小数的大小比较：按整数单位比较。places 为小数位数。"""
    places = p.get("places", 2)
    for _ in range(200):
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        if a == b and rng.random() < 0.75:
            b = a + rng.choice([-1, 1]) * 10 ** (places - 1)
            if b < 0:
                b = a + 10 ** (places - 1)
        a_s, b_s = fmt_places(a, places), fmt_places(b, places)
        ans = ">" if a > b else ("<" if a < b else "=")
        stem = f"在○里填上＞、＜或＝：{a_s} ○ {b_s}"
        if as_choice:
            options, correct = make_options(rng, ans, [">", "<", "="])
            return {"point_id": point_id, "kind": "choice_dec_compare",
                    "stem": stem, "options": options, "answer": ans,
                    "verify": {"kind": "choice_dec_compare", "a": a_s, "b": b_s,
                               "options": options, "correct": correct}}
        return {"point_id": point_id, "kind": "dec_compare",
                "stem": stem, "answer": ans,
                "verify": {"kind": "dec_compare", "a": a_s, "b": b_s}}


def q_decimal_extreme(point_id, rng, p):
    """小数比大小（选择题）：从 4 个小数中选最大或最小的。"""
    cands = list(p["candidates"])
    vals = rng.sample(cands, 4)
    mode = p["mode"]
    key = to_thousandths
    correct = max(vals, key=key) if mode == "max" else min(vals, key=key)
    word = "最大" if mode == "max" else "最小"
    options, idx = make_options(rng, correct, [v for v in vals if v != correct])
    ordered = sorted(vals, key=key, reverse=True)
    rule = "从大到小排列：" + "＞".join(ordered) + f"，{word}的是 {correct}。"
    return {"point_id": point_id, "kind": "choice",
            "stem": f"下面各数中，{word}的是（ ）。", "options": options,
            "answer": correct,
            "verify": {"kind": "choice", "options": options, "correct": idx, "rule": rule}}


def q_decimal_count(point_id, rng, p):
    """小数的意义：一个小数里面有几个 0.1 / 0.01 / 0.001。"""
    value = sample(rng, p["values"])
    unit = p["unit"]
    total = to_thousandths(value)
    per = to_thousandths(unit)
    if total % per != 0:
        raise ValueError(f"小数计数不能整除：{value} / {unit}")
    return {"point_id": point_id, "kind": "decimal_count",
            "stem": f"{value} 里面有（ ）个 {unit}。", "answer": total // per,
            "verify": {"kind": "decimal_count", "value": value, "unit": unit}}


def q_decimal_unit(point_id, rng, p):
    """小数的计数单位：看小数部分有几位。"""
    value = sample(rng, p["values"])
    d = len(value.split(".")[1])
    unit = "0." + "0" * (d - 1) + "1"
    return {"point_id": point_id, "kind": "decimal_unit",
            "stem": f"{value} 的计数单位是（ ）。", "answer": unit,
            "verify": {"kind": "decimal_unit", "value": value}}


def q_decimal_tail(point_id, rng, p):
    """小数的性质：在小数末尾添上 0 或去掉 0。"""
    value = sample(rng, p["values"])
    mode, n = p["mode"], p["n"]
    ip, fp = value.split(".")
    if mode == "add":
        ans = ip + "." + fp + "0" * n
        word = "一个" if n == 1 else "两个"
        stem = f"在 {value} 的末尾添上{word} 0，得到的小数是（ ）。"
    else:
        if not fp.endswith("0" * n):
            raise ValueError(f"小数末尾没有 {n} 个 0：{value}")
        fp2 = fp[:-n]
        ans = ip if fp2 == "" else ip + "." + fp2
        word = "一个" if n == 1 else "两个"
        stem = f"把 {value} 末尾的 {word} 0 去掉，得到的小数是（ ）。"
    return {"point_id": point_id, "kind": "decimal_tail",
            "stem": stem, "answer": ans,
            "verify": {"kind": "decimal_tail", "value": value, "mode": mode, "n": n}}


def q_decimal_shift(point_id, rng, p):
    """小数点位置移动：向右移扩大，向左移缩小。"""
    value = sample(rng, p["values"])
    move, direction = p["move"], p["dir"]
    t = to_thousandths(value)
    if direction == "right":
        t = t * 10 ** move
    else:
        if t % 10 ** move != 0:
            raise ValueError(f"小数点左移不能整除：{value} 左移 {move} 位")
        t = t // 10 ** move
    dir_word = "右" if direction == "right" else "左"
    move_word = "一" if move == 1 else "两"
    return {"point_id": point_id, "kind": "decimal_shift",
            "stem": f"把 {value} 的小数点向{dir_word}移动{move_word}位，得到（ ）。",
            "answer": fmt_thousandths(t),
            "verify": {"kind": "decimal_shift", "value": value,
                       "move": move, "dir": direction}}


# ---------------------------------------------------------------------------
# 单位换算与统计
# ---------------------------------------------------------------------------

def q_unit_convert(point_id, rng, p):
    """通用单位换算：整数值，按进率换算（结果须为整数）。"""
    rates = p["rates"]
    from_u, to_u = p["from"], p["to"]
    for _ in range(200):
        value = sample(rng, p["value"])
        total = value * rates[from_u]
        if total % rates[to_u] == 0:
            break
    else:
        raise ValueError(f"单位换算 200 次重采样后结果仍不是整数：{from_u} -> {to_u}")
    ans = total // rates[to_u]
    return {"point_id": point_id, "kind": "unit_convert",
            "stem": f"{value} {from_u} = （ ）{to_u}。", "answer": ans,
            "verify": {"kind": "unit_convert", "value": value, "from": from_u,
                       "to": to_u, "rates": rates}}


def q_unit_convert_dec(point_id, rng, p):
    """带小数的单位换算：名数改写，如 3.5 米 = 350 厘米。"""
    rates = p["rates"]
    from_u, to_u = p["from"], p["to"]
    value = sample(rng, p["values"])
    total = to_thousandths(value) * rates[from_u]
    if total % rates[to_u] != 0:
        raise ValueError(f"小数单位换算结果不是千分之一的整数倍：{value} {from_u} -> {to_u}")
    ans = fmt_thousandths(total // rates[to_u])
    return {"point_id": point_id, "kind": "unit_convert_dec",
            "stem": f"{value} {from_u} = （ ）{to_u}。", "answer": ans,
            "verify": {"kind": "unit_convert_dec", "value": value, "from": from_u,
                       "to": to_u, "rates": rates}}


def q_area_hectare(point_id, rng, p):
    """长方形菜地的面积（公顷）：长×宽是整公顷数。"""
    for _ in range(500):
        length = sample(rng, p["length"])
        width = sample(rng, p["width"])
        area = length * width
        if area % 10000 == 0:
            return {"point_id": point_id, "kind": "area_hectare",
                    "stem": f"一块长方形菜地长 {length} 米，宽 {width} 米，它的面积是（ ）公顷。",
                    "answer": area // 10000,
                    "verify": {"kind": "area_hectare", "length": length, "width": width}}
    raise ValueError(f"无法采样整公顷面积：{p}")


def q_average(point_id, rng, p):
    """求平均数：总数 ÷ 份数，保证整除。"""
    n = p["n"]
    for _ in range(500):
        avg = sample(rng, p["avg"])
        vals = []
        ok = True
        for _ in range(n - 1):
            vals.append(sample(rng, p["range"]))
        last = n * avg - sum(vals)
        if last < p["range"][0] or last > p["range"][1]:
            continue
        vals.append(last)
        stem = p["stem_tpl"].format(vals="、".join(str(v) for v in vals))
        return {"point_id": point_id, "kind": "average",
                "stem": stem, "answer": avg,
                "verify": {"kind": "average", "values": vals}}
    raise ValueError(f"无法采样平均数：{p}")


def q_table(point_id, rng, p):
    """统计表读数：题干自带表格文字，答案为表中某一格的数。"""
    return {"point_id": point_id, "kind": "table",
            "stem": p["stem"], "answer": p["cells"][p["ask"]],
            "verify": {"kind": "table", "cells": p["cells"], "ask": p["ask"]}}


def q_table_extreme(point_id, rng, p):
    """统计表读数：数量最多或最少的项目是哪个。"""
    cells, mode = p["cells"], p["mode"]
    vals = list(cells.values())
    if (mode == "max" and vals.count(max(vals)) != 1) or \
       (mode == "min" and vals.count(min(vals)) != 1):
        raise ValueError(f"统计表最值不唯一：{cells}")
    ans = max(cells, key=cells.get) if mode == "max" else min(cells, key=cells.get)
    word = "最多" if mode == "max" else "最少"
    return {"point_id": point_id, "kind": "table_extreme",
            "stem": p["stem"] + f"数量{word}的是（ ）。", "answer": ans,
            "verify": {"kind": "table_extreme", "cells": cells, "mode": mode}}


def q_table_diff(point_id, rng, p):
    """统计表读数：两个项目相差多少。"""
    cells, a, b = p["cells"], p["a"], p["b"]
    return {"point_id": point_id, "kind": "table_diff",
            "stem": p["stem"], "answer": cells[a] - cells[b],
            "verify": {"kind": "table_diff", "cells": cells, "a": a, "b": b}}

# ---------------------------------------------------------------------------
# 观察物体、鸡兔同笼、优化
# ---------------------------------------------------------------------------

def describe_cubes(cubes):
    """把小正方体堆叠结构写成文字：按层（z）分组，每层按排（y）写位置（x 从左数）。
    x 为左右（0 起），y 为前后（0 前排、1 后排），z 为高度（0 底层）。"""
    by_layer = {}
    for x, y, z in cubes:
        by_layer.setdefault(z, []).append((x, y))
    lines = ["用小正方体搭一个物体："]
    for z in sorted(by_layer):
        layer = sorted(by_layer[z], key=lambda t: (t[1], t[0]))
        rows = {}
        for x, y in layer:
            rows.setdefault(y, []).append(x + 1)
        parts = []
        for y in sorted(rows):
            row_name = "前面一排" if y == 0 else "后面一排"
            poss = rows[y]
            if len(poss) == 1:
                pos_txt = f"第 {poss[0]} 个位置"
            else:
                pos_txt = "第 " + "、".join(str(v) for v in poss) + " 个位置"
            if z == 0:
                parts.append(f"{row_name}的{pos_txt}各有 1 个小正方体")
            elif len(poss) == 1:
                parts.append(f"在第 {z} 层{row_name}{pos_txt}的上面有 1 个小正方体")
            else:
                parts.append(f"在第 {z} 层{row_name}{pos_txt}的上面各有 1 个小正方体")
        lines.append(f"第 {z + 1} 层：" + "；".join(parts) + "。")
    return "".join(lines)


def _sample_cubes(rng):
    """采样一个小正方体堆叠结构：2～4 根立柱，每根 1～3 层，共 3～7 个。
    每根立柱上下对齐（上层一定有下层支撑）。"""
    positions = [(x, y) for x in range(3) for y in range(2)]
    for _ in range(200):
        cols = rng.sample(positions, rng.randint(2, 4))
        heights = [rng.randint(1, 3) for _ in cols]
        total = sum(heights)
        if total < 3 or total > 7:
            continue
        if max(heights) < 2:
            continue
        cubes = []
        for (x, y), h in zip(cols, heights):
            for z in range(h):
                cubes.append([x, y, z])
        return cubes
    raise ValueError("无法采样小正方体堆叠结构")


def q_observe(point_id, rng, p):
    """从不同方向观察小正方体搭成的物体：能看到几个小正方形。
    前面看按（左右，高度）去重，左面看按（前后，高度）去重，上面看按（左右，前后）去重。"""
    view = sample(rng, p["view"])
    cubes = _sample_cubes(rng)
    if view == "前面":
        ans = len({(c[0], c[2]) for c in cubes})
    elif view == "左面":
        ans = len({(c[1], c[2]) for c in cubes})
    else:
        ans = len({(c[0], c[1]) for c in cubes})
    stem = describe_cubes(cubes) + f"从{view}看，能看到（ ）个小正方形。"
    return {"point_id": point_id, "kind": "observe",
            "stem": stem, "answer": ans,
            "verify": {"kind": "observe", "cubes": cubes, "view": view}}


def q_observe_min(point_id, rng, p):
    """根据从不同方向看到的个数，判断至少由几个小正方体搭成。
    最少个数 = 前面看到的个数与上面看到的个数的较大值（堆叠可以共用）。"""
    front = sample(rng, p["front"])
    top = sample(rng, p["top"])
    return {"point_id": point_id, "kind": "observe_min",
            "stem": f"从前面看能看到 {front} 个小正方形，从上面看能看到 {top} 个小正方形，"
                    f"这个物体至少由（ ）个小正方体搭成。",
            "answer": max(front, top),
            "verify": {"kind": "observe_min", "front": front, "top": top}}


def q_chick_rabbit(point_id, rng, p):
    """鸡兔同笼：头数与脚数求鸡、兔只数；或停车场小汽车（4 轮）与摩托车（2 轮）求辆数。
    两条腿的个数 = (4×头数 - 脚数) ÷ 2，四条腿的个数 = (脚数 - 2×头数) ÷ 2。"""
    scene = p.get("scene", "coop")
    ask = p["ask"]
    prefix = p.get("prefix", "")
    for _ in range(500):
        h = sample(rng, p["heads"])
        four = sample(rng, (1, h - 1))
        legs = 2 * h + 2 * four
        two = h - four
        if scene == "coop":
            if ask == "鸡":
                ans, animal = two, "鸡"
            else:
                ans, animal = four, "兔"
            stem = f"{prefix}鸡兔同笼，共有 {h} 个头，{legs} 只脚，{animal}有（ ）只。"
        else:
            if ask == "汽车":
                ans, animal = four, "小汽车"
            else:
                ans, animal = two, "摩托车"
            stem = (f"{prefix}停车场里小汽车和摩托车一共有 {h} 辆，轮子一共有 {legs} 个，"
                    f"{animal}有（ ）辆。")
        return {"point_id": point_id, "kind": "chick_rabbit",
                "stem": stem, "answer": ans,
                "verify": {"kind": "chick_rabbit", "heads": h, "legs": legs, "ask": ask}}
    raise ValueError(f"无法采样鸡兔同笼：{p}")


def q_pancake(point_id, rng, p):
    """烙饼问题：每次最多烙 2 张，n 张饼每面 m 分钟，最少需要 n×m 分钟（n≥2）。"""
    n = sample(rng, p["n"])
    m = sample(rng, p["m"])
    ans = n * m if n >= 2 else 2 * m
    return {"point_id": point_id, "kind": "pancake",
            "stem": f"烙饼时，每面要烙 {m} 分钟，烙 {n} 张饼最少需要（ ）分钟。",
            "answer": ans,
            "verify": {"kind": "pancake", "n": n, "m": m}}


def q_ceil_div(point_id, rng, p):
    """租船问题（进一法）：人数除以每条船限乘人数，不够一条船也要再租一条。"""
    total = sample(rng, p["total"])
    per = sample(rng, p["per"])
    ans = (total + per - 1) // per
    return {"point_id": point_id, "kind": "ceil_div",
            "stem": f"每条船限乘 {per} 人，{total} 人去划船，至少要租（ ）条船。",
            "answer": ans,
            "verify": {"kind": "ceil_div", "total": total, "per": per}}


def q_word4(point_id, rng, p):
    """应用题（4 年级）：题干是文字叙述，验算依据是背后的算式。
    支持 mul_big / div_big / dec_add / dec_sub / tri_perim 五种模板族。"""
    templates, op = WORD_BANK[p["tpl"]]
    if op == "*":
        for _ in range(500):
            a = sample(rng, p["a"])
            b = sample(rng, p["b"])
            v = a * b
            if "max_result" in p and v > p["max_result"]:
                continue
            if "min_result" in p and v < p["min_result"]:
                continue
            if "constraint" in p and not _check_arith_constraints(a, b, "*", p):
                continue
            stem = rng.choice(templates).format(a=a, b=b)
            return {"point_id": point_id, "kind": "arith",
                    "stem": stem, "answer": v,
                    "verify": {"kind": "arith", "expr": f"{a}*{b}"}}
        raise ValueError(f"无法采样乘法应用题：{p}")
    if op == "/":
        for _ in range(500):
            d = sample(rng, p["b"])
            qv = sample(rng, p["quotient"])
            a = d * qv
            if "max_dividend" in p and a > p["max_dividend"]:
                continue
            stem = rng.choice(templates).format(a=a, b=d)
            return {"point_id": point_id, "kind": "div",
                    "stem": stem, "answer": qv,
                    "verify": {"kind": "div", "dividend": a, "divisor": d}}
        raise ValueError(f"无法采样除法应用题：{p}")
    if op == "tri_perim":
        a = sample(rng, p["a"])
        stem = rng.choice(templates).format(a=a)
        return {"point_id": point_id, "kind": "arith",
                "stem": stem, "answer": a * 3,
                "verify": {"kind": "arith", "expr": f"{a}*3"}}
    if op in ("dec_add", "dec_sub"):
        for _ in range(500):
            a = sample(rng, p["a"])
            b = sample(rng, p["b"])
            if op == "dec_sub" and a <= b:
                continue
            total = a + b if op == "dec_add" else a - b
            if "max_result" in p and total > p["max_result"]:
                continue
            a_s, b_s = fmt_places(a, 2), fmt_places(b, 2)
            ans = fmt_thousandths(total * 10)
            stem = rng.choice(templates).format(a=a_s, b=b_s)
            return {"point_id": point_id, "kind": "decimal_arith",
                    "stem": stem, "answer": ans,
                    "verify": {"kind": "decimal_arith", "a": a_s, "b": b_s,
                               "op": "+" if op == "dec_add" else "-"}}
        raise ValueError(f"无法采样小数应用题：{p}")
    raise ValueError(f"未知应用题模板族：{p['tpl']}")


def _eval_expr_gen(expr: str) -> int:
    """生成器内部的算式安全求值（与验算脚本同规则）：只允许整数、+ - * /、括号；
    除法要求整除。"""
    import ast as _ast

    tree = _ast.parse(expr, mode="eval")

    def ev(node):
        if isinstance(node, _ast.Expression):
            return ev(node.body)
        if isinstance(node, _ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
            return node.value
        if isinstance(node, _ast.BinOp):
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, _ast.Add):
                return left + right
            if isinstance(node.op, _ast.Sub):
                return left - right
            if isinstance(node.op, _ast.Mult):
                return left * right
            if isinstance(node.op, _ast.Div):
                if right == 0 or left % right != 0:
                    raise ValueError(f"除法不能整除：{left} / {right}")
                return left // right
        if isinstance(node, _ast.UnaryOp) and isinstance(node.op, _ast.USub):
            return -ev(node.operand)
        raise ValueError(f"算式含不支持的节点：{_ast.dump(node)}")

    return ev(tree)


def q_fixed_arith(point_id, rng, p):
    """固定情境算式：题干模板自带情境文字，答案由算式求出。
    params：stem_tpl（含 {a}、{b} 占位）、a、b、op；或直接给 expr。"""
    if "expr" in p:
        expr = p["expr"]
        stem = p["stem"]
        ans = _eval_expr_gen(expr)
        return {"point_id": point_id, "kind": "arith",
                "stem": stem, "answer": ans,
                "verify": {"kind": "arith", "expr": expr}}
    a = sample(rng, p["a"])
    b = sample(rng, p["b"])
    op = p["op"]
    if op == "+":
        ans = a + b
    elif op == "-":
        if a < b:
            raise ValueError(f"固定算式减法被减数小于减数：{a} - {b}")
        ans = a - b
    elif op == "*":
        ans = a * b
    else:
        raise ValueError(f"固定算式不支持的运算：{op}")
    return {"point_id": point_id, "kind": "arith",
            "stem": p["stem_tpl"].format(a=a, b=b), "answer": ans,
            "verify": {"kind": "arith", "expr": f"{a}{op}{b}"}}


def q_tea_chain(point_id, rng, p):
    """沏茶问题：按顺序做的步骤时间相加，同时做的步骤不另计时间。"""
    steps = p["steps"]
    desc = p["desc"]
    expr = "+".join(str(s) for s in steps)
    return {"point_id": point_id, "kind": "arith",
            "stem": f"沏茶时，{desc}；洗茶杯、找茶叶可以在烧水时同时做。沏茶最少需要（ ）分钟。",
            "answer": sum(steps),
            "verify": {"kind": "arith", "expr": expr}}

# ---------------------------------------------------------------------------
# 知识点目录（原创编写）
# 字段：id / name / grade / volume / unit / description / prerequisites
# 编号按学习顺序排列；先修边只指向编号更小的知识点（保证无环）。
# ---------------------------------------------------------------------------

POINTS_SHANG = [
    # ---- 大数的认识 ----
    {"id": "own_g4_001", "name": "认识数位顺序表与计数单位", "grade": 4, "volume": "上", "unit": "大数的认识",
     "description": "认识数位顺序表：从右边起是个位、十位、百位、千位、万位、十万位、百万位、千万位、亿位；每相邻两个计数单位之间的进率是 10。",
     "prerequisites": []},
    {"id": "own_g4_002", "name": "亿以内数的读法", "grade": 4, "volume": "上", "unit": "大数的认识",
     "description": "会读亿以内的数：从最高位读起，每一级末尾的 0 不读，中间连续的 0 只读一个零。",
     "prerequisites": ["own_g4_001"]},
    {"id": "own_g4_003", "name": "亿以内数的写法", "grade": 4, "volume": "上", "unit": "大数的认识",
     "description": "会写亿以内的数：从最高位写起，哪一位上一个单位也没有，就在那一位上写 0。",
     "prerequisites": ["own_g4_002"]},
    {"id": "own_g4_004", "name": "亿以内数的大小比较", "grade": 4, "volume": "上", "unit": "大数的认识",
     "description": "比较亿以内数的大小：位数多的数大，位数相同时从最高位比起，最高位大的数就大。",
     "prerequisites": ["own_g4_002"]},
    {"id": "own_g4_005", "name": "改写成用“万”作单位的数", "grade": 4, "volume": "上", "unit": "大数的认识",
     "description": "会把整万的数改写成用“万”作单位的数：去掉末尾的 4 个 0，再写上一个“万”字。",
     "prerequisites": ["own_g4_002"]},
    {"id": "own_g4_006", "name": "求亿以内数的近似数（四舍五入）", "grade": 4, "volume": "上", "unit": "大数的认识",
     "description": "会用四舍五入法求近似数：省略万位后面的尾数，看千位上的数，小于 5 舍去，大于或等于 5 就向前一位进 1。",
     "prerequisites": ["own_g4_004", "own_g4_005"]},
    {"id": "own_g4_007", "name": "亿以上数的认识与读写", "grade": 4, "volume": "上", "unit": "大数的认识",
     "description": "认识亿以上的数：亿级包括亿位、十亿位、百亿位、千亿位；亿以上数的读法、写法与亿以内数相同。",
     "prerequisites": ["own_g4_002", "own_g4_003"]},
    # ---- 公顷和平方千米 ----
    {"id": "own_g4_008", "name": "认识公顷", "grade": 4, "volume": "上", "unit": "公顷和平方千米",
     "description": "认识公顷：边长是 100 米的正方形，面积是 1 公顷；1 公顷等于 10000 平方米。",
     "prerequisites": []},
    {"id": "own_g4_009", "name": "认识平方千米", "grade": 4, "volume": "上", "unit": "公顷和平方千米",
     "description": "认识平方千米：边长是 1 千米的正方形，面积是 1 平方千米；1 平方千米等于 100 公顷。",
     "prerequisites": ["own_g4_008"]},
    {"id": "own_g4_010", "name": "公顷、平方千米与平方米的换算", "grade": 4, "volume": "上", "unit": "公顷和平方千米",
     "description": "会在平方米、公顷、平方千米之间换算：1 公顷等于 10000 平方米，1 平方千米等于 100 公顷、1000000 平方米。",
     "prerequisites": ["own_g4_008", "own_g4_009"]},
    # ---- 角的度量 ----
    {"id": "own_g4_011", "name": "认识线段、直线、射线", "grade": 4, "volume": "上", "unit": "角的度量",
     "description": "认识线段、直线、射线：线段有两个端点，可以量长度；直线没有端点，向两端无限延长；射线有一个端点，向一端无限延长。",
     "prerequisites": []},
    {"id": "own_g4_012", "name": "认识角与角的度量单位", "grade": 4, "volume": "上", "unit": "角的度量",
     "description": "认识角：从一点引出两条射线所组成的图形叫角；角的度量单位是度，用符号“°”表示；角的大小与两条边张开的大小有关，与边的长短无关。",
     "prerequisites": ["own_g4_011"]},
    {"id": "own_g4_013", "name": "量角器的使用与角的度数", "grade": 4, "volume": "上", "unit": "角的度量",
     "description": "会用量角器量角：角的顶点与量角器的中心点重合，一条边与 0 刻度线重合，另一条边所指的刻度就是角的度数。",
     "prerequisites": ["own_g4_012"]},
    {"id": "own_g4_014", "name": "角的分类", "grade": 4, "volume": "上", "unit": "角的度量",
     "description": "角的分类：小于 90° 的角是锐角，等于 90° 的角是直角，大于 90° 小于 180° 的角是钝角，等于 180° 的角是平角，等于 360° 的角是周角。",
     "prerequisites": ["own_g4_013"]},
    {"id": "own_g4_015", "name": "画角", "grade": 4, "volume": "上", "unit": "角的度量",
     "description": "会用量角器画角：先画一条射线，量角器的中心点与射线的端点重合，0 刻度线与射线重合，在要画的度数刻度线处点一个点，再画一条射线。",
     "prerequisites": ["own_g4_013", "own_g4_014"]},
    # ---- 三位数乘两位数 ----
    {"id": "own_g4_016", "name": "三位数乘两位数的口算", "grade": 4, "volume": "上", "unit": "三位数乘两位数",
     "description": "口算三位数乘两位数：先按整百数乘整十数的方法算，再在得数后面添上相应个数的 0。",
     "prerequisites": []},
    {"id": "own_g4_017", "name": "三位数乘两位数（不进位）", "grade": 4, "volume": "上", "unit": "三位数乘两位数",
     "description": "笔算三位数乘两位数（不进位）：先用第二个因数的个位去乘，再用十位去乘，最后把两次的得数加起来。",
     "prerequisites": ["own_g4_016"]},
    {"id": "own_g4_018", "name": "三位数乘两位数（进位）", "grade": 4, "volume": "上", "unit": "三位数乘两位数",
     "description": "笔算三位数乘两位数（进位）：每一步乘得的数满十要向前一位进，进上来的数不要忘记加。",
     "prerequisites": ["own_g4_017"]},
    {"id": "own_g4_019", "name": "因数中间或末尾有 0 的乘法", "grade": 4, "volume": "上", "unit": "三位数乘两位数",
     "description": "因数中间有 0 时，0 也要参与乘法计算；因数末尾有 0 时，先算 0 前面的数，再在得数后面添 0。",
     "prerequisites": ["own_g4_018"]},
    {"id": "own_g4_020", "name": "积的变化规律", "grade": 4, "volume": "上", "unit": "三位数乘两位数",
     "description": "积的变化规律：一个因数不变，另一个因数乘几或除以几，积也乘几或除以几；两个因数都乘几，积乘几乘几。",
     "prerequisites": ["own_g4_018", "own_g4_019"]},
    # ---- 平行四边形和梯形 ----
    {"id": "own_g4_021", "name": "认识平行与垂直", "grade": 4, "volume": "上", "unit": "平行四边形和梯形",
     "description": "认识平行与垂直：在同一平面内，不相交的两条直线互相平行；两条直线相交成直角时，这两条直线互相垂直；平行线之间的距离处处相等。",
     "prerequisites": []},
    {"id": "own_g4_022", "name": "画垂线与点到直线的距离", "grade": 4, "volume": "上", "unit": "平行四边形和梯形",
     "description": "会画垂线：过一点画已知直线的垂线，只能画一条；从直线外一点到这条直线所画的线段中，垂直线段最短，它的长度就是点到直线的距离。",
     "prerequisites": ["own_g4_021"]},
    {"id": "own_g4_023", "name": "认识平行四边形", "grade": 4, "volume": "上", "unit": "平行四边形和梯形",
     "description": "认识平行四边形：两组对边分别平行的四边形是平行四边形；对边平行且相等，对角相等；平行四边形具有不稳定性，容易变形。",
     "prerequisites": ["own_g4_021"]},
    {"id": "own_g4_024", "name": "认识梯形", "grade": 4, "volume": "上", "unit": "平行四边形和梯形",
     "description": "认识梯形：只有一组对边平行的四边形叫梯形；互相平行的一组对边分别叫上底和下底，不平行的一组对边叫腰。",
     "prerequisites": ["own_g4_021", "own_g4_023"]},
    {"id": "own_g4_025", "name": "平行四边形、梯形与长方形、正方形的关系", "grade": 4, "volume": "上", "unit": "平行四边形和梯形",
     "description": "四边形的关系：长方形是特殊的平行四边形，正方形是特殊的长方形；平行四边形、长方形、正方形、梯形都是四边形。",
     "prerequisites": ["own_g4_023", "own_g4_024"]},
    # ---- 除数是两位数的除法 ----
    {"id": "own_g4_026", "name": "口算除法", "grade": 4, "volume": "上", "unit": "除数是两位数的除法",
     "description": "口算除法：整十数除整十数、几百几十数除整十数，先按表内除法算，再在商的后面添上相应个数的 0。",
     "prerequisites": []},
    {"id": "own_g4_027", "name": "除数是整十数的笔算除法", "grade": 4, "volume": "上", "unit": "除数是两位数的除法",
     "description": "笔算除数是整十数的除法：从被除数的高位除起，除到哪一位商就写在哪一位上面，余数要比除数小。",
     "prerequisites": ["own_g4_026"]},
    {"id": "own_g4_028", "name": "试商（四舍五入法）", "grade": 4, "volume": "上", "unit": "除数是两位数的除法",
     "description": "试商：把除数看成与它接近的整十数来试商；用“四舍”法试商时初商容易偏大，用“五入”法试商时初商容易偏小，要调商。",
     "prerequisites": ["own_g4_027"]},
    {"id": "own_g4_029", "name": "商是一位数的除法", "grade": 4, "volume": "上", "unit": "除数是两位数的除法",
     "description": "笔算商是一位数的除法：被除数的前两位不够除时，要看前三位；除到哪一位不够商 1，就在那一位商 0 占位。",
     "prerequisites": ["own_g4_028"]},
    {"id": "own_g4_030", "name": "商是两位数的除法", "grade": 4, "volume": "上", "unit": "除数是两位数的除法",
     "description": "笔算商是两位数的除法：被除数的前两位够除，商就是两位数；先算十位上的商，再算个位上的商。",
     "prerequisites": ["own_g4_029"]},
    {"id": "own_g4_031", "name": "商的变化规律", "grade": 4, "volume": "上", "unit": "除数是两位数的除法",
     "description": "商的变化规律：被除数不变，除数乘几或除以几，商反而除以几或乘几；除数不变，被除数乘几或除以几，商也乘几或除以几；被除数和除数同时乘或除以相同的数，商不变。",
     "prerequisites": ["own_g4_029", "own_g4_030"]},
    # ---- 条形统计图 ----
    {"id": "own_g4_032", "name": "认识条形统计图", "grade": 4, "volume": "上", "unit": "条形统计图",
     "description": "认识条形统计图：用直条的长短表示数量的多少，直条越长表示的数量越多；横轴表示项目，纵轴表示数量。",
     "prerequisites": []},
    {"id": "own_g4_033", "name": "1 格表示多个单位的条形统计图", "grade": 4, "volume": "上", "unit": "条形统计图",
     "description": "1 格表示多个单位的条形统计图：数据比较大时，纵轴 1 格可以表示 5 个、10 个或更多单位；读图时要先看 1 格表示多少。",
     "prerequisites": ["own_g4_032"]},
    {"id": "own_g4_034", "name": "从条形统计图中获取信息", "grade": 4, "volume": "上", "unit": "条形统计图",
     "description": "会从条形统计图中找出数量最多、最少的项目，比较两个项目相差多少，并根据数据提出问题、解决问题。",
     "prerequisites": ["own_g4_032", "own_g4_033"]},
    # ---- 数学广角——优化 ----
    {"id": "own_g4_035", "name": "沏茶问题（合理安排时间）", "grade": 4, "volume": "上", "unit": "数学广角——优化",
     "description": "沏茶问题：合理安排时间，同时做的事情可以节省时间；洗茶杯、找茶叶可以在烧水时同时做，沏茶最少需要 11 分钟。",
     "prerequisites": []},
    {"id": "own_g4_036", "name": "烙饼问题", "grade": 4, "volume": "上", "unit": "数学广角——优化",
     "description": "烙饼问题：每次最多烙 2 张饼，烙 n 张饼（n 大于或等于 2）最少需要 n 乘每面时间的分钟数；烙 3 张饼最少需要 3 次。",
     "prerequisites": ["own_g4_035"]},
    {"id": "own_g4_037", "name": "田忌赛马（对策问题）", "grade": 4, "volume": "上", "unit": "数学广角——优化",
     "description": "田忌赛马：做事情要讲究策略；田忌用下等马对齐威王的上等马，用上等马对中等马，用中等马对下等马，三局两胜赢了比赛。",
     "prerequisites": ["own_g4_036"]},
]

POINTS_XIA = [
    # ---- 四则运算 ----
    {"id": "own_g4_038", "name": "加、减法的意义和各部分间的关系", "grade": 4, "volume": "下", "unit": "四则运算",
     "description": "加、减法的意义和各部分间的关系：减法是加法的逆运算；一个加数等于和减另一个加数；被减数等于减数加差，减数等于被减数减差。",
     "prerequisites": []},
    {"id": "own_g4_039", "name": "乘、除法的意义和各部分间的关系", "grade": 4, "volume": "下", "unit": "四则运算",
     "description": "乘、除法的意义和各部分间的关系：除法是乘法的逆运算；一个因数等于积除以另一个因数；被除数等于商乘除数加余数。",
     "prerequisites": ["own_g4_038"]},
    {"id": "own_g4_040", "name": "没有括号的混合运算顺序", "grade": 4, "volume": "下", "unit": "四则运算",
     "description": "没有括号的混合运算顺序：只有加减法或只有乘除法时，从左往右算；既有加减法又有乘除法时，先算乘除法，再算加减法。",
     "prerequisites": ["own_g4_038", "own_g4_039"]},
    {"id": "own_g4_041", "name": "有括号的混合运算顺序", "grade": 4, "volume": "下", "unit": "四则运算",
     "description": "有括号的混合运算顺序：算式里有括号的，要先算括号里面的，再算括号外面的。",
     "prerequisites": ["own_g4_040"]},
    {"id": "own_g4_042", "name": "0 的运算", "grade": 4, "volume": "下", "unit": "四则运算",
     "description": "0 的运算：一个数加上 0 还得原数，一个数减去 0 还得原数，0 乘任何数都得 0，0 除以一个非零的数还得 0；0 不能作除数。",
     "prerequisites": ["own_g4_040", "own_g4_041"]},
    {"id": "own_g4_043", "name": "四则运算的应用（租船问题）", "grade": 4, "volume": "下", "unit": "四则运算",
     "description": "用四则运算解决租船问题：人数除以每条船限乘的人数，有余数时要再租一条船（进一法）；还要比较不同租船方案哪个更省钱。",
     "prerequisites": ["own_g4_040", "own_g4_041"]},
    # ---- 观察物体（二） ----
    {"id": "own_g4_044", "name": "从不同方向观察物体", "grade": 4, "volume": "下", "unit": "观察物体（二）",
     "description": "从不同方向观察物体：从前面、左面、上面看同一个物体，看到的图形可能不同；从任何方向看正方体，看到的图形都是正方形；从任何方向看球，看到的图形都是圆形。",
     "prerequisites": []},
    {"id": "own_g4_045", "name": "观察小正方体搭成的物体", "grade": 4, "volume": "下", "unit": "观察物体（二）",
     "description": "观察小正方体搭成的物体：从前面看，能看到几列、几层；从左面看，能看到几排、几层；从上面看，能看到几列、几排。",
     "prerequisites": ["own_g4_044"]},
    {"id": "own_g4_046", "name": "根据从不同方向看到的图形摆物体", "grade": 4, "volume": "下", "unit": "观察物体（二）",
     "description": "根据从不同方向看到的图形摆物体：从前面和上面看到的个数合起来看，最少需要的小正方体个数等于两个方向看到个数的较大值。",
     "prerequisites": ["own_g4_045"]},
    # ---- 运算定律 ----
    {"id": "own_g4_047", "name": "加法交换律", "grade": 4, "volume": "下", "unit": "运算定律",
     "description": "加法交换律：两个数相加，交换加数的位置，和不变；用字母表示是 a + b = b + a。",
     "prerequisites": ["own_g4_038"]},
    {"id": "own_g4_048", "name": "加法结合律", "grade": 4, "volume": "下", "unit": "运算定律",
     "description": "加法结合律：三个数相加，先把前两个数相加，或者先把后两个数相加，和不变；用字母表示是 (a + b) + c = a + (b + c)。",
     "prerequisites": ["own_g4_047"]},
    {"id": "own_g4_049", "name": "乘法交换律", "grade": 4, "volume": "下", "unit": "运算定律",
     "description": "乘法交换律：两个数相乘，交换因数的位置，积不变；用字母表示是 a × b = b × a。",
     "prerequisites": ["own_g4_047"]},
    {"id": "own_g4_050", "name": "乘法结合律", "grade": 4, "volume": "下", "unit": "运算定律",
     "description": "乘法结合律：三个数相乘，先把前两个数相乘，或者先把后两个数相乘，积不变；用字母表示是 (a × b) × c = a × (b × c)。",
     "prerequisites": ["own_g4_049"]},
    {"id": "own_g4_051", "name": "乘法分配律", "grade": 4, "volume": "下", "unit": "运算定律",
     "description": "乘法分配律：两个数的和与一个数相乘，可以先把它们分别与这个数相乘，再相加；用字母表示是 (a + b) × c = a × c + b × c。",
     "prerequisites": ["own_g4_049", "own_g4_050"]},
    {"id": "own_g4_052", "name": "运算定律的应用（简便计算）", "grade": 4, "volume": "下", "unit": "运算定律",
     "description": "用运算定律简便计算：凑成整十、整百的数先算，如 25 × 4 = 100、125 × 8 = 1000；两个加数凑成整百先算。",
     "prerequisites": ["own_g4_048", "own_g4_051"]},
    # ---- 小数的意义和性质 ----
    {"id": "own_g4_053", "name": "小数的意义", "grade": 4, "volume": "下", "unit": "小数的意义和性质",
     "description": "小数的意义：分母是 10、100、1000 的分数，可以用小数表示；十分之几是一位小数，百分之几是两位小数，千分之几是三位小数；小数的计数单位是 0.1、0.01、0.001。",
     "prerequisites": []},
    {"id": "own_g4_054", "name": "小数的读法与写法", "grade": 4, "volume": "下", "unit": "小数的意义和性质",
     "description": "小数的读法与写法：读小数时，整数部分按整数的读法读，小数点读作“点”，小数部分按数字依次读出；写小数时，整数部分按整数的写法写，小数部分依次写出每个数字。",
     "prerequisites": ["own_g4_053"]},
    {"id": "own_g4_055", "name": "小数的性质", "grade": 4, "volume": "下", "unit": "小数的意义和性质",
     "description": "小数的性质：小数的末尾添上 0 或去掉 0，小数的大小不变。",
     "prerequisites": ["own_g4_054"]},
    {"id": "own_g4_056", "name": "小数的大小比较", "grade": 4, "volume": "下", "unit": "小数的意义和性质",
     "description": "小数的大小比较：先比较整数部分，整数部分大的小数就大；整数部分相同，再比较小数部分，从十分位比起，十分位大的小数就大。",
     "prerequisites": ["own_g4_054", "own_g4_055"]},
    {"id": "own_g4_057", "name": "小数点位置移动引起小数大小的变化", "grade": 4, "volume": "下", "unit": "小数的意义和性质",
     "description": "小数点位置移动引起小数大小的变化：小数点向右移动一位、两位，小数就扩大到原来的 10 倍、100 倍；小数点向左移动一位、两位，小数就缩小到原来的十分之一、百分之一。",
     "prerequisites": ["own_g4_054"]},
    {"id": "own_g4_058", "name": "小数与单位换算（名数改写）", "grade": 4, "volume": "下", "unit": "小数的意义和性质",
     "description": "小数与单位换算：把高级单位的数改写成低级单位的数，要乘进率；把低级单位的数改写成高级单位的数，要除以进率；也可以用移动小数点的方法。",
     "prerequisites": ["own_g4_054", "own_g4_057"]},
    # ---- 三角形 ----
    {"id": "own_g4_059", "name": "认识三角形", "grade": 4, "volume": "下", "unit": "三角形",
     "description": "认识三角形：由三条线段围成的图形叫三角形；三角形有 3 条边、3 个角、3 个顶点；三角形的边可以用字母表示。",
     "prerequisites": []},
    {"id": "own_g4_060", "name": "三角形的特性与三边关系", "grade": 4, "volume": "下", "unit": "三角形",
     "description": "三角形的特性与三边关系：三角形具有稳定性，不容易变形；三角形任意两边之和大于第三边。",
     "prerequisites": ["own_g4_059"]},
    {"id": "own_g4_061", "name": "三角形的分类（按角分）", "grade": 4, "volume": "下", "unit": "三角形",
     "description": "三角形的分类（按角分）：三个角都是锐角的三角形是锐角三角形，有一个直角的三角形是直角三角形，有一个钝角的三角形是钝角三角形。",
     "prerequisites": ["own_g4_059"]},
    {"id": "own_g4_062", "name": "三角形的分类（按边分）", "grade": 4, "volume": "下", "unit": "三角形",
     "description": "三角形的分类（按边分）：两条边相等的三角形是等腰三角形，三条边都相等的三角形是等边三角形；等边三角形的三个角都是 60°。",
     "prerequisites": ["own_g4_059", "own_g4_061"]},
    {"id": "own_g4_063", "name": "三角形的内角和", "grade": 4, "volume": "下", "unit": "三角形",
     "description": "三角形的内角和是 180°；已知三角形的两个角，可以算出第三个角；直角三角形两个锐角的和是 90°。",
     "prerequisites": ["own_g4_061"]},
    {"id": "own_g4_064", "name": "三角形的应用", "grade": 4, "volume": "下", "unit": "三角形",
     "description": "用三角形的知识解决实际问题：求三角形的周长、求未知角、判断三条线段能不能围成三角形、求第三条边的取值范围。",
     "prerequisites": ["own_g4_060", "own_g4_063"]},
    # ---- 小数的加法和减法 ----
    {"id": "own_g4_065", "name": "小数加法", "grade": 4, "volume": "下", "unit": "小数的加法和减法",
     "description": "小数加法：小数点对齐，也就是相同数位对齐，再按整数加法的方法算；得数的小数点要与加数的小数点对齐。",
     "prerequisites": ["own_g4_054"]},
    {"id": "own_g4_066", "name": "小数减法", "grade": 4, "volume": "下", "unit": "小数的加法和减法",
     "description": "小数减法：小数点对齐，也就是相同数位对齐，再按整数减法的方法算；整数减小数时，要先把整数改写成小数。",
     "prerequisites": ["own_g4_065"]},
    {"id": "own_g4_067", "name": "小数加减混合运算", "grade": 4, "volume": "下", "unit": "小数的加法和减法",
     "description": "小数加减混合运算：没有括号的，按从左往右的顺序算；有括号的，先算括号里面的，再算括号外面的。",
     "prerequisites": ["own_g4_065", "own_g4_066"]},
    {"id": "own_g4_068", "name": "小数加减法的应用（简便计算）", "grade": 4, "volume": "下", "unit": "小数的加法和减法",
     "description": "用小数加减法解决购物、测量等实际问题；整数加法的运算定律在小数加法中同样适用，可以凑整简算。",
     "prerequisites": ["own_g4_052", "own_g4_067"]},
    # ---- 图形的运动（二） ----
    {"id": "own_g4_069", "name": "轴对称图形", "grade": 4, "volume": "下", "unit": "图形的运动（二）",
     "description": "轴对称图形：一个图形沿一条直线对折后，两边能完全重合，这个图形就是轴对称图形，这条直线叫对称轴；长方形有 2 条对称轴，正方形有 4 条，等边三角形有 3 条，圆有无数条。",
     "prerequisites": []},
    {"id": "own_g4_070", "name": "补全轴对称图形", "grade": 4, "volume": "下", "unit": "图形的运动（二）",
     "description": "补全轴对称图形：先找到关键点的对称点，再把对称点连起来；对称点到对称轴的距离相等。",
     "prerequisites": ["own_g4_069"]},
    {"id": "own_g4_071", "name": "平移", "grade": 4, "volume": "下", "unit": "图形的运动（二）",
     "description": "平移：图形平移时，形状、大小和方向都不变，只有位置发生了变化；图形上的每一点都向同一个方向移动了相同的距离。",
     "prerequisites": ["own_g4_069"]},
    # ---- 平均数与条形统计图 ----
    {"id": "own_g4_072", "name": "平均数的意义", "grade": 4, "volume": "下", "unit": "平均数与条形统计图",
     "description": "平均数的意义：平均数表示一组数据的平均水平；求平均数的方法是总数除以份数；移多补少可以把几个不相等的数变得同样多。",
     "prerequisites": []},
    {"id": "own_g4_073", "name": "求平均数", "grade": 4, "volume": "下", "unit": "平均数与条形统计图",
     "description": "求平均数：先算出这组数据的总数，再除以数据的个数；平均数在最大数和最小数之间。",
     "prerequisites": ["own_g4_072"]},
    {"id": "own_g4_074", "name": "复式条形统计图", "grade": 4, "volume": "下", "unit": "平均数与条形统计图",
     "description": "复式条形统计图：用不同颜色的直条区分不同的项目，一张图里可以同时比较两组数据；读图时要先看图例。",
     "prerequisites": ["own_g4_032", "own_g4_073"]},
    {"id": "own_g4_075", "name": "从复式条形统计图中获取信息", "grade": 4, "volume": "下", "unit": "平均数与条形统计图",
     "description": "会从复式条形统计图中找出两个项目的数据，比较多少、相差多少，并根据数据提出问题、解决问题。",
     "prerequisites": ["own_g4_074"]},
    # ---- 数学广角——鸡兔同笼 ----
    {"id": "own_g4_076", "name": "列表法解鸡兔同笼", "grade": 4, "volume": "下", "unit": "数学广角——鸡兔同笼",
     "description": "列表法解鸡兔同笼：按顺序列出鸡和兔可能的数量，算出对应的脚数，找到脚数与题目相符的那一种。",
     "prerequisites": []},
    {"id": "own_g4_077", "name": "假设法解鸡兔同笼", "grade": 4, "volume": "下", "unit": "数学广角——鸡兔同笼",
     "description": "假设法解鸡兔同笼：假设笼子里全是鸡，算出的脚数比实际少，少的脚数除以 2 就是兔的只数；假设全是兔，多的脚数除以 2 就是鸡的只数。",
     "prerequisites": ["own_g4_076"]},
    {"id": "own_g4_078", "name": "鸡兔同笼的应用", "grade": 4, "volume": "下", "unit": "数学广角——鸡兔同笼",
     "description": "用鸡兔同笼的方法解决实际问题：小汽车 4 个轮子、摩托车 2 个轮子，和鸡兔同笼是同一类问题；也可以用列表法或假设法解。",
     "prerequisites": ["own_g4_076", "own_g4_077"]},
]

POINTS = POINTS_SHANG + POINTS_XIA
POINTS_BY_ID = {p["id"]: p for p in POINTS}

# ---------------------------------------------------------------------------
# 出题规格：每点 4 道。格式为 (kind, params)，由 BUILDERS 分发。
# ---------------------------------------------------------------------------

AREA_M2 = {"平方米": 1, "公顷": 10000, "平方千米": 1000000}
LENGTH_M = {"米": 100, "分米": 10, "厘米": 1}
MASS_KG = {"吨": 1000000, "千克": 1000, "克": 1}
MONEY_FEN = {"元": 100, "角": 10, "分": 1}

SPECS_SHANG = {
    "own_g4_001": [
        ("choice", {"stem": "从右边起，第 5 位是（ ）位。", "correct": "万", "distractors": ["千", "十万", "百万"], "rule": "从右边起，第 5 位是万位。"}),
        ("choice", {"stem": "10 个一百万是（ ）。", "correct": "一千万", "distractors": ["一百万", "一亿", "十万"], "rule": "10 个一百万是一千万。"}),
        ("choice", {"stem": "千万位的计数单位是（ ）。", "correct": "千万", "distractors": ["百万", "亿", "十万"], "rule": "千万位的计数单位是千万。"}),
        ("choice", {"stem": "100 个一万是（ ）。", "correct": "一百万", "distractors": ["十万", "一千万", "一亿"], "rule": "100 个一万是一百万。"}),
    ],
    "own_g4_002": [
        ("bignum_read", {"num": (10000, 99999)}),
        ("bignum_read", {"num": (100000, 999999)}),
        ("bignum_read", {"num": (1000000, 9999999)}),
        ("bignum_read", {"num": (10000000, 99999999)}),
    ],
    "own_g4_003": [
        ("bignum_write", {"num": (10000, 99999)}),
        ("bignum_write", {"num": (100000, 999999)}),
        ("bignum_write", {"num": (1000000, 9999999)}),
        ("bignum_write", {"num": (10000000, 99999999)}),
    ],
    "own_g4_004": [
        ("compare", {"a": (10000, 99999999), "b": (10000, 99999999)}),
        ("compare", {"a": (100000, 9999999), "b": (100000, 9999999)}),
        ("choice_compare", {"a": (10000, 999999), "b": (10000, 999999)}),
        ("bignum_extreme", {"lo": 10000, "hi": 99999, "mode": "max"}),
    ],
    "own_g4_005": [
        ("rewrite_unit", {"unit": "万", "k": (10, 999)}),
        ("rewrite_unit", {"unit": "万", "k": (1000, 9999)}),
        ("choice", {"stem": "把 300000 改写成用“万”作单位的数是（ ）。", "correct": 30, "distractors": [3, 300, 3000], "rule": "300000 末尾去掉 4 个 0，再写上“万”字，是 30 万。"}),
        ("rewrite_unit", {"unit": "万", "k": (100, 999)}),
    ],
    "own_g4_006": [
        ("approx", {"num": (10000, 99999), "unit": "万"}),
        ("approx", {"num": (100000, 999999), "unit": "万"}),
        ("approx", {"num": (10000, 999999), "unit": "万"}),
        ("choice", {"stem": "29654 省略万位后面的尾数，约是（ ）万。", "correct": 3, "distractors": [2, 29, 30], "rule": "29654 的千位是 9，大于 5，要向前一位进 1，约是 3 万。"}),
    ],
    "own_g4_007": [
        ("bignum_read", {"num": (100000000, 999999999)}),
        ("bignum_read", {"num": (1000000000, 9999999999)}),
        ("bignum_write", {"num": (100000000, 999999999)}),
        ("bignum_write", {"num": (1000000000, 99999999999)}),
    ],
    "own_g4_008": [
        ("choice", {"stem": "1 公顷等于（ ）平方米。", "correct": 10000, "distractors": [100, 1000, 100000], "rule": "1 公顷等于 10000 平方米。"}),
        ("choice", {"stem": "边长是 100 米的正方形，面积是（ ）公顷。", "correct": 1, "distractors": [10, 100, 10000], "rule": "边长 100 米的正方形面积是 10000 平方米，也就是 1 公顷。"}),
        ("choice", {"stem": "计量一块菜地的面积，一般用（ ）作单位。", "correct": "公顷", "distractors": ["平方米", "平方千米", "米"], "rule": "计量菜地、果园等比较大的土地面积，一般用公顷作单位。"}),
        ("unit_convert", {"value": (1, 9), "from": "公顷", "to": "平方米", "rates": AREA_M2}),
    ],
    "own_g4_009": [
        ("choice", {"stem": "1 平方千米等于（ ）公顷。", "correct": 100, "distractors": [10, 1000, 10000], "rule": "1 平方千米等于 100 公顷。"}),
        ("choice", {"stem": "边长是 1 千米的正方形，面积是（ ）平方千米。", "correct": 1, "distractors": [10, 100, 1000], "rule": "边长 1 千米的正方形面积是 1 平方千米。"}),
        ("choice", {"stem": "计量一个省的土地面积，一般用（ ）作单位。", "correct": "平方千米", "distractors": ["公顷", "平方米", "千米"], "rule": "计量省、市等很大的土地面积，一般用平方千米作单位。"}),
        ("unit_convert", {"value": (1, 9), "from": "平方千米", "to": "公顷", "rates": AREA_M2}),
    ],
    "own_g4_010": [
        ("unit_convert", {"value": (2, 9), "from": "公顷", "to": "平方米", "rates": AREA_M2}),
        ("unit_convert", {"value": [10000, 20000, 30000, 50000], "from": "平方米", "to": "公顷", "rates": AREA_M2}),
        ("unit_convert", {"value": (2, 9), "from": "平方千米", "to": "公顷", "rates": AREA_M2}),
        ("unit_convert", {"value": [100, 200, 300, 500], "from": "公顷", "to": "平方千米", "rates": AREA_M2}),
    ],
    "own_g4_011": [
        ("choice", {"stem": "直线（ ）端点。", "correct": "没有", "distractors": ["有 1 个", "有 2 个", "有无数个"], "rule": "直线没有端点，向两端无限延长。"}),
        ("choice", {"stem": "射线有（ ）个端点。", "correct": 1, "distractors": [0, 2, 3], "rule": "射线有一个端点，向一端无限延长。"}),
        ("choice", {"stem": "线段有（ ）个端点。", "correct": 2, "distractors": [0, 1, 3], "rule": "线段有两个端点，可以量出长度。"}),
        ("choice", {"stem": "把线段向一端无限延长，就得到一条（ ）。", "correct": "射线", "distractors": ["直线", "线段", "角"], "rule": "把线段向一端无限延长，就得到一条射线。"}),
    ],
    "own_g4_012": [
        ("choice", {"stem": "角的度量单位是（ ）。", "correct": "度", "distractors": ["米", "厘米", "千克"], "rule": "角的度量单位是度，用符号“°”表示。"}),
        ("choice", {"stem": "把半圆平均分成 180 等份，每一份所对的角是（ ）。", "correct": "1°", "distractors": ["10°", "90°", "180°"], "rule": "把半圆平均分成 180 份，每一份所对的角是 1°。"}),
        ("choice", {"stem": "角的大小与（ ）有关。", "correct": "两条边张开的大小", "distractors": ["边的长短", "角的位置", "边的粗细"], "rule": "角的大小与两条边张开的大小有关，与边的长短无关。"}),
        ("choice", {"stem": "角的两条边越长，角就（ ）。", "correct": "不变", "distractors": ["越大", "越小", "无法确定"], "rule": "角的大小与边的长短无关，边越长角的大小不变。"}),
    ],
    "own_g4_013": [
        ("angle_read", {"deg": [30, 45, 60, 75, 90, 120, 135, 150]}),
        ("angle_read", {"deg": [25, 35, 55, 65, 80, 100, 110, 140, 160]}),
        ("choice", {"stem": "用量角器量角时，角的顶点要与量角器的（ ）重合。", "correct": "中心点", "distractors": ["0 刻度线", "外圈刻度", "内圈刻度"], "rule": "量角时，角的顶点与量角器的中心点重合。"}),
        ("choice", {"stem": "用量角器量角时，角的一条边要与量角器的（ ）重合。", "correct": "0 刻度线", "distractors": ["中心点", "90° 刻度线", "180° 刻度线"], "rule": "量角时，角的一条边与量角器的 0 刻度线重合。"}),
    ],
    "own_g4_014": [
        ("angle_type", {"deg": [30, 45, 60, 75]}),
        ("angle_type", {"deg": [100, 120, 135, 150]}),
        ("angle_type", {"deg": [90]}),
        ("angle_type", {"deg": [180, 360]}),
    ],
    "own_g4_015": [
        ("choice", {"stem": "画一个 60° 的角，第一步是画（ ）。", "correct": "一条射线", "distractors": ["一条直线", "一个点", "一个圆"], "rule": "画角时，先画一条射线作为角的一条边。"}),
        ("choice", {"stem": "用量角器画 120° 的角时，要在量角器（ ）° 的刻度线的地方点一个点。", "correct": 120, "distractors": [60, 30, 90], "rule": "画 120° 的角，在 120° 刻度线处点一个点。"}),
        ("choice", {"stem": "画角时，量角器的中心点要与角的（ ）重合。", "correct": "顶点", "distractors": ["端点", "0 刻度线", "边"], "rule": "画角时，量角器的中心点与角的顶点重合。"}),
        ("angle_add", {"a": (20, 70), "b": (20, 70)}),
    ],
    "own_g4_016": [
        ("mul", {"a": [100, 200, 300, 400, 500], "b": [10, 20, 30, 40, 50], "max_result": 25000}),
        ("mul", {"a": [100, 200, 300], "b": [10, 20, 30], "max_result": 9000}),
        ("word4", {"tpl": "mul_big", "a": [120, 150, 200, 250, 300], "b": [10, 20, 30], "max_result": 9000}),
        ("mul", {"a": [200, 300, 400, 500, 600], "b": [10, 20, 30, 40], "max_result": 24000}),
    ],
    "own_g4_017": [
        ("mul", {"a": (100, 999), "b": (11, 99), "max_result": 99999, "constraint": "no_carry32"}),
        ("mul", {"a": (100, 999), "b": (11, 99), "max_result": 99999, "constraint": "no_carry32"}),
        ("word4", {"tpl": "mul_big", "a": (100, 499), "b": (11, 19), "max_result": 9999, "constraint": "no_carry32"}),
        ("missing", {"op": "*", "a": (100, 999), "b": (11, 99), "missing": "b"}),
    ],
    "own_g4_018": [
        ("mul", {"a": (100, 999), "b": (11, 99), "max_result": 99999, "constraint": "carry32"}),
        ("mul", {"a": (100, 999), "b": (11, 99), "max_result": 99999, "constraint": "carry32"}),
        ("word4", {"tpl": "mul_big", "a": (100, 999), "b": (11, 99), "max_result": 99999}),
        ("missing", {"op": "*", "a": (100, 999), "b": (11, 99), "missing": "a"}),
    ],
    "own_g4_019": [
        ("mul", {"a": [101, 102, 105, 201, 203, 304, 402, 505, 106, 208], "b": (11, 99), "max_result": 99999}),
        ("mul", {"a": [100, 200, 300, 400, 500, 120, 230, 340], "b": (11, 99), "max_result": 99999}),
        ("mul", {"a": [101, 202, 303, 404, 505], "b": [10, 20, 30, 40, 50], "max_result": 99999}),
        ("word4", {"tpl": "mul_big", "a": [120, 250, 300, 400], "b": (10, 50), "max_result": 99999}),
    ],
    "own_g4_020": [
        ("choice", {"stem": "一个因数不变，另一个因数乘 3，积（ ）。", "correct": "乘 3", "distractors": ["除以 3", "不变", "加 3"], "rule": "一个因数不变，另一个因数乘几，积也乘几。"}),
        ("choice", {"stem": "两个因数相乘，一个因数乘 2，另一个因数除以 2，积（ ）。", "correct": "不变", "distractors": ["乘 2", "除以 2", "乘 4"], "rule": "一个因数乘 2，另一个因数除以 2，积不变。"}),
        ("choice", {"stem": "25 × 4 = 100，如果 25 不变，4 乘 10，积是（ ）。", "correct": 1000, "distractors": [100, 200, 10000], "rule": "一个因数不变，另一个因数乘 10，积也乘 10，100×10=1000。"}),
        ("choice", {"stem": "一个因数乘 5，另一个因数也乘 5，积（ ）。", "correct": "乘 25", "distractors": ["乘 5", "乘 10", "不变"], "rule": "两个因数都乘 5，积乘 5×5=25。"}),
    ],
    "own_g4_021": [
        ("choice", {"stem": "在同一平面内，不相交的两条直线（ ）。", "correct": "互相平行", "distractors": ["互相垂直", "相交", "重合"], "rule": "在同一平面内，不相交的两条直线互相平行。"}),
        ("choice", {"stem": "两条直线相交成直角时，这两条直线（ ）。", "correct": "互相垂直", "distractors": ["互相平行", "不相交", "重合"], "rule": "两条直线相交成直角时，这两条直线互相垂直。"}),
        ("choice", {"stem": "互相垂直的两条直线相交成的角是（ ）。", "correct": "直角", "distractors": ["锐角", "钝角", "平角"], "rule": "互相垂直的两条直线相交成直角。"}),
        ("choice", {"stem": "平行线之间的距离（ ）。", "correct": "处处相等", "distractors": ["越来越大", "越来越小", "不相等"], "rule": "平行线之间的距离处处相等。"}),
    ],
    "own_g4_022": [
        ("choice", {"stem": "从直线外一点到这条直线所画的线段中，（ ）最短。", "correct": "垂直线段", "distractors": ["斜线段", "平行线段", "任意线段"], "rule": "从直线外一点到这条直线所画的线段中，垂直线段最短。"}),
        ("choice", {"stem": "点到直线的距离是指（ ）。", "correct": "从直线外一点到这条直线所画垂直线段的长度", "distractors": ["从直线外一点到这条直线所画任意线段的长度", "点到直线的直线距离", "点到直线的水平距离"], "rule": "点到直线的距离是这点到直线所画垂直线段的长度。"}),
        ("choice", {"stem": "过直线上一点画这条直线的垂线，可以画（ ）条。", "correct": 1, "distractors": [0, 2, "无数"], "rule": "过一点画已知直线的垂线，只能画一条。"}),
        ("choice", {"stem": "过直线外一点画这条直线的垂线，可以画（ ）条。", "correct": 1, "distractors": [0, 2, "无数"], "rule": "过直线外一点画已知直线的垂线，只能画一条。"}),
    ],
    "own_g4_023": [
        ("shape_prop", {"shape": "平行四边形", "prop": "边"}),
        ("shape_prop", {"shape": "平行四边形", "prop": "平行组"}),
        ("choice", {"stem": "平行四边形的对边（ ）。", "correct": "平行且相等", "distractors": ["平行但不相等", "相等但不平行", "既不平行也不相等"], "rule": "平行四边形的对边平行且相等。"}),
        ("choice_count", {"items": ["平行四边形", "梯形", "平行四边形", "长方形", "平行四边形", "三角形"], "target": "平行四边形"}),
    ],
    "own_g4_024": [
        ("shape_prop", {"shape": "梯形", "prop": "边"}),
        ("shape_prop", {"shape": "梯形", "prop": "平行组"}),
        ("choice", {"stem": "只有一组对边平行的四边形是（ ）。", "correct": "梯形", "distractors": ["平行四边形", "长方形", "正方形"], "rule": "只有一组对边平行的四边形叫梯形。"}),
        ("choice_count", {"items": ["梯形", "平行四边形", "梯形", "长方形", "梯形", "正方形"], "target": "梯形"}),
    ],
    "own_g4_025": [
        ("choice", {"stem": "正方形是特殊的（ ）。", "correct": "长方形", "distractors": ["平行四边形", "梯形", "三角形"], "rule": "正方形是特殊的长方形。"}),
        ("choice", {"stem": "长方形是特殊的（ ）。", "correct": "平行四边形", "distractors": ["梯形", "正方形", "四边形"], "rule": "长方形是特殊的平行四边形。"}),
        ("choice", {"stem": "平行四边形、长方形、正方形、梯形都是（ ）。", "correct": "四边形", "distractors": ["三角形", "五边形", "多边形"], "rule": "它们都是由四条线段围成的四边形。"}),
        ("choice", {"stem": "下面图形中，（ ）不是四边形。", "correct": "三角形", "distractors": ["平行四边形", "梯形", "长方形"], "rule": "三角形由三条线段围成，不是四边形。"}),
    ],
    "own_g4_026": [
        ("div", {"divisor": [10, 20, 30, 40, 50], "quotient": (2, 9)}),
        ("div", {"divisor": [10, 20, 30, 40, 50, 60, 70, 80, 90], "quotient": (2, 9)}),
        ("div", {"divisor": [10, 20, 30], "quotient": (10, 30)}),
        ("word4", {"tpl": "div_big", "b": [10, 20, 30], "quotient": (5, 30), "max_dividend": 900}),
    ],
    "own_g4_027": [
        ("div", {"divisor": [10, 20, 30, 40, 50, 60, 70, 80, 90], "quotient": (10, 99)}),
        ("div_rem", {"dividend": (100, 999), "divisor": [10, 20, 30, 40, 50, 60, 70, 80, 90]}),
        ("div", {"divisor": [10, 20, 30, 40, 50], "quotient": (10, 99)}),
        ("div_digits", {"dividend": (100, 9999), "divisor": [10, 20, 30, 40, 50, 60, 70, 80, 90]}),
    ],
    "own_g4_028": [
        ("choice", {"stem": "计算 196 ÷ 32 时，可以把 32 看成（ ）来试商。", "correct": 30, "distractors": [20, 40, 35], "rule": "试商时，把 32 看成 30 来试商。"}),
        ("choice", {"stem": "计算 240 ÷ 28 时，可以把 28 看成（ ）来试商。", "correct": 30, "distractors": [20, 25, 40], "rule": "把 28 看成 30 来试商。"}),
        ("choice", {"stem": "用“四舍”法试商时，初商容易（ ）。", "correct": "偏大", "distractors": ["偏小", "正好", "不变"], "rule": "用“四舍”法试商时，除数变小了，初商容易偏大。"}),
        ("choice", {"stem": "用“五入”法试商时，初商容易（ ）。", "correct": "偏小", "distractors": ["偏大", "正好", "不变"], "rule": "用“五入”法试商时，除数变大了，初商容易偏小。"}),
    ],
    "own_g4_029": [
        ("div", {"divisor": (21, 99), "quotient": (2, 9)}),
        ("div", {"divisor": (21, 99), "quotient": (2, 9)}),
        ("div_rem", {"dividend": (100, 999), "divisor": (21, 99)}),
        ("word4", {"tpl": "div_big", "b": (21, 99), "quotient": (2, 9), "max_dividend": 891}),
    ],
    "own_g4_030": [
        ("div", {"divisor": (11, 99), "quotient": (10, 99)}),
        ("div", {"divisor": (11, 99), "quotient": (10, 99)}),
        ("div_rem", {"dividend": (1000, 9999), "divisor": (11, 99)}),
        ("div_digits", {"dividend": (1000, 9999), "divisor": (11, 99)}),
    ],
    "own_g4_031": [
        ("choice", {"stem": "被除数不变，除数乘 2，商（ ）。", "correct": "除以 2", "distractors": ["乘 2", "不变", "加 2"], "rule": "被除数不变，除数乘几，商反而除以几。"}),
        ("choice", {"stem": "除数不变，被除数乘 3，商（ ）。", "correct": "乘 3", "distractors": ["除以 3", "不变", "加 3"], "rule": "除数不变，被除数乘几，商也乘几。"}),
        ("choice", {"stem": "被除数和除数同时乘 5，商（ ）。", "correct": "不变", "distractors": ["乘 5", "除以 5", "乘 25"], "rule": "被除数和除数同时乘或除以相同的数（0 除外），商不变。"}),
        ("choice", {"stem": "240 ÷ 8 = 30，如果被除数乘 2，除数不变，商是（ ）。", "correct": 60, "distractors": [30, 15, 120], "rule": "除数不变，被除数乘 2，商也乘 2，30×2=60。"}),
    ],
    "own_g4_032": [
        ("choice", {"stem": "条形统计图用（ ）来表示数量的多少。", "correct": "直条的长短", "distractors": ["直条的粗细", "直条的颜色", "直条的位置"], "rule": "条形统计图用直条的长短表示数量的多少。"}),
        ("choice", {"stem": "条形统计图中，1 格表示（ ）时，3 格表示 15 人。", "correct": 5, "distractors": [3, 15, 10], "rule": "1 格表示 5 人，3 格表示 15 人。"}),
        ("table", {"stem": "四（1）班最喜欢的运动统计：跑步 12 人，跳绳 18 人，游泳 10 人，踢球 15 人。最喜欢跳绳的有（ ）人。", "cells": {"跑步": 12, "跳绳": 18, "游泳": 10, "踢球": 15}, "ask": "跳绳"}),
        ("table_extreme", {"stem": "四（1）班最喜欢的运动统计：跑步 12 人，跳绳 18 人，游泳 10 人，踢球 15 人。", "cells": {"跑步": 12, "跳绳": 18, "游泳": 10, "踢球": 15}, "mode": "max"}),
    ],
    "own_g4_033": [
        ("fixed_arith", {"stem_tpl": "条形统计图中 1 格表示 {b} 人，{a} 格表示（ ）人。", "a": 4, "b": 5, "op": "*"}),
        ("fixed_arith", {"stem_tpl": "条形统计图中 1 格表示 {b} 本书，{a} 格表示（ ）本书。", "a": 7, "b": 10, "op": "*"}),
        ("choice", {"stem": "统计全校 2000 名学生最喜欢的运动，条形统计图 1 格表示（ ）人比较合适。", "correct": 200, "distractors": [1, 10, 2000], "rule": "数据比较大时，1 格表示多个单位比较合适。"}),
        ("table_diff", {"stem": "四（1）班最喜欢的运动统计：跑步 12 人，跳绳 18 人，游泳 10 人，踢球 15 人。最喜欢跳绳的比最喜欢游泳的多（ ）人。", "cells": {"跑步": 12, "跳绳": 18, "游泳": 10, "踢球": 15}, "a": "跳绳", "b": "游泳"}),
    ],
    "own_g4_034": [
        ("table", {"stem": "某商店 4 个月卖出空调的数量：1 月 25 台，2 月 30 台，3 月 35 台，4 月 28 台。3 月卖出（ ）台。", "cells": {"1 月": 25, "2 月": 30, "3 月": 35, "4 月": 28}, "ask": "3 月"}),
        ("table_extreme", {"stem": "某商店 4 个月卖出空调的数量：1 月 25 台，2 月 30 台，3 月 35 台，4 月 28 台。", "cells": {"1 月": 25, "2 月": 30, "3 月": 35, "4 月": 28}, "mode": "max"}),
        ("table_diff", {"stem": "某商店 4 个月卖出空调的数量：1 月 25 台，2 月 30 台，3 月 35 台，4 月 28 台。3 月比 1 月多卖出（ ）台。", "cells": {"1 月": 25, "2 月": 30, "3 月": 35, "4 月": 28}, "a": "3 月", "b": "1 月"}),
        ("fixed_arith", {"stem_tpl": "某商店 1 月卖出 {a} 台空调，2 月卖出 {b} 台，两个月一共卖出（ ）台。", "a": 25, "b": 30, "op": "+"}),
    ],
    "own_g4_035": [
        ("tea_chain", {"steps": [1, 1, 8, 1], "desc": "洗水壶用 1 分钟，接水用 1 分钟，烧水用 8 分钟，沏茶用 1 分钟"}),
        ("choice", {"stem": "沏茶时，洗茶杯和找茶叶应该在（ ）做。", "correct": "烧水的时候同时", "distractors": ["洗水壶之前", "烧水之后", "沏茶之后"], "rule": "洗茶杯、找茶叶可以在烧水时同时做，不用另外花时间。"}),
        ("choice", {"stem": "沏茶最少需要 11 分钟，是因为（ ）。", "correct": "洗茶杯、找茶叶和烧水同时进行", "distractors": ["洗水壶和烧水同时进行", "接水和烧水同时进行", "所有事情都同时进行"], "rule": "只有烧水时可以同时做洗茶杯、找茶叶，其他步骤必须按顺序做。"}),
        ("tea_chain", {"steps": [1, 8, 1], "desc": "洗水壶用 1 分钟，烧水用 8 分钟，沏茶用 1 分钟，洗茶杯 2 分钟在烧水时同时做"}),
    ],
    "own_g4_036": [
        ("pancake", {"n": 3, "m": 3}),
        ("pancake", {"n": 5, "m": 2}),
        ("pancake", {"n": 4, "m": 3}),
        ("choice", {"stem": "烙 3 张饼，每面 3 分钟，最少需要 9 分钟，是因为（ ）。", "correct": "每次最多烙 2 张，3 张饼要烙 3 次", "distractors": ["每次烙 1 张，3 张饼要烙 3 次", "每次烙 3 张，3 张饼要烙 1 次", "3 张饼要烙 6 次"], "rule": "每次最多烙 2 张，3 张饼每面都要烙，共 3 次，每次 3 分钟。"}),
    ],
    "own_g4_037": [
        ("choice", {"stem": "田忌赛马时，用下等马对齐威王的（ ）马。", "correct": "上等", "distractors": ["中等", "下等", "任意"], "rule": "田忌用下等马对齐威王的上等马，用上等马对中等马，用中等马对下等马。"}),
        ("choice", {"stem": "田忌要想在三局两胜中获胜，关键是（ ）。", "correct": "合理安排出场顺序", "distractors": ["马跑得更快", "多带几匹马", "让对方先出马"], "rule": "田忌获胜的关键是合理安排三匹马的出场顺序。"}),
        ("fixed_arith", {"stem": "田忌有上、中、下三匹马，对方也有三匹马，田忌的出场顺序一共有（ ）种。", "expr": "3*2*1"}),
        ("choice", {"stem": "田忌赛马的故事告诉我们（ ）。", "correct": "做事情要讲究策略", "distractors": ["马越快越好", "运气最重要", "规则不重要"], "rule": "田忌赛马告诉我们，做事情要讲究策略，合理安排就能取胜。"}),
    ],
}

SPECS_XIA = {
    "own_g4_038": [
        ("choice", {"stem": "减法是加法的（ ）运算。", "correct": "逆", "distractors": ["正", "同", "加"], "rule": "减法是加法的逆运算。"}),
        ("choice", {"stem": "被减数 = （ ）。", "correct": "减数 + 差", "distractors": ["减数 - 差", "差 - 减数", "减数 × 差"], "rule": "被减数 = 减数 + 差。"}),
        ("choice", {"stem": "一个加数 = （ ）。", "correct": "和 - 另一个加数", "distractors": ["和 + 另一个加数", "另一个加数 - 和", "和 × 另一个加数"], "rule": "一个加数 = 和 - 另一个加数。"}),
        ("missing", {"op": "+", "a": (100, 500), "b": (100, 500), "missing": "b", "max_sum": 999}),
    ],
    "own_g4_039": [
        ("choice", {"stem": "除法是乘法的（ ）运算。", "correct": "逆", "distractors": ["正", "同", "加"], "rule": "除法是乘法的逆运算。"}),
        ("choice", {"stem": "被除数 = （ ）。", "correct": "商 × 除数 + 余数", "distractors": ["商 × 除数 - 余数", "商 + 除数", "商 ÷ 除数"], "rule": "被除数 = 商 × 除数 + 余数。"}),
        ("choice", {"stem": "一个因数 = （ ）。", "correct": "积 ÷ 另一个因数", "distractors": ["积 × 另一个因数", "积 + 另一个因数", "积 - 另一个因数"], "rule": "一个因数 = 积 ÷ 另一个因数。"}),
        ("missing", {"op": "*", "a": (10, 99), "b": (2, 9), "missing": "b"}),
    ],
    "own_g4_040": [
        ("mixed", {"pattern": "A"}),
        ("mixed", {"pattern": "B"}),
        ("mixed", {"pattern": "D"}),
        ("mixed", {"pattern": "F"}),
    ],
    "own_g4_041": [
        ("mixed", {"pattern": "C"}),
        ("mixed", {"pattern": "E"}),
        ("mixed", {"pattern": "G"}),
        ("mixed", {"pattern": "H"}),
    ],
    "own_g4_042": [
        ("arith", {"a": 0, "b": (100, 999), "op": "+"}),
        ("arith", {"a": (100, 999), "b": 0, "op": "-"}),
        ("mul", {"a": (100, 999), "b": 0}),
        ("choice", {"stem": "0 不能作（ ）。", "correct": "除数", "distractors": ["被除数", "加数", "被减数"], "rule": "0 不能作除数。"}),
    ],
    "own_g4_043": [
        ("ceil_div", {"total": (25, 50), "per": 6}),
        ("ceil_div", {"total": (30, 60), "per": 8}),
        ("ceil_div", {"total": (20, 40), "per": 4}),
        ("fixed_arith", {"stem_tpl": "每条船的租金是 {a} 元，租 {b} 条船要（ ）元。", "a": 8, "b": (5, 9), "op": "*"}),
    ],
    "own_g4_044": [
        ("choice", {"stem": "从前面看一个长方体，看到的图形是（ ）。", "correct": "长方形", "distractors": ["正方形", "圆形", "三角形"], "rule": "从前面看长方体，看到的图形是长方形。"}),
        ("choice", {"stem": "从上面看一个圆柱，看到的图形是（ ）。", "correct": "圆形", "distractors": ["长方形", "正方形", "三角形"], "rule": "从上面看圆柱，看到的图形是圆形。"}),
        ("choice", {"stem": "从左面看一个正方体，看到的图形是（ ）。", "correct": "正方形", "distractors": ["长方形", "圆形", "三角形"], "rule": "从任何方向看正方体，看到的图形都是正方形。"}),
        ("choice", {"stem": "从前面看一个球，看到的图形是（ ）。", "correct": "圆形", "distractors": ["长方形", "正方形", "三角形"], "rule": "从任何方向看球，看到的图形都是圆形。"}),
    ],
    "own_g4_045": [
        ("observe", {"view": "前面"}),
        ("observe", {"view": "上面"}),
        ("observe", {"view": "左面"}),
        ("observe", {"view": ["前面", "左面", "上面"]}),
    ],
    "own_g4_046": [
        ("observe_min", {"front": (3, 5), "top": (2, 4)}),
        ("observe_min", {"front": (2, 4), "top": (3, 5)}),
        ("observe_min", {"front": (4, 6), "top": (3, 5)}),
        ("choice", {"stem": "用 5 个小正方体搭一个物体，从前面看最多能看到（ ）个小正方形。", "correct": 5, "distractors": [3, 4, 6], "rule": "把 5 个小正方体排成一排，从前面看能看到 5 个小正方形。"}),
    ],
    "own_g4_047": [
        ("law", {"pattern": "swap_add", "a": (10, 99), "b": (10, 99)}),
        ("law", {"pattern": "swap_add", "a": (10, 99), "b": (10, 99)}),
        ("law", {"pattern": "swap_add", "a": (100, 999), "b": (100, 999)}),
        ("missing", {"op": "+", "a": (10, 99), "b": (10, 99), "missing": "b"}),
    ],
    "own_g4_048": [
        ("law", {"pattern": "group_add", "a": (10, 99), "b": (10, 99), "c": (10, 99)}),
        ("law", {"pattern": "group_add", "a": (100, 999), "b": (10, 99), "c": (10, 99)}),
        ("law", {"pattern": "group_add", "a": (10, 99), "b": (10, 99), "c": (10, 99)}),
        ("mixed", {"pattern": "I"}),
    ],
    "own_g4_049": [
        ("law", {"pattern": "swap_mul", "a": (2, 9), "b": (10, 99)}),
        ("law", {"pattern": "swap_mul", "a": (10, 99), "b": (2, 9)}),
        ("law", {"pattern": "swap_mul", "a": (2, 9), "b": (2, 9)}),
        ("missing", {"op": "*", "a": (2, 9), "b": (10, 99), "missing": "b"}),
    ],
    "own_g4_050": [
        ("law", {"pattern": "group_mul", "a": (2, 9), "b": (2, 9), "c": (10, 99)}),
        ("law", {"pattern": "group_mul", "a": (2, 9), "b": (10, 99), "c": (2, 9)}),
        ("law", {"pattern": "group_mul", "a": (10, 99), "b": (2, 9), "c": (2, 9)}),
        ("mixed", {"pattern": "K"}),
    ],
    "own_g4_051": [
        ("law", {"pattern": "distrib", "a": (2, 9), "b": (10, 99), "c": (10, 99)}),
        ("law", {"pattern": "distrib", "a": (10, 99), "b": (2, 9), "c": (2, 9)}),
        ("law", {"pattern": "distrib", "a": (2, 9), "b": (2, 9), "c": (10, 99)}),
        ("mixed", {"pattern": "G"}),
    ],
    "own_g4_052": [
        ("friendly", {"form": "add100"}),
        ("friendly", {"form": "mul254"}),
        ("friendly", {"form": "mul1258"}),
        ("friendly", {"form": "distrib10"}),
    ],
    "own_g4_053": [
        ("decimal_count", {"values": ["0.3", "0.5", "0.7", "0.9", "1.2", "2.4"], "unit": "0.1"}),
        ("decimal_count", {"values": ["0.25", "0.36", "0.48", "0.05", "1.25", "2.05"], "unit": "0.01"}),
        ("decimal_count", {"values": ["0.007", "0.015", "0.123", "0.008"], "unit": "0.001"}),
        ("decimal_unit", {"values": ["3.25", "0.5", "2.003", "1.2", "0.07"]}),
    ],
    "own_g4_054": [
        ("decimal_read", {"values": ["3.25", "10.08", "0.05", "2.7", "100.5"]}),
        ("decimal_read", {"values": ["0.36", "12.04", "5.9", "0.125", "20.03"]}),
        ("decimal_write", {"values": ["4.15", "0.08", "7.3", "15.06", "0.205"]}),
        ("decimal_write", {"values": ["2.45", "0.9", "9.02", "30.7", "0.015"]}),
    ],
    "own_g4_055": [
        ("decimal_tail", {"values": ["0.5"], "mode": "add", "n": 1}),
        ("decimal_tail", {"values": ["0.50"], "mode": "drop", "n": 1}),
        ("decimal_tail", {"values": ["2.40"], "mode": "drop", "n": 1}),
        ("choice", {"stem": "在小数的末尾添上 0 或去掉 0，小数的大小（ ）。", "correct": "不变", "distractors": ["变大", "变小", "无法确定"], "rule": "小数的末尾添上 0 或去掉 0，小数的大小不变。"}),
    ],
    "own_g4_056": [
        ("dec_compare", {"a": (100, 999), "b": (100, 999), "places": 2}),
        ("dec_compare", {"a": (1000, 9999), "b": (1000, 9999), "places": 3}),
        ("choice_dec_compare", {"a": (100, 999), "b": (100, 999), "places": 2}),
        ("decimal_extreme", {"candidates": ["3.25", "3.52", "3.05", "3.5", "3.15", "3.45", "3.02", "3.55"], "mode": "max"}),
    ],
    "own_g4_057": [
        ("decimal_shift", {"values": ["2.5"], "move": 1, "dir": "right"}),
        ("decimal_shift", {"values": ["0.25"], "move": 1, "dir": "right"}),
        ("decimal_shift", {"values": ["25"], "move": 1, "dir": "left"}),
        ("decimal_shift", {"values": ["3.6"], "move": 2, "dir": "right"}),
    ],
    "own_g4_058": [
        ("unit_convert_dec", {"values": ["3.5", "2.5", "1.2", "0.8"], "from": "米", "to": "厘米", "rates": LENGTH_M}),
        ("unit_convert_dec", {"values": ["250", "150", "350", "120"], "from": "厘米", "to": "米", "rates": LENGTH_M}),
        ("unit_convert_dec", {"values": ["1.2", "2.5", "0.6", "3.4"], "from": "千克", "to": "克", "rates": MASS_KG}),
        ("unit_convert_dec", {"values": ["5.3", "3.5", "2.8", "1.6"], "from": "元", "to": "角", "rates": MONEY_FEN}),
    ],
    "own_g4_059": [
        ("shape_prop", {"shape": "三角形", "prop": "边"}),
        ("shape_prop", {"shape": "三角形", "prop": "角"}),
        ("choice", {"stem": "由三条线段围成的图形叫（ ）。", "correct": "三角形", "distractors": ["四边形", "五边形", "圆形"], "rule": "由三条线段围成的图形叫三角形。"}),
        ("choice", {"stem": "三角形有（ ）个顶点。", "correct": 3, "distractors": [2, 4, 1], "rule": "三角形有 3 个顶点、3 条边、3 个角。"}),
    ],
    "own_g4_060": [
        ("choice", {"stem": "三角形具有（ ）性。", "correct": "稳定", "distractors": ["不稳定", "易变", "对称"], "rule": "三角形具有稳定性，不容易变形。"}),
        ("triangle_side", {"mode": "yes"}),
        ("triangle_side", {"mode": "no"}),
        ("triangle_third", {"a": (3, 9), "b": (4, 9)}),
    ],
    "own_g4_061": [
        ("choice", {"stem": "一个三角形有两个锐角，一个钝角，这个三角形是（ ）三角形。", "correct": "钝角", "distractors": ["锐角", "直角", "等腰"], "rule": "有一个钝角的三角形是钝角三角形。"}),
        ("choice", {"stem": "一个三角形有一个直角，它是（ ）三角形。", "correct": "直角", "distractors": ["锐角", "钝角", "等边"], "rule": "有一个直角的三角形是直角三角形。"}),
        ("choice", {"stem": "三个角都是锐角的三角形是（ ）三角形。", "correct": "锐角", "distractors": ["直角", "钝角", "等腰"], "rule": "三个角都是锐角的三角形是锐角三角形。"}),
        ("choice", {"stem": "直角三角形中，最大的角是（ ）。", "correct": "直角", "distractors": ["锐角", "钝角", "平角"], "rule": "直角三角形中最大的角是直角。"}),
    ],
    "own_g4_062": [
        ("choice", {"stem": "两条边相等的三角形是（ ）三角形。", "correct": "等腰", "distractors": ["等边", "直角", "钝角"], "rule": "两条边相等的三角形是等腰三角形。"}),
        ("choice", {"stem": "三条边都相等的三角形是（ ）三角形。", "correct": "等边", "distractors": ["等腰", "直角", "锐角"], "rule": "三条边都相等的三角形是等边三角形。"}),
        ("choice", {"stem": "等边三角形的三个角都是（ ）度。", "correct": 60, "distractors": [90, 45, 180], "rule": "等边三角形的三个角都是 60°。"}),
        ("choice", {"stem": "等腰三角形中，相等的两条边叫（ ）。", "correct": "腰", "distractors": ["底", "高", "边"], "rule": "等腰三角形中相等的两条边叫腰，第三条边叫底。"}),
    ],
    "own_g4_063": [
        ("triangle_angle", {"a": (30, 80), "b": (30, 80)}),
        ("triangle_angle", {"a": (40, 89), "b": (40, 89)}),
        ("choice", {"stem": "三角形的内角和是（ ）度。", "correct": 180, "distractors": [90, 360, 270], "rule": "三角形的内角和是 180°。"}),
        ("triangle_angle", {"a": 90, "b": (20, 70), "stem": "一个直角三角形的一个锐角是 {b}°，另一个锐角是（ ）°。"}),
    ],
    "own_g4_064": [
        ("word4", {"tpl": "perim_triangle", "a": (5, 30)}),
        ("triangle_angle", {"a": (60, 110), "b": (30, 60)}),
        ("triangle_third", {"a": (5, 12), "b": (6, 12)}),
        ("mixed", {"pattern": "M"}),
    ],
    "own_g4_065": [
        ("decimal_arith", {"a": (10, 999), "b": (10, 999), "op": "+", "places": 2, "max_result": 2000}),
        ("decimal_arith", {"a": (100, 999), "b": (100, 999), "op": "+", "places": 2, "max_result": 2000}),
        ("word4", {"tpl": "dec_add", "a": (100, 2000), "b": (100, 2000), "max_result": 3000}),
        ("decimal_arith", {"a": (5, 99), "b": (5, 99), "op": "+", "places": 1, "max_result": 200}),
    ],
    "own_g4_066": [
        ("decimal_arith", {"a": (100, 999), "b": (10, 999), "op": "-", "places": 2}),
        ("decimal_arith", {"a": (200, 999), "b": (100, 999), "op": "-", "places": 2}),
        ("decimal_arith", {"a": (5, 99), "b": (5, 99), "op": "-", "places": 1}),
        ("word4", {"tpl": "dec_sub", "a": (100, 2000), "b": (100, 2000)}),
    ],
    "own_g4_067": [
        ("decimal_arith3", {"ops": ["+", "-"], "a": (100, 999), "b": (10, 999), "c": (10, 999)}),
        ("decimal_arith3", {"ops": ["-", "+"], "a": (100, 999), "b": (10, 999), "c": (10, 999)}),
        ("decimal_arith", {"a": (100, 2000), "b": (100, 2000), "op": "+", "places": 2, "max_result": 4000}),
        ("decimal_arith", {"a": (100, 2000), "b": (100, 2000), "op": "-", "places": 2}),
    ],
    "own_g4_068": [
        ("word4", {"tpl": "dec_add", "a": (100, 999), "b": (100, 999), "max_result": 2000}),
        ("word4", {"tpl": "dec_sub", "a": (100, 999), "b": (100, 999)}),
        ("decimal_arith", {"a": (100, 999), "b": (100, 999), "op": "+", "places": 2, "max_result": 2000}),
        ("decimal_arith3", {"ops": ["+", "+"], "a": (100, 900), "b": (100, 900), "c": (10, 999), "friendly": "add"}),
    ],
    "own_g4_069": [
        ("choice", {"stem": "下面的图形中，（ ）是轴对称图形。", "correct": "长方形", "distractors": ["平行四边形", "梯形", "任意三角形"], "rule": "长方形沿一条直线对折后两边能完全重合，是轴对称图形；一般的平行四边形、梯形和三角形不是轴对称图形。"}),
        ("choice", {"stem": "长方形有（ ）条对称轴。", "correct": 2, "distractors": [1, 3, 4], "rule": "长方形有 2 条对称轴。"}),
        ("choice", {"stem": "正方形有（ ）条对称轴。", "correct": 4, "distractors": [1, 2, 3], "rule": "正方形有 4 条对称轴。"}),
        ("choice", {"stem": "等边三角形有（ ）条对称轴。", "correct": 3, "distractors": [1, 2, 0], "rule": "等边三角形有 3 条对称轴。"}),
    ],
    "own_g4_070": [
        ("choice", {"stem": "画轴对称图形的另一半时，要先找到（ ）。", "correct": "对称点", "distractors": ["对称轴", "顶点", "边"], "rule": "画轴对称图形的另一半时，先找到关键点的对称点，再连起来。"}),
        ("choice", {"stem": "一个图形沿一条直线对折后，两边（ ）。", "correct": "完全重合", "distractors": ["大小不同", "形状不同", "位置不同"], "rule": "轴对称图形沿对称轴对折后，两边完全重合。"}),
        ("choice", {"stem": "圆有（ ）条对称轴。", "correct": "无数", "distractors": [1, 2, 4], "rule": "圆有无数条对称轴。"}),
        ("choice", {"stem": "等腰三角形有（ ）条对称轴。", "correct": 1, "distractors": [0, 2, 3], "rule": "等腰三角形有 1 条对称轴。"}),
    ],
    "own_g4_071": [
        ("choice", {"stem": "图形平移后，（ ）发生了改变。", "correct": "位置", "distractors": ["形状", "大小", "方向"], "rule": "图形平移后，形状、大小和方向都不变，只有位置发生了变化。"}),
        ("choice", {"stem": "把一个图形向右平移 5 格，图形的（ ）发生了变化。", "correct": "位置", "distractors": ["形状", "大小", "方向"], "rule": "平移只改变图形的位置，不改变形状、大小和方向。"}),
        ("choice", {"stem": "平移时，图形上的每一点都向（ ）方向移动了相同的距离。", "correct": "同一个", "distractors": ["不同", "相反", "任意"], "rule": "平移时，图形上的每一点都向同一个方向移动了相同的距离。"}),
        ("fixed_arith", {"stem_tpl": "一个图形向右平移 {a} 格，再向左平移 {b} 格，相当于向右平移了（ ）格。", "a": 6, "b": 2, "op": "-"}),
    ],
    "own_g4_072": [
        ("choice", {"stem": "平均数表示（ ）。", "correct": "一组数据的平均水平", "distractors": ["一组数据中最大的数", "一组数据中最小的数", "一组数据的总和"], "rule": "平均数表示一组数据的平均水平。"}),
        ("choice", {"stem": "求平均数的方法是（ ）。", "correct": "总数 ÷ 份数", "distractors": ["总数 × 份数", "总数 + 份数", "总数 - 份数"], "rule": "平均数 = 总数 ÷ 份数。"}),
        ("choice", {"stem": "平均数（ ）是这组数据中最大的一个。", "correct": "不一定", "distractors": ["一定", "一定不是", "一定是"], "rule": "平均数不一定是这组数据中最大的一个，它在最大数和最小数之间。"}),
        ("choice", {"stem": "把几个不相等的数变得同样多，用的方法是（ ）。", "correct": "移多补少", "distractors": ["加法", "减法", "乘法"], "rule": "移多补少是把几个不相等的数变得同样多的方法。"}),
    ],
    "own_g4_073": [
        ("average", {"n": 3, "avg": (5, 15), "range": (5, 15), "stem_tpl": "小明 3 次跳绳分别跳了 {vals} 下，平均每次跳（ ）下。"}),
        ("average", {"n": 4, "avg": (10, 30), "range": (10, 30), "stem_tpl": "四（1）班 4 个小组分别做了 {vals} 件好事，平均每个小组做（ ）件好事。"}),
        ("average", {"n": 5, "avg": (80, 120), "range": (80, 120), "stem_tpl": "5 名同学的体重分别是 {vals} 千克，平均体重是（ ）千克。"}),
        ("average", {"n": 3, "avg": (20, 60), "range": (20, 60), "stem_tpl": "商店 3 天卖出商品 {vals} 件，平均每天卖出（ ）件。"}),
    ],
    "own_g4_074": [
        ("choice", {"stem": "复式条形统计图用（ ）来区分不同的项目。", "correct": "不同颜色的直条", "distractors": ["不同长度的直条", "不同粗细的直条", "不同位置的直条"], "rule": "复式条形统计图用不同颜色的直条区分不同的项目。"}),
        ("table", {"stem": "四年级男生、女生最喜欢的运动人数：跑步男生 12 人、女生 10 人；跳绳男生 8 人、女生 18 人。最喜欢跳绳的女生有（ ）人。", "cells": {"跑步男生": 12, "跑步女生": 10, "跳绳男生": 8, "跳绳女生": 18}, "ask": "跳绳女生"}),
        ("table_diff", {"stem": "四年级男生、女生最喜欢的运动人数：跑步男生 12 人、女生 10 人；跳绳男生 8 人、女生 18 人。最喜欢跳绳的女生比男生多（ ）人。", "cells": {"跑步男生": 12, "跑步女生": 10, "跳绳男生": 8, "跳绳女生": 18}, "a": "跳绳女生", "b": "跳绳男生"}),
        ("table_extreme", {"stem": "四年级男生、女生最喜欢的运动人数：跑步男生 12 人、女生 10 人；跳绳男生 8 人、女生 18 人。", "cells": {"跑步男生": 12, "跑步女生": 10, "跳绳男生": 8, "跳绳女生": 18}, "mode": "max"}),
    ],
    "own_g4_075": [
        ("table", {"stem": "某小学四年级和五年级两个班的植树情况：四年级一班 45 棵，二班 38 棵；五年级一班 52 棵，二班 47 棵。五年级一班植树（ ）棵。", "cells": {"四年级一班": 45, "四年级二班": 38, "五年级一班": 52, "五年级二班": 47}, "ask": "五年级一班"}),
        ("table_extreme", {"stem": "某小学四年级和五年级两个班的植树情况：四年级一班 45 棵，二班 38 棵；五年级一班 52 棵，二班 47 棵。", "cells": {"四年级一班": 45, "四年级二班": 38, "五年级一班": 52, "五年级二班": 47}, "mode": "max"}),
        ("table_diff", {"stem": "某小学四年级和五年级两个班的植树情况：四年级一班 45 棵，二班 38 棵；五年级一班 52 棵，二班 47 棵。五年级一班比四年级一班多植树（ ）棵。", "cells": {"四年级一班": 45, "四年级二班": 38, "五年级一班": 52, "五年级二班": 47}, "a": "五年级一班", "b": "四年级一班"}),
        ("fixed_arith", {"stem_tpl": "四年级一班植树 {a} 棵，二班植树 {b} 棵，四年级一共植树（ ）棵。", "a": 45, "b": 38, "op": "+"}),
    ],
    "own_g4_076": [
        ("chick_rabbit", {"heads": (6, 12), "ask": "鸡", "scene": "coop", "prefix": "用列表法解："}),
        ("chick_rabbit", {"heads": (8, 15), "ask": "兔", "scene": "coop", "prefix": "用列表法解："}),
        ("chick_rabbit", {"heads": (5, 10), "ask": "鸡", "scene": "coop", "prefix": "用列表法解："}),
        ("chick_rabbit", {"heads": (10, 20), "ask": "兔", "scene": "coop", "prefix": "用列表法解："}),
    ],
    "own_g4_077": [
        ("chick_rabbit", {"heads": (6, 12), "ask": "兔", "scene": "coop", "prefix": "假设笼子里全是鸡："}),
        ("chick_rabbit", {"heads": (8, 15), "ask": "鸡", "scene": "coop", "prefix": "假设笼子里全是兔："}),
        ("chick_rabbit", {"heads": (5, 10), "ask": "兔", "scene": "coop", "prefix": "假设笼子里全是鸡："}),
        ("chick_rabbit", {"heads": (10, 20), "ask": "鸡", "scene": "coop", "prefix": "假设笼子里全是兔："}),
    ],
    "own_g4_078": [
        ("chick_rabbit", {"heads": (5, 12), "ask": "汽车", "scene": "parking"}),
        ("chick_rabbit", {"heads": (6, 15), "ask": "摩托车", "scene": "parking"}),
        ("chick_rabbit", {"heads": (6, 12), "ask": "鸡", "scene": "coop"}),
        ("chick_rabbit", {"heads": (8, 15), "ask": "兔", "scene": "coop"}),
    ],
}

SPECS = {}
SPECS.update(SPECS_SHANG)
SPECS.update(SPECS_XIA)


# ---------------------------------------------------------------------------
# 分发器、生成与写入
# ---------------------------------------------------------------------------

BUILDERS = {
    "arith": q_arith,
    "mul": q_mul,
    "div": q_div,
    "div_rem": q_div_rem,
    "div_digits": q_div_digits,
    "missing": q_missing,
    "compare": lambda pid, rng, p: q_compare(pid, rng, p, as_choice=False),
    "choice_compare": lambda pid, rng, p: q_compare(pid, rng, p, as_choice=True),
    "choice": q_choice,
    "choice_count": q_choice_count_gen,
    "mixed": q_mixed,
    "friendly": q_friendly,
    "fixed_arith": q_fixed_arith,
    "tea_chain": q_tea_chain,
    "bignum_read": q_bignum_read,
    "bignum_write": q_bignum_write,
    "bignum_place": q_bignum_place,
    "rewrite_unit": q_rewrite_unit,
    "approx": q_approx,
    "bignum_extreme": q_bignum_extreme,
    "angle_read": q_angle_read,
    "angle_add": q_angle_add,
    "angle_type": q_angle_type,
    "triangle_angle": q_triangle_angle,
    "triangle_side": q_triangle_side,
    "triangle_third": q_triangle_third,
    "shape_prop": q_shape_prop,
    "law": q_law,
    "decimal_read": q_decimal_read,
    "decimal_write": q_decimal_write,
    "decimal_arith": q_decimal_arith,
    "decimal_arith3": q_decimal_arith3,
    "dec_compare": lambda pid, rng, p: q_dec_compare(pid, rng, p, as_choice=False),
    "choice_dec_compare": lambda pid, rng, p: q_dec_compare(pid, rng, p, as_choice=True),
    "decimal_extreme": q_decimal_extreme,
    "decimal_count": q_decimal_count,
    "decimal_unit": q_decimal_unit,
    "decimal_tail": q_decimal_tail,
    "decimal_shift": q_decimal_shift,
    "unit_convert": q_unit_convert,
    "unit_convert_dec": q_unit_convert_dec,
    "area_hectare": q_area_hectare,
    "average": q_average,
    "table": q_table,
    "table_extreme": q_table_extreme,
    "table_diff": q_table_diff,
    "observe": q_observe,
    "observe_min": q_observe_min,
    "chick_rabbit": q_chick_rabbit,
    "pancake": q_pancake,
    "ceil_div": q_ceil_div,
    "word4": q_word4,
}


def build_volume(volume):
    points = [p for p in POINTS if p["volume"] == volume]
    questions = []
    for point in points:
        specs = SPECS[point["id"]]
        if len(specs) != 4:
            raise ValueError(f"{point['id']} 的出题规格不是 4 道：{len(specs)}")
        used_stems = set()
        for i, (kind, params) in enumerate(specs):
            if kind not in BUILDERS:
                raise ValueError(f"未知题型：{kind}")
            q = None
            for attempt in range(20):
                rng = rng_for(point["id"], i + 1000 * attempt)
                candidate = BUILDERS[kind](point["id"], rng, params)
                if candidate["stem"] not in used_stems:
                    q = candidate
                    break
            if q is None:
                raise ValueError(
                    f"{point['id']} 第 {i + 1} 道题 20 次重采样后题干仍重复：{candidate['stem']!r}")
            used_stems.add(q["stem"])
            questions.append(q)
    return points, questions


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--volume", choices=["shang", "all"], default="all",
                    help="shang=只生成上册（先行批），all=生成上下册（完整批）")
    args = ap.parse_args()
    points, questions = [], []
    for volume in (["上"] if args.volume == "shang" else ["上", "下"]):
        ps, qs = build_volume(volume)
        points += ps
        questions += qs
    for i, q in enumerate(questions, 1):
        q["id"] = f"own_g4_q{i:03d}"

    def order_q(q):
        d = {"id": q["id"], "point_id": q["point_id"], "kind": q["kind"], "stem": q["stem"]}
        if "options" in q:
            d["options"] = q["options"]
        d["answer"] = q["answer"]
        d["verify"] = q["verify"]
        return d

    questions = [order_q(q) for q in questions]
    with open(OWN_DIR / "own-grade4-points.json", "w", encoding="utf-8") as f:
        json.dump(points, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(OWN_DIR / "own-grade4-questions.json", "w", encoding="utf-8") as f:
        json.dump(questions, f, ensure_ascii=False, indent=2)
        f.write("\n")
    n_shang = sum(1 for p in points if p["volume"] == "上")
    n_xia = sum(1 for p in points if p["volume"] == "下")
    n_edges = sum(len(p["prerequisites"]) for p in points)
    print(f"知识点：{len(points)} 个（上 {n_shang} / 下 {n_xia}）")
    print(f"先修边：{n_edges} 条")
    print(f"题目：{len(questions)} 道")
    print(f"写入：{OWN_DIR / 'own-grade4-points.json'}")
    print(f"写入：{OWN_DIR / 'own-grade4-questions.json'}")


if __name__ == "__main__":
    main()
