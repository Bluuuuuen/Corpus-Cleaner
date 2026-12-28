# Corpus-Cleaner

> **Remove publication noise**

**Corpus-Cleaner** 是一个面向语料库语言学的学术论文 PDF → TXT 清洗工作流，尤其适合 ScienceDirect / Elsevier 风格的英文、双栏学术论文。目标不是简单复制 PDF 文字，而是**在不改写原文学术内容的前提下，恢复正确阅读顺序、章节层次和自然段边界，清除出版和排版噪音，尽可能保留公式及科学符号**，得到适于 WordSmith、AntConc 等工具处理的 UTF-8 语料。

**English introduction.** Corpus-Cleaner helps turn scholarly PDFs into corpus-ready UTF-8 plain text. Its target format retains the abstract, scholarly body, original numbered section headings, paragraph boundaries, in-text citations, and source-verifiable scientific expressions. Publication metadata, page headers and footers, tables and figures, captions, keywords, standalone nomenclature lists, acknowledgments, declarations, appendices, and reference lists are removed from the cleaned corpus. Double-column order, wrapped lines, and end-of-line hyphenation require careful reconstruction. **Automatic extraction is a first pass, not a guarantee of error-free or lossless conversion; source-PDF review remains essential.**

> **重要区分：目标标准 ≠ 当前自动处理能力。** 下文“目标清洗规范”描述经人工复核后应达到的交付状态；当前脚本生成的是**清洗初稿**和审计记录。复杂公式、上下标、真正的段落边界、双栏错序与误删内容仍须对照 PDF 人工确认。不要把未经核对的输出声称为最终无误语料。

## 清洗后的 TXT 应是什么样的？

```text
Abstract
[原文摘要完整占一行，不含论文题目、作者及关键词]

1. Introduction
[第一个原始自然段完整占一行。PDF视觉换行已合并。]
[第二个原始自然段完整占一行。]

2. Challenges for gas turbines
[本节第一个正文自然段。]

2.1. Thermal efficiency
[该小节第一个正文自然段。]
```

*方括号是示意占位符，实际输出不包含这些文字。*

**目标格式约束：** 第一行严格是 `Abstract`；第二行是完整摘要，摘要和第一个正文标题之间**空一行**。一个原始自然段占一个文本行，**普通段落之间不留空行**，段首无缩进或 Tab。保留所有编号章节标题的原编号、原大小写和标点；标题独占一行，标题**前**留空行，标题后直接接正文。最后一行应为最后一个学术正文段落，而不是参考文献。

**文件命名：** 清洗后的单篇 TXT 应以**完整论文题名**命名，保留正常空格，避免用 `_`、`%20`、期刊缩写、DOI或序号代替题名。仅对操作系统不允许的文件名字符进行必要替换。编码应为 **UTF-8（无 BOM）**。注意：当前批处理工具的**输入文件**仍使用 `IJMTM+2026-1.pdf` 等归档编号格式；这是输入编号规则，不代表最终清洗 TXT 的理想标题命名。

## 具体保留和删除规则

| 原 PDF 内容 | 清洗 TXT 目标处理 | 边界说明 |
|---|---|---|
| **Abstract** | **保留** | `Abstract` 独立一行；完整摘要紧接下一行 |
| **Introduction 至 Conclusion / Summary 正文** | **保留** | 不翻译、改写、缩写或任意删减 |
| **一级、二级、三级及更深章节标题** | **保留** | 例：`1. Introduction`、`2.1. Thermal efficiency`，原样编号和大小写 |
| **原始自然段、编号列表、项目条目** | **保留** | 各自然段／独立条目各占一行，维持原始顺序 |
| **正文内的引用标记** | **保留** | `[1]`、`[1,2]` 等引用不因删除References而消失 |
| **正文对图表的正常论述** | **保留** | `As shown in Fig. 2 ...` 仍属于原文正文 |
| **原文科研数字、单位、化学式、变量与公式编号** | **保留并校对** | 无法确认时标记待审，不得猜测或悄悄删除 |
| 论文题名页、作者、机构、邮箱、期刊、DOI、出版日期、版权与许可声明 | **删除（清洗正文）** | 所需书目信息可另存 Excel 元数据 |
| Keywords、Article Info、Contents / 目录 | **删除** | 但摘要本身保留 |
| 每页页眉页脚、重复作者、期刊运行标题、页码 | **删除** | 不应夹在跨页续段中 |
| 图形、图内文字、图例、坐标标签、Figure caption | **删除** | 不删除正文中正常提到该图的句子 |
| 表格、表题、表头、单元格文字数字、表注 | **删除** | 不把表格内容混进正文 |
| 独立 Nomenclature / Abbreviations 术语缩略语表 | **删除** | 正文中的术语解释句应保留 |
| 附录、CRediT、利益冲突、Data availability、Acknowledgments 和其他独立文末声明 | **删除** | 需核对真实正文结束点 |
| References 及其全部文献条目 | **删除** | 保留正文的数字引用标记 |
| PDF 文档属性、转换器附加说明和网页导航 | **删除** | 不得进入纯文本语料 |

## 排版、断词与数学符号：质量规则

- **双栏和跨页：** 根据原 PDF 先左栏、后右栏的实际阅读顺序重组；跨栏标题、摘要续页、跨页段落及图表附近需要专门复核。不能按错误的提取顺序把句子拼接。
- **视觉换行不等于自然段：** 合并 PDF 排版折行、移除软回车；不要拆句或误并两个自然段。
- **断词与连字符：** 例如 `recon-` + 换行 + `ciling` → `reconciling`；但 `low-carbon`、`state-of-the-art`、`Ni-based` 应保留真实连字符。疑难处查验原 PDF。
- **空白与编码：** 清理冗余空格、Tab、零宽字符、不间断空格和异常全角 ASCII 标点；保留原文确有含义的标点及科学记号。
- **公式与化学式：** 核对 `CO₂`、`H₂O`、`NH₃`、`m³`、`s⁻¹`、希腊字母、反应箭头和正文编号公式，确保下标／上标来自 PDF 的真实位置，**不能随意把 `^`、`_`、`*` 当作排版替代品**。
- **数学重音符：** 例如 `f̂ᵢ` 的帽号、`ṁ` 的上点必须附着在正确字符上；还要检查上横线、波浪线和游离组合字符。无法在纯 TXT 中忠实表达的复杂二维公式，应说明限制并人工核对，**不得编造**。
- **文字忠实性：** 不擅自更换原文拼写、英美变体、术语和文献引用格式。纯文本不是改写工具。

## 处理前后示例（文本示意，非测评数据）

| PDF 提取时可能出现的噪音 | 目标清洗效果 |
|---|---|
| `D. Pashchenko  Progress in Energy and Combustion Science ...` 等重复页眉 | 删除，与正文分离 |
| `recon-`（换行）`ciling` | `reconciling` |
| `The gas turbine operates`（视觉换行）`at high temperature.` | `The gas turbine operates at high temperature.`（同一自然段占一行） |
| `Table 2` 表头与单元格数据 | 删除；正文中 `Table 2 illustrates ...` 仍保留 |
| `CO2`（提取时丢失下标） | 对照原 PDF 后恢复为 `CO₂` |
| `References` 及几十条书目 | 删除；正文 `[12]` 保留 |

这里是**清洗规则示意**，不是声称现有程序对每篇 PDF 都能自动做到上述结果。真实的 Before/After 截图应展示同一篇论文的原始页与其最终 TXT，并标出 PDF 页码和文本行号。

## 质量评估与试用计划（尚未完成，不虚构结果）

**20 篇随机人工核查：** 从已处理论文建立抽样清单，记录固定随机种子，无放回抽取 20 篇，逐页比对原 PDF 与最终 TXT，并报告样本量及各指标的分母。

- **断词错误率：** 错接、漏接或错误删除真实连字符的次数 ÷ 所有经核查的断词处理机会数。
- **漏段率：** 本应保留却完全缺失的自然段数 ÷ PDF 中应保留自然段总数。
- **误删率：** 错误删除的应保留文本单元数 ÷ 应保留文本单元总数；文本单元定义为自然段、标题、列表条目及编号公式，最好按类分别汇报。

另记录双栏错序、公式损坏和图表残留。**目前没有经过实际核对的20篇错误率，故不填写百分比。**

**2–3 位同学试用：** 邀请未参与编写的同学独立安装、处理样例论文，记录系统环境、操作步骤、报错、难懂的参数、输出问题及原话反馈；每条反馈对应 GitHub Issue 或修改记录和复测结果。**目前不声称已有真实试用反馈。**

## 当前实现与目标之间的界限

当前批处理脚本会生成**原始提取版本、自动清洗初稿、归档 PDF、审计记录及 Excel 台账**。其中有些自动步骤（如依据摘要标记提取、部分页眉图注过滤、参考文献截断）已经实现，但**人工逐页审核、复杂数学式恢复、段落边界精确判定、完整标题命名与删除边界确认并非全部由脚本自动保证**。请以 `record.json` 和 `output/errors.log` 判断尚需复核的项目。不要用 README 的目标规范替代程序测试结果。

## 第一次运行

1. 下载本分支 ZIP 并完整解压。安装 Python 3.11 至 3.13，Windows 安装时勾选 Python Launcher。首次运行需要联网安装依赖。
2. 将论文副本放进 input 文件夹，按 IJMTM+2026-1.pdf、PECS+2025-2.pdf 这样的格式命名。加号前是期刊简称，横线后是期刊当年的唯一正整数编号。
3. Windows 双击 run.bat，macOS 双击 run.command。若无法双击，在终端输入 cd 加一个空格，拖入解压目录后回车，再运行 sh run.command。Linux 也可运行 sh run.command。
4. 打开 output 查看结果。下次放入新文件，关闭 Excel 后再次启动。原始输入保留，重复运行跳过相同编号和内容，不覆盖人工修订。冲突或失败见 errors.log。若只需重新计数，直接重跑。

| 输出位置 | 内容 |
|---|---|
| 期刊/年份/编号 | 原 PDF、清洗 TXT 和 record.json 核查记录 |
| 【未清洗】期刊/年份/编号 | 按页保留文字层的 TXT，尽可能补充 OCR |
| 元信息统计.xlsx | 中英对应、细分领域两个工作表 |

## 如何复核

先看 errors.log，再看 record.json 中的 review。每项依次为 PDF 页码、清洗 TXT 行号、原因及可选摘录，空行号表示整页提示或已截去的内容。默认使用英文 OCR。图片和扫描件需另装 Tesseract 和语言包，设置 TESSDATA_PREFIX 指向 tessdata 文件夹，OCR_LANG 可设为 chi_sim+eng。识别可能出错，缺少 OCR 时图内文字可能缺失。

自动程序适合带文字层的英文论文。它从摘要标记起提取，过滤部分重复页眉、图注和关键词，在识别到附录或参考文献标题时截断。双栏、复杂公式、跨行标题和脚注需要逐页核对。无摘要标记时会保留前置信息待核。请先人工验收，再用于研究。

Excel 按期刊简称、年份从新到旧、编号从小到大排序。题名从 PDF 属性或首页大字号文字推测，文件名最长取前 80 个字符。请核实题名和年份，将期刊简称改成全称，填写收集者、分类表和细分领域。重跑按 L 列归档编号保留 A、C、E、I、J 列，勿改动编号。F/G 统计含字母或数字的词项，连字符、撇号连接的词及小数算一个，独立标点和空白不计。K 统计非空白字符，含标点。

## 用 AI 进一步校对

可将整个工具目录命名为 corpus-cleaner，放在个人技能目录 ~/.codex/skills 下。在该工作副本中使用「请用 $corpus-cleaner 处理 input 并逐篇复核」。也可以直接复制[任务提示词](references/prompts.md)，结合[校对标准](references/quality.md)使用。[技能说明](SKILL.md)涵盖 PDF 校对、清洗边界、计数和台账维护。删除、截图、一次性平铺导出和 Git 操作属于按需提示词任务，不会随启动脚本执行。使用外部 AI 前请自行确认文献可分享范围。

开发者安装 requirements.txt 后运行 python test_demo.py 进行隔离测试。最后出现的编号冲突是预期的保护测试。
