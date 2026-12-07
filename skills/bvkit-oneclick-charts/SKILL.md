---
name: bvkit-oneclick-charts
display_name: '数据可视化一键出图'
display_name_en: 'One-Click Data Visualization'
description: '把一份表格（Excel/XLSX/CSV/JSON）或一句需求，变成一张带审计的静态图，或一份自动生成、可打印的 HTML 分析报告。用户说"画个柱状图/条形图/饼图""画个折线图/趋势图""做个数据可视化""把这份数据画成热力图/聚类热力图/散点图/网络图/词云/矩阵/多阶段桑基图/集合交集图/弦图/瀑布图/森林图/ROC曲线""这个数据该用什么图""生成一份数据分析报告""把这份 Excel 出成 HTML 报告""自动分析并出报告""出一张能核对口径的图""画图但别补零、别用双轴""给报告或 PPT 配张图"时使用。输出 png/svg/pdf/wav/gif/html。不用于海报、插画、写实图片和纯装饰图。'
description_zh: '把 Excel/CSV/JSON 数据表或一句话变成静态图或 HTML 分析报告。静态图支持柱状图、饼图、折线趋势图、热力图、散点图、网络图、桑基图（含多阶段）、弦图、瀑布图、森林图（meta 分析）、矩阵图、词云、小倍数、集合交集图（UpSet）、带聚类树的热力图、ROC 曲线等 26 种，PNG/SVG/PDF 任选。HTML 报告自动做数据体检、机械选图，每张图附口径审计卡和不可信提示，单文件可打印为 PDF。柱状图强制 0 基线、饼图超 8 类合并「其他」、森林图校验置信区间上下限、补零与缺失会被标注拦下。适合数据分析、周报月报、PPT 与论文插图。'
description_en: 'Turns an Excel/CSV table or a plain-language intent into an audited static chart or a single-file HTML analysis report. Static charts include bar, pie, line trend, heatmap, clustered heatmap with dendrograms, scatter, network, multi-stage Sankey, UpSet plot, chord, waterfall, binary ROC, forest plot, matrix, word cloud and small multiples. The report profiles the table, picks charts mechanically, attaches an audit card to every chart, and lists what cannot be trusted. Exports PNG/SVG/PDF/HTML. Bars are pinned to a zero baseline, pies cap at 8 slices with an auto Other bucket, forest plots validate CI bounds, and zero-fills and missing cells are flagged. For data analysis, reports, slides and papers; not for posters or decorative art.'
version: '3.0.0'
author: 'shengjuntu'
allowed-tools:
  - Bash
  - Read
  - Write
tags:
  - 数据可视化
  - 图表
  - 柱状图
  - 饼图
  - 趋势图
  - 热力图
  - 聚类热力图
  - ROC曲线
  - 散点图
  - 网络图
  - 桑基图
  - 集合交集图
  - 弦图
  - 瀑布图
  - 森林图
  - meta分析
  - 词云
  - Excel
  - CSV
  - 数据分析
  - HTML报告
  - 自动分析报告
examples_zh: ['把这份 Excel 生成一份带口径审计的 HTML 分析报告', '比较两套语音检测方案的 ROC，找出误报率不超过 1% 时的阈值', '用这份表画出用户从获客、注册、试用到付费的多阶段桑基图']
examples_en: ['Generate a single-file HTML analysis report with audit cards for this Excel table', 'Compare two speech detectors with ROC curves and find thresholds at up to 1% FPR', 'Draw the acquisition-to-payment journey as a multi-stage Sankey']
compatibility: 'python3.9+ 与 matplotlib、numpy；网络需 networkx，词云需 wordcloud，读取 XLSX 需 pandas 与 openpyxl，聚类热力图需 SciPy；HTML 报告为单文件，内嵌图片，可用浏览器打印为 PDF；需系统 CJK 字体（缺失直接报 BV_FONT 中止）。'
---

# 数据可视化一键出图

## 一句话

给一份数据 + 一句“我想看什么”，出一张图，旁边附一份审计；或者一句话生成一份 HTML 分析报告（数据体检、机械选图、每图审计卡、不可信提示）。

## 30 秒上手

```bash
python3 scripts/cli.py guide                    # 我该选哪种图？列出全部类型和所需数据
python3 scripts/cli.py render --spec references/ex_trend.json   # 直接跑一份现成例子
python3 scripts/cli.py render --spec my.json    # 出图 + 审计
python3 scripts/cli.py report --spec references/ex_report.json  # 出 HTML 分析报告
python3 scripts/cli.py review --spec my.json    # 只检查配置，不出图
python3 scripts/cli.py selftest                 # 13 个内置样例 + 5 个反例
```

最小 spec 只要三样：**画什么（kind）、数据在哪、哪列是什么**。不想自己写，就照抄 `references/ex_<kind>.json` 再改 `data.path`。

```json
{
  "kind": "trend",
  "out": "out/sales",
  "data": {"path": "sales.csv"},
  "params": {"x": "month", "series": [{"name": "销量", "y": "value"}]}
}
```

## HTML 报告模式（v3.0）

不想逐张图挑类型时，用 `report` 一句话生成一份单文件报告：

```json
{
  "kind": "report",
  "title": "2024 上半年销售分析",
  "out": "out/sales_report",
  "data": {"path": "sales.csv"},
  "params": {"max_charts": 4}
}
```

```bash
python3 scripts/cli.py report --spec my_report.json
```

报告包含四块：**数据体检**（列类型、缺失、混合类型、年月陷阱）、**自动选图**（时间→趋势、类别+数值→柱状图、两类别→交叉计数、多数值→相关性矩阵）、**每图审计卡**（规则通过/未满足/待复核）、**不可信提示**（明确列出哪里不能下结论）。图片内嵌在 HTML 里，浏览器直接打印为 PDF；同目录还会写一份 `.audit.json`。

自动选图只按字段类型机械判断，**不推断业务因果**，也不替用户决定指标口径。

## 选哪种图（不需要记章节号）

| 你想看什么 | `kind` | 你需要有什么数据 |
| --- | --- | --- |
| 自动生成一份带审计的 HTML 报告 | `report` | 一份表格即可，自动识别时间/数值/类别列 |
| 类别之间比高低 | `bar` | 一列类别 + 一列数值（可多列做分组柱） |
| 各部分占多少 | `pie` | 一列类别 + 一列数值 |
| 随时间的走势 | `trend` | 一列时间 + 一列数值（可再加一列事件文字） |
| 比较分类器与阈值 | `roc` | 一列真实二分类标签及一个或多个得分列 |
| 按相似性同时重排样本和指标 | `cluster_heatmap` | 一列样本名，至少两列数值指标 |
| 两个类别的交叉计数 | `heatmap` | 两列分类（或已交叉计数的三列） |
| 期望和实际差在哪 | `compare` | 期望一组关系 + 实际一组，或两列期望/实际值 |
| 多变量的整体形态 | `matrix` | 若干行若干列的多变量数值 |
| 谁和谁一起出现 | `cooccurrence` | 实体成对出现，或共现计数 |
| 按时间窗聚合的位置分布 | `window_heatmap` | 一列时间 + 一列位置/类别 |
| 关系网络、谁连谁 | `network` | 两列节点（一行一条关系） |
| 变化从哪来、被什么吃掉 | `waterfall` | 一列类别 + 一列增减值（可标期初/期末） |
| 流量从哪来、经过哪些阶段 | `sankey` | 两列节点加权重，或按顺序排列的阶段列加可选权重 |
| 比较多份名单的重叠 | `upset` | 每列一份名单，或两列记录成员和名单的归属明细 |
| 多方关系一眼看完 | `chord` | 两列节点 + 一列权重（与 network 同格式） |
| 两期是否相似 | `similarity` | 两期相似度或两期指标 |
| 分布与异常点 | `scatter` | 两列坐标，或两个可投影的数值 |
| 分渠道/分类对比，缺口要看出来 | `facets` | 一列分类 + 一列时间 + 一列数值 |
| 一条路怎么走的 | `route` | 一列顺序 + 两列坐标 |
| 起点终点与路线 | `map` | 起点/终点/节点坐标 |
| 词的重要性 | `wordcloud` | 一列词 + 一列权重 |
| 三维数据内部长什么样 | `volume` | 三维网格数值 |
| 过程怎么演变 | `animation` | 逐帧实体位置或状态 |
| 数值与声音怎么对应 | `soundmap` | 一列数值序列 |
| 这图本身站不站得住 | `review` | 已有图或 spec（只出评审清单，不产图） |

完整说明与所需数据可用 `python3 scripts/cli.py guide` 现场打印；某个类型的必做口径用 `python3 scripts/cli.py inspect trend`。

### 按你平时的说法找（不懂术语也能对上）

| 你可能会这么说 | 用哪个 `kind` |
| --- | --- |
| 自动生成报告、把这份表出成 HTML 报告、自动分析并出报告 | `report` |
| 柱状图、条形图、谁多谁少、排名、比高低 | `bar` |
| 饼图、环形图、占比、构成、各占多少 | `pie` |
| 折线图、趋势、走势、随时间变化、月活/营收曲线 | `trend` |
| 图上标事件、标注某天发生了什么、涨跌原因 | `trend` + 事件列 |
| ROC 曲线、AUC、误报率、检出率、检测阈值 | `roc` |
| 聚类树、双向聚类、哪些样本或指标表现相似 | `cluster_heatmap` |
| 热力图、颜色深浅、哪块最密 | `heatmap` |
| 日历热力图、按时段/小时分布 | `window_heatmap` |
| 散点图、聚类、异常点、相关性 | `scatter` |
| 关系图、谁连谁、网络、连线、共现 | `network` / `cooccurrence` |
| 瀑布图、变化拆解、增长归因、营收拆解 | `waterfall` |
| 森林图、meta 分析、效应量、置信区间、合并效应、OR/RR/HR | `forest` |
| 桑基图、用户路径、注册到付费、阶段流失 | `sankey`，多阶段用 `params.stages` |
| UpSet、名单重叠、只在 A 和 B、多个集合交集 | `upset` |
| 弦图、多方关系一圈、调用关系 | `chord` |
| 词云、高频词、关键词 | `wordcloud` |
| 矩阵、色块表、多指标一起看 | `matrix` |
| 期望 vs 实际、差距在哪、哪里空着 | `compare` |
| 路线、轨迹、从哪到哪、先后顺序 | `route` / `map` |
| 分渠道对比、每个渠道一张小图 | `facets` |
| 两期变化、改版前后、版本演进 | `similarity` |
| 三维数据切开看 | `volume` |
| 动图、过程怎么演变 | `animation` |
| 这图画得站不站得住 | `review`（只出清单，不产图） |

> `bar` 强制 0 基线、柱端标值；`pie` 最多 8 片，超出自动合并「其他」，零与负值不参与占比并单独记录。这两个类型不提供双轴与 3D——那是被审计拦掉的装饰。要海报、插画、写实图，请换其他技能。

**每种类型都配了一份能跑的例子**：`references/ex_<kind>.json` + 同目录下它自己的 csv。按“我想看什么”索引在 `references/examples.md`，每行写明数据长什么样、图上该看到什么、换成自己的数据要改哪几行。

## 多阶段桑基图

每行放一个对象的完整路径，或一组拥有相同路径的对象。按阶段顺序填 `params.stages`。
逐条记录可省略权重列，按行计数。汇总表用 `params.weight` 指定真实数量。
空值会显示为「缺失」。已知对象未进入下一阶段时，请在表中写明「未进入」等实际状态。
各阶段若只有独立汇总，先取得同一批对象的路径明细，因为独立汇总无法确定跨阶段去向。

直接运行 `python3 scripts/cli.py render --spec references/ex_sankey_stages.json --strict`。
JSON 审计包含各阶段、相邻转移和完整路径的汇总。

## 名单交集图（UpSet）

用 `params.set_columns` 指定并排的独立名单，列名是名单名称，单元格是成员编号。
每列可以独立排序，空白单元格跳过。也可用 `params.item` 和 `params.set` 指定两列式归属明细。
一个成员只算进其完整的组合，例如「仅 A 和 B」与「同时在 A、B、C」分别计数。
在 Excel 中将带前导零的编号存为文本。

示例见 [ex_upset.json](references/ex_upset.json)，参数和审计口径见 [params.md](references/params.md)。

## 带聚类树的热力图

用 `params.row_label` 指定唯一样本名，用 `params.columns` 选择至少两个数值指标。
单位或量级不同时可设 `scale: column_zscore`，比较每个样本在各指标上的相对高低。
先处理缺失值，再运行聚类。JSON 审计给出标准化参数、行列排序和合并距离。
示例见 [ex_cluster_heatmap.json](references/ex_cluster_heatmap.json)，可选算法见 [params.md](references/params.md)。

## ROC 曲线与阈值

用 `params.label` 指定真实标签列，`params.positive_label` 指定正类，`params.scores` 指定模型得分列。
得分方向为越高越倾向正类。比较多个模型时，使用真实标签和所有得分都齐全的共同样本。
要看误报率 1% 以内的表现，设 `params.max_fpr: 0.01`。图上标出各模型可达到的运行点，
同时导出阈值 CSV，包含各阈值的误报率、检出率与混淆矩阵四项计数。
示例见 [ex_roc.json](references/ex_roc.json)，完整参数见 [params.md](references/params.md)。

## spec 格式

必填三项：`kind`（或 `chapter`，见下文）、`out`、`data`。

```json
{
  "kind": "trend",
  "out": "out/sales",
  "formats": ["png", "svg"],
  "title": "销量与促销节点",
  "note": "示例数据，n=5",
  "date_format": "ym",
  "date_columns": ["month"],
  "data": {"path": "sales.csv"},
  "params": {
    "x": "month",
    "series": [{"name": "销量", "y": "value"}],
    "events": {"col": "event", "at": "month", "cat": "cat"}
  }
}
```

- `data` 三选一：`{"path": "x.csv"}`、`{"path": "x.xlsx", "sheet": "S1"}`、`{"rows": [...]}`。
- `data.path` 相对 spec 所在目录解析，所以 spec 和 csv 放一起就能直接跑。
- `out` 不要带扩展名；相对路径按**当前工作目录**解析，运行时会打印绝对路径（audit 里也记 `output`）。
- `formats` 只接受 png/svg/pdf/wav/gif（大小写不敏感，重复自动去重）；写错会直接报错，不会静默换成别的格式。
- 退出码：0 成功；1 环境/参数错误；2 数据核验失败；3 评审拦截。`--force` 可越过 2/3，但审计留痕。
- 要精确复刻某一章的方法时，把 `kind` 换成 `"chapter": "02"` 即可，两者等价（kind 只是一层更好懂的别名）。

## 内置口径（不通过参数关闭）

这些是硬规则，违反会报 `BV_SPEC` 或直接拒绝渲染：

- 计数/规模类 **0 基线**；关闭必须给 `baseline_reason`。
- **无双 y 轴**（量级不同就拆面板）。
- 缺失格 **文字/虚线标注，不补零**；小倍数缺失处折线断开。
- 网络 0 度节点 **单列**，不混入布局。
- 地图多轨迹共起点时 **只标一个“共起点”**，终点用编号 + 图例。
- 体数据切片 **过峰值**，三片 **共用同一值域** + 各自 colorbar。
- 动画 **必须同时出静态替代**（起止帧）。
- 随机布局/词云/动画 **固定 seed=42**。
- 字体缺失 → `BV_FONT` 报错并中止，不继续出图。

## 审计产物

每张图旁边生成两个文件：

- `<out>.audit.json` — 机器读：`chapter/renderer/output/data_source/n_records/checks/dropped/missing/params/limits`
- `<out>.audit.md` — 人读：校验项表格 + 丢弃项 + 限制声明

`checks` 里必然出现这些键，交付时可直接引用：

```json
{"zero_baseline": true, "dual_axis": false, "missing_not_zeroed": true,
 "date_columns": 1, "seed": 42, "font": "WenQuanYi Micro Hei", "rows": 5}
```

## 想回查章节

`kind` 与章节是一一映射，`python3 scripts/cli.py list` 打印全表；`inspect 02` 与 `inspect trend` 输出同一组口径规则。章节只在 `audit.json` 里留作溯源，不是使用前提。

## 出错怎么办

| 码 | 含义 | 处理 |
| --- | --- | --- |
| `BV_FONT` | 找不到 CJK 字体 | 装 fonts-wqy-microhei，或 spec 里给 `font_path` |
| `BV_DATA` | 文件缺失/编码无法识别/空表/JSON 结构不对 | 按提示换文件或转码 |
| `BV_SPEC` | 缺 params 必需字段、kind 不认识、依赖未装 | 按提示补字段或装依赖 |
| 退出码 2 | 数据核验有 error（重复主键等） | 看 stdout 的 issues；确认无误再 `--force` |
| 退出码 3 | 评审拦截（双轴、无理由截断基线、动画无静态替代） | 改配置；不要用 `--force` 掩盖 |

## 环境前置

```bash
python3 -m pip install matplotlib numpy
python3 -m pip install networkx wordcloud     # 仅 network/cooccurrence 与 wordcloud 需要
sudo apt-get install -y fonts-wqy-microhei    # 或把 ttc 放到 ~/.local/share/fonts/
```

自测：`python3 scripts/cli.py selftest`（13 个样例 + 5 个反例，缺可选依赖只 SKIP 不 FAIL）；
边界回归：`python3 tests/edge_cases.py`（空表、列名写错、时间格式、formats 大小写等 10 项）。

无 sudo 时把字体文件放到 `~/.local/share/fonts/wqy-microhei.ttc` 即可；也可在 spec 里用 `font_path` 指定绝对路径。

## 权限与数据用途

- 只读：spec 指定的 csv/json/xlsx 数据文件、`references/` 下的参数表与示例。
- 只写：spec 里 `out` 指定的输出前缀（`.png/.svg/.pdf/.wav/.gif` 与 `.audit.json/.audit.md`）。
- 不联网：无 HTTP 请求、无遥测、不上传数据。
- 不读用户目录之外的内容；不写系统路径。
- 依赖在本地执行，`seed` 固定，同一输入同一输出。

## 边界（明确不做）

- `review` 不产图：它的产出是评审清单与改版建议。
- 不做交互式图表（D3/ECharts）：本包交付静态图 + 审计。
- 不做“任意数据 → 任意图”的通用绘图：类型由 `kind` 决定，避免口径漂移。
