#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
开窍自有题库（5 年级）生成器。

依据：人教版小学数学 5 年级上下册公开课标单元目录（2012 版）＋原创/程序生成。
全部文字、题干、答案均为本脚本原创编写或由本脚本按规则程序生成；不含任何
第三方题库、知识图谱数据。绝不读取任何上游数据文件。

用法：
    python3 generate-own-grade5.py --volume shang   # 只生成上册（先行批）
    python3 generate-own-grade5.py --volume all     # 生成上下册（完整批）
输出：../own-grade5-points.json、../own-grade5-questions.json（相对本脚本所在目录的父目录）
生成是确定性的：同一版本脚本＋同一参数，输出完全相同（随机数种子由知识点编号派生；
同一点内题干重复时自动换种子重采样）。
验算：生成后必须用 verify-own-grade5.py 独立验算，100% 通过才算完成。
"""
import argparse
import ast
import json
import random
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
OWN_DIR = HERE.parent


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------

def rng_for(point_id: str, spec_index: int, attempt: int = 0) -> random.Random:
    """由知识点编号派生的确定性随机数种子。"""
    num = int(point_id.split("_")[-1])
    return random.Random(num * 1000 + spec_index * 10 + attempt)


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


def F(x, d=None):
    """把整数、字符串小数或分数表示转成 Fraction（精确值）。
    F(n, d) 表示 n/d。"""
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
    """Fraction 转分数表示字符串（已约分；整数不带分母）。"""
    fr = Fraction(fr)
    if fr.denominator == 1:
        return str(fr.numerator)
    return f"{fr.numerator}/{fr.denominator}"


def fmt_dec_fixed(fr, digits):
    """Fraction 按四舍五入保留 digits 位小数（digits 位全写，如 2.50）。"""
    fr = Fraction(fr)
    scale = 10 ** digits
    # 正数：floor(x*scale + 1/2)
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


def rand_dec(rng, lo_int, hi_int, places):
    """生成一个指定小数位数的小数字符串：整数部分 lo_int..hi_int，小数部分随机。
    小数部分全为 0 时去掉小数点（写 4 不写 4.0）。"""
    ip = rng.randint(lo_int, hi_int)
    if places == 0:
        return str(ip)
    fp = "".join(rng.choice("0123456789") for _ in range(places))
    if set(fp) == {"0"}:
        return str(ip)
    return f"{ip}.{fp}"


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


# ---------------------------------------------------------------------------
# 知识点目录（原创描述；只按任务给出的人教版 2012 版单元表推导）
# 字段：id / name / grade / volume / unit / description / prerequisites
# ---------------------------------------------------------------------------

POINTS_SHANG = [
    {"id": "own_g5_001", "name": "小数乘整数", "grade": 5, "volume": "上", "unit": "小数乘法",
     "description": "小数乘整数，先按整数乘法算出积，再看因数中有几位小数，就从积的右边起数出几位点上小数点。",
     "prerequisites": []},
    {"id": "own_g5_002", "name": "小数乘小数", "grade": 5, "volume": "上", "unit": "小数乘法",
     "description": "小数乘小数，先按整数乘法算出积，再数两个因数一共有几位小数，从积的右边起数出几位点上小数点。",
     "prerequisites": ["own_g5_001"]},
    {"id": "own_g5_003", "name": "积的近似数", "grade": 5, "volume": "上", "unit": "小数乘法",
     "description": "求积的近似数，先算出准确的积，再根据需要用四舍五入法保留一定的小数位数。",
     "prerequisites": ["own_g5_002"]},
    {"id": "own_g5_004", "name": "乘法运算定律推广到小数", "grade": 5, "volume": "上", "unit": "小数乘法",
     "description": "整数乘法的交换律、结合律和分配律，在小数乘法中同样适用，可以使计算简便。",
     "prerequisites": ["own_g5_002"]},
    {"id": "own_g5_005", "name": "小数乘法解决问题", "grade": 5, "volume": "上", "unit": "小数乘法",
     "description": "用小数乘法解决生活中的问题：先找出数量关系，再列式计算，算出结果后要检查是否符合实际。",
     "prerequisites": ["own_g5_003", "own_g5_004"]},
    {"id": "own_g5_006", "name": "用数对表示位置", "grade": 5, "volume": "上", "unit": "位置",
     "description": "用数对表示位置时，先写列数，再写行数，中间用逗号隔开，外面加上小括号，如（3，5）。",
     "prerequisites": ["own_g5_001"]},
    {"id": "own_g5_007", "name": "根据数对确定位置", "grade": 5, "volume": "上", "unit": "位置",
     "description": "根据数对找位置：数对中的第一个数表示第几列，第二个数表示第几行，先找列再找行。",
     "prerequisites": ["own_g5_006"]},
    {"id": "own_g5_008", "name": "位置的平移", "grade": 5, "volume": "上", "unit": "位置",
     "description": "物体平移后，位置用数对表示时，左右平移列数会变，上下平移行数会变，行列的另一项不变。",
     "prerequisites": ["own_g5_007"]},
    {"id": "own_g5_009", "name": "事件发生的可能性", "grade": 5, "volume": "上", "unit": "可能性",
     "description": "有些事件一定会发生，有些事件不可能发生，有些事件可能发生，要根据生活经验判断。",
     "prerequisites": ["own_g5_001"]},
    {"id": "own_g5_010", "name": "可能性的大小", "grade": 5, "volume": "上", "unit": "可能性",
     "description": "事件发生的可能性有大有小：数量多的可能性大，数量少的可能性小，数量相等的可能性相等。",
     "prerequisites": ["own_g5_009"]},
    {"id": "own_g5_011", "name": "可能性大小的比较", "grade": 5, "volume": "上", "unit": "可能性",
     "description": "比较两种结果发生的可能性大小，看每种结果的数量多少，数量越多，可能性就越大。",
     "prerequisites": ["own_g5_010"]},
    {"id": "own_g5_012", "name": "除数是整数的小数除法", "grade": 5, "volume": "上", "unit": "小数除法",
     "description": "除数是整数的小数除法，按照整数除法的方法去除，商的小数点要和被除数的小数点对齐。",
     "prerequisites": ["own_g5_002"]},
    {"id": "own_g5_013", "name": "一个数除以小数", "grade": 5, "volume": "上", "unit": "小数除法",
     "description": "一个数除以小数，先把除数变成整数，同时把被除数的小数点向右移动相同的位数，再按除数是整数的方法计算。",
     "prerequisites": ["own_g5_012"]},
    {"id": "own_g5_014", "name": "商的近似数", "grade": 5, "volume": "上", "unit": "小数除法",
     "description": "求商的近似数，先算出商，再根据需要用四舍五入法保留一定的小数位数，除到比需要保留的位数多一位就可以了。",
     "prerequisites": ["own_g5_013"]},
    {"id": "own_g5_015", "name": "循环小数", "grade": 5, "volume": "上", "unit": "小数除法",
     "description": "一个数的小数部分，从某一位起，一个数字或者几个数字依次不断重复出现，这样的小数叫作循环小数。",
     "prerequisites": ["own_g5_014"]},
    {"id": "own_g5_016", "name": "用计算器探索规律", "grade": 5, "volume": "上", "unit": "小数除法",
     "description": "用计算器计算 1÷11、2÷11、3÷11……观察商的规律，循环小数的循环节有规律地变化。",
     "prerequisites": ["own_g5_015"]},
    {"id": "own_g5_017", "name": "小数除法解决问题", "grade": 5, "volume": "上", "unit": "小数除法",
     "description": "用小数除法解决问题时，要根据实际情况决定用进一法还是去尾法取商的近似数。",
     "prerequisites": ["own_g5_014"]},
    {"id": "own_g5_018", "name": "用字母表示数", "grade": 5, "volume": "上", "unit": "简易方程",
     "description": "用字母可以表示数，也可以表示数量关系，如 a 表示一个数，3a 表示 3 个 a 相加的和。",
     "prerequisites": ["own_g5_001"]},
    {"id": "own_g5_019", "name": "用字母表示运算定律和计算公式", "grade": 5, "volume": "上", "unit": "简易方程",
     "description": "用字母表示运算定律和计算公式更简明，如加法交换律 a+b=b+a，长方形面积 S=ab。",
     "prerequisites": ["own_g5_018"]},
    {"id": "own_g5_020", "name": "等式的性质", "grade": 5, "volume": "上", "unit": "简易方程",
     "description": "等式两边同时加上或减去同一个数，等式仍然成立；等式两边同时乘或除以同一个不为 0 的数，等式仍然成立。",
     "prerequisites": ["own_g5_018"]},
    {"id": "own_g5_021", "name": "解简易方程", "grade": 5, "volume": "上", "unit": "简易方程",
     "description": "解方程就是求出使方程左右两边相等的未知数的值，依据等式的性质，一步一步求出未知数。",
     "prerequisites": ["own_g5_020", "own_g5_019"]},
    {"id": "own_g5_022", "name": "列方程解决问题", "grade": 5, "volume": "上", "unit": "简易方程",
     "description": "列方程解决问题：先设未知数为 x，找出等量关系列出方程，再解方程并检验答案是否符合实际。",
     "prerequisites": ["own_g5_021"]},
    {"id": "own_g5_023", "name": "平行四边形的面积", "grade": 5, "volume": "上", "unit": "多边形的面积",
     "description": "平行四边形的面积等于底乘高，即 S=ah，计算时底和高的单位要统一。",
     "prerequisites": ["own_g5_002"]},
    {"id": "own_g5_024", "name": "三角形的面积", "grade": 5, "volume": "上", "unit": "多边形的面积",
     "description": "三角形的面积等于底乘高除以 2，即 S=ah÷2，两个完全一样的三角形可以拼成一个平行四边形。",
     "prerequisites": ["own_g5_023"]},
    {"id": "own_g5_025", "name": "梯形的面积", "grade": 5, "volume": "上", "unit": "多边形的面积",
     "description": "梯形的面积等于（上底+下底）乘高除以 2，即 S=(a+b)h÷2。",
     "prerequisites": ["own_g5_024"]},
    {"id": "own_g5_026", "name": "组合图形的面积", "grade": 5, "volume": "上", "unit": "多边形的面积",
     "description": "求组合图形的面积，可以把它分割成几个学过的图形，分别算出面积再相加；也可以添补成一个大图形再减去多余部分。",
     "prerequisites": ["own_g5_023", "own_g5_025"]},
    {"id": "own_g5_027", "name": "面积单位换算", "grade": 5, "volume": "上", "unit": "多边形的面积",
     "description": "面积单位之间的进率：1 平方米=100 平方分米，1 平方分米=100 平方厘米，1 公顷=10000 平方米。",
     "prerequisites": ["own_g5_023"]},
    {"id": "own_g5_028", "name": "两端都栽", "grade": 5, "volume": "上", "unit": "数学广角——植树问题",
     "description": "在一条线段上植树，两端都栽时，棵数比间隔数多 1，即棵数=总长÷间距+1。",
     "prerequisites": ["own_g5_013"]},
    {"id": "own_g5_029", "name": "两端都不栽", "grade": 5, "volume": "上", "unit": "数学广角——植树问题",
     "description": "在一条线段上植树，两端都不栽时，棵数比间隔数少 1，即棵数=总长÷间距−1。",
     "prerequisites": ["own_g5_028"]},
    {"id": "own_g5_030", "name": "一端栽一端不栽", "grade": 5, "volume": "上", "unit": "数学广角——植树问题",
     "description": "在一条线段上植树，一端栽一端不栽时，棵数等于间隔数，即棵数=总长÷间距。",
     "prerequisites": ["own_g5_028"]},
    {"id": "own_g5_031", "name": "封闭图形植树", "grade": 5, "volume": "上", "unit": "数学广角——植树问题",
     "description": "在封闭图形上植树时，棵数等于间隔数，即棵数=总长÷间距，因为首尾相接没有端点。",
     "prerequisites": ["own_g5_028"]},
]

POINTS_XIA = [
    {"id": "own_g5_032", "name": "从不同方向观察物体", "grade": 5, "volume": "下", "unit": "观察物体（三）",
     "description": "从前面、左面、上面等不同方向观察同一个物体，看到的形状可能不同，要根据方向想象视图。",
     "prerequisites": ["own_g5_001"]},
    {"id": "own_g5_033", "name": "根据视图摆小正方体", "grade": 5, "volume": "下", "unit": "观察物体（三）",
     "description": "根据从一个方向看到的图形摆小正方体时，要先确定每层、每列小正方体的个数，再动手摆一摆。",
     "prerequisites": ["own_g5_032"]},
    {"id": "own_g5_034", "name": "观察物体的推理", "grade": 5, "volume": "下", "unit": "观察物体（三）",
     "description": "综合从几个方向看到的图形，可以推断出物体的形状和小正方体的个数，答案可能不唯一。",
     "prerequisites": ["own_g5_033"]},
    {"id": "own_g5_035", "name": "因数和倍数", "grade": 5, "volume": "下", "unit": "因数与倍数",
     "description": "在整数除法中，如果 a÷b=c（a、b、c 都是非零自然数），那么 b 和 c 是 a 的因数，a 是 b 和 c 的倍数。",
     "prerequisites": ["own_g5_001"]},
    {"id": "own_g5_036", "name": "2、5 的倍数的特征", "grade": 5, "volume": "下", "unit": "因数与倍数",
     "description": "个位上是 0、2、4、6、8 的数，都是 2 的倍数；个位上是 0 或 5 的数，都是 5 的倍数。",
     "prerequisites": ["own_g5_035"]},
    {"id": "own_g5_037", "name": "3 的倍数的特征", "grade": 5, "volume": "下", "unit": "因数与倍数",
     "description": "一个数各位上的数的和是 3 的倍数，这个数就是 3 的倍数。",
     "prerequisites": ["own_g5_035"]},
    {"id": "own_g5_038", "name": "质数和合数", "grade": 5, "volume": "下", "unit": "因数与倍数",
     "description": "一个数，如果只有 1 和它本身两个因数，这样的数叫作质数；除了 1 和它本身还有别的因数，这样的数叫作合数；1 既不是质数，也不是合数。",
     "prerequisites": ["own_g5_035"]},
    {"id": "own_g5_039", "name": "奇数和偶数", "grade": 5, "volume": "下", "unit": "因数与倍数",
     "description": "在自然数中，是 2 的倍数的数叫作偶数，不是 2 的倍数的数叫作奇数；奇数加奇数得偶数，偶数加偶数得偶数。",
     "prerequisites": ["own_g5_036"]},
    {"id": "own_g5_040", "name": "长方体的认识", "grade": 5, "volume": "下", "unit": "长方体和正方体",
     "description": "长方体有 6 个面、12 条棱、8 个顶点，相对的面完全相同，相对的棱长度相等。",
     "prerequisites": ["own_g5_001"]},
    {"id": "own_g5_041", "name": "正方体的认识", "grade": 5, "volume": "下", "unit": "长方体和正方体",
     "description": "正方体有 6 个面、12 条棱、8 个顶点，6 个面都是正方形，12 条棱的长度都相等，是特殊的长方体。",
     "prerequisites": ["own_g5_040"]},
    {"id": "own_g5_042", "name": "长方体和正方体的表面积", "grade": 5, "volume": "下", "unit": "长方体和正方体",
     "description": "长方体或正方体 6 个面的总面积叫作它的表面积，长方体表面积=（长×宽+长×高+宽×高）×2，正方体表面积=棱长×棱长×6。",
     "prerequisites": ["own_g5_040", "own_g5_041"]},
    {"id": "own_g5_043", "name": "体积和体积单位", "grade": 5, "volume": "下", "unit": "长方体和正方体",
     "description": "物体所占空间的大小叫作物体的体积，常用的体积单位有立方米、立方分米、立方厘米，1 立方分米=1000 立方厘米。",
     "prerequisites": ["own_g5_040"]},
    {"id": "own_g5_044", "name": "长方体和正方体的体积", "grade": 5, "volume": "下", "unit": "长方体和正方体",
     "description": "长方体的体积=长×宽×高，正方体的体积=棱长×棱长×棱长，长方体和正方体的体积都可以用底面积乘高来计算。",
     "prerequisites": ["own_g5_043"]},
    {"id": "own_g5_045", "name": "容积和容积单位", "grade": 5, "volume": "下", "unit": "长方体和正方体",
     "description": "容器所能容纳物体的体积叫作容积，常用的容积单位有升和毫升，1 升=1 立方分米，1 毫升=1 立方厘米。",
     "prerequisites": ["own_g5_044"]},
    {"id": "own_g5_046", "name": "分数的意义", "grade": 5, "volume": "下", "unit": "分数的意义和性质",
     "description": "把单位 1 平均分成若干份，表示这样一份或几份的数叫作分数；分母表示平均分的份数，分子表示取出的份数。",
     "prerequisites": ["own_g5_001"]},
    {"id": "own_g5_047", "name": "分数与除法", "grade": 5, "volume": "下", "unit": "分数的意义和性质",
     "description": "分数与除法的关系：被除数相当于分子，除数相当于分母，即 a÷b=a/b（b 不为 0）。",
     "prerequisites": ["own_g5_046"]},
    {"id": "own_g5_048", "name": "真分数和假分数", "grade": 5, "volume": "下", "unit": "分数的意义和性质",
     "description": "分子比分母小的分数叫作真分数，真分数小于 1；分子比分母大或者分子和分母相等的分数叫作假分数，假分数大于或等于 1。",
     "prerequisites": ["own_g5_046"]},
    {"id": "own_g5_049", "name": "分数的基本性质", "grade": 5, "volume": "下", "unit": "分数的意义和性质",
     "description": "分数的分子和分母同时乘或者除以相同的数（0 除外），分数的大小不变，这叫作分数的基本性质。",
     "prerequisites": ["own_g5_047", "own_g5_048"]},
    {"id": "own_g5_050", "name": "约分", "grade": 5, "volume": "下", "unit": "分数的意义和性质",
     "description": "把一个分数化成和它相等，但分子和分母都比较小的分数，叫作约分；约分时通常要约成最简分数。",
     "prerequisites": ["own_g5_049", "own_g5_035"]},
    {"id": "own_g5_051", "name": "通分", "grade": 5, "volume": "下", "unit": "分数的意义和性质",
     "description": "把异分母分数分别化成和原来分数相等的同分母分数，叫作通分；通分时一般用两个分母的最小公倍数作公分母。",
     "prerequisites": ["own_g5_050", "own_g5_035"]},
    {"id": "own_g5_052", "name": "分数和小数的互化", "grade": 5, "volume": "下", "unit": "分数的意义和性质",
     "description": "分数化成小数，用分子除以分母；小数化成分数，先写成分母是 10、100、1000……的分数，再约成最简分数。",
     "prerequisites": ["own_g5_049"]},
    {"id": "own_g5_053", "name": "旋转", "grade": 5, "volume": "下", "unit": "图形的运动（三）",
     "description": "物体绕着一个点或一条轴转动叫作旋转，旋转时要说清旋转中心、旋转方向和旋转角度。",
     "prerequisites": ["own_g5_032"]},
    {"id": "own_g5_054", "name": "旋转作图", "grade": 5, "volume": "下", "unit": "图形的运动（三）",
     "description": "画旋转后的图形：先找到关键点，绕旋转中心按指定方向和角度转过去，再连成图形。",
     "prerequisites": ["own_g5_053"]},
    {"id": "own_g5_055", "name": "图形的运动综合应用", "grade": 5, "volume": "下", "unit": "图形的运动（三）",
     "description": "平移和旋转都不改变图形的大小和形状，只改变图形的位置；综合运用平移和旋转可以设计图案。",
     "prerequisites": ["own_g5_054"]},
    {"id": "own_g5_056", "name": "同分母分数加、减法", "grade": 5, "volume": "下", "unit": "分数的加法和减法",
     "description": "同分母分数相加、减，分母不变，只把分子相加、减，计算结果能约分的要约成最简分数。",
     "prerequisites": ["own_g5_046"]},
    {"id": "own_g5_057", "name": "异分母分数加、减法", "grade": 5, "volume": "下", "unit": "分数的加法和减法",
     "description": "异分母分数相加、减，先通分化成同分母分数，再按同分母分数加、减法的方法计算。",
     "prerequisites": ["own_g5_056", "own_g5_051"]},
    {"id": "own_g5_058", "name": "分数加减混合运算", "grade": 5, "volume": "下", "unit": "分数的加法和减法",
     "description": "分数加减混合运算的运算顺序和整数加减混合运算相同，有括号的先算括号里面的，整数的运算定律在分数运算中同样适用。",
     "prerequisites": ["own_g5_057"]},
    {"id": "own_g5_059", "name": "分数加减法解决问题", "grade": 5, "volume": "下", "unit": "分数的加法和减法",
     "description": "用分数加、减法解决生活中的问题：先分析数量关系，列出算式，再按分数加减法的方法计算并约分。",
     "prerequisites": ["own_g5_058"]},
    {"id": "own_g5_060", "name": "单式折线统计图", "grade": 5, "volume": "下", "unit": "折线统计图",
     "description": "折线统计图用点表示数量的多少，用线表示数量的增减变化，适合表示数量随时间变化的情况。",
     "prerequisites": ["own_g5_001"]},
    {"id": "own_g5_061", "name": "复式折线统计图", "grade": 5, "volume": "下", "unit": "折线统计图",
     "description": "复式折线统计图用两条不同的折线表示两组数据，可以同时比较两组数据的变化情况，一般用图例区分。",
     "prerequisites": ["own_g5_060"]},
    {"id": "own_g5_062", "name": "折线统计图的分析", "grade": 5, "volume": "下", "unit": "折线统计图",
     "description": "看折线统计图时，先看横轴、纵轴和图例，再看折线的起伏：线越陡，变化越快；线越平，变化越慢。",
     "prerequisites": ["own_g5_061"]},
    {"id": "own_g5_063", "name": "找次品的方法", "grade": 5, "volume": "下", "unit": "数学广角——找次品",
     "description": "找次品时，把待测物品分成 3 份（尽量平均），用天平称，次品在哪一份就重点称哪一份，这样次数最少。",
     "prerequisites": ["own_g5_035"]},
    {"id": "own_g5_064", "name": "找次品的最少次数", "grade": 5, "volume": "下", "unit": "数学广角——找次品",
     "description": "找次品保证能找出所用的最少次数与物品个数有关：3 个以内 1 次，4～9 个 2 次，10～27 个 3 次，28～81 个 4 次。",
     "prerequisites": ["own_g5_063"]},
]

POINTS = POINTS_SHANG + POINTS_XIA

# ---------------------------------------------------------------------------
# 出题器：每个函数返回 (kind, stem, answer, verify, options_or_None)
# ---------------------------------------------------------------------------

def q(kind, stem, answer, verify, options=None):
    return {"kind": kind, "stem": stem, "answer": answer, "verify": verify,
            "options": options} if options is not None else \
           {"kind": kind, "stem": stem, "answer": answer, "verify": verify}


# ---- 小数四则（dec_arith / dec_round / dec_compare） ----

def b_dec_arith(rng, variant):
    if variant == "mul":
        a, b = rand_dec(rng, 1, 9, 1), rng.randint(2, 9)
        expr = f"{a}*{b}"
        return q("dec_arith", f"计算：{a} × {b} =（ ）", fmt_dec(eval_frac_expr(expr)),
                 {"kind": "dec_arith", "expr": expr})
    if variant == "mul_b":
        a = "0." + rng.choice(["25", "35", "45", "15", "65", "85"])
        b = rng.randint(2, 9)
        expr = f"{a}*{b}"
        return q("dec_arith", f"计算：{a} × {b} =（ ）", fmt_dec(eval_frac_expr(expr)),
                 {"kind": "dec_arith", "expr": expr})
    if variant in ("mul2", "mul2_b"):
        a = rand_dec(rng, 1, 9, 1)
        b = rand_dec(rng, 1, 9, 1) if variant == "mul2" else rand_dec(rng, 0, 1, 2)
        expr = f"{a}*{b}"
        return q("dec_arith", f"计算：{a} × {b} =（ ）", fmt_dec(eval_frac_expr(expr)),
                 {"kind": "dec_arith", "expr": expr})
    if variant == "add":
        a, b = rand_dec(rng, 1, 9, 1), rand_dec(rng, 1, 9, 2)
        expr = f"{a}+{b}"
        return q("dec_arith", f"计算：{a} + {b} =（ ）", fmt_dec(eval_frac_expr(expr)),
                 {"kind": "dec_arith", "expr": expr})
    if variant == "sub":
        a = rand_dec(rng, 5, 9, 1)
        b = rand_dec(rng, 1, 4, 1)
        expr = f"{a}-{b}"
        return q("dec_arith", f"计算：{a} − {b} =（ ）", fmt_dec(eval_frac_expr(expr)),
                 {"kind": "dec_arith", "expr": expr})
    if variant in ("div_int", "div_int2"):
        d = rng.randint(2, 9)
        quot = rand_dec(rng, 1, 9, 1)
        dividend = fmt_dec(F(quot) * d)
        expr = f"{dividend}/{d}"
        return q("dec_arith", f"计算：{dividend} ÷ {d} =（ ）", fmt_dec(eval_frac_expr(expr)),
                 {"kind": "dec_arith", "expr": expr})
    if variant in ("div_dec", "div_dec2"):
        d = rand_dec(rng, 0, 2, 1)
        if F(d) == 0:
            d = "0.5"
        quot = rand_dec(rng, 1, 9, 1) if rng.random() < 0.5 else str(rng.randint(2, 9))
        dividend = fmt_dec(F(quot) * F(d))
        expr = f"{dividend}/{d}"
        return q("dec_arith", f"计算：{dividend} ÷ {d} =（ ）", fmt_dec(eval_frac_expr(expr)),
                 {"kind": "dec_arith", "expr": expr})
    if variant == "word_mul":
        food, unit = rng.choice([("苹果", "千克"), ("香蕉", "千克"), ("葡萄", "千克"), ("大米", "千克")])
        p, qty = rand_dec(rng, 2, 9, 1), rand_dec(rng, 1, 9, 1)
        expr = f"{p}*{qty}"
        return q("dec_arith", f"每{unit}{food} {p} 元，买 {qty} {unit}要付（ ）元",
                 fmt_dec(eval_frac_expr(expr)), {"kind": "dec_arith", "expr": expr})
    if variant == "word_mul2":
        item, p, n = rng.choice([("钢笔", rand_dec(rng, 3, 9, 1), rng.randint(2, 9)),
                                 ("练习本", rand_dec(rng, 1, 4, 1), rng.randint(3, 12)),
                                 ("水彩笔", rand_dec(rng, 2, 8, 1), rng.randint(2, 8))])
        expr = f"{p}*{n}"
        return q("dec_arith", f"一支{item} {p} 元，买 {n} 支一共（ ）元",
                 fmt_dec(eval_frac_expr(expr)), {"kind": "dec_arith", "expr": expr})
    if variant == "word_mul3":
        speed, mins = rand_dec(rng, 1, 4, 1), rng.randint(5, 30)
        expr = f"{speed}*{mins}"
        return q("dec_arith", f"一辆汽车每分钟行驶 {speed} 千米，{mins} 分钟行驶（ ）千米",
                 fmt_dec(eval_frac_expr(expr)), {"kind": "dec_arith", "expr": expr})
    if variant == "word_div":
        n = rng.randint(2, 9)
        per = rand_dec(rng, 1, 9, 1)
        total = fmt_dec(F(per) * n)
        expr = f"{total}/{n}"
        return q("dec_arith", f"把 {total} 千克糖平均装在 {n} 个袋子里，每个袋子装（ ）千克",
                 fmt_dec(eval_frac_expr(expr)), {"kind": "dec_arith", "expr": expr})
    if variant == "word_mix":
        a = rng.randint(3, 9)
        b = rand_dec(rng, 1, 4, 1)
        h = rng.randint(3, 8)
        expr = f"{a}+{h - 2}*{b}"
        return q("dec_arith",
                 f"停车场收费：前 2 小时收费 {a} 元，超过 2 小时的部分每小时 {b} 元。小明停车 {h} 小时，应付（ ）元",
                 fmt_dec(eval_frac_expr(expr)), {"kind": "dec_arith", "expr": expr})
    if variant == "law":
        a, c = rng.choice([("2.5", "4"), ("0.25", "4"), ("1.25", "8"), ("0.5", "2")])
        b = rand_dec(rng, 1, 9, 1)
        expr = f"{a}*{b}*{c}"
        return q("dec_arith", f"用简便方法计算：{a} × {b} × {c} =（ ）",
                 fmt_dec(eval_frac_expr(expr)), {"kind": "dec_arith", "expr": expr})
    if variant == "law_dist":
        a = rng.choice(["1.2", "2.5", "0.8", "3.5"])
        b = rand_dec(rng, 1, 9, 1)
        c = fmt_dec(F(10) - F(b))
        expr = f"{a}*{b}+{a}*{c}"
        return q("dec_arith", f"用简便方法计算：{a} × {b} + {a} × {c} =（ ）",
                 fmt_dec(eval_frac_expr(expr)), {"kind": "dec_arith", "expr": expr})
    if variant == "pattern":
        digit, k = rng.choice([("9", 3), ("1", 3), ("9", 2)])
        base = "0." + digit * k
        expr = f"{base}*{base}"
        if digit == "9" and k == 3:
            stem = ("观察规律：0.9 × 0.9 = 0.81，0.99 × 0.99 = 0.9801，"
                    "0.999 × 0.999 =（ ）")
        elif digit == "1":
            stem = ("观察规律：0.1 × 0.1 = 0.01，0.11 × 0.11 = 0.0121，"
                    "0.111 × 0.111 =（ ）")
        else:
            stem = "观察规律：0.9 × 0.9 = 0.81，0.99 × 0.99 =（ ）"
        return q("dec_arith", stem, fmt_dec(eval_frac_expr(expr)),
                 {"kind": "dec_arith", "expr": expr})
    raise ValueError(f"dec_arith 未知变体：{variant}")


def b_dec_round(rng, variant):
    if variant in ("prod", "prod2"):
        a = rand_dec(rng, 1, 9, 1 if variant == "prod" else 2)
        b = rand_dec(rng, 1, 9, 1)
        digits = 1 if variant == "prod" else 2
        expr = f"{a}*{b}"
        ans = fmt_dec_fixed(eval_frac_expr(expr), digits)
        return q("dec_round", f"计算 {a} × {b}，积保留 {digits} 位小数约是（ ）", ans,
                 {"kind": "dec_round", "expr": expr, "digits": digits})
    if variant in ("quot", "quot2"):
        a = rng.randint(2, 20)
        b = rng.choice([3, 6, 7, 11])
        digits = 2 if variant == "quot" else 1
        expr = f"{a}/{b}"
        ans = fmt_dec_fixed(eval_frac_expr(expr), digits)
        return q("dec_round", f"计算 {a} ÷ {b}，商保留 {digits} 位小数约是（ ）", ans,
                 {"kind": "dec_round", "expr": expr, "digits": digits})
    if variant == "word":
        p, qty = rand_dec(rng, 2, 9, 1), rand_dec(rng, 1, 9, 2)
        expr = f"{p}*{qty}"
        ans = fmt_dec_fixed(eval_frac_expr(expr), 1)
        return q("dec_round",
                 f"每千克糖果 {p} 元，妈妈买了 {qty} 千克，应付（ ）元（结果保留一位小数）",
                 ans, {"kind": "dec_round", "expr": expr, "digits": 1})
    raise ValueError(f"dec_round 未知变体：{variant}")


def b_dec_compare(rng, variant):
    a = rand_dec(rng, 1, 9, 2)
    b = rand_dec(rng, 1, 9, 2)
    if rng.random() < 0.2:
        b = a
    fa, fb = F(a), F(b)
    ans = ">" if fa > fb else ("<" if fa < fb else "=")
    if variant == "bare":
        return q("dec_compare", f"在（ ）里填上＞、＜或＝：{a}（ ）{b}", ans,
                 {"kind": "dec_compare", "a": a, "b": b})
    if variant == "choice":
        opts, ci = make_options(rng, ans, [">", "<", "="])
        return q("choice_dec_compare", f"比较大小：{a}（ ）{b}", ans,
                 {"kind": "choice_dec_compare", "a": a, "b": b,
                  "options": opts, "correct": ci}, opts)
    raise ValueError(f"dec_compare 未知变体：{variant}")


# ---- 方程（equation / equation_set / equation_prop / letter） ----

def b_equation(rng, variant):
    if variant == "x+a":
        a = rand_dec(rng, 1, 9, 1) if rng.random() < 0.5 else str(rng.randint(1, 9))
        x = str(rng.randint(2, 15)) if rng.random() < 0.5 else rand_dec(rng, 1, 9, 1)
        b = fmt_dec(F(x) + F(a))
        return q("equation", f"解方程：x + {a} = {b}，x =（ ）", fmt_dec(F(x)),
                 {"kind": "equation", "form": "x+a", "a": a, "b": b})
    if variant == "x-a":
        a = rand_dec(rng, 1, 9, 1) if rng.random() < 0.5 else str(rng.randint(1, 9))
        x = str(rng.randint(5, 20)) if rng.random() < 0.5 else rand_dec(rng, 5, 9, 1)
        b = fmt_dec(F(x) - F(a))
        return q("equation", f"解方程：x − {a} = {b}，x =（ ）", fmt_dec(F(x)),
                 {"kind": "equation", "form": "x-a", "a": a, "b": b})
    if variant == "ax":
        a = rng.randint(2, 9)
        x = str(rng.randint(2, 12)) if rng.random() < 0.5 else rand_dec(rng, 1, 9, 1)
        b = fmt_dec(F(a) * F(x))
        return q("equation", f"解方程：{a}x = {b}，x =（ ）", fmt_dec(F(x)),
                 {"kind": "equation", "form": "ax", "a": a, "b": b})
    if variant in ("ax+b", "ax-b"):
        a = rng.randint(2, 9)
        x = str(rng.randint(2, 12)) if rng.random() < 0.5 else rand_dec(rng, 1, 9, 1)
        b = rand_dec(rng, 1, 9, 1) if rng.random() < 0.5 else str(rng.randint(1, 9))
        if variant == "ax+b":
            c = fmt_dec(F(a) * F(x) + F(b))
            stem = f"解方程：{a}x + {b} = {c}，x =（ ）"
        else:
            c = fmt_dec(F(a) * F(x) - F(b))
            if F(c) <= 0:
                return b_equation(rng, variant)
            stem = f"解方程：{a}x − {b} = {c}，x =（ ）"
        return q("equation", stem, fmt_dec(F(x)),
                 {"kind": "equation", "form": variant, "a": a, "b": b, "c": c})
    if variant == "word":
        a = rng.randint(2, 9)
        x = rng.randint(2, 12)
        b = a * x
        item = rng.choice(["钢笔", "练习本", "笔记本", "水彩笔"])
        return q("equation",
                 f"{a} 支{item}共 {b} 元，设每支{item} x 元，方程是 {a}x={b}，x =（ ）",
                 str(x), {"kind": "equation", "form": "ax", "a": a, "b": b})
    raise ValueError(f"equation 未知变体：{variant}")


def b_equation_set(rng, variant):
    a = rng.randint(2, 9)
    x = rng.randint(2, 12)
    b = a * x
    if variant == "set":
        item = rng.choice(["钢笔", "练习本", "笔记本"])
        stem = (f"小红买了 {a} 支同样的{item}，共花 {b} 元。设每支{item} x 元，"
                f"列出的方程是（ ）")
    else:
        item = rng.choice(["苹果", "香蕉", "橘子"])
        stem = (f"妈妈买了 {a} 千克{item}，共花 {b} 元。设每千克{item} x 元，"
                f"列出的方程是（ ）")
    correct = f"{a}x={b}"
    opts, ci = make_options(rng, correct, [f"x+{a}={b}", f"x÷{a}={b}", f"{a}+x={b}"])
    return q("equation_set", stem, correct,
             {"kind": "equation_set", "a": a, "b": b, "options": opts, "correct": ci}, opts)


def b_equation_prop(rng, variant):
    k = rng.randint(2, 9)
    if variant == "add":
        return q("equation_prop", f"如果 a = b，那么 a + {k} = b +（ ）", str(k),
                 {"kind": "equation_prop", "k": k, "op": "+"})
    if variant == "sub":
        return q("equation_prop", f"如果 x = y，那么 x − {k} = y −（ ）", str(k),
                 {"kind": "equation_prop", "k": k, "op": "-"})
    if variant == "mul":
        return q("equation_prop", f"如果 a = b，那么 a × {k} = b ×（ ）", str(k),
                 {"kind": "equation_prop", "k": k, "op": "*"})
    raise ValueError(f"equation_prop 未知变体：{variant}")


def b_letter(rng, variant):
    if variant == "expr1":
        tpl = rng.choice([("3a+2", "a"), ("5x-3", "x"), ("2a+5", "a"), ("4b-1", "b")])
        expr_tpl, var = tpl
        val = rng.randint(2, 9)
        num = eval_frac_expr(_letter_to_expr(expr_tpl, {var: val}))
        stem_var = f"当 {var} = {val} 时，{expr_tpl} =（ ）"
        return q("letter", stem_var, fmt_dec(num),
                 {"kind": "letter", "expr": expr_tpl, "values": {var: val}})
    if variant == "expr2":
        tpl = rng.choice([("a+5b", ("a", "b")), ("2a+3b", ("a", "b")), ("a-b", ("a", "b"))])
        expr_tpl, (v1, v2) = tpl
        val1 = rng.randint(3, 9)
        val2 = rng.randint(1, val1 - 1) if expr_tpl == "a-b" else rng.randint(2, 9)
        num = eval_frac_expr(_letter_to_expr(expr_tpl, {v1: val1, v2: val2}))
        return q("letter", f"当 {v1} = {val1}，{v2} = {val2} 时，{expr_tpl} =（ ）",
                 fmt_dec(num),
                 {"kind": "letter", "expr": expr_tpl, "values": {v1: val1, v2: val2}})
    if variant == "div":
        b = rng.randint(2, 9)
        a = b * rng.randint(2, 9)
        return q("letter", f"当 a = {a}，b = {b} 时，a÷b =（ ）",
                 fmt_dec(F(a) / b),
                 {"kind": "letter", "expr": "a/b", "values": {"a": a, "b": b}})
    if variant == "formula":
        a, b = rng.randint(2, 9), rng.randint(2, 9)
        if rng.random() < 0.5:
            return q("letter",
                     f"长方形长 {a} 米，宽 {b} 米，面积 S = ab，S =（ ）平方米",
                     str(a * b),
                     {"kind": "letter", "expr": "a*b", "values": {"a": a, "b": b}})
        return q("letter",
                 f"长方形长 {a} 米，宽 {b} 米，周长 C = 2(a+b)，C =（ ）米",
                 str(2 * (a + b)),
                 {"kind": "letter", "expr": "2*(a+b)", "values": {"a": a, "b": b}})
    if variant == "formula2":
        a = rng.randint(2, 9)
        return q("letter", f"正方形边长 {a} 厘米，面积 S = a×a，S =（ ）平方厘米",
                 str(a * a),
                 {"kind": "letter", "expr": "a*a", "values": {"a": a}})
    raise ValueError(f"letter 未知变体：{variant}")


def _letter_to_expr(tpl, values):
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


# ---- 面积 / 体积 / 棱长 / 单位换算 ----

def b_area(rng, variant):
    if variant in ("para", "para2", "para_dec", "word_para"):
        b = rand_dec(rng, 2, 9, 1) if variant in ("para_dec",) else str(rng.randint(2, 9))
        h = rand_dec(rng, 2, 9, 1) if variant in ("para2", "para_dec") else str(rng.randint(2, 9))
        val = F(b) * F(h)
        stem = (f"一块平行四边形菜地，底 {b} 米，高 {h} 米，它的面积是（ ）平方米"
                if variant == "word_para" else
                f"平行四边形的底是 {b} 米，高是 {h} 米，面积是（ ）平方米")
        return q("area", stem, fmt_dec(val),
                 {"kind": "area", "shape": "para", "b": b, "h": h})
    if variant in ("tri", "tri2", "tri_dec", "word_tri"):
        b = rng.choice([2, 4, 6, 8, 10, 12])
        h = rand_dec(rng, 2, 9, 1) if variant in ("tri2", "tri_dec") else str(rng.randint(2, 9))
        val = F(b) * F(h) / 2
        stem = (f"一块三角形草地，底 {b} 米，高 {h} 米，它的面积是（ ）平方米"
                if variant == "word_tri" else
                f"三角形的底是 {b} 厘米，高是 {h} 厘米，面积是（ ）平方厘米")
        return q("area", stem, fmt_dec(val),
                 {"kind": "area", "shape": "tri", "b": b, "h": h})
    if variant in ("trap", "trap2", "trap_dec", "word_trap"):
        a = rng.randint(2, 9)
        b = a + rng.choice([2, 4, 6])  # 上底+下底为偶数，面积好算
        h = rand_dec(rng, 2, 9, 1) if variant in ("trap2", "trap_dec") else str(rng.randint(2, 9))
        val = (F(a) + F(b)) * F(h) / 2
        stem = (f"一个梯形水渠的横截面，上底 {a} 米，下底 {b} 米，高 {h} 米，面积是（ ）平方米"
                if variant == "word_trap" else
                f"梯形的上底是 {a} 米，下底是 {b} 米，高是 {h} 米，面积是（ ）平方米")
        return q("area", stem, fmt_dec(val),
                 {"kind": "area", "shape": "trap", "a": a, "b": b, "h": h})
    if variant in ("combo", "combo2", "combo3", "word_combo"):
        if variant == "combo2":
            L, W = rng.randint(6, 12), rng.randint(4, 8)
            l, w = rng.randint(2, L - 2), rng.randint(2, W - 2)
            parts = [{"shape": "rect", "l": L, "w": W, "sign": 1},
                     {"shape": "rect", "l": l, "w": w, "sign": -1}]
            val = L * W - l * w
            stem = (f"一个长 {L} 厘米、宽 {W} 厘米的长方形，剪去一个长 {l} 厘米、宽 {w} 厘米"
                    f"的小长方形，剩下图形的面积是（ ）平方厘米")
        elif variant == "combo3":
            a = rng.randint(2, 6)
            b = a + rng.choice([2, 4])
            h = rng.randint(2, 6)
            l, w = rng.randint(3, 8), rng.randint(2, 5)
            parts = [{"shape": "trap", "a": a, "b": b, "h": h, "sign": 1},
                     {"shape": "rect", "l": l, "w": w, "sign": 1}]
            val = (a + b) * h // 2 + l * w
            stem = (f"一个组合图形由梯形和长方形组成，梯形上底 {a} 厘米、下底 {b} 厘米、"
                    f"高 {h} 厘米，长方形长 {l} 厘米、宽 {w} 厘米，面积是（ ）平方厘米")
        else:
            l, w = rng.randint(3, 9), rng.randint(2, 6)
            b = rng.choice([2, 4, 6, 8])
            h = rng.randint(2, 6)
            parts = [{"shape": "rect", "l": l, "w": w, "sign": 1},
                     {"shape": "tri", "b": b, "h": h, "sign": 1}]
            val = l * w + b * h // 2
            stem = (f"一个组合图形由长方形和三角形组成，长方形长 {l} 厘米、宽 {w} 厘米，"
                    f"三角形底 {b} 厘米、高 {h} 厘米，面积是（ ）平方厘米"
                    if variant == "word_combo" else
                    f"下图是一个长方形和一个三角形组成的图形，长方形长 {l} 厘米、宽 {w} 厘米，"
                    f"三角形底 {b} 厘米、高 {h} 厘米，组合图形的面积是（ ）平方厘米")
        return q("area", stem, fmt_dec(F(val)),
                 {"kind": "area", "shape": "combo", "parts": parts})
    raise ValueError(f"area 未知变体：{variant}")


def b_volume(rng, variant):
    if variant in ("cuboid_vol", "cuboid_vol2", "vol_word"):
        l, w, h = rng.randint(2, 9), rng.randint(2, 9), rng.randint(2, 9)
        val = l * w * h
        stem = (f"一个长方体容器，长 {l} 分米，宽 {w} 分米，高 {h} 分米，能装水（ ）升"
                if variant == "vol_word" else
                f"长方体的长是 {l} 分米，宽是 {w} 分米，高是 {h} 分米，体积是（ ）立方分米")
        return q("volume", stem, str(val),
                 {"kind": "volume", "shape": "cuboid", "ask": "volume", "l": l, "w": w, "h": h})
    if variant == "cube_vol":
        a = rng.randint(2, 9)
        return q("volume", f"正方体的棱长是 {a} 分米，体积是（ ）立方分米", str(a ** 3),
                 {"kind": "volume", "shape": "cube", "ask": "volume", "a": a})
    if variant in ("cuboid_surf", "cuboid_surf2", "surf_word"):
        l, w, h = rng.randint(2, 9), rng.randint(2, 9), rng.randint(2, 9)
        val = 2 * (l * w + l * h + w * h)
        stem = (f"一个长方体礼品盒，长 {l} 厘米，宽 {w} 厘米，高 {h} 厘米，"
                f"做这个礼品盒至少需要纸板（ ）平方厘米"
                if variant == "surf_word" else
                f"长方体的长是 {l} 厘米，宽是 {w} 厘米，高是 {h} 厘米，表面积是（ ）平方厘米")
        return q("volume", stem, str(val),
                 {"kind": "volume", "shape": "cuboid", "ask": "surface", "l": l, "w": w, "h": h})
    if variant == "cube_surf":
        a = rng.randint(2, 9)
        return q("volume", f"正方体的棱长是 {a} 厘米，表面积是（ ）平方厘米", str(6 * a * a),
                 {"kind": "volume", "shape": "cube", "ask": "surface", "a": a})
    if variant in ("capacity", "capacity2", "capacity_word"):
        if rng.random() < 0.5 or variant == "capacity_word":
            l, w, h = rng.randint(2, 9), rng.randint(2, 9), rng.randint(2, 9)
            val = l * w * h
            stem = (f"一个长方体水箱从里面量长 {l} 分米，宽 {w} 分米，高 {h} 分米，"
                    f"这个水箱能装水（ ）升")
            verify = {"kind": "volume", "shape": "cuboid", "ask": "capacity",
                      "l": l, "w": w, "h": h}
        else:
            a = rng.randint(2, 9)
            val = a ** 3
            stem = f"一个正方体水箱，棱长 {a} 分米，能装水（ ）升"
            verify = {"kind": "volume", "shape": "cube", "ask": "capacity", "a": a}
        return q("volume", stem, str(val), verify)
    raise ValueError(f"volume 未知变体：{variant}")


def b_prism_edges(rng, variant):
    if variant == "cuboid":
        l, w, h = rng.randint(2, 9), rng.randint(2, 9), rng.randint(2, 9)
        return q("prism_edges",
                 f"一个长方体，长 {l} 厘米，宽 {w} 厘米，高 {h} 厘米，棱长总和是（ ）厘米",
                 4 * (l + w + h),
                 {"kind": "prism_edges", "shape": "cuboid", "l": l, "w": w, "h": h})
    if variant == "cube":
        a = rng.randint(2, 9)
        return q("prism_edges", f"一个正方体，棱长 {a} 厘米，棱长总和是（ ）厘米",
                 12 * a,
                 {"kind": "prism_edges", "shape": "cube", "a": a})
    raise ValueError(f"prism_edges 未知变体：{variant}")


def b_cube_count(rng, variant):
    ask, shape = variant.split(":")
    label = "长方体" if shape == "cuboid" else "正方体"
    vals = {"faces": (6, "个面"), "edges": (12, "条棱"), "vertices": (8, "个顶点")}
    n, unit = vals[ask]
    return q("cube_count", f"{label}有（ ）{unit}", n,
             {"kind": "cube_count", "shape": shape, "ask": ask})


AREA_RATES = {"m2": 10000, "dm2": 100, "cm2": 1}
AREA_LABELS = {"m2": "平方米", "dm2": "平方分米", "cm2": "平方厘米"}
VOL_RATES = {"m3": 1000000, "dm3": 1000, "cm3": 1}
VOL_LABELS = {"m3": "立方米", "dm3": "立方分米", "cm3": "立方厘米"}
CAP_RATES = {"L": 1000, "mL": 1}
CAP_LABELS = {"L": "升", "mL": "毫升"}


def b_unit_convert(rng, variant):
    if variant in ("area", "area2", "area3"):
        if variant == "area":
            frm, to, value = "m2", "dm2", rng.randint(1, 9)
        elif variant == "area2":
            frm, to, value = "dm2", "m2", rng.randint(1, 9) * 100
        else:
            frm, to, value = rng.choice([("cm2", "dm2", rng.randint(1, 9) * 100),
                                         ("m2", "cm2", rng.randint(1, 9))])
        rates = AREA_RATES
        labels = AREA_LABELS
        ans = value * rates[frm] // rates[to]
        return q("unit_convert", f"{value} {labels[frm]} =（ ）{labels[to]}", ans,
                 {"kind": "unit_convert", "value": value, "from": frm, "to": to, "rates": rates})
    if variant == "ha":
        if rng.random() < 0.5:
            value = rng.randint(1, 9)
            frm, to, rates = "ha", "m2", {"ha": 10000, "m2": 1}
            labels = {"ha": "公顷", "m2": "平方米"}
        else:
            value = rng.randint(1, 9) * 10000
            frm, to, rates = "m2", "ha", {"ha": 10000, "m2": 1}
            labels = {"ha": "公顷", "m2": "平方米"}
        ans = value * rates[frm] // rates[to]
        return q("unit_convert", f"{value} {labels[frm]} =（ ）{labels[to]}", ans,
                 {"kind": "unit_convert", "value": value, "from": frm, "to": to, "rates": rates})
    if variant in ("volume", "volume2"):
        if variant == "volume":
            frm, to, value = rng.choice([("m3", "dm3", rng.randint(1, 9)),
                                         ("dm3", "cm3", rng.randint(1, 9))])
        else:
            frm, to, value = rng.choice([("dm3", "m3", rng.randint(1, 9) * 1000),
                                         ("cm3", "dm3", rng.randint(1, 9) * 1000)])
        rates = VOL_RATES
        labels = VOL_LABELS
        ans = value * rates[frm] // rates[to]
        return q("unit_convert", f"{value} {labels[frm]} =（ ）{labels[to]}", ans,
                 {"kind": "unit_convert", "value": value, "from": frm, "to": to, "rates": rates})
    if variant == "capacity":
        if rng.random() < 0.5:
            frm, to, value = "L", "mL", rng.randint(1, 9)
        else:
            frm, to, value = "mL", "L", rng.randint(1, 9) * 1000
        rates = CAP_RATES
        labels = CAP_LABELS
        ans = value * rates[frm] // rates[to]
        return q("unit_convert", f"{value} {labels[frm]} =（ ）{labels[to]}", ans,
                 {"kind": "unit_convert", "value": value, "from": frm, "to": to, "rates": rates})
    raise ValueError(f"unit_convert 未知变体：{variant}")

# ---- 分数（fraction / frac_div / frac_equal / frac_reduce / frac_common /
#      frac_arith / frac_arith3 / frac_decimal / cycle / pattern_dec） ----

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


def b_fraction(rng, variant):
    den = rng.randint(2, 12)
    num = rng.randint(1, den - 1)
    if variant == "value":
        return q("fraction", f"把 1 米平均分成 {den} 份，取其中的 {num} 份是（ ）米",
                 f"{num}/{den}", {"kind": "fraction", "num": num, "den": den, "mode": "value"})
    if variant == "read":
        return q("fraction", f"{num}/{den} 读作（ ）", f"{num_to_zh(den)}分之{num_to_zh(num)}",
                 {"kind": "fraction", "num": num, "den": den, "mode": "read"})
    if variant == "write":
        reading = f"{num_to_zh(den)}分之{num_to_zh(num)}"
        return q("fraction", f"{reading}写作（ ）", f"{num}/{den}",
                 {"kind": "fraction", "num": num, "den": den, "mode": "write"})
    if variant == "word":
        return q("fraction", f"一根绳子长 5 米，平均分成 {den} 段，每段是这根绳子的（ ）",
                 f"1/{den}", {"kind": "fraction", "num": 1, "den": den, "mode": "value"})
    raise ValueError(f"fraction 未知变体：{variant}")


def b_frac_div(rng, variant):
    a = rng.randint(1, 9)
    b = rng.randint(2, 12)
    if a == b:
        b = a + 1
    if variant == "div":
        return q("frac_div", f"{a} ÷ {b} =（ ）（用分数表示）", fmt_frac(F(a, b)),
                 {"kind": "frac_div", "a": a, "b": b})
    if variant == "div2":
        return q("frac_div", f"把 {a} 米长的绳子平均分成 {b} 段，每段长（ ）米",
                 fmt_frac(F(a, b)), {"kind": "frac_div", "a": a, "b": b})
    if variant == "word":
        return q("frac_div", f"{a} 千克糖平均分给 {b} 个小朋友，每个小朋友分到（ ）千克",
                 fmt_frac(F(a, b)), {"kind": "frac_div", "a": a, "b": b})
    raise ValueError(f"frac_div 未知变体：{variant}")


def b_choice_frac_type(rng, variant):
    ask = "proper" if variant.startswith("proper") else "improper"
    proper = (rng.randint(1, 5), rng.randint(6, 12))
    improper = (rng.randint(5, 12), rng.randint(2, 5))
    equal = (rng.randint(2, 9), rng.randint(2, 9))
    equal = (equal[0], equal[0])
    fracs = [proper, improper, equal]
    rng.shuffle(fracs)
    opts = [f"{n}/{d}" for n, d in fracs]
    if ask == "proper":
        correct = next(i for i, (n, d) in enumerate(fracs) if n < d)
        stem = "下面各数中，（ ）是真分数。"
    else:
        correct = next(i for i, (n, d) in enumerate(fracs) if n >= d)
        stem = "下面各数中，（ ）是假分数。"
    return q("choice_frac_type", stem, opts[correct],
             {"kind": "choice_frac_type", "fracs": [[n, d] for n, d in fracs],
              "ask": ask, "options": opts, "correct": correct}, opts)


def b_frac_equal(rng, variant):
    num = rng.randint(1, 7)
    den = rng.randint(num + 1, 12)
    k = rng.randint(2, 5)
    if variant == "mul":
        return q("frac_equal", f"{num}/{den} 的分子和分母同时乘 {k}，得到（ ）",
                 f"{num * k}/{den * k}",
                 {"kind": "frac_equal", "num": num, "den": den, "k": k, "ask": "value"})
    if variant == "mul2":
        return q("frac_equal", f"根据分数的基本性质，{num}/{den} = {num * k}/（ ）",
                 str(den * k),
                 {"kind": "frac_equal", "num": num, "den": den, "k": k, "ask": "den"})
    if variant == "missing":
        return q("frac_equal", f"根据分数的基本性质，{num}/{den} =（ ）/{den * k}",
                 str(num * k),
                 {"kind": "frac_equal", "num": num, "den": den, "k": k, "ask": "num"})
    if variant == "missing2":
        return q("frac_equal", f"{num}/{den} = {num * k}/（ ），括号里应填（ ）",
                 str(den * k),
                 {"kind": "frac_equal", "num": num, "den": den, "k": k, "ask": "den"})
    raise ValueError(f"frac_equal 未知变体：{variant}")


def b_frac_reduce(rng, variant):
    den = rng.choice([6, 8, 9, 10, 12, 14, 15, 16, 18, 20, 21, 24])
    divs = [d for d in divisors(den) if 1 < d < den]
    g = rng.choice(divs)
    num = g * rng.randint(1, den // g - 1)
    if variant == "reduce":
        stem = f"把 {num}/{den} 化成最简分数是（ ）"
    elif variant == "reduce2":
        stem = f"约分：{num}/{den} =（ ）"
    else:
        stem = f"把 {num}/{den} 约分，结果是（ ）"
    return q("frac_reduce", stem, fmt_frac(F(num, den)),
             {"kind": "frac_reduce", "num": num, "den": den})


def b_frac_common(rng, variant):
    d1, d2 = rng.sample([2, 3, 4, 5, 6, 8], 2)
    n1 = rng.randint(1, d1 - 1)
    n2 = rng.randint(1, d2 - 1)
    import math
    L = d1 * d2 // math.gcd(d1, d2)
    ans = f"{n1 * L // d1}/{L} 和 {n2 * L // d2}/{L}"
    if variant == "common":
        stem = f"把 {n1}/{d1} 和 {n2}/{d2} 通分，结果是（ ）"
    elif variant == "common2":
        stem = f"通分：{n1}/{d1} 和 {n2}/{d2} =（ ）和（ ）"
    else:
        stem = (f"小明和小红各做一道题，小明用了 {n1}/{d1} 小时，小红用了 {n2}/{d2} 小时，"
                f"把这两个分数通分，结果是（ ）")
    return q("frac_common", stem, ans,
             {"kind": "frac_common", "n1": n1, "d1": d1, "n2": n2, "d2": d2})


def _frac_pair(rng, diff=False):
    if diff:
        d1, d2 = rng.sample([2, 3, 4, 5, 6, 8, 9, 10, 12], 2)
    else:
        d1 = d2 = rng.randint(2, 12)
    n1 = rng.randint(1, d1 - 1)
    n2 = rng.randint(1, d2 - 1)
    return n1, d1, n2, d2


def b_frac_arith(rng, variant):
    if variant in ("same_add", "same_add2"):
        n1, d1, n2, d2 = _frac_pair(rng, diff=False)
        res = F(n1, d1) + F(n2, d2)
        stem = f"计算：{n1}/{d1} + {n2}/{d2} =（ ）"
        return q("frac_arith", stem, fmt_frac(res),
                 {"kind": "frac_arith", "n1": n1, "d1": d1, "n2": n2, "d2": d2, "op": "+"})
    if variant == "same_sub":
        n1, d1, n2, d2 = _frac_pair(rng, diff=False)
        if n1 <= n2:
            n1, n2 = n2, n1
            if n1 == n2:
                n1 = n2 + 1 if n2 + 1 < d1 else n2
                if n1 == n2:
                    return b_frac_arith(rng, variant)
        res = F(n1, d1) - F(n2, d2)
        stem = f"计算：{n1}/{d1} − {n2}/{d2} =（ ）"
        return q("frac_arith", stem, fmt_frac(res),
                 {"kind": "frac_arith", "n1": n1, "d1": d1, "n2": n2, "d2": d2, "op": "-"})
    if variant in ("diff_add", "diff_add2"):
        n1, d1, n2, d2 = _frac_pair(rng, diff=True)
        res = F(n1, d1) + F(n2, d2)
        stem = f"计算：{n1}/{d1} + {n2}/{d2} =（ ）"
        return q("frac_arith", stem, fmt_frac(res),
                 {"kind": "frac_arith", "n1": n1, "d1": d1, "n2": n2, "d2": d2, "op": "+"})
    if variant == "diff_sub":
        n1, d1, n2, d2 = _frac_pair(rng, diff=True)
        if F(n1, d1) == F(n2, d2):
            return b_frac_arith(rng, variant)
        if F(n1, d1) < F(n2, d2):
            n1, d1, n2, d2 = n2, d2, n1, d1
        res = F(n1, d1) - F(n2, d2)
        stem = f"计算：{n1}/{d1} − {n2}/{d2} =（ ）"
        return q("frac_arith", stem, fmt_frac(res),
                 {"kind": "frac_arith", "n1": n1, "d1": d1, "n2": n2, "d2": d2, "op": "-"})
    if variant == "mixed":
        whole = rng.randint(1, 3)
        d = rng.randint(2, 12)
        n = rng.randint(1, d - 1)
        op = rng.choice(["+", "-"])
        if op == "+":
            res = whole + F(n, d)
            stem = f"计算：{whole} + {n}/{d} =（ ）"
        else:
            res = whole - F(n, d)
            stem = f"计算：{whole} − {n}/{d} =（ ）"
        return q("frac_arith", stem, fmt_frac(res),
                 {"kind": "frac_arith", "n1": whole * d, "d1": d, "n2": n, "d2": d, "op": op})
    if variant in ("word", "word2"):
        n1, d1, n2, d2 = _frac_pair(rng, diff=(variant == "word2"))
        if variant == "word":
            stem = (f"小明看一本书，第一天看了全书的 {n1}/{d1}，第二天看了全书的 {n2}/{d2}，"
                    f"两天一共看了全书的（ ）")
            res = F(n1, d1) + F(n2, d2)
            op = "+"
        else:
            if F(n1, d1) <= F(n2, d2):
                n1, d1, n2, d2 = n2, d2, n1, d1
            stem = (f"一根绳子长 1 米，第一次用去 {n2}/{d2} 米，第二次用去 {n1}/{d1} 米，"
                    f"两次一共用去（ ）米")
            res = F(n1, d1) + F(n2, d2)
            op = "+"
        return q("frac_arith", stem, fmt_frac(res),
                 {"kind": "frac_arith", "n1": n1, "d1": d1, "n2": n2, "d2": d2, "op": op})
    raise ValueError(f"frac_arith 未知变体：{variant}")


def b_frac_arith3(rng, variant):
    dens = rng.sample([2, 3, 4, 6], 3)
    terms = []
    for d in dens:
        terms.append([rng.randint(1, d - 1), d])
    ops = ["+", "-"] if rng.random() < 0.5 else ["+", "+"]
    res = F(*terms[0])
    for (n, d), op in zip(terms[1:], ops):
        res = res + F(n, d) if op == "+" else res - F(n, d)
    if res <= 0:
        return b_frac_arith3(rng, variant)
    tstr = f"{terms[0][0]}/{terms[0][1]}"
    for (n, d), op in zip(terms[1:], ops):
        tstr += f" {'+' if op == '+' else '−'} {n}/{d}"
    if variant == "word":
        stem = (f"一袋大米，第一天吃去 {terms[0][0]}/{terms[0][1]}，第二天吃去 "
                f"{terms[1][0]}/{terms[1][1]}，第三天吃去 {terms[2][0]}/{terms[2][1]}，"
                f"三天一共吃去这袋大米的（ ）")
    else:
        stem = f"计算：{tstr} =（ ）"
    return q("frac_arith3", stem, fmt_frac(res),
             {"kind": "frac_arith3",
              "terms": [[n, d] for n, d in terms], "ops": ops})


def b_frac_decimal(rng, variant):
    if variant in ("f2d", "f2d2"):
        den = rng.choice([2, 4, 5, 8, 10, 20, 25, 50])
        num = rng.randint(1, den - 1)
        return q("frac_decimal", f"把 {num}/{den} 化成小数是（ ）",
                 fmt_dec(F(num, den)),
                 {"kind": "frac_decimal", "dir": "f2d", "num": num, "den": den})
    if variant in ("d2f", "d2f2"):
        value = rng.choice(["0.2", "0.25", "0.4", "0.5", "0.6", "0.75", "0.8", "0.125", "0.05", "0.45"])
        return q("frac_decimal", f"把 {value} 化成分数是（ ）",
                 fmt_frac(F(value)),
                 {"kind": "frac_decimal", "dir": "d2f", "value": value})
    raise ValueError(f"frac_decimal 未知变体：{variant}")


def b_cycle(rng, variant):
    num, den = rng.choice([(1, 3), (2, 3), (1, 6), (5, 6), (1, 7), (2, 7),
                           (1, 9), (1, 11), (2, 11), (3, 11), (1, 12), (5, 12)])
    return q("cycle", f"把 {num}/{den} 化成循环小数，循环节是（ ）", _repetend(num, den),
             {"kind": "cycle", "num": num, "den": den})


def _repetend(num, den):
    """长除法求循环节（num/den 的小数部分从某一位起的循环数字串）。"""
    rem = num % den
    seen = {}
    digits = []
    while rem != 0 and rem not in seen:
        seen[rem] = len(digits)
        rem *= 10
        digits.append(str(rem // den))
        rem %= den
    if rem == 0:
        return ""  # 不是循环小数（出题不会选到）
    start = seen[rem]
    return "".join(digits[start:])


def _dec_expansion(num, den, ndigits):
    """num/den 的小数部分前 ndigits 位数字串（循环小数直接按长除法展开）。"""
    rem = num % den
    out = []
    for _ in range(ndigits):
        rem *= 10
        out.append(str(rem // den))
        rem %= den
    return "".join(out)


def b_pattern_dec(rng, variant):
    if variant == "eleventh":
        num = rng.randint(3, 9)
        den = 11
        shown = "1 ÷ 11 = 0.0909…，2 ÷ 11 = 0.1818…，"
    else:
        num = rng.randint(3, 8)
        den = 9
        shown = "1 ÷ 9 = 0.1111…，2 ÷ 9 = 0.2222…，"
    digits = _dec_expansion(num, den, 4)
    return q("pattern_dec", f"用计算器算一算：{shown}{num} ÷ {den} =（ ）",
             f"0.{digits}…",
             {"kind": "pattern_dec", "num": num, "den": den})


# ---- 植树问题 / 找次品 ----

def b_trees(rng, variant):
    spacing = rng.choice([4, 5, 8, 10])
    k = rng.randint(5, 20)
    length = spacing * k
    mode = {"both": "both", "both2": "both", "neither": "neither", "neither2": "neither",
            "one": "one", "one2": "one", "closed": "closed", "closed2": "closed",
            "sides": "both", "word_both": "both", "word_neither": "neither",
            "word_one": "one", "word_closed": "closed"}[variant]
    sides = 2 if variant == "sides" else 1
    delta = {"both": 1, "neither": -1, "one": 0, "closed": 0}[mode]
    count = (k + delta) * sides
    mode_word = {"both": "两端都栽", "neither": "两端都不栽",
                 "one": "一端栽一端不栽", "closed": "封闭图形"}[mode]
    if mode == "closed":
        stem = (f"一个圆形花坛的周长是 {length} 米，沿花坛边每隔 {spacing} 米栽一棵树，"
                f"一共栽（ ）棵")
    elif sides == 2:
        stem = (f"在长 {length} 米的小路两旁植树，每隔 {spacing} 米栽一棵，两端都栽，"
                f"一共栽（ ）棵")
    elif variant.startswith("word"):
        stem = (f"在长 {length} 米的小路一边植树，每隔 {spacing} 米栽一棵，{mode_word}，"
                f"一共栽（ ）棵")
    else:
        stem = (f"一条长 {length} 米的小路，每隔 {spacing} 米栽一棵树，{mode_word}，"
                f"一共栽（ ）棵")
    return q("trees", stem, count,
             {"kind": "trees", "length": length, "spacing": spacing,
              "mode": mode, "sides": sides})


def _min_weighings(n):
    k = 0
    p = 1
    while p < n:
        p *= 3
        k += 1
    return k


def b_defective(rng, variant):
    if variant == "n":
        n = rng.randint(4, 9)
    elif variant == "n2":
        n = rng.randint(10, 27)
    else:
        n = rng.randint(28, 81)
    return q("defective",
             f"{n} 个零件里有 1 个次品（轻一些），用天平称，至少称（ ）次能保证找出次品",
             _min_weighings(n), {"kind": "defective", "n": n})


def b_choice_defective(rng, variant):
    n = rng.choice([9, 27, 81])
    k = _min_weighings(n)
    opts, ci = make_options(rng, k, [k - 1, k + 1, k + 2])
    return q("choice_defective",
             f"{n} 个零件里有 1 个次品（轻一些），用天平称，至少称（ ）次能保证找出次品",
             k, {"kind": "choice_defective", "n": n, "options": opts, "correct": ci}, opts)


# ---- 折线统计图（chart / choice_chart） ----

MONTHS = ["一月", "二月", "三月", "四月", "五月", "六月"]


def _chart_data(rng, n=4):
    months = MONTHS[:n]
    values = [rng.randint(5, 30) for _ in months]
    return dict(zip(months, values))


def _data_str(data):
    return "、".join(f"{m} {v} 毫米" for m, v in data.items())


def b_chart(rng, variant):
    data = _chart_data(rng, rng.choice([4, 5]))
    months = list(data.keys())
    if variant == "max":
        m = max(data, key=lambda k: data[k])
        return q("chart", f"某地 {months[0]}～{months[-1]}降水量分别是 {_data_str(data)}，"
                         f"降水量最多的月份是（ ）", m,
                 {"kind": "chart", "data": data, "ask": "max"})
    if variant == "min":
        m = min(data, key=lambda k: data[k])
        return q("chart", f"某地 {months[0]}～{months[-1]}降水量分别是 {_data_str(data)}，"
                         f"降水量最少的月份是（ ）", m,
                 {"kind": "chart", "data": data, "ask": "min"})
    if variant == "diff":
        return q("chart", f"某地 {months[0]}～{months[-1]}降水量分别是 {_data_str(data)}，"
                         f"降水量最多和最少的月份相差（ ）毫米",
                 max(data.values()) - min(data.values()),
                 {"kind": "chart", "data": data, "ask": "diff"})
    if variant == "value":
        m = rng.choice(months)
        return q("chart", f"某地 {months[0]}～{months[-1]}降水量分别是 {_data_str(data)}，"
                         f"{m}的降水量是（ ）毫米", data[m],
                 {"kind": "chart", "data": data, "ask": "value", "month": m})
    raise ValueError(f"chart 未知变体：{variant}")


def b_choice_chart(rng, variant):
    if variant == "which":
        a = rng.randint(5, 30)
        b = rng.randint(5, 30)
        if a == b:
            b = a + rng.randint(1, 5)
        data = {"甲": a, "乙": b}
        correct = "甲" if a > b else "乙"
        opts, ci = make_options(rng, correct, ["甲", "乙", "一样多"])
        return q("choice_chart",
                 f"甲、乙两地 1 月降水量分别是 {a} 毫米和 {b} 毫米，1 月降水量更多的是（ ）",
                 correct, {"kind": "choice_chart", "data": data, "ask": "max",
                           "options": opts, "correct": ci}, opts)
    data = _chart_data(rng, 4)
    months = list(data.keys())
    if variant in ("max", "min"):
        ask = variant
        correct = max(data, key=lambda k: data[k]) if ask == "max" else min(data, key=lambda k: data[k])
        opts, ci = make_options(rng, correct, [m for m in months if m != correct])
        word = "最多" if ask == "max" else "最少"
        return q("choice_chart",
                 f"某地 {months[0]}～{months[-1]}降水量分别是 {_data_str(data)}，"
                 f"降水量{word}的月份是（ ）", correct,
                 {"kind": "choice_chart", "data": data, "ask": ask,
                  "options": opts, "correct": ci}, opts)
    if variant == "rise":
        pairs = [f"{months[i]}到{months[i + 1]}" for i in range(len(months) - 1)]
        diffs = [data[months[i + 1]] - data[months[i]] for i in range(len(months) - 1)]
        best = max(range(len(diffs)), key=lambda i: diffs[i])
        if diffs.count(diffs[best]) > 1:
            return b_choice_chart(rng, variant)
        correct = pairs[best]
        opts, ci = make_options(rng, correct, [p for p in pairs if p != correct])
        return q("choice_chart",
                 f"某地 {months[0]}～{months[-1]}降水量分别是 {_data_str(data)}，"
                 f"降水量上升最快的是（ ）", correct,
                 {"kind": "choice_chart", "data": data, "ask": "rise",
                  "options": opts, "correct": ci}, opts)
    raise ValueError(f"choice_chart 未知变体：{variant}")

# ---- 位置 / 可能性 / 旋转 / 因数倍数 / 观察物体 ----

def b_pos_pair(rng, variant):
    c = rng.randint(1, 6)
    r = rng.randint(1, 6)
    if variant == "pair":
        return q("pos_pair", f"小明坐在第 {c} 列第 {r} 行，用数对表示是（ ）",
                 f"({c}，{r})", {"kind": "pos_pair", "col": c, "row": r})
    if variant == "word":
        return q("pos_pair", f"教室里，小红坐在第 {c} 列第 {r} 行，她的位置用数对表示是（ ）",
                 f"({c}，{r})", {"kind": "pos_pair", "col": c, "row": r})
    if variant == "shift":
        k = rng.randint(1, 3)
        if rng.random() < 0.5 and c + k <= 8:
            return q("pos_pair",
                     f"小红原来坐在（{c}，{r}），向右平移 {k} 格后，位置用数对表示是（ ）",
                     f"({c + k}，{r})",
                     {"kind": "pos_pair", "col": c + k, "row": r, "from_col": c, "from_row": r})
        if r + k <= 6:
            return q("pos_pair",
                     f"小红原来坐在（{c}，{r}），向上平移 {k} 格后，位置用数对表示是（ ）",
                     f"({c}，{r + k})",
                     {"kind": "pos_pair", "col": c, "row": r + k, "from_col": c, "from_row": r})
        return b_pos_pair(rng, variant)
    raise ValueError(f"pos_pair 未知变体：{variant}")


def b_choice_pos(rng, variant):
    c = rng.randint(1, 6)
    r = rng.randint(1, 6)
    correct = f"({c}，{r})"
    if variant == "pos":
        distract = [f"({r}，{c})", f"({c + 1}，{r})", f"({c}，{r + 1})"]
        opts, ci = make_options(rng, correct, distract)
        return q("choice_pos", f"小明坐在第 {c} 列第 {r} 行，用数对表示是（ ）", correct,
                 {"kind": "choice_pos", "col": c, "row": r, "options": opts, "correct": ci}, opts)
    if variant == "pos2":
        distract = [f"({r}，{c})", f"({c - 1}，{r})" if c > 1 else f"({c + 2}，{r})",
                    f"({c}，{r - 1})" if r > 1 else f"({c}，{r + 2})"]
        opts, ci = make_options(rng, correct, distract)
        return q("choice_pos", f"电影院里，小刚的座位是第 {c} 列第 {r} 行，用数对表示是（ ）",
                 correct,
                 {"kind": "choice_pos", "col": c, "row": r, "options": opts, "correct": ci}, opts)
    if variant == "word":
        distract = [f"({r}，{c})", f"({c + 1}，{r + 1})", f"({c}，{r + 2})"]
        opts, ci = make_options(rng, correct, distract)
        return q("choice_pos", f"棋盘上，一枚棋子在第 {c} 列第 {r} 行，它的位置用数对表示是（ ）",
                 correct,
                 {"kind": "choice_pos", "col": c, "row": r, "options": opts, "correct": ci}, opts)
    if variant == "shift":
        k = rng.randint(1, 3)
        if rng.random() < 0.5 and c + k <= 8:
            nc, nr, stem = c + k, r, f"小红原来坐在（{c}，{r}），向右平移 {k} 格后，用数对表示是（ ）"
        elif r + k <= 6:
            nc, nr, stem = c, r + k, f"小红原来坐在（{c}，{r}），向上平移 {k} 格后，用数对表示是（ ）"
        else:
            return b_choice_pos(rng, variant)
        correct = f"({nc}，{nr})"
        distract = [f"({c}，{r})", f"({nc}，{nr + 1})", f"({nc + 1}，{nr})"]
        opts, ci = make_options(rng, correct, distract)
        return q("choice_pos", stem, correct,
                 {"kind": "choice_pos", "col": nc, "row": nr, "options": opts, "correct": ci}, opts)
    raise ValueError(f"choice_pos 未知变体：{variant}")


BALL_COLORS = [("红", "白", "蓝"), ("红", "黄", "绿"), ("白", "黑", "红")]


def b_choice_poss(rng, variant):
    c1, c2, c3 = rng.choice(BALL_COLORS)
    if variant in ("most", "most2"):
        counts = rng.sample(range(1, 10), 3)
        balls = {c1: counts[0], c2: counts[1], c3: counts[2]}
        correct = max(balls, key=lambda k: balls[k])
        word = "最大"
    elif variant in ("least", "least2"):
        counts = rng.sample(range(1, 10), 3)
        balls = {c1: counts[0], c2: counts[1], c3: counts[2]}
        correct = min(balls, key=lambda k: balls[k])
        word = "最小"
    elif variant == "impossible":
        balls = {c1: rng.randint(2, 8), c2: rng.randint(2, 8)}
        correct = c3
        opts, ci = make_options(rng, correct, [c1, c2])
        desc = "、".join(f"{v} 个{k}球" for k, v in balls.items())
        return q("choice_poss", f"盒子里有 {desc}，摸出（ ）球是不可能的。",
                 correct, {"kind": "choice_poss", "balls": balls, "ask": "impossible",
                           "options": opts, "correct": ci}, opts)
    else:
        raise ValueError(f"choice_poss 未知变体：{variant}")
    desc = "、".join(f"{v} 个{k}球" for k, v in balls.items())
    opts, ci = make_options(rng, correct, [c for c in balls if c != correct])
    return q("choice_poss", f"盒子里有 {desc}，摸出（ ）球的可能性{word}。",
             correct, {"kind": "choice_poss", "balls": balls,
                       "ask": "most" if variant.startswith("most") else "least",
                       "options": opts, "correct": ci}, opts)


def b_choice_rotate(rng, variant):
    frm = rng.randint(1, 12)
    angle = rng.choice([30, 60, 90, 120, 180, 270])
    direction = rng.choice(["顺时针", "逆时针"])
    steps = angle // 30
    if direction == "顺时针":
        to = (frm + steps - 1) % 12 + 1
    else:
        to = (frm - steps - 1) % 12 + 1
    if variant in ("angle", "angle2"):
        opts, ci = make_options(rng, f"{angle}°",
                                [f"{a}°" for a in [30, 60, 90, 120, 180, 270] if a != angle][:3])
        return q("choice_rotate",
                 f"钟面上的指针从 {frm} {direction}旋转到 {to}，旋转了（ ）",
                 f"{angle}°",
                 {"kind": "choice_rotate", "from": frm, "to": to, "dir": direction,
                  "ask": "angle", "options": opts, "correct": ci}, opts)
    if variant in ("to", "to2"):
        opts, ci = make_options(rng, to, [h for h in range(1, 13) if h != to][:3])
        return q("choice_rotate",
                 f"钟面上的指针从 {frm} {direction}旋转 {angle}°，指向（ ）", to,
                 {"kind": "choice_rotate", "from": frm, "angle": angle, "dir": direction,
                  "ask": "to", "options": opts, "correct": ci}, opts)
    raise ValueError(f"choice_rotate 未知变体：{variant}")


def b_choice_factor(rng, variant):
    if variant == "factor":
        n = rng.randint(12, 60)
        divs = [d for d in divisors(n) if 1 < d < n]
        correct = rng.choice(divs)
        distract = [x for x in rng.sample(range(2, n + 1), 8) if x not in divs and x != correct][:3]
        stem = f"下面各数中，（ ）是 {n} 的因数。"
        verify = {"kind": "choice_factor", "ask": "factor", "n": n}
    elif variant in ("multiple", "multiple2", "multiple3", "multiple5", "multiple10"):
        n = {"multiple": rng.randint(2, 9), "multiple2": 2, "multiple3": 3,
             "multiple5": 5, "multiple10": 10}[variant]
        k = rng.randint(2, 9)
        correct = n * k
        distract = [x for x in rng.sample(range(2, 91), 12) if x % n != 0][:3]
        if variant == "multiple10":
            stem = "下面各数中，（ ）既是 2 的倍数又是 5 的倍数。"
            verify = {"kind": "choice_factor", "ask": "multiple10", "n": 10}
        else:
            stem = f"下面各数中，（ ）是 {n} 的倍数。"
            verify = {"kind": "choice_factor", "ask": "multiple", "n": n}
    elif variant == "prime":
        primes = [p for p in range(2, 51) if is_prime(p)]
        correct = rng.choice(primes)
        comps = [x for x in range(4, 51) if not is_prime(x)]
        distract = rng.sample(comps, 3)
        stem = "下面各数中，（ ）是质数。"
        verify = {"kind": "choice_factor", "ask": "prime"}
    elif variant == "composite":
        comps = [x for x in range(4, 51) if not is_prime(x)]
        correct = rng.choice(comps)
        primes = [p for p in range(2, 51) if is_prime(p)]
        distract = rng.sample(primes, 3)
        stem = "下面各数中，（ ）是合数。"
        verify = {"kind": "choice_factor", "ask": "composite"}
    elif variant == "common":
        n = rng.randint(12, 36)
        m = rng.randint(12, 36)
        common = [d for d in range(2, min(n, m) + 1) if n % d == 0 and m % d == 0]
        if not common:
            return b_choice_factor(rng, variant)
        correct = rng.choice(common)
        distract = [x for x in rng.sample(range(2, 37), 12)
                    if not (n % x == 0 and m % x == 0)][:3]
        stem = f"下面各数中，（ ）是 {n} 和 {m} 的公因数。"
        verify = {"kind": "choice_factor", "ask": "common", "n": n, "m": m}
    elif variant == "odd":
        correct = rng.choice([x for x in range(3, 50, 2)])
        distract = rng.sample([x for x in range(2, 51, 2)], 3)
        stem = "下面各数中，（ ）是奇数。"
        verify = {"kind": "choice_factor", "ask": "odd"}
    elif variant == "even":
        correct = rng.choice([x for x in range(2, 51, 2)])
        distract = rng.sample([x for x in range(3, 50, 2)], 3)
        stem = "下面各数中，（ ）是偶数。"
        verify = {"kind": "choice_factor", "ask": "even"}
    else:
        raise ValueError(f"choice_factor 未知变体：{variant}")
    opts, ci = make_options(rng, correct, distract)
    verify["options"] = opts
    verify["correct"] = ci
    return q("choice_factor", stem, correct, verify, opts)


def b_prime_bound(rng, variant):
    if variant == "max_prime":
        n = rng.randint(10, 50)
        ans = max(p for p in range(2, n + 1) if is_prime(p))
        return q("prime_bound", f"{n} 以内最大的质数是（ ）", ans,
                 {"kind": "prime_bound", "n": n, "ask": "max_prime"})
    if variant == "max_composite":
        n = rng.randint(10, 50)
        ans = max(c for c in range(4, n + 1) if not is_prime(c))
        return q("prime_bound", f"{n} 以内最大的合数是（ ）", ans,
                 {"kind": "prime_bound", "n": n, "ask": "max_composite"})
    raise ValueError(f"prime_bound 未知变体：{variant}")


def b_factor_list(rng, variant):
    n = rng.choice([12, 16, 18, 20, 24, 28, 30, 36, 40, 42, 48])
    divs = divisors(n)
    ans = "，".join(str(d) for d in divs)
    return q("factor_list", f"写出 {n} 的全部因数：（ ）", ans,
             {"kind": "factor_list", "n": n})


def b_yesno(rng, variant):
    if variant == "multiple":
        m = rng.randint(2, 9)
        n = m * rng.randint(2, 12) if rng.random() < 0.5 else rng.randint(2, 99)
        ans = "是" if n % m == 0 else "否"
        return q("yesno", f"{n} 是 {m} 的倍数吗？（ ）", ans,
                 {"kind": "yesno", "rule": "multiple", "n": n, "m": m})
    if variant == "prime":
        n = rng.randint(2, 50)
        ans = "是" if is_prime(n) else "否"
        return q("yesno", f"{n} 是质数吗？（ ）", ans,
                 {"kind": "yesno", "rule": "prime", "n": n})
    if variant == "odd":
        n = rng.randint(2, 99)
        ans = "是" if n % 2 == 1 else "否"
        return q("yesno", f"{n} 是奇数吗？（ ）", ans,
                 {"kind": "yesno", "rule": "odd", "n": n})
    if variant == "even":
        n = rng.randint(2, 99)
        ans = "是" if n % 2 == 0 else "否"
        return q("yesno", f"{n} 是偶数吗？（ ）", ans,
                 {"kind": "yesno", "rule": "even", "n": n})
    raise ValueError(f"yesno 未知变体：{variant}")


VIEW_LAYOUTS = [
    {"cubes": [[0, 0, 0], [1, 0, 0], [1, 0, 1]],
     "desc": "第一层从左到右 2 个小正方体，第二层 1 个放在右边的上面",
     "front": "1、2", "left": "2"},
    {"cubes": [[0, 0, 0], [0, 0, 1], [1, 0, 0], [2, 0, 0]],
     "desc": "第一层从左到右 3 个小正方体，第二层 1 个放在左边的上面",
     "front": "2、1、1", "left": "2"},
    {"cubes": [[0, 0, 0], [1, 0, 0], [2, 0, 0], [2, 0, 1], [2, 0, 2]],
     "desc": "第一层从左到右 3 个小正方体，第二层和第三层各 1 个，都放在右边的上面",
     "front": "1、1、3", "left": "3"},
    {"cubes": [[0, 0, 0], [0, 1, 0], [1, 0, 0], [1, 1, 0]],
     "desc": "第一层 4 个小正方体摆成 2 行 2 列",
     "front": "1、1", "left": "1、1"},
]
VIEW_POOL = ["1、1", "1、2", "2、1", "1、1、1", "2、1、1", "1、2、1", "1、1、3", "3、1", "2、2", "2", "3", "1"]


def b_choice_view(rng, variant):
    layout = rng.choice(VIEW_LAYOUTS)
    direction = "front" if variant.startswith("front") else "left"
    correct = layout[direction]
    distract = [x for x in rng.sample(VIEW_POOL, 8) if x != correct][:3]
    opts, ci = make_options(rng, correct, distract)
    word = "前面" if direction == "front" else "左面（从前到后）"
    stem = (f"用小正方体摆成下面的形状：{layout['desc']}。从{word}看，"
            f"每列正方形的个数依次是（ ）")
    return q("choice_view", stem, correct,
             {"kind": "choice_view", "cubes": layout["cubes"], "dir": direction,
              "options": opts, "correct": ci}, opts)


def b_cubes_min(rng, variant):
    if variant.startswith("front"):
        heights = rng.choice([[2, 1], [3, 1], [2, 2, 1], [1, 3], [2, 1, 1]])
        desc = "、".join(str(h) for h in heights)
        return q("cubes_min",
                 f"从前面看一个物体，每列正方形的个数从左到右依次是 {desc}，"
                 f"摆这个物体至少需要（ ）个小正方体",
                 sum(heights), {"kind": "cubes_min", "heights": heights, "view": "front"})
    cells = rng.randint(3, 6)
    return q("cubes_min",
             f"从上面看一个物体，看到 {cells} 个正方形，摆这个物体至少需要（ ）个小正方体",
             cells, {"kind": "cubes_min", "cells": cells, "view": "top"})


def b_ceil_div(rng, variant):
    total = rand_dec(rng, 10, 60, 1)
    each = rng.randint(2, 9) if rng.random() < 0.5 else rand_dec(rng, 1, 4, 1)
    quotient = F(total) / F(each)
    if quotient.denominator == 1:
        return b_ceil_div(rng, variant)
    import math
    if variant == "ceil":
        ans = math.ceil(quotient)
        stem = f"{total} 千克油，每 {each} 千克装一桶，至少需要（ ）个桶"
        mode = "ceil"
    elif variant == "floor":
        ans = math.floor(quotient)
        stem = f"{total} 米布，每 {each} 米做一套衣服，最多可以做（ ）套"
        mode = "floor"
    else:
        ans = math.ceil(quotient)
        stem = f"一辆车每次运 {each} 吨货物，运完 {total} 吨货物至少需要运（ ）次"
        mode = "ceil"
    return q("ceil_div", stem, ans,
             {"kind": "ceil_div", "total": total, "each": each, "mode": mode})


# ---- 固定场景选择题（人工审计场景贴合度；验算只核对选项一致性） ----

PLAIN_SCENARIOS = {
    "poss_certain": [
        ("盒子里只有红球，摸出一个球，（ ）是白球", "不可能", ["一定", "可能", "不可能"]),
        ("盒子里只有白球，摸出一个球，（ ）是白球", "一定", ["一定", "可能", "不可能"]),
        ("盒子里有红球和白球，摸出一个球，（ ）是红球", "可能", ["一定", "可能", "不可能"]),
        ("一个袋子里全是黑球，摸出一个球，（ ）是黑球", "一定", ["一定", "可能", "不可能"]),
    ],
    "poss_compare": [
        ("盒子里红球 8 个、白球 2 个，摸出红球的可能性比白球（ ）", "大", ["大", "小", "相等"]),
        ("盒子里红球 3 个、白球 3 个，摸出红球和白球的可能性（ ）", "相等", ["大", "小", "相等"]),
        ("盒子里黄球 1 个、绿球 7 个，摸出黄球的可能性比绿球（ ）", "小", ["大", "小", "相等"]),
    ],
    "surface_unit": [
        ("一台电冰箱的体积大约是 200（ ）", "立方分米", ["立方米", "立方分米", "立方厘米"]),
        ("一间教室的体积大约是 180（ ）", "立方米", ["立方米", "立方分米", "立方厘米"]),
        ("一块橡皮的体积大约是 8（ ）", "立方厘米", ["立方米", "立方分米", "立方厘米"]),
        ("一个粉笔盒的体积大约是 1（ ）", "立方分米", ["立方米", "立方分米", "立方厘米"]),
    ],
    "view_top": [
        ("用 3 个小正方体摆成 L 形，从上面看，看到的图形是（ ）",
         "3 个正方形排成 L 形",
         ["3 个正方形排成 L 形", "3 个正方形排成一行", "2 个正方形排成一行", "4 个正方形排成一行"]),
        ("用 4 个小正方体摆成 2 行 2 列，从上面看，看到的图形是（ ）",
         "4 个正方形排成 2 行 2 列",
         ["4 个正方形排成 2 行 2 列", "3 个正方形排成一行", "2 个正方形排成一行", "4 个正方形排成一行"]),
        ("用 3 个小正方体排成一行，从上面看，看到的图形是（ ）",
         "3 个正方形排成一行",
         ["3 个正方形排成一行", "3 个正方形排成 L 形", "2 个正方形排成一行", "1 个正方形"]),
    ],
    "graphic_move": [
        ("把一个图形向右平移 3 格，再向下平移 2 格，图形的大小（ ）",
         "不变", ["不变", "变大", "变小"]),
        ("把图形顺时针旋转 90°，图形的形状（ ）",
         "不变", ["不变", "变大", "变小"]),
        ("把图形向左平移 5 格，图形的位置（ ）",
         "改变", ["不变", "改变", "无法确定"]),
    ],
    "formula": [
        ("长方形的周长公式是（ ）", "C = 2(a+b)", ["C = 2(a+b)", "C = ab", "S = ab"]),
        ("长方形的面积公式是（ ）", "S = ab", ["S = ab", "S = 2(a+b)", "C = ab"]),
        ("加法交换律可以表示为（ ）", "a+b = b+a", ["a+b = b+a", "a-b = b-a", "ab = ba"]),
    ],
    "eq_prop": [
        ("等式两边同时加上同一个数，等式（ ）", "仍然成立", ["仍然成立", "不再成立", "无法确定"]),
        ("等式两边同时乘同一个数（0 除外），等式（ ）", "仍然成立", ["仍然成立", "不再成立", "无法确定"]),
        ("等式两边同时减去同一个数，等式（ ）", "仍然成立", ["仍然成立", "不再成立", "无法确定"]),
    ],
    "rotate_draw": [
        ("图形绕点 O 顺时针旋转 90° 后，对应点到点 O 的距离（ ）",
         "不变", ["不变", "变大", "变小"]),
        ("旋转后的图形与原图形相比，大小（ ）",
         "不变", ["不变", "变大", "变小"]),
        ("把正方形绕中心旋转 90°，正方形（ ）",
         "与原来完全重合", ["与原来完全重合", "变大", "变小"]),
    ],
    "defective_split": [
        ("找 27 个零件中的次品，把 27 个零件分成（ ）份称，次数最少",
         "3 份", ["3 份", "2 份", "9 份"]),
        ("找 9 个零件中的次品，第一次把 9 个零件分成（ ）",
         "3 份，每份 3 个", ["3 份，每份 3 个", "2 份，每份 4 个和 5 个", "9 份，每份 1 个"]),
        ("找 81 个零件中的次品，第一次分成 3 份，每份（ ）个",
         "27", ["27", "9", "3"]),
    ],
    "mult3": [
        ("一个数是 3 的倍数，它各位上数字的和（ ）3 的倍数",
         "一定是", ["一定是", "一定不是", "可能是"]),
        ("一个数各位上数字的和是 3 的倍数，这个数（ ）3 的倍数",
         "一定是", ["一定是", "一定不是", "可能是"]),
        ("判断 123 是不是 3 的倍数，要看 1+2+3=6，6 是 3 的倍数，所以判断一个数是不是 3 的倍数，要看（ ）",
         "各位上数字的和是不是 3 的倍数",
         ["各位上数字的和是不是 3 的倍数", "个位上的数字是不是 3", "这个数是不是偶数"]),
    ],
}


def b_choice_plain(rng, key):
    stem, correct, all_opts = rng.choice(PLAIN_SCENARIOS[key])
    opts, ci = make_options(rng, correct, [o for o in all_opts if o != correct])
    return q("choice", stem, correct,
             {"kind": "choice", "options": opts, "correct": ci}, opts)

# ---------------------------------------------------------------------------
# 每点 4 道题的规格：(出题函数, 变体)
# ---------------------------------------------------------------------------

SPECS_SHANG = {
    "own_g5_001": [(b_dec_arith, "mul"), (b_dec_arith, "word_mul"), (b_dec_arith, "mul_b"), (b_dec_arith, "word_mul2")],
    "own_g5_002": [(b_dec_arith, "mul2"), (b_dec_arith, "mul2_b"), (b_dec_arith, "word_mul"), (b_dec_compare, "bare")],
    "own_g5_003": [(b_dec_round, "prod"), (b_dec_round, "prod2"), (b_dec_arith, "mul2"), (b_dec_round, "word")],
    "own_g5_004": [(b_dec_arith, "law"), (b_dec_arith, "law_dist"), (b_dec_arith, "word_mul"), (b_dec_compare, "bare")],
    "own_g5_005": [(b_dec_arith, "word_mul"), (b_dec_arith, "word_mix"), (b_dec_arith, "word_mul2"), (b_dec_round, "word")],
    "own_g5_006": [(b_pos_pair, "pair"), (b_choice_pos, "pos"), (b_pos_pair, "word"), (b_choice_pos, "pos2")],
    "own_g5_007": [(b_choice_pos, "pos"), (b_pos_pair, "pair"), (b_pos_pair, "word"), (b_choice_pos, "word")],
    "own_g5_008": [(b_pos_pair, "shift"), (b_choice_pos, "shift"), (b_pos_pair, "pair"), (b_choice_pos, "pos")],
    "own_g5_009": [(b_choice_plain, "poss_certain"), (b_choice_plain, "poss_certain"), (b_choice_poss, "impossible"), (b_choice_plain, "poss_certain")],
    "own_g5_010": [(b_choice_poss, "most"), (b_choice_poss, "least"), (b_choice_poss, "most2"), (b_choice_poss, "least2")],
    "own_g5_011": [(b_choice_poss, "most"), (b_choice_poss, "least"), (b_choice_plain, "poss_compare"), (b_choice_poss, "most")],
    "own_g5_012": [(b_dec_arith, "div_int"), (b_dec_arith, "div_int2"), (b_dec_arith, "word_div"), (b_dec_compare, "bare")],
    "own_g5_013": [(b_dec_arith, "div_dec"), (b_dec_arith, "div_dec2"), (b_dec_arith, "word_div"), (b_dec_arith, "div_int")],
    "own_g5_014": [(b_dec_round, "quot"), (b_dec_round, "quot2"), (b_dec_arith, "div_dec"), (b_dec_round, "word")],
    "own_g5_015": [(b_cycle, "cycle"), (b_cycle, "cycle"), (b_pattern_dec, "eleventh"), (b_dec_round, "quot")],
    "own_g5_016": [(b_pattern_dec, "eleventh"), (b_pattern_dec, "ninths"), (b_cycle, "cycle"), (b_dec_arith, "pattern")],
    "own_g5_017": [(b_ceil_div, "ceil"), (b_ceil_div, "floor"), (b_dec_arith, "word_div"), (b_ceil_div, "word")],
    "own_g5_018": [(b_letter, "expr1"), (b_letter, "expr2"), (b_letter, "div"), (b_letter, "expr1")],
    "own_g5_019": [(b_letter, "formula"), (b_letter, "expr1"), (b_choice_plain, "formula"), (b_letter, "formula2")],
    "own_g5_020": [(b_equation_prop, "add"), (b_equation_prop, "mul"), (b_equation_prop, "sub"), (b_choice_plain, "eq_prop")],
    "own_g5_021": [(b_equation, "x+a"), (b_equation, "ax"), (b_equation, "ax+b"), (b_equation, "word")],
    "own_g5_022": [(b_equation_set, "set"), (b_equation, "word"), (b_equation_set, "set2"), (b_equation, "ax+b")],
    "own_g5_023": [(b_area, "para"), (b_area, "word_para"), (b_area, "para2"), (b_area, "para_dec")],
    "own_g5_024": [(b_area, "tri"), (b_area, "word_tri"), (b_area, "tri2"), (b_area, "tri_dec")],
    "own_g5_025": [(b_area, "trap"), (b_area, "word_trap"), (b_area, "trap2"), (b_area, "trap_dec")],
    "own_g5_026": [(b_area, "combo"), (b_area, "combo2"), (b_area, "word_combo"), (b_area, "combo3")],
    "own_g5_027": [(b_unit_convert, "area"), (b_unit_convert, "area2"), (b_unit_convert, "area3"), (b_unit_convert, "ha")],
    "own_g5_028": [(b_trees, "both"), (b_trees, "both2"), (b_trees, "sides"), (b_trees, "word_both")],
    "own_g5_029": [(b_trees, "neither"), (b_trees, "neither2"), (b_trees, "sides"), (b_trees, "word_neither")],
    "own_g5_030": [(b_trees, "one"), (b_trees, "one2"), (b_trees, "sides"), (b_trees, "word_one")],
    "own_g5_031": [(b_trees, "closed"), (b_trees, "closed2"), (b_trees, "sides"), (b_trees, "word_closed")],
}

SPECS_XIA = {
    "own_g5_032": [(b_choice_view, "front"), (b_choice_view, "left"), (b_choice_plain, "view_top"), (b_choice_view, "front2")],
    "own_g5_033": [(b_cubes_min, "front"), (b_cubes_min, "top"), (b_choice_view, "front"), (b_cubes_min, "front2")],
    "own_g5_034": [(b_choice_plain, "view_top"), (b_cubes_min, "front"), (b_choice_view, "left"), (b_choice_view, "front")],
    "own_g5_035": [(b_choice_factor, "factor"), (b_choice_factor, "multiple"), (b_factor_list, "factors"), (b_yesno, "multiple")],
    "own_g5_036": [(b_choice_factor, "multiple2"), (b_choice_factor, "multiple5"), (b_yesno, "multiple"), (b_choice_factor, "multiple10")],
    "own_g5_037": [(b_choice_factor, "multiple3"), (b_choice_plain, "mult3"), (b_yesno, "multiple"), (b_choice_factor, "multiple")],
    "own_g5_038": [(b_choice_factor, "prime"), (b_choice_factor, "composite"), (b_yesno, "prime"), (b_prime_bound, "max_prime")],
    "own_g5_039": [(b_yesno, "odd"), (b_yesno, "even"), (b_choice_factor, "odd"), (b_choice_factor, "even")],
    "own_g5_040": [(b_cube_count, "faces:cuboid"), (b_cube_count, "edges:cuboid"), (b_cube_count, "vertices:cuboid"), (b_prism_edges, "cuboid")],
    "own_g5_041": [(b_cube_count, "faces:cube"), (b_cube_count, "edges:cube"), (b_prism_edges, "cube"), (b_cube_count, "vertices:cube")],
    "own_g5_042": [(b_volume, "cuboid_surf"), (b_volume, "cube_surf"), (b_volume, "surf_word"), (b_volume, "cuboid_surf2")],
    "own_g5_043": [(b_unit_convert, "volume"), (b_unit_convert, "volume2"), (b_choice_plain, "surface_unit"), (b_unit_convert, "capacity")],
    "own_g5_044": [(b_volume, "cuboid_vol"), (b_volume, "cube_vol"), (b_volume, "vol_word"), (b_volume, "cuboid_vol2")],
    "own_g5_045": [(b_volume, "capacity"), (b_volume, "capacity2"), (b_unit_convert, "capacity"), (b_volume, "capacity_word")],
    "own_g5_046": [(b_fraction, "value"), (b_fraction, "read"), (b_fraction, "write"), (b_fraction, "word")],
    "own_g5_047": [(b_frac_div, "div"), (b_frac_div, "div2"), (b_frac_div, "word"), (b_fraction, "value")],
    "own_g5_048": [(b_choice_frac_type, "proper"), (b_choice_frac_type, "improper"), (b_frac_div, "div"), (b_frac_div, "div2")],
    "own_g5_049": [(b_frac_equal, "mul"), (b_frac_equal, "missing"), (b_frac_equal, "mul2"), (b_frac_equal, "missing2")],
    "own_g5_050": [(b_frac_reduce, "reduce"), (b_frac_reduce, "reduce2"), (b_frac_reduce, "reduce3"), (b_frac_reduce, "reduce")],
    "own_g5_051": [(b_frac_common, "common"), (b_frac_common, "common2"), (b_frac_common, "common3"), (b_frac_common, "common")],
    "own_g5_052": [(b_frac_decimal, "f2d"), (b_frac_decimal, "d2f"), (b_frac_decimal, "f2d2"), (b_frac_decimal, "d2f2")],
    "own_g5_053": [(b_choice_rotate, "angle"), (b_choice_rotate, "to"), (b_choice_rotate, "angle2"), (b_choice_rotate, "to2")],
    "own_g5_054": [(b_choice_plain, "rotate_draw"), (b_choice_rotate, "angle"), (b_choice_rotate, "to"), (b_choice_plain, "rotate_draw")],
    "own_g5_055": [(b_choice_plain, "graphic_move"), (b_choice_rotate, "angle"), (b_choice_rotate, "to"), (b_choice_plain, "graphic_move")],
    "own_g5_056": [(b_frac_arith, "same_add"), (b_frac_arith, "same_sub"), (b_frac_arith, "same_add2"), (b_frac_arith, "word")],
    "own_g5_057": [(b_frac_arith, "diff_add"), (b_frac_arith, "diff_sub"), (b_frac_arith, "diff_add2"), (b_frac_arith, "word2")],
    "own_g5_058": [(b_frac_arith3, "mix"), (b_frac_arith3, "mix2"), (b_frac_arith, "diff_add"), (b_frac_arith3, "word")],
    "own_g5_059": [(b_frac_arith, "word"), (b_frac_arith3, "word"), (b_frac_arith, "diff_sub"), (b_frac_arith, "word2")],
    "own_g5_060": [(b_chart, "max"), (b_chart, "min"), (b_chart, "diff"), (b_choice_chart, "max")],
    "own_g5_061": [(b_choice_chart, "which"), (b_chart, "value"), (b_choice_chart, "rise"), (b_chart, "diff")],
    "own_g5_062": [(b_choice_chart, "rise"), (b_chart, "diff"), (b_choice_chart, "max"), (b_chart, "value")],
    "own_g5_063": [(b_defective, "n"), (b_defective, "n2"), (b_choice_plain, "defective_split"), (b_defective, "n3")],
    "own_g5_064": [(b_defective, "n"), (b_choice_defective, "choice"), (b_defective, "n2"), (b_choice_defective, "choice2")],
}

SPECS = {**SPECS_SHANG, **SPECS_XIA}


def build_volume(volume):
    points = POINTS_SHANG if volume == "上" else POINTS_XIA
    questions = []
    qnum = 0
    for point in points:
        pid = point["id"]
        specs = SPECS[pid]
        assert len(specs) == 4, f"{pid} 的规格不是 4 道：{len(specs)}"
        seen_stems = set()
        for spec_index, (builder, variant) in enumerate(specs):
            attempt = 0
            while True:
                rng = rng_for(pid, spec_index, attempt)
                try:
                    built = builder(rng, variant)
                except (ValueError, ZeroDivisionError) as e:
                    attempt += 1
                    if attempt > 50:
                        raise RuntimeError(f"{pid} 第 {spec_index + 1} 道出题失败：{e}")
                    continue
                if built["stem"] not in seen_stems:
                    break
                attempt += 1
                if attempt > 50:
                    raise RuntimeError(f"{pid} 第 {spec_index + 1} 道题干去重失败")
            seen_stems.add(built["stem"])
            qnum += 1
            item = {"id": f"own_g5_q{qnum:03d}", "point_id": pid,
                    "kind": built["kind"], "stem": built["stem"],
                    "answer": built["answer"], "verify": built["verify"]}
            if "options" in built:
                item["options"] = built["options"]
            questions.append(item)
    return points, questions


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--volume", default="all", choices=["shang", "all"],
                    help="shang=只生成上册，all=生成上下册")
    args = ap.parse_args()

    if args.volume == "shang":
        points, questions = build_volume("上")
        # 上册题号从 q001 起；下册后续生成时题号接着排（重跑 all 会统一重排）
        json.dump(points, open(OWN_DIR / "own-grade5-points.json", "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        json.dump(questions, open(OWN_DIR / "own-grade5-questions.json", "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        print(f"上册：{len(points)} 个知识点，{len(questions)} 道题")
        return 0

    points_shang, questions_shang = build_volume("上")
    points_xia, questions_xia = build_volume("下")
    # 下册题号接着上册排
    for item in questions_xia:
        n = int(item["id"].split("_q")[1])
        item["id"] = f"own_g5_q{n + len(questions_shang):03d}"
    points = points_shang + points_xia
    questions = questions_shang + questions_xia
    json.dump(points, open(OWN_DIR / "own-grade5-points.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    json.dump(questions, open(OWN_DIR / "own-grade5-questions.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    n_edges = sum(len(p["prerequisites"]) for p in points)
    print(f"知识点：{len(points)} 个（上 {len(points_shang)} / 下 {len(points_xia)}）")
    print(f"先修边：{n_edges} 条")
    print(f"题目：{len(questions)} 道")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
