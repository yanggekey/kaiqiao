# 内容来源记录（Content Provenance）

本文件只记录资产来源与现行声明原文，不作新的许可授予，不下法律结论。
拿不准的写“待杨哥确认”或“未核实”，不猜。

记录日期：2026-12-02。核对范围：本仓库当前工作区文件原文（文件头、
各年级 README、README.md、CONTENT-LICENSE.md、own-model-solutions.json
的 note / source 字段）及本地 git 记录。本地克隆为浅克隆（仅含 1 个提交，
HEAD 为 72b2471），git 历史中较早的提交对象不在本地，见第 3 项。

## 1. 自有题库（1–6 年级）

- **资产**：1–6 年级自有知识点目录与题库，共 428 个知识点、494 条先修边、
  1,712 道题（已逐文件清点：1 年级 65 点 / 92 边 / 260 题；2 年级 76 点 /
  86 边 / 304 题；3 年级 79 点 / 90 边 / 316 题；4 年级 78 点 / 85 边 /
  312 题；5 年级 64 点 / 71 边 / 256 题；6 年级 66 点 / 70 边 / 264 题）。
- **位置**：`src/lib/lesson/own/own-grade1–6-points.json`、
  `src/lib/lesson/own/own-grade1–6-questions.json`。
- **来源**：人教版小学数学各年级上下册公开课标单元目录（2012 版）＋原创编写 /
  程序生成。依据原文见各年级 README：1 年级 README 称编写依据只有两项——
  “人教版小学数学 1 年级上下册公开课标单元目录（2012 版……）”与“本目录脚本
  原创编写的文字与按规则程序生成的题目”；2–6 年级 README 有相同表述
  （5、6 年级注“2024 新版教材的单元结构如有调整，本批暂不覆盖”）。
  各年级 README 均称“不含任何第三方题库、知识图谱或外部数据集”。
- **生成器与验算脚本**：`src/lib/lesson/own/scripts/` 下的
  `generate-own-gradeN.py`（N=1–6，确定性生成）与 `verify-own-gradeN.py`
  （schema、逐题独立重算、覆盖、先修图、残留扫描）。生成器文件头原文：
  “依据：人教版小学数学 N 年级上下册公开课标单元目录（2012 版）＋原创 /
  程序生成。全部文字、题干、答案均为本脚本原创编写或由本脚本按规则程序生成；
  不含任何第三方题库、知识图谱数据。”
- **声明**：各年级 README 文件头原文为“© 2026 开窍. All Rights Reserved.”
  （2 年级 README 为 “All Rights Reserved. ……版权归开窍所有；未经授权，
  禁止他人使用、复制、分发或用于商业用途”）；`CONTENT-LICENSE.md` 第 5 节
  第三方表亦将 `src/lib/lesson/own/`（一至六年级 428 个知识点、1,712 道题、
  90 个单元母题解答）列为 “All Rights Reserved：未经授权禁止使用、复制、
  分发或商用；原创编写与程序生成，不含第三方数据”。
- **能否继续随公开仓发布**：按现行声明，上述文件以 All Rights Reserved
  保留权利随仓分发（即不授予使用许可），与第 3 项的 MIT / CC BY-NC 4.0
  通则不同。两点如实注明：
  1. JSON 数据文件本身为纯 JSON，无文件头注释；“All Rights Reserved”
     声明载于各年级 README 与 `CONTENT-LICENSE.md`，不在数据文件内。
  2. “新文件头为『郑州全览文化传媒有限公司 保留所有权利（All Rights
     Reserved）』”一句在 `src/lib/lesson/own/` 目录内**未找到**：该公司名
     文件头见于接入层代码文件（如 `src/lib/lesson/taxonomy.ts`、
     `src/lib/lesson/taxonomy-questions.ts`、`src/components/lesson/taxonomy-bank.tsx`、
     `src/lib/math/wishes.ts` 等），own/ 目录各文件仍署“开窍”。公司名是否
     应补进 own/ 文件头，**待杨哥确认**。

## 2. 历史记录：90 份母题解答

2026-12-03 杨哥确认移除这批存档。当前源码和发布包已排除该批步骤，单元母题沿用对应的自有诊断题答案。下文记录移除前的来源审查。

- **资产**：90 个单元的母题多步解答（已清点 `solutions` 数组确为 90 条）。
- **位置**：`src/lib/lesson/own/own-model-solutions.json`。
- **来源（按文件自身字段原文）**：
  - `note` 字段原文：“开窍自写的单元母题多步解答（90 个单元），原载于
    已删除的上游数据文件内的 solution_steps 字段；此处原样保全。本文件
    不含任何上游题干、知识点、先修边与诊断题。”
  - `source` 字段原文：“原上游数据文件内开窍自写 solution_steps
    （2026-12-01 提取）；上游诊断题与知识点已随文件删除，不在此保留。”
  - `license` 字段原文：“All Rights Reserved”。
- **上游背景**：上游文件为 xiaoyang111222/cn-math-taxonomy（CC BY-NC 4.0），
  含 294 个知识点、478 条先修边、1,176 道题；已于 2026-12-01 从仓库与网站
  彻底删除（见 `CONTENT_ROADMAP.md` 2026-12-01 条；本地 git 状态亦显示
  `src/lib/lesson/taxonomy-primary-math.json` 与
  `src/lib/lesson/taxonomy-questions.json` 已删除）。
- **声明**：本文件自身声明为 All Rights Reserved。
- **能否继续随公开仓发布**：只记录事实与现行声明，不下结论——
  1. 主张（自写）：文件 `note` / `source` 字段称这些步骤为“开窍自写”。
  2. 来源（旧上游文件内字段）：同上两字段亦称其“原载于已删除的上游数据
     文件内的 solution_steps 字段”“原样保全”“2026-12-01 提取”。
  3. 范围：按 `note` 字段，本文件不含任何上游题干、知识点、先修边与诊断题。
  4. 另有一处表述并存：`CONTENT-LICENSE.md` 第 5 节将 `src/lib/lesson/own/`
     整体（含这 90 份解答）描述为“原创编写与程序生成，不含第三方数据”，
     与本文件 `note` 字段所说的提取来源并存，两处原文均已如实抄录。
  5. 上述主张与来源并存，是否可继续随公开仓发布，**待杨哥确认**。

## 3. 代码与文档的现行许可

- **现行声明（原文引用）**：
  - `README.md` 第 121 行：“代码采用 MIT License。自 2026-10-29 起新发布、
    且作者有权授权的原创课程文字、讲解、题干模板、教学插图及宣传内容采用
    CC BY-NC 4.0……具体路径、混合文件和第三方例外见 CONTENT-LICENSE.md。”
  - `README.md` 第 123 行：“以 main@17a25022
    （17a25022bf02997f99564820c0b9f92a25bf8bca）为界，该提交及以前按 MIT
    发布的内容继续适用 MIT；之后新发布的可授权原创内容适用 CC BY-NC 4.0，
    继承的历史 MIT 内容不撤销原许可；第三方作品保留原许可。”
  - `CONTENT-LICENSE.md` 第 4 节：“本声明不追溯适用。以 main@17a25022
    （完整提交 17a25022bf02997f99564820c0b9f92a25bf8bca）为界：该提交及以前
    按 MIT 发布的内容继续适用 MIT；之后新发布且 yangge 有权授权的原创内容
    适用 CC BY-NC 4.0，代码仍适用 MIT。生效日期为 2026-10-29，提交边界优先；
    已获得的有效 MIT 权利不因本声明被撤回。未经修改而继承的历史 MIT 内容
    仍保留原有许可，不能通过构建或复制撤销许可。第三方作品按其原有许可。”
  - `CONTENT-LICENSE.md` 第 1 节：代码仍按根目录 LICENSE 中的 MIT License
    发布；根目录 LICENSE 为 MIT License（Copyright (c) 2026 xuanske）。
- **已记录的约束**：私有仓（如 kaiqiao-mp 等）的保留权利声明，无法收回历史
  版本已有效授予的权利。——此句作为已记录的约束写于此处；其依据是上述现行
  声明之间的关系描述，即 `CONTENT-LICENSE.md` 第 3–4 节与 `README.md`
  第 123 行的“历史已经有效授出的版权许可不追溯撤销”“已获得的有效 MIT
  权利不因本声明被撤回”“继承的历史 MIT 内容不撤销原许可”。具体定性
  **待杨哥确认**。另注：“kaiqiao-mp”一名未在本仓库工作区文件中找到，
  该私有仓的具体声明内容**未核实**。
- **未核实项**：17a25022 提交本身的提交信息未能在本地核对——本地克隆为
  浅克隆（仅含 1 个提交），`git show 17a25022bf02997f99564820c0b9f92a25bf8bca`
  报 “bad object”，该提交对象不在本地。上述边界表述以 `README.md` 与
  `CONTENT-LICENSE.md` 的原文引用为准。
