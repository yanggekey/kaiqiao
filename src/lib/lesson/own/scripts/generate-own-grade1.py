#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
开窍自有题库（1 年级）生成器。

依据：人教版小学数学 1 年级上下册公开课标单元目录（2012 版，与开窍现行课堂
目录一致）＋原创/程序生成。全部文字、题干、答案均为本脚本原创编写或由本脚本
按规则程序生成；不含任何第三方题库、知识图谱数据。

用法：
    python3 generate-own-grade1.py --volume shang   # 只生成上册（先行批）
    python3 generate-own-grade1.py --volume all     # 生成上下册（完整批）
输出：../own-grade1-points.json、../own-grade1-questions.json（相对本脚本所在目录的父目录）
生成是确定性的：同一版本脚本＋同一参数，输出完全相同（随机数种子由知识点编号派生）。
验算：生成后必须用 verify-own-grade1.py 独立验算，100% 通过才算完成。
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
    """spec 可以是具体值，也可以是 (lo, hi) 区间元组。"""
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


# ---------------------------------------------------------------------------
# 词库（原创编写的场景、物品与模板）
# ---------------------------------------------------------------------------

FRUITS = ["苹果", "梨", "桃子", "香蕉", "橘子"]
ANIMALS = ["小猫", "小狗", "小兔", "小鸟", "小鸭"]
TOYS = ["皮球", "积木", "娃娃", "小汽车", "风筝"]
FLOWERS = ["红花", "黄花", "粉花", "白花"]

# 立体图形：形状 -> 常见实物（原创描述）
OBJECTS_3D = {
    "长方体": ["牙膏盒", "数学书", "鞋盒"],
    "正方体": ["魔方", "骰子", "正方体积木"],
    "圆柱": ["水杯", "易拉罐", "蜡烛"],
    "球": ["皮球", "乒乓球", "足球"],
}
# 平面图形：形状 -> 常见实物（原创描述）
OBJECTS_2D = {
    "长方形": ["课桌桌面", "黑板", "书本封面"],
    "正方形": ["手帕", "方桌桌面", "地砖"],
    "平行四边形": ["伸缩门", "停车场标志牌"],
    "三角形": ["红领巾", "三角尺"],
    "圆": ["硬币", "车轮", "钟面"],
}

# 位置场景：题干模板 -> 正确答案（场景本身决定答案，规则见 verify.rule）
POSITION_SCENES = {
    "up_down": [
        ("小鸟在树枝的（ ）面。", "上"),
        ("小狗蹲在桌子的（ ）面。", "下"),
        ("苹果挂在树枝的（ ）面。", "上"),
        ("鞋子放在床的（ ）面。", "下"),
        ("太阳在白云的（ ）面。", "上"),
        ("小鱼游在水面的（ ）面。", "下"),
        ("风筝飞在屋顶的（ ）面。", "上"),
        ("小猫躲在椅子的（ ）面。", "下"),
    ],
    "front_back": [
        ("小明排在小红的前面，小红在小明的（ ）面。", "后"),
        ("小汽车开在公共汽车的前面，公共汽车在小汽车的（ ）面。", "后"),
        ("小狗跑在小猫的前面，小猫在小狗的（ ）面。", "后"),
        ("小鸟飞在小飞机的前面，小飞机在小鸟的（ ）面。", "后"),
        ("小红走在小刚的前面，小刚在小红的（ ）面。", "后"),
        ("小兔跳在小猴的前面，小猴在小兔的（ ）面。", "后"),
    ],
    "left_right": [
        ("小明的左手拿着铅笔，铅笔在小明的（ ）边。", "左"),
        ("小红的右手拿着橡皮，橡皮在小红的（ ）边。", "右"),
        ("小刚的左手举着红旗，红旗在小刚的（ ）边。", "左"),
        ("小丽的右手拿着水杯，水杯在小丽的（ ）边。", "右"),
        ("从前往后看，小猫在小狗的左面，小狗在小猫的（ ）面。", "右"),
        ("从前往后看，小鸟在小鸭的右面，小鸭在小鸟的（ ）面。", "左"),
    ],
}

# 应用题模板：(模板, 运算符)；模板用 {a} {b} 填充
WORD_TEMPLATES_ADD = [
    "小明有 {a} 个苹果，又买了 {b} 个，一共有几个苹果？",
    "树上有 {a} 只小鸟，又飞来 {b} 只，一共有几只小鸟？",
    "小红做了 {a} 朵红花，又做了 {b} 朵黄花，一共做了几朵花？",
    "盒子里有 {a} 支铅笔，妈妈又放进 {b} 支，现在一共有几支铅笔？",
    "小刚上午看了 {a} 页书，下午看了 {b} 页，一共看了几页书？",
    "花坛里有 {a} 朵红花和 {b} 朵黄花，一共有几朵花？",
]
WORD_TEMPLATES_SUB = [
    "小明有 {a} 个苹果，吃了 {b} 个，还剩几个苹果？",
    "树上有 {a} 只小鸟，飞走了 {b} 只，还剩几只小鸟？",
    "小红有 {a} 朵花，送给同学 {b} 朵，还剩几朵花？",
    "盒子里有 {a} 支铅笔，拿走 {b} 支，还剩几支铅笔？",
    "小刚有 {a} 张贴画，贴在墙上 {b} 张，还剩几张贴画？",
    "停车场有 {a} 辆车，开走 {b} 辆，还剩几辆车？",
]
WORD_TEMPLATES_ADD_BIG = [
    "小明有 {a} 元，妈妈又给他 {b} 元，小明现在一共有几元？",
    "一班做了 {a} 个灯笼，二班做了 {b} 个，两个班一共做了几个灯笼？",
    "果园里上午摘了 {a} 箱苹果，下午摘了 {b} 箱，今天一共摘了几箱苹果？",
    "书架上原来有 {a} 本书，又放上 {b} 本，现在一共有几本书？",
]
WORD_TEMPLATES_SUB_BIG = [
    "小明有 {a} 元，买文具花了 {b} 元，还剩几元？",
    "一共有 {a} 个气球，飞走了 {b} 个，还剩几个气球？",
    "一筐鸡蛋有 {a} 个，卖了 {b} 个，还剩几个鸡蛋？",
    "小红有 {a} 张彩纸，用了 {b} 张，还剩几张彩纸？",
]


def pick_word(rng: random.Random, templates, a, b, op):
    """从应用题模板库中取一条，填入 a、b，返回题干。"""
    tpl = rng.choice(templates)
    return tpl.format(a=a, b=b)

# ---------------------------------------------------------------------------
# 知识点目录（原创编写）
# 字段：id / name / grade / volume / unit / description / prerequisites
# 编号按学习顺序排列；先修边只指向编号更小的知识点（保证无环）。
# ---------------------------------------------------------------------------

POINTS_SHANG = [
    # ---- 准备课 ----
    {"id": "own_g1_001", "name": "数一数", "grade": 1, "volume": "上", "unit": "准备课",
     "description": "按顺序点数 1 到 10 个物体，说出总数，做到手口一致、不多数、不漏数。",
     "prerequisites": []},
    {"id": "own_g1_002", "name": "比多少", "grade": 1, "volume": "上", "unit": "准备课",
     "description": "用一一对应的方法比较两组物体的多少，认识同样多、多、少。",
     "prerequisites": ["own_g1_001"]},
    # ---- 位置 ----
    {"id": "own_g1_003", "name": "上、下", "grade": 1, "volume": "上", "unit": "位置",
     "description": "认识上和下，能用上、下描述物体的相对位置。",
     "prerequisites": ["own_g1_001"]},
    {"id": "own_g1_004", "name": "前、后", "grade": 1, "volume": "上", "unit": "位置",
     "description": "认识前和后，能用前、后描述物体的相对位置。",
     "prerequisites": ["own_g1_003"]},
    {"id": "own_g1_005", "name": "左、右", "grade": 1, "volume": "上", "unit": "位置",
     "description": "认识左和右，能用左、右描述物体的相对位置，分清自己的左手和右手。",
     "prerequisites": ["own_g1_003"]},
    # ---- 1～5 的认识和加减法 ----
    {"id": "own_g1_006", "name": "认识 1～5", "grade": 1, "volume": "上", "unit": "1～5 的认识和加减法",
     "description": "认识 1 到 5，会数、会读、会写 1～5，知道每个数的含义和顺序。",
     "prerequisites": ["own_g1_001"]},
    {"id": "own_g1_007", "name": "比大小", "grade": 1, "volume": "上", "unit": "1～5 的认识和加减法",
     "description": "比较 1～5 各数的大小，会用＞、＜、＝表示两个数的大小关系。",
     "prerequisites": ["own_g1_006"]},
    {"id": "own_g1_008", "name": "第几", "grade": 1, "volume": "上", "unit": "1～5 的认识和加减法",
     "description": "认识序数第几，能从左往右或从右往左数出排在第几个的物体。",
     "prerequisites": ["own_g1_006"]},
    {"id": "own_g1_009", "name": "1～5 的分成", "grade": 1, "volume": "上", "unit": "1～5 的认识和加减法",
     "description": "知道 2～5 各数可以分成两个较小的数，两个较小的数也可以合成一个较大的数。",
     "prerequisites": ["own_g1_006"]},
    {"id": "own_g1_010", "name": "1～5 的加法", "grade": 1, "volume": "上", "unit": "1～5 的认识和加减法",
     "description": "理解加法的含义是把两部分合起来，会算 1～5 的加法，和不超过 10。",
     "prerequisites": ["own_g1_009"]},
    {"id": "own_g1_011", "name": "1～5 的减法", "grade": 1, "volume": "上", "unit": "1～5 的认识和加减法",
     "description": "理解减法的含义是从总数里去掉一部分，会算 1～5 的减法，被减数不超过 10。",
     "prerequisites": ["own_g1_009"]},
    {"id": "own_g1_012", "name": "认识 0", "grade": 1, "volume": "上", "unit": "1～5 的认识和加减法",
     "description": "认识 0，知道 0 表示一个也没有，也表示起点；会算带 0 的加减法。",
     "prerequisites": ["own_g1_006"]},
    # ---- 认识图形（一） ----
    {"id": "own_g1_013", "name": "认识长方体", "grade": 1, "volume": "上", "unit": "认识图形（一）",
     "description": "认识长方体，知道它有平平的长方形面，能从实物中辨认长方体。",
     "prerequisites": ["own_g1_001"]},
    {"id": "own_g1_014", "name": "认识正方体", "grade": 1, "volume": "上", "unit": "认识图形（一）",
     "description": "认识正方体，知道它的每个面都是同样大的正方形，能从实物中辨认正方体。",
     "prerequisites": ["own_g1_013"]},
    {"id": "own_g1_015", "name": "认识圆柱", "grade": 1, "volume": "上", "unit": "认识图形（一）",
     "description": "认识圆柱，知道它上下两个面是圆，侧面可以滚动，能从实物中辨认圆柱。",
     "prerequisites": ["own_g1_014"]},
    {"id": "own_g1_016", "name": "认识球", "grade": 1, "volume": "上", "unit": "认识图形（一）",
     "description": "认识球，知道球圆圆的、可以向任意方向滚动，能从实物中辨认球。",
     "prerequisites": ["own_g1_015"]},
    {"id": "own_g1_017", "name": "立体图形的分类", "grade": 1, "volume": "上", "unit": "认识图形（一）",
     "description": "按形状把长方体、正方体、圆柱和球分一类，数出每类各有几个。",
     "prerequisites": ["own_g1_013", "own_g1_014", "own_g1_015", "own_g1_016"]},
    # ---- 6～10 的认识和加减法 ----
    {"id": "own_g1_018", "name": "认识 6 和 7", "grade": 1, "volume": "上", "unit": "6～10 的认识和加减法",
     "description": "认识 6 和 7，会数、会读、会写，知道 6 和 7 的分成。",
     "prerequisites": ["own_g1_006", "own_g1_012"]},
    {"id": "own_g1_019", "name": "认识 8 和 9", "grade": 1, "volume": "上", "unit": "6～10 的认识和加减法",
     "description": "认识 8 和 9，会数、会读、会写，知道 8 和 9 的分成。",
     "prerequisites": ["own_g1_018"]},
    {"id": "own_g1_020", "name": "认识 10", "grade": 1, "volume": "上", "unit": "6～10 的认识和加减法",
     "description": "认识 10，知道 10 是由 1 个十组成的，会数、会读、会写 10。",
     "prerequisites": ["own_g1_019"]},
    {"id": "own_g1_021", "name": "6～10 的加法", "grade": 1, "volume": "上", "unit": "6～10 的认识和加减法",
     "description": "会算 6～10 的加法，和不超过 10，能用加法解决简单的实际问题。",
     "prerequisites": ["own_g1_020", "own_g1_010"]},
    {"id": "own_g1_022", "name": "6～10 的减法", "grade": 1, "volume": "上", "unit": "6～10 的认识和加减法",
     "description": "会算 6～10 的减法，被减数不超过 10，能用减法解决简单的实际问题。",
     "prerequisites": ["own_g1_021", "own_g1_011"]},
    {"id": "own_g1_023", "name": "连加、连减", "grade": 1, "volume": "上", "unit": "6～10 的认识和加减法",
     "description": "会算三个数连加、连减，按从左往右的顺序一步一步算。",
     "prerequisites": ["own_g1_021", "own_g1_022"]},
    {"id": "own_g1_024", "name": "加减混合", "grade": 1, "volume": "上", "unit": "6～10 的认识和加减法",
     "description": "会算加减混合算式，按从左往右的顺序算，知道先算的部分可以用横线标出来。",
     "prerequisites": ["own_g1_023"]},
    # ---- 11～20 各数的认识 ----
    {"id": "own_g1_025", "name": "11～20 的数数", "grade": 1, "volume": "上", "unit": "11～20 各数的认识",
     "description": "会数 11 到 20，知道 10 个一是 1 个十，1 个十和几个一合起来是十几。",
     "prerequisites": ["own_g1_020"]},
    {"id": "own_g1_026", "name": "11～20 的读数与写数", "grade": 1, "volume": "上", "unit": "11～20 各数的认识",
     "description": "会读、会写 11～20 各数，知道十位和个位，十位上是 1 表示 1 个十。",
     "prerequisites": ["own_g1_025"]},
    {"id": "own_g1_027", "name": "10 加几与十几加减", "grade": 1, "volume": "上", "unit": "11～20 各数的认识",
     "description": "会算 10 加几得十几，十几加几（不进位）和十几减几（不退位）。",
     "prerequisites": ["own_g1_026", "own_g1_021"]},
    {"id": "own_g1_028", "name": "11～20 的大小比较与顺序", "grade": 1, "volume": "上", "unit": "11～20 各数的认识",
     "description": "会按顺序数 11～20，会比较十几的大小，会用＞、＜、＝表示。",
     "prerequisites": ["own_g1_026"]},
    # ---- 认识钟表 ----
    {"id": "own_g1_029", "name": "认识钟面", "grade": 1, "volume": "上", "unit": "认识钟表",
     "description": "认识钟面：钟面上有 12 个数，有又短又粗的时针和又细又长的分针。",
     "prerequisites": ["own_g1_001"]},
    {"id": "own_g1_030", "name": "认识整时", "grade": 1, "volume": "上", "unit": "认识钟表",
     "description": "认识整时：分针指着 12，时针指着几就是几时。",
     "prerequisites": ["own_g1_029"]},
    {"id": "own_g1_031", "name": "认识半时", "grade": 1, "volume": "上", "unit": "认识钟表",
     "description": "认识半时：分针指着 6，时针走过几就是几时半。",
     "prerequisites": ["own_g1_030"]},
    # ---- 20 以内的进位加法 ----
    {"id": "own_g1_032", "name": "9 加几", "grade": 1, "volume": "上", "unit": "20 以内的进位加法",
     "description": "用凑十法算 9 加几：把另一个加数分成 1 和几，9 加 1 得 10，再加剩下的几。",
     "prerequisites": ["own_g1_027", "own_g1_023"]},
    {"id": "own_g1_033", "name": "8、7、6 加几", "grade": 1, "volume": "上", "unit": "20 以内的进位加法",
     "description": "用凑十法算 8、7、6 加几，把加数凑成 10 再加剩下的数。",
     "prerequisites": ["own_g1_032"]},
    {"id": "own_g1_034", "name": "5、4、3、2 加几", "grade": 1, "volume": "上", "unit": "20 以内的进位加法",
     "description": "用凑十法算 5、4、3、2 加几，也可以用交换加数位置的方法算得更快。",
     "prerequisites": ["own_g1_033"]},
    {"id": "own_g1_035", "name": "20 以内进位加法的应用", "grade": 1, "volume": "上", "unit": "20 以内的进位加法",
     "description": "用 20 以内的进位加法解决求一共是多少的实际问题。",
     "prerequisites": ["own_g1_034"]},
]

POINTS_XIA = [
    # ---- 认识图形（二） ----
    {"id": "own_g1_036", "name": "认识长方形", "grade": 1, "volume": "下", "unit": "认识图形（二）",
     "description": "认识长方形，知道它有四条边，对边一样长，四个角都是直角；长方体的面是长方形。",
     "prerequisites": ["own_g1_013"]},
    {"id": "own_g1_037", "name": "认识正方形", "grade": 1, "volume": "下", "unit": "认识图形（二）",
     "description": "认识正方形，知道它的四条边都一样长，四个角都是直角；正方体的面是正方形。",
     "prerequisites": ["own_g1_014", "own_g1_036"]},
    {"id": "own_g1_038", "name": "认识平行四边形", "grade": 1, "volume": "下", "unit": "认识图形（二）",
     "description": "认识平行四边形，知道它有四条边，对边一样长，样子像被推斜了的长方形。",
     "prerequisites": ["own_g1_036"]},
    {"id": "own_g1_039", "name": "认识三角形", "grade": 1, "volume": "下", "unit": "认识图形（二）",
     "description": "认识三角形，知道它有三条边、三个角，能从实物和图形中辨认三角形。",
     "prerequisites": ["own_g1_036"]},
    {"id": "own_g1_040", "name": "认识圆", "grade": 1, "volume": "下", "unit": "认识图形（二）",
     "description": "认识圆，知道圆圆的、没有角，圆柱的底面和球的切面都是圆。",
     "prerequisites": ["own_g1_015", "own_g1_016"]},
    {"id": "own_g1_041", "name": "平面图形的拼组", "grade": 1, "volume": "下", "unit": "认识图形（二）",
     "description": "用长方形、正方形、平行四边形、三角形和圆拼出新的图形，数出用了几个图形。",
     "prerequisites": ["own_g1_036", "own_g1_037", "own_g1_038", "own_g1_039", "own_g1_040"]},
    # ---- 20 以内的退位减法 ----
    {"id": "own_g1_042", "name": "十几减 9", "grade": 1, "volume": "下", "unit": "20 以内的退位减法",
     "description": "用破十法算十几减 9：把十几分成 10 和几，先用 10 减 9 得 1，再加剩下的几。",
     "prerequisites": ["own_g1_027", "own_g1_034"]},
    {"id": "own_g1_043", "name": "十几减 8、7、6", "grade": 1, "volume": "下", "unit": "20 以内的退位减法",
     "description": "用破十法算十几减 8、7、6，也可以用想加算减的方法。",
     "prerequisites": ["own_g1_042"]},
    {"id": "own_g1_044", "name": "十几减 5、4、3、2", "grade": 1, "volume": "下", "unit": "20 以内的退位减法",
     "description": "用破十法或想加算减算十几减 5、4、3、2。",
     "prerequisites": ["own_g1_043"]},
    {"id": "own_g1_045", "name": "20 以内退位减法的应用", "grade": 1, "volume": "下", "unit": "20 以内的退位减法",
     "description": "用 20 以内的退位减法解决求还剩多少、多多少、少多少的实际问题。",
     "prerequisites": ["own_g1_044"]},
    # ---- 分类与整理 ----
    {"id": "own_g1_046", "name": "按单一标准分类", "grade": 1, "volume": "下", "unit": "分类与整理",
     "description": "按一个标准把物体分成两类，例如按形状分、按颜色分、按种类分。",
     "prerequisites": ["own_g1_001", "own_g1_017"]},
    {"id": "own_g1_047", "name": "按不同标准分类与整理", "grade": 1, "volume": "下", "unit": "分类与整理",
     "description": "同一组物体可以按不同标准分类，分类后整理记录，数出每类各有几个。",
     "prerequisites": ["own_g1_046"]},
    # ---- 100 以内数的认识 ----
    {"id": "own_g1_048", "name": "100 以内数的数数", "grade": 1, "volume": "下", "unit": "100 以内数的认识",
     "description": "会数 100 以内的数，知道 10 个十是 100，几十里面有几个十。",
     "prerequisites": ["own_g1_025"]},
    {"id": "own_g1_049", "name": "100 以内数的读数与写数", "grade": 1, "volume": "下", "unit": "100 以内数的认识",
     "description": "会读、会写 100 以内的数，知道十位和个位，十位上的数表示几个十。",
     "prerequisites": ["own_g1_048"]},
    {"id": "own_g1_050", "name": "100 以内数的顺序", "grade": 1, "volume": "下", "unit": "100 以内数的认识",
     "description": "会按顺序数 100 以内的数，会填百数表，知道相邻两数的关系。",
     "prerequisites": ["own_g1_049"]},
    {"id": "own_g1_051", "name": "100 以内数的大小比较", "grade": 1, "volume": "下", "unit": "100 以内数的认识",
     "description": "会比较 100 以内数的大小，先看十位，十位相同再看个位。",
     "prerequisites": ["own_g1_050"]},
    {"id": "own_g1_052", "name": "整十数加一位数与相应的减法", "grade": 1, "volume": "下", "unit": "100 以内数的认识",
     "description": "会算整十数加一位数得几十几，以及几十几减整十数、几十几减一位数。",
     "prerequisites": ["own_g1_049", "own_g1_027"]},
    # ---- 认识人民币 ----
    {"id": "own_g1_053", "name": "认识人民币", "grade": 1, "volume": "下", "unit": "认识人民币",
     "description": "认识人民币的单位元、角、分，认识 1 元、5 角、1 角等常见面值。",
     "prerequisites": ["own_g1_048"]},
    {"id": "own_g1_054", "name": "元、角、分的换算", "grade": 1, "volume": "下", "unit": "认识人民币",
     "description": "知道 1 元等于 10 角，1 角等于 10 分，会在元、角、分之间换算。",
     "prerequisites": ["own_g1_053"]},
    {"id": "own_g1_055", "name": "人民币的简单计算", "grade": 1, "volume": "下", "unit": "认识人民币",
     "description": "会算几元几角的加减，会解决买东西、付钱、找零的简单问题。",
     "prerequisites": ["own_g1_054", "own_g1_052"]},
    # ---- 100 以内的加法和减法（一） ----
    {"id": "own_g1_056", "name": "整十数加、减整十数", "grade": 1, "volume": "下", "unit": "100 以内的加法和减法（一）",
     "description": "会算整十数加、减整十数，几十加几十、几十减几十，结果是整十数。",
     "prerequisites": ["own_g1_052", "own_g1_048"]},
    {"id": "own_g1_057", "name": "两位数加一位数、整十数（不进位）", "grade": 1, "volume": "下", "unit": "100 以内的加法和减法（一）",
     "description": "会算两位数加一位数（不进位）和两位数加整十数，相同数位对齐再加。",
     "prerequisites": ["own_g1_056"]},
    {"id": "own_g1_058", "name": "两位数加一位数（进位）", "grade": 1, "volume": "下", "unit": "100 以内的加法和减法（一）",
     "description": "会算两位数加一位数（进位），个位满十向十位进一。",
     "prerequisites": ["own_g1_057", "own_g1_034"]},
    {"id": "own_g1_059", "name": "两位数减一位数、整十数（不退位）", "grade": 1, "volume": "下", "unit": "100 以内的加法和减法（一）",
     "description": "会算两位数减一位数（不退位）和两位数减整十数，相同数位对齐再减。",
     "prerequisites": ["own_g1_056"]},
    {"id": "own_g1_060", "name": "两位数减一位数（退位）", "grade": 1, "volume": "下", "unit": "100 以内的加法和减法（一）",
     "description": "会算两位数减一位数（退位），个位不够减时从十位退一当十。",
     "prerequisites": ["own_g1_059", "own_g1_044"]},
    {"id": "own_g1_061", "name": "小括号", "grade": 1, "volume": "下", "unit": "100 以内的加法和减法（一）",
     "description": "认识小括号，知道有小括号的算式要先算括号里面的。",
     "prerequisites": ["own_g1_057", "own_g1_059"]},
    {"id": "own_g1_062", "name": "连加、连减与加减混合（100 以内）", "grade": 1, "volume": "下", "unit": "100 以内的加法和减法（一）",
     "description": "会算 100 以内的连加、连减和加减混合算式，按从左往右的顺序算。",
     "prerequisites": ["own_g1_058", "own_g1_060", "own_g1_061"]},
    # ---- 找规律 ----
    {"id": "own_g1_063", "name": "图形的排列规律", "grade": 1, "volume": "下", "unit": "找规律",
     "description": "发现图形按一定顺序重复排列的规律，接着画出下一个图形。",
     "prerequisites": ["own_g1_041", "own_g1_047"]},
    {"id": "own_g1_064", "name": "数字的排列规律", "grade": 1, "volume": "下", "unit": "找规律",
     "description": "发现数的排列规律（每次加几或减几），按规律接着写出后面的数。",
     "prerequisites": ["own_g1_050", "own_g1_051"]},
    {"id": "own_g1_065", "name": "综合规律与应用", "grade": 1, "volume": "下", "unit": "找规律",
     "description": "综合运用图形规律和数字规律，找出缺失的一项并说明理由。",
     "prerequisites": ["own_g1_063", "own_g1_064"]},
]

POINTS = POINTS_SHANG + POINTS_XIA
POINTS_BY_ID = {p["id"]: p for p in POINTS}

def sample(rng: random.Random, spec):
    """spec 可以是具体值、(lo, hi) 区间元组或候选列表。"""
    if isinstance(spec, list):
        return rng.choice(spec)
    if isinstance(spec, tuple) and len(spec) == 2 and all(isinstance(x, int) for x in spec):
        return rng.randint(spec[0], spec[1])
    return spec


WORD_TEMPLATES_DIFF = [
    "小明有 {a} 个苹果，小红有 {b} 个苹果，小明比小红多几个苹果？",
    "小红有 {a} 支铅笔，小刚有 {b} 支铅笔，小红比小刚多几支铅笔？",
    "树上有 {a} 只小鸟，地上有 {b} 只小鸟，树上的比地上的多几只小鸟？",
    "一班做了 {a} 朵花，二班做了 {b} 朵花，一班比二班多做几朵花？",
]
WORD_TEMPLATES_ADD3 = [
    "小明上午做了 {a} 朵花，中午做了 {b} 朵，下午做了 {c} 朵，一共做了几朵花？",
    "果园里有 {a} 棵苹果树、{b} 棵梨树和 {c} 棵桃树，一共有几棵果树？",
    "小红第一天看了 {a} 页书，第二天看了 {b} 页，第三天看了 {c} 页，三天一共看了几页书？",
]
WORD_TEMPLATES_MIX = [
    "树上有 {a} 只小鸟，飞来 {b} 只，又飞走 {c} 只，现在树上有几只小鸟？",
    "停车场有 {a} 辆车，开来 {b} 辆，又开走 {c} 辆，现在停车场有几辆车？",
    "小明有 {a} 张贴画，买了 {b} 张，又送给同学 {c} 张，现在还有几张贴画？",
]
WORD_TEMPLATES_PAREN = [
    "小明有 {a} 元，买书花了 {b} 元，买笔花了 {c} 元，还剩几元？",
    "一筐鸡蛋有 {a} 个，第一天卖了 {b} 个，第二天卖了 {c} 个，还剩几个鸡蛋？",
]

WORD_BANK = {
    "add": (WORD_TEMPLATES_ADD, "+"),
    "sub": (WORD_TEMPLATES_SUB, "-"),
    "add_big": (WORD_TEMPLATES_ADD_BIG, "+"),
    "sub_big": (WORD_TEMPLATES_SUB_BIG, "-"),
    "diff": (WORD_TEMPLATES_DIFF, "-"),
    "add3": (WORD_TEMPLATES_ADD3, "++"),
    "mix": (WORD_TEMPLATES_MIX, "+-"),
    "paren": (WORD_TEMPLATES_PAREN, "paren"),
}


def num_to_zh(n: int) -> str:
    """0～100 的阿拉伯数字转中文读法（生成题干用；验算脚本有独立实现）。"""
    digits = "零一二三四五六七八九"
    if n < 10:
        return digits[n]
    if n == 10:
        return "十"
    if n < 20:
        return "十" + digits[n - 10]
    if n % 10 == 0:
        return digits[n // 10] + "十"
    if n == 100:
        return "一百"
    return digits[n // 10] + "十" + digits[n % 10]


def fmt_time(hour: int, minute: int) -> str:
    """钟面时间转文字：整时为“3时”，半时为“3时半”。"""
    if minute == 0:
        return f"{hour}时"
    if minute == 30:
        return f"{hour}时半"
    return f"{hour}时{minute}分"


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
    else:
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
        if p.get("constraint") == "b_is_ones" and b != a % 10:
            return False
        if p.get("constraint") == "b_is_tens" and (b % 10 != 0 or b >= a):
            return False
    return True


def _sample_pair(rng, p):
    """按参数采样一对运算数（a, b, op），满足全部约束；最多试 500 次。"""
    op = p["op"]
    for _ in range(500):
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        if p.get("constraint") == "b_is_ones":
            b = a % 10
            if b == 0:
                continue
        if _check_arith_constraints(a, b, op, p):
            return a, b
    raise ValueError(f"无法采样满足约束的运算数：{p}")


def q_arith(point_id, rng, p):
    """加减法填空：题干为算式，答案为得数；verify 存算式文本。"""
    op = p["op"]
    a, b = _sample_pair(rng, p)
    ans = a + b if op == "+" else a - b
    return {"point_id": point_id, "kind": "arith",
            "stem": f"{a} {op} {b} = （ ）", "answer": ans,
            "verify": {"kind": "arith", "expr": f"{a}{op}{b}"}}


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


def q_arith_paren(point_id, rng, p):
    """带小括号的算式：先算括号里面的。"""
    form = p["form"]
    for _ in range(500):
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        c = sample(rng, p["c"])
        if form == "a-(b+c)":
            if b + c >= a:
                continue
            ans = a - (b + c)
            expr = f"{a}-({b}+{c})"
        elif form == "a-(b-c)":
            if b <= c or (b - c) >= a:
                continue
            ans = a - (b - c)
            expr = f"{a}-({b}-{c})"
        else:
            raise ValueError(f"未知括号形式：{form}")
        stem = expr.replace("(", "（").replace(")", "）")
        stem = stem.replace("+", " + ").replace("-", " - ")
        return {"point_id": point_id, "kind": "arith",
                "stem": f"{stem} = （ ）",
                "answer": ans, "verify": {"kind": "arith", "expr": expr}}
    raise ValueError(f"无法采样满足约束的括号算式：{p}")


def q_missing(point_id, rng, p):
    """求未知数：采样两个运算数算出得数，把其中一个挖空。"""
    op = p["op"]
    missing = p["missing"]
    for _ in range(500):
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        if op == "+":
            total = a + b
        else:
            if a < b:
                continue
            total = a - b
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
        if p.get("style") == "split":
            stem = f"{total} 可以分成 {a} 和（ ）。" if missing == "b" else f"{total} 可以分成（ ）和 {b}。"
        elif missing == "b":
            stem = f"{a} {op} （ ） = {total}"
        else:
            stem = f"（ ） {op} {b} = {total}"
        ans = b if missing == "b" else a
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


def q_count(point_id, rng, p):
    """数一数：按描述数出总数或某一类的个数。"""
    bank_name = p.get("bank")
    container = {"fruit": ("篮子里", "水果"), "animal": ("草地上", "动物"), "toy": ("桌子上", "玩具")}[bank_name] if bank_name else ("篮子里", "东西")
    if "groups" in p:
        groups = [{"label": lab, "n": n} for lab, n in p["groups"]]
    else:
        labels = rng.sample({"fruit": FRUITS, "animal": ANIMALS, "toy": TOYS}[bank_name], p["n_groups"])
        groups = [{"label": lab, "n": sample(rng, p["n_range"])} for lab in labels]
    ask = p["ask"]
    if ask == "total":
        ans = sum(g["n"] for g in groups)
        desc = "、".join(f"{g['n']} 个{g['label']}" for g in groups)
        stem = f"{container[0]}有 {desc}，一共有几个{container[1]}？"
    else:
        target = ask if isinstance(ask, str) and ask != "label" else None
        if ask == "label":
            target = rng.choice(groups)["label"]
        ans = next(g["n"] for g in groups if g["label"] == target)
        desc = "、".join(f"{g['n']} 个{g['label']}" for g in groups)
        stem = f"{container[0]}有 {desc}，{target}有几个？"
    return {"point_id": point_id, "kind": "count",
            "stem": stem, "answer": ans,
            "verify": {"kind": "count", "groups": groups, "ask": ask if ask != "label" else target}}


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
    """认钟表：按时针、分针的位置读时间。"""
    hour = sample(rng, p["hour"])
    minute = sample(rng, p["minute"])
    ans = fmt_time(hour, minute)
    if minute == 0:
        stem = f"钟面上时针指着 {hour}，分针指着 12，是（ ）时。"
    else:
        stem = f"钟面上时针走过 {hour}，分针指着 6，是（ ）时。"
    if as_choice:
        if minute == 0:
            distractors = [fmt_time((hour + d) % 12 or 12, 0) for d in (1, 2, 11)]
        else:
            distractors = [fmt_time((hour + d) % 12 or 12, 30) for d in (1, 2, 11)]
        options, correct = make_options(rng, ans, distractors)
        return {"point_id": point_id, "kind": "choice_clock",
                "stem": stem, "options": options, "answer": ans,
                "verify": {"kind": "choice_clock", "hour": hour, "minute": minute,
                           "options": options, "correct": correct}}
    return {"point_id": point_id, "kind": "clock",
            "stem": stem, "answer": ans,
            "verify": {"kind": "clock", "hour": hour, "minute": minute}}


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
    """位值：几十里面有几个十、几个一；几个十和几个一合起来是多少。"""
    ask = p["ask"]
    if ask == "value":
        tens = sample(rng, p["tens"])
        ones = sample(rng, p["ones"])
        ans = tens * 10 + ones
        if ones == 0:
            stem = f"{tens} 个十是（ ）。"
        else:
            stem = f"{tens} 个十和 {ones} 个一合起来是（ ）。"
        return {"point_id": point_id, "kind": "place",
                "stem": stem, "answer": ans,
                "verify": {"kind": "place", "tens": tens, "ones": ones, "ask": "value"}}
    num = sample(rng, p["num"])
    if ask == "tens":
        ans = num // 10
        stem = f"{num} 里面有（ ）个十。"
    else:
        ans = num % 10
        stem = f"{num} 里面有（ ）个一。"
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


def q_money_sum(point_id, rng, p):
    """人民币加法：几张/几枚合起来一共是多少。"""
    coins = []
    parts = []
    for value, count in p["coins"]:
        coins.extend([value] * count)
        parts.append(f"{count} 个 {value} {p['unit']}")
    ans = sum(coins)
    stem = f"{'、'.join(parts)}，一共是（ ）{p['unit']}。"
    return {"point_id": point_id, "kind": "money_sum",
            "stem": stem, "answer": ans,
            "verify": {"kind": "money_sum", "coins": coins, "unit": p["unit"]}}


def q_money_convert(point_id, rng, p):
    """人民币换算：元、角、分之间换算。"""
    value = sample(rng, p["value"])
    from_u, to_u = p["from"], p["to"]
    rate = {"元": 100, "角": 10, "分": 1}
    total_fen = value * rate[from_u]
    if total_fen % rate[to_u] != 0:
        raise ValueError(f"换算结果不是整数：{value}{from_u} -> {to_u}")
    ans = total_fen // rate[to_u]
    return {"point_id": point_id, "kind": "money_convert",
            "stem": f"{value} {from_u} = （ ）{to_u}。", "answer": ans,
            "verify": {"kind": "money_convert", "value": value, "from": from_u, "to": to_u}}


def q_money_exchange(point_id, rng, p):
    """人民币兑换：1 张大面值可以换几张小面值。"""
    from_value, from_unit = p["from_value"], p["from_unit"]
    to_value, to_unit = p["to_value"], p["to_unit"]
    rate = {"元": 100, "角": 10, "分": 1}
    total = from_value * rate[from_unit]
    each = to_value * rate[to_unit]
    if total % each != 0:
        raise ValueError(f"兑换结果不是整数：{from_value}{from_unit} -> {to_value}{to_unit}")
    ans = total // each
    return {"point_id": point_id, "kind": "money_exchange",
            "stem": f"1 张 {from_value} {from_unit}可以换（ ）张 {to_value} {to_unit}。",
            "answer": ans,
            "verify": {"kind": "money_exchange", "from_value": from_value, "from_unit": from_unit,
                       "to_value": to_value, "to_unit": to_unit}}


def q_classify(point_id, rng, p):
    """分类计数：按类别数出每类各有几个。"""
    items = [{"name": n, "cat": c} for n, c in p["items"]]
    ask = p["ask"]
    ans = sum(1 for it in items if it["cat"] == ask)
    names = "、".join(it["name"] for it in items)
    stem = f"{names}，{ask}有（ ）个。"
    if p.get("as_choice"):
        distractors = [x for x in (ans - 1, ans + 1, ans + 2) if x >= 0 and x != ans]
        options, correct = make_options(rng, ans, distractors[:3])
        return {"point_id": point_id, "kind": "choice_classify",
                "stem": stem, "options": options, "answer": ans,
                "verify": {"kind": "choice_classify", "items": items, "ask": ask,
                           "options": options, "correct": correct}}
    return {"point_id": point_id, "kind": "classify",
            "stem": stem, "answer": ans,
            "verify": {"kind": "classify", "items": items, "ask": ask}}


def q_pattern(point_id, rng, p, as_choice=False):
    """图形排列规律：按重复出现的顺序，写出下一个图形。"""
    cycle = p["cycle"]
    shown = sample(rng, p["shown"])
    seq = [cycle[i % len(cycle)] for i in range(shown)]
    ans = cycle[shown % len(cycle)]
    stem = f"按规律填一填：{' '.join(seq)}，下一个是（ ）。"
    if as_choice:
        pool = list(dict.fromkeys(cycle + ["○", "△", "□", "▭"]))
        distractors = [x for x in pool if x != ans]
        options, correct = make_options(rng, ans, distractors[:3])
        return {"point_id": point_id, "kind": "choice_pattern",
                "stem": stem, "options": options, "answer": ans,
                "verify": {"kind": "choice_pattern", "cycle": cycle, "shown": shown,
                           "options": options, "correct": correct}}
    return {"point_id": point_id, "kind": "pattern",
            "stem": stem, "answer": ans,
            "verify": {"kind": "pattern", "cycle": cycle, "shown": shown}}


def q_ordinal(point_id, rng, p):
    """第几：从左或从右数，排在第几个的是哪一个。"""
    items = rng.sample(p["items"], 4)
    n = sample(rng, p["n"])
    from_side = p["from_side"]
    target = items[n - 1] if from_side == "left" else items[-n]
    direction = "从左往右数" if from_side == "left" else "从右往左数"
    stem = f"一排东西：{'、'.join(items)}。{direction}，第 {n} 个是（ ）。"
    options, correct = make_options(rng, target, [x for x in items if x != target])
    return {"point_id": point_id, "kind": "choice_ordinal",
            "stem": stem, "options": options, "answer": target,
            "verify": {"kind": "choice_ordinal", "items": items, "n": n, "from": from_side,
                       "options": options, "correct": correct}}


def q_word(point_id, rng, p):
    """应用题：题干是文字叙述，验算依据是背后的算式。"""
    templates, op = WORD_BANK[p["tpl"]]
    if p["tpl"] == "add3":
        for _ in range(500):
            a = sample(rng, p["a"]); b = sample(rng, p["b"]); c = sample(rng, p["c"])
            if "max_sum" in p and a + b + c > p["max_sum"]:
                continue
            stem = rng.choice(templates).format(a=a, b=b, c=c)
            ans = a + b + c
            return {"point_id": point_id, "kind": "arith",
                    "stem": stem, "answer": ans,
                    "verify": {"kind": "arith", "expr": f"{a}+{b}+{c}"}}
        raise ValueError(f"无法采样三数应用题：{p}")
    if p["tpl"] == "mix":
        for _ in range(500):
            a = sample(rng, p["a"]); b = sample(rng, p["b"]); c = sample(rng, p["c"])
            v1 = a + b
            v2 = v1 - c
            if v2 < 0:
                continue
            if "max_result" in p and v2 > p["max_result"]:
                continue
            stem = rng.choice(templates).format(a=a, b=b, c=c)
            return {"point_id": point_id, "kind": "arith",
                    "stem": stem, "answer": v2,
                    "verify": {"kind": "arith", "expr": f"{a}+{b}-{c}"}}
        raise ValueError(f"无法采样混合应用题：{p}")
    if p["tpl"] == "paren":
        for _ in range(500):
            a = sample(rng, p["a"]); b = sample(rng, p["b"]); c = sample(rng, p["c"])
            if b + c >= a:
                continue
            stem = rng.choice(templates).format(a=a, b=b, c=c)
            return {"point_id": point_id, "kind": "arith",
                    "stem": stem, "answer": a - (b + c),
                    "verify": {"kind": "arith", "expr": f"{a}-({b}+{c})"}}
        raise ValueError(f"无法采样括号应用题：{p}")
    a, b = _sample_pair(rng, {**p, "op": op})
    stem = rng.choice(templates).format(a=a, b=b)
    ans = a + b if op == "+" else a - b
    return {"point_id": point_id, "kind": "arith",
            "stem": stem, "answer": ans,
            "verify": {"kind": "arith", "expr": f"{a}{op}{b}"}}

# ---------------------------------------------------------------------------
# 出题规格：每点 4 道。格式为 (kind, params)，由 BUILDERS 分发。
# kind 清单：arith / arith3 / paren / missing / compare / choice_compare /
# count / choice / choice_count / clock / choice_clock / sequence /
# choice_sequence / place / read / write / money_sum / money_convert /
# money_exchange / classify / pattern / choice_pattern / ordinal / word / pos
# ---------------------------------------------------------------------------

SPECS_SHANG = {
    "own_g1_001": [
        ("count", {"bank": "fruit", "n_groups": 2, "ask": "total", "n_range": (1, 5)}),
        ("count", {"bank": "animal", "n_groups": 3, "ask": "total", "n_range": (1, 4)}),
        ("count", {"bank": "toy", "n_groups": 2, "ask": "label", "n_range": (1, 5)}),
        ("choice_count", {"pool": ["○", "△", "□"], "n": 5, "target": "○"}),
    ],
    "own_g1_002": [
        ("compare", {"a": (2, 6), "b": (2, 6)}),
        ("compare", {"a": (1, 10), "b": (1, 10)}),
        ("word", {"tpl": "diff", "a": (3, 8), "b": (1, 5)}),
        ("choice_compare", {"a": (2, 6), "b": (2, 6)}),
    ],
    "own_g1_003": [
        ("pos", {"group": "up_down", "idx": 0}),
        ("pos", {"group": "up_down", "idx": 1}),
        ("pos", {"group": "up_down", "idx": 2}),
        ("pos", {"group": "up_down", "idx": 3}),
    ],
    "own_g1_004": [
        ("pos", {"group": "front_back", "idx": 0}),
        ("pos", {"group": "front_back", "idx": 1}),
        ("pos", {"group": "front_back", "idx": 2}),
        ("pos", {"group": "front_back", "idx": 3}),
    ],
    "own_g1_005": [
        ("pos", {"group": "left_right", "idx": 0}),
        ("pos", {"group": "left_right", "idx": 1}),
        ("pos", {"group": "left_right", "idx": 4}),
        ("pos", {"group": "left_right", "idx": 5}),
    ],
    "own_g1_006": [
        ("count", {"groups": [("苹果", 2), ("梨", 1)], "ask": "total"}),
        ("count", {"groups": [("小猫", 2), ("小狗", 2)], "ask": "total"}),
        ("choice_count", {"pool": ["○", "△", "□"], "n": 5, "target": "○"}),
        ("sequence", {"start": (1, 2), "step": 1, "n": 5, "missing": (2, 4)}),
    ],
    "own_g1_007": [
        ("compare", {"a": (1, 5), "b": (1, 5)}),
        ("compare", {"a": (1, 5), "b": (1, 5)}),
        ("choice_compare", {"a": (1, 5), "b": (1, 5)}),
        ("compare", {"a": (0, 5), "b": (0, 5)}),
    ],
    "own_g1_008": [
        ("ordinal", {"items": FRUITS, "n": (1, 4), "from_side": "left"}),
        ("ordinal", {"items": ANIMALS, "n": (1, 4), "from_side": "right"}),
        ("ordinal", {"items": TOYS, "n": (1, 4), "from_side": "left"}),
        ("ordinal", {"items": FLOWERS, "n": (1, 4), "from_side": "right"}),
    ],
    "own_g1_009": [
        ("missing", {"op": "+", "a": (1, 4), "b": (1, 4), "missing": "b", "style": "split"}),
        ("missing", {"op": "+", "a": (1, 4), "b": (1, 4), "missing": "a", "style": "split"}),
        ("missing", {"op": "+", "a": (1, 4), "b": (1, 4), "missing": "b"}),
        ("arith", {"a": (1, 4), "b": (1, 4), "op": "+", "max_sum": 5}),
    ],
    "own_g1_010": [
        ("arith", {"a": (1, 5), "b": (1, 5), "op": "+", "max_sum": 5}),
        ("arith", {"a": (1, 5), "b": (1, 5), "op": "+", "max_sum": 5}),
        ("word", {"tpl": "add", "a": (1, 4), "b": (1, 4), "max_sum": 5}),
        ("missing", {"op": "+", "a": (1, 4), "b": (1, 4), "missing": "b", "max_sum": 5}),
    ],
    "own_g1_011": [
        ("arith", {"a": (2, 5), "b": (1, 4), "op": "-"}),
        ("arith", {"a": (2, 5), "b": (1, 4), "op": "-"}),
        ("word", {"tpl": "sub", "a": (2, 5), "b": (1, 4)}),
        ("missing", {"op": "-", "a": (2, 5), "b": (1, 4), "missing": "b"}),
    ],
    "own_g1_012": [
        ("arith", {"a": (1, 5), "b": 0, "op": "+"}),
        ("arith", {"a": (1, 5), "b": 0, "op": "-"}),
        ("arith", {"a": 0, "b": (1, 5), "op": "+"}),
        ("compare", {"a": 0, "b": (1, 5)}),
    ],
    "own_g1_013": [
        ("choice", {"stem": "牙膏盒是（ ）。", "correct": "长方体", "distractors": ["正方体", "圆柱", "球"], "rule": "牙膏盒有平平的长方形面，是长方体。"}),
        ("choice", {"stem": "数学书是（ ）。", "correct": "长方体", "distractors": ["正方体", "圆柱", "球"], "rule": "数学书有平平的长方形面，是长方体。"}),
        ("choice", {"stem": "鞋盒是（ ）。", "correct": "长方体", "distractors": ["正方体", "圆柱", "球"], "rule": "鞋盒有平平的长方形面，是长方体。"}),
        ("choice_count", {"items": ["长方体", "长方体", "正方体", "圆柱", "球"], "target": "长方体"}),
    ],
    "own_g1_014": [
        ("choice", {"stem": "魔方是（ ）。", "correct": "正方体", "distractors": ["长方体", "圆柱", "球"], "rule": "魔方每个面都是同样大的正方形，是正方体。"}),
        ("choice", {"stem": "骰子是（ ）。", "correct": "正方体", "distractors": ["长方体", "圆柱", "球"], "rule": "骰子每个面都是同样大的正方形，是正方体。"}),
        ("choice", {"stem": "正方体积木是（ ）。", "correct": "正方体", "distractors": ["长方体", "圆柱", "球"], "rule": "正方体积木每个面都是同样大的正方形，是正方体。"}),
        ("choice_count", {"items": ["正方体", "长方体", "正方体", "圆柱", "球"], "target": "正方体"}),
    ],
    "own_g1_015": [
        ("choice", {"stem": "水杯是（ ）。", "correct": "圆柱", "distractors": ["长方体", "正方体", "球"], "rule": "水杯上下两个面是圆，侧面可以滚动，是圆柱。"}),
        ("choice", {"stem": "易拉罐是（ ）。", "correct": "圆柱", "distractors": ["长方体", "正方体", "球"], "rule": "易拉罐上下两个面是圆，是圆柱。"}),
        ("choice", {"stem": "蜡烛是（ ）。", "correct": "圆柱", "distractors": ["长方体", "正方体", "球"], "rule": "蜡烛上下两个面是圆，是圆柱。"}),
        ("choice_count", {"items": ["圆柱", "长方体", "圆柱", "正方体", "球"], "target": "圆柱"}),
    ],
    "own_g1_016": [
        ("choice", {"stem": "皮球是（ ）。", "correct": "球", "distractors": ["长方体", "正方体", "圆柱"], "rule": "皮球圆圆的，可以向任意方向滚动，是球。"}),
        ("choice", {"stem": "乒乓球是（ ）。", "correct": "球", "distractors": ["长方体", "正方体", "圆柱"], "rule": "乒乓球圆圆的，是球。"}),
        ("choice", {"stem": "足球是（ ）。", "correct": "球", "distractors": ["长方体", "正方体", "圆柱"], "rule": "足球圆圆的，是球。"}),
        ("choice_count", {"items": ["球", "长方体", "球", "圆柱", "正方体"], "target": "球"}),
    ],
    "own_g1_017": [
        ("classify", {"items": [("牙膏盒", "长方体"), ("数学书", "长方体"), ("魔方", "正方体"), ("骰子", "正方体"), ("水杯", "圆柱"), ("皮球", "球")], "ask": "长方体"}),
        ("classify", {"items": [("牙膏盒", "长方体"), ("数学书", "长方体"), ("魔方", "正方体"), ("骰子", "正方体"), ("水杯", "圆柱"), ("皮球", "球")], "ask": "正方体"}),
        ("classify", {"items": [("牙膏盒", "长方体"), ("数学书", "长方体"), ("魔方", "正方体"), ("骰子", "正方体"), ("水杯", "圆柱"), ("皮球", "球")], "ask": "球"}),
        ("choice_count", {"items": ["长方体", "正方体", "圆柱", "球", "圆柱", "长方体"], "target": "圆柱"}),
    ],
    "own_g1_018": [
        ("count", {"groups": [("苹果", 3), ("梨", 3)], "ask": "total"}),
        ("count", {"groups": [("小猫", 3), ("小狗", 4)], "ask": "total"}),
        ("sequence", {"start": (4, 6), "step": 1, "n": 4, "missing": (1, 3)}),
        ("choice_count", {"pool": ["○"], "n": (6, 7), "target": "○"}),
    ],
    "own_g1_019": [
        ("count", {"groups": [("苹果", 4), ("梨", 4)], "ask": "total"}),
        ("count", {"groups": [("小猫", 4), ("小狗", 5)], "ask": "total"}),
        ("sequence", {"start": (6, 8), "step": 1, "n": 4, "missing": (1, 3)}),
        ("choice_count", {"pool": ["○"], "n": (8, 9), "target": "○"}),
    ],
    "own_g1_020": [
        ("count", {"groups": [("苹果", 5), ("梨", 5)], "ask": "total"}),
        ("count", {"groups": [("小猫", 6), ("小狗", 4)], "ask": "total"}),
        ("sequence", {"start": (7, 9), "step": 1, "n": 4, "missing": (1, 3)}),
        ("compare", {"a": 10, "b": (6, 9)}),
    ],
    "own_g1_021": [
        ("arith", {"a": (6, 10), "b": (1, 4), "op": "+", "max_sum": 10}),
        ("arith", {"a": (6, 10), "b": (1, 4), "op": "+", "max_sum": 10}),
        ("word", {"tpl": "add", "a": (6, 9), "b": (1, 4), "max_sum": 10}),
        ("missing", {"op": "+", "a": (6, 9), "b": (1, 4), "missing": "b", "max_sum": 10}),
    ],
    "own_g1_022": [
        ("arith", {"a": (6, 10), "b": (1, 6), "op": "-"}),
        ("arith", {"a": (6, 10), "b": (1, 6), "op": "-"}),
        ("word", {"tpl": "sub", "a": (6, 10), "b": (1, 6)}),
        ("missing", {"op": "-", "a": (6, 10), "b": (1, 6), "missing": "b"}),
    ],
    "own_g1_023": [
        ("arith3", {"a": (1, 5), "b": (1, 4), "c": (1, 3), "ops": "++", "max_result": 10}),
        ("arith3", {"a": (6, 10), "b": (1, 3), "c": (1, 3), "ops": "--", "min_result": 0}),
        ("word", {"tpl": "add3", "a": (1, 4), "b": (1, 3), "c": (1, 3), "max_sum": 10}),
        ("arith3", {"a": (3, 7), "b": (1, 3), "c": (1, 3), "ops": "+-", "max_result": 10, "min_result": 0}),
    ],
    "own_g1_024": [
        ("arith3", {"a": (2, 8), "b": (1, 4), "c": (1, 3), "ops": "+-", "max_result": 10, "min_result": 0}),
        ("arith3", {"a": (3, 9), "b": (1, 4), "c": (1, 3), "ops": "-+", "max_result": 10, "min_result": 0}),
        ("word", {"tpl": "mix", "a": (3, 8), "b": (1, 3), "c": (1, 3), "max_result": 10}),
        ("compare", {"a": (1, 10), "b": (1, 10)}),
    ],
    "own_g1_025": [
        ("place", {"tens": 1, "ones": (1, 9), "ask": "value"}),
        ("place", {"tens": 1, "ones": (1, 9), "ask": "value"}),
        ("count", {"bank": "animal", "n_groups": 2, "ask": "total", "n_range": (6, 10)}),
        ("sequence", {"start": (11, 15), "step": 1, "n": 4, "missing": (1, 3)}),
    ],
    "own_g1_026": [
        ("read", {"num": (11, 20)}),
        ("read", {"num": (11, 20)}),
        ("write", {"num": (11, 20)}),
        ("place", {"num": (11, 19), "ask": "ones"}),
    ],
    "own_g1_027": [
        ("arith", {"a": 10, "b": (1, 9), "op": "+"}),
        ("arith", {"a": (11, 19), "b": (1, 5), "op": "+", "constraint": "no_carry", "max_sum": 19}),
        ("arith", {"a": (11, 19), "b": (1, 5), "op": "-", "constraint": "no_borrow", "min_result": 10}),
        ("word", {"tpl": "add_big", "a": 10, "b": (1, 9)}),
    ],
    "own_g1_028": [
        ("compare", {"a": (11, 20), "b": (11, 20)}),
        ("compare", {"a": (11, 20), "b": (11, 20)}),
        ("sequence", {"start": (11, 16), "step": 1, "n": 4, "missing": (1, 3)}),
        ("choice_compare", {"a": (11, 20), "b": (11, 20)}),
    ],
    "own_g1_029": [
        ("choice", {"stem": "钟面上有（ ）个数。", "correct": 12, "distractors": [10, 11, 13], "rule": "钟面上有 12 个数。"}),
        ("choice", {"stem": "钟面上又短又粗的针是（ ）。", "correct": "时针", "distractors": ["分针", "秒针"], "rule": "时针又短又粗，分针又细又长。"}),
        ("choice", {"stem": "钟面上又细又长的针是（ ）。", "correct": "分针", "distractors": ["时针", "秒针"], "rule": "分针又细又长，时针又短又粗。"}),
        ("choice", {"stem": "钟面上的 12 个数中，最大的数是（ ）。", "correct": 12, "distractors": [10, 11, 6], "rule": "钟面上的数是 1 到 12，最大的数是 12。"}),
    ],
    "own_g1_030": [
        ("clock", {"hour": (1, 12), "minute": 0}),
        ("clock", {"hour": (1, 12), "minute": 0}),
        ("choice_clock", {"hour": (1, 12), "minute": 0}),
        ("clock", {"hour": (1, 12), "minute": 0}),
    ],
    "own_g1_031": [
        ("clock", {"hour": (1, 11), "minute": 30}),
        ("clock", {"hour": (1, 11), "minute": 30}),
        ("choice_clock", {"hour": (1, 11), "minute": 30}),
        ("clock", {"hour": (1, 11), "minute": 30}),
    ],
    "own_g1_032": [
        ("arith", {"a": 9, "b": (2, 9), "op": "+", "max_sum": 18}),
        ("arith", {"a": 9, "b": (2, 9), "op": "+", "max_sum": 18}),
        ("word", {"tpl": "add", "a": 9, "b": (2, 9), "max_sum": 18}),
        ("missing", {"op": "+", "a": 9, "b": (2, 9), "missing": "b", "max_sum": 18}),
    ],
    "own_g1_033": [
        ("arith", {"a": (6, 8), "b": (2, 9), "op": "+", "min_sum": 11, "max_sum": 18}),
        ("arith", {"a": (6, 8), "b": (2, 9), "op": "+", "min_sum": 11, "max_sum": 18}),
        ("word", {"tpl": "add", "a": (6, 8), "b": (3, 9), "min_sum": 11, "max_sum": 18}),
        ("compare", {"a": (11, 18), "b": (11, 18)}),
    ],
    "own_g1_034": [
        ("arith", {"a": (2, 5), "b": (6, 9), "op": "+", "min_sum": 11, "max_sum": 18}),
        ("arith", {"a": (2, 5), "b": (6, 9), "op": "+", "min_sum": 11, "max_sum": 18}),
        ("word", {"tpl": "add", "a": (2, 5), "b": (6, 9), "min_sum": 11, "max_sum": 18}),
        ("missing", {"op": "+", "a": (2, 5), "b": (6, 9), "missing": "b", "min_sum": 11, "max_sum": 18}),
    ],
    "own_g1_035": [
        ("word", {"tpl": "add_big", "a": (6, 9), "b": (5, 9), "min_sum": 11, "max_sum": 20}),
        ("word", {"tpl": "add_big", "a": (6, 9), "b": (5, 9), "min_sum": 11, "max_sum": 20}),
        ("word", {"tpl": "add_big", "a": (6, 9), "b": (5, 9), "min_sum": 11, "max_sum": 20}),
        ("arith", {"a": (6, 9), "b": (5, 9), "op": "+", "min_sum": 11, "max_sum": 20}),
    ],
}

SPECS_XIA = {
    "own_g1_036": [
        ("choice", {"stem": "课桌桌面是（ ）。", "correct": "长方形", "distractors": ["正方形", "三角形", "圆"], "rule": "课桌桌面有四条边，对边一样长，是长方形。"}),
        ("choice", {"stem": "黑板是（ ）。", "correct": "长方形", "distractors": ["正方形", "平行四边形", "三角形"], "rule": "黑板有四条边，对边一样长，是长方形。"}),
        ("choice", {"stem": "书本封面是（ ）。", "correct": "长方形", "distractors": ["正方形", "圆", "三角形"], "rule": "书本封面是长方形。"}),
        ("choice_count", {"items": ["长方形", "正方形", "长方形", "三角形", "长方形"], "target": "长方形"}),
    ],
    "own_g1_037": [
        ("choice", {"stem": "手帕是（ ）。", "correct": "正方形", "distractors": ["长方形", "三角形", "圆"], "rule": "手帕四条边都一样长，是正方形。"}),
        ("choice", {"stem": "方桌桌面是（ ）。", "correct": "正方形", "distractors": ["长方形", "平行四边形", "圆"], "rule": "方桌桌面四条边都一样长，是正方形。"}),
        ("choice", {"stem": "地砖是（ ）。", "correct": "正方形", "distractors": ["长方形", "三角形", "平行四边形"], "rule": "地砖四条边都一样长，是正方形。"}),
        ("choice_count", {"items": ["正方形", "长方形", "正方形", "三角形", "正方形"], "target": "正方形"}),
    ],
    "own_g1_038": [
        ("choice", {"stem": "伸缩门是（ ）。", "correct": "平行四边形", "distractors": ["长方形", "正方形", "三角形"], "rule": "伸缩门是平行四边形。"}),
        ("choice", {"stem": "停车场标志牌是（ ）。", "correct": "平行四边形", "distractors": ["长方形", "正方形", "圆"], "rule": "停车场标志牌是平行四边形。"}),
        ("choice", {"stem": "平行四边形有（ ）条边。", "correct": 4, "distractors": [3, 5, 6], "rule": "平行四边形有四条边。"}),
        ("choice_count", {"items": ["平行四边形", "长方形", "平行四边形", "三角形"], "target": "平行四边形"}),
    ],
    "own_g1_039": [
        ("choice", {"stem": "红领巾是（ ）。", "correct": "三角形", "distractors": ["长方形", "正方形", "圆"], "rule": "红领巾有三条边，是三角形。"}),
        ("choice", {"stem": "三角尺是（ ）。", "correct": "三角形", "distractors": ["长方形", "平行四边形", "圆"], "rule": "三角尺有三条边，是三角形。"}),
        ("choice", {"stem": "三角形有（ ）条边。", "correct": 3, "distractors": [2, 4, 5], "rule": "三角形有三条边。"}),
        ("choice_count", {"items": ["三角形", "三角形", "圆", "三角形", "正方形"], "target": "三角形"}),
    ],
    "own_g1_040": [
        ("choice", {"stem": "硬币是（ ）。", "correct": "圆", "distractors": ["长方形", "正方形", "三角形"], "rule": "硬币圆圆的，是圆。"}),
        ("choice", {"stem": "车轮是（ ）。", "correct": "圆", "distractors": ["长方形", "正方形", "三角形"], "rule": "车轮圆圆的，是圆。"}),
        ("choice", {"stem": "钟面是（ ）。", "correct": "圆", "distractors": ["长方形", "正方形", "三角形"], "rule": "钟面圆圆的，是圆。"}),
        ("choice_count", {"items": ["圆", "圆", "三角形", "圆", "长方形"], "target": "圆"}),
    ],
    "own_g1_041": [
        ("classify", {"items": [("长方形", "长方形"), ("长方形", "长方形"), ("正方形", "正方形"), ("三角形", "三角形"), ("三角形", "三角形"), ("三角形", "三角形"), ("圆", "圆")], "ask": "三角形"}),
        ("classify", {"items": [("长方形", "长方形"), ("长方形", "长方形"), ("正方形", "正方形"), ("三角形", "三角形"), ("三角形", "三角形"), ("三角形", "三角形"), ("圆", "圆")], "ask": "长方形"}),
        ("choice_count", {"items": ["长方形", "正方形", "三角形", "圆", "三角形", "长方形"], "target": "三角形"}),
        ("pattern", {"cycle": ["○", "△"], "shown": 6}),
    ],
    "own_g1_042": [
        ("arith", {"a": (11, 18), "b": 9, "op": "-"}),
        ("arith", {"a": (11, 18), "b": 9, "op": "-"}),
        ("word", {"tpl": "sub_big", "a": (11, 18), "b": 9}),
        ("missing", {"op": "-", "a": (11, 18), "b": 9, "missing": "b"}),
    ],
    "own_g1_043": [
        ("arith", {"a": (11, 18), "b": (6, 8), "op": "-"}),
        ("arith", {"a": (11, 18), "b": (6, 8), "op": "-"}),
        ("word", {"tpl": "sub_big", "a": (11, 18), "b": (6, 8)}),
        ("compare", {"a": (2, 9), "b": (2, 9)}),
    ],
    "own_g1_044": [
        ("arith", {"a": (11, 18), "b": (2, 5), "op": "-"}),
        ("arith", {"a": (11, 18), "b": (2, 5), "op": "-"}),
        ("word", {"tpl": "sub_big", "a": (11, 18), "b": (2, 5)}),
        ("missing", {"op": "-", "a": (11, 18), "b": (2, 5), "missing": "b"}),
    ],
    "own_g1_045": [
        ("word", {"tpl": "sub_big", "a": (11, 18), "b": (2, 9)}),
        ("word", {"tpl": "sub_big", "a": (11, 18), "b": (2, 9)}),
        ("word", {"tpl": "sub_big", "a": (11, 18), "b": (2, 9)}),
        ("arith", {"a": (11, 18), "b": (2, 9), "op": "-"}),
    ],
    "own_g1_046": [
        ("classify", {"items": [("苹果", "水果"), ("梨", "水果"), ("苹果", "水果"), ("小猫", "动物"), ("小狗", "动物")], "ask": "水果"}),
        ("classify", {"items": [("苹果", "水果"), ("梨", "水果"), ("苹果", "水果"), ("小猫", "动物"), ("小狗", "动物")], "ask": "动物"}),
        ("classify", {"items": [("红花", "红色"), ("红花", "红色"), ("黄花", "黄色"), ("粉花", "粉色")], "ask": "红色"}),
        ("choice_count", {"items": ["○", "○", "△", "△", "□"], "target": "○"}),
    ],
    "own_g1_047": [
        ("classify", {"items": [("红色圆形", "红色"), ("红色三角形", "红色"), ("蓝色圆形", "蓝色"), ("蓝色三角形", "蓝色")], "ask": "红色"}),
        ("classify", {"items": [("红色圆形", "圆形"), ("红色三角形", "三角形"), ("蓝色圆形", "圆形"), ("蓝色三角形", "三角形")], "ask": "圆形"}),
        ("classify", {"items": [("红色圆形", "圆形"), ("红色三角形", "三角形"), ("蓝色圆形", "圆形"), ("蓝色三角形", "三角形")], "ask": "三角形"}),
        ("count", {"bank": "fruit", "n_groups": 2, "ask": "total", "n_range": (2, 5)}),
    ],
    "own_g1_048": [
        ("count", {"bank": "animal", "n_groups": 2, "ask": "total", "n_range": (40, 50)}),
        ("place", {"tens": (3, 9), "ones": 0, "ask": "value"}),
        ("sequence", {"start": (85, 95), "step": 1, "n": 4, "missing": (1, 3)}),
        ("compare", {"a": (50, 99), "b": (50, 99)}),
    ],
    "own_g1_049": [
        ("read", {"num": (21, 99)}),
        ("read", {"num": (21, 99)}),
        ("write", {"num": (21, 99)}),
        ("place", {"num": (21, 99), "ask": "ones"}),
    ],
    "own_g1_050": [
        ("sequence", {"start": (30, 60), "step": 1, "n": 5, "missing": (2, 4)}),
        ("sequence", {"start": (70, 90), "step": 10, "n": 4, "missing": (1, 3)}),
        ("compare", {"a": (21, 99), "b": (21, 99)}),
        ("choice", {"stem": "和 58 相邻的两个数是（ ）。", "correct": "57 和 59", "distractors": ["56 和 58", "59 和 60", "57 和 58"], "rule": "和 58 相邻的数是比 58 小 1 的 57 和比 58 大 1 的 59。"}),
    ],
    "own_g1_051": [
        ("compare", {"a": (21, 99), "b": (21, 99)}),
        ("compare", {"a": (21, 99), "b": (21, 99)}),
        ("choice_compare", {"a": (21, 99), "b": (21, 99)}),
        ("sequence", {"start": (40, 70), "step": 1, "n": 4, "missing": (1, 3)}),
    ],
    "own_g1_052": [
        ("arith", {"a": [10, 20, 30, 40, 50, 60, 70, 80, 90], "b": (1, 9), "op": "+"}),
        ("arith", {"a": (11, 99), "b": (1, 9), "op": "-", "constraint": "b_is_ones"}),
        ("arith", {"a": (11, 99), "b": [10, 20, 30, 40, 50, 60, 70, 80], "op": "-", "constraint": "b_is_tens"}),
        ("word", {"tpl": "add_big", "a": [10, 20, 30, 40, 50], "b": (1, 9), "max_sum": 99}),
    ],
    "own_g1_053": [
        ("choice", {"stem": "1 元等于（ ）角。", "correct": 10, "distractors": [5, 20, 100], "rule": "1 元等于 10 角。"}),
        ("choice", {"stem": "1 角等于（ ）分。", "correct": 10, "distractors": [5, 20, 100], "rule": "1 角等于 10 分。"}),
        ("choice", {"stem": "人民币的单位有（ ）。", "correct": "元、角、分", "distractors": ["时、分、秒", "米、厘米", "个、十、百"], "rule": "人民币的单位是元、角、分。"}),
        ("money_sum", {"coins": [(5, 1), (1, 2)], "unit": "角"}),
    ],
    "own_g1_054": [
        ("money_convert", {"value": 1, "from": "元", "to": "角"}),
        ("money_convert", {"value": 1, "from": "角", "to": "分"}),
        ("money_convert", {"value": (2, 9), "from": "元", "to": "角"}),
        ("money_convert", {"value": [10, 20, 30, 40, 50, 60, 70, 80, 90], "from": "角", "to": "元"}),
    ],
    "own_g1_055": [
        ("money_sum", {"coins": [(1, 2), (5, 1)], "unit": "元"}),
        ("money_sum", {"coins": [(10, 1), (5, 2)], "unit": "角"}),
        ("word", {"tpl": "sub_big", "a": (10, 20), "b": (1, 9)}),
        ("money_convert", {"value": (2, 5), "from": "元", "to": "分"}),
    ],
    "own_g1_056": [
        ("arith", {"a": [10, 20, 30, 40, 50, 60, 70, 80, 90], "b": [10, 20, 30, 40, 50], "op": "+", "max_sum": 100}),
        ("arith", {"a": [20, 30, 40, 50, 60, 70, 80, 90], "b": [10, 20, 30, 40, 50], "op": "-", "min_result": 0}),
        ("word", {"tpl": "add_big", "a": [10, 20, 30, 40, 50], "b": [10, 20, 30, 40, 50], "max_sum": 100}),
        ("missing", {"op": "+", "a": [10, 20, 30, 40, 50], "b": [10, 20, 30], "missing": "b"}),
    ],
    "own_g1_057": [
        ("arith", {"a": (21, 99), "b": (1, 9), "op": "+", "constraint": "no_carry"}),
        ("arith", {"a": (21, 99), "b": [10, 20, 30, 40, 50, 60, 70], "op": "+", "max_sum": 99}),
        ("word", {"tpl": "add_big", "a": (21, 89), "b": (1, 9), "constraint": "no_carry"}),
        ("missing", {"op": "+", "a": (21, 89), "b": (1, 9), "missing": "b", "constraint": "no_carry"}),
    ],
    "own_g1_058": [
        ("arith", {"a": (21, 99), "b": (1, 9), "op": "+", "constraint": "carry"}),
        ("arith", {"a": (21, 99), "b": (1, 9), "op": "+", "constraint": "carry"}),
        ("word", {"tpl": "add_big", "a": (21, 89), "b": (2, 9), "constraint": "carry"}),
        ("compare", {"a": (21, 99), "b": (21, 99)}),
    ],
    "own_g1_059": [
        ("arith", {"a": (21, 99), "b": (1, 9), "op": "-", "constraint": "no_borrow"}),
        ("arith", {"a": (21, 99), "b": [10, 20, 30, 40, 50, 60, 70], "op": "-", "min_result": 0}),
        ("word", {"tpl": "sub_big", "a": (21, 99), "b": (1, 9), "constraint": "no_borrow"}),
        ("missing", {"op": "-", "a": (21, 99), "b": (1, 9), "missing": "b", "constraint": "no_borrow"}),
    ],
    "own_g1_060": [
        ("arith", {"a": (21, 99), "b": (1, 9), "op": "-", "constraint": "borrow"}),
        ("arith", {"a": (21, 99), "b": (1, 9), "op": "-", "constraint": "borrow"}),
        ("word", {"tpl": "sub_big", "a": (21, 99), "b": (2, 9), "constraint": "borrow"}),
        ("compare", {"a": (11, 99), "b": (11, 99)}),
    ],
    "own_g1_061": [
        ("paren", {"form": "a-(b+c)", "a": [30, 40, 50, 60, 70, 80, 90], "b": (5, 15), "c": (2, 9)}),
        ("paren", {"form": "a-(b-c)", "a": [30, 40, 50, 60], "b": (5, 9), "c": (1, 4)}),
        ("word", {"tpl": "paren", "a": (30, 60), "b": (5, 15), "c": (2, 9)}),
        ("paren", {"form": "a-(b+c)", "a": [40, 50, 60, 70], "b": (6, 12), "c": (3, 8)}),
    ],
    "own_g1_062": [
        ("arith3", {"a": (20, 60), "b": (10, 30), "c": (5, 20), "ops": "++", "max_result": 99}),
        ("arith3", {"a": (40, 90), "b": (10, 30), "c": (5, 20), "ops": "--", "min_result": 0}),
        ("arith3", {"a": (30, 80), "b": (10, 25), "c": (5, 20), "ops": "+-", "max_result": 99, "min_result": 0}),
        ("word", {"tpl": "add_big", "a": (20, 60), "b": (10, 30), "max_sum": 99}),
    ],
    "own_g1_063": [
        ("pattern", {"cycle": ["○", "△"], "shown": 6}),
        ("pattern", {"cycle": ["□", "○", "△"], "shown": 7}),
        ("pattern", {"cycle": ["○", "○", "△"], "shown": 8}),
        ("choice_pattern", {"cycle": ["△", "□"], "shown": 5}),
    ],
    "own_g1_064": [
        ("sequence", {"start": (1, 10), "step": (2, 5), "n": 5, "missing": (2, 4)}),
        ("sequence", {"start": (20, 50), "step": (5, 10), "n": 4, "missing": (1, 3)}),
        ("sequence", {"start": (90, 99), "step": -2, "n": 4, "missing": (1, 3)}),
        ("choice_sequence", {"start": (5, 20), "step": (2, 3), "n": 4, "missing": 3}),
    ],
    "own_g1_065": [
        ("pattern", {"cycle": ["○", "△", "□"], "shown": 7}),
        ("sequence", {"start": (10, 30), "step": (3, 5), "n": 4, "missing": 2}),
        ("choice_pattern", {"cycle": ["○", "△"], "shown": 6}),
        ("choice_sequence", {"start": (15, 40), "step": (2, 4), "n": 4, "missing": 3}),
    ],
}

SPECS = {**SPECS_SHANG, **SPECS_XIA}

# ---------------------------------------------------------------------------
# 分发器与主流程
# ---------------------------------------------------------------------------

def q_pos(point_id, rng, p):
    """位置选择题：题干场景决定答案（上/下、前/后、左/右二选一）。"""
    stem, ans = POSITION_SCENES[p["group"]][p["idx"]]
    others = {"up_down": ["上", "下"], "front_back": ["前", "后"], "left_right": ["左", "右"]}[p["group"]]
    options, correct = make_options(rng, ans, [x for x in others if x != ans])
    return {"point_id": point_id, "kind": "choice",
            "stem": stem, "options": options, "answer": ans,
            "verify": {"kind": "choice", "options": options, "correct": correct,
                       "rule": "根据场景中物体的相对位置判断。"}}


BUILDERS = {
    "arith": q_arith,
    "arith3": q_arith3,
    "paren": q_arith_paren,
    "missing": q_missing,
    "compare": lambda pid, rng, p: q_compare(pid, rng, p, as_choice=False),
    "choice_compare": lambda pid, rng, p: q_compare(pid, rng, p, as_choice=True),
    "count": q_count,
    "choice": q_choice,
    "choice_count": q_choice_count_gen,
    "clock": lambda pid, rng, p: q_clock(pid, rng, p, as_choice=False),
    "choice_clock": lambda pid, rng, p: q_clock(pid, rng, p, as_choice=True),
    "sequence": lambda pid, rng, p: q_sequence(pid, rng, p, as_choice=False),
    "choice_sequence": lambda pid, rng, p: q_sequence(pid, rng, p, as_choice=True),
    "place": q_place,
    "read": q_read,
    "write": q_write,
    "money_sum": q_money_sum,
    "money_convert": q_money_convert,
    "money_exchange": q_money_exchange,
    "classify": q_classify,
    "pattern": lambda pid, rng, p: q_pattern(pid, rng, p, as_choice=False),
    "choice_pattern": lambda pid, rng, p: q_pattern(pid, rng, p, as_choice=True),
    "ordinal": q_ordinal,
    "word": q_word,
    "pos": q_pos,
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
        q["id"] = f"own_g1_q{i:03d}"

    def order_q(q):
        d = {"id": q["id"], "point_id": q["point_id"], "kind": q["kind"], "stem": q["stem"]}
        if "options" in q:
            d["options"] = q["options"]
        d["answer"] = q["answer"]
        d["verify"] = q["verify"]
        return d

    questions = [order_q(q) for q in questions]
    with open(OWN_DIR / "own-grade1-points.json", "w", encoding="utf-8") as f:
        json.dump(points, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(OWN_DIR / "own-grade1-questions.json", "w", encoding="utf-8") as f:
        json.dump(questions, f, ensure_ascii=False, indent=2)
        f.write("\n")
    n_shang = sum(1 for p in points if p["volume"] == "上")
    n_xia = sum(1 for p in points if p["volume"] == "下")
    n_edges = sum(len(p["prerequisites"]) for p in points)
    print(f"知识点：{len(points)} 个（上 {n_shang} / 下 {n_xia}）")
    print(f"先修边：{n_edges} 条")
    print(f"题目：{len(questions)} 道")
    print(f"写入：{OWN_DIR / 'own-grade1-points.json'}")
    print(f"写入：{OWN_DIR / 'own-grade1-questions.json'}")


if __name__ == "__main__":
    main()
