#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
开窍自有题库（2 年级）生成器。

依据：人教版小学数学 2 年级上下册公开课标单元目录（2012 版，与开窍现行课堂
目录一致）＋原创/程序生成。全部文字、题干、答案均为本脚本原创编写或由本脚本
按规则程序生成；不含任何第三方题库、知识图谱数据。

用法：
    python3 generate-own-grade2.py --volume shang   # 只生成上册（先行批）
    python3 generate-own-grade2.py --volume all     # 生成上下册（完整批）
输出：../own-grade2-points.json、../own-grade2-questions.json（相对本脚本所在目录的父目录）
生成是确定性的：同一版本脚本＋同一参数，输出完全相同（随机数种子由知识点编号派生）。
验算：生成后必须用 verify-own-grade2.py 独立验算，100% 通过才算完成。
"""
import argparse
import ast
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
    # ---- 长度单位 ----
    {"id": "own_g2_001", "name": "认识厘米", "grade": 2, "volume": "上", "unit": "长度单位",
     "description": "认识长度单位厘米，知道小指甲盖的宽度大约是 1 厘米，会用直尺量出物体的长度大约是几厘米。",
     "prerequisites": []},
    {"id": "own_g2_002", "name": "认识米", "grade": 2, "volume": "上", "unit": "长度单位",
     "description": "认识长度单位米，知道 1 米大约有多长，米是比厘米大的长度单位。",
     "prerequisites": ["own_g2_001"]},
    {"id": "own_g2_003", "name": "米和厘米的换算", "grade": 2, "volume": "上", "unit": "长度单位",
     "description": "知道 1 米等于 100 厘米，会在米和厘米之间换算。",
     "prerequisites": ["own_g2_002"]},
    {"id": "own_g2_004", "name": "量长度", "grade": 2, "volume": "上", "unit": "长度单位",
     "description": "会用直尺量线段和物体的长度，量的时候做到从 0 刻度量起。",
     "prerequisites": ["own_g2_001"]},
    {"id": "own_g2_005", "name": "认识线段", "grade": 2, "volume": "上", "unit": "长度单位",
     "description": "认识线段，知道线段是直的、有两个端点，可以量出长度。",
     "prerequisites": ["own_g2_004"]},
    # ---- 100 以内的加法和减法（二） ----
    {"id": "own_g2_006", "name": "两位数加两位数（不进位）", "grade": 2, "volume": "上", "unit": "100 以内的加法和减法（二）",
     "description": "会算两位数加两位数（不进位），相同数位对齐，从个位加起。",
     "prerequisites": ["own_g2_005"]},
    {"id": "own_g2_007", "name": "两位数加两位数（进位）", "grade": 2, "volume": "上", "unit": "100 以内的加法和减法（二）",
     "description": "会算两位数加两位数（进位），个位满十向十位进一。",
     "prerequisites": ["own_g2_006"]},
    {"id": "own_g2_008", "name": "两位数减两位数（不退位）", "grade": 2, "volume": "上", "unit": "100 以内的加法和减法（二）",
     "description": "会算两位数减两位数（不退位），相同数位对齐，从个位减起。",
     "prerequisites": ["own_g2_006"]},
    {"id": "own_g2_009", "name": "两位数减两位数（退位）", "grade": 2, "volume": "上", "unit": "100 以内的加法和减法（二）",
     "description": "会算两位数减两位数（退位），个位不够减时从十位退一当十。",
     "prerequisites": ["own_g2_008", "own_g2_007"]},
    {"id": "own_g2_010", "name": "连加", "grade": 2, "volume": "上", "unit": "100 以内的加法和减法（二）",
     "description": "会算三个两位数连加，按从左往右的顺序一步一步算。",
     "prerequisites": ["own_g2_007"]},
    {"id": "own_g2_011", "name": "连减", "grade": 2, "volume": "上", "unit": "100 以内的加法和减法（二）",
     "description": "会算三个数连减，按从左往右的顺序一步一步算。",
     "prerequisites": ["own_g2_009"]},
    {"id": "own_g2_012", "name": "加减混合", "grade": 2, "volume": "上", "unit": "100 以内的加法和减法（二）",
     "description": "会算加减混合算式，按从左往右的顺序算。",
     "prerequisites": ["own_g2_010", "own_g2_011"]},
    # ---- 角的初步认识 ----
    {"id": "own_g2_013", "name": "认识角", "grade": 2, "volume": "上", "unit": "角的初步认识",
     "description": "认识角，知道角有一个顶点和两条边，会从实物和图形中找出角。",
     "prerequisites": ["own_g2_012"]},
    {"id": "own_g2_014", "name": "认识直角", "grade": 2, "volume": "上", "unit": "角的初步认识",
     "description": "认识直角，知道直角是 90 度，会用三角尺判断一个角是不是直角。",
     "prerequisites": ["own_g2_013"]},
    {"id": "own_g2_015", "name": "认识锐角", "grade": 2, "volume": "上", "unit": "角的初步认识",
     "description": "认识锐角，知道锐角比直角小，会判断一个角是不是锐角。",
     "prerequisites": ["own_g2_014"]},
    {"id": "own_g2_016", "name": "认识钝角", "grade": 2, "volume": "上", "unit": "角的初步认识",
     "description": "认识钝角，知道钝角比直角大，会判断一个角是不是钝角。",
     "prerequisites": ["own_g2_014"]},
    # ---- 表内乘法（一） ----
    {"id": "own_g2_017", "name": "乘法的含义", "grade": 2, "volume": "上", "unit": "表内乘法（一）",
     "description": "理解乘法的含义是求几个相同加数的和的简便运算，会把加法算式改写成乘法算式。",
     "prerequisites": ["own_g2_012"]},
    {"id": "own_g2_018", "name": "2 的乘法口诀", "grade": 2, "volume": "上", "unit": "表内乘法（一）",
     "description": "会背 2 的乘法口诀，会用口诀算 2 的乘法。",
     "prerequisites": ["own_g2_017"]},
    {"id": "own_g2_019", "name": "3 的乘法口诀", "grade": 2, "volume": "上", "unit": "表内乘法（一）",
     "description": "会背 3 的乘法口诀，会用口诀算 3 的乘法。",
     "prerequisites": ["own_g2_018"]},
    {"id": "own_g2_020", "name": "4 的乘法口诀", "grade": 2, "volume": "上", "unit": "表内乘法（一）",
     "description": "会背 4 的乘法口诀，会用口诀算 4 的乘法。",
     "prerequisites": ["own_g2_019"]},
    {"id": "own_g2_021", "name": "5 的乘法口诀", "grade": 2, "volume": "上", "unit": "表内乘法（一）",
     "description": "会背 5 的乘法口诀，会用口诀算 5 的乘法。",
     "prerequisites": ["own_g2_020"]},
    {"id": "own_g2_022", "name": "6 的乘法口诀", "grade": 2, "volume": "上", "unit": "表内乘法（一）",
     "description": "会背 6 的乘法口诀，会用口诀算 6 的乘法。",
     "prerequisites": ["own_g2_021"]},
    {"id": "own_g2_023", "name": "乘加、乘减", "grade": 2, "volume": "上", "unit": "表内乘法（一）",
     "description": "会算乘加、乘减算式，先算乘法，再算加法或减法。",
     "prerequisites": ["own_g2_022"]},
    # ---- 观察物体（一） ----
    {"id": "own_g2_024", "name": "从不同方向观察物体", "grade": 2, "volume": "上", "unit": "观察物体（一）",
     "description": "知道从不同方向观察同一个物体，看到的形状可能不一样。",
     "prerequisites": ["own_g2_023"]},
    {"id": "own_g2_025", "name": "从前面、上面、左面观察", "grade": 2, "volume": "上", "unit": "观察物体（一）",
     "description": "会从前面、上面、左面观察物体，说出看到的形状。",
     "prerequisites": ["own_g2_024"]},
    {"id": "own_g2_026", "name": "观察立体图形", "grade": 2, "volume": "上", "unit": "观察物体（一）",
     "description": "会观察长方体、正方体、圆柱和球，说出从不同方向看到的形状。",
     "prerequisites": ["own_g2_025"]},
    # ---- 表内乘法（二） ----
    {"id": "own_g2_027", "name": "7 的乘法口诀", "grade": 2, "volume": "上", "unit": "表内乘法（二）",
     "description": "会背 7 的乘法口诀，会用口诀算 7 的乘法。",
     "prerequisites": ["own_g2_022"]},
    {"id": "own_g2_028", "name": "8 的乘法口诀", "grade": 2, "volume": "上", "unit": "表内乘法（二）",
     "description": "会背 8 的乘法口诀，会用口诀算 8 的乘法。",
     "prerequisites": ["own_g2_027"]},
    {"id": "own_g2_029", "name": "9 的乘法口诀", "grade": 2, "volume": "上", "unit": "表内乘法（二）",
     "description": "会背 9 的乘法口诀，会用口诀算 9 的乘法。",
     "prerequisites": ["own_g2_028"]},
    {"id": "own_g2_030", "name": "乘法口诀表", "grade": 2, "volume": "上", "unit": "表内乘法（二）",
     "description": "会背诵 1～9 的乘法口诀表，知道口诀之间的规律。",
     "prerequisites": ["own_g2_029"]},
    {"id": "own_g2_031", "name": "用乘法解决问题（倍数）", "grade": 2, "volume": "上", "unit": "表内乘法（二）",
     "description": "会用乘法解决求一个数的几倍是多少的实际问题。",
     "prerequisites": ["own_g2_030", "own_g2_023"]},
    # ---- 认识时间 ----
    {"id": "own_g2_032", "name": "认识钟面（几时几分）", "grade": 2, "volume": "上", "unit": "认识时间",
     "description": "认识钟面，知道分针走 1 小格是 1 分，走 1 大格是 5 分。",
     "prerequisites": ["own_g2_031"]},
    {"id": "own_g2_033", "name": "读时间与写时间", "grade": 2, "volume": "上", "unit": "认识时间",
     "description": "会读、会写几时几分，知道分针指着几就是几乘 5 分。",
     "prerequisites": ["own_g2_032"]},
    {"id": "own_g2_034", "name": "经过的时间", "grade": 2, "volume": "上", "unit": "认识时间",
     "description": "会算经过的时间，用结束时刻减去开始时刻。",
     "prerequisites": ["own_g2_033"]},
    {"id": "own_g2_035", "name": "1 时 = 60 分", "grade": 2, "volume": "上", "unit": "认识时间",
     "description": "知道 1 时等于 60 分，会换算时和分。",
     "prerequisites": ["own_g2_033"]},
    # ---- 数学广角——搭配（一） ----
    {"id": "own_g2_036", "name": "简单排列", "grade": 2, "volume": "上", "unit": "数学广角——搭配（一）",
     "description": "用 3 个不同数字组成两位数，按顺序做到不重复、不遗漏。",
     "prerequisites": ["own_g2_035"]},
    {"id": "own_g2_037", "name": "简单组合", "grade": 2, "volume": "上", "unit": "数学广角——搭配（一）",
     "description": "知道组合与顺序无关，会数出两两组合的种数。",
     "prerequisites": ["own_g2_036"]},
    {"id": "own_g2_038", "name": "搭配的应用", "grade": 2, "volume": "上", "unit": "数学广角——搭配（一）",
     "description": "会用排列与组合解决搭配穿衣、握手等实际问题。",
     "prerequisites": ["own_g2_036", "own_g2_037"]},
]

POINTS_XIA = [
    # ---- 数据收集整理 ----
    {"id": "own_g2_039", "name": "收集数据的方法", "grade": 2, "volume": "下", "unit": "数据收集整理",
     "description": "会用画“正”字等方法收集数据，知道调查要做到不重复、不遗漏。",
     "prerequisites": ["own_g2_038"]},
    {"id": "own_g2_040", "name": "统计表", "grade": 2, "volume": "下", "unit": "数据收集整理",
     "description": "会把收集到的数据填进统计表，会看统计表回答问题。",
     "prerequisites": ["own_g2_039"]},
    {"id": "own_g2_041", "name": "数据分析与应用", "grade": 2, "volume": "下", "unit": "数据收集整理",
     "description": "会根据统计表中的数据分析问题，并提出合理建议。",
     "prerequisites": ["own_g2_040"]},
    # ---- 表内除法（一） ----
    {"id": "own_g2_042", "name": "平均分", "grade": 2, "volume": "下", "unit": "表内除法（一）",
     "description": "理解平均分的含义是每份分得同样多，会用分一分的方法平均分。",
     "prerequisites": ["own_g2_041"]},
    {"id": "own_g2_043", "name": "除法的含义", "grade": 2, "volume": "下", "unit": "表内除法（一）",
     "description": "理解除法的含义是把一些东西平均分成几份或按每几个一份来分，会读、会写除法算式。",
     "prerequisites": ["own_g2_042"]},
    {"id": "own_g2_044", "name": "2～4 的乘法口诀求商", "grade": 2, "volume": "下", "unit": "表内除法（一）",
     "description": "会用 2～4 的乘法口诀求商，想乘法口诀算除法。",
     "prerequisites": ["own_g2_043", "own_g2_018"]},
    {"id": "own_g2_045", "name": "5、6 的乘法口诀求商", "grade": 2, "volume": "下", "unit": "表内除法（一）",
     "description": "会用 5、6 的乘法口诀求商。",
     "prerequisites": ["own_g2_044"]},
    {"id": "own_g2_046", "name": "用除法解决问题", "grade": 2, "volume": "下", "unit": "表内除法（一）",
     "description": "会用除法解决平均分和包含除的实际问题。",
     "prerequisites": ["own_g2_045"]},
    # ---- 图形的运动（一） ----
    {"id": "own_g2_047", "name": "认识轴对称图形", "grade": 2, "volume": "下", "unit": "图形的运动（一）",
     "description": "认识轴对称图形，知道对折后两边能完全重合的图形是轴对称图形。",
     "prerequisites": ["own_g2_046"]},
    {"id": "own_g2_048", "name": "平移", "grade": 2, "volume": "下", "unit": "图形的运动（一）",
     "description": "认识平移，知道平移是物体沿着直线运动，形状和大小都不变。",
     "prerequisites": ["own_g2_047"]},
    {"id": "own_g2_049", "name": "旋转", "grade": 2, "volume": "下", "unit": "图形的运动（一）",
     "description": "认识旋转，知道旋转是物体绕着一个点或一条轴转动，形状和大小都不变。",
     "prerequisites": ["own_g2_047"]},
    {"id": "own_g2_050", "name": "图形运动的综合", "grade": 2, "volume": "下", "unit": "图形的运动（一）",
     "description": "会区分平移和旋转现象，会判断一个图形经过平移或旋转后是什么样子。",
     "prerequisites": ["own_g2_048", "own_g2_049"]},
    # ---- 表内除法（二） ----
    {"id": "own_g2_051", "name": "7～9 的乘法口诀求商", "grade": 2, "volume": "下", "unit": "表内除法（二）",
     "description": "会用 7～9 的乘法口诀求商。",
     "prerequisites": ["own_g2_046", "own_g2_027"]},
    {"id": "own_g2_052", "name": "用除法解决问题（平均分与包含除）", "grade": 2, "volume": "下", "unit": "表内除法（二）",
     "description": "会区分平均分和包含除，用除法解决两类实际问题。",
     "prerequisites": ["own_g2_051"]},
    {"id": "own_g2_053", "name": "用除法解决问题（倍数关系）", "grade": 2, "volume": "下", "unit": "表内除法（二）",
     "description": "会用除法解决求一个数是另一个数的几倍的实际问题。",
     "prerequisites": ["own_g2_052", "own_g2_031"]},
    {"id": "own_g2_054", "name": "乘法与除法的关系", "grade": 2, "volume": "下", "unit": "表内除法（二）",
     "description": "知道乘法和除法是互逆运算，会用乘法口诀求商，也会用乘法验算除法。",
     "prerequisites": ["own_g2_051", "own_g2_030"]},
    # ---- 混合运算 ----
    {"id": "own_g2_055", "name": "同级运算", "grade": 2, "volume": "下", "unit": "混合运算",
     "description": "会算只有加减或只有乘除的同级运算，按从左往右的顺序算。",
     "prerequisites": ["own_g2_054"]},
    {"id": "own_g2_056", "name": "两级运算", "grade": 2, "volume": "下", "unit": "混合运算",
     "description": "会算乘加、乘减、除加、除减等两级运算，先算乘除，后算加减。",
     "prerequisites": ["own_g2_055", "own_g2_023"]},
    {"id": "own_g2_057", "name": "带小括号的混合运算", "grade": 2, "volume": "下", "unit": "混合运算",
     "description": "认识小括号，知道有小括号的算式要先算括号里面的。",
     "prerequisites": ["own_g2_056"]},
    {"id": "own_g2_058", "name": "混合运算的应用", "grade": 2, "volume": "下", "unit": "混合运算",
     "description": "会用两步计算解决简单的实际问题，列综合算式时注意运算顺序。",
     "prerequisites": ["own_g2_057"]},
    # ---- 有余数的除法 ----
    {"id": "own_g2_059", "name": "余数的含义", "grade": 2, "volume": "下", "unit": "有余数的除法",
     "description": "理解余数的含义，知道平均分后剩下的不够再分一份的数就是余数。",
     "prerequisites": ["own_g2_054"]},
    {"id": "own_g2_060", "name": "有余数的除法算式", "grade": 2, "volume": "下", "unit": "有余数的除法",
     "description": "会读、会写有余数的除法算式，知道商和余数各表示什么意思。",
     "prerequisites": ["own_g2_059"]},
    {"id": "own_g2_061", "name": "余数与除数的关系", "grade": 2, "volume": "下", "unit": "有余数的除法",
     "description": "知道余数一定要比除数小，试商时要注意余数小于除数。",
     "prerequisites": ["own_g2_060"]},
    {"id": "own_g2_062", "name": "试商", "grade": 2, "volume": "下", "unit": "有余数的除法",
     "description": "会用乘法口诀试商，算出有余数除法的商和余数。",
     "prerequisites": ["own_g2_061"]},
    {"id": "own_g2_063", "name": "解决问题（进一法、去尾法）", "grade": 2, "volume": "下", "unit": "有余数的除法",
     "description": "会根据实际情况决定商要加 1（进一法）还是舍去余数（去尾法）。",
     "prerequisites": ["own_g2_062"]},
    # ---- 万以内数的认识 ----
    {"id": "own_g2_064", "name": "1000 以内数的认识", "grade": 2, "volume": "下", "unit": "万以内数的认识",
     "description": "会数 1000 以内的数，知道 10 个一百是 1000。",
     "prerequisites": ["own_g2_063"]},
    {"id": "own_g2_065", "name": "1000 以内数的读写", "grade": 2, "volume": "下", "unit": "万以内数的认识",
     "description": "会读、会写 1000 以内的数，知道数位顺序表里的千位、百位、十位、个位。",
     "prerequisites": ["own_g2_064"]},
    {"id": "own_g2_066", "name": "万以内数的认识", "grade": 2, "volume": "下", "unit": "万以内数的认识",
     "description": "会数万以内的数，知道一万里面有 10 个一千。",
     "prerequisites": ["own_g2_065"]},
    {"id": "own_g2_067", "name": "万以内数的读写", "grade": 2, "volume": "下", "unit": "万以内数的认识",
     "description": "会读、会写万以内的数，读数时中间的 0 要读出来，末尾的 0 不读。",
     "prerequisites": ["own_g2_066"]},
    {"id": "own_g2_068", "name": "万以内数的大小比较", "grade": 2, "volume": "下", "unit": "万以内数的认识",
     "description": "会比较万以内数的大小，先比位数，位数相同比最高位。",
     "prerequisites": ["own_g2_067"]},
    {"id": "own_g2_069", "name": "近似数", "grade": 2, "volume": "下", "unit": "万以内数的认识",
     "description": "理解近似数的含义，会把一个数看成与它接近的整百、整千数。",
     "prerequisites": ["own_g2_068"]},
    {"id": "own_g2_070", "name": "整百、整千数加减法", "grade": 2, "volume": "下", "unit": "万以内数的认识",
     "description": "会算整百、整千数的加减法，几百加几百、几千加几千。",
     "prerequisites": ["own_g2_068"]},
    # ---- 克和千克 ----
    {"id": "own_g2_071", "name": "认识克", "grade": 2, "volume": "下", "unit": "克和千克",
     "description": "认识质量单位克，知道 1 枚 2 分硬币大约重 1 克。",
     "prerequisites": ["own_g2_070"]},
    {"id": "own_g2_072", "name": "认识千克", "grade": 2, "volume": "下", "unit": "克和千克",
     "description": "认识质量单位千克，知道 2 袋 500 克的盐大约重 1 千克。",
     "prerequisites": ["own_g2_071"]},
    {"id": "own_g2_073", "name": "克和千克的换算与应用", "grade": 2, "volume": "下", "unit": "克和千克",
     "description": "知道 1 千克等于 1000 克，会在克和千克之间换算，会解决质量的实际问题。",
     "prerequisites": ["own_g2_072"]},
    # ---- 数学广角——推理 ----
    {"id": "own_g2_074", "name": "简单推理（一）", "grade": 2, "volume": "下", "unit": "数学广角——推理",
     "description": "会根据已知条件推理，排除不可能的情况，找到答案。",
     "prerequisites": ["own_g2_073"]},
    {"id": "own_g2_075", "name": "简单推理（二）", "grade": 2, "volume": "下", "unit": "数学广角——推理",
     "description": "会用列表、连线的方法推理三个人或三种物品的对应关系。",
     "prerequisites": ["own_g2_074"]},
    {"id": "own_g2_076", "name": "推理的应用", "grade": 2, "volume": "下", "unit": "数学广角——推理",
     "description": "会用推理解决简单的实际问题，并把推理过程说清楚。",
     "prerequisites": ["own_g2_074", "own_g2_075"]},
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

WORD_TEMPLATES_SUB3 = [
    "小明有 {a} 个苹果，第一天吃了 {b} 个，第二天吃了 {c} 个，还剩几个苹果？",
    "一本书有 {a} 页，小红第一天看了 {b} 页，第二天看了 {c} 页，还剩几页没看？",
    "妈妈买了 {a} 个鸡蛋，做早饭用去 {b} 个，做午饭用去 {c} 个，还剩几个鸡蛋？",
]
WORD_TEMPLATES_MULT = [
    "每排有 {a} 个座位，{b} 排一共有几个座位？",
    "每个花瓶里插 {a} 朵花，{b} 个花瓶一共插几朵花？",
    "小明每天读 {a} 页书，{b} 天一共读几页书？",
    "一盒铅笔有 {a} 支，{b} 盒一共有几支铅笔？",
    "每辆车坐 {a} 个人，{b} 辆车一共坐几个人？",
    "一个文具盒 {a} 元，买 {b} 个一共要几元？",
]
WORD_TEMPLATES_DIV = [
    "把 {a} 个苹果平均分给 {b} 个小朋友，每个小朋友分几个苹果？",
    "有 {a} 支铅笔，每 {b} 支装一盒，可以装几盒？",
    "一共有 {a} 个气球，平均分给 {b} 个小朋友，每个小朋友分几个气球？",
    "老师把 {a} 本书平均分给 {b} 个小组，每个小组分几本？",
]
WORD_TEMPLATES_TIMES = [
    "小红有 {a} 个苹果，小明的是小红的 {b} 倍，小明有几个苹果？",
    "一棵小树高 {a} 米，大树的高是小树的 {b} 倍，大树高几米？",
    "小刚做了 {a} 朵花，小丽做的是小刚的 {b} 倍，小丽做了几朵花？",
    "一个足球 {a} 元，一个篮球的价格是足球的 {b} 倍，一个篮球几元？",
]
WORD_TEMPLATES_DIV_TIMES = [
    "小红有 {a} 个苹果，小明有 {b} 个，小红的是小明的几倍？",
    "一棵大树高 {a} 米，一棵小树高 {b} 米，大树是小树的几倍？",
    "小刚做了 {a} 朵花，小丽做了 {b} 朵，小刚做的是小丽的几倍？",
]
WORD_TEMPLATES_REM = [
    "有 {a} 个苹果，每 {b} 个装一盒，可以装几盒？",
    "一共有 {a} 支铅笔，每 {b} 支捆一捆，可以捆几捆？",
    "老师有 {a} 本书，每 {b} 本发给一个小组，可以发给几个小组？",
]
WORD_TEMPLATES_REM_UP = [
    "一共有 {a} 个人，每辆车坐 {b} 个人，需要几辆车？",
    "有 {a} 个苹果，每 {b} 个装一盒，至少需要几个盒子？",
    "一共有 {a} 名同学，每 {b} 人一组，至少需要分几组？",
]
WORD_TEMPLATES_MULT_ADD = [
    "每排有 {a} 个座位，{b} 排坐满后又来了 {c} 个人，一共有几个人？",
    "小明买了 {b} 盒铅笔，每盒 {a} 支，又买了 {c} 支散装铅笔，一共有几支铅笔？",
]
WORD_TEMPLATES_MULT_SUB = [
    "小明买了 {b} 盒铅笔，每盒 {a} 支，用了 {c} 支，还剩几支？",
    "一共有 {b} 排座位，每排 {a} 个，已经坐了 {c} 个人，还剩几个空座位？",
]
WORD_TEMPLATES_LEN_ADD = [
    "一根绳子长 {a} 厘米，又接上 {b} 厘米，现在一共长几厘米？",
    "小明身高 {a} 厘米，一年后长高了 {b} 厘米，现在身高几厘米？",
]
WORD_TEMPLATES_LEN_SUB = [
    "一根绳子长 {a} 厘米，剪去 {b} 厘米，还剩几厘米？",
    "一根铁丝长 {a} 厘米，用去 {b} 厘米，还剩几厘米？",
]
WORD_TEMPLATES_MASS_ADD = [
    "一袋大米重 {a} 千克，又买了一袋 {b} 千克，两袋一共重几千克？",
    "妈妈买了 {a} 克糖，又买了 {b} 克，一共买了几克糖？",
]
WORD_TEMPLATES_MASS_SUB = [
    "一袋面粉重 {a} 千克，用去 {b} 千克，还剩几千克？",
    "一袋糖重 {a} 克，吃了 {b} 克，还剩几克糖？",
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
    "len_add": (WORD_TEMPLATES_LEN_ADD, "+"),
    "len_sub": (WORD_TEMPLATES_LEN_SUB, "-"),
    "mass_add": (WORD_TEMPLATES_MASS_ADD, "+"),
    "mass_sub": (WORD_TEMPLATES_MASS_SUB, "-"),
}


def _eval(expr: str) -> int:
    """求值小算式：只允许整数、+ - * /、括号；除法必须整除，否则报错。"""
    node = ast.parse(expr, mode="eval").body

    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, int) and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, ast.BinOp):
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Add):
                return a + b
            if isinstance(n.op, ast.Sub):
                return a - b
            if isinstance(n.op, ast.Mult):
                return a * b
            if isinstance(n.op, ast.Div):
                if b == 0 or a % b != 0:
                    raise ValueError(f"除法不整除：{expr}")
                return a // b
        raise ValueError(f"算式含不支持的节点：{expr}")

    return ev(node)


def _op_sym(op: str) -> str:
    """算符的中文课本题干写法：乘写 ×，除写 ÷。"""
    return {"+": "+", "-": "-", "*": "×", "/": "÷"}.get(op, op)


def _fmt_expr(expr: str) -> str:
    """把 ASCII 算式格式化成中文课本题干（全角括号、× ÷、运算符两侧留空）。"""
    out = []
    for ch in expr:
        if ch == "(":
            out.append("（")
        elif ch == ")":
            out.append("）")
        elif ch in "+-*/":
            out.append(f" {_op_sym(ch)} ")
        else:
            out.append(ch)
    return "".join(out)


def num_to_zh(n: int) -> str:
    """0～10000 的阿拉伯数字转中文读法（生成题干用；验算脚本有独立实现）。"""
    if not (0 <= n <= 10000):
        raise ValueError(f"num_to_zh 超出范围：{n}")
    if n == 0:
        return "零"
    if n == 10000:
        return "一万"
    d = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九"]
    thousands, hundreds = n // 1000, (n // 100) % 10
    tens, ones = (n // 10) % 10, n % 10
    out = ""
    if thousands:
        out += d[thousands] + "千"
    if hundreds:
        out += d[hundreds] + "百"
    elif thousands and (tens or ones):
        out += "零"
    if tens:
        out += "十" if (tens == 1 and not out) else d[tens] + "十"
    elif hundreds and ones:
        out += "零"
    if ones:
        out += d[ones]
    return out
def fmt_time(hour: int, minute: int) -> str:
    """钟面时间转文字：整时为“3时”，半时为“3时半”。"""
    if minute == 0:
        return f"{hour}时"
    if minute == 30:
        return f"{hour}时半"
    return f"{hour}时{minute}分"


def _check_arith_constraints(a, b, op, p):
    """按约束检查一对运算数是否可用；返回 True/False。

    两位数通用：no_carry/carry/no_borrow/borrow 同时看个位与十位，
    一位数与两位数 b 都适用；乘法看积、除法要求整除。
    """
    if op == "+":
        total = a + b
        if "max_sum" in p and total > p["max_sum"]:
            return False
        if "min_sum" in p and total < p["min_sum"]:
            return False
        if "max_result" in p and total > p["max_result"]:
            return False
        if "min_result" in p and total < p["min_result"]:
            return False
        c = p.get("constraint")
        if c == "no_carry":
            if (a % 10) + (b % 10) > 9:
                return False
            if (a // 10) + (b // 10) > 9:
                return False
        elif c == "carry":
            if (a % 10) + (b % 10) < 10:
                return False
        elif c == "b_is_ones":
            if b != a % 10:
                return False
        elif c == "b_is_tens":
            if b % 10 != 0 or b >= a:
                return False
    elif op == "-":
        if a < b:
            return False
        result = a - b
        if "max_result" in p and result > p["max_result"]:
            return False
        if "min_result" in p and result < p["min_result"]:
            return False
        c = p.get("constraint")
        if c == "no_borrow":
            if (a % 10) < (b % 10):
                return False
        elif c == "borrow":
            if (a % 10) >= (b % 10):
                return False
    elif op == "*":
        result = a * b
        if "max_result" in p and result > p["max_result"]:
            return False
        if "min_result" in p and result < p["min_result"]:
            return False
    elif op == "/":
        if b == 0 or a % b != 0:
            return False
        result = a // b
        if "max_result" in p and result > p["max_result"]:
            return False
        if "min_result" in p and result < p["min_result"]:
            return False
    return True
def _sample_pair(rng, p):
    """按参数采样一对运算数（a, b, op），满足全部约束；最多试 500 次。

    除法按 (除数 b, 商 k) 采样，被除数 a = b × k，保证整除。
    """
    op = p["op"]
    if op == "/":
        for _ in range(500):
            b = sample(rng, p["b"])
            k = sample(rng, p["k"])
            a = b * k
            if _check_arith_constraints(a, b, op, p):
                return a, b
        raise ValueError(f"无法采样满足约束的除法运算数：{p}")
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
    """加减乘除填空：题干为算式，答案为得数；verify 存算式文本。"""
    op = p["op"]
    a, b = _sample_pair(rng, p)
    if op == "+":
        ans = a + b
    elif op == "-":
        ans = a - b
    elif op == "*":
        ans = a * b
    else:
        ans = a // b
    unit = p.get("unit")
    if unit:
        stem = f"{a} {unit} {_op_sym(op)} {b} {unit} = （ ）{unit}"
    else:
        stem = f"{a} {_op_sym(op)} {b} = （ ）"
    return {"point_id": point_id, "kind": "arith",
            "stem": stem, "answer": ans,
            "verify": {"kind": "arith", "expr": f"{a}{op}{b}"}}
def q_arith3(point_id, rng, p):
    """三数运算：同级（++ / -- / ** / //）或两级（*+ / *- / /+ / -），
    按运算优先级求值；除法必须整除；纯加减时中间结果不为负。"""
    ops = p["ops"]
    for _ in range(500):
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        c = sample(rng, p["c"])
        expr = f"{a}{ops[0]}{b}{ops[1]}{c}"
        try:
            ans = _eval(expr)
        except Exception:
            continue
        if "max_result" in p and ans > p["max_result"]:
            continue
        if "min_result" in p and ans < p["min_result"]:
            continue
        if "*" not in ops and "/" not in ops:
            v1 = _eval(f"{a}{ops[0]}{b}")
            if v1 < 0:
                continue
        stem = f"{a} {_op_sym(ops[0])} {b} {_op_sym(ops[1])} {c} = （ ）"
        return {"point_id": point_id, "kind": "arith",
                "stem": stem, "answer": ans,
                "verify": {"kind": "arith", "expr": expr}}
    raise ValueError(f"无法采样满足约束的三数运算：{p}")
def q_arith_paren(point_id, rng, p):
    """带小括号的算式：先算括号里面的；支持 (a+b)*c、(a-b)*c 新形式。"""
    form = p["form"]
    for _ in range(500):
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        c = sample(rng, p["c"])
        if form == "a-(b+c)":
            if a <= b + c:
                continue
            expr = f"{a}-({b}+{c})"
        elif form == "a-(b-c)":
            if b <= c or a <= b - c:
                continue
            expr = f"{a}-({b}-{c})"
        elif form == "(a+b)*c":
            expr = f"({a}+{b})*{c}"
        elif form == "(a-b)*c":
            if a <= b:
                continue
            expr = f"({a}-{b})*{c}"
        else:
            raise ValueError(f"未知括号形式：{form}")
        try:
            ans = _eval(expr)
        except Exception:
            continue
        if "max_result" in p and ans > p["max_result"]:
            continue
        if "min_result" in p and ans < p["min_result"]:
            continue
        return {"point_id": point_id, "kind": "arith",
                "stem": f"{_fmt_expr(expr)} = （ ）",
                "answer": ans, "verify": {"kind": "arith", "expr": expr}}
    raise ValueError(f"无法采样满足约束的括号算式：{p}")
def q_missing(point_id, rng, p):
    """求未知数：采样两个运算数算出得数，把其中一个挖空。
    加减按两位数约束采样；乘法采样 a、b；除法按 (除数 b, 商 total) 采样。"""
    op = p["op"]
    missing = p["missing"]
    for _ in range(500):
        if op in ("+", "-"):
            a = sample(rng, p["a"])
            b = sample(rng, p["b"])
            if not _check_arith_constraints(a, b, op, p):
                continue
            total = a + b if op == "+" else a - b
            if "max_sum" in p and total > p["max_sum"]:
                continue
            if "min_sum" in p and total < p["min_sum"]:
                continue
            if missing == "a":
                ans, stem = a, f"（ ） {_op_sym(op)} {b} = {total}"
            elif missing == "b":
                ans, stem = b, f"{a} {_op_sym(op)} （ ） = {total}"
            else:
                ans, stem = total, f"{a} {_op_sym(op)} {b} = （ ）"
        elif op == "*":
            a = sample(rng, p["a"])
            b = sample(rng, p["b"])
            total = a * b
            if "max_result" in p and total > p["max_result"]:
                continue
            if "min_result" in p and total < p["min_result"]:
                continue
            if missing == "a":
                ans, stem = a, f"（ ） × {b} = {total}"
            elif missing == "b":
                ans, stem = b, f"{a} × （ ） = {total}"
            else:
                ans, stem = total, f"{a} × {b} = （ ）"
        elif op == "/":
            b = sample(rng, p["b"])
            total = sample(rng, p["total"])
            a = total * b
            if "max_result" in p and total > p["max_result"]:
                continue
            if missing == "a":
                ans, stem = a, f"（ ） ÷ {b} = {total}"
            elif missing == "b":
                ans, stem = b, f"{a} ÷ （ ） = {total}"
            else:
                ans, stem = total, f"{a} ÷ {b} = （ ）"
        else:
            raise ValueError(f"未知求未知数运算符：{op}")
        return {"point_id": point_id, "kind": "arith_missing",
                "stem": stem, "answer": ans,
                "verify": {"kind": "arith_missing", "a": a, "b": b,
                           "total": total, "op": op, "missing": missing}}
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
    """位值：几千几百几十几个一合起来是多少；万以内数的数位（千/百/十/个）。"""
    ask = p["ask"]
    if ask == "value":
        if "thousands" in p or "hundreds" in p:
            th = sample(rng, p["thousands"]) if "thousands" in p else 0
            hu = sample(rng, p["hundreds"]) if "hundreds" in p else 0
            te = sample(rng, p["tens"]) if "tens" in p else 0
            on = sample(rng, p["ones"]) if "ones" in p else 0
            parts = []
            if th:
                parts.append(f"{th} 个千")
            if hu:
                parts.append(f"{hu} 个百")
            if te:
                parts.append(f"{te} 个十")
            if on:
                parts.append(f"{on} 个一")
            ans = th * 1000 + hu * 100 + te * 10 + on
            stem = "和".join(parts) + "合起来是（ ）。"
            return {"point_id": point_id, "kind": "place",
                    "stem": stem, "answer": ans,
                    "verify": {"kind": "place", "thousands": th, "hundreds": hu,
                               "tens": te, "ones": on, "ask": "value"}}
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
    if ask == "thousands":
        ans = num // 1000
        stem = f"{num} 里面有（ ）个千。"
    elif ask == "hundreds":
        ans = num // 100
        stem = f"{num} 里面有（ ）个百。"
    elif ask == "tens":
        ans = (num // 10) % 10
        stem = f"{num} 的十位上是（ ）。"
    else:
        ans = num % 10
        stem = f"{num} 的个位上是（ ）。"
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
    """应用题：题干是文字叙述，验算依据是背后的算式。
    表达式类（add3/mix/sub3/paren/mult/div/times/div_times/mult_add/
    mult_sub）返回 kind=arith＋expr；余数类返回 div_quot（去尾）或
    div_ceil（进一）；其余两数应用题走 WORD_BANK 通用路径。"""
    tpl = p["tpl"]
    if tpl in ("add3", "mix"):
        for _ in range(500):
            a = sample(rng, p["a"])
            b = sample(rng, p["b"])
            c = sample(rng, p["c"])
            expr = f"{a}+{b}+{c}" if tpl == "add3" else f"{a}+{b}-{c}"
            try:
                ans = _eval(expr)
            except Exception:
                continue
            if ans < 0:
                continue
            if "max_sum" in p and a + b + c > p["max_sum"]:
                continue
            if "max_result" in p and ans > p["max_result"]:
                continue
            if "min_result" in p and ans < p["min_result"]:
                continue
            templates = WORD_TEMPLATES_ADD3 if tpl == "add3" else WORD_TEMPLATES_MIX
            stem = rng.choice(templates).format(a=a, b=b, c=c)
            return {"point_id": point_id, "kind": "arith",
                    "stem": stem, "answer": ans,
                    "verify": {"kind": "arith", "expr": expr}}
        raise ValueError(f"无法采样三数应用题：{p}")
    if tpl == "sub3":
        for _ in range(500):
            a = sample(rng, p["a"])
            b = sample(rng, p["b"])
            c = sample(rng, p["c"])
            if a - b - c < 0:
                continue
            stem = rng.choice(WORD_TEMPLATES_SUB3).format(a=a, b=b, c=c)
            return {"point_id": point_id, "kind": "arith",
                    "stem": stem, "answer": a - b - c,
                    "verify": {"kind": "arith", "expr": f"{a}-{b}-{c}"}}
        raise ValueError(f"无法采样连减应用题：{p}")
    if tpl == "paren":
        for _ in range(500):
            a = sample(rng, p["a"])
            b = sample(rng, p["b"])
            c = sample(rng, p["c"])
            if b + c >= a:
                continue
            stem = rng.choice(WORD_TEMPLATES_PAREN).format(a=a, b=b, c=c)
            return {"point_id": point_id, "kind": "arith",
                    "stem": stem, "answer": a - (b + c),
                    "verify": {"kind": "arith", "expr": f"{a}-({b}+{c})"}}
        raise ValueError(f"无法采样括号应用题：{p}")
    if tpl == "mult":
        for _ in range(500):
            a = sample(rng, p["a"])
            b = sample(rng, p["b"])
            ans = a * b
            if "max_result" in p and ans > p["max_result"]:
                continue
            stem = rng.choice(WORD_TEMPLATES_MULT).format(a=a, b=b)
            return {"point_id": point_id, "kind": "arith",
                    "stem": stem, "answer": ans,
                    "verify": {"kind": "arith", "expr": f"{a}*{b}"}}
        raise ValueError(f"无法采样乘法应用题：{p}")
    if tpl == "div":
        for _ in range(500):
            b = sample(rng, p["b"])
            k = sample(rng, p["k"])
            a = b * k
            stem = rng.choice(WORD_TEMPLATES_DIV).format(a=a, b=b)
            return {"point_id": point_id, "kind": "arith",
                    "stem": stem, "answer": k,
                    "verify": {"kind": "arith", "expr": f"{a}/{b}"}}
        raise ValueError(f"无法采样除法应用题：{p}")
    if tpl == "times":
        for _ in range(500):
            a = sample(rng, p["a"])
            k = sample(rng, p["b"])
            ans = a * k
            if "max_result" in p and ans > p["max_result"]:
                continue
            stem = rng.choice(WORD_TEMPLATES_TIMES).format(a=a, b=k)
            return {"point_id": point_id, "kind": "arith",
                    "stem": stem, "answer": ans,
                    "verify": {"kind": "arith", "expr": f"{a}*{k}"}}
        raise ValueError(f"无法采样倍数应用题：{p}")
    if tpl == "div_times":
        for _ in range(500):
            b = sample(rng, p["b"])
            k = sample(rng, p["k"])
            a = b * k
            stem = rng.choice(WORD_TEMPLATES_DIV_TIMES).format(a=a, b=b)
            return {"point_id": point_id, "kind": "arith",
                    "stem": stem, "answer": k,
                    "verify": {"kind": "arith", "expr": f"{a}/{b}"}}
        raise ValueError(f"无法采样求倍数应用题：{p}")
    if tpl == "rem":
        for _ in range(500):
            a = sample(rng, p["a"])
            b = sample(rng, p["b"])
            if a % b == 0:
                continue
            stem = rng.choice(WORD_TEMPLATES_REM).format(a=a, b=b)
            return {"point_id": point_id, "kind": "div_quot",
                    "stem": stem, "answer": a // b,
                    "verify": {"kind": "div_quot", "a": a, "b": b}}
        raise ValueError(f"无法采样有余数应用题：{p}")
    if tpl == "rem_up":
        for _ in range(500):
            a = sample(rng, p["a"])
            b = sample(rng, p["b"])
            if a % b == 0:
                continue
            stem = rng.choice(WORD_TEMPLATES_REM_UP).format(a=a, b=b)
            return {"point_id": point_id, "kind": "div_ceil",
                    "stem": stem, "answer": a // b + 1,
                    "verify": {"kind": "div_ceil", "a": a, "b": b}}
        raise ValueError(f"无法采样进一法应用题：{p}")
    if tpl == "mult_add":
        for _ in range(500):
            a = sample(rng, p["a"])
            b = sample(rng, p["b"])
            c = sample(rng, p["c"])
            ans = a * b + c
            if "max_result" in p and ans > p["max_result"]:
                continue
            stem = rng.choice(WORD_TEMPLATES_MULT_ADD).format(a=a, b=b, c=c)
            return {"point_id": point_id, "kind": "arith",
                    "stem": stem, "answer": ans,
                    "verify": {"kind": "arith", "expr": f"{a}*{b}+{c}"}}
        raise ValueError(f"无法采样乘加应用题：{p}")
    if tpl == "mult_sub":
        for _ in range(500):
            a = sample(rng, p["a"])
            b = sample(rng, p["b"])
            c = sample(rng, p["c"])
            ans = a * b - c
            if ans < 0:
                continue
            if "max_result" in p and ans > p["max_result"]:
                continue
            stem = rng.choice(WORD_TEMPLATES_MULT_SUB).format(a=a, b=b, c=c)
            return {"point_id": point_id, "kind": "arith",
                    "stem": stem, "answer": ans,
                    "verify": {"kind": "arith", "expr": f"{a}*{b}-{c}"}}
        raise ValueError(f"无法采样乘减应用题：{p}")
    # 通用两数应用题：add / sub / add_big / sub_big / diff /
    # len_add / len_sub / mass_add / mass_sub
    templates, op = WORD_BANK[tpl]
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
# money_exchange / classify / pattern / choice_pattern / ordinal / word /
# time2 / choice_time2 / time_add / time_diff / div_rem / unit_convert /
# perm2 / handshake / approx（另有 div_quot / div_ceil 由 word 内部产生）
# ---------------------------------------------------------------------------

SPECS_SHANG = {
    "own_g2_001": [
        ("choice", {"stem": "下面哪个物体的长度大约是 1 厘米？", "correct": "小指甲盖的宽度", "distractors": ["一支铅笔的长度", "一张课桌的高度"], "rule": "小指甲盖的宽度大约是 1 厘米，铅笔大约 18 厘米，课桌大约 70 厘米高。"}),
        ("choice", {"stem": "量一支铅笔的长度，用（ ）作单位比较合适。", "correct": "厘米", "distractors": ["米", "千克"], "rule": "量比较短的物体用厘米作单位。"}),
        ("choice", {"stem": "直尺上从 0 到 1 是（ ）厘米。", "correct": 1, "distractors": [0, 2], "rule": "直尺上从 0 到 1 是 1 厘米。"}),
        ("arith", {"a": (1, 9), "b": (1, 9), "op": "+", "unit": "厘米", "max_sum": 18}),
    ],
    "own_g2_002": [
        ("choice", {"stem": "量黑板的长度，用（ ）作单位比较合适。", "correct": "米", "distractors": ["厘米", "克"], "rule": "量比较长的物体用米作单位。"}),
        ("choice", {"stem": "1 米大约有多长？", "correct": "双臂张开的长度", "distractors": ["一拃的长度", "一根手指的长度"], "rule": "双臂张开的长度大约是 1 米。"}),
        ("choice", {"stem": "1 米比 1 厘米（ ）。", "correct": "长得多", "distractors": ["短得多", "一样长"], "rule": "1 米等于 100 厘米，比 1 厘米长得多。"}),
        ("arith", {"a": (1, 5), "b": (1, 4), "op": "+", "unit": "米", "max_sum": 9}),
    ],
    "own_g2_003": [
        ("unit_convert", {"value": 1, "from": "米", "to": "厘米", "rates": {"厘米": 1, "米": 100}}),
        ("unit_convert", {"value": (2, 9), "from": "米", "to": "厘米", "rates": {"厘米": 1, "米": 100}}),
        ("unit_convert", {"value": [100, 200, 300, 400, 500], "from": "厘米", "to": "米", "rates": {"厘米": 1, "米": 100}}),
        ("choice", {"stem": "1 米里面有（ ）个 1 厘米。", "correct": 100, "distractors": [10, 1000], "rule": "1 米等于 100 厘米。"}),
    ],
    "own_g2_004": [
        ("choice", {"stem": "量一根跳绳的长度，用（ ）作单位比较合适。", "correct": "米", "distractors": ["厘米", "千克"], "rule": "跳绳大约 2 米长，量比较长的物体用米作单位。"}),
        ("arith", {"a": (1, 9), "b": (1, 9), "op": "+", "unit": "厘米", "max_sum": 18}),
        ("arith", {"a": (5, 15), "b": (1, 9), "op": "-", "unit": "厘米", "min_result": 0}),
        ("word", {"tpl": "len_sub", "a": (30, 60), "b": (5, 20)}),
    ],
    "own_g2_005": [
        ("choice", {"stem": "下面哪个是线段？", "correct": "直的、有两个端点的线", "distractors": ["弯曲的线", "没有端点的线"], "rule": "线段是直的，有两个端点。"}),
        ("choice", {"stem": "线段有（ ）个端点。", "correct": 2, "distractors": [0, 1], "rule": "线段有两个端点。"}),
        ("choice", {"stem": "线段是（ ）的。", "correct": "直的", "distractors": ["弯曲的", "波浪形的"], "rule": "线段是直的。"}),
        ("compare", {"a": (1, 20), "b": (1, 20)}),
    ],
    "own_g2_006": [
        ("arith", {"a": (11, 89), "b": (11, 89), "op": "+", "constraint": "no_carry", "max_sum": 99}),
        ("arith", {"a": (11, 89), "b": (11, 89), "op": "+", "constraint": "no_carry", "max_sum": 99}),
        ("word", {"tpl": "add_big", "a": (11, 89), "b": (11, 89), "constraint": "no_carry", "max_sum": 99}),
        ("missing", {"op": "+", "a": (11, 89), "b": (11, 89), "missing": "b", "constraint": "no_carry", "max_sum": 99}),
    ],
    "own_g2_007": [
        ("arith", {"a": (11, 89), "b": (11, 89), "op": "+", "constraint": "carry", "max_sum": 99}),
        ("arith", {"a": (11, 89), "b": (11, 89), "op": "+", "constraint": "carry", "max_sum": 99}),
        ("word", {"tpl": "add_big", "a": (11, 89), "b": (11, 89), "constraint": "carry", "max_sum": 99}),
        ("missing", {"op": "+", "a": (11, 89), "b": (11, 89), "missing": "b", "constraint": "carry", "max_sum": 99}),
    ],
    "own_g2_008": [
        ("arith", {"a": (11, 99), "b": (11, 89), "op": "-", "constraint": "no_borrow"}),
        ("arith", {"a": (11, 99), "b": (11, 89), "op": "-", "constraint": "no_borrow"}),
        ("word", {"tpl": "sub_big", "a": (11, 99), "b": (11, 89), "constraint": "no_borrow"}),
        ("missing", {"op": "-", "a": (11, 99), "b": (11, 89), "missing": "b", "constraint": "no_borrow"}),
    ],
    "own_g2_009": [
        ("arith", {"a": (21, 99), "b": (11, 89), "op": "-", "constraint": "borrow"}),
        ("arith", {"a": (21, 99), "b": (11, 89), "op": "-", "constraint": "borrow"}),
        ("word", {"tpl": "sub_big", "a": (21, 99), "b": (11, 89), "constraint": "borrow"}),
        ("missing", {"op": "-", "a": (21, 99), "b": (11, 89), "missing": "b", "constraint": "borrow"}),
    ],
    "own_g2_010": [
        ("arith3", {"a": (11, 50), "b": (11, 30), "c": (1, 9), "ops": "++", "max_result": 99}),
        ("arith3", {"a": (11, 50), "b": (11, 30), "c": (1, 9), "ops": "++", "max_result": 99}),
        ("word", {"tpl": "add3", "a": (11, 40), "b": (11, 30), "c": (1, 9), "max_sum": 99}),
        ("arith3", {"a": (20, 60), "b": (10, 25), "c": (1, 9), "ops": "++", "max_result": 99}),
    ],
    "own_g2_011": [
        ("arith3", {"a": (50, 99), "b": (11, 30), "c": (1, 9), "ops": "--", "min_result": 0}),
        ("arith3", {"a": (50, 99), "b": (11, 30), "c": (1, 9), "ops": "--", "min_result": 0}),
        ("word", {"tpl": "sub3", "a": (30, 90), "b": (10, 25), "c": (1, 9)}),
        ("arith3", {"a": (40, 90), "b": (10, 30), "c": (1, 9), "ops": "--", "min_result": 0}),
    ],
    "own_g2_012": [
        ("arith3", {"a": (30, 80), "b": (10, 25), "c": (5, 20), "ops": "+-", "max_result": 99, "min_result": 0}),
        ("arith3", {"a": (30, 80), "b": (10, 25), "c": (5, 20), "ops": "-+", "max_result": 99, "min_result": 0}),
        ("word", {"tpl": "mix", "a": (30, 80), "b": (10, 25), "c": (5, 20), "max_result": 99}),
        ("compare", {"a": (21, 99), "b": (21, 99)}),
    ],
    "own_g2_013": [
        ("choice", {"stem": "一个角有（ ）个顶点。", "correct": 1, "distractors": [0, 2], "rule": "一个角有 1 个顶点和两条边。"}),
        ("choice", {"stem": "下面哪个图形中有角？", "correct": "三角形", "distractors": ["圆", "球"], "rule": "三角形有 3 个角；圆和球没有角。"}),
        ("choice", {"stem": "角是由（ ）组成的。", "correct": "一个顶点和两条边", "distractors": ["两个顶点和一条边", "一个顶点和一条边"], "rule": "角由一个顶点和两条边组成。"}),
        ("choice_count", {"items": ["角", "角", "圆", "角", "三角形"], "target": "角"}),
    ],
    "own_g2_014": [
        ("choice", {"stem": "直角是（ ）度。", "correct": 90, "distractors": [60, 180], "rule": "直角是 90 度。"}),
        ("choice", {"stem": "三角尺上最大的角是（ ）。", "correct": "直角", "distractors": ["锐角", "钝角"], "rule": "三角尺上最大的角是直角。"}),
        ("choice", {"stem": "长方形有（ ）个直角。", "correct": 4, "distractors": [2, 3], "rule": "长方形有 4 个直角。"}),
        ("choice", {"stem": "三角尺上有（ ）个直角。", "correct": 1, "distractors": [2, 3], "rule": "一块三角尺上有 1 个直角。"}),
    ],
    "own_g2_015": [
        ("choice", {"stem": "比直角小的角叫（ ）。", "correct": "锐角", "distractors": ["钝角", "平角"], "rule": "比直角小的角叫锐角。"}),
        ("choice", {"stem": "锐角比直角（ ）。", "correct": "小", "distractors": ["大", "一样大"], "rule": "锐角比直角小。"}),
        ("choice", {"stem": "下面哪个角是锐角？", "correct": "30 度的角", "distractors": ["90 度的角", "120 度的角"], "rule": "30 度的角比直角小，是锐角；90 度是直角，120 度是钝角。"}),
        ("choice", {"stem": "三角尺上除了直角，剩下的两个角都是（ ）。", "correct": "锐角", "distractors": ["钝角", "直角"], "rule": "三角尺上除了 1 个直角，剩下的两个角都是锐角。"}),
    ],
    "own_g2_016": [
        ("choice", {"stem": "比直角大的角叫（ ）。", "correct": "钝角", "distractors": ["锐角", "直角"], "rule": "比直角大的角叫钝角。"}),
        ("choice", {"stem": "钝角比直角（ ）。", "correct": "大", "distractors": ["小", "一样大"], "rule": "钝角比直角大。"}),
        ("choice", {"stem": "下面哪个角是钝角？", "correct": "120 度的角", "distractors": ["30 度的角", "90 度的角"], "rule": "120 度的角比直角大，是钝角。"}),
        ("choice", {"stem": "把锐角、直角、钝角按从小到大的顺序排列，排在中间的是（ ）。", "correct": "直角", "distractors": ["锐角", "钝角"], "rule": "从小到大是锐角、直角、钝角，排在中间的是直角。"}),
    ],
    "own_g2_017": [
        ("arith", {"a": (2, 5), "b": (2, 5), "op": "*", "max_result": 25}),
        ("arith", {"a": (2, 5), "b": (2, 5), "op": "*", "max_result": 25}),
        ("choice", {"stem": "3 + 3 + 3 + 3 写成乘法算式是（ ）。", "correct": "3 × 4", "distractors": ["3 + 4", "4 × 4"], "rule": "4 个 3 相加，写成乘法算式是 3 × 4。"}),
        ("choice", {"stem": "4 × 3 表示（ ）。", "correct": "4 个 3 相加", "distractors": ["4 加 3", "3 个 4 相减"], "rule": "4 × 3 表示 4 个 3 相加。"}),
    ],
    "own_g2_018": [
        ("arith", {"a": 2, "b": (1, 9), "op": "*"}),
        ("arith", {"a": (1, 9), "b": 2, "op": "*"}),
        ("missing", {"op": "*", "a": 2, "b": (1, 9), "missing": "b"}),
        ("word", {"tpl": "mult", "a": 2, "b": (2, 5)}),
    ],
    "own_g2_019": [
        ("arith", {"a": 3, "b": (1, 9), "op": "*"}),
        ("arith", {"a": (1, 9), "b": 3, "op": "*"}),
        ("missing", {"op": "*", "a": 3, "b": (1, 9), "missing": "b"}),
        ("word", {"tpl": "mult", "a": 3, "b": (2, 5)}),
    ],
    "own_g2_020": [
        ("arith", {"a": 4, "b": (1, 9), "op": "*"}),
        ("arith", {"a": (1, 9), "b": 4, "op": "*"}),
        ("missing", {"op": "*", "a": 4, "b": (1, 9), "missing": "b"}),
        ("word", {"tpl": "mult", "a": 4, "b": (2, 5)}),
    ],
    "own_g2_021": [
        ("arith", {"a": 5, "b": (1, 9), "op": "*"}),
        ("arith", {"a": (1, 9), "b": 5, "op": "*"}),
        ("missing", {"op": "*", "a": 5, "b": (1, 9), "missing": "b"}),
        ("word", {"tpl": "mult", "a": 5, "b": (2, 5)}),
    ],
    "own_g2_022": [
        ("arith", {"a": 6, "b": (1, 9), "op": "*"}),
        ("arith", {"a": (1, 9), "b": 6, "op": "*"}),
        ("missing", {"op": "*", "a": 6, "b": (1, 9), "missing": "b"}),
        ("word", {"tpl": "mult", "a": 6, "b": (2, 5)}),
    ],
    "own_g2_023": [
        ("arith3", {"a": (2, 6), "b": (2, 9), "c": (1, 9), "ops": "*+", "max_result": 60}),
        ("arith3", {"a": (2, 6), "b": (2, 9), "c": (1, 9), "ops": "*-", "max_result": 60, "min_result": 0}),
        ("word", {"tpl": "mult_add", "a": (2, 6), "b": (2, 5), "c": (1, 9), "max_result": 60}),
        ("word", {"tpl": "mult_sub", "a": (2, 6), "b": (2, 5), "c": (1, 9), "max_result": 60}),
    ],
    "own_g2_024": [
        ("choice", {"stem": "从前面看一个长方体，看到的是（ ）。", "correct": "长方形", "distractors": ["圆", "三角形"], "rule": "从前面看长方体，看到的是长方形。"}),
        ("choice", {"stem": "从上面看一个圆柱，看到的是（ ）。", "correct": "圆", "distractors": ["长方形", "三角形"], "rule": "从上面看圆柱，看到的是圆。"}),
        ("choice", {"stem": "从前面看一个球，看到的是（ ）。", "correct": "圆", "distractors": ["长方形", "正方形"], "rule": "从前面看球，看到的是圆。"}),
        ("choice", {"stem": "从不同方向观察同一个物体，看到的形状（ ）。", "correct": "可能不一样", "distractors": ["一定一样", "一定是圆"], "rule": "从不同方向观察同一个物体，看到的形状可能不一样。"}),
    ],
    "own_g2_025": [
        ("choice", {"stem": "从左面看一个正方体，看到的是（ ）。", "correct": "正方形", "distractors": ["长方形", "圆"], "rule": "从左面看正方体，看到的是正方形。"}),
        ("choice", {"stem": "从右面看一个圆柱，看到的是（ ）。", "correct": "长方形", "distractors": ["圆", "三角形"], "rule": "从右面看圆柱，看到的是长方形。"}),
        ("choice", {"stem": "小明站在小红的前面，小红看到的是小明的（ ）。", "correct": "后面", "distractors": ["前面", "左面"], "rule": "小明站在小红前面，小红看到的是小明的后面。"}),
        ("choice", {"stem": "从上面看一个长方体，看到的是（ ）。", "correct": "长方形", "distractors": ["圆", "三角形"], "rule": "从上面看长方体，看到的是长方形。"}),
    ],
    "own_g2_026": [
        ("choice", {"stem": "下面哪个物体从前面、左面、上面看都是圆形？", "correct": "球", "distractors": ["圆柱", "正方体"], "rule": "球从任何方向看都是圆；圆柱从侧面看是长方形，正方体从各面看是正方形。"}),
        ("choice", {"stem": "下面哪个物体从上面看是圆形，从前面看是长方形？", "correct": "圆柱", "distractors": ["球", "长方体"], "rule": "圆柱从上面看是圆，从前面看是长方形。"}),
        ("choice", {"stem": "一个物体从前面看是正方形，它可能是（ ）。", "correct": "正方体", "distractors": ["球", "圆柱"], "rule": "正方体从前面看是正方形；球从前面看是圆，圆柱从前面看是长方形。"}),
        ("choice", {"stem": "从左面看一个长方体，看到的是（ ）。", "correct": "长方形", "distractors": ["圆", "正方形"], "rule": "从左面看长方体，看到的是长方形。"}),
    ],
    "own_g2_027": [
        ("arith", {"a": 7, "b": (1, 9), "op": "*"}),
        ("arith", {"a": (1, 9), "b": 7, "op": "*"}),
        ("missing", {"op": "*", "a": 7, "b": (1, 9), "missing": "b"}),
        ("word", {"tpl": "mult", "a": 7, "b": (2, 5)}),
    ],
    "own_g2_028": [
        ("arith", {"a": 8, "b": (1, 9), "op": "*"}),
        ("arith", {"a": (1, 9), "b": 8, "op": "*"}),
        ("missing", {"op": "*", "a": 8, "b": (1, 9), "missing": "b"}),
        ("word", {"tpl": "mult", "a": 8, "b": (2, 5)}),
    ],
    "own_g2_029": [
        ("arith", {"a": 9, "b": (1, 9), "op": "*"}),
        ("arith", {"a": (1, 9), "b": 9, "op": "*"}),
        ("missing", {"op": "*", "a": 9, "b": (1, 9), "missing": "b"}),
        ("word", {"tpl": "mult", "a": 9, "b": (2, 5)}),
    ],
    "own_g2_030": [
        ("arith", {"a": (2, 9), "b": (2, 9), "op": "*"}),
        ("missing", {"op": "*", "a": (2, 9), "b": (2, 9), "missing": "b"}),
        ("choice", {"stem": "七八（ ）。", "correct": "五十六", "distractors": ["五十四", "六十四"], "rule": "七八五十六。"}),
        ("choice", {"stem": "九九（ ）。", "correct": "八十一", "distractors": ["七十二", "八十八"], "rule": "九九八十一。"}),
    ],
    "own_g2_031": [
        ("word", {"tpl": "times", "a": (2, 9), "b": (2, 5)}),
        ("word", {"tpl": "times", "a": (2, 9), "b": (2, 5)}),
        ("word", {"tpl": "mult", "a": (2, 9), "b": (2, 9)}),
        ("arith", {"a": (2, 9), "b": (2, 9), "op": "*"}),
    ],
    "own_g2_032": [
        ("choice", {"stem": "分针走 1 大格是（ ）分。", "correct": 5, "distractors": [1, 60], "rule": "分针走 1 大格是 5 分。"}),
        ("choice", {"stem": "钟面上分针指着 3，是（ ）分。", "correct": 15, "distractors": [3, 30], "rule": "分针指着 3，是 15 分。"}),
        ("choice", {"stem": "钟面上分针指着 9，是（ ）分。", "correct": 45, "distractors": [9, 35], "rule": "分针指着 9，是 45 分。"}),
        ("time2", {"hour": (1, 12), "minute": [5, 10, 15, 20, 25, 35, 40, 45, 50, 55]}),
    ],
    "own_g2_033": [
        ("time2", {"hour": (1, 12), "minute": [5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55]}),
        ("time2", {"hour": (1, 12), "minute": [5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55]}),
        ("choice_time2", {"hour": (1, 12), "minute": [5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55]}),
        ("choice", {"stem": "7 时 30 分也可以说成（ ）。", "correct": "7 时半", "distractors": ["7 时整", "8 时半"], "rule": "7 时 30 分就是 7 时半。"}),
    ],
    "own_g2_034": [
        ("time_diff", {"h1": (1, 10), "m1": [0, 10, 20, 30, 40, 50], "h2": (2, 11), "m2": [0, 10, 20, 30, 40, 50]}),
        ("time_diff", {"h1": (1, 10), "m1": [0, 10, 20, 30, 40, 50], "h2": (2, 11), "m2": [0, 10, 20, 30, 40, 50]}),
        ("time_add", {"hour": (1, 11), "minute": [0, 10, 20, 30, 40, 50], "add": (10, 50)}),
        ("time_add", {"hour": (1, 11), "minute": [0, 10, 20, 30, 40, 50], "add": (10, 50)}),
    ],
    "own_g2_035": [
        ("choice", {"stem": "1 时 = （ ）分。", "correct": 60, "distractors": [30, 100], "rule": "1 时等于 60 分。"}),
        ("choice", {"stem": "2 时 = （ ）分。", "correct": 120, "distractors": [60, 200], "rule": "1 时是 60 分，2 时是 120 分。"}),
        ("choice", {"stem": "90 分 = （ ）时（ ）分。", "correct": "1 时 30 分", "distractors": ["1 时 15 分", "2 时 30 分"], "rule": "90 分是 1 时 30 分。"}),
        ("arith", {"a": 60, "b": 30, "op": "+"}),
    ],
    "own_g2_036": [
        ("perm2", {"digits": [1, 2, 3]}),
        ("perm2", {"digits": [2, 5, 8]}),
        ("perm2", {"digits": [0, 3, 5]}),
        ("arith", {"a": 3, "b": 2, "op": "*"}),
    ],
    "own_g2_037": [
        ("handshake", {"n": 3}),
        ("handshake", {"n": 4}),
        ("handshake", {"n": 5}),
        ("choice", {"stem": "小红有 2 件上衣、3 条裤子，一共有（ ）种穿法。", "correct": 6, "distractors": [5, 9], "rule": "每件上衣可以配 3 条裤子，2 件上衣一共有 2 乘 3 等于 6 种穿法。"}),
    ],
    "own_g2_038": [
        ("perm2", {"digits": [1, 4, 6]}),
        ("handshake", {"n": 4}),
        ("choice", {"stem": "小明有 3 件上衣、2 条裤子，一共有（ ）种穿法。", "correct": 6, "distractors": [5, 9], "rule": "每件上衣可以配 2 条裤子，3 件上衣一共有 3 乘 2 等于 6 种穿法。"}),
        ("arith", {"a": 3, "b": 2, "op": "*"}),
    ],
}


SPECS_XIA = {
    "own_g2_039": [
        ("classify", {"items": [("苹果", "水果"), ("梨", "水果"), ("香蕉", "水果"), ("小猫", "动物"), ("小狗", "动物")], "ask": "水果"}),
        ("classify", {"items": [("红花", "红色"), ("红花", "红色"), ("黄花", "黄色"), ("粉花", "粉色")], "ask": "红色"}),
        ("choice", {"stem": "收集数据时，用画（ ）字的方法记录比较方便。", "correct": "正", "distractors": ["大", "小"], "rule": "画“正”字记录数据，一个“正”字表示 5 个。"}),
        ("choice", {"stem": "调查全班同学最喜欢的水果时，要做到（ ）。", "correct": "不重复、不遗漏", "distractors": ["只问几个同学", "随便猜一猜"], "rule": "调查要做到不重复、不遗漏。"}),
    ],
    "own_g2_040": [
        ("count", {"groups": [("苹果", 8), ("梨", 5), ("香蕉", 7)], "ask": "total"}),
        ("count", {"groups": [("苹果", 8), ("梨", 5), ("香蕉", 7)], "ask": "梨"}),
        ("count", {"groups": [("小猫", 6), ("小狗", 4), ("小兔", 5)], "ask": "total"}),
        ("classify", {"items": [("苹果", "水果"), ("梨", "水果"), ("小猫", "动物"), ("小狗", "动物"), ("香蕉", "水果")], "ask": "水果"}),
    ],
    "own_g2_041": [
        ("count", {"groups": [("苹果", 8), ("梨", 5), ("香蕉", 7)], "ask": "total"}),
        ("choice", {"stem": "最喜欢苹果的有 8 人，最喜欢梨的有 5 人，喜欢苹果的比喜欢梨的多（ ）人。", "correct": 3, "distractors": [2, 13], "rule": "8 减 5 等于 3。"}),
        ("choice", {"stem": "统计表里喜欢香蕉的有 7 人，喜欢苹果的有 8 人，最受欢迎的是（ ）。", "correct": "苹果", "distractors": ["香蕉", "梨"], "rule": "8 比 7 多，最受欢迎的是苹果。"}),
        ("compare", {"a": (5, 9), "b": (5, 9)}),
    ],
    "own_g2_042": [
        ("choice", {"stem": "把 12 个苹果平均分给 4 个小朋友，每个小朋友分（ ）个。", "correct": 3, "distractors": [2, 4], "rule": "12 除以 4 等于 3。"}),
        ("choice", {"stem": "平均分就是每份分得（ ）。", "correct": "同样多", "distractors": ["越来越多", "越来越少"], "rule": "平均分就是每份分得同样多。"}),
        ("word", {"tpl": "div", "b": (2, 6), "k": (2, 5)}),
        ("arith", {"b": (2, 6), "k": (2, 5), "op": "/"}),
    ],
    "own_g2_043": [
        ("arith", {"b": (2, 6), "k": (2, 5), "op": "/"}),
        ("arith", {"b": (2, 6), "k": (2, 5), "op": "/"}),
        ("choice", {"stem": "12 ÷ 3 = 4 读作（ ）。", "correct": "12 除以 3 等于 4", "distractors": ["12 除 3 等于 4", "12 乘 3 等于 4"], "rule": "12 ÷ 3 = 4 读作 12 除以 3 等于 4。"}),
        ("choice", {"stem": "在除法算式 12 ÷ 3 = 4 中，12 叫（ ）。", "correct": "被除数", "distractors": ["除数", "商"], "rule": "在除法算式里，12 是被除数，3 是除数，4 是商。"}),
    ],
    "own_g2_044": [
        ("arith", {"b": (2, 4), "k": (2, 9), "op": "/"}),
        ("arith", {"b": (2, 4), "k": (2, 9), "op": "/"}),
        ("missing", {"op": "/", "b": (2, 4), "total": (2, 9), "missing": "total"}),
        ("word", {"tpl": "div", "b": (2, 4), "k": (2, 9)}),
    ],
    "own_g2_045": [
        ("arith", {"b": (5, 6), "k": (2, 9), "op": "/"}),
        ("arith", {"b": (5, 6), "k": (2, 9), "op": "/"}),
        ("missing", {"op": "/", "b": (5, 6), "total": (2, 9), "missing": "total"}),
        ("word", {"tpl": "div", "b": (5, 6), "k": (2, 9)}),
    ],
    "own_g2_046": [
        ("word", {"tpl": "div", "b": (2, 9), "k": (2, 9)}),
        ("word", {"tpl": "div", "b": (2, 9), "k": (2, 9)}),
        ("word", {"tpl": "div", "b": (2, 9), "k": (2, 9)}),
        ("arith", {"b": (2, 9), "k": (2, 9), "op": "/"}),
    ],
    "own_g2_047": [
        ("choice", {"stem": "下面哪个图形是轴对称图形？", "correct": "长方形", "distractors": ["平行四边形", "不规则四边形"], "rule": "长方形对折后两边能完全重合，是轴对称图形；一般的平行四边形对折后两边不能完全重合。"}),
        ("choice", {"stem": "圆有（ ）条对称轴。", "correct": "无数条", "distractors": ["1 条", "2 条"], "rule": "圆有无数条对称轴。"}),
        ("choice", {"stem": "正方形有（ ）条对称轴。", "correct": 4, "distractors": [2, 3], "rule": "正方形有 4 条对称轴。"}),
        ("choice", {"stem": "下面哪个汉字是轴对称图形？", "correct": "中", "distractors": ["上", "下"], "rule": "“中”字沿竖线对折两边能完全重合，是轴对称图形。"}),
    ],
    "own_g2_048": [
        ("choice", {"stem": "下面哪个是平移现象？", "correct": "推拉窗", "distractors": ["拧水龙头", "转动的风车"], "rule": "推拉窗是沿直线运动，是平移；拧水龙头和转动的风车是旋转。"}),
        ("choice", {"stem": "升国旗是（ ）现象。", "correct": "平移", "distractors": ["旋转", "对称"], "rule": "升国旗是沿直线运动，是平移。"}),
        ("choice", {"stem": "平移后，图形的（ ）不变。", "correct": "形状和大小", "distractors": ["位置", "方向"], "rule": "平移后图形的形状和大小都不变，只有位置变了。"}),
        ("choice", {"stem": "拉抽屉是（ ）现象。", "correct": "平移", "distractors": ["旋转", "对称"], "rule": "拉抽屉是沿直线运动，是平移。"}),
    ],
    "own_g2_049": [
        ("choice", {"stem": "下面哪个是旋转现象？", "correct": "电风扇扇叶转动", "distractors": ["升国旗", "拉抽屉"], "rule": "电风扇扇叶转动是旋转；升国旗和拉抽屉是平移。"}),
        ("choice", {"stem": "拧水龙头是（ ）现象。", "correct": "旋转", "distractors": ["平移", "对称"], "rule": "拧水龙头是绕着轴转动，是旋转。"}),
        ("choice", {"stem": "旋转后，图形的（ ）不变。", "correct": "形状和大小", "distractors": ["位置", "方向"], "rule": "旋转后图形的形状和大小都不变。"}),
        ("choice", {"stem": "转动的风车是（ ）现象。", "correct": "旋转", "distractors": ["平移", "对称"], "rule": "转动的风车是绕着轴转动，是旋转。"}),
    ],
    "own_g2_050": [
        ("choice", {"stem": "推拉窗是平移，转动的风车是旋转。下面说法正确的是（ ）。", "correct": "平移和旋转都不改变图形的形状和大小", "distractors": ["平移会改变图形的大小", "旋转会改变图形的形状"], "rule": "平移和旋转都不改变图形的形状和大小。"}),
        ("choice", {"stem": "等边三角形有（ ）条对称轴。", "correct": 3, "distractors": [1, 2], "rule": "等边三角形有 3 条对称轴。"}),
        ("choice", {"stem": "把一张长方形纸对折后剪出一个图形，展开后这个图形是（ ）。", "correct": "轴对称图形", "distractors": ["平移图形", "旋转图形"], "rule": "对折后剪出的图形展开后是轴对称图形。"}),
        ("arith", {"a": (2, 9), "b": (2, 9), "op": "*"}),
    ],
    "own_g2_051": [
        ("arith", {"b": (7, 9), "k": (2, 9), "op": "/"}),
        ("arith", {"b": (7, 9), "k": (2, 9), "op": "/"}),
        ("missing", {"op": "/", "b": (7, 9), "total": (2, 9), "missing": "total"}),
        ("word", {"tpl": "div", "b": (7, 9), "k": (2, 9)}),
    ],
    "own_g2_052": [
        ("word", {"tpl": "div", "b": (2, 9), "k": (2, 9)}),
        ("word", {"tpl": "div", "b": (2, 9), "k": (2, 9)}),
        ("arith", {"b": (2, 9), "k": (2, 9), "op": "/"}),
        ("choice", {"stem": "把 18 个苹果平均分给 3 个小朋友，每个小朋友分（ ）个。", "correct": 6, "distractors": [5, 9], "rule": "18 除以 3 等于 6。"}),
    ],
    "own_g2_053": [
        ("word", {"tpl": "div_times", "b": (2, 9), "k": (2, 5)}),
        ("word", {"tpl": "div_times", "b": (2, 9), "k": (2, 5)}),
        ("arith", {"b": (2, 9), "k": (2, 5), "op": "/"}),
        ("choice", {"stem": "12 是 3 的（ ）倍。", "correct": 4, "distractors": [3, 6], "rule": "12 除以 3 等于 4，12 是 3 的 4 倍。"}),
    ],
    "own_g2_054": [
        ("arith", {"b": (2, 9), "k": (2, 9), "op": "/"}),
        ("arith", {"a": (2, 9), "b": (2, 9), "op": "*"}),
        ("missing", {"op": "/", "b": (2, 9), "total": (2, 9), "missing": "total"}),
        ("choice", {"stem": "用乘法口诀“三六十八”可以算（ ）。", "correct": "18 ÷ 3 = 6 和 18 ÷ 6 = 3", "distractors": ["18 ÷ 2 = 9", "18 ÷ 9 = 3"], "rule": "三六十八，可以算 18 除以 3 等于 6 和 18 除以 6 等于 3。"}),
    ],
    "own_g2_055": [
        ("arith3", {"a": (11, 50), "b": (11, 30), "c": (1, 9), "ops": "++", "max_result": 99}),
        ("arith3", {"a": (50, 99), "b": (11, 30), "c": (1, 9), "ops": "--", "min_result": 0}),
        ("arith3", {"a": (2, 9), "b": (2, 9), "c": (2, 9), "ops": "**", "max_result": 81}),
        ("arith3", {"a": (12, 36), "b": (2, 6), "c": (2, 6), "ops": "//", "min_result": 1}),
    ],
    "own_g2_056": [
        ("arith3", {"a": (2, 9), "b": (2, 9), "c": (1, 20), "ops": "*+", "max_result": 99}),
        ("arith3", {"a": (2, 9), "b": (2, 9), "c": (1, 20), "ops": "*-", "max_result": 99, "min_result": 0}),
        ("arith3", {"a": (12, 36), "b": (2, 6), "c": (1, 20), "ops": "/+", "max_result": 99}),
        ("arith3", {"a": (12, 36), "b": (2, 6), "c": (1, 20), "ops": "/-", "max_result": 99, "min_result": 0}),
    ],
    "own_g2_057": [
        ("paren", {"form": "a-(b+c)", "a": [30, 40, 50, 60, 70, 80, 90], "b": (5, 15), "c": (2, 9)}),
        ("paren", {"form": "a-(b-c)", "a": [30, 40, 50, 60], "b": (5, 9), "c": (1, 4)}),
        ("paren", {"form": "(a+b)*c", "a": (2, 9), "b": (2, 9), "c": (2, 5)}),
        ("paren", {"form": "(a-b)*c", "a": (5, 9), "b": (1, 4), "c": (2, 5)}),
    ],
    "own_g2_058": [
        ("word", {"tpl": "mult_add", "a": (2, 6), "b": (2, 5), "c": (1, 9), "max_result": 60}),
        ("word", {"tpl": "mult_sub", "a": (2, 6), "b": (2, 5), "c": (1, 9), "max_result": 60}),
        ("word", {"tpl": "paren", "a": (30, 60), "b": (5, 15), "c": (2, 9)}),
        ("arith3", {"a": (2, 9), "b": (2, 9), "c": (1, 20), "ops": "*+", "max_result": 99}),
    ],
    "own_g2_059": [
        ("div_rem", {"a": (10, 30), "b": (3, 9)}),
        ("div_rem", {"a": (10, 30), "b": (3, 9)}),
        ("choice", {"stem": "把 10 个苹果平均分给 3 个小朋友，每人分 3 个，还剩（ ）个。", "correct": 1, "distractors": [0, 3], "rule": "10 除以 3 商 3 余 1，还剩 1 个。"}),
        ("choice", {"stem": "17 ÷ 5 的余数是（ ）。", "correct": 2, "distractors": [3, 4], "rule": "17 除以 5 商 3 余 2。"}),
    ],
    "own_g2_060": [
        ("div_rem", {"a": (10, 50), "b": (3, 9)}),
        ("div_rem", {"a": (10, 50), "b": (3, 9)}),
        ("choice", {"stem": "19 ÷ 4 = 4……3，4 是（ ）。", "correct": "商", "distractors": ["除数", "余数"], "rule": "19 ÷ 4 = 4……3，4 是商，3 是余数。"}),
        ("choice", {"stem": "19 ÷ 4 = 4……3，3 是（ ）。", "correct": "余数", "distractors": ["商", "除数"], "rule": "19 ÷ 4 = 4……3，4 是商，3 是余数。"}),
    ],
    "own_g2_061": [
        ("choice", {"stem": "除数是 6，余数最大是（ ）。", "correct": 5, "distractors": [6, 7], "rule": "余数一定要比除数小，除数是 6，余数最大是 5。"}),
        ("choice", {"stem": "除数是 8，余数可能是（ ）。", "correct": 5, "distractors": [8, 9], "rule": "余数一定要比除数小，除数是 8，余数可能是 5，不可能是 8 或 9。"}),
        ("choice", {"stem": "余数是 4，除数可能是（ ）。", "correct": 5, "distractors": [3, 4], "rule": "余数一定要比除数小，余数是 4，除数要比 4 大，可能是 5。"}),
        ("div_rem", {"a": (10, 50), "b": (3, 9)}),
    ],
    "own_g2_062": [
        ("div_rem", {"a": (10, 50), "b": (3, 9)}),
        ("div_rem", {"a": (10, 50), "b": (3, 9)}),
        ("choice", {"stem": "算 25 ÷ 4 时，可以想口诀（ ）。", "correct": "四六二十四", "distractors": ["四五二十", "四七二十八"], "rule": "25 ÷ 4，想口诀四六二十四，商 6 余 1。"}),
        ("choice", {"stem": "算 37 ÷ 8 时，商是（ ）。", "correct": 4, "distractors": [5, 3], "rule": "37 ÷ 8，想口诀四八三十二，商 4 余 5。"}),
    ],
    "own_g2_063": [
        ("word", {"tpl": "rem", "a": (10, 30), "b": (3, 6)}),
        ("word", {"tpl": "rem_up", "a": (10, 30), "b": (3, 6)}),
        ("word", {"tpl": "rem", "a": (10, 30), "b": (3, 6)}),
        ("word", {"tpl": "rem_up", "a": (10, 30), "b": (3, 6)}),
    ],
    "own_g2_064": [
        ("place", {"hundreds": (1, 9), "tens": (0, 9), "ones": (0, 9), "ask": "value"}),
        ("place", {"hundreds": (1, 9), "tens": (0, 9), "ones": (0, 9), "ask": "value"}),
        ("sequence", {"start": (100, 500), "step": 100, "n": 4, "missing": (1, 3)}),
        ("compare", {"a": (100, 999), "b": (100, 999)}),
    ],
    "own_g2_065": [
        ("read", {"num": (100, 999)}),
        ("read", {"num": (100, 999)}),
        ("write", {"num": (100, 999)}),
        ("place", {"num": (100, 999), "ask": "hundreds"}),
    ],
    "own_g2_066": [
        ("place", {"thousands": (1, 9), "hundreds": (0, 9), "tens": (0, 9), "ones": (0, 9), "ask": "value"}),
        ("place", {"thousands": (1, 9), "hundreds": (0, 9), "tens": (0, 9), "ones": (0, 9), "ask": "value"}),
        ("sequence", {"start": (1000, 5000), "step": 1000, "n": 4, "missing": (1, 3)}),
        ("compare", {"a": (1000, 9999), "b": (1000, 9999)}),
    ],
    "own_g2_067": [
        ("read", {"num": (1000, 9999)}),
        ("read", {"num": (1000, 9999)}),
        ("write", {"num": (1000, 9999)}),
        ("place", {"num": (1000, 9999), "ask": "thousands"}),
    ],
    "own_g2_068": [
        ("compare", {"a": (1000, 9999), "b": (1000, 9999)}),
        ("compare", {"a": (1000, 9999), "b": (1000, 9999)}),
        ("choice_compare", {"a": (1000, 9999), "b": (1000, 9999)}),
        ("sequence", {"start": (1000, 9000), "step": 100, "n": 4, "missing": (1, 3)}),
    ],
    "own_g2_069": [
        ("approx", {"num": (101, 999), "to": 100}),
        ("approx", {"num": (101, 999), "to": 100}),
        ("approx", {"num": (1001, 9999), "to": 1000}),
        ("choice", {"stem": "下面哪个数最接近 700？", "correct": 698, "distractors": [650, 750], "rule": "698 离 700 最近。"}),
    ],
    "own_g2_070": [
        ("arith", {"a": [100, 200, 300, 400, 500, 600, 700, 800, 900], "b": [100, 200, 300, 400, 500], "op": "+", "max_sum": 1000}),
        ("arith", {"a": [200, 300, 400, 500, 600, 700, 800, 900, 1000], "b": [100, 200, 300, 400, 500], "op": "-", "min_result": 0}),
        ("arith", {"a": [1000, 2000, 3000, 4000, 5000], "b": [1000, 2000, 3000], "op": "+", "max_sum": 9000}),
        ("word", {"tpl": "add_big", "a": [100, 200, 300, 400, 500], "b": [100, 200, 300, 400, 500], "max_sum": 1000}),
    ],
    "own_g2_071": [
        ("choice", {"stem": "一个鸡蛋大约重（ ）。", "correct": "50 克", "distractors": ["50 千克", "5 克"], "rule": "一个鸡蛋大约重 50 克。"}),
        ("choice", {"stem": "1 枚 2 分硬币大约重（ ）。", "correct": "1 克", "distractors": ["1 千克", "100 克"], "rule": "1 枚 2 分硬币大约重 1 克。"}),
        ("choice", {"stem": "称比较轻的物品，一般用（ ）作单位。", "correct": "克", "distractors": ["千克", "米"], "rule": "称比较轻的物品用克作单位。"}),
        ("arith", {"a": (1, 9), "b": (1, 9), "op": "+", "unit": "克", "max_sum": 18}),
    ],
    "own_g2_072": [
        ("choice", {"stem": "称比较重的物品，一般用（ ）作单位。", "correct": "千克", "distractors": ["克", "厘米"], "rule": "称比较重的物品用千克作单位。"}),
        ("choice", {"stem": "2 袋 500 克的盐大约重（ ）。", "correct": "1 千克", "distractors": ["1 克", "100 克"], "rule": "2 袋 500 克的盐大约重 1 千克。"}),
        ("choice", {"stem": "1 千克等于（ ）克。", "correct": 1000, "distractors": [100, 10], "rule": "1 千克等于 1000 克。"}),
        ("arith", {"a": (1, 9), "b": (1, 9), "op": "+", "unit": "千克", "max_sum": 18}),
    ],
    "own_g2_073": [
        ("unit_convert", {"value": (1, 9), "from": "千克", "to": "克", "rates": {"克": 1, "千克": 1000}}),
        ("unit_convert", {"value": [1000, 2000, 3000, 4000, 5000], "from": "克", "to": "千克", "rates": {"克": 1, "千克": 1000}}),
        ("word", {"tpl": "mass_add", "a": (1, 9), "b": (1, 9), "max_sum": 18}),
        ("word", {"tpl": "mass_sub", "a": (10, 50), "b": (1, 9)}),
    ],
    "own_g2_074": [
        ("choice", {"stem": "小明、小红、小刚分别拿着苹果、梨、香蕉。小明拿的不是苹果，小红拿的是梨。小刚拿的是（ ）。", "correct": "苹果", "distractors": ["梨", "香蕉"], "rule": "小红拿的是梨，小明拿的不是苹果，所以小明拿的是香蕉，剩下苹果是小刚的。"}),
        ("choice", {"stem": "甲、乙、丙三人，一个是老师，一个是医生，一个是工人。甲不是老师，乙是医生。甲是（ ）。", "correct": "工人", "distractors": ["老师", "医生"], "rule": "乙是医生，甲不是老师，所以甲是工人，丙是老师。"}),
        ("choice", {"stem": "小狗、小猫、小兔参加跑步比赛。小狗不是第一名，小猫不是最后一名，小兔是第二名。第一名是（ ）。", "correct": "小猫", "distractors": ["小狗", "小兔"], "rule": "小兔是第二名，小狗不是第一名，所以小狗是第三名，第一名是小猫。"}),
        ("choice", {"stem": "小红、小丽、小华三人，一个喜欢画画，一个喜欢唱歌，一个喜欢跳舞。小红不喜欢画画，小丽喜欢唱歌。小华喜欢（ ）。", "correct": "画画", "distractors": ["唱歌", "跳舞"], "rule": "小丽喜欢唱歌，小红不喜欢画画，所以小红喜欢跳舞，剩下画画是小华的。"}),
    ],
    "own_g2_075": [
        ("choice", {"stem": "小明、小刚、小丽分别喜欢足球、篮球、排球。小明不喜欢足球，小刚不喜欢篮球，小丽喜欢排球。小明喜欢（ ）。", "correct": "篮球", "distractors": ["足球", "排球"], "rule": "小丽喜欢排球，小明不喜欢足球，所以小明喜欢篮球，小刚喜欢足球。"}),
        ("choice", {"stem": "红、黄、蓝三个气球，一个是红色的，一个是黄色的，一个是蓝色的。小明拿的不是红气球，小红拿的是黄气球。小明拿的是（ ）。", "correct": "蓝气球", "distractors": ["红气球", "黄气球"], "rule": "小红拿的是黄气球，小明拿的不是红气球，所以小明拿的是蓝气球。"}),
        ("choice", {"stem": "小猫、小狗、小兔分别住在 1 楼、2 楼、3 楼。小猫不住 1 楼，小狗住 2 楼。小兔住（ ）。", "correct": "1 楼", "distractors": ["2 楼", "3 楼"], "rule": "小狗住 2 楼，小猫不住 1 楼，所以小猫住 3 楼，小兔住 1 楼。"}),
        ("choice", {"stem": "语文、数学、英语三门课，一个在上午第一节，一个在上午第二节，一个在下午第一节。语文不在上午第一节，数学在上午第二节。英语在（ ）。", "correct": "上午第一节", "distractors": ["下午第一节", "上午第二节"], "rule": "数学在上午第二节，语文不在上午第一节，所以语文在下午第一节，剩下上午第一节是英语的。"}),
    ],
    "own_g2_076": [
        ("choice", {"stem": "小明、小红、小刚三人，一个戴红帽子，一个戴黄帽子，一个戴蓝帽子。小明戴的不是红帽子，小红戴的是黄帽子。小刚戴的是（ ）。", "correct": "红帽子", "distractors": ["黄帽子", "蓝帽子"], "rule": "小红戴的是黄帽子，小明戴的不是红帽子，所以小明戴的是蓝帽子，小刚戴的是红帽子。"}),
        ("choice", {"stem": "小华、小丽、小明三人，一个会游泳，一个会跳舞，一个会唱歌。小华不会游泳，小丽会跳舞。小明会（ ）。", "correct": "游泳", "distractors": ["跳舞", "唱歌"], "rule": "小丽会跳舞，小华不会游泳，所以小华会唱歌，小明会游泳。"}),
        ("choice", {"stem": "小刚、小强、小明三人，一个跑得最快，一个跑得第二快，一个跑得最慢。小刚不是最快的，小强是最慢的。小明是（ ）。", "correct": "最快的", "distractors": ["第二快", "最慢"], "rule": "小强是最慢的，小刚不是最快的，所以小刚是第二快，小明是最快的。"}),
        ("choice", {"stem": "小红、小蓝、小绿三人，一个穿红衣服，一个穿蓝衣服，一个穿绿衣服。小红不穿红衣服，小蓝穿蓝衣服。小绿穿（ ）。", "correct": "红衣服", "distractors": ["绿衣服", "蓝衣服"], "rule": "小蓝穿蓝衣服，小红不穿红衣服，所以小红穿绿衣服，剩下红衣服是小绿的。"}),
    ],
}


SPECS = {**SPECS_SHANG, **SPECS_XIA}

# ---------------------------------------------------------------------------
# 分发器与主流程
# ---------------------------------------------------------------------------


def q_time2(point_id, rng, p):
    """几时几分：按时针、分针的位置读时间（分针 5 分一格）。"""
    hour = sample(rng, p["hour"])
    minute = sample(rng, p["minute"])
    stem = f"钟面上时针走过 {hour}，分针指着 {minute // 5}，是（ ）。"
    return {"point_id": point_id, "kind": "time2",
            "stem": stem, "answer": fmt_time(hour, minute),
            "verify": {"kind": "time2", "hour": hour, "minute": minute}}


def q_choice_time2(point_id, rng, p):
    """几时几分（三选一）：选项是不同时针位置的同一分钟时间。"""
    hour = sample(rng, p["hour"])
    minute = sample(rng, p["minute"])
    correct = fmt_time(hour, minute)
    distractors = [fmt_time(((hour + d - 1) % 12) + 1, minute) for d in (1, 2, 11)]
    options, correct_idx = make_options(rng, correct, distractors)
    stem = f"钟面上时针走过 {hour}，分针指着 {minute // 5}，是（ ）。"
    return {"point_id": point_id, "kind": "choice_time2",
            "stem": stem, "options": options, "answer": correct,
            "verify": {"kind": "choice_time2", "hour": hour, "minute": minute,
                       "options": options, "correct": correct_idx}}


def q_time_add(point_id, rng, p):
    """经过时间（加）：从出发时间起经过若干分钟，到达时间是几点。"""
    hour = sample(rng, p["hour"])
    minute = sample(rng, p["minute"])
    add = sample(rng, p["add"])
    t1 = fmt_time(hour, minute)
    total = hour * 60 + minute + add
    h2 = total // 60
    m2 = total % 60
    if h2 > 12:
        h2 -= 12
    if h2 == 0:
        h2 = 12
    stem = f"小明 {t1} 从家出发，走了 {add} 分钟，到学校是（ ）。"
    return {"point_id": point_id, "kind": "time_add",
            "stem": stem, "answer": fmt_time(h2, m2),
            "verify": {"kind": "time_add", "hour": hour, "minute": minute, "add": add}}


def q_time_diff(point_id, rng, p):
    """经过时间（减）：从开始时间到结束时间，一共经过了多少分钟。"""
    for _ in range(500):
        h1 = sample(rng, p["h1"])
        m1 = sample(rng, p["m1"])
        h2 = sample(rng, p["h2"])
        m2 = sample(rng, p["m2"])
        t1 = h1 * 60 + m1
        t2 = h2 * 60 + m2
        if t2 <= t1:
            continue
        stem = f"从 {fmt_time(h1, m1)} 到 {fmt_time(h2, m2)} 经过了（ ）分钟。"
        return {"point_id": point_id, "kind": "time_diff",
                "stem": stem, "answer": t2 - t1,
                "verify": {"kind": "time_diff", "h1": h1, "m1": m1, "h2": h2, "m2": m2}}
    raise ValueError(f"无法采样经过时间：{p}")


def q_div_rem(point_id, rng, p):
    """有余数的除法算式：a ÷ b = 商……余数。"""
    for _ in range(500):
        a = sample(rng, p["a"])
        b = sample(rng, p["b"])
        if a % b == 0:
            continue
        q, r = divmod(a, b)
        stem = f"{a} ÷ {b} = （ ）……（ ）"
        return {"point_id": point_id, "kind": "div_rem",
                "stem": stem, "answer": f"{q}……{r}",
                "verify": {"kind": "div_rem", "a": a, "b": b}}
    raise ValueError(f"无法采样有余数除法：{p}")


def q_unit_convert(point_id, rng, p):
    """单位换算：按进率换算（米/厘米、克/千克），结果必须为整数。"""
    value = sample(rng, p["value"])
    rates = p["rates"]
    ans = value * rates[p["from"]] // rates[p["to"]]
    stem = f"{value} {p['from']} = （ ）{p['to']}"
    return {"point_id": point_id, "kind": "unit_convert",
            "stem": stem, "answer": ans,
            "verify": {"kind": "unit_convert", "value": value,
                       "from": p["from"], "to": p["to"], "rates": rates}}


def q_perm2(point_id, rng, p):
    """简单排列：用 3 个不同数字组成两位数（十位不能是 0）。"""
    digits = list(p["digits"])
    n = len(digits)
    count = sum(n - 1 for d in digits if d != 0)
    shown = "、".join(str(d) for d in digits)
    stem = f"用 {shown} 三个数字可以组成（ ）个不同的两位数。"
    return {"point_id": point_id, "kind": "perm2",
            "stem": stem, "answer": count,
            "verify": {"kind": "perm2", "digits": digits}}


def q_handshake(point_id, rng, p):
    """简单组合：n 个人每两人握一次手，一共握几次。"""
    n = p["n"]
    stem = f"{n} 个小朋友每两人握一次手，一共握（ ）次手。"
    return {"point_id": point_id, "kind": "handshake",
            "stem": stem, "answer": n * (n - 1) // 2,
            "verify": {"kind": "handshake", "n": n}}


def q_approx(point_id, rng, p):
    """近似数：按四舍五入精确到百位或千位。"""
    num = sample(rng, p["num"])
    to = p["to"]
    ans = (num + to // 2) // to * to
    stem = f"{num} 的近似数是（ ）（精确到 {to}）。"
    return {"point_id": point_id, "kind": "approx",
            "stem": stem, "answer": ans,
            "verify": {"kind": "approx", "num": num, "to": to}}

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
    "time2": q_time2,
    "choice_time2": q_choice_time2,
    "time_add": q_time_add,
    "time_diff": q_time_diff,
    "div_rem": q_div_rem,
    "unit_convert": q_unit_convert,
    "perm2": q_perm2,
    "handshake": q_handshake,
    "approx": q_approx,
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
        q["id"] = f"own_g2_q{i:03d}"

    def order_q(q):
        d = {"id": q["id"], "point_id": q["point_id"], "kind": q["kind"], "stem": q["stem"]}
        if "options" in q:
            d["options"] = q["options"]
        d["answer"] = q["answer"]
        d["verify"] = q["verify"]
        return d

    questions = [order_q(q) for q in questions]
    with open(OWN_DIR / "own-grade2-points.json", "w", encoding="utf-8") as f:
        json.dump(points, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(OWN_DIR / "own-grade2-questions.json", "w", encoding="utf-8") as f:
        json.dump(questions, f, ensure_ascii=False, indent=2)
        f.write("\n")
    n_shang = sum(1 for p in points if p["volume"] == "上")
    n_xia = sum(1 for p in points if p["volume"] == "下")
    n_edges = sum(len(p["prerequisites"]) for p in points)
    print(f"知识点：{len(points)} 个（上 {n_shang} / 下 {n_xia}）")
    print(f"先修边：{n_edges} 条")
    print(f"题目：{len(questions)} 道")
    print(f"写入：{OWN_DIR / 'own-grade2-points.json'}")
    print(f"写入：{OWN_DIR / 'own-grade2-questions.json'}")


if __name__ == "__main__":
    main()
