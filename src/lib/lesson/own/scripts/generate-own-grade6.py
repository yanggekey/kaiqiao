#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
开窍自有题库（6 年级）生成器。

依据：人教版小学数学 6 年级上下册公开课标单元目录（2012 版）＋原创/程序生成。
全部文字、题干、答案均为本脚本原创编写或由本脚本按规则程序生成；不含任何
第三方题库、知识图谱数据。

用法：
    python3 generate-own-grade6.py --volume shang   # 只生成上册（先行批）
    python3 generate-own-grade6.py --volume all     # 生成上下册（完整批）
输出：../own-grade6-points.json、../own-grade6-questions.json（相对本脚本所在目录的父目录）
生成是确定性的：同一版本脚本＋同一参数，输出完全相同（随机数种子由知识点编号派生）。
验算：生成后必须用 verify-own-grade6.py 独立验算，100% 通过才算完成。
"""
import argparse
import ast
import json
import random
import sys
from decimal import Decimal
from fractions import Fraction
from math import gcd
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


def fmt_frac(fr) -> str:
    """Fraction -> '3'（整数）或 '3/4'（最简分数）。"""
    fr = Fraction(fr)
    if fr.denominator == 1:
        return str(fr.numerator)
    return f"{fr.numerator}/{fr.denominator}"


def frac_of(x):
    """int / 'a/b' / '0.6' -> Fraction。"""
    if isinstance(x, Fraction):
        return x
    if isinstance(x, int):
        return Fraction(x)
    return Fraction(str(x))


def eval_frac_expr(expr: str) -> Fraction:
    """分数/小数表达式安全求值（ast，不用 eval）：支持整数、小数、+ - * / 与括号。
    小数按十进制字面值转换（不用二进制浮点），保证结果精确。"""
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
        raise ValueError(f"表达式含不支持的节点：{ast.dump(node)}")

    return ev(tree)


def num_answer(fr):
    """Fraction -> int（可整除时）或 float（小数时）。"""
    fr = Fraction(fr)
    if fr.denominator == 1:
        return fr.numerator
    return float(fr)


def fmt_percent(rate) -> str:
    """rate 是 Fraction（0~1），转成 '25%' 或 '12.5%'。"""
    p = Fraction(rate) * 100
    if p.denominator == 1:
        return f"{p.numerator}%"
    if (p * 10).denominator == 1:
        return f"{float(p):.1f}%"
    return f"{float(p):.2f}%"


def decimal_str(fr) -> str:
    """Fraction -> 十进制字符串（分母只含 2、5 时可写成有限小数，否则回落到分数写法）。"""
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


# ---------------------------------------------------------------------------
# 词库（原创编写的场景与模板）
# ---------------------------------------------------------------------------

# 可采样的真分数（均为最简形式）
FRAC_POOL = ["1/2", "1/3", "2/3", "1/4", "3/4", "1/5", "2/5", "3/5", "4/5",
             "1/6", "5/6", "2/7", "3/7", "1/8", "3/8", "5/8", "7/8",
             "1/9", "2/9", "4/9", "5/9", "1/10", "3/10", "7/10", "9/10"]

# 分数乘法应用题：求一个数的几分之几
WORD_FRAC_MUL = [
    "一根绳子长 {a} 米，用去了它的 {f}，用去了多少米？",
    "小明有 {a} 元，买书花了它的 {f}，花了多少元？",
    "一块地有 {a} 公顷，种蔬菜的地占了它的 {f}，种蔬菜的地有多少公顷？",
    "一本书有 {a} 页，小红第一天看了它的 {f}，第一天看了多少页？",
    "果园里有 {a} 棵果树，苹果树占了它的 {f}，苹果树有多少棵？",
    "一桶油重 {a} 千克，用去了它的 {f}，用去了多少千克？",
]

# 分数除法应用题：已知一个数的几分之几是多少，求这个数
WORD_FRAC_DIV = [
    "一根绳子长 {a} 米，是另一根绳子的 {f}，另一根绳子长多少米？",
    "小明身高 {a} 厘米，是爸爸身高的 {f}，爸爸身高多少厘米？",
    "一本书已经看了 {a} 页，正好是全书的 {f}，这本书一共有多少页？",
    "果园里苹果树有 {a} 棵，是梨树的 {f}，梨树有多少棵？",
    "一辆汽车行驶了 {a} 千米，正好是全程的 {f}，全程长多少千米？",
]

# 连续求一个数的几分之几
WORD_FRAC_MUL2 = [
    "一本书有 {a} 页，第一天看了它的 {f1}，第二天看了第一天的 {f2}，第二天看了多少页？",
    "一堆煤有 {a} 吨，第一天运走了它的 {f1}，第二天运走了第一天的 {f2}，第二天运走了多少吨？",
    "一根绳子长 {a} 米，第一次用去它的 {f1}，第二次用去第一次的 {f2}，第二次用去多少米？",
    "果园里有 {a} 棵果树，苹果树占 {f1}，其中已经结果的苹果树占苹果树的 {f2}，已经结果的苹果树有多少棵？",
]

# 按比分配
RATIO_ALLOC_TPLS = [
    "把 {total} 个苹果按 {r} 分给甲、乙两人，甲分到（ ）个。",
    "学校把 {total} 盆花按 {r} 分给一班和二班，一班分到（ ）盆。",
    "调制 {total} 毫升的蜂蜜水，蜂蜜和水的比是 {r}，需要蜂蜜（ ）毫升。",
    "把 {total} 本书按 {r} 分给甲、乙两组，甲组分到（ ）本。",
    "一块长方形菜地周长是 {total} 米，长和宽的比是 {r}，这块菜地的长是（ ）米。",
]

# 百分数应用题
WORD_PERCENT = [
    "一件衣服原价 {base} 元，现在打 {d} 折，现价是（ ）元。",
    "一台电视机原价 {base} 元，商场促销打 {d} 折，买这台电视机要花（ ）元。",
    "去年小麦产量是 {base} 吨，今年增产 {c} 成，今年小麦产量是（ ）吨。",
    "一本故事书原价 {base} 元，书店打 {d} 折出售，买这本书可以少花（ ）元。",
]

# ---------------------------------------------------------------------------
# 知识点目录（原创编写）
# 字段：id / name / grade / volume / unit / description / prerequisites
# 编号按学习顺序排列；先修边只指向编号更小的知识点（保证无环）。
# 单元依据：人教版小学数学 6 年级上下册公开课标单元目录（2012 版）。
# ---------------------------------------------------------------------------

POINTS_SHANG = [
    # ---- 分数乘法 ----
    {"id": "own_g6_001", "name": "分数乘整数", "grade": 6, "volume": "上", "unit": "分数乘法",
     "description": "分数乘整数，用分数的分子和整数相乘的积作分子，分母不变，能约分的先约分。",
     "prerequisites": []},
    {"id": "own_g6_002", "name": "分数乘分数", "grade": 6, "volume": "上", "unit": "分数乘法",
     "description": "分数乘分数，用分子相乘的积作分子，分母相乘的积作分母，能约分的先约分。",
     "prerequisites": ["own_g6_001"]},
    {"id": "own_g6_003", "name": "分数乘法中的约分", "grade": 6, "volume": "上", "unit": "分数乘法",
     "description": "分数乘法计算时，先把能约分的数约分再相乘，结果要化成最简分数。",
     "prerequisites": ["own_g6_002"]},
    {"id": "own_g6_004", "name": "分数乘法混合运算", "grade": 6, "volume": "上", "unit": "分数乘法",
     "description": "分数混合运算按整数混合运算的顺序算，先乘除后加减，有括号先算括号里面的。",
     "prerequisites": ["own_g6_003"]},
    {"id": "own_g6_005", "name": "分数乘法应用题（一）", "grade": 6, "volume": "上", "unit": "分数乘法",
     "description": "求一个数的几分之几是多少，用这个数乘几分之几，单位“1”已知时直接用乘法。",
     "prerequisites": ["own_g6_002"]},
    {"id": "own_g6_006", "name": "分数乘法应用题（二）", "grade": 6, "volume": "上", "unit": "分数乘法",
     "description": "连续求一个数的几分之几是多少，分步找单位“1”，每一步都用乘法算。",
     "prerequisites": ["own_g6_005"]},
    # ---- 位置与方向（二） ----
    {"id": "own_g6_007", "name": "描述物体的位置", "grade": 6, "volume": "上", "unit": "位置与方向（二）",
     "description": "用方向、角度和距离描述物体的位置，如东偏北 30°方向 400 米处。",
     "prerequisites": ["own_g6_001"]},
    {"id": "own_g6_008", "name": "根据方向和距离确定位置", "grade": 6, "volume": "上", "unit": "位置与方向（二）",
     "description": "知道观测点、方向、角度和距离，就能在图上确定物体的位置；两个物体的位置是相对的。",
     "prerequisites": ["own_g6_007"]},
    {"id": "own_g6_009", "name": "位置与方向的综合应用", "grade": 6, "volume": "上", "unit": "位置与方向（二）",
     "description": "根据路线图描述行走路线，说清每一段的方向、角度和距离。",
     "prerequisites": ["own_g6_008"]},
    # ---- 分数除法 ----
    {"id": "own_g6_010", "name": "倒数的认识", "grade": 6, "volume": "上", "unit": "分数除法",
     "description": "乘积是 1 的两个数互为倒数，求一个数的倒数就是把它的分子和分母交换位置。",
     "prerequisites": ["own_g6_002"]},
    {"id": "own_g6_011", "name": "分数除以整数", "grade": 6, "volume": "上", "unit": "分数除法",
     "description": "分数除以整数（0 除外），等于分数乘这个整数的倒数。",
     "prerequisites": ["own_g6_010"]},
    {"id": "own_g6_012", "name": "一个数除以分数", "grade": 6, "volume": "上", "unit": "分数除法",
     "description": "一个数除以分数，等于这个数乘分数的倒数，这是分数除法的通用法则。",
     "prerequisites": ["own_g6_011"]},
    {"id": "own_g6_013", "name": "分数除法混合运算", "grade": 6, "volume": "上", "unit": "分数除法",
     "description": "分数四则混合运算按整数的运算顺序算，先乘除后加减，有括号先算括号里面的。",
     "prerequisites": ["own_g6_012"]},
    {"id": "own_g6_014", "name": "分数除法应用题（一）", "grade": 6, "volume": "上", "unit": "分数除法",
     "description": "已知一个数的几分之几是多少，求这个数，用除法算；也可以设未知数列方程。",
     "prerequisites": ["own_g6_012"]},
    {"id": "own_g6_015", "name": "分数除法应用题（二）", "grade": 6, "volume": "上", "unit": "分数除法",
     "description": "已知两个数的和与其中一个数是另一个数的几分之几，求这两个数，用除法或方程解。",
     "prerequisites": ["own_g6_014"]},
    # ---- 比 ----
    {"id": "own_g6_016", "name": "比的意义", "grade": 6, "volume": "上", "unit": "比",
     "description": "两个数的比表示两个数相除，比的前项除以后项所得的商叫作比值。",
     "prerequisites": ["own_g6_014"]},
    {"id": "own_g6_017", "name": "比的基本性质与化简比", "grade": 6, "volume": "上", "unit": "比",
     "description": "比的前项和后项同时乘或除以相同的数（0 除外），比值不变；化简比要化成最简整数比。",
     "prerequisites": ["own_g6_016"]},
    {"id": "own_g6_018", "name": "求比值", "grade": 6, "volume": "上", "unit": "比",
     "description": "求比值就是用比的前项除以后项，比值可以是分数、小数或整数。",
     "prerequisites": ["own_g6_017"]},
    {"id": "own_g6_019", "name": "按比分配", "grade": 6, "volume": "上", "unit": "比",
     "description": "把一个数量按一定的比分配给几部分，先求总份数，再按份数算出每部分是多少。",
     "prerequisites": ["own_g6_018"]},
    {"id": "own_g6_020", "name": "比的应用", "grade": 6, "volume": "上", "unit": "比",
     "description": "综合运用比的意义、化简比和按比分配解决实际问题，如已知比和一部分求另一部分。",
     "prerequisites": ["own_g6_019"]},
    # ---- 圆 ----
    {"id": "own_g6_021", "name": "圆的认识", "grade": 6, "volume": "上", "unit": "圆",
     "description": "圆是平面上的一种曲线图形，圆心决定圆的位置，半径决定圆的大小；同一圆里直径是半径的 2 倍。",
     "prerequisites": ["own_g6_001"]},
    {"id": "own_g6_022", "name": "圆的周长", "grade": 6, "volume": "上", "unit": "圆",
     "description": "圆的周长总是直径的 3 倍多一些，这个比值叫作圆周率，一般取 3.14；周长等于圆周率乘直径。",
     "prerequisites": ["own_g6_021"]},
    {"id": "own_g6_023", "name": "圆的面积", "grade": 6, "volume": "上", "unit": "圆",
     "description": "圆的面积等于圆周率乘半径的平方，把圆剪拼成长方形可以推导出面积公式。",
     "prerequisites": ["own_g6_022"]},
    {"id": "own_g6_024", "name": "圆环的面积", "grade": 6, "volume": "上", "unit": "圆",
     "description": "圆环的面积等于外圆面积减内圆面积，也就是圆周率乘外圆半径平方减内圆半径平方。",
     "prerequisites": ["own_g6_023"]},
    {"id": "own_g6_025", "name": "圆的组合图形面积", "grade": 6, "volume": "上", "unit": "圆",
     "description": "求组合图形中阴影部分的面积，用总面积减去空白部分的面积，或把图形割补后再算。",
     "prerequisites": ["own_g6_024"]},
    {"id": "own_g6_026", "name": "圆的实际应用", "grade": 6, "volume": "上", "unit": "圆",
     "description": "运用圆的周长和面积公式解决生活中的实际问题，如车轮滚动、圆形花坛的占地面积。",
     "prerequisites": ["own_g6_023"]},
    # ---- 百分数（一） ----
    {"id": "own_g6_027", "name": "百分数的意义与读写", "grade": 6, "volume": "上", "unit": "百分数（一）",
     "description": "百分数表示一个数是另一个数的百分之几，读作百分之几，写作百分号加数；百分数不能带单位。",
     "prerequisites": ["own_g6_002"]},
    {"id": "own_g6_028", "name": "百分数与分数、小数的互化", "grade": 6, "volume": "上", "unit": "百分数（一）",
     "description": "小数化百分数，小数点向右移两位再添上百分号；分数化百分数，先化成小数再化成百分数。",
     "prerequisites": ["own_g6_027"]},
    {"id": "own_g6_029", "name": "求百分率", "grade": 6, "volume": "上", "unit": "百分数（一）",
     "description": "求百分率就是求一个数是另一个数的百分之几，如发芽率、合格率、出勤率都用除法算。",
     "prerequisites": ["own_g6_028"]},
    {"id": "own_g6_030", "name": "求一个数的百分之几是多少", "grade": 6, "volume": "上", "unit": "百分数（一）",
     "description": "求一个数的百分之几是多少，用这个数乘百分之几，单位“1”已知时直接用乘法。",
     "prerequisites": ["own_g6_029"]},
    {"id": "own_g6_031", "name": "求比一个数多（或少）百分之几的数", "grade": 6, "volume": "上", "unit": "百分数（一）",
     "description": "求比一个数多百分之几的数，用这个数乘一加百分之几；少百分之几时乘一减百分之几。",
     "prerequisites": ["own_g6_030"]},
    # ---- 扇形统计图 ----
    {"id": "own_g6_032", "name": "认识扇形统计图", "grade": 6, "volume": "上", "unit": "扇形统计图",
     "description": "扇形统计图用整个圆表示总数，用大小不同的扇形表示各部分占总数的百分比。",
     "prerequisites": ["own_g6_027"]},
    {"id": "own_g6_033", "name": "根据扇形统计图计算数量", "grade": 6, "volume": "上", "unit": "扇形统计图",
     "description": "从扇形统计图读出各部分的百分比，再用总数乘百分比算出各部分的数量。",
     "prerequisites": ["own_g6_032"]},
    {"id": "own_g6_034", "name": "扇形统计图的综合应用", "grade": 6, "volume": "上", "unit": "扇形统计图",
     "description": "综合运用扇形统计图：比较各部分大小、算出各部分数量、判断哪一部分最多或最少。",
     "prerequisites": ["own_g6_033"]},
    # ---- 数学广角——数与形 ----
    {"id": "own_g6_035", "name": "连续奇数之和与平方数", "grade": 6, "volume": "上", "unit": "数学广角——数与形",
     "description": "从 1 开始的连续奇数之和等于加数个数的平方，如 1＋3＋5＝9＝3 的平方。",
     "prerequisites": ["own_g6_005"]},
    {"id": "own_g6_036", "name": "数与形的规律（一）", "grade": 6, "volume": "上", "unit": "数学广角——数与形",
     "description": "图形的个数按规律增加时，先找出第 1、2、3 个图形的个数，再写出第 n 个图形的个数。",
     "prerequisites": ["own_g6_035"]},
    {"id": "own_g6_037", "name": "数与形的综合应用", "grade": 6, "volume": "上", "unit": "数学广角——数与形",
     "description": "借助图形理解数的规律，用数的规律解释图形的变化，把数与形结合起来解决问题。",
     "prerequisites": ["own_g6_036"]},
]

POINTS_XIA = [
    # ---- 负数 ----
    {"id": "own_g6_038", "name": "负数的认识与读写", "grade": 6, "volume": "下", "unit": "负数",
     "description": "比 0 小的数叫作负数，在正数前面添上负号就是负数，0 既不是正数也不是负数。",
     "prerequisites": ["own_g6_001"]},
    {"id": "own_g6_039", "name": "在数轴上表示正数、0 和负数", "grade": 6, "volume": "下", "unit": "负数",
     "description": "数轴上 0 的右边是正数，左边是负数；负数越靠近 0 越大，越远离 0 越小。",
     "prerequisites": ["own_g6_038"]},
    {"id": "own_g6_040", "name": "比较负数的大小", "grade": 6, "volume": "下", "unit": "负数",
     "description": "正数都比负数大，0 比所有负数大；两个负数比较，负号后面的数越大，这个负数越小。",
     "prerequisites": ["own_g6_039"]},
    {"id": "own_g6_041", "name": "负数的实际应用", "grade": 6, "volume": "下", "unit": "负数",
     "description": "负数在生活里表示与正数相反的量，如零下温度、海平面以下的高度、支出和亏损。",
     "prerequisites": ["own_g6_040"]},
    # ---- 百分数（二） ----
    {"id": "own_g6_042", "name": "折扣", "grade": 6, "volume": "下", "unit": "百分数（二）",
     "description": "商店打几折，就是按原价的百分之几十出售；现价等于原价乘折扣，折扣越低越便宜。",
     "prerequisites": ["own_g6_030"]},
    {"id": "own_g6_043", "name": "成数", "grade": 6, "volume": "下", "unit": "百分数（二）",
     "description": "成数表示一个数是另一个数的十分之几，一成是十分之一，也就是 10%，增产几成就是增加百分之几十。",
     "prerequisites": ["own_g6_042"]},
    {"id": "own_g6_044", "name": "税率", "grade": 6, "volume": "下", "unit": "百分数（二）",
     "description": "应纳税额与各种收入的比率叫作税率；应纳税额等于收入乘税率。",
     "prerequisites": ["own_g6_043"]},
    {"id": "own_g6_045", "name": "利率", "grade": 6, "volume": "下", "unit": "百分数（二）",
     "description": "利息等于本金乘利率乘存期；到期取回的钱是本金加利息，本金是存入银行的钱。",
     "prerequisites": ["own_g6_044"]},
    {"id": "own_g6_046", "name": "生活与百分数", "grade": 6, "volume": "下", "unit": "百分数（二）",
     "description": "购物时比较不同商场的优惠方案：先算出每种方案实际要花的钱，再比一比哪种更划算。",
     "prerequisites": ["own_g6_045"]},
    # ---- 圆柱与圆锥 ----
    {"id": "own_g6_047", "name": "圆柱的认识", "grade": 6, "volume": "下", "unit": "圆柱与圆锥",
     "description": "圆柱由两个相等的圆形底面和一个曲面侧面组成，两个底面之间的距离是圆柱的高。",
     "prerequisites": ["own_g6_021"]},
    {"id": "own_g6_048", "name": "圆柱的表面积", "grade": 6, "volume": "下", "unit": "圆柱与圆锥",
     "description": "圆柱的表面积等于两个底面的面积加侧面的面积，侧面积等于底面周长乘高。",
     "prerequisites": ["own_g6_047"]},
    {"id": "own_g6_049", "name": "圆柱的体积", "grade": 6, "volume": "下", "unit": "圆柱与圆锥",
     "description": "圆柱的体积等于底面积乘高，底面是圆，所以体积等于圆周率乘半径平方再乘高。",
     "prerequisites": ["own_g6_048"]},
    {"id": "own_g6_050", "name": "圆锥的认识", "grade": 6, "volume": "下", "unit": "圆柱与圆锥",
     "description": "圆锥由一个圆形底面和一个曲面侧面组成，从顶点到底面圆心的距离是圆锥的高。",
     "prerequisites": ["own_g6_047"]},
    {"id": "own_g6_051", "name": "圆锥的体积", "grade": 6, "volume": "下", "unit": "圆柱与圆锥",
     "description": "圆锥的体积等于和它等底等高的圆柱体积的三分之一，也就是底面积乘高再除以 3。",
     "prerequisites": ["own_g6_050"]},
    {"id": "own_g6_052", "name": "圆柱与圆锥的关系", "grade": 6, "volume": "下", "unit": "圆柱与圆锥",
     "description": "等底等高的圆柱体积是圆锥体积的 3 倍；体积相等、底面积相等时，圆锥的高是圆柱的 3 倍。",
     "prerequisites": ["own_g6_049", "own_g6_051"]},
    {"id": "own_g6_053", "name": "圆柱与圆锥的综合应用", "grade": 6, "volume": "下", "unit": "圆柱与圆锥",
     "description": "综合运用圆柱和圆锥的表面积、体积公式解决实际问题，如水桶的容积、沙堆的体积。",
     "prerequisites": ["own_g6_052"]},
    # ---- 比例 ----
    {"id": "own_g6_054", "name": "比例的意义", "grade": 6, "volume": "下", "unit": "比例",
     "description": "表示两个比相等的式子叫作比例；比值相等的两个比可以组成比例。",
     "prerequisites": ["own_g6_016"]},
    {"id": "own_g6_055", "name": "比例的基本性质", "grade": 6, "volume": "下", "unit": "比例",
     "description": "在比例里，两个外项的积等于两个内项的积，可以用这个性质判断两个比能否组成比例。",
     "prerequisites": ["own_g6_054"]},
    {"id": "own_g6_056", "name": "解比例", "grade": 6, "volume": "下", "unit": "比例",
     "description": "求比例中的未知项叫作解比例，根据比例的基本性质把比例变成方程再求解。",
     "prerequisites": ["own_g6_055"]},
    {"id": "own_g6_057", "name": "正比例", "grade": 6, "volume": "下", "unit": "比例",
     "description": "两种相关联的量，一种量变化，另一种量也随着变化，而且比值一定，这两种量成正比例关系。",
     "prerequisites": ["own_g6_056"]},
    {"id": "own_g6_058", "name": "反比例", "grade": 6, "volume": "下", "unit": "比例",
     "description": "两种相关联的量，一种量变化，另一种量也随着变化，而且乘积一定，这两种量成反比例关系。",
     "prerequisites": ["own_g6_057"]},
    {"id": "own_g6_059", "name": "比例的应用", "grade": 6, "volume": "下", "unit": "比例",
     "description": "比例尺是图上距离与实际距离的比；根据比例尺可以求图上距离或实际距离，也可以画平面图。",
     "prerequisites": ["own_g6_056"]},
    # ---- 数学广角——鸽巢问题 ----
    {"id": "own_g6_060", "name": "鸽巢问题（一）", "grade": 6, "volume": "下", "unit": "数学广角——鸽巢问题",
     "description": "把物体放进抽屉里，总有一个抽屉里至少放进商加 1 个物体，先平均分再看余数。",
     "prerequisites": ["own_g6_001"]},
    {"id": "own_g6_061", "name": "鸽巢问题（二）", "grade": 6, "volume": "下", "unit": "数学广角——鸽巢问题",
     "description": "要保证拿到指定个数同种颜色的物体，最不利的情况是每种都拿到比指定个数少 1 个，再多拿 1 个。",
     "prerequisites": ["own_g6_060"]},
    {"id": "own_g6_062", "name": "鸽巢问题的综合应用", "grade": 6, "volume": "下", "unit": "数学广角——鸽巢问题",
     "description": "综合运用鸽巢原理解决实际问题：先找准物体总数和抽屉数，再用平均分加余数的方法判断。",
     "prerequisites": ["own_g6_061"]},
    # ---- 整理和复习 ----
    {"id": "own_g6_063", "name": "数与代数复习", "grade": 6, "volume": "下", "unit": "整理和复习",
     "description": "复习数的认识与运算：分数乘除法、比、百分数和比例，理清各部分知识之间的联系。",
     "prerequisites": ["own_g6_015", "own_g6_031"]},
    {"id": "own_g6_064", "name": "图形与几何复习", "grade": 6, "volume": "下", "unit": "整理和复习",
     "description": "复习图形与几何：圆的周长和面积、圆柱与圆锥的表面积和体积、位置与方向。",
     "prerequisites": ["own_g6_026", "own_g6_053"]},
    {"id": "own_g6_065", "name": "统计与概率复习", "grade": 6, "volume": "下", "unit": "整理和复习",
     "description": "复习统计：读懂扇形统计图，算出各部分的数量，比较各部分之间的大小关系。",
     "prerequisites": ["own_g6_034"]},
    {"id": "own_g6_066", "name": "综合复习与应用", "grade": 6, "volume": "下", "unit": "整理和复习",
     "description": "综合运用小学六年学过的知识解决实际问题：先找准数量关系，再选择合适的计算方法。",
     "prerequisites": ["own_g6_063", "own_g6_064", "own_g6_065"]},
]

POINTS = POINTS_SHANG + POINTS_XIA
POINTS_BY_ID = {p["id"]: p for p in POINTS}

# ---------------------------------------------------------------------------
# 出题器
# ---------------------------------------------------------------------------

def _pick_frac(rng):
    return rng.choice(FRAC_POOL)


def _stem_frac_mul(a, b, c, d=None):
    """分数乘法题干：a/b × c 或 a/b × c/d。"""
    if d is None:
        return f"{a}/{b} × {c} = （ ）"
    return f"{a}/{b} × {c}/{d} = （ ）"


def q_frac_arith(point_id, rng, p):
    """分数四则运算填空：题干为算式或应用题，答案为最简分数（字符串）。
    verify 存 ASCII 表达式，验算脚本用分数安全求值重算。"""
    form = p["form"]
    if form == "int_mul":
        a, b = map(int, _pick_frac(rng).split("/"))
        c = sample(rng, p["c"])
        expr = f"({a}/{b})*{c}"
        stem = _stem_frac_mul(a, b, c)
    elif form == "frac_mul":
        a, b = map(int, _pick_frac(rng).split("/"))
        c, d = map(int, _pick_frac(rng).split("/"))
        expr = f"({a}/{b})*({c}/{d})"
        stem = _stem_frac_mul(a, b, c, d)
    elif form == "int_div":
        a, b = map(int, _pick_frac(rng).split("/"))
        c = sample(rng, p["c"])
        expr = f"({a}/{b})/{c}"
        stem = f"{a}/{b} ÷ {c} = （ ）"
    elif form == "frac_div":
        a, b = map(int, _pick_frac(rng).split("/"))
        c, d = map(int, _pick_frac(rng).split("/"))
        expr = f"({a}/{b})/({c}/{d})"
        stem = f"{a}/{b} ÷ {c}/{d} = （ ）"
    elif form == "add":
        a, b = map(int, _pick_frac(rng).split("/"))
        c, d = map(int, _pick_frac(rng).split("/"))
        expr = f"({a}/{b})+({c}/{d})"
        stem = f"{a}/{b} ＋ {c}/{d} = （ ）"
    elif form == "sub":
        a, b = map(int, _pick_frac(rng).split("/"))
        c, d = map(int, _pick_frac(rng).split("/"))
        if Fraction(a, b) < Fraction(c, d):
            a, b, c, d = c, d, a, b
        expr = f"({a}/{b})-({c}/{d})"
        stem = f"{a}/{b} － {c}/{d} = （ ）"
    elif form == "mixed":
        # 混合运算：采样到中间结果与最终结果都不为负为止（最多试 500 次）
        for _ in range(500):
            a, b = map(int, _pick_frac(rng).split("/"))
            c, d = map(int, _pick_frac(rng).split("/"))
            e, f = map(int, _pick_frac(rng).split("/"))
            op1, op2 = p["ops"]
            v1 = eval_frac_expr(f"({a}/{b}){op1}({c}/{d})")
            if v1 < 0:
                continue
            v2 = eval_frac_expr(f"({v1.numerator}/{v1.denominator}){op2}({e}/{f})")
            if v2 < 0:
                continue
            break
        else:
            raise ValueError(f"混合运算 500 次采样后仍有负数：{form} {p}")
        expr = f"({a}/{b}){op1}({c}/{d}){op2}({e}/{f})"
        show = {"*": "×", "+": "＋", "-": "－", "/": "÷"}
        stem = f"{a}/{b} {show[op1]} {c}/{d} {show[op2]} {e}/{f} = （ ）"
    elif form == "word_mul":
        # 求一个数的几分之几：取 a 为分母的倍数，结果为整数页/米/元
        f = _pick_frac(rng)
        q_den = int(f.split("/")[1])
        lo, hi = p["a"]
        k_lo = -(-lo // q_den)
        k_hi = hi // q_den
        if k_hi < k_lo:
            raise ValueError(f"word_mul 无法采样整除的数：{p} {f}")
        a = q_den * rng.randint(k_lo, k_hi)
        tpl = rng.choice(WORD_FRAC_MUL)
        stem = tpl.format(a=a, f=f)
        expr = f"{a}*({f})"
    elif form == "word_div_int":
        # 把一个分数平均分成几份：如“把 3/4 千克糖平均分成 3 份”
        f = _pick_frac(rng)
        c = sample(rng, p["c"])
        tpl = rng.choice([
            "把 {f} 千克糖平均分成 {c} 份，每份多少千克？",
            "把 {f} 米长的绳子平均剪成 {c} 段，每段长多少米？",
            "{f} 升果汁，平均倒进 {c} 个杯子，每个杯子倒了多少升？",
        ])
        stem = tpl.format(f=f, c=c)
        expr = f"({f})/{c}"
    elif form == "word_div":
        # 已知一个数的几分之几是多少：取 a 为分子的倍数，结果为整数
        f = _pick_frac(rng)
        p_num = int(f.split("/")[0])
        lo, hi = p["a"]
        k_lo = -(-lo // p_num)
        k_hi = hi // p_num
        if k_hi < k_lo:
            raise ValueError(f"word_div 无法采样整除的数：{p} {f}")
        a = p_num * rng.randint(k_lo, k_hi)
        tpl = rng.choice(WORD_FRAC_DIV)
        stem = tpl.format(a=a, f=f)
        expr = f"{a}/({f})"
    elif form == "word_mul2":
        # 连续求一个数的几分之几：取 a 为两个分母乘积的倍数，结果为整数
        f1 = _pick_frac(rng)
        f2 = _pick_frac(rng)
        m = int(f1.split("/")[1]) * int(f2.split("/")[1])
        lo, hi = p["a"]
        k_lo = -(-lo // m)
        k_hi = hi // m
        if k_hi < k_lo:
            raise ValueError(f"word_mul2 无法采样整除的数：{p} {f1} {f2}")
        a = m * rng.randint(k_lo, k_hi)
        tpl = rng.choice(WORD_FRAC_MUL2)
        stem = tpl.format(a=a, f1=f1, f2=f2)
        expr = f"{a}*({f1})*({f2})"
    elif form == "word_mul2_rest":
        f1 = _pick_frac(rng)
        f2 = _pick_frac(rng)
        m = int(f1.split("/")[1]) * int(f2.split("/")[1])
        lo, hi = p["a"]
        k_lo = -(-lo // m)
        k_hi = hi // m
        if k_hi < k_lo:
            raise ValueError(f"word_mul2_rest 无法采样整除的数：{p} {f1} {f2}")
        a = m * rng.randint(k_lo, k_hi)
        stem = (f"一本书有 {a} 页，小红第一天看了它的 {f1}，"
                f"第二天看了余下的 {f2}，第二天看了多少页？")
        expr = f"{a}*(1-{f1})*({f2})"
    elif form == "word_sum":
        # 两数之和与比：甲乙两数之和是 a，甲数是乙数的 f，求乙。
        # a/(1+f) 须为整数：f = p/q（最简）时，1+f = (p+q)/q，
        # 取 a 为 (p+q) 的倍数即可。
        f = _pick_frac(rng)
        p_num, q_den = map(int, f.split("/"))
        m = p_num + q_den
        lo, hi = p["a"]
        k_lo = -(-lo // m)
        k_hi = hi // m
        if k_hi < k_lo:
            raise ValueError(f"word_sum 无法采样整除的和：{p} {f}")
        a = m * rng.randint(k_lo, k_hi)
        stem = (f"甲、乙两数的和是 {a}，甲数是乙数的 {f}，"
                f"乙数是多少？")
        expr = f"{a}/(1+{f})"
    else:
        raise ValueError(f"未知 frac_arith 形式：{form}")
    ans = fmt_frac(eval_frac_expr(expr))
    return {"point_id": point_id, "kind": "frac_arith",
            "stem": stem, "answer": ans,
            "verify": {"kind": "frac_arith", "expr": expr}}


def q_frac_missing(point_id, rng, p):
    """分数求未知数：把算式里的一个数挖空。"""
    op = p["op"]
    missing = p["missing"]
    for _ in range(500):
        a = frac_of(_pick_frac(rng))
        b = frac_of(_pick_frac(rng))
        if op == "*":
            total = a * b
        elif op == "+":
            total = a + b
        elif op == "-":
            if a < b:
                continue
            total = a - b
        else:
            if b == 0:
                continue
            total = a / b
        if missing == "a":
            show_a, show_b, show_t = "（ ）", fmt_frac(b), fmt_frac(total)
            ans = fmt_frac(a)
        elif missing == "b":
            show_a, show_b, show_t = fmt_frac(a), "（ ）", fmt_frac(total)
            ans = fmt_frac(b)
        else:
            show_a, show_b, show_t = fmt_frac(a), fmt_frac(b), "（ ）"
            ans = fmt_frac(total)
        show_op = {"*": "×", "+": "＋", "-": "－", "/": "÷"}[op]
        stem = f"{show_a} {show_op} {show_b} = {show_t}"
        verify = {"kind": "frac_missing", "op": op,
                  "a": None if missing == "a" else fmt_frac(a),
                  "b": None if missing == "b" else fmt_frac(b),
                  "total": fmt_frac(total), "missing": missing}
        return {"point_id": point_id, "kind": "frac_missing",
                "stem": stem, "answer": ans, "verify": verify}
    raise ValueError(f"无法采样分数求未知数：{p}")


def q_frac_compare(point_id, rng, p):
    """分数比大小：填＞、＜或＝；可比较算式结果与一个分数（积与因数）。"""
    for _ in range(200):
        a = frac_of(_pick_frac(rng))
        b = frac_of(_pick_frac(rng))
        if a == b and rng.random() < 0.75:
            continue
        break
    if p.get("as_product"):
        # 比较 a×b 与 a：题干写算式，verify 存算出的两个分数
        prod = a * b
        stem = f"在○里填上＞、＜或＝：{fmt_frac(a)} × {fmt_frac(b)} ○ {fmt_frac(a)}"
        va, vb = prod, a
    else:
        stem = f"在○里填上＞、＜或＝：{fmt_frac(a)} ○ {fmt_frac(b)}"
        va, vb = a, b
    ans = ">" if va > vb else ("<" if va < vb else "=")
    return {"point_id": point_id, "kind": "frac_compare",
            "stem": stem, "answer": ans,
            "verify": {"kind": "frac_compare", "a": fmt_frac(va), "b": fmt_frac(vb)}}


def q_reciprocal(point_id, rng, p):
    """求倒数：分数、整数或小数。"""
    kind = p["value"]
    if kind == "frac":
        v = _pick_frac(rng)
        ans = fmt_frac(Fraction(1, 1) / frac_of(v))
        stem = f"{v} 的倒数是（ ）。"
        verify = {"kind": "reciprocal", "value": v}
    elif kind == "int":
        v = sample(rng, p["n"])
        ans = fmt_frac(Fraction(1, v))
        stem = f"{v} 的倒数是（ ）。"
        verify = {"kind": "reciprocal", "value": str(v)}
    else:
        v = sample(rng, p["dec"])
        ans = fmt_frac(Fraction(1, 1) / frac_of(v))
        stem = f"{v} 的倒数是（ ）。"
        verify = {"kind": "reciprocal", "value": str(v)}
    return {"point_id": point_id, "kind": "reciprocal",
            "stem": stem, "answer": ans, "verify": verify}


def _ratio_reduce(fa, fb):
    """两个 Fraction 的比化成最简整数比 'p:q'。"""
    r = fa / fb
    return f"{r.numerator}:{r.denominator}"


def q_ratio(point_id, rng, p):
    """化简比：整数比、分数比或小数比，答案为 'p:q'。"""
    form = p["form"]
    if form == "int":
        for _ in range(200):
            a = sample(rng, p["a"])
            b = sample(rng, p["b"])
            if gcd(a, b) > 1:
                break
        stem = f"化简比：{a}:{b} = （ ）"
        verify = {"kind": "ratio", "a": a, "b": b}
    elif form == "frac":
        a = _pick_frac(rng)
        b = _pick_frac(rng)
        stem = f"化简比：{a}:{b} = （ ）"
        verify = {"kind": "ratio", "a": a, "b": b}
    else:
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        stem = f"化简比：{a}:{b} = （ ）"
        verify = {"kind": "ratio", "a": str(a), "b": str(b)}
    fa, fb = frac_of(verify["a"]), frac_of(verify["b"])
    return {"point_id": point_id, "kind": "ratio",
            "stem": stem, "answer": _ratio_reduce(fa, fb), "verify": verify}


def q_ratio_value(point_id, rng, p):
    """求比值：答案为最简分数（字符串）或整数。"""
    form = p["form"]
    if form == "int":
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        stem = f"求比值：{a}:{b} = （ ）"
        verify = {"kind": "ratio_value", "a": a, "b": b}
    elif form == "frac":
        a = _pick_frac(rng)
        b = _pick_frac(rng)
        stem = f"求比值：{a}:{b} = （ ）"
        verify = {"kind": "ratio_value", "a": a, "b": b}
    else:
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        stem = f"小明 {a} 分钟跑了 {b} 米，小明跑步的路程与时间的比值是（ ）。"
        verify = {"kind": "ratio_value", "a": b, "b": a}
    fa, fb = frac_of(verify["a"]), frac_of(verify["b"])
    return {"point_id": point_id, "kind": "ratio_value",
            "stem": stem, "answer": fmt_frac(fa / fb), "verify": verify}


def q_ratio_alloc(point_id, rng, p):
    """按比分配：总数按 parts 分配，问第 ask 部分是多少。"""
    parts = list(p["parts"])
    ask = p["ask"]
    s = sum(parts)
    tpl = rng.choice(RATIO_ALLOC_TPLS)
    if "菜地" in tpl:
        # 菜地题：长 =（周长÷2）× 长份数/总份数；长份数要大于宽份数，
        # 先保证半周长能被总份数整除
        if parts[0] < parts[1]:
            parts = [parts[1], parts[0]]
        total = sample(rng, p["total"])
        half = total // 2
        if half % s != 0:
            half = (half // s + 1) * s
        total = half * 2
        ans = half * parts[ask] // s
        stem = tpl.format(total=total, r=":".join(str(x) for x in parts))
        return {"point_id": point_id, "kind": "ratio_alloc",
                "stem": stem, "answer": ans,
                "verify": {"kind": "ratio_alloc", "total": half,
                           "parts": parts, "ask": ask}}
    total = sample(rng, p["total"])
    if total % s != 0:
        total = (total // s + 1) * s
    ans = total * parts[ask] // s
    stem = tpl.format(total=total, r=":".join(str(x) for x in parts))
    return {"point_id": point_id, "kind": "ratio_alloc",
            "stem": stem, "answer": ans,
            "verify": {"kind": "ratio_alloc", "total": total, "parts": parts, "ask": ask}}


def q_ratio_part(point_id, rng, p):
    """已知比和其中一部分的量，求另一部分的量。"""
    from_part = p["from_part"]
    to_part = p["to_part"]
    value = sample(rng, p["value"])
    if value % from_part != 0:
        value = (value // from_part + 1) * from_part
    ans = value * to_part // from_part
    stem = (f"甲、乙两数的比是 {from_part}:{to_part}，"
            f"甲数是 {value}，乙数是（ ）。")
    return {"point_id": point_id, "kind": "ratio_part",
            "stem": stem, "answer": ans,
            "verify": {"kind": "ratio_part", "value": value,
                       "from_part": from_part, "to_part": to_part}}


def q_dec_arith(point_id, rng, p):
    """小数算式填空：圆、圆柱、圆锥的周长、面积与体积，π 取 3.14。
    题干用中文，verify 存 ASCII 表达式，答案为整数或小数（JSON 数字）。"""
    form = p["form"]
    if form == "circle_c_r":
        r = sample(rng, p["r"])
        expr = f"2*3.14*{r}"
        stem = f"圆的半径是 {r} 厘米，它的周长是（ ）厘米。"
    elif form == "circle_c_d":
        d = sample(rng, p["d"])
        expr = f"3.14*{d}"
        stem = f"圆的直径是 {d} 厘米，它的周长是（ ）厘米。"
    elif form == "circle_s":
        r = sample(rng, p["r"])
        expr = f"3.14*{r}*{r}"
        stem = f"圆的半径是 {r} 厘米，它的面积是（ ）平方厘米。"
    elif form == "ring":
        R = sample(rng, p["R"])
        r = sample(rng, p["r"])
        if r >= R:
            r = R - 1
        expr = f"3.14*({R}*{R}-{r}*{r})"
        stem = (f"一个圆环，外圆半径是 {R} 厘米，内圆半径是 {r} 厘米，"
                f"这个圆环的面积是（ ）平方厘米。")
    elif form == "combo":
        a = sample(rng, p["a"])
        r = a // 2
        expr = f"{a}*{a}-3.14*{r}*{r}"
        stem = (f"边长 {a} 厘米的正方形里有一个最大的圆，"
                f"阴影部分的面积是（ ）平方厘米。")
    elif form == "combo_rect":
        w = sample(rng, p["w"])
        h = sample(rng, p["h"])
        r = h // 2
        expr = f"{w}*{h}-3.14*{r}*{r}"
        stem = (f"长 {w} 厘米、宽 {h} 厘米的长方形里画一个最大的圆，"
                f"剩下的面积是（ ）平方厘米。")
    elif form == "wheel":
        d = sample(rng, p["d"])
        n = sample(rng, p["n"])
        expr = f"3.14*{d}*{n}"
        stem = (f"一辆自行车车轮的直径是 {d} 米，车轮滚动 {n} 圈，"
                f"前进（ ）米。")
    elif form == "cyl_surface":
        r = sample(rng, p["r"])
        h = sample(rng, p["h"])
        expr = f"2*3.14*{r}*{r}+2*3.14*{r}*{h}"
        stem = (f"一个圆柱的底面半径是 {r} 厘米，高是 {h} 厘米，"
                f"它的表面积是（ ）平方厘米。")
    elif form == "cyl_volume":
        r = sample(rng, p["r"])
        h = sample(rng, p["h"])
        expr = f"3.14*{r}*{r}*{h}"
        stem = (f"一个圆柱的底面半径是 {r} 厘米，高是 {h} 厘米，"
                f"它的体积是（ ）立方厘米。")
    elif form == "cone_volume":
        r = sample(rng, p["r"])
        h = sample(rng, p["h"])
        expr = f"3.14*{r}*{r}*{h}/3"
        stem = (f"一个圆锥的底面半径是 {r} 厘米，高是 {h} 厘米，"
                f"它的体积是（ ）立方厘米。")
    elif form == "cyl_cone_rel":
        v = sample(rng, p["v"])
        expr = f"{v}/3"
        stem = (f"一个圆柱和一个圆锥等底等高，圆柱的体积是 {v} 立方厘米，"
                f"圆锥的体积是（ ）立方厘米。")
    elif form == "cyl_cone_rel2":
        v = sample(rng, p["v"])
        expr = f"{v}*3"
        stem = (f"一个圆柱和一个圆锥等底等高，圆锥的体积是 {v} 立方厘米，"
                f"圆柱的体积是（ ）立方厘米。")
    elif form == "bucket":
        r = sample(rng, p["r"])
        h = sample(rng, p["h"])
        expr = f"3.14*{r}*{r}*{h}"
        stem = (f"一个圆柱形水桶，底面半径是 {r} 分米，高是 {h} 分米，"
                f"这个水桶能装水（ ）升。")
    else:
        raise ValueError(f"未知 dec_arith 形式：{form}")
    ans = num_answer(eval_frac_expr(expr))
    return {"point_id": point_id, "kind": "dec_arith",
            "stem": stem, "answer": ans,
            "verify": {"kind": "dec_arith", "expr": expr}}


def q_percent_num(point_id, rng, p):
    """百分数数量计算：求一个数的百分之几、多/少百分之几、折扣、成数、税率、利率。"""
    mode = p["mode"]
    if mode == "of":
        base = sample(rng, p["base"])
        rate = sample(rng, p["rate"])
        ans = num_answer(Fraction(base) * frac_of(rate) / 100)
        stem = f"{base} 的 {rate}% 是（ ）。"
        verify = {"kind": "percent_num", "base": base, "rate": rate, "mode": "of"}
    elif mode == "more":
        base = sample(rng, p["base"])
        rate = sample(rng, p["rate"])
        ans = num_answer(Fraction(base) * (1 + frac_of(rate) / 100))
        stem = f"比 {base} 多 {rate}% 的数是（ ）。"
        verify = {"kind": "percent_num", "base": base, "rate": rate, "mode": "more"}
    elif mode == "less":
        base = sample(rng, p["base"])
        rate = sample(rng, p["rate"])
        ans = num_answer(Fraction(base) * (1 - frac_of(rate) / 100))
        stem = f"比 {base} 少 {rate}% 的数是（ ）。"
        verify = {"kind": "percent_num", "base": base, "rate": rate, "mode": "less"}
    elif mode == "discount":
        price = sample(rng, p["price"])
        d = sample(rng, p["discount"])
        ans = num_answer(Fraction(price) * d / 10)
        stem = f"一件衣服原价 {price} 元，打 {d} 折出售，现价是（ ）元。"
        verify = {"kind": "percent_num", "base": price, "rate": d, "mode": "discount"}
    elif mode == "discount_save":
        price = sample(rng, p["price"])
        d = sample(rng, p["discount"])
        ans = num_answer(Fraction(price) * (10 - d) / 10)
        stem = f"一本故事书原价 {price} 元，书店打 {d} 折出售，买这本书可以少花（ ）元。"
        verify = {"kind": "percent_num", "base": price, "rate": d, "mode": "discount_save"}
    elif mode == "cheng_more":
        base = sample(rng, p["base"])
        c = sample(rng, p["cheng"])
        ans = num_answer(Fraction(base) * (10 + c) / 10)
        stem = f"去年小麦产量是 {base} 吨，今年增产 {c} 成，今年小麦产量是（ ）吨。"
        verify = {"kind": "percent_num", "base": base, "rate": c, "mode": "cheng_more"}
    elif mode == "cheng_less":
        base = sample(rng, p["base"])
        c = sample(rng, p["cheng"])
        ans = num_answer(Fraction(base) * (10 - c) / 10)
        stem = f"去年粮食产量是 {base} 吨，今年减产 {c} 成，今年粮食产量是（ ）吨。"
        verify = {"kind": "percent_num", "base": base, "rate": c, "mode": "cheng_less"}
    elif mode == "tax":
        amount = sample(rng, p["amount"])
        rate = sample(rng, p["rate"])
        ans = num_answer(Fraction(amount) * frac_of(rate) / 100)
        stem = f"一家饭店 10 月份的营业额是 {amount} 元，按 {rate}% 缴纳营业税，应纳税（ ）元。"
        verify = {"kind": "percent_num", "base": amount, "rate": rate, "mode": "tax"}
    elif mode == "interest":
        principal = sample(rng, p["principal"])
        rate = sample(rng, p["rate"])
        years = sample(rng, p["years"])
        ans = num_answer(Fraction(principal) * frac_of(rate) / 100 * years)
        stem = (f"小明把 {principal} 元存入银行，年利率是 {rate}%，存期 {years} 年，"
                f"到期可得利息（ ）元。")
        verify = {"kind": "percent_num", "base": principal, "rate": rate,
                  "mode": "interest", "years": years}
    elif mode == "interest_total":
        principal = sample(rng, p["principal"])
        rate = sample(rng, p["rate"])
        years = sample(rng, p["years"])
        ans = num_answer(Fraction(principal) * (1 + frac_of(rate) / 100 * years))
        stem = (f"小明把 {principal} 元存入银行，年利率是 {rate}%，存期 {years} 年，"
                f"到期后一共可以取回（ ）元。")
        verify = {"kind": "percent_num", "base": principal, "rate": rate,
                  "mode": "interest_total", "years": years}
    else:
        raise ValueError(f"未知 percent_num 模式：{mode}")
    return {"point_id": point_id, "kind": "percent_num",
            "stem": stem, "answer": ans, "verify": verify}


def q_percent_rate(point_id, rng, p):
    """求百分率：发芽率、合格率、出勤率等，答案为 '80%'。"""
    scene = p["scene"]
    whole = sample(rng, p["whole"])
    pct = sample(rng, p["pct"])
    if whole * pct % 100 != 0:
        whole = 100
    part = whole * pct // 100
    if scene == "germ":
        stem = f"{whole} 粒种子，发芽了 {part} 粒，发芽率是（ ）。"
    elif scene == "pass":
        stem = f"全班 {whole} 人，考试及格了 {part} 人，及格率是（ ）。"
    elif scene == "attend":
        stem = f"全班 {whole} 人，今天出勤 {part} 人，出勤率是（ ）。"
    elif scene == "good":
        stem = f"一批产品 {whole} 个，合格 {part} 个，合格率是（ ）。"
    else:
        stem = f"果园里有 {whole} 棵果树，其中苹果树有 {part} 棵，苹果树占（ ）。"
    return {"point_id": point_id, "kind": "percent_rate",
            "stem": stem, "answer": fmt_percent(Fraction(part, whole)),
            "verify": {"kind": "percent_rate", "part": part, "whole": whole}}


def q_percent_convert(point_id, rng, p):
    """百分数与分数、小数的互化，答案为字符串。"""
    mode = p["mode"]
    if mode == "dec_to_pct":
        dec = sample(rng, p["dec"])
        ans = fmt_percent(frac_of(dec))
        stem = f"{dec} 化成百分数是（ ）。"
        verify = {"kind": "percent_convert", "value": str(dec), "mode": "dec_to_pct"}
    elif mode == "frac_to_pct":
        f = _pick_frac(rng)
        ans = fmt_percent(frac_of(f))
        stem = f"{f} 化成百分数是（ ）。"
        verify = {"kind": "percent_convert", "value": f, "mode": "frac_to_pct"}
    elif mode == "pct_to_dec":
        pct = sample(rng, p["pct"])
        ans = decimal_str(Fraction(pct, 100))
        stem = f"{pct}% 化成小数是（ ）。"
        verify = {"kind": "percent_convert", "value": str(pct), "mode": "pct_to_dec"}
    else:
        pct = sample(rng, p["pct"])
        ans = fmt_frac(Fraction(pct, 100))
        stem = f"{pct}% 化成分数是（ ）。"
        verify = {"kind": "percent_convert", "value": str(pct), "mode": "pct_to_frac"}
    return {"point_id": point_id, "kind": "percent_convert",
            "stem": stem, "answer": ans, "verify": verify}


def q_proportion(point_id, rng, p):
    """解比例：a:b = c:d，挖掉其中一项求未知数。"""
    missing = p["missing"]
    for _ in range(500):
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        c = sample(rng, p["c"])
        # 避免退化的比例（如 5:5 = 5:5），三个已知数应互不相同
        if len({a, b, c}) < 3:
            continue
        # 由 a:b = c:d 得 d = b*c/a；要求整除
        if (b * c) % a != 0:
            continue
        d = b * c // a
        vals = {"a": a, "b": b, "c": c, "d": d}
        show = {k: ("（ ）" if k == missing else str(v)) for k, v in vals.items()}
        stem = f"解比例：{show['a']}:{show['b']} = {show['c']}:{show['d']}，未知数是（ ）。"
        verify = {"kind": "proportion",
                  "a": None if missing == "a" else a,
                  "b": None if missing == "b" else b,
                  "c": None if missing == "c" else c,
                  "d": None if missing == "d" else d,
                  "missing": missing}
        return {"point_id": point_id, "kind": "proportion",
                "stem": stem, "answer": vals[missing], "verify": verify}
    raise ValueError(f"无法采样解比例：{p}")


def q_scale(point_id, rng, p):
    """比例尺：图上距离求实际距离，或实际距离求图上距离。"""
    form = p["form"]
    if form == "to_real":
        map_cm = sample(rng, p["map_cm"])
        scale = sample(rng, p["scale"])
        ans = map_cm * scale // 100
        stem = (f"一幅地图的比例尺是 1:{scale}，图上 {map_cm} 厘米表示的"
                f"实际距离是（ ）米。")
        verify = {"kind": "scale", "map_cm": map_cm, "scale": scale}
    else:
        # 实际距离求图上距离：先定图上距离（厘米），再反推实际距离（千米），
        # 保证结果一定是整数
        scale = sample(rng, p["scale"])
        map_cm = sample(rng, p["map_cm"])
        real_km = map_cm * scale // 100000
        ans = map_cm
        stem = (f"甲、乙两地实际距离 {real_km} 千米，在比例尺是 1:{scale} 的地图上，"
                f"图上距离是（ ）厘米。")
        verify = {"kind": "scale_rev", "real_km": real_km, "scale": scale}
    return {"point_id": point_id, "kind": "scale_rev" if form == "to_map" else "scale",
            "stem": stem, "answer": ans, "verify": verify}


def q_chart_count(point_id, rng, p):
    """扇形统计图：总数 × 百分比 = 各部分数量。"""
    total = sample(rng, p["total"])
    pct = sample(rng, p["pct"])
    if total * pct % 100 != 0:
        total = 100
    part = total * pct // 100
    item = sample(rng, p["items"])
    stem = (f"六（1）班有 {total} 人，喜欢{item}的占 {pct}%，"
            f"喜欢{item}的有（ ）人。")
    return {"point_id": point_id, "kind": "chart_count",
            "stem": stem, "answer": part,
            "verify": {"kind": "chart_count", "total": total, "percent": pct}}


def q_chart_rate(point_id, rng, p):
    """扇形统计图：部分数量 ÷ 总数 = 百分比。"""
    total = sample(rng, p["total"])
    pct = sample(rng, p["pct"])
    if total * pct % 100 != 0:
        total = 100
    part = total * pct // 100
    item = sample(rng, p["items"])
    stem = (f"全校有 {total} 人，其中喜欢{item}的有 {part} 人，"
            f"喜欢{item}的占（ ）。")
    return {"point_id": point_id, "kind": "chart_rate",
            "stem": stem, "answer": fmt_percent(Fraction(part, total)),
            "verify": {"kind": "chart_rate", "part": part, "total": total}}


def q_pigeon(point_id, rng, p):
    """鸽巢问题：至少数（平均分加余数）或保证数（最不利情况加 1）。"""
    mode = p["mode"]
    if mode == "atleast":
        n = sample(rng, p["n"])
        k = sample(rng, p["k"])
        ans = (n - 1) // k + 1
        item, measure = sample(rng, p["items"])
        box = sample(rng, p["boxes"])
        stem = (f"把 {n} {measure}{item}放进 {k} 个{box}里，"
                f"总有一个{box}里至少有（ ）{measure}{item}。")
        verify = {"kind": "pigeon", "mode": "atleast", "n": n, "k": k}
    else:
        colors = sample(rng, p["colors"])
        need = sample(rng, p["need"])
        ans = (need - 1) * colors + 1
        color_names = {3: "红、黄、蓝", 4: "红、黄、蓝、绿"}[colors]
        color_word = {3: "三种", 4: "四种"}[colors]
        stem = (f"口袋里有{color_names}{color_word}颜色的球各 10 个，"
                f"至少摸出（ ）个球，才能保证有 {need} 个同色的球。")
        verify = {"kind": "pigeon", "mode": "draw", "colors": colors, "need": need}
    return {"point_id": point_id, "kind": "pigeon",
            "stem": stem, "answer": ans, "verify": verify}


def q_pattern_num(point_id, rng, p):
    """数与形：连续奇数之和等于平方数；图形个数按等差规律增加。"""
    formula = p["formula"]
    if formula == "odd_sum":
        n = sample(rng, p["n"])
        terms = "＋".join(str(2 * i + 1) for i in range(n))
        stem = f"{terms} = （ ）"
        return {"point_id": point_id, "kind": "pattern_num",
                "stem": stem, "answer": n * n,
                "verify": {"kind": "pattern_num", "formula": "odd_sum", "n": n}}
    a = sample(rng, p["a"])
    b = sample(rng, p["b"])
    n = sample(rng, p["n"])
    terms = [a * i + b for i in (1, 2, 3)]
    stem = (f"第 1 个图形有 {terms[0]} 个小正方形，第 2 个图形有 {terms[1]} 个，"
            f"第 3 个图形有 {terms[2]} 个，第 {n} 个图形有（ ）个小正方形。")
    return {"point_id": point_id, "kind": "pattern_num",
            "stem": stem, "answer": a * n + b,
            "verify": {"kind": "pattern_num", "formula": "linear",
                       "a": a, "b": b, "n": n, "terms": terms}}


def q_direction(point_id, rng, p):
    """位置与方向：相对位置的方向正好相反，角度和距离不变。
    方向只能是“东/西偏北/南”或“北/南偏东/西”的组合。"""
    d1, d2 = rng.choice([("东", "北"), ("东", "南"), ("西", "北"), ("西", "南"),
                         ("北", "东"), ("北", "西"), ("南", "东"), ("南", "西")])
    angle = sample(rng, p["angle"])
    rev = {"东": "西", "西": "东", "南": "北", "北": "南"}
    if p.get("bearing_only"):
        stem = f"小红在小明{d1}偏{d2} {angle}°方向，小明在小红（ ）方向。"
        ans = f"{rev[d1]}偏{rev[d2]} {angle}°"
        verify = {"kind": "direction", "d1": d1, "d2": d2, "angle": angle}
    else:
        dist = sample(rng, p["dist"])
        stem = (f"小明在小红的{d1}偏{d2} {angle}°方向 {dist} 米处，"
                f"小红在小明的（ ）。")
        ans = f"{rev[d1]}偏{rev[d2]} {angle}°方向 {dist} 米处"
        verify = {"kind": "direction", "d1": d1, "d2": d2,
                  "angle": angle, "dist": dist}
    return {"point_id": point_id, "kind": "direction",
            "stem": stem, "answer": ans, "verify": verify}


def q_arith(point_id, rng, p):
    """整数算式填空：题干为算式，答案为得数；verify 存算式文本。"""
    expr = p["expr"]
    ans = eval_frac_expr(expr)
    if ans.denominator != 1:
        raise ValueError(f"整数算式结果不是整数：{expr} = {ans}")
    stem = expr.replace("*", " × ").replace("-", " － ").replace("+", " ＋ ") \
        .replace("(", "（").replace(")", "）")
    stem = f"{stem} = （ ）"
    return {"point_id": point_id, "kind": "arith",
            "stem": stem, "answer": ans.numerator,
            "verify": {"kind": "arith", "expr": expr}}


def q_compare(point_id, rng, p):
    """比大小：填＞、＜或＝，可比较负数。"""
    for _ in range(200):
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        if a == b and rng.random() < 0.75:
            continue
        break
    ans = ">" if a > b else ("<" if a < b else "=")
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

# ---------------------------------------------------------------------------
# 出题规格：每点 4 道。格式为 (kind, params)，由 BUILDERS 分发。
# kind 清单：frac_arith / frac_missing / frac_compare / reciprocal /
# ratio / ratio_value / ratio_alloc / ratio_part / dec_arith /
# percent_num / percent_rate / percent_convert / proportion / scale /
# chart_count / chart_rate / pigeon / pattern_num / direction /
# arith / compare / choice
# ---------------------------------------------------------------------------

DIR_P = {"angle": [20, 25, 30, 35, 40, 45, 50, 60],
         "dist": [100, 200, 300, 400, 500, 600]}
DIR_B = {"bearing_only": True, "angle": [20, 25, 30, 35, 40, 45, 50, 60]}

SPECS_SHANG = {
    "own_g6_001": [
        ("frac_arith", {"form": "int_mul", "c": (2, 5)}),
        ("frac_arith", {"form": "int_mul", "c": (3, 6)}),
        ("frac_arith", {"form": "word_mul", "a": (6, 24)}),
        ("frac_arith", {"form": "int_mul", "c": (2, 4)}),
    ],
    "own_g6_002": [
        ("frac_arith", {"form": "frac_mul"}),
        ("frac_arith", {"form": "frac_mul"}),
        ("frac_compare", {"as_product": True}),
        ("frac_arith", {"form": "word_mul", "a": (12, 36)}),
    ],
    "own_g6_003": [
        ("frac_arith", {"form": "frac_mul"}),
        ("frac_arith", {"form": "frac_mul"}),
        ("frac_missing", {"op": "*", "missing": "b"}),
        ("frac_arith", {"form": "word_mul", "a": (10, 30)}),
    ],
    "own_g6_004": [
        ("frac_arith", {"form": "mixed", "ops": ("*", "+")}),
        ("frac_arith", {"form": "mixed", "ops": ("*", "-")}),
        ("frac_arith", {"form": "mixed", "ops": ("+", "*")}),
        ("frac_arith", {"form": "word_mul2", "a": (60, 240)}),
    ],
    "own_g6_005": [
        ("frac_arith", {"form": "word_mul", "a": (12, 48)}),
        ("frac_arith", {"form": "word_mul", "a": (20, 60)}),
        ("frac_arith", {"form": "word_mul", "a": (8, 40)}),
        ("frac_arith", {"form": "frac_mul"}),
    ],
    "own_g6_006": [
        ("frac_arith", {"form": "word_mul2", "a": (120, 240)}),
        ("frac_arith", {"form": "word_mul2", "a": (60, 180)}),
        ("frac_arith", {"form": "word_mul2_rest", "a": (120, 240)}),
        ("frac_arith", {"form": "word_mul2", "a": (90, 200)}),
    ],
    "own_g6_007": [
        ("direction", DIR_P),
        ("direction", DIR_P),
        ("choice", {"stem": "以学校为观测点，超市在东偏北 30°方向 200 米处，正确的描述是（ ）。",
                    "correct": "东偏北 30°方向 200 米处",
                    "distractors": ["北偏东 30°方向 200 米处", "东偏南 30°方向 200 米处"],
                    "rule": "方向要先说东或西，再说偏北或偏南；角度是与东西方向的夹角。"}),
        ("direction", DIR_B),
    ],
    "own_g6_008": [
        ("direction", DIR_P),
        ("direction", DIR_P),
        ("direction", DIR_B),
        ("direction", DIR_B),
    ],
    "own_g6_009": [
        ("direction", DIR_P),
        ("direction", DIR_P),
        ("choice", {"stem": "小明从家出发，先向东走 300 米到学校，再向北偏东 30°方向走 200 米到图书馆。下面哪条路线描述是正确的？",
                    "correct": "先向东走 300 米到学校，再向北偏东 30°方向走 200 米到图书馆",
                    "distractors": ["先向西走 300 米到学校，再向北偏东 30°方向走 200 米到图书馆",
                                    "先向东走 300 米到学校，再向南偏东 30°方向走 200 米到图书馆"],
                    "rule": "按行走顺序说清每一段的方向和距离，第一段向东，第二段向北偏东。"}),
        ("direction", DIR_B),
    ],
    "own_g6_010": [
        ("reciprocal", {"value": "frac"}),
        ("reciprocal", {"value": "frac"}),
        ("reciprocal", {"value": "int", "n": (2, 9)}),
        ("choice", {"stem": "下面哪两个数互为倒数？",
                    "correct": "3/4 和 4/3",
                    "distractors": ["2/5 和 5/3", "7/8 和 8/6"],
                    "rule": "乘积是 1 的两个数互为倒数，3/4 × 4/3 = 1。"}),
    ],
    "own_g6_011": [
        ("frac_arith", {"form": "int_div", "c": (2, 5)}),
        ("frac_arith", {"form": "int_div", "c": (2, 4)}),
        ("frac_arith", {"form": "int_div", "c": (3, 6)}),
        ("frac_arith", {"form": "word_div_int", "c": (2, 5)}),
    ],
    "own_g6_012": [
        ("frac_arith", {"form": "frac_div"}),
        ("frac_arith", {"form": "frac_div"}),
        ("frac_arith", {"form": "frac_div"}),
        ("frac_missing", {"op": "/", "missing": "b"}),
    ],
    "own_g6_013": [
        ("frac_arith", {"form": "mixed", "ops": ("/", "+")}),
        ("frac_arith", {"form": "mixed", "ops": ("*", "/")}),
        ("frac_arith", {"form": "mixed", "ops": ("+", "-")}),
        ("frac_arith", {"form": "word_div", "a": (12, 48)}),
    ],
    "own_g6_014": [
        ("frac_arith", {"form": "word_div", "a": (12, 60)}),
        ("frac_arith", {"form": "word_div", "a": (20, 80)}),
        ("frac_arith", {"form": "word_div", "a": (10, 50)}),
        ("frac_arith", {"form": "frac_div"}),
    ],
    "own_g6_015": [
        ("frac_arith", {"form": "word_sum", "a": (30, 90)}),
        ("frac_arith", {"form": "word_sum", "a": (24, 72)}),
        ("frac_arith", {"form": "word_div", "a": (18, 72)}),
        ("frac_missing", {"op": "/", "missing": "a"}),
    ],
    "own_g6_016": [
        ("ratio_value", {"form": "int", "a": (2, 12), "b": (2, 12)}),
        ("ratio_value", {"form": "int", "a": (3, 15), "b": (2, 10)}),
        ("ratio_value", {"form": "speed", "a": (2, 5), "b": (300, 900)}),
        ("choice", {"stem": "3:4 的前项是（ ），后项是（ ）。",
                    "correct": "3 和 4", "distractors": ["4 和 3", "3 和 3"],
                    "rule": "比号前面的数是前项，比号后面的数是后项。"}),
    ],
    "own_g6_017": [
        ("ratio", {"form": "int", "a": (6, 24), "b": (4, 18)}),
        ("ratio", {"form": "frac"}),
        ("ratio", {"form": "dec", "a": ["0.6", "0.8", "1.2", "0.5", "1.5"],
                   "b": ["0.8", "1.2", "0.6", "1.0", "0.9"]}),
        ("ratio", {"form": "int", "a": (8, 30), "b": (6, 20)}),
    ],
    "own_g6_018": [
        ("ratio_value", {"form": "int", "a": (4, 16), "b": (2, 12)}),
        ("ratio_value", {"form": "frac"}),
        ("ratio_value", {"form": "int", "a": (6, 20), "b": (3, 15)}),
        ("choice", {"stem": "3:4 的比值是（ ）。",
                    "correct": "3/4", "distractors": ["3:4", "4/3"],
                    "rule": "比值是前项除以后项的商，3÷4＝3/4；化简比的结果还是一个比。"}),
    ],
    "own_g6_019": [
        ("ratio_alloc", {"parts": [2, 3], "total": (20, 60), "ask": 0}),
        ("ratio_alloc", {"parts": [3, 5], "total": (40, 80), "ask": 0}),
        ("ratio_alloc", {"parts": [1, 2], "total": (30, 90), "ask": 0}),
        ("ratio_alloc", {"parts": [3, 4], "total": (35, 70), "ask": 0}),
    ],
    "own_g6_020": [
        ("ratio_part", {"from_part": 3, "to_part": 5, "value": (12, 48)}),
        ("ratio_part", {"from_part": 2, "to_part": 3, "value": (10, 40)}),
        ("ratio_alloc", {"parts": [2, 3], "total": (30, 60), "ask": 0}),
        ("ratio_value", {"form": "int", "a": (8, 24), "b": (4, 12)}),
    ],
    "own_g6_021": [
        ("choice", {"stem": "同一个圆里，直径是半径的（ ）倍。",
                    "correct": 2, "distractors": [1, 3],
                    "rule": "同一圆里，直径等于半径的 2 倍。"}),
        ("choice", {"stem": "圆有（ ）条对称轴。",
                    "correct": "无数", "distractors": ["2", "4"],
                    "rule": "圆是轴对称图形，任何一条直径所在的直线都是它的对称轴，有无数条。"}),
        ("choice", {"stem": "圆心决定圆的（ ），半径决定圆的（ ）。",
                    "correct": "位置和大小", "distractors": ["大小和位置", "位置和位置"],
                    "rule": "圆心决定圆的位置，半径决定圆的大小。"}),
        ("choice", {"stem": "画圆时，圆规两脚间的距离是圆的（ ）。",
                    "correct": "半径", "distractors": ["直径", "周长"],
                    "rule": "画圆时圆规两脚间的距离就是圆的半径。"}),
    ],
    "own_g6_022": [
        ("dec_arith", {"form": "circle_c_r", "r": (2, 10)}),
        ("dec_arith", {"form": "circle_c_d", "d": (4, 20)}),
        ("dec_arith", {"form": "circle_c_r", "r": (3, 8)}),
        ("dec_arith", {"form": "wheel", "d": [0.4, 0.5, 0.6, 0.8], "n": (10, 100)}),
    ],
    "own_g6_023": [
        ("dec_arith", {"form": "circle_s", "r": (2, 7)}),
        ("dec_arith", {"form": "circle_s", "r": (3, 10)}),
        ("dec_arith", {"form": "circle_s", "r": (2, 5)}),
        ("dec_arith", {"form": "circle_s", "r": [4, 6, 8, 10]}),
    ],
    "own_g6_024": [
        ("dec_arith", {"form": "ring", "R": (4, 8), "r": (2, 5)}),
        ("dec_arith", {"form": "ring", "R": (5, 10), "r": (3, 6)}),
        ("dec_arith", {"form": "ring", "R": (3, 6), "r": (1, 3)}),
        ("dec_arith", {"form": "ring", "R": (6, 9), "r": (2, 4)}),
    ],
    "own_g6_025": [
        ("dec_arith", {"form": "combo", "a": [4, 6, 8, 10]}),
        ("dec_arith", {"form": "combo_rect", "w": [10, 12], "h": [6, 8]}),
        ("dec_arith", {"form": "combo", "a": [6, 8, 12]}),
        ("dec_arith", {"form": "combo_rect", "w": [8, 14], "h": [4, 6]}),
    ],
    "own_g6_026": [
        ("dec_arith", {"form": "wheel", "d": [0.5, 0.6, 0.8], "n": (50, 200)}),
        ("dec_arith", {"form": "circle_s", "r": [5, 10]}),
        ("dec_arith", {"form": "circle_c_d", "d": [10, 20, 30]}),
        ("dec_arith", {"form": "circle_c_r", "r": [10, 20]}),
    ],
    "own_g6_027": [
        ("choice", {"stem": "百分数表示（ ）。",
                    "correct": "一个数是另一个数的百分之几",
                    "distractors": ["一个数是多少", "两个数的和是多少"],
                    "rule": "百分数表示一个数是另一个数的百分之几，也叫百分率或百分比。"}),
        ("choice", {"stem": "百分之二十五写作（ ）。",
                    "correct": "25%", "distractors": ["0.25", "25"],
                    "rule": "百分之二十五写作 25%，百分号在数的后面。"}),
        ("choice", {"stem": "30% 读作（ ）。",
                    "correct": "百分之三十", "distractors": ["百分之三", "三十"],
                    "rule": "30% 读作百分之三十，先读百分号，再读百分号前面的数。"}),
        ("choice", {"stem": "下面哪个数是百分数？",
                    "correct": "45%", "distractors": ["0.45", "45/100"],
                    "rule": "百分数的写法是在数的后面加上百分号，如 45%。"}),
    ],
    "own_g6_028": [
        ("percent_convert", {"mode": "dec_to_pct",
                             "dec": ["0.25", "0.4", "0.75", "0.6", "0.125", "0.05"]}),
        ("percent_convert", {"mode": "frac_to_pct"}),
        ("percent_convert", {"mode": "pct_to_dec", "pct": [25, 40, 75, 60, 12.5, 5]}),
        ("percent_convert", {"mode": "pct_to_frac", "pct": [25, 50, 75, 20, 40, 60]}),
    ],
    "own_g6_029": [
        ("percent_rate", {"scene": "germ", "whole": [40, 50, 80, 100, 200],
                         "pct": [75, 80, 90, 95, 85]}),
        ("percent_rate", {"scene": "pass", "whole": [40, 50, 100, 200],
                         "pct": [80, 90, 95, 60]}),
        ("percent_rate", {"scene": "attend", "whole": [40, 50, 100],
                         "pct": [95, 90, 98]}),
        ("percent_rate", {"scene": "good", "whole": [100, 200, 400, 500],
                         "pct": [96, 98, 99, 95]}),
    ],
    "own_g6_030": [
        ("percent_num", {"mode": "of", "base": [40, 60, 80, 100, 120, 200],
                        "rate": [10, 20, 25, 30, 40, 50, 60, 75, 80]}),
        ("percent_num", {"mode": "of", "base": [100, 200, 240, 400, 500],
                        "rate": [15, 35, 45, 65, 85]}),
        ("percent_num", {"mode": "of", "base": [80, 160, 240, 400],
                        "rate": ["12.5", 25, 50]}),
        ("percent_num", {"mode": "of", "base": [60, 90, 120, 150],
                        "rate": [20, 30, 40, 60]}),
    ],
    "own_g6_031": [
        ("percent_num", {"mode": "more", "base": [40, 60, 80, 100, 120, 200],
                        "rate": [10, 20, 25, 30, 40, 50]}),
        ("percent_num", {"mode": "less", "base": [40, 60, 80, 100, 120, 200],
                        "rate": [10, 20, 25, 30, 40, 50]}),
        ("percent_num", {"mode": "more", "base": [150, 240, 300, 400],
                        "rate": [15, 35, 45, 60]}),
        ("percent_num", {"mode": "less", "base": [150, 240, 300, 400],
                        "rate": [15, 35, 45, 60]}),
    ],
    "own_g6_032": [
        ("choice", {"stem": "扇形统计图中，整个圆表示（ ）。",
                    "correct": "总数", "distractors": ["各部分的数量", "各部分的百分比"],
                    "rule": "扇形统计图用整个圆表示总数，用扇形表示各部分占总数的百分比。"}),
        ("choice", {"stem": "扇形统计图中，扇形的大小表示（ ）。",
                    "correct": "各部分占总数的百分比",
                    "distractors": ["各部分的数量", "总数"],
                    "rule": "扇形的大小由各部分占总数的百分比决定，百分比越大扇形越大。"}),
        ("choice", {"stem": "要表示各部分占总数的百分比，选用（ ）统计图最合适。",
                    "correct": "扇形", "distractors": ["条形", "折线"],
                    "rule": "扇形统计图能清楚地表示各部分与总数的百分比关系。"}),
        ("chart_rate", {"total": [40, 50, 100, 200], "pct": [25, 30, 40, 50, 60],
                       "items": ["足球", "篮球", "乒乓球", "跑步"]}),
    ],
    "own_g6_033": [
        ("chart_count", {"total": [40, 50, 100, 200], "pct": [25, 30, 40, 50, 60, 75],
                        "items": ["足球", "篮球", "乒乓球", "跑步"]}),
        ("chart_count", {"total": [80, 120, 160, 240], "pct": [25, 30, 40, 50],
                        "items": ["足球", "篮球", "乒乓球", "跑步"]}),
        ("chart_rate", {"total": [100, 200, 400, 500], "pct": [20, 25, 30, 40, 60],
                       "items": ["足球", "篮球", "乒乓球", "跑步"]}),
        ("chart_count", {"total": [60, 90, 150, 300], "pct": [20, 30, 40, 50, 60],
                        "items": ["足球", "篮球", "乒乓球", "跑步"]}),
    ],
    "own_g6_034": [
        ("chart_count", {"total": [100, 200], "pct": [15, 35, 45],
                        "items": ["足球", "篮球", "乒乓球", "跑步"]}),
        ("chart_rate", {"total": [200, 400], "pct": [25, 35, 45],
                       "items": ["足球", "篮球", "乒乓球", "跑步"]}),
        ("choice", {"stem": "扇形统计图中，喜欢足球的占 30%，喜欢篮球的占 25%，喜欢足球的人数（ ）喜欢篮球的人数。",
                    "correct": "多于", "distractors": ["少于", "等于"],
                    "rule": "30% 大于 25%，在总数相同的情况下，喜欢足球的人数更多。"}),
        ("chart_count", {"total": [80, 120], "pct": [25, 50, 75],
                        "items": ["足球", "篮球", "乒乓球", "跑步"]}),
    ],
    "own_g6_035": [
        ("pattern_num", {"formula": "odd_sum", "n": (3, 8)}),
        ("pattern_num", {"formula": "odd_sum", "n": (4, 9)}),
        ("pattern_num", {"formula": "odd_sum", "n": (5, 10)}),
        ("choice", {"stem": "1＋3＋5＋7＋9 的和是（ ）。",
                    "correct": 25, "distractors": [20, 16],
                    "rule": "从 1 开始的连续奇数之和等于加数个数的平方，5 个奇数相加等于 5 的平方 25。"}),
    ],
    "own_g6_036": [
        ("pattern_num", {"formula": "linear", "a": (2, 4), "b": (1, 3), "n": (5, 8)}),
        ("pattern_num", {"formula": "linear", "a": (3, 5), "b": (1, 2), "n": (6, 9)}),
        ("pattern_num", {"formula": "linear", "a": (2, 3), "b": (2, 4), "n": (7, 10)}),
        ("pattern_num", {"formula": "odd_sum", "n": (6, 10)}),
    ],
    "own_g6_037": [
        ("pattern_num", {"formula": "linear", "a": (3, 4), "b": (1, 3), "n": (8, 12)}),
        ("pattern_num", {"formula": "odd_sum", "n": (7, 12)}),
        ("pattern_num", {"formula": "linear", "a": (2, 5), "b": (0, 2), "n": (10, 15)}),
        ("choice", {"stem": "1＋3＋5＋7＋9＋11 的和是（ ）。",
                    "correct": 36, "distractors": [25, 49],
                    "rule": "从 1 开始的连续奇数之和等于加数个数的平方，6 个奇数相加等于 6 的平方 36。"}),
    ],
}

SPECS_XIA = {
    "own_g6_038": [
        ("choice", {"stem": "-5 读作（ ）。",
                    "correct": "负五", "distractors": ["减五", "五"],
                    "rule": "负数读作负几，-5 读作负五。"}),
        ("choice", {"stem": "下面哪个数是负数？",
                    "correct": "-2", "distractors": ["0", "3"],
                    "rule": "比 0 小的数是负数，-2 小于 0；0 既不是正数也不是负数。"}),
        ("compare", {"a": 0, "b": (-5, -1)}),
        ("choice", {"stem": "零下 5 摄氏度记作（ ）。",
                    "correct": "-5℃", "distractors": ["5℃", "零下 5℃"],
                    "rule": "零下温度用负数表示，零下 5 摄氏度记作 -5℃。"}),
    ],
    "own_g6_039": [
        ("compare", {"a": (-5, -1), "b": (0, 3)}),
        ("compare", {"a": (-8, -2), "b": (-5, -1)}),
        ("choice", {"stem": "在数轴上，-2 在 0 的（ ）边。",
                    "correct": "左", "distractors": ["右", "上"],
                    "rule": "数轴上 0 的左边是负数，-2 在 0 的左边。"}),
        ("arith", {"expr": "2-(-3)"}),
    ],
    "own_g6_040": [
        ("compare", {"a": (-9, -2), "b": (-8, -1)}),
        ("compare", {"a": (-6, -1), "b": (-9, -3)}),
        ("compare", {"a": (-10, -4), "b": (0, 2)}),
        ("choice", {"stem": "下面各数中最大的是（ ）。",
                    "correct": 0, "distractors": [-1, -5],
                    "rule": "0 比所有负数都大，所以 0 最大。"}),
    ],
    "own_g6_041": [
        ("choice", {"stem": "某地最高气温是 3℃，最低气温是 -2℃，温差是（ ）℃。",
                    "correct": 5, "distractors": [1, 3],
                    "rule": "温差是最高气温减最低气温，3 - (-2) = 5。"}),
        ("choice", {"stem": "海拔 -155 米表示（ ）。",
                    "correct": "低于海平面 155 米",
                    "distractors": ["高于海平面 155 米", "海平面以上 155 米"],
                    "rule": "海平面以上用正数表示，海平面以下用负数表示，-155 米表示低于海平面 155 米。"}),
        ("compare", {"a": (-5, -3), "b": (-2, -1)}),
        ("choice", {"stem": "小明存入 500 元记作 +500 元，取出 200 元记作（ ）元。",
                    "correct": "-200", "distractors": ["+200", "200"],
                    "rule": "存入和取出是相反意义的量，存入记作正，取出记作负。"}),
    ],
    "own_g6_042": [
        ("percent_num", {"mode": "discount", "price": [50, 80, 100, 120, 150, 200],
                        "discount": [5, 6, 7, 8, 9]}),
        ("percent_num", {"mode": "discount", "price": [200, 240, 300, 400, 500],
                        "discount": [6, 7, 8, 9]}),
        ("percent_num", {"mode": "discount_save", "price": [100, 150, 200, 300],
                        "discount": [7, 8, 9]}),
        ("percent_num", {"mode": "discount", "price": [60, 90, 180, 250, 350],
                        "discount": [5, 8]}),
    ],
    "own_g6_043": [
        ("percent_num", {"mode": "cheng_more", "base": [100, 200, 300, 400, 500],
                        "cheng": [1, 2, 3, 4, 5]}),
        ("percent_num", {"mode": "cheng_less", "base": [200, 300, 400, 500, 600],
                        "cheng": [1, 2, 3, 4]}),
        ("percent_num", {"mode": "cheng_more", "base": [150, 250, 350, 450],
                        "cheng": [2, 4]}),
        ("choice", {"stem": "三成表示（ ）。",
                    "correct": "30%", "distractors": ["3%", "300%"],
                    "rule": "一成是 10%，三成就是 30%。"}),
    ],
    "own_g6_044": [
        ("percent_num", {"mode": "tax", "amount": [20000, 30000, 50000],
                        "rate": [3, 5, 6]}),
        ("percent_num", {"mode": "tax", "amount": [10000, 40000, 60000],
                        "rate": [5, 3, 6]}),
        ("percent_num", {"mode": "tax", "amount": [8000, 12000, 25000],
                        "rate": [5, 3, 4]}),
        ("choice", {"stem": "应纳税额与各种收入的比率叫作（ ）。",
                    "correct": "税率", "distractors": ["利率", "折扣"],
                    "rule": "应纳税额与各种收入的比率叫作税率，应纳税额＝收入×税率。"}),
    ],
    "own_g6_045": [
        ("percent_num", {"mode": "interest", "principal": [1000, 2000, 3000, 5000],
                        "rate": ["1.5", "2.25", "2.75", "3.25"], "years": [1, 2, 3]}),
        ("percent_num", {"mode": "interest", "principal": [10000, 20000],
                        "rate": ["1.5", "2.75"], "years": [2, 3]}),
        ("percent_num", {"mode": "interest_total", "principal": [1000, 2000, 5000],
                        "rate": ["2.25", "2.75", "3.25"], "years": [1, 2]}),
        ("percent_num", {"mode": "interest", "principal": [4000, 6000, 8000],
                        "rate": ["1.5", "2.25"], "years": [1, 3]}),
    ],
    "own_g6_046": [
        ("choice", {"stem": "一件衣服原价 120 元，甲店打八折，乙店满 100 元减 20 元，在哪家店买更便宜？",
                    "correct": "甲店", "distractors": ["乙店", "一样便宜"],
                    "rule": "甲店：120×0.8＝96 元；乙店：120－20＝100 元；96 小于 100，甲店更便宜。"}),
        ("choice", {"stem": "一件商品原价 200 元，甲店打七折，乙店每满 100 元减 40 元，在哪家店买更便宜？",
                    "correct": "乙店", "distractors": ["甲店", "一样便宜"],
                    "rule": "甲店：200×0.7＝140 元；乙店：200－80＝120 元；120 小于 140，乙店更便宜。"}),
        ("percent_num", {"mode": "discount", "price": [120, 160, 240],
                        "discount": [8, 9]}),
        ("percent_num", {"mode": "discount_save", "price": [200, 300, 400],
                        "discount": [8, 7]}),
    ],
    "own_g6_047": [
        ("choice", {"stem": "圆柱有（ ）个面。",
                    "correct": 3, "distractors": [2, 4],
                    "rule": "圆柱由两个底面和一个侧面组成，一共有 3 个面。"}),
        ("choice", {"stem": "圆柱的两个底面是（ ）。",
                    "correct": "大小相等的圆", "distractors": ["大小不等的圆", "长方形"],
                    "rule": "圆柱的上、下两个底面是大小相等的圆。"}),
        ("choice", {"stem": "圆柱的侧面展开图是（ ）。",
                    "correct": "长方形", "distractors": ["三角形", "梯形"],
                    "rule": "沿圆柱的高剪开侧面，展开后一般是长方形（有时是正方形）。"}),
        ("choice", {"stem": "圆柱两个底面之间的距离叫作圆柱的（ ）。",
                    "correct": "高", "distractors": ["半径", "直径"],
                    "rule": "圆柱两个底面之间的距离是圆柱的高，圆柱有无数条高。"}),
    ],
    "own_g6_048": [
        ("dec_arith", {"form": "cyl_surface", "r": (2, 4), "h": (3, 6)}),
        ("dec_arith", {"form": "cyl_surface", "r": (3, 5), "h": (4, 8)}),
        ("dec_arith", {"form": "cyl_surface", "r": (2, 3), "h": (5, 10)}),
        ("dec_arith", {"form": "cyl_surface", "r": (4, 6), "h": (2, 5)}),
    ],
    "own_g6_049": [
        ("dec_arith", {"form": "cyl_volume", "r": (2, 4), "h": (3, 6)}),
        ("dec_arith", {"form": "cyl_volume", "r": (3, 5), "h": (4, 8)}),
        ("dec_arith", {"form": "bucket", "r": (2, 4), "h": (4, 6)}),
        ("dec_arith", {"form": "cyl_volume", "r": (2, 3), "h": (5, 10)}),
    ],
    "own_g6_050": [
        ("choice", {"stem": "圆锥的底面是（ ）。",
                    "correct": "圆", "distractors": ["长方形", "三角形"],
                    "rule": "圆锥的底面是一个圆，侧面是一个曲面。"}),
        ("choice", {"stem": "从圆锥的顶点到底面圆心的距离叫作圆锥的（ ）。",
                    "correct": "高", "distractors": ["半径", "直径"],
                    "rule": "从圆锥的顶点到底面圆心的距离是圆锥的高，圆锥只有一条高。"}),
        ("choice", {"stem": "圆锥的侧面展开图是（ ）。",
                    "correct": "扇形", "distractors": ["长方形", "三角形"],
                    "rule": "圆锥的侧面展开后是一个扇形。"}),
        ("choice", {"stem": "圆锥有（ ）条高。",
                    "correct": 1, "distractors": [2, "无数"],
                    "rule": "圆锥只有一条高，从顶点到底面圆心只有一条线段。"}),
    ],
    "own_g6_051": [
        ("dec_arith", {"form": "cone_volume", "r": [3, 6], "h": (2, 6)}),
        ("dec_arith", {"form": "cone_volume", "r": [3, 6], "h": (3, 8)}),
        ("dec_arith", {"form": "cone_volume", "r": [3, 6], "h": (4, 10)}),
        ("dec_arith", {"form": "cone_volume", "r": [3], "h": (5, 9)}),
    ],
    "own_g6_052": [
        ("dec_arith", {"form": "cyl_cone_rel",
                       "v": [18.84, 37.68, 56.52, 75.36, 94.2, 113.04]}),
        ("dec_arith", {"form": "cyl_cone_rel2",
                       "v": [6.28, 12.56, 18.84, 25.12, 37.68]}),
        ("choice", {"stem": "等底等高的圆柱体积是圆锥体积的（ ）倍。",
                    "correct": 3, "distractors": [2, "1/3"],
                    "rule": "等底等高的圆柱体积是圆锥体积的 3 倍，圆锥体积是圆柱体积的三分之一。"}),
        ("dec_arith", {"form": "cyl_cone_rel", "v": [56.52, 75.36, 94.2]}),
    ],
    "own_g6_053": [
        ("dec_arith", {"form": "bucket", "r": (3, 5), "h": (5, 8)}),
        ("dec_arith", {"form": "cone_volume", "r": [3, 6], "h": (5, 10)}),
        ("dec_arith", {"form": "cyl_volume", "r": (3, 5), "h": (6, 10)}),
        ("dec_arith", {"form": "cyl_surface", "r": (2, 4), "h": (6, 10)}),
    ],
    "own_g6_054": [
        ("choice", {"stem": "表示两个比相等的式子叫作（ ）。",
                    "correct": "比例", "distractors": ["比值", "比"],
                    "rule": "表示两个比相等的式子叫作比例，如 3:4＝6:8。"}),
        ("choice", {"stem": "下面哪组比能组成比例？",
                    "correct": "3:4 和 6:8", "distractors": ["2:3 和 4:5", "1:2 和 2:3"],
                    "rule": "3:4 的比值是 3/4，6:8 的比值也是 3/4，比值相等，能组成比例。"}),
        ("choice", {"stem": "下面哪组比也可以组成比例？",
                    "correct": "1:2 和 5:10", "distractors": ["2:5 和 3:7", "4:9 和 9:4"],
                    "rule": "1:2 的比值是 1/2，5:10 的比值也是 1/2，比值相等，能组成比例。"}),
        ("proportion", {"missing": "d", "a": (2, 6), "b": (3, 8), "c": (4, 12)}),
    ],
    "own_g6_055": [
        ("choice", {"stem": "在比例 3:4＝6:8 中，两个外项的积是（ ）。",
                    "correct": 24, "distractors": [12, 18],
                    "rule": "比例的外项是 3 和 8，3×8＝24；内项的积 4×6 也等于 24。"}),
        ("choice", {"stem": "在比例里，两个外项的积（ ）两个内项的积。",
                    "correct": "等于", "distractors": ["大于", "小于"],
                    "rule": "比例的基本性质：在比例里，两个外项的积等于两个内项的积。"}),
        ("choice", {"stem": "根据比例的基本性质，3:4＝9:12 中，（ ）＝（ ）。",
                    "correct": "3×12＝4×9", "distractors": ["3×4＝9×12", "3×9＝4×12"],
                    "rule": "外项是 3 和 12，内项是 4 和 9，外项积等于内项积，即 3×12＝4×9。"}),
        ("choice", {"stem": "下面哪个等式符合比例 2:5＝6:15 的基本性质？",
                    "correct": "2×15＝5×6", "distractors": ["2×5＝6×15", "2×6＝5×15"],
                    "rule": "外项是 2 和 15，内项是 5 和 6，2×15＝30，5×6＝30，两边相等。"}),
    ],
    "own_g6_056": [
        ("proportion", {"missing": "d", "a": (2, 5), "b": (3, 9), "c": (6, 15)}),
        ("proportion", {"missing": "a", "a": (2, 5), "b": (3, 9), "c": (6, 15)}),
        ("proportion", {"missing": "b", "a": (2, 5), "b": (3, 9), "c": (6, 15)}),
        ("proportion", {"missing": "c", "a": (2, 5), "b": (3, 9), "c": (6, 15)}),
    ],
    "own_g6_057": [
        ("choice", {"stem": "下面各题中，两种量成正比例的是（ ）。",
                    "correct": "圆的周长与直径",
                    "distractors": ["圆的面积与半径", "长方形的周长与长"],
                    "rule": "圆的周长除以直径的商一定（等于圆周率），所以圆的周长与直径成正比例。"}),
        ("choice", {"stem": "小明买铅笔的数量与总价成（ ）比例。",
                    "correct": "正", "distractors": ["反", "不成"],
                    "rule": "铅笔的单价一定，总价除以数量的商一定，所以数量与总价成正比例。"}),
        ("choice", {"stem": "下面各题中，两种量成正比例的还有（ ）。",
                    "correct": "工作效率一定，工作总量与工作时间",
                    "distractors": ["工作总量一定，工作效率与工作时间", "路程一定，速度与时间"],
                    "rule": "工作总量除以工作时间的商是工作效率，效率一定时商一定，成正比例。"}),
        ("choice", {"stem": "正方形的边长与周长成（ ）比例。",
                    "correct": "正", "distractors": ["反", "不成"],
                    "rule": "正方形的周长除以边长的商是 4，比值一定，所以边长与周长成正比例。"}),
    ],
    "own_g6_058": [
        ("choice", {"stem": "下面各题中，两种量成反比例的是（ ）。",
                    "correct": "路程一定，速度与时间",
                    "distractors": ["速度一定，路程与时间", "时间一定，路程与速度"],
                    "rule": "路程一定时，速度乘时间的积一定，所以速度与时间成反比例。"}),
        ("choice", {"stem": "长方形的面积一定，它的长与宽成（ ）比例。",
                    "correct": "反", "distractors": ["正", "不成"],
                    "rule": "长乘宽的积是面积，面积一定时积一定，所以长与宽成反比例。"}),
        ("choice", {"stem": "下面各题中，两种量成反比例的还有（ ）。",
                    "correct": "工作总量一定，工作效率与工作时间",
                    "distractors": ["工作效率一定，工作总量与工作时间",
                                    "工作时间一定，工作总量与工作效率"],
                    "rule": "工作效率乘工作时间的积是工作总量，总量一定时积一定，成反比例。"}),
        ("choice", {"stem": "一本书的总页数一定，每天看的页数与看的天数成（ ）比例。",
                    "correct": "反", "distractors": ["正", "不成"],
                    "rule": "每天看的页数乘天数的积是总页数，总页数一定时积一定，成反比例。"}),
    ],
    "own_g6_059": [
        ("scale", {"form": "to_real", "map_cm": (2, 6),
                  "scale": [10000, 20000, 50000, 100000]}),
        ("scale", {"form": "to_map", "map_cm": (2, 6),
                  "scale": [1000000, 2000000, 3000000]}),
        ("scale", {"form": "to_real", "map_cm": (3, 8), "scale": [20000, 50000]}),
        ("scale", {"form": "to_map", "map_cm": (3, 6),
                  "scale": [1500000, 2500000, 3500000]}),
    ],
    "own_g6_060": [
        ("pigeon", {"mode": "atleast", "n": (5, 10), "k": (2, 4),
                   "items": [["铅笔", "支"], ["钢笔", "支"], ["橡皮", "块"]],
                   "boxes": ["文具盒", "笔筒", "抽屉"]}),
        ("pigeon", {"mode": "atleast", "n": (7, 13), "k": (3, 5),
                   "items": [["苹果", "个"], ["橘子", "个"], ["梨", "个"]],
                   "boxes": ["盘子", "篮子", "盒子"]}),
        ("pigeon", {"mode": "atleast", "n": (6, 12), "k": (2, 4),
                   "items": [["铅笔", "支"], ["钢笔", "支"]],
                   "boxes": ["文具盒", "抽屉"]}),
        ("choice", {"stem": "把 5 支笔放进 4 个盒子里，总有一个盒子里至少有（ ）支笔。",
                    "correct": 2, "distractors": [1, 3],
                    "rule": "5 除以 4 商 1 余 1，平均分后余下的 1 支还要放进一个盒子，所以至少有 1＋1＝2 支。"}),
    ],
    "own_g6_061": [
        ("pigeon", {"mode": "draw", "colors": [3, 4], "need": [2, 3]}),
        ("pigeon", {"mode": "draw", "colors": [3, 4], "need": 2}),
        ("pigeon", {"mode": "draw", "colors": 3, "need": [2, 3, 4]}),
        ("choice", {"stem": "口袋里有红、黄、蓝三种颜色的球各 10 个，至少摸出几个球，才能保证有 2 个同色的球？",
                    "correct": 4, "distractors": [3, 6],
                    "rule": "最不利的情况是每种颜色各摸 1 个，共 3 个，再摸 1 个一定与其中一种同色，所以至少摸 4 个。"}),
    ],
    "own_g6_062": [
        ("pigeon", {"mode": "atleast", "n": (10, 20), "k": (3, 6),
                   "items": [["苹果", "个"], ["橘子", "个"], ["梨", "个"]],
                   "boxes": ["盘子", "篮子", "盒子"]}),
        ("pigeon", {"mode": "draw", "colors": [3, 4], "need": [2, 3]}),
        ("pigeon", {"mode": "atleast", "n": (8, 16), "k": (2, 5),
                   "items": [["铅笔", "支"], ["钢笔", "支"]],
                   "boxes": ["文具盒", "笔筒"]}),
        ("pigeon", {"mode": "draw", "colors": 3, "need": [3, 4]}),
    ],
    "own_g6_063": [
        ("frac_arith", {"form": "frac_mul"}),
        ("percent_num", {"mode": "of", "base": [100, 200, 400],
                        "rate": [25, 50, 75]}),
        ("proportion", {"missing": "d", "a": (2, 4), "b": (3, 6), "c": (8, 12)}),
        ("frac_arith", {"form": "word_div", "a": (24, 60)}),
    ],
    "own_g6_064": [
        ("dec_arith", {"form": "circle_s", "r": (3, 6)}),
        ("dec_arith", {"form": "cyl_volume", "r": (2, 4), "h": (5, 8)}),
        ("dec_arith", {"form": "cone_volume", "r": [3, 6], "h": (4, 8)}),
        ("direction", {"angle": [30, 40, 45], "dist": [200, 300, 400]}),
    ],
    "own_g6_065": [
        ("chart_count", {"total": [100, 200], "pct": [20, 30, 40],
                        "items": ["足球", "篮球", "乒乓球"]}),
        ("chart_rate", {"total": [200, 400], "pct": [25, 35, 45],
                       "items": ["足球", "篮球", "乒乓球"]}),
        ("percent_rate", {"scene": "good", "whole": [100, 200],
                         "pct": [95, 98, 99]}),
        ("choice", {"stem": "扇形统计图中，喜欢足球的占 40%，喜欢篮球的占 35%，喜欢足球的人数（ ）喜欢篮球的人数。",
                    "correct": "多于", "distractors": ["少于", "等于"],
                    "rule": "40% 大于 35%，总数相同时，喜欢足球的人数更多。"}),
    ],
    "own_g6_066": [
        ("ratio_alloc", {"parts": [2, 3], "total": (30, 60), "ask": 0}),
        ("dec_arith", {"form": "bucket", "r": (3, 4), "h": (5, 8)}),
        ("percent_num", {"mode": "discount", "price": [100, 200, 300],
                        "discount": [8, 9]}),
        ("pigeon", {"mode": "atleast", "n": (9, 15), "k": (3, 4),
                   "items": [["苹果", "个"], ["橘子", "个"]],
                   "boxes": ["篮子", "盘子"]}),
    ],
}

SPECS = {**SPECS_SHANG, **SPECS_XIA}

# ---------------------------------------------------------------------------
# 分发器与主流程
# ---------------------------------------------------------------------------

BUILDERS = {
    "frac_arith": q_frac_arith,
    "frac_missing": q_frac_missing,
    "frac_compare": q_frac_compare,
    "reciprocal": q_reciprocal,
    "ratio": q_ratio,
    "ratio_value": q_ratio_value,
    "ratio_alloc": q_ratio_alloc,
    "ratio_part": q_ratio_part,
    "dec_arith": q_dec_arith,
    "percent_num": q_percent_num,
    "percent_rate": q_percent_rate,
    "percent_convert": q_percent_convert,
    "proportion": q_proportion,
    "scale": q_scale,
    "chart_count": q_chart_count,
    "chart_rate": q_chart_rate,
    "pigeon": q_pigeon,
    "pattern_num": q_pattern_num,
    "direction": q_direction,
    "arith": q_arith,
    "compare": q_compare,
    "choice": q_choice,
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
        q["id"] = f"own_g6_q{i:03d}"

    def order_q(q):
        d = {"id": q["id"], "point_id": q["point_id"], "kind": q["kind"], "stem": q["stem"]}
        if "options" in q:
            d["options"] = q["options"]
        d["answer"] = q["answer"]
        d["verify"] = q["verify"]
        return d

    questions = [order_q(q) for q in questions]
    with open(OWN_DIR / "own-grade6-points.json", "w", encoding="utf-8") as f:
        json.dump(points, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(OWN_DIR / "own-grade6-questions.json", "w", encoding="utf-8") as f:
        json.dump(questions, f, ensure_ascii=False, indent=2)
        f.write("\n")
    n_shang = sum(1 for p in points if p["volume"] == "上")
    n_xia = sum(1 for p in points if p["volume"] == "下")
    n_edges = sum(len(p["prerequisites"]) for p in points)
    print(f"知识点：{len(points)} 个（上 {n_shang} / 下 {n_xia}）")
    print(f"先修边：{n_edges} 条")
    print(f"题目：{len(questions)} 道")
    print(f"写入：{OWN_DIR / 'own-grade6-points.json'}")
    print(f"写入：{OWN_DIR / 'own-grade6-questions.json'}")


if __name__ == "__main__":
    main()
