#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
开窍自有题库（3 年级）生成器。

依据：人教版小学数学 3 年级上下册公开课标单元目录（2012 版）＋原创/程序生成。
全部文字、题干、答案均为本脚本原创编写或由本脚本按规则程序生成；不含任何
第三方题库、知识图谱数据。

用法：
    python3 generate-own-grade3.py --volume shang   # 只生成上册（先行批）
    python3 generate-own-grade3.py --volume all     # 生成上下册（完整批）
输出：../own-grade3-points.json、../own-grade3-questions.json（相对本脚本所在目录的父目录）
生成是确定性的：同一版本脚本＋同一参数，输出完全相同（随机数种子由知识点编号派生）。
验算：生成后必须用 verify-own-grade3.py 独立验算，100% 通过才算完成。
"""
import argparse
import json
import random
import sys
from decimal import Decimal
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


def num_to_zh(n: int) -> str:
    """0～10000 的阿拉伯数字转中文读法（生成题干用；验算脚本有独立实现）。"""
    if n == 0:
        return "零"
    if n < 10:
        return _ZH_DIGITS[n]
    if n < 100:
        tens, ones = divmod(n, 10)
        if tens == 1:
            return "十" + (_ZH_DIGITS[ones] if ones else "")
        return _ZH_DIGITS[tens] + "十" + (_ZH_DIGITS[ones] if ones else "")
    if n < 1000:
        h, rem = divmod(n, 100)
        if rem == 0:
            return _ZH_DIGITS[h] + "百"
        if rem < 10:
            return _ZH_DIGITS[h] + "百零" + _ZH_DIGITS[rem]
        return _ZH_DIGITS[h] + "百" + num_to_zh(rem)
    if n < 10000:
        th, rem = divmod(n, 1000)
        if rem == 0:
            return _ZH_DIGITS[th] + "千"
        if rem < 100:
            return _ZH_DIGITS[th] + "千零" + num_to_zh(rem)
        return _ZH_DIGITS[th] + "千" + num_to_zh(rem)
    if n == 10000:
        return "一万"
    raise ValueError(f"读数超出范围：{n}")


def decimal_to_zh(s: str) -> str:
    """一位/两位小数转中文读法，如 "3.5" -> "三点五"。"""
    ip, fp = s.split(".")
    return num_to_zh(int(ip)) + "点" + "".join(_ZH_DIGITS[int(d)] for d in fp)


def fmt_time(hour: int, minute: int) -> str:
    """钟面时间转文字：整时为“3时”，半时为“3时半”，其余为“3时15分”。"""
    if minute == 0:
        return f"{hour}时"
    if minute == 30:
        return f"{hour}时半"
    return f"{hour}时{minute}分"


def fmt_hms(hour: int, minute: int, second: int) -> str:
    """时分秒转文字，如 2时15分30秒；分或秒为 0 时省略该段。"""
    if minute == 0 and second == 0:
        return f"{hour}时"
    if second == 0:
        return f"{hour}时{minute}分"
    if minute == 0:
        return f"{hour}时{second}秒"
    return f"{hour}时{minute}分{second}秒"


def tenths_str(tenths: int) -> str:
    """以十分之几为单位的整数转一位小数字符串，如 35 -> "3.5"，7 -> "0.7"。"""
    return f"{tenths // 10}.{tenths % 10}"


# ---------------------------------------------------------------------------
# 词库与应用题模板（原创编写）
# ---------------------------------------------------------------------------

FRUITS = ["苹果", "梨", "桃子", "香蕉", "橘子"]
ANIMALS = ["小猫", "小狗", "小兔", "小鸟", "小鸭"]
TOYS = ["皮球", "积木", "娃娃", "小汽车", "风筝"]

# 加法应用题模板（万以内）
WORD_TEMPLATES_ADD_BIG = [
    "果园里上午摘了 {a} 箱苹果，下午摘了 {b} 箱，今天一共摘了几箱苹果？",
    "书架上原来有 {a} 本书，又放上 {b} 本，现在一共有几本书？",
    "一班做了 {a} 个灯笼，二班做了 {b} 个，两个班一共做了几个灯笼？",
]
WORD_TEMPLATES_SUB_BIG = [
    "一本书有 {a} 页，已经看了 {b} 页，还剩几页？",
    "一筐鸡蛋有 {a} 个，卖了 {b} 个，还剩几个鸡蛋？",
    "小红有 {a} 张彩纸，用了 {b} 张，还剩几张彩纸？",
    "停车场原来有 {a} 辆车，开走 {b} 辆，还剩几辆车？",
]
# 乘法应用题模板
WORD_TEMPLATES_MUL = [
    "每盒有 {a} 支铅笔，买了 {b} 盒，一共有几支铅笔？",
    "每排坐 {a} 个小朋友，一共有 {b} 排，一共坐了几个小朋友？",
    "一个文具盒 {a} 元，买 {b} 个文具盒要几元？",
    "每千克苹果 {a} 元，买 {b} 千克要几元？",
    "一辆卡车一次运 {a} 袋大米，运 {b} 次一共运几袋大米？",
]
# 除法应用题模板（a 可被 b 整除，生成时由除数×商反推被除数）
WORD_TEMPLATES_DIV = [
    "把 {a} 个苹果平均分给 {b} 个小朋友，每个小朋友分几个苹果？",
    "有 {a} 支铅笔，每 {b} 支装一盒，可以装几盒？",
    "一根绳子长 {a} 米，每 {b} 米剪一段，可以剪几段？",
    "{a} 元可以买几本 {b} 元的练习本？",
]
# 面积、周长应用题模板（长方形与正方形分开，避免题干与知识点错位）
WORD_TEMPLATES_AREA_RECT = [
    "长方形的长是 {a} 米，宽是 {b} 米，它的面积是多少平方米？",
    "一块长方形菜地的长是 {a} 米，宽是 {b} 米，面积是多少平方米？",
]
WORD_TEMPLATES_AREA_SQUARE = [
    "正方形的边长是 {a} 分米，它的面积是多少平方分米？",
]
WORD_TEMPLATES_PERIM_RECT = [
    "长方形的长是 {a} 厘米，宽是 {b} 厘米，它的周长是多少厘米？",
    "一块长方形黑板的长是 {a} 米，宽是 {b} 米，周长是多少米？",
]
WORD_TEMPLATES_PERIM_SQUARE = [
    "正方形的边长是 {a} 厘米，它的周长是多少厘米？",
]

WORD_BANK = {
    "add_big": (WORD_TEMPLATES_ADD_BIG, "+"),
    "sub_big": (WORD_TEMPLATES_SUB_BIG, "-"),
    "mul": (WORD_TEMPLATES_MUL, "*"),
    "div": (WORD_TEMPLATES_DIV, "/"),
    "area_rect": (WORD_TEMPLATES_AREA_RECT, "area"),
    "area_square": (WORD_TEMPLATES_AREA_SQUARE, "area"),
    "perim_rect": (WORD_TEMPLATES_PERIM_RECT, "perim"),
    "perim_square": (WORD_TEMPLATES_PERIM_SQUARE, "perim"),
}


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
        if p.get("constraint") == "no_carry" and (a % 10) + b > 9:
            return False
        if p.get("constraint") == "carry" and (a % 10) + b < 10:
            return False
        if p.get("constraint") in ("no_carry3", "carry_at_most_1"):
            # 按位统计进位次数（个位、十位、百位）
            carries = 0
            carry = 0
            x, y = a, b
            while x > 0 or y > 0:
                s = (x % 10) + (y % 10) + carry
                if s >= 10:
                    carries += 1
                    carry = 1
                else:
                    carry = 0
                x //= 10
                y //= 10
            if p["constraint"] == "no_carry3" and carries > 0:
                return False
            if p["constraint"] == "carry_at_most_1" and carries > 1:
                return False
    elif op == "-":
        if a < b:
            return False
        d = a - b
        if "max_result" in p and d > p["max_result"]:
            return False
        if "min_result" in p and d < p["min_result"]:
            return False
        if p.get("constraint") == "no_borrow" and (a % 10) < b:
            return False
        if p.get("constraint") == "borrow" and (a % 10) >= b:
            return False
        if p.get("constraint") in ("no_borrow3", "borrow_at_most_1"):
            # 按位统计退位次数（个位、十位、百位）
            borrows = 0
            borrow = 0
            x, y = a, b
            while x > 0 or y > 0:
                dx = (x % 10) - borrow
                if dx < (y % 10):
                    borrows += 1
                    borrow = 1
                else:
                    borrow = 0
                x //= 10
                y //= 10
            if p["constraint"] == "no_borrow3" and borrows > 0:
                return False
            if p["constraint"] == "borrow_at_most_1" and borrows > 1:
                return False
    elif op == "*":
        v = a * b
        if "max_result" in p and v > p["max_result"]:
            return False
        if "min_result" in p and v < p["min_result"]:
            return False
        if p.get("constraint") == "no_carry" and (a % 10) * b >= 10:
            return False
        if p.get("constraint") == "carry" and (a % 10) * b < 10:
            return False
        if p.get("constraint") == "no_carry22" and 10 <= a <= 99 and 10 <= b <= 99:
            # 两位数乘两位数不进位：四个数位乘积都小于 10
            a1, a0 = a // 10, a % 10
            b1, b0 = b // 10, b % 10
            if max(a0 * b0, a1 * b0, a0 * b1, a1 * b1) >= 10:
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


def q_arith3(point_id, rng, p):
    """三数连加/连减/加减混合：按从左往右的顺序算。"""
    ops = p["ops"]
    for _ in range(500):
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        c = sample(rng, p["c"])
        v1 = a + b if ops[0] == "+" else a - b
        v2 = v1 + c if ops[1] == "+" else v1 - c
        if v1 < 0 or v2 < 0:
            continue
        if "max_result" in p and (v1 > p["max_result"] or v2 > p["max_result"]):
            continue
        if "min_result" in p and v2 < p["min_result"]:
            continue
        expr = f"{a}{ops[0]}{b}{ops[1]}{c}"
        return {"point_id": point_id, "kind": "arith",
                "stem": f"{a} {ops[0]} {b} {ops[1]} {c} = （ ）", "answer": v2,
                "verify": {"kind": "arith", "expr": expr}}
    raise ValueError(f"无法采样满足约束的三数运算：{p}")


def q_mul3(point_id, rng, p):
    """三数连乘：a × b × c。"""
    for _ in range(500):
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        c = sample(rng, p["c"])
        v = a * b * c
        if "max_result" in p and v > p["max_result"]:
            continue
        if "min_result" in p and v < p["min_result"]:
            continue
        return {"point_id": point_id, "kind": "arith",
                "stem": f"{a} × {b} × {c} = （ ）", "answer": v,
                "verify": {"kind": "arith", "expr": f"{a}*{b}*{c}"}}
    raise ValueError(f"无法采样满足约束的三数连乘：{p}")


def q_missing(point_id, rng, p):
    """求未知数：采样两个运算数算出得数，把其中一个挖空。
    支持 + - * / 四种运算。"""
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
            # a 是被除数，b 是除数：由除数×商反推，保证整除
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
        if p.get("constraint") == "no_carry" and op == "+" and (a % 10) + b > 9:
            continue
        if p.get("constraint") == "no_borrow" and op == "-" and (a % 10) < b:
            continue
        if p.get("constraint") == "carry" and op == "+" and (a % 10) + b < 10:
            continue
        if p.get("constraint") == "borrow" and op == "-" and (a % 10) >= b:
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
    """数图形个数（三选一/四选一）：题干用图形符号或名称列出，数出目标图形个数。"""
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


def q_clock(point_id, rng, p, as_choice=False):
    """认钟表：按时针、分针的位置读时间。minute 取 0、30 或 5 的倍数。"""
    hour = sample(rng, p["hour"])
    minute = sample(rng, p["minute"])
    ans = fmt_time(hour, minute)
    if minute == 0:
        stem = f"钟面上时针指着 {hour}，分针指着 12，是（ ）时。"
    elif minute == 30:
        stem = f"钟面上时针走过 {hour}，分针指着 6，是（ ）时。"
    else:
        stem = f"钟面上时针走过 {hour}，分针指着 {minute // 5}，是（ ）时（ ）分。"
    if as_choice:
        if minute == 0:
            distractors = [fmt_time((hour + d) % 12 or 12, 0) for d in (1, 2, 11)]
        elif minute == 30:
            distractors = [fmt_time((hour + d) % 12 or 12, 30) for d in (1, 2, 11)]
        else:
            distractors = [fmt_time(hour, (minute + d * 5) % 60) for d in (1, 2, 11)]
        options, correct = make_options(rng, ans, distractors)
        return {"point_id": point_id, "kind": "choice_clock",
                "stem": stem, "options": options, "answer": ans,
                "verify": {"kind": "choice_clock", "hour": hour, "minute": minute,
                           "options": options, "correct": correct}}
    return {"point_id": point_id, "kind": "clock",
            "stem": stem, "answer": ans,
            "verify": {"kind": "clock", "hour": hour, "minute": minute}}


def q_clock_hms(point_id, rng, p):
    """读几时几分几秒：时针走过几时，分针、秒针各指着数字几。"""
    hour = sample(rng, p["hour"])
    minute = sample(rng, p["minute"])
    second = sample(rng, p["second"])
    ans = fmt_hms(hour, minute, second)
    parts = []
    if minute == 0 and second == 0:
        stem = f"钟面上时针指着 {hour}，分针指着 12，秒针指着 12，是（ ）时。"
    else:
        desc = f"时针走过 {hour}"
        desc += f"，分针指着 {minute // 5}" if minute % 5 == 0 else f"，分针在 {minute // 5} 和 {minute // 5 + 1} 之间"
        desc += f"，秒针指着 {second // 5}" if second % 5 == 0 else f"，秒针在 {second // 5} 和 {second // 5 + 1} 之间"
        stem = f"钟面上{desc}，现在是（ ）。"
    return {"point_id": point_id, "kind": "clock_hms",
            "stem": stem, "answer": ans,
            "verify": {"kind": "clock_hms", "hour": hour, "minute": minute, "second": second}}


def q_sequence(point_id, rng, p, as_choice=False):
    """按规律填数：等差数列缺一项。"""
    start = sample(rng, p["start"])
    step = sample(rng, p["step"])
    n = sample(rng, p["n"])
    missing = sample(rng, p["missing"])
    terms = [start + step * i for i in range(n)]
    if any(t < 0 for t in terms):
        raise ValueError(f"数列出现负数：{terms}")
    shown = [str(t) if i != missing else "（ ）" for i, t in enumerate(terms)]
    stem = f"按规律填数：{'，'.join(shown)}"
    ans = terms[missing]
    if as_choice:
        distractors = [ans - step, ans + step, ans + 1, ans - 1]
        distractors = [d for d in distractors if d >= 0 and d != ans]
        options, correct = make_options(rng, ans, distractors[:3])
        return {"point_id": point_id, "kind": "choice_sequence",
                "stem": stem, "options": options, "answer": ans,
                "verify": {"kind": "choice_sequence", "terms": terms, "missing": missing,
                           "options": options, "correct": correct}}
    return {"point_id": point_id, "kind": "sequence",
            "stem": stem, "answer": ans,
            "verify": {"kind": "sequence", "terms": terms, "missing": missing}}


def q_place(point_id, rng, p):
    """位值：千、百、十、个的组成；或由组成写出这个数。"""
    ask = p["ask"]
    if ask == "value":
        th = sample(rng, p.get("thousands", 0))
        h = sample(rng, p.get("hundreds", 0))
        te = sample(rng, p.get("tens", 0))
        o = sample(rng, p.get("ones", 0))
        ans = th * 1000 + h * 100 + te * 10 + o
        parts = []
        if th:
            parts.append(f"{th} 个千")
        if h:
            parts.append(f"{h} 个百")
        if te:
            parts.append(f"{te} 个十")
        if o:
            parts.append(f"{o} 个一")
        stem = f"{'、'.join(parts)}合起来是（ ）。"
        return {"point_id": point_id, "kind": "place",
                "stem": stem, "answer": ans,
                "verify": {"kind": "place", "thousands": th, "hundreds": h,
                           "tens": te, "ones": o, "ask": "value"}}
    num = sample(rng, p["num"])
    labels = {"thousands": ("千", 1000), "hundreds": ("百", 100),
              "tens": ("十", 10), "ones": ("一", 1)}
    label, div = labels[ask]
    if ask == "thousands":
        ans = num // 1000
    elif ask == "hundreds":
        ans = (num // 100) % 10
    elif ask == "tens":
        ans = (num // 10) % 10
    else:
        ans = num % 10
    stem = f"{num} 里面有（ ）个{label}。"
    return {"point_id": point_id, "kind": "place",
            "stem": stem, "answer": ans,
            "verify": {"kind": "place", "num": num, "ask": ask}}


def q_read(point_id, rng, p):
    """读数：阿拉伯数字读作中文。"""
    num = sample(rng, p["num"])
    return {"point_id": point_id, "kind": "read",
            "stem": f"{num} 读作（ ）。", "answer": num_to_zh(num),
            "verify": {"kind": "read", "num": num}}


def q_write(point_id, rng, p):
    """写数：中文读法写作阿拉伯数字。"""
    num = sample(rng, p["num"])
    return {"point_id": point_id, "kind": "write",
            "stem": f"{num_to_zh(num)}写作（ ）。", "answer": str(num),
            "verify": {"kind": "write", "num": num}}


def q_time_convert(point_id, rng, p):
    """时、分、秒换算：秒=1，分=60，时=3600。"""
    rates = {"秒": 1, "分": 60, "时": 3600}
    value = sample(rng, p["value"])
    from_u, to_u = p["from"], p["to"]
    total = value * rates[from_u]
    if total % rates[to_u] != 0:
        raise ValueError(f"换算结果不是整数：{value}{from_u} -> {to_u}")
    ans = total // rates[to_u]
    return {"point_id": point_id, "kind": "time_convert",
            "stem": f"{value} {from_u} = （ ）{to_u}。", "answer": ans,
            "verify": {"kind": "time_convert", "value": value, "from": from_u, "to": to_u}}


def q_elapsed(point_id, rng, p):
    """经过时间/天数：结束时刻减去开始时刻。start/end 为分钟数或天数。"""
    start = sample(rng, p["start"])
    dur = sample(rng, p["dur"])
    end = start + dur
    unit = p.get("unit", "分")
    if unit == "分":
        sh, sm = divmod(start, 60)
        eh, em = divmod(end, 60)
        s_txt = f"{sh} 时" if sm == 0 else f"{sh} 时 {sm} 分"
        e_txt = f"{eh} 时" if em == 0 else f"{eh} 时 {em} 分"
        stem = f"从 {s_txt}到 {e_txt}，经过了（ ）分。"
    else:
        stem = f"从 3 月 {start} 日到 3 月 {end} 日，经过了（ ）天。"
    return {"point_id": point_id, "kind": "elapsed",
            "stem": stem, "answer": dur,
            "verify": {"kind": "elapsed", "start": start, "end": end}}


def q_fraction(point_id, rng, p):
    """分数：value（几分之几）、read（读法）、write（写法）三种模式。"""
    mode = p["mode"]
    for _ in range(200):
        den = sample(rng, p["den"])
        num = sample(rng, p.get("num", 1))
        if num < den:
            break
    else:
        raise ValueError("分数 200 次重采样后分子仍不小于分母")
    if mode == "value":
        if num == 1:
            stem = f"把一个蛋糕平均分成 {den} 份，每份是这个蛋糕的（ ）。"
        else:
            stem = f"把一张纸平均分成 {den} 份，取其中的 {num} 份，是这张纸的（ ）。"
        ans = f"{num}/{den}"
    elif mode == "read":
        stem = f"{num}/{den} 读作（ ）。"
        ans = f"{num_to_zh(den)}分之{num_to_zh(num)}"
    elif mode == "write":
        reading = f"{num_to_zh(den)}分之{num_to_zh(num)}"
        stem = f"{reading}写作（ ）。"
        ans = f"{num}/{den}"
    else:
        raise ValueError(f"未知分数模式：{mode}")
    return {"point_id": point_id, "kind": "fraction",
            "stem": stem, "answer": ans,
            "verify": {"kind": "fraction", "num": num, "den": den, "mode": mode}}


def q_frac_compare(point_id, rng, p, as_choice=False):
    """分数比大小：同分母比分子，或同分子比分母。"""
    n1 = sample(rng, p["n1"])
    d1 = sample(rng, p["d1"])
    n2 = sample(rng, p["n2"])
    d2 = sample(rng, p["d2"])
    left, right = n1 * d2, n2 * d1
    ans = ">" if left > right else ("<" if left < right else "=")
    stem = f"在○里填上＞、＜或＝：{n1}/{d1} ○ {n2}/{d2}"
    if as_choice:
        options, correct = make_options(rng, ans, [">", "<", "="])
        return {"point_id": point_id, "kind": "choice_frac_compare",
                "stem": stem, "options": options, "answer": ans,
                "verify": {"kind": "choice_frac_compare", "n1": n1, "d1": d1,
                           "n2": n2, "d2": d2, "options": options, "correct": correct}}
    return {"point_id": point_id, "kind": "frac_compare",
            "stem": stem, "answer": ans,
            "verify": {"kind": "frac_compare", "n1": n1, "d1": d1, "n2": n2, "d2": d2}}


def q_frac_arith(point_id, rng, p):
    """同分母分数的加减法：分母不变，分子相加减。"""
    for _ in range(200):
        den = sample(rng, p["den"])
        n1 = sample(rng, p["n1"])
        n2 = sample(rng, p["n2"])
        op = p["op"]
        if n1 >= den or n2 >= den:
            continue
        if op == "+":
            res = n1 + n2
            if res >= den:
                continue
        else:
            if n1 <= n2:
                continue
            res = n1 - n2
        op_sym = "+" if op == "+" else "-"
        return {"point_id": point_id, "kind": "frac_arith",
                "stem": f"{n1}/{den} {op_sym} {n2}/{den} = （ ）", "answer": f"{res}/{den}",
                "verify": {"kind": "frac_arith", "n1": n1, "n2": n2, "den": den, "op": op}}
    raise ValueError("同分母分数加减法 200 次重采样后仍无合法组合")


def q_unit_convert(point_id, rng, p):
    """通用单位换算：长度（毫米为基准）、质量（克为基准）、面积（平方厘米为基准）。"""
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


def q_hour24(point_id, rng, p):
    """12 时计时法转 24 时计时法：下午、晚上加 12，上午不变。"""
    hour = sample(rng, p["hour"])
    minute = sample(rng, p.get("minute", 0))
    period = sample(rng, p["period"])
    # 下午/晚上 1~11 时加 12；12 时本身就是 12 时，不加
    h2 = hour + 12 if period in ("下午", "晚上") and hour != 12 else hour
    if minute == 0:
        stem = f"{period} {hour} 时，用 24 时计时法表示是（ ）时。"
        ans = f"{h2}时"
    else:
        stem = f"{period} {hour} 时 {minute} 分，用 24 时计时法表示是（ ）时（ ）分。"
        ans = f"{h2}时{minute}分"
    return {"point_id": point_id, "kind": "hour24",
            "stem": stem, "answer": ans,
            "verify": {"kind": "hour24", "hour": hour, "minute": minute, "period": period}}


def q_hour12(point_id, rng, p):
    """24 时计时法转 12 时计时法：13～23 时为下午或晚上。"""
    hour = sample(rng, p["hour"])
    minute = sample(rng, p.get("minute", 0))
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
        stem = f"{hour} 时用 12 时计时法表示是（ ）。"
        ans = f"{period}{h2}时"
    else:
        stem = f"{hour} 时 {minute} 分用 12 时计时法表示是（ ）。"
        ans = f"{period}{h2}时{minute}分"
    return {"point_id": point_id, "kind": "hour12",
            "stem": stem, "answer": ans,
            "verify": {"kind": "hour12", "hour": hour, "minute": minute}}


def q_month_days(point_id, rng, p):
    """某年某月有几天：平年 2 月 28 天，闰年 2 月 29 天。"""
    year = sample(rng, p["year"])
    month = sample(rng, p["month"])
    leap = (year % 4 == 0 and year % 100 != 0) or year % 400 == 0
    days = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1]
    return {"point_id": point_id, "kind": "month_days",
            "stem": f"{year} 年 {month} 月有（ ）天。", "answer": days,
            "verify": {"kind": "month_days", "year": year, "month": month}}


def q_decimal_read(point_id, rng, p):
    """小数的读法：整数部分按整数读，小数部分按数字依次读。"""
    tenths = sample(rng, p["tenths"])
    value = tenths_str(tenths)
    return {"point_id": point_id, "kind": "decimal_read",
            "stem": f"{value} 读作（ ）。", "answer": decimal_to_zh(value),
            "verify": {"kind": "decimal_read", "value": value}}


def q_decimal_write(point_id, rng, p):
    """小数的写法：中文读法写作阿拉伯数字。"""
    tenths = sample(rng, p["tenths"])
    value = tenths_str(tenths)
    reading = decimal_to_zh(value)
    return {"point_id": point_id, "kind": "decimal_write",
            "stem": f"{reading}写作（ ）。", "answer": value,
            "verify": {"kind": "decimal_write", "value": value, "reading": reading}}


def q_decimal_arith(point_id, rng, p):
    """一位小数的加减法：用十分之几为单位的整数运算，避免浮点误差。"""
    op = p["op"]
    a_t = sample(rng, p["a"])
    b_t = sample(rng, p["b"])
    if op == "+":
        total_t = a_t + b_t
    else:
        if a_t < b_t:
            a_t, b_t = b_t, a_t
        total_t = a_t - b_t
    if "max_result" in p and total_t > p["max_result"]:
        raise ValueError(f"小数运算结果超限：{p}")
    a_s, b_s = tenths_str(a_t), tenths_str(b_t)
    ans = tenths_str(total_t)
    return {"point_id": point_id, "kind": "decimal_arith",
            "stem": f"{a_s} {op} {b_s} = （ ）", "answer": ans,
            "verify": {"kind": "decimal_arith", "a": a_s, "b": b_s, "op": op}}


def q_dec_compare(point_id, rng, p, as_choice=False):
    """小数的大小比较：按十分之几为单位的整数比较。"""
    a_t = sample(rng, p["a"])
    b_t = sample(rng, p["b"])
    if a_t == b_t and rng.random() < 0.75:
        b_t = a_t + rng.choice([-1, 1])
        if b_t < 0:
            b_t = a_t + 1
    a_s, b_s = tenths_str(a_t), tenths_str(b_t)
    ans = ">" if a_t > b_t else ("<" if a_t < b_t else "=")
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


def q_table(point_id, rng, p):
    """复式统计表读数：题干自带表格文字，答案为表中某一格的数。"""
    return {"point_id": point_id, "kind": "table",
            "stem": p["stem"], "answer": p["cells"][p["ask"]],
            "verify": {"kind": "table", "cells": p["cells"], "ask": p["ask"]}}


_OPPOSITE = {"东": "西", "西": "东", "南": "北", "北": "南",
             "东北": "西南", "西南": "东北", "东南": "西北", "西北": "东南"}
_LEFT = {"东": "北", "北": "西", "西": "南", "南": "东"}
_RIGHT = {"东": "南", "南": "西", "西": "北", "北": "东"}


def q_direction(point_id, rng, p):
    """位置与方向：相对方向（东对西、南对北），或面向某方向时的左/右。"""
    rel = p["rel"]
    facing = sample(rng, p["facing"])
    if rel == "opposite":
        ans = _OPPOSITE[facing]
        stem = f"小红家在学校的{facing}面，学校在小红家的（ ）面。"
    elif rel == "left":
        ans = _LEFT[facing]
        stem = f"面向{facing}站着，左面是（ ）面。"
    elif rel == "right":
        ans = _RIGHT[facing]
        stem = f"面向{facing}站着，右面是（ ）面。"
    else:
        raise ValueError(f"未知方向关系：{rel}")
    return {"point_id": point_id, "kind": "direction",
            "stem": stem, "answer": ans,
            "verify": {"kind": "direction", "rel": rel, "facing": facing}}


def q_comb(point_id, rng, p):
    """组合计数：n 支球队每两支踢一场，共 n×(n-1)÷2 场。"""
    n = sample(rng, p["n"])
    ans = n * (n - 1) // 2
    stem = p["stem"].format(n=n)
    return {"point_id": point_id, "kind": "comb",
            "stem": stem, "answer": ans,
            "verify": {"kind": "comb", "n": n}}


def q_word(point_id, rng, p):
    """应用题：题干是文字叙述，验算依据是背后的算式。
    支持 + - * / area perim 六种模板族。"""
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
    if op == "area":
        for _ in range(500):
            a = sample(rng, p["a"])
            b = sample(rng, p["b"])
            if p["tpl"] in ("area_square", "perim_square"):
                b = a
            if "max_result" in p and a * b > p["max_result"]:
                continue
            stem = rng.choice(templates).format(a=a, b=b)
            return {"point_id": point_id, "kind": "arith",
                    "stem": stem, "answer": a * b,
                    "verify": {"kind": "arith", "expr": f"{a}*{b}"}}
        raise ValueError(f"无法采样面积应用题：{p}")
    if op == "perim":
        for _ in range(500):
            a = sample(rng, p["a"])
            b = sample(rng, p["b"])
            if p["tpl"] in ("area_square", "perim_square"):
                b = a
            if "max_result" in p and (a + b) * 2 > p["max_result"]:
                continue
            stem = rng.choice(templates).format(a=a, b=b)
            return {"point_id": point_id, "kind": "arith",
                    "stem": stem, "answer": (a + b) * 2,
                    "verify": {"kind": "arith", "expr": f"({a}+{b})*2"}}
        raise ValueError(f"无法采样周长应用题：{p}")
    # + / - 应用题：沿用加减法采样
    a, b = _sample_pair(rng, {**p, "op": op})
    stem = rng.choice(templates).format(a=a, b=b)
    ans = a + b if op == "+" else a - b
    return {"point_id": point_id, "kind": "arith",
            "stem": stem, "answer": ans,
            "verify": {"kind": "arith", "expr": f"{a}{op}{b}"}}


# ---------------------------------------------------------------------------
# 知识点目录（原创编写）
# 字段：id / name / grade / volume / unit / description / prerequisites
# 编号按学习顺序排列；先修边只指向编号更小的知识点（保证无环）。
# ---------------------------------------------------------------------------

POINTS_SHANG = [
    # ---- 时、分、秒 ----
    {"id": "own_g3_001", "name": "认识钟面（时针、分针、秒针）", "grade": 3, "volume": "上", "unit": "时、分、秒",
     "description": "认识钟面：钟面上有 12 个大格、60 个小格；时针走 1 大格是 1 时，分针走 1 小格是 1 分，秒针走 1 小格是 1 秒。",
     "prerequisites": []},
    {"id": "own_g3_002", "name": "认识几时几分", "grade": 3, "volume": "上", "unit": "时、分、秒",
     "description": "会读钟面上的时间：时针走过几就是几时，分针指着几就是几分，1 时等于 60 分。",
     "prerequisites": ["own_g3_001"]},
    {"id": "own_g3_003", "name": "认识几时几分几秒", "grade": 3, "volume": "上", "unit": "时、分、秒",
     "description": "会读带秒的钟面时间：秒针走 1 小格是 1 秒，走 1 圈是 60 秒，1 分等于 60 秒。",
     "prerequisites": ["own_g3_002"]},
    {"id": "own_g3_004", "name": "时、分、秒的换算", "grade": 3, "volume": "上", "unit": "时、分、秒",
     "description": "知道 1 时等于 60 分、1 分等于 60 秒，会在时、分、秒之间换算。",
     "prerequisites": ["own_g3_002"]},
    {"id": "own_g3_005", "name": "经过时间的计算", "grade": 3, "volume": "上", "unit": "时、分、秒",
     "description": "会算经过的时间：用结束时刻减去开始时刻，结果用几时几分或几分表示。",
     "prerequisites": ["own_g3_002", "own_g3_004"]},
    # ---- 万以内的加法和减法（一） ----
    {"id": "own_g3_006", "name": "两位数加两位数（口算）", "grade": 3, "volume": "上", "unit": "万以内的加法和减法（一）",
     "description": "口算两位数加两位数：把第二个加数拆成整十数和一位数，先加整十数再加一位数。",
     "prerequisites": []},
    {"id": "own_g3_007", "name": "两位数减两位数（口算）", "grade": 3, "volume": "上", "unit": "万以内的加法和减法（一）",
     "description": "口算两位数减两位数：把减数拆成整十数和一位数，先减整十数再减一位数。",
     "prerequisites": ["own_g3_006"]},
    {"id": "own_g3_008", "name": "几百几十加减几百几十", "grade": 3, "volume": "上", "unit": "万以内的加法和减法（一）",
     "description": "口算几百几十加减几百几十：先把它们看成几个十，再按整十数加减的方法算。",
     "prerequisites": ["own_g3_006", "own_g3_007"]},
    {"id": "own_g3_009", "name": "估算", "grade": 3, "volume": "上", "unit": "万以内的加法和减法（一）",
     "description": "会用估算估计和与差的大致范围：把数看成与它接近的整百数或整十数再算。",
     "prerequisites": ["own_g3_008"]},
    {"id": "own_g3_010", "name": "万以内加减法的应用", "grade": 3, "volume": "上", "unit": "万以内的加法和减法（一）",
     "description": "用万以内的加减法和估算解决实际问题，先估计再精算，判断答案是否合理。",
     "prerequisites": ["own_g3_008", "own_g3_009"]},
    # ---- 测量 ----
    {"id": "own_g3_011", "name": "认识毫米", "grade": 3, "volume": "上", "unit": "测量",
     "description": "认识毫米：尺子上 1 厘米中间有 10 个小格，每小格的长度是 1 毫米，1 厘米等于 10 毫米。",
     "prerequisites": []},
    {"id": "own_g3_012", "name": "认识分米", "grade": 3, "volume": "上", "unit": "测量",
     "description": "认识分米：10 厘米是 1 分米，1 米等于 10 分米，会用分米量物体的长度。",
     "prerequisites": ["own_g3_011"]},
    {"id": "own_g3_013", "name": "千米的认识", "grade": 3, "volume": "上", "unit": "测量",
     "description": "认识千米：计量比较长的路程用千米作单位，1 千米等于 1000 米。",
     "prerequisites": ["own_g3_012"]},
    {"id": "own_g3_014", "name": "长度单位的换算", "grade": 3, "volume": "上", "unit": "测量",
     "description": "会在千米、米、分米、厘米、毫米之间换算：相邻两个长度单位之间的进率是 10，米和千米之间是 1000。",
     "prerequisites": ["own_g3_011", "own_g3_012", "own_g3_013"]},
    {"id": "own_g3_015", "name": "认识吨", "grade": 3, "volume": "上", "unit": "测量",
     "description": "认识吨：计量比较重的物体用吨作单位，1 吨等于 1000 千克。",
     "prerequisites": []},
    {"id": "own_g3_016", "name": "质量单位的换算", "grade": 3, "volume": "上", "unit": "测量",
     "description": "会在吨、千克、克之间换算：1 吨等于 1000 千克，1 千克等于 1000 克。",
     "prerequisites": ["own_g3_015"]},
    # ---- 万以内的加法和减法（二） ----
    {"id": "own_g3_017", "name": "三位数加三位数（不进位和一次进位）", "grade": 3, "volume": "上", "unit": "万以内的加法和减法（二）",
     "description": "笔算三位数加三位数：相同数位对齐，从个位加起，哪一位满十就向上一位进一。",
     "prerequisites": ["own_g3_008"]},
    {"id": "own_g3_018", "name": "三位数加三位数（连续进位）", "grade": 3, "volume": "上", "unit": "万以内的加法和减法（二）",
     "description": "笔算连续进位的三位数加法：个位、十位都满十时，每一位都要向上一位进一。",
     "prerequisites": ["own_g3_017"]},
    {"id": "own_g3_019", "name": "三位数减三位数（不退位和一次退位）", "grade": 3, "volume": "上", "unit": "万以内的加法和减法（二）",
     "description": "笔算三位数减三位数：相同数位对齐，从个位减起，哪一位不够减就从上一位退一当十。",
     "prerequisites": ["own_g3_008"]},
    {"id": "own_g3_020", "name": "三位数减三位数（连续退位）", "grade": 3, "volume": "上", "unit": "万以内的加法和减法（二）",
     "description": "笔算连续退位的三位数减法：个位、十位都不够减时，每一位都要从上一位退一。",
     "prerequisites": ["own_g3_019"]},
    {"id": "own_g3_021", "name": "加减法的验算", "grade": 3, "volume": "上", "unit": "万以内的加法和减法（二）",
     "description": "会用加法验算减法、用减法验算加法，检查计算结果是否正确。",
     "prerequisites": ["own_g3_017", "own_g3_020"]},
    # ---- 倍的认识 ----
    {"id": "own_g3_022", "name": "认识倍", "grade": 3, "volume": "上", "unit": "倍的认识",
     "description": "认识倍：把一个数量看成 1 份，另一个数量有这样的几份，就是它的几倍。",
     "prerequisites": []},
    {"id": "own_g3_023", "name": "求一个数是另一个数的几倍", "grade": 3, "volume": "上", "unit": "倍的认识",
     "description": "求一个数是另一个数的几倍，用除法算：大数除以小数。",
     "prerequisites": ["own_g3_022"]},
    {"id": "own_g3_024", "name": "求一个数的几倍是多少", "grade": 3, "volume": "上", "unit": "倍的认识",
     "description": "求一个数的几倍是多少，用乘法算：这个数乘倍数。",
     "prerequisites": ["own_g3_022"]},
    {"id": "own_g3_025", "name": "倍的应用", "grade": 3, "volume": "上", "unit": "倍的认识",
     "description": "用倍的知识解决实际问题：先找准 1 份是多少，再算几份是多少或求倍数。",
     "prerequisites": ["own_g3_023", "own_g3_024"]},
    # ---- 多位数乘一位数 ----
    {"id": "own_g3_026", "name": "整十、整百数乘一位数（口算）", "grade": 3, "volume": "上", "unit": "多位数乘一位数",
     "description": "口算整十、整百数乘一位数：先按表内乘法算，再在得数后面添上相应个数的 0。",
     "prerequisites": ["own_g3_024"]},
    {"id": "own_g3_027", "name": "两位数乘一位数（不进位）", "grade": 3, "volume": "上", "unit": "多位数乘一位数",
     "description": "笔算两位数乘一位数（不进位）：用一位数分别去乘两位数的个位和十位，再把得数加起来。",
     "prerequisites": ["own_g3_026"]},
    {"id": "own_g3_028", "name": "两位数乘一位数（进位）", "grade": 3, "volume": "上", "unit": "多位数乘一位数",
     "description": "笔算两位数乘一位数（进位）：个位乘得的数满十要向十位进，十位相乘后再加上进上来的数。",
     "prerequisites": ["own_g3_027"]},
    {"id": "own_g3_029", "name": "三位数乘一位数", "grade": 3, "volume": "上", "unit": "多位数乘一位数",
     "description": "笔算三位数乘一位数：从个位起，用一位数依次去乘三位数的每一位，哪一位满十就向前一位进。",
     "prerequisites": ["own_g3_028"]},
    {"id": "own_g3_030", "name": "因数中间或末尾有 0 的乘法", "grade": 3, "volume": "上", "unit": "多位数乘一位数",
     "description": "因数中间有 0 时，0 也要参与乘法计算；因数末尾有 0 时，先算 0 前面的数，再添 0。",
     "prerequisites": ["own_g3_029"]},
    {"id": "own_g3_031", "name": "乘法的估算与应用", "grade": 3, "volume": "上", "unit": "多位数乘一位数",
     "description": "会用估算判断乘法得数的大致范围，并用乘法解决够不够、买几件等实际问题。",
     "prerequisites": ["own_g3_026", "own_g3_030"]},
    # ---- 长方形和正方形 ----
    {"id": "own_g3_032", "name": "认识四边形", "grade": 3, "volume": "上", "unit": "长方形和正方形",
     "description": "认识四边形：由四条线段围成的封闭图形，有四个角；长方形、正方形、平行四边形都是四边形。",
     "prerequisites": []},
    {"id": "own_g3_033", "name": "认识长方形", "grade": 3, "volume": "上", "unit": "长方形和正方形",
     "description": "认识长方形：对边相等，四个角都是直角；长边叫长，短边叫宽。",
     "prerequisites": ["own_g3_032"]},
    {"id": "own_g3_034", "name": "认识正方形", "grade": 3, "volume": "上", "unit": "长方形和正方形",
     "description": "认识正方形：四条边都相等，四个角都是直角；正方形是特殊的长方形。",
     "prerequisites": ["own_g3_032", "own_g3_033"]},
    {"id": "own_g3_035", "name": "长方形的周长", "grade": 3, "volume": "上", "unit": "长方形和正方形",
     "description": "长方形的周长等于（长＋宽）×2，先把长和宽加起来，再乘 2。",
     "prerequisites": ["own_g3_033"]},
    {"id": "own_g3_036", "name": "正方形的周长", "grade": 3, "volume": "上", "unit": "长方形和正方形",
     "description": "正方形的周长等于边长×4，四条边一样长，把一条边的长度乘 4。",
     "prerequisites": ["own_g3_034", "own_g3_035"]},
    # ---- 分数的初步认识 ----
    {"id": "own_g3_037", "name": "认识几分之一", "grade": 3, "volume": "上", "unit": "分数的初步认识",
     "description": "认识几分之一：把一个物体平均分成几份，每份就是它的几分之一，如 1/2、1/3、1/4。",
     "prerequisites": []},
    {"id": "own_g3_038", "name": "认识几分之几", "grade": 3, "volume": "上", "unit": "分数的初步认识",
     "description": "认识几分之几：把一个物体平均分成几份，取其中的几份就是几分之几，如 2/3、3/4；分子是几就表示取了几份。",
     "prerequisites": ["own_g3_037"]},
    {"id": "own_g3_039", "name": "分数的大小比较", "grade": 3, "volume": "上", "unit": "分数的初步认识",
     "description": "比较分数的大小：分母相同比分子，分子大分数就大；分子相同比分母，分母小分数反而大。",
     "prerequisites": ["own_g3_037", "own_g3_038"]},
    {"id": "own_g3_040", "name": "同分母分数的加减法", "grade": 3, "volume": "上", "unit": "分数的初步认识",
     "description": "同分母分数相加减：分母不变，分子相加减；1 可以看成和分母相同的分数。",
     "prerequisites": ["own_g3_038"]},
    {"id": "own_g3_041", "name": "分数的应用（1 减几分之几）", "grade": 3, "volume": "上", "unit": "分数的初步认识",
     "description": "用分数解决实际问题：把整体看成 1，1 减几分之几就是剩下的几分之几。",
     "prerequisites": ["own_g3_040"]},
    # ---- 数学广角——集合 ----
    {"id": "own_g3_042", "name": "集合的含义（重叠部分）", "grade": 3, "volume": "上", "unit": "数学广角——集合",
     "description": "认识集合：既属于这一组又属于那一组的物体，放在两组重叠的部分，只算一次。",
     "prerequisites": []},
    {"id": "own_g3_043", "name": "集合的应用（求总数）", "grade": 3, "volume": "上", "unit": "数学广角——集合",
     "description": "求两组一共的人数：两组人数相加，再减去重叠部分的人数。",
     "prerequisites": ["own_g3_042"]},
]

POINTS_XIA = [
    # ---- 位置与方向（一） ----
    {"id": "own_g3_044", "name": "认识东、南、西、北", "grade": 3, "volume": "下", "unit": "位置与方向（一）",
     "description": "认识东、南、西、北四个方向：东和西相对，南和北相对；早晨太阳升起的方向是东。",
     "prerequisites": []},
    {"id": "own_g3_045", "name": "认识东北、东南、西北、西南", "grade": 3, "volume": "下", "unit": "位置与方向（一）",
     "description": "认识东北、东南、西北、西南四个方向：东北和西南相对，东南和西北相对。",
     "prerequisites": ["own_g3_044"]},
    {"id": "own_g3_046", "name": "看路线图", "grade": 3, "volume": "下", "unit": "位置与方向（一）",
     "description": "会看简单的路线图：先确定方向，再说出先向哪走、再向哪走、走到哪里。",
     "prerequisites": ["own_g3_044", "own_g3_045"]},
    {"id": "own_g3_047", "name": "描述位置与方向", "grade": 3, "volume": "下", "unit": "位置与方向（一）",
     "description": "会用方向描述物体的位置：说清楚参照物和方向，如小明家在学校的东面。",
     "prerequisites": ["own_g3_046"]},
    # ---- 除数是一位数的除法 ----
    {"id": "own_g3_048", "name": "口算除法（整十、整百数除以一位数）", "grade": 3, "volume": "下", "unit": "除数是一位数的除法",
     "description": "口算整十、整百数除以一位数：先按表内除法算，再在商的后面添上相应个数的 0。",
     "prerequisites": ["own_g3_028"]},
    {"id": "own_g3_049", "name": "两位数除以一位数", "grade": 3, "volume": "下", "unit": "除数是一位数的除法",
     "description": "笔算两位数除以一位数：从十位除起，十位有余数就和个位合起来再除。",
     "prerequisites": ["own_g3_048"]},
    {"id": "own_g3_050", "name": "三位数除以一位数", "grade": 3, "volume": "下", "unit": "除数是一位数的除法",
     "description": "笔算三位数除以一位数：从百位除起，哪一位不够除就和下一位合起来再除。",
     "prerequisites": ["own_g3_049"]},
    {"id": "own_g3_051", "name": "商中间或末尾有 0 的除法", "grade": 3, "volume": "下", "unit": "除数是一位数的除法",
     "description": "商中间或末尾有 0 的除法：哪一位不够商 1 就在那一位商 0 占位。",
     "prerequisites": ["own_g3_050"]},
    {"id": "own_g3_052", "name": "除法的验算", "grade": 3, "volume": "下", "unit": "除数是一位数的除法",
     "description": "会用商乘除数验算除法：没有余数时商乘除数等于被除数。",
     "prerequisites": ["own_g3_048", "own_g3_051"]},
    {"id": "own_g3_053", "name": "除法的应用", "grade": 3, "volume": "下", "unit": "除数是一位数的除法",
     "description": "用除法解决平均分、包含除等实际问题，判断商够不够、要不要进一。",
     "prerequisites": ["own_g3_052"]},
    # ---- 复式统计表 ----
    {"id": "own_g3_054", "name": "认识复式统计表", "grade": 3, "volume": "下", "unit": "复式统计表",
     "description": "认识复式统计表：一张表里同时记录两个或两个以上项目的数据，表头分成项目、类别等几部分。",
     "prerequisites": []},
    {"id": "own_g3_055", "name": "复式统计表的填写", "grade": 3, "volume": "下", "unit": "复式统计表",
     "description": "会把两张单式统计表合成一张复式统计表，按行和列把数据填到对应的格子里。",
     "prerequisites": ["own_g3_054"]},
    {"id": "own_g3_056", "name": "从复式统计表中获取信息", "grade": 3, "volume": "下", "unit": "复式统计表",
     "description": "会从复式统计表里找出某一行或某一列的数，并比较、计算，得出结论。",
     "prerequisites": ["own_g3_055"]},
    # ---- 两位数乘两位数 ----
    {"id": "own_g3_057", "name": "两位数乘整十数（口算）", "grade": 3, "volume": "下", "unit": "两位数乘两位数",
     "description": "口算两位数乘整十数：先按两位数乘一位数算，再在得数后面添一个 0。",
     "prerequisites": ["own_g3_026"]},
    {"id": "own_g3_058", "name": "两位数乘两位数（不进位）", "grade": 3, "volume": "下", "unit": "两位数乘两位数",
     "description": "笔算两位数乘两位数（不进位）：先用第二个因数的个位去乘，再用十位去乘，最后把两次的得数加起来。",
     "prerequisites": ["own_g3_057"]},
    {"id": "own_g3_059", "name": "两位数乘两位数（进位）", "grade": 3, "volume": "下", "unit": "两位数乘两位数",
     "description": "笔算两位数乘两位数（进位）：每一步乘得的数满十要向前一位进，进上来的数不要忘记加。",
     "prerequisites": ["own_g3_058"]},
    {"id": "own_g3_060", "name": "乘法的验算", "grade": 3, "volume": "下", "unit": "两位数乘两位数",
     "description": "会用交换两个因数的位置再算一遍的方法验算乘法，两次得数应该相同。",
     "prerequisites": ["own_g3_058", "own_g3_059"]},
    {"id": "own_g3_061", "name": "连乘与乘法的应用", "grade": 3, "volume": "下", "unit": "两位数乘两位数",
     "description": "会用连乘解决实际问题：先算出中间量，再用乘法算出总数。",
     "prerequisites": ["own_g3_059", "own_g3_060"]},
    # ---- 面积 ----
    {"id": "own_g3_062", "name": "认识面积", "grade": 3, "volume": "下", "unit": "面积",
     "description": "认识面积：物体表面或封闭图形的大小就是它的面积；比较面积可以用重叠、数格子等方法。",
     "prerequisites": ["own_g3_035"]},
    {"id": "own_g3_063", "name": "面积单位（平方厘米、平方分米、平方米）", "grade": 3, "volume": "下", "unit": "面积",
     "description": "认识面积单位：边长 1 厘米的正方形面积是 1 平方厘米，边长 1 分米是 1 平方分米，边长 1 米是 1 平方米。",
     "prerequisites": ["own_g3_062"]},
    {"id": "own_g3_064", "name": "面积单位的换算", "grade": 3, "volume": "下", "unit": "面积",
     "description": "会在平方米、平方分米、平方厘米之间换算：1 平方米等于 100 平方分米，1 平方分米等于 100 平方厘米。",
     "prerequisites": ["own_g3_063"]},
    {"id": "own_g3_065", "name": "长方形的面积", "grade": 3, "volume": "下", "unit": "面积",
     "description": "长方形的面积等于长乘宽，数一数长边有几个单位长度、宽边有几个单位长度，相乘就是面积。",
     "prerequisites": ["own_g3_035", "own_g3_063"]},
    {"id": "own_g3_066", "name": "正方形的面积", "grade": 3, "volume": "下", "unit": "面积",
     "description": "正方形的面积等于边长乘边长，四条边一样长，用一条边的长度乘它自己。",
     "prerequisites": ["own_g3_036", "own_g3_065"]},
    {"id": "own_g3_067", "name": "面积的应用", "grade": 3, "volume": "下", "unit": "面积",
     "description": "用面积知识解决铺地砖、做窗帘、粉刷墙面等实际问题，注意单位要统一。",
     "prerequisites": ["own_g3_065", "own_g3_066"]},
    # ---- 年、月、日 ----
    {"id": "own_g3_068", "name": "认识年、月、日", "grade": 3, "volume": "下", "unit": "年、月、日",
     "description": "认识年、月、日：一年有 12 个月，大月 31 天，小月 30 天，2 月有 28 天或 29 天。",
     "prerequisites": ["own_g3_005"]},
    {"id": "own_g3_069", "name": "平年和闰年", "grade": 3, "volume": "下", "unit": "年、月、日",
     "description": "认识平年和闰年：公历年份除以 4，没有余数的一般是闰年，闰年 2 月有 29 天，全年 366 天。",
     "prerequisites": ["own_g3_068"]},
    {"id": "own_g3_070", "name": "24 时计时法", "grade": 3, "volume": "下", "unit": "年、月、日",
     "description": "认识 24 时计时法：下午 1 时是 13 时，晚上 8 时是 20 时；12 时计时法和 24 时计时法可以互相转换。",
     "prerequisites": ["own_g3_002", "own_g3_068"]},
    {"id": "own_g3_071", "name": "经过时间的计算（日）", "grade": 3, "volume": "下", "unit": "年、月、日",
     "description": "会算跨天经过的时间：先算到 24 时，再加上第二天的时间；也会算经过了多少天。",
     "prerequisites": ["own_g3_005", "own_g3_070"]},
    {"id": "own_g3_072", "name": "年、月、日 的应用", "grade": 3, "volume": "下", "unit": "年、月、日",
     "description": "用年、月、日的知识解决生日、节假日、经过天数等实际问题。",
     "prerequisites": ["own_g3_069", "own_g3_071"]},
    # ---- 小数的初步认识 ----
    {"id": "own_g3_073", "name": "认识小数", "grade": 3, "volume": "下", "unit": "小数的初步认识",
     "description": "认识小数：小数由整数部分、小数点和小数部分组成，如 0.5、3.5；小数和分数有联系，十分之几就是零点几。",
     "prerequisites": ["own_g3_038"]},
    {"id": "own_g3_074", "name": "小数的读法与写法", "grade": 3, "volume": "下", "unit": "小数的初步认识",
     "description": "会读、会写一位小数：整数部分按整数的读法读，小数部分按数字依次读出。",
     "prerequisites": ["own_g3_073"]},
    {"id": "own_g3_075", "name": "小数的大小比较", "grade": 3, "volume": "下", "unit": "小数的初步认识",
     "description": "比较一位小数的大小：先比整数部分，整数部分相同再比小数部分。",
     "prerequisites": ["own_g3_074"]},
    {"id": "own_g3_076", "name": "一位小数的加减法", "grade": 3, "volume": "下", "unit": "小数的初步认识",
     "description": "会算一位小数的加减法：小数点对齐，也就是相同数位对齐，再按整数加减法的方法算。",
     "prerequisites": ["own_g3_074"]},
    {"id": "own_g3_077", "name": "小数的应用", "grade": 3, "volume": "下", "unit": "小数的初步认识",
     "description": "用小数解决购物、测量等实际问题：先把单位换成元或米，再列式计算。",
     "prerequisites": ["own_g3_076"]},
    # ---- 数学广角——搭配（二） ----
    {"id": "own_g3_078", "name": "简单的排列", "grade": 3, "volume": "下", "unit": "数学广角——搭配（二）",
     "description": "简单的排列：用几个不同的数字组成两位数，十位和个位不能重复，有顺序要求。",
     "prerequisites": ["own_g3_057"]},
    {"id": "own_g3_079", "name": "简单的组合（搭配）", "grade": 3, "volume": "下", "unit": "数学广角——搭配（二）",
     "description": "简单的组合：几件上衣和几条裤子的搭配数用乘法算；每两支球队踢一场用连加或乘法算。",
     "prerequisites": ["own_g3_078"]},
]

POINTS = POINTS_SHANG + POINTS_XIA
POINTS_BY_ID = {p["id"]: p for p in POINTS}


# ---------------------------------------------------------------------------
# 出题规格：每点 4 道。格式为 (kind, params)，由 BUILDERS 分发。
# kind 清单：arith / mul / div / arith3 / missing / compare / choice_compare /
# choice / choice_count / clock / choice_clock / clock_hms / sequence /
# choice_sequence / place / read / write / time_convert / elapsed / fraction /
# frac_compare / choice_frac_compare / unit_convert / hour24 / hour12 /
# month_days / decimal_read / decimal_write / decimal_arith / dec_compare /
# choice_dec_compare / table / direction / comb / word
# ---------------------------------------------------------------------------

LENGTH_MM = {"千米": 1000000, "米": 1000, "分米": 100, "厘米": 10, "毫米": 1}
MASS_G = {"吨": 1000000, "千克": 1000, "克": 1}
AREA_CM2 = {"平方米": 10000, "平方分米": 100, "平方厘米": 1}

SPECS_SHANG = {
    "own_g3_001": [
        ("choice", {"stem": "钟面上有（ ）个大格。", "correct": 12, "distractors": [10, 11, 13], "rule": "钟面上有 12 个大格。"}),
        ("choice", {"stem": "钟面上有（ ）个小格。", "correct": 60, "distractors": [50, 55, 65], "rule": "钟面上有 60 个小格。"}),
        ("choice", {"stem": "分针走 1 小格是（ ）分。", "correct": 1, "distractors": [5, 60, 12], "rule": "分针走 1 小格是 1 分。"}),
        ("choice", {"stem": "秒针走 1 圈是（ ）秒。", "correct": 60, "distractors": [12, 30, 100], "rule": "秒针走 1 圈是 60 秒，也就是 1 分。"}),
    ],
    "own_g3_002": [
        ("clock", {"hour": (1, 12), "minute": 0}),
        ("clock", {"hour": (1, 12), "minute": 30}),
        ("clock", {"hour": (1, 12), "minute": [5, 10, 15, 20, 25, 35, 40, 45, 50, 55]}),
        ("choice_clock", {"hour": (1, 12), "minute": [5, 10, 15, 20, 25, 35, 40, 45, 50, 55]}),
    ],
    "own_g3_003": [
        ("clock_hms", {"hour": (1, 12), "minute": [0, 5, 10, 15, 20, 25, 30], "second": [0, 5, 10, 15, 20, 25, 30]}),
        ("clock_hms", {"hour": (1, 12), "minute": [30, 35, 40, 45, 50, 55], "second": [30, 35, 40, 45, 50, 55]}),
        ("choice", {"stem": "秒针走 1 小格是（ ）秒。", "correct": 1, "distractors": [5, 60, 12], "rule": "秒针走 1 小格是 1 秒。"}),
        ("choice", {"stem": "分针走 1 小格是（ ）秒。", "correct": 60, "distractors": [1, 5, 12], "rule": "分针走 1 小格是 1 分，1 分等于 60 秒。"}),
    ],
    "own_g3_004": [
        ("time_convert", {"value": (1, 9), "from": "分", "to": "秒"}),
        ("time_convert", {"value": [60, 120, 180, 240, 300], "from": "秒", "to": "分"}),
        ("time_convert", {"value": (1, 9), "from": "时", "to": "分"}),
        ("time_convert", {"value": [60, 120, 180], "from": "分", "to": "时"}),
    ],
    "own_g3_005": [
        ("elapsed", {"start": (480, 540), "dur": (20, 60)}),
        ("elapsed", {"start": (600, 660), "dur": (15, 45)}),
        ("elapsed", {"start": (780, 840), "dur": (30, 60)}),
        ("elapsed", {"start": (3, 15), "dur": (4, 10), "unit": "天"}),
    ],
    "own_g3_006": [
        ("arith", {"a": (10, 90), "b": (10, 90), "op": "+", "max_sum": 100}),
        ("arith", {"a": (20, 80), "b": (10, 30), "op": "+", "max_sum": 100}),
        ("word", {"tpl": "add_big", "a": (20, 60), "b": (10, 40), "max_sum": 100}),
        ("missing", {"op": "+", "a": (20, 80), "b": (10, 30), "missing": "b", "max_sum": 100}),
    ],
    "own_g3_007": [
        ("arith", {"a": (30, 99), "b": (10, 40), "op": "-"}),
        ("arith", {"a": (50, 99), "b": (10, 49), "op": "-"}),
        ("word", {"tpl": "sub_big", "a": (30, 90), "b": (10, 40)}),
        ("missing", {"op": "-", "a": (30, 90), "b": (10, 40), "missing": "b"}),
    ],
    "own_g3_008": [
        ("arith", {"a": [120, 150, 230, 340, 460, 520, 610, 730, 840, 250], "b": [110, 130, 220, 350, 410, 530, 620, 710], "op": "+", "max_sum": 990}),
        ("arith", {"a": [230, 340, 460, 570, 680, 790, 850, 960], "b": [110, 120, 230, 340, 450], "op": "-"}),
        ("word", {"tpl": "add_big", "a": [120, 250, 340, 460], "b": [130, 240, 350, 420], "max_sum": 990}),
        ("word", {"tpl": "sub_big", "a": [350, 460, 570, 680, 790], "b": [120, 230, 340, 450]}),
    ],
    "own_g3_009": [
        ("choice", {"stem": "498 + 302 的结果大约是（ ）。", "correct": 800, "distractors": [700, 900, 600], "rule": "把 498 看成 500，302 看成 300，500+300=800。"}),
        ("choice", {"stem": "701 - 298 的结果大约是（ ）。", "correct": 400, "distractors": [300, 500, 600], "rule": "把 701 看成 700，298 看成 300，700-300=400。"}),
        ("choice", {"stem": "398 + 202 的结果大约是（ ）。", "correct": 600, "distractors": [500, 700, 400], "rule": "把 398 看成 400，202 看成 200，400+200=600。"}),
        ("choice", {"stem": "812 - 405 的结果大约是（ ）。", "correct": 400, "distractors": [300, 500, 800], "rule": "把 812 看成 800，405 看成 400，800-400=400。"}),
    ],
    "own_g3_010": [
        ("word", {"tpl": "add_big", "a": (200, 800), "b": (100, 500), "max_sum": 999}),
        ("word", {"tpl": "sub_big", "a": (300, 900), "b": (100, 400)}),
        ("word", {"tpl": "add_big", "a": (150, 600), "b": (200, 500), "max_sum": 999}),
        ("arith", {"a": (200, 900), "b": (100, 500), "op": "+", "max_sum": 999}),
    ],
    "own_g3_011": [
        ("choice", {"stem": "1 厘米等于（ ）毫米。", "correct": 10, "distractors": [1, 100, 1000], "rule": "1 厘米等于 10 毫米。"}),
        ("choice", {"stem": "尺子上 1 厘米中间有（ ）个小格。", "correct": 10, "distractors": [5, 12, 100], "rule": "1 厘米中间有 10 个小格，每小格是 1 毫米。"}),
        ("choice", {"stem": "量比较短的物体一般用（ ）作单位。", "correct": "毫米", "distractors": ["米", "千米", "吨"], "rule": "量比较短的物体用毫米作单位。"}),
        ("unit_convert", {"value": (1, 9), "from": "厘米", "to": "毫米", "rates": LENGTH_MM}),
    ],
    "own_g3_012": [
        ("choice", {"stem": "1 分米等于（ ）厘米。", "correct": 10, "distractors": [1, 100, 1000], "rule": "1 分米等于 10 厘米。"}),
        ("choice", {"stem": "1 米等于（ ）分米。", "correct": 10, "distractors": [1, 100, 1000], "rule": "1 米等于 10 分米。"}),
        ("unit_convert", {"value": (1, 9), "from": "米", "to": "分米", "rates": LENGTH_MM}),
        ("unit_convert", {"value": (1, 9), "from": "分米", "to": "厘米", "rates": LENGTH_MM}),
    ],
    "own_g3_013": [
        ("choice", {"stem": "1 千米等于（ ）米。", "correct": 1000, "distractors": [100, 10, 10000], "rule": "1 千米等于 1000 米。"}),
        ("choice", {"stem": "计量比较长的路程一般用（ ）作单位。", "correct": "千米", "distractors": ["米", "厘米", "毫米"], "rule": "计量比较长的路程用千米作单位。"}),
        ("unit_convert", {"value": (1, 9), "from": "千米", "to": "米", "rates": LENGTH_MM}),
        ("unit_convert", {"value": [1000, 2000, 3000, 5000], "from": "米", "to": "千米", "rates": LENGTH_MM}),
    ],
    "own_g3_014": [
        ("unit_convert", {"value": (2, 9), "from": "米", "to": "厘米", "rates": LENGTH_MM}),
        ("unit_convert", {"value": [10, 20, 30, 40, 50, 60, 70, 80, 90], "from": "厘米", "to": "分米", "rates": LENGTH_MM}),
        ("unit_convert", {"value": (2, 8), "from": "分米", "to": "毫米", "rates": LENGTH_MM}),
        ("unit_convert", {"value": [100, 200, 300, 500, 1000], "from": "厘米", "to": "米", "rates": LENGTH_MM}),
    ],
    "own_g3_015": [
        ("choice", {"stem": "1 吨等于（ ）千克。", "correct": 1000, "distractors": [100, 10, 10000], "rule": "1 吨等于 1000 千克。"}),
        ("choice", {"stem": "计量比较重的物体一般用（ ）作单位。", "correct": "吨", "distractors": ["千克", "克", "米"], "rule": "计量比较重的物体用吨作单位。"}),
        ("choice", {"stem": "一头大象约重（ ）。", "correct": "4 吨", "distractors": ["4 千克", "4 克", "4 米"], "rule": "一头大象约重 4 吨。"}),
        ("unit_convert", {"value": (1, 9), "from": "吨", "to": "千克", "rates": MASS_G}),
    ],
    "own_g3_016": [
        ("unit_convert", {"value": (1, 9), "from": "千克", "to": "克", "rates": MASS_G}),
        ("unit_convert", {"value": [1000, 2000, 3000, 5000], "from": "克", "to": "千克", "rates": MASS_G}),
        ("unit_convert", {"value": (2, 9), "from": "吨", "to": "千克", "rates": MASS_G}),
        ("unit_convert", {"value": [1000, 2000, 4000], "from": "千克", "to": "吨", "rates": MASS_G}),
    ],
    "own_g3_017": [
        ("arith", {"a": (100, 999), "b": (100, 999), "op": "+", "max_sum": 999, "constraint": "no_carry3"}),
        ("arith", {"a": (100, 999), "b": (100, 999), "op": "+", "max_sum": 999, "constraint": "carry_at_most_1"}),
        ("word", {"tpl": "add_big", "a": (100, 800), "b": (100, 500), "max_sum": 999}),
        ("missing", {"op": "+", "a": (100, 800), "b": (100, 500), "missing": "b", "max_sum": 999}),
    ],
    "own_g3_018": [
        ("arith", {"a": (100, 999), "b": (100, 999), "op": "+", "max_sum": 999, "constraint": "carry"}),
        ("arith", {"a": (200, 900), "b": (200, 900), "op": "+", "max_sum": 999}),
        ("word", {"tpl": "add_big", "a": (200, 800), "b": (200, 700), "max_sum": 999}),
        ("compare", {"a": (500, 999), "b": (500, 999)}),
    ],
    "own_g3_019": [
        ("arith", {"a": (200, 999), "b": (100, 500), "op": "-", "constraint": "no_borrow3"}),
        ("arith", {"a": (200, 999), "b": (100, 500), "op": "-", "constraint": "borrow_at_most_1"}),
        ("word", {"tpl": "sub_big", "a": (200, 900), "b": (100, 500)}),
        ("missing", {"op": "-", "a": (200, 900), "b": (100, 500), "missing": "b"}),
    ],
    "own_g3_020": [
        ("arith", {"a": (300, 999), "b": (100, 800), "op": "-", "constraint": "borrow"}),
        ("arith", {"a": (400, 999), "b": (100, 800), "op": "-"}),
        ("word", {"tpl": "sub_big", "a": (300, 900), "b": (100, 700)}),
        ("compare", {"a": (100, 900), "b": (100, 900)}),
    ],
    "own_g3_021": [
        ("choice", {"stem": "验算 345 + 278 = 623 是否正确，可以用（ ）来验算。", "correct": "623 - 278", "distractors": ["345 + 278", "623 + 278", "345 - 278"], "rule": "加法的验算可以用和减一个加数，看是不是等于另一个加数。"}),
        ("choice", {"stem": "验算 623 - 278 = 345 是否正确，可以用（ ）来验算。", "correct": "345 + 278", "distractors": ["623 - 345", "623 + 278", "345 - 278"], "rule": "减法的验算可以用差加减数，看是不是等于被减数。"}),
        ("arith", {"a": (200, 800), "b": (100, 500), "op": "+", "max_sum": 999}),
        ("arith", {"a": (300, 900), "b": (100, 500), "op": "-"}),
    ],
    "own_g3_022": [
        ("choice", {"stem": "小明有 3 个苹果，小红的苹果数是小明的 4 倍，小红有（ ）个苹果。", "correct": 12, "distractors": [7, 9, 15], "rule": "3 的 4 倍是 3×4=12。"}),
        ("choice", {"stem": "把 6 个苹果看成 1 份，12 个苹果是（ ）份。", "correct": 2, "distractors": [3, 4, 6], "rule": "12 里面有 2 个 6，所以是 2 份。"}),
        ("choice", {"stem": "8 是 4 的（ ）倍。", "correct": 2, "distractors": [3, 4, 8], "rule": "8÷4=2，所以 8 是 4 的 2 倍。"}),
        ("choice", {"stem": "15 是 3 的（ ）倍。", "correct": 5, "distractors": [3, 4, 15], "rule": "15÷3=5，所以 15 是 3 的 5 倍。"}),
    ],
    "own_g3_023": [
        ("div", {"divisor": (2, 9), "quotient": (2, 9)}),
        ("div", {"divisor": (3, 9), "quotient": (2, 8)}),
        ("word", {"tpl": "div", "b": (2, 9), "quotient": (2, 9), "max_dividend": 81}),
        ("missing", {"op": "/", "a": (10, 90), "b": (2, 9), "quotient": (2, 9), "missing": "b"}),
    ],
    "own_g3_024": [
        ("mul", {"a": (2, 9), "b": (2, 9), "max_result": 81}),
        ("mul", {"a": (3, 9), "b": (2, 8), "max_result": 72}),
        ("word", {"tpl": "mul", "a": (2, 9), "b": (2, 9), "max_result": 81}),
        ("missing", {"op": "*", "a": (2, 9), "b": (2, 9), "missing": "b"}),
    ],
    "own_g3_025": [
        ("word", {"tpl": "mul", "a": (3, 9), "b": (2, 9), "max_result": 81}),
        ("word", {"tpl": "div", "b": (2, 9), "quotient": (2, 9), "max_dividend": 81}),
        ("word", {"tpl": "mul", "a": (4, 9), "b": (3, 8), "max_result": 72}),
        ("word", {"tpl": "div", "b": (3, 9), "quotient": (2, 8), "max_dividend": 72}),
    ],
    "own_g3_026": [
        ("mul", {"a": [10, 20, 30, 40, 50, 60, 70, 80, 90], "b": (2, 9), "max_result": 810}),
        ("mul", {"a": [100, 200, 300, 400, 500], "b": (2, 9), "max_result": 4500}),
        ("mul", {"a": [10, 20, 30, 40, 50], "b": (3, 9), "max_result": 450}),
        ("word", {"tpl": "mul", "a": [10, 20, 30, 40], "b": (2, 9), "max_result": 360}),
    ],
    "own_g3_027": [
        ("mul", {"a": (11, 99), "b": (2, 9), "max_result": 99, "constraint": "no_carry"}),
        ("mul", {"a": (11, 99), "b": (2, 9), "max_result": 99}),
        ("word", {"tpl": "mul", "a": (11, 99), "b": (2, 9), "max_result": 99}),
        ("missing", {"op": "*", "a": (11, 99), "b": (2, 9), "missing": "b"}),
    ],
    "own_g3_028": [
        ("mul", {"a": (11, 99), "b": (2, 9), "max_result": 891, "constraint": "carry"}),
        ("mul", {"a": (12, 98), "b": (2, 9), "max_result": 882}),
        ("word", {"tpl": "mul", "a": (12, 98), "b": (2, 9), "max_result": 882}),
        ("compare", {"a": (100, 900), "b": (100, 900)}),
    ],
    "own_g3_029": [
        ("mul", {"a": (100, 999), "b": (2, 9), "max_result": 8991}),
        ("mul", {"a": (101, 999), "b": (2, 9), "max_result": 8991}),
        ("word", {"tpl": "mul", "a": (100, 999), "b": (2, 9), "max_result": 8991}),
        ("missing", {"op": "*", "a": (100, 999), "b": (2, 9), "missing": "b"}),
    ],
    "own_g3_030": [
        ("mul", {"a": [101, 102, 105, 201, 203, 304, 402, 505], "b": (2, 9), "max_result": 4545}),
        ("mul", {"a": [10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 200, 300], "b": (2, 9), "max_result": 2700}),
        ("mul", {"a": [101, 202, 303, 404, 505], "b": (2, 9), "max_result": 4545}),
        ("word", {"tpl": "mul", "a": [101, 201, 302], "b": (2, 9), "max_result": 2718}),
    ],
    "own_g3_031": [
        ("choice", {"stem": "298 × 6 的结果大约是（ ）。", "correct": 1800, "distractors": [1200, 2400, 2000], "rule": "把 298 看成 300，300×6=1800。"}),
        ("choice", {"stem": "52 × 7 的结果大约是（ ）。", "correct": 350, "distractors": [300, 400, 500], "rule": "把 52 看成 50，50×7=350。"}),
        ("word", {"tpl": "mul", "a": (20, 99), "b": (2, 9), "max_result": 891}),
        ("word", {"tpl": "mul", "a": (100, 999), "b": (2, 9), "max_result": 8991}),
    ],
    "own_g3_032": [
        ("choice", {"stem": "由四条线段围成的封闭图形是（ ）。", "correct": "四边形", "distractors": ["三角形", "圆", "五边形"], "rule": "四边形是由四条线段围成的封闭图形。"}),
        ("choice", {"stem": "下面（ ）是四边形。", "correct": "长方形", "distractors": ["三角形", "圆", "五角星"], "rule": "长方形有四条边，是四边形。"}),
        ("choice", {"stem": "四边形有（ ）个角。", "correct": 4, "distractors": [3, 5, 6], "rule": "四边形有四条边、四个角。"}),
        ("choice_count", {"items": ["四边形", "三角形", "四边形", "圆", "四边形"], "target": "四边形"}),
    ],
    "own_g3_033": [
        ("choice", {"stem": "长方形的对边（ ）。", "correct": "相等", "distractors": ["不相等", "都一样长", "没有关系"], "rule": "长方形的对边相等。"}),
        ("choice", {"stem": "长方形的四个角都是（ ）。", "correct": "直角", "distractors": ["锐角", "钝角", "平角"], "rule": "长方形的四个角都是直角。"}),
        ("choice", {"stem": "长方形中较长的边叫（ ）。", "correct": "长", "distractors": ["宽", "高", "边长"], "rule": "长方形中较长的边叫长，较短的边叫宽。"}),
        ("choice_count", {"items": ["长方形", "正方形", "长方形", "三角形", "长方形"], "target": "长方形"}),
    ],
    "own_g3_034": [
        ("choice", {"stem": "正方形的四条边（ ）。", "correct": "都相等", "distractors": ["不相等", "对边相等", "两条相等"], "rule": "正方形的四条边都相等。"}),
        ("choice", {"stem": "正方形的四个角都是（ ）。", "correct": "直角", "distractors": ["锐角", "钝角", "平角"], "rule": "正方形的四个角都是直角。"}),
        ("choice", {"stem": "正方形是特殊的（ ）。", "correct": "长方形", "distractors": ["三角形", "平行四边形", "圆"], "rule": "正方形是特殊的长方形。"}),
        ("choice_count", {"items": ["正方形", "长方形", "正方形", "三角形", "正方形"], "target": "正方形"}),
    ],
    "own_g3_035": [
        ("word", {"tpl": "perim_rect", "a": (5, 20), "b": (3, 15), "max_result": 70}),
        ("word", {"tpl": "perim_rect", "a": (6, 25), "b": (4, 18), "max_result": 86}),
        ("arith", {"a": (5, 20), "b": (3, 15), "op": "+", "max_sum": 35}),
        ("choice", {"stem": "长方形的周长等于（ ）。", "correct": "（长＋宽）×2", "distractors": ["长×宽", "长＋宽", "长×2＋宽"], "rule": "长方形的周长等于（长＋宽）×2。"}),
    ],
    "own_g3_036": [
        ("choice", {"stem": "边长 6 厘米的正方形，周长是（ ）厘米。", "correct": 24, "distractors": [12, 18, 36], "rule": "正方形的周长等于边长×4，6×4=24。"}),
        ("word", {"tpl": "perim_square", "a": (5, 20), "b": (5, 20), "max_result": 80}),
        ("mul", {"a": (4, 20), "b": 4, "max_result": 80}),
        ("mul", {"a": (5, 25), "b": 4, "max_result": 100}),
    ],
    "own_g3_037": [
        ("fraction", {"mode": "value", "den": (2, 8), "num": 1}),
        ("fraction", {"mode": "value", "den": (2, 8), "num": 1}),
        ("fraction", {"mode": "read", "den": (2, 8), "num": 1}),
        ("fraction", {"mode": "write", "den": (2, 8), "num": 1}),
    ],
    "own_g3_038": [
        ("fraction", {"mode": "value", "den": (3, 8), "num": (2, 7)}),
        ("fraction", {"mode": "value", "den": (4, 8), "num": (2, 6)}),
        ("fraction", {"mode": "read", "den": (3, 8), "num": (2, 7)}),
        ("fraction", {"mode": "write", "den": (3, 8), "num": (2, 6)}),
    ],
    "own_g3_039": [
        ("frac_compare", {"n1": 1, "d1": (2, 8), "n2": 1, "d2": (2, 8)}),
        ("frac_compare", {"n1": (2, 5), "d1": 6, "n2": (2, 5), "d2": 6}),
        ("choice_frac_compare", {"n1": 1, "d1": (2, 8), "n2": 1, "d2": (2, 8)}),
        ("choice_frac_compare", {"n1": (2, 5), "d1": 6, "n2": (2, 5), "d2": 6}),
    ],
    "own_g3_040": [
        ("frac_arith", {"den": (5, 8), "n1": (1, 4), "n2": (1, 3), "op": "+"}),
        ("frac_arith", {"den": (5, 8), "n1": (2, 6), "n2": (1, 3), "op": "-"}),
        ("frac_arith", {"den": (4, 7), "n1": (1, 3), "n2": (1, 2), "op": "+"}),
        ("choice", {"stem": "同分母分数相加，分母（ ）。", "correct": "不变", "distractors": ["相加", "相减", "变大"], "rule": "同分母分数相加减，分母不变，分子相加减。"}),
    ],
    "own_g3_041": [
        ("choice", {"stem": "一根绳子长 1 米，用去了 2/5 米，还剩（ ）。", "correct": "3/5 米", "distractors": ["2/5 米", "1/5 米", "4/5 米"], "rule": "1 米就是 5/5 米，5/5 - 2/5 = 3/5。"}),
        ("choice", {"stem": "一瓶水喝了 1/4，还剩（ ）。", "correct": "3/4", "distractors": ["1/4", "2/4", "4/4"], "rule": "把一瓶水看成 1，1 - 1/4 = 3/4。"}),
        ("fraction", {"mode": "value", "den": (4, 8), "num": (2, 6)}),
        ("frac_compare", {"n1": 1, "d1": (2, 6), "n2": 1, "d2": (2, 6)}),
    ],
    "own_g3_042": [
        ("choice", {"stem": "喜欢画画的有 8 人，喜欢唱歌的有 6 人，两种都喜欢的有 3 人，喜欢画画或唱歌的一共有（ ）人。", "correct": 11, "distractors": [14, 8, 17], "rule": "8 + 6 - 3 = 11，重叠的 3 人只算一次。"}),
        ("choice", {"stem": "两组都喜欢的人要放在（ ）部分。", "correct": "重叠", "distractors": ["外面", "左边", "右边"], "rule": "既属于这一组又属于那一组的，放在两组重叠的部分。"}),
        ("choice", {"stem": "喜欢跳绳的有 10 人，喜欢跑步的有 7 人，两种都喜欢的有 2 人，一共有（ ）人。", "correct": 15, "distractors": [17, 12, 19], "rule": "10 + 7 - 2 = 15。"}),
        ("arith", {"a": (5, 9), "b": (4, 8), "op": "+", "max_sum": 17}),
    ],
    "own_g3_043": [
        ("choice", {"stem": "三（1）班参加美术组的有 9 人，参加音乐组的有 8 人，有 4 人两个组都参加了，参加两个组的一共有（ ）人。", "correct": 13, "distractors": [17, 9, 21], "rule": "9 + 8 - 4 = 13。"}),
        ("choice", {"stem": "小明既会打篮球又会踢足球，他应该算在（ ）里。", "correct": "重叠部分", "distractors": ["只打篮球的部分", "只踢足球的部分", "外面"], "rule": "两种都会的放在重叠部分，只算一次。"}),
        ("arith", {"a": (6, 12), "b": (5, 10), "op": "+", "max_sum": 22}),
        ("word", {"tpl": "add_big", "a": (100, 500), "b": (100, 400), "max_sum": 900}),
    ],
}

SPECS_XIA = {
    "own_g3_044": [
        ("direction", {"rel": "opposite", "facing": ["东", "南", "西", "北"]}),
        ("direction", {"rel": "left", "facing": ["东", "南", "西", "北"]}),
        ("direction", {"rel": "right", "facing": ["东", "南", "西", "北"]}),
        ("choice", {"stem": "早晨起来，面向太阳，前面是（ ）。", "correct": "东", "distractors": ["西", "南", "北"], "rule": "早晨太阳从东方升起，面向太阳，前面是东。"}),
    ],
    "own_g3_045": [
        ("direction", {"rel": "opposite", "facing": ["东北", "东南", "西北", "西南"]}),
        ("choice", {"stem": "东和北之间的方向是（ ）。", "correct": "东北", "distractors": ["东南", "西北", "西南"], "rule": "东和北之间是东北方向。"}),
        ("choice", {"stem": "西和南之间的方向是（ ）。", "correct": "西南", "distractors": ["东南", "西北", "东北"], "rule": "西和南之间是西南方向。"}),
        ("choice", {"stem": "地图上通常是上北下南、左（ ）右东。", "correct": "西", "distractors": ["东", "南", "北"], "rule": "地图上通常是上北下南、左西右东。"}),
    ],
    "own_g3_046": [
        ("direction", {"rel": "opposite", "facing": ["东", "南", "西", "北"]}),
        ("choice", {"stem": "从学校向东走 200 米到书店，再向北走 100 米到医院，书店在学校的（ ）面。", "correct": "东", "distractors": ["西", "南", "北"], "rule": "向东走到的书店在学校东面。"}),
        ("choice", {"stem": "小明从家向南走到学校，回家时要向（ ）走。", "correct": "北", "distractors": ["南", "东", "西"], "rule": "去时向南，回来要向相反的北走。"}),
        ("direction", {"rel": "left", "facing": ["东", "南", "西", "北"]}),
    ],
    "own_g3_047": [
        ("direction", {"rel": "right", "facing": ["东", "南", "西", "北"]}),
        ("direction", {"rel": "opposite", "facing": ["东北", "东南", "西北", "西南"]}),
        ("choice", {"stem": "面向北站着，后面是（ ）面。", "correct": "南", "distractors": ["北", "东", "西"], "rule": "北的相对方向是南。"}),
        ("choice", {"stem": "小红在小明的东面，小明在小红的（ ）面。", "correct": "西", "distractors": ["东", "南", "北"], "rule": "方向是相对的，东面的相对方向是西。"}),
    ],
    "own_g3_048": [
        ("div", {"divisor": (2, 9), "quotient": (2, 9)}),
        ("div", {"divisor": (2, 9), "quotient": [10, 20, 30, 40, 50, 60, 70, 80, 90]}),
        ("div", {"divisor": (3, 9), "quotient": (2, 8)}),
        ("word", {"tpl": "div", "b": (2, 9), "quotient": (2, 9), "max_dividend": 81}),
    ],
    "own_g3_049": [
        ("div", {"divisor": (2, 4), "quotient": (10, 19)}),
        ("div", {"divisor": (2, 9), "quotient": (2, 9)}),
        ("word", {"tpl": "div", "b": (2, 9), "quotient": (2, 9), "max_dividend": 81}),
        ("missing", {"op": "/", "a": (10, 99), "b": (2, 9), "quotient": (2, 9), "missing": "b"}),
    ],
    "own_g3_050": [
        ("div", {"divisor": (2, 5), "quotient": (100, 199)}),
        ("div", {"divisor": (2, 9), "quotient": (20, 99)}),
        ("word", {"tpl": "div", "b": (2, 9), "quotient": (20, 99), "max_dividend": 891}),
        ("missing", {"op": "/", "a": (100, 999), "b": (2, 9), "quotient": (20, 99), "missing": "b"}),
    ],
    "own_g3_051": [
        ("choice", {"stem": "406 ÷ 2 = （ ）。", "correct": 203, "distractors": [23, 230, 2030], "rule": "4÷2=2，0÷2=0，6÷2=3，所以商是 203。"}),
        ("choice", {"stem": "540 ÷ 5 = （ ）。", "correct": 108, "distractors": [18, 180, 1080], "rule": "5÷5=1，4÷5 不够商 1 写 0，40÷5=8，所以商是 108。"}),
        ("choice", {"stem": "630 ÷ 6 = （ ）。", "correct": 105, "distractors": [15, 150, 1050], "rule": "6÷6=1，3÷6 不够商 1 写 0，30÷6=5，所以商是 105。"}),
        ("choice", {"stem": "840 ÷ 4 = （ ）。", "correct": 210, "distractors": [21, 201, 2100], "rule": "8÷4=2，4÷4=1，0÷4=0，所以商是 210。"}),
    ],
    "own_g3_052": [
        ("choice", {"stem": "验算 96 ÷ 4 = 24 是否正确，可以用（ ）来验算。", "correct": "24 × 4", "distractors": ["96 ÷ 24", "24 + 4", "96 - 24"], "rule": "除法的验算可以用商乘除数，看是不是等于被除数。"}),
        ("choice", {"stem": "验算 128 ÷ 4 = 32 是否正确，可以用（ ）来验算。", "correct": "32 × 4", "distractors": ["128 ÷ 32", "32 + 4", "128 - 32"], "rule": "用商乘除数，32×4=128，所以正确。"}),
        ("div", {"divisor": (2, 9), "quotient": (10, 99)}),
        ("div", {"divisor": (2, 9), "quotient": (2, 9)}),
    ],
    "own_g3_053": [
        ("word", {"tpl": "div", "b": (2, 9), "quotient": (2, 9), "max_dividend": 81}),
        ("word", {"tpl": "div", "b": (2, 9), "quotient": (10, 99), "max_dividend": 891}),
        ("word", {"tpl": "div", "b": (3, 9), "quotient": (2, 8), "max_dividend": 72}),
        ("missing", {"op": "/", "a": (10, 99), "b": (2, 9), "quotient": (2, 9), "missing": "b"}),
    ],
    "own_g3_054": [
        ("table", {"stem": "下面是三（1）班和三（2）班喜欢三种球类的人数统计表。\n三（1）班：足球 12 人，篮球 8 人，乒乓球 10 人。\n三（2）班：足球 9 人，篮球 11 人，乒乓球 7 人。\n三（1）班喜欢足球的有（ ）人。", "cells": {"g1_football": 12, "g1_basketball": 8, "g1_pingpong": 10, "g2_football": 9, "g2_basketball": 11, "g2_pingpong": 7}, "ask": "g1_football"}),
        ("table", {"stem": "下面是三（1）班和三（2）班喜欢三种球类的人数统计表。\n三（1）班：足球 12 人，篮球 8 人，乒乓球 10 人。\n三（2）班：足球 9 人，篮球 11 人，乒乓球 7 人。\n三（2）班喜欢篮球的有（ ）人。", "cells": {"g1_football": 12, "g1_basketball": 8, "g1_pingpong": 10, "g2_football": 9, "g2_basketball": 11, "g2_pingpong": 7}, "ask": "g2_basketball"}),
        ("table", {"stem": "下面是三（1）班和三（2）班喜欢三种球类的人数统计表。\n三（1）班：足球 12 人，篮球 8 人，乒乓球 10 人。\n三（2）班：足球 9 人，篮球 11 人，乒乓球 7 人。\n三（1）班喜欢乒乓球的有（ ）人。", "cells": {"g1_football": 12, "g1_basketball": 8, "g1_pingpong": 10, "g2_football": 9, "g2_basketball": 11, "g2_pingpong": 7}, "ask": "g1_pingpong"}),
        ("choice", {"stem": "复式统计表可以同时表示（ ）组数据。", "correct": "两组或两组以上", "distractors": ["一组", "三组以上", "一组也没有"], "rule": "复式统计表可以同时表示两组或两组以上的数据。"}),
    ],
    "own_g3_055": [
        ("table", {"stem": "下面是三（1）班和三（2）班喜欢三种图书的人数统计表。\n三（1）班：故事书 15 人，科技书 6 人，漫画书 11 人。\n三（2）班：故事书 13 人，科技书 8 人，漫画书 9 人。\n三（2）班喜欢漫画书的有（ ）人。", "cells": {"g1_story": 15, "g1_science": 6, "g1_comic": 11, "g2_story": 13, "g2_science": 8, "g2_comic": 9}, "ask": "g2_comic"}),
        ("table", {"stem": "下面是三（1）班和三（2）班喜欢三种图书的人数统计表。\n三（1）班：故事书 15 人，科技书 6 人，漫画书 11 人。\n三（2）班：故事书 13 人，科技书 8 人，漫画书 9 人。\n三（1）班喜欢科技书的有（ ）人。", "cells": {"g1_story": 15, "g1_science": 6, "g1_comic": 11, "g2_story": 13, "g2_science": 8, "g2_comic": 9}, "ask": "g1_science"}),
        ("choice", {"stem": "把两个单式统计表合并成一个表，这个表是（ ）。", "correct": "复式统计表", "distractors": ["单式统计表", "条形统计图", "折线统计图"], "rule": "把两个单式统计表合并成一个表，就是复式统计表。"}),
        ("choice", {"stem": "复式统计表的表头一般分为（ ）三部分。", "correct": "项目、类别、数据", "distractors": ["标题、日期、数据", "行、列、格", "人数、班级、项目"], "rule": "复式统计表的表头一般分为项目、类别、数据三部分。"}),
    ],
    "own_g3_056": [
        ("table", {"stem": "下面是三（1）班和三（2）班最喜欢的水果人数统计表。\n三（1）班：苹果 14 人，香蕉 9 人，葡萄 6 人。\n三（2）班：苹果 11 人，香蕉 12 人，葡萄 8 人。\n三（1）班最喜欢苹果的有（ ）人。", "cells": {"g1_apple": 14, "g1_banana": 9, "g1_grape": 6, "g2_apple": 11, "g2_banana": 12, "g2_grape": 8}, "ask": "g1_apple"}),
        ("table", {"stem": "下面是三（1）班和三（2）班最喜欢的水果人数统计表。\n三（1）班：苹果 14 人，香蕉 9 人，葡萄 6 人。\n三（2）班：苹果 11 人，香蕉 12 人，葡萄 8 人。\n三（2）班最喜欢苹果的有（ ）人。", "cells": {"g1_apple": 14, "g1_banana": 9, "g1_grape": 6, "g2_apple": 11, "g2_banana": 12, "g2_grape": 8}, "ask": "g2_apple"}),
        ("table", {"stem": "下面是三（1）班和三（2）班最喜欢的水果人数统计表。\n三（1）班：苹果 14 人，香蕉 9 人，葡萄 6 人。\n三（2）班：苹果 11 人，香蕉 12 人，葡萄 8 人。\n三（2）班最喜欢香蕉的有（ ）人。", "cells": {"g1_apple": 14, "g1_banana": 9, "g1_grape": 6, "g2_apple": 11, "g2_banana": 12, "g2_grape": 8}, "ask": "g2_banana"}),
        ("choice", {"stem": "根据复式统计表，喜欢葡萄的两个班一共有（ ）人。", "correct": 14, "distractors": [6, 8, 20], "rule": "三（1）班 6 人，三（2）班 8 人，6+8=14。"}),
    ],
    "own_g3_057": [
        ("mul", {"a": (11, 99), "b": [10, 20, 30, 40, 50, 60, 70, 80, 90], "max_result": 8910}),
        ("mul", {"a": (12, 98), "b": [10, 20, 30], "max_result": 2940}),
        ("word", {"tpl": "mul", "a": (11, 99), "b": [10, 20, 30, 40, 50], "max_result": 4950}),
        ("mul", {"a": (11, 99), "b": [10, 20, 30, 40, 50, 60, 70, 80, 90], "max_result": 8910}),
    ],
    "own_g3_058": [
        ("mul", {"a": (11, 99), "b": (11, 99), "max_result": 9801, "constraint": "no_carry22"}),
        ("mul", {"a": (11, 99), "b": (11, 99), "max_result": 9801, "constraint": "no_carry22"}),
        ("word", {"tpl": "mul", "a": (11, 99), "b": (11, 99), "max_result": 9801}),
        ("mul", {"a": (12, 98), "b": (12, 98), "max_result": 9604, "constraint": "no_carry22"}),
    ],
    "own_g3_059": [
        ("mul", {"a": (12, 98), "b": (12, 98), "max_result": 9604}),
        ("mul", {"a": (15, 95), "b": (15, 95), "max_result": 9025}),
        ("word", {"tpl": "mul", "a": (12, 98), "b": (12, 98), "max_result": 9604}),
        ("compare", {"a": (100, 9000), "b": (100, 9000)}),
    ],
    "own_g3_060": [
        ("choice", {"stem": "验算 24 × 13 = 312 是否正确，可以用（ ）来验算。", "correct": "13 × 24", "distractors": ["312 ÷ 24", "24 + 13", "312 - 24"], "rule": "乘法的验算可以交换两个因数的位置再乘一次。"}),
        ("choice", {"stem": "验算 36 × 25 = 900 是否正确，可以用（ ）来验算。", "correct": "25 × 36", "distractors": ["900 ÷ 36", "36 + 25", "900 - 36"], "rule": "交换因数的位置再乘一次，25×36=900，所以正确。"}),
        ("mul", {"a": (11, 99), "b": (11, 99), "max_result": 9801}),
        ("mul", {"a": (12, 98), "b": (12, 98), "max_result": 9604}),
    ],
    "own_g3_061": [
        ("word", {"tpl": "mul", "a": (11, 99), "b": (11, 99), "max_result": 9801}),
        ("word", {"tpl": "mul", "a": (12, 98), "b": (12, 98), "max_result": 9604}),
        ("mul3", {"a": (2, 9), "b": (2, 9), "c": (2, 9), "max_result": 729}),
        ("mul3", {"a": (3, 9), "b": (2, 9), "c": (2, 8), "max_result": 648}),
    ],
    "own_g3_062": [
        ("choice", {"stem": "面积是指（ ）。", "correct": "物体表面或封闭图形的大小", "distractors": ["物体的长短", "物体的轻重", "物体的高矮"], "rule": "面积是指物体表面或封闭图形的大小。"}),
        ("choice", {"stem": "下面（ ）的面积最大。", "correct": "课桌面", "distractors": ["橡皮面", "邮票面", "硬币面"], "rule": "课桌面比橡皮面、邮票面、硬币面都大。"}),
        ("choice", {"stem": "比较两个图形面积的大小，可以用（ ）的方法。", "correct": "重叠", "distractors": ["测量长度", "称重量", "数边数"], "rule": "比较面积的大小可以用重叠的方法。"}),
        ("choice_count", {"items": ["面积", "周长", "面积", "长度", "面积"], "target": "面积"}),
    ],
    "own_g3_063": [
        ("choice", {"stem": "边长是 1 厘米的正方形，面积是（ ）。", "correct": "1 平方厘米", "distractors": ["1 厘米", "1 平方分米", "1 平方米"], "rule": "边长是 1 厘米的正方形，面积是 1 平方厘米。"}),
        ("choice", {"stem": "边长是 1 分米的正方形，面积是（ ）。", "correct": "1 平方分米", "distractors": ["1 分米", "1 平方厘米", "1 平方米"], "rule": "边长是 1 分米的正方形，面积是 1 平方分米。"}),
        ("choice", {"stem": "边长是 1 米的正方形，面积是（ ）。", "correct": "1 平方米", "distractors": ["1 米", "1 平方分米", "1 平方厘米"], "rule": "边长是 1 米的正方形，面积是 1 平方米。"}),
        ("choice", {"stem": "计量教室的面积一般用（ ）作单位。", "correct": "平方米", "distractors": ["平方厘米", "平方分米", "米"], "rule": "计量教室的面积一般用平方米作单位。"}),
    ],
    "own_g3_064": [
        ("unit_convert", {"value": (1, 9), "from": "平方分米", "to": "平方厘米", "rates": AREA_CM2}),
        ("unit_convert", {"value": (1, 9), "from": "平方米", "to": "平方分米", "rates": AREA_CM2}),
        ("unit_convert", {"value": [100, 200, 300, 500, 1000], "from": "平方厘米", "to": "平方分米", "rates": AREA_CM2}),
        ("unit_convert", {"value": [100, 200, 300, 500], "from": "平方分米", "to": "平方米", "rates": AREA_CM2}),
    ],
    "own_g3_065": [
        ("word", {"tpl": "area_rect", "a": (3, 20), "b": (2, 15), "max_result": 300}),
        ("word", {"tpl": "area_rect", "a": (4, 25), "b": (3, 18), "max_result": 450}),
        ("mul", {"a": (3, 20), "b": (2, 15), "max_result": 300}),
        ("choice", {"stem": "长方形的面积等于（ ）。", "correct": "长×宽", "distractors": ["（长＋宽）×2", "长＋宽", "边长×4"], "rule": "长方形的面积等于长×宽。"}),
    ],
    "own_g3_066": [
        ("word", {"tpl": "area_square", "a": (3, 20), "b": (3, 20), "max_result": 400}),
        ("mul", {"a": (3, 20), "b": (3, 20), "max_result": 400}),
        ("mul", {"a": (4, 25), "b": (4, 25), "max_result": 625}),
        ("choice", {"stem": "正方形的面积等于（ ）。", "correct": "边长×边长", "distractors": ["边长×4", "边长＋边长", "（边长＋边长）×2"], "rule": "正方形的面积等于边长×边长。"}),
    ],
    "own_g3_067": [
        ("word", {"tpl": "area_rect", "a": (5, 30), "b": (3, 20), "max_result": 600}),
        ("word", {"tpl": "area_square", "a": (4, 25), "b": (4, 25), "max_result": 625}),
        ("word", {"tpl": "perim_rect", "a": (5, 20), "b": (3, 15), "max_result": 70}),
        ("mul", {"a": (5, 30), "b": (3, 20), "max_result": 600}),
    ],
    "own_g3_068": [
        ("choice", {"stem": "一年有（ ）个月。", "correct": 12, "distractors": [10, 11, 13], "rule": "一年有 12 个月。"}),
        ("choice", {"stem": "一年中大月有（ ）个。", "correct": 7, "distractors": [4, 5, 6], "rule": "大月有 1、3、5、7、8、10、12 月，共 7 个。"}),
        ("choice", {"stem": "一年中小月有（ ）个。", "correct": 4, "distractors": [5, 6, 7], "rule": "小月有 4、6、9、11 月，共 4 个。"}),
        ("month_days", {"year": (2020, 2030), "month": [1, 3, 5, 7, 8, 10, 12]}),
    ],
    "own_g3_069": [
        ("month_days", {"year": [2024, 2028, 2032], "month": 2}),
        ("month_days", {"year": [2023, 2025, 2026], "month": 2}),
        ("choice", {"stem": "2024 年是（ ）。", "correct": "闰年", "distractors": ["平年", "大年", "小年"], "rule": "2024 年能被 4 整除，是闰年。"}),
        ("choice", {"stem": "平年的 2 月有（ ）天。", "correct": 28, "distractors": [29, 30, 31], "rule": "平年的 2 月有 28 天，闰年的 2 月有 29 天。"}),
    ],
    "own_g3_070": [
        ("hour24", {"hour": (1, 11), "minute": 0, "period": ["下午", "晚上"]}),
        ("hour24", {"hour": (1, 11), "minute": [0, 15, 30, 45], "period": ["下午", "晚上"]}),
        ("hour24", {"hour": (1, 11), "minute": 0, "period": ["上午"]}),
        ("hour12", {"hour": (13, 23), "minute": 0}),
    ],
    "own_g3_071": [
        ("elapsed", {"start": (3, 15), "dur": (4, 10), "unit": "天"}),
        ("elapsed", {"start": (5, 20), "dur": (3, 8), "unit": "天"}),
        ("elapsed", {"start": (480, 540), "dur": (20, 60)}),
        ("elapsed", {"start": (600, 660), "dur": (15, 45)}),
    ],
    "own_g3_072": [
        ("month_days", {"year": (2020, 2030), "month": (1, 12)}),
        ("month_days", {"year": [2024, 2028], "month": 2}),
        ("elapsed", {"start": (3, 15), "dur": (4, 10), "unit": "天"}),
        ("choice", {"stem": "小明 2026 年 3 月 1 日开始看一本书，10 天后看完，看完是 3 月（ ）日。", "correct": 11, "distractors": [10, 9, 12], "rule": "3 月 1 日开始，10 天后是 3 月 11 日。"}),
    ],
    "own_g3_073": [
        ("decimal_read", {"tenths": (1, 9)}),
        ("decimal_read", {"tenths": (10, 99)}),
        ("choice", {"stem": "0.5 里面有（ ）个 0.1。", "correct": 5, "distractors": [1, 10, 50], "rule": "0.5 里面有 5 个 0.1。"}),
        ("choice", {"stem": "小数由（ ）三部分组成。", "correct": "整数部分、小数点、小数部分", "distractors": ["整数部分、小数部分", "小数点、小数部分", "个位、十位、百位"], "rule": "小数由整数部分、小数点、小数部分三部分组成。"}),
    ],
    "own_g3_074": [
        ("decimal_read", {"tenths": (10, 99)}),
        ("decimal_write", {"tenths": (1, 9)}),
        ("decimal_write", {"tenths": (10, 99)}),
        ("decimal_read", {"tenths": (1, 9)}),
    ],
    "own_g3_075": [
        ("dec_compare", {"a": (1, 99), "b": (1, 99)}),
        ("dec_compare", {"a": (10, 99), "b": (10, 99)}),
        ("choice_dec_compare", {"a": (1, 99), "b": (1, 99)}),
        ("choice_dec_compare", {"a": (10, 99), "b": (10, 99)}),
    ],
    "own_g3_076": [
        ("decimal_arith", {"a": (1, 9), "b": (1, 9), "op": "+"}),
        ("decimal_arith", {"a": (2, 9), "b": (1, 9), "op": "-"}),
        ("decimal_arith", {"a": (10, 99), "b": (1, 9), "op": "+"}),
        ("decimal_arith", {"a": (10, 99), "b": (10, 99), "op": "-"}),
    ],
    "own_g3_077": [
        ("decimal_arith", {"a": (1, 9), "b": (1, 9), "op": "+"}),
        ("decimal_arith", {"a": (10, 99), "b": (1, 9), "op": "-"}),
        ("choice", {"stem": "一支铅笔 0.5 元，一块橡皮 0.3 元，一共（ ）元。", "correct": "0.8", "distractors": ["0.2", "0.6", "0.9"], "rule": "0.5 + 0.3 = 0.8。"}),
        ("choice", {"stem": "妈妈有 5 元，买一本书用了 2.5 元，还剩（ ）元。", "correct": "2.5", "distractors": ["2.4", "3.5", "7.5"], "rule": "5 - 2.5 = 2.5。"}),
    ],
    "own_g3_078": [
        ("choice", {"stem": "用 1、2、3 三个数字可以组成（ ）个不同的三位数。", "correct": 6, "distractors": [3, 4, 9], "rule": "百位有 3 种选法，十位有 2 种，个位有 1 种，3×2×1=6。"}),
        ("choice", {"stem": "用 4、5、6 三个数字可以组成（ ）个不同的两位数。", "correct": 6, "distractors": [3, 9, 12], "rule": "十位有 3 种选法，个位有 2 种，3×2=6。"}),
        ("choice", {"stem": "小明、小红、小刚三人排队照相，一共有（ ）种排法。", "correct": 6, "distractors": [3, 9, 12], "rule": "第一个位置有 3 种选法，第二个有 2 种，第三个有 1 种，3×2×1=6。"}),
        ("choice", {"stem": "用 0、1、2 三个数字可以组成（ ）个不同的三位数。", "correct": 4, "distractors": [6, 3, 9], "rule": "百位不能是 0，有 2 种选法，十位 2 种，个位 1 种，2×2×1=4。"}),
    ],
    "own_g3_079": [
        ("comb", {"n": (3, 6), "stem": "{n} 支球队每两支踢一场，一共要踢（ ）场。"}),
        ("comb", {"n": (4, 7), "stem": "有 {n} 名同学，每两人握一次手，一共要握（ ）次。"}),
        ("choice", {"stem": "3 件上衣和 2 条裤子搭配，一共有（ ）种穿法。", "correct": 6, "distractors": [5, 4, 9], "rule": "每件上衣可以配 2 条裤子，3×2=6。"}),
        ("choice", {"stem": "4 种主食和 3 种汤搭配，一共有（ ）种搭配方法。", "correct": 12, "distractors": [7, 9, 16], "rule": "每种主食可以配 3 种汤，4×3=12。"}),
    ],
}

# ---------------------------------------------------------------------------
# 分发器、生成与写入
# ---------------------------------------------------------------------------

BUILDERS = {
    "arith": q_arith,
    "mul": q_mul,
    "div": q_div,
    "arith3": q_arith3,
    "mul3": q_mul3,
    "missing": q_missing,
    "compare": lambda pid, rng, p: q_compare(pid, rng, p, as_choice=False),
    "choice_compare": lambda pid, rng, p: q_compare(pid, rng, p, as_choice=True),
    "choice": q_choice,
    "choice_count": q_choice_count_gen,
    "clock": lambda pid, rng, p: q_clock(pid, rng, p, as_choice=False),
    "choice_clock": lambda pid, rng, p: q_clock(pid, rng, p, as_choice=True),
    "clock_hms": q_clock_hms,
    "sequence": lambda pid, rng, p: q_sequence(pid, rng, p, as_choice=False),
    "choice_sequence": lambda pid, rng, p: q_sequence(pid, rng, p, as_choice=True),
    "place": q_place,
    "read": q_read,
    "write": q_write,
    "time_convert": q_time_convert,
    "elapsed": q_elapsed,
    "fraction": q_fraction,
    "frac_compare": lambda pid, rng, p: q_frac_compare(pid, rng, p, as_choice=False),
    "choice_frac_compare": lambda pid, rng, p: q_frac_compare(pid, rng, p, as_choice=True),
    "frac_arith": q_frac_arith,
    "unit_convert": q_unit_convert,
    "hour24": q_hour24,
    "hour12": q_hour12,
    "month_days": q_month_days,
    "decimal_read": q_decimal_read,
    "decimal_write": q_decimal_write,
    "decimal_arith": q_decimal_arith,
    "dec_compare": lambda pid, rng, p: q_dec_compare(pid, rng, p, as_choice=False),
    "choice_dec_compare": lambda pid, rng, p: q_dec_compare(pid, rng, p, as_choice=True),
    "table": q_table,
    "direction": q_direction,
    "comb": q_comb,
    "word": q_word,
}

SPECS = {}
SPECS.update(SPECS_SHANG)
SPECS.update(SPECS_XIA)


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
        q["id"] = f"own_g3_q{i:03d}"

    def order_q(q):
        d = {"id": q["id"], "point_id": q["point_id"], "kind": q["kind"], "stem": q["stem"]}
        if "options" in q:
            d["options"] = q["options"]
        d["answer"] = q["answer"]
        d["verify"] = q["verify"]
        return d

    questions = [order_q(q) for q in questions]
    with open(OWN_DIR / "own-grade3-points.json", "w", encoding="utf-8") as f:
        json.dump(points, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(OWN_DIR / "own-grade3-questions.json", "w", encoding="utf-8") as f:
        json.dump(questions, f, ensure_ascii=False, indent=2)
        f.write("\n")
    n_shang = sum(1 for p in points if p["volume"] == "上")
    n_xia = sum(1 for p in points if p["volume"] == "下")
    n_edges = sum(len(p["prerequisites"]) for p in points)
    print(f"知识点：{len(points)} 个（上 {n_shang} / 下 {n_xia}）")
    print(f"先修边：{n_edges} 条")
    print(f"题目：{len(questions)} 道")
    print(f"写入：{OWN_DIR / 'own-grade3-points.json'}")
    print(f"写入：{OWN_DIR / 'own-grade3-questions.json'}")


if __name__ == "__main__":
    main()
