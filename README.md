# bv-skills v3.0.0

把 `beautiful-visualization-skills-v1.0.0`（1 个路由工作台 + bv-01~bv-20）重组为**一个可执行的 skill + 16 个渲染函数 + 审计产物**。

原包 21 个 skill 里 0 个 `.py/.sh/.js`，20 章方法是纯文档，执行时靠人读懂再手写脚本。
本包保留方法中的可判定部分并固化为代码，其余（分析判断、数据选期）仍由调用方决定。

## v3.0.0 HTML 报告模式（不再新增图表类型）

从 v3.0 起不再堆图表种类，改为在现有 29 章能力上加 `report` 子命令：
给一份数据表，自动做数据体检、按字段类型机械选图、复用既有渲染器与审计规则，
产出**单文件 HTML 报告**（图片内联 base64，浏览器打印即 PDF）。

和普通「自动分析」的区别是每章都带**审计卡**与**不可信提示**：
- 数据体检：行列数、字段类型、缺失、异常值、重复；
- 自动选图：时间+数值→趋势（同一时间点按均值聚合）、类别+数值→降序柱（0 基线）、两列类别→交叉计数热图（空格标缺失）、两列以上数值→相关性矩阵（常量列/样本不足跳过）；
- 每张图下方挂口径审计（0 基线、补零、双轴、CI 顺序、流量守恒等）；
- 不可信提示：数据体检警告和未满足/待复核的审计项集中列出，明确「这里不能直接下结论」；
- 同目录 `.audit.json` 记录体检、每图审计与失败图错误。

```bash
cd skills/bvkit-oneclick-charts
python3 scripts/cli.py report --spec references/ex_report.json
```

## v2.9.0 ROC 曲线与阈值导出

从一列真实二分类标签和若干模型得分生成 ROC 曲线及 AUC。
指定误报率上限时，图上标出所选的实际阈值，低误报区还可放大查看。
`.thresholds.csv` 导出所有阈值的检出率、误报率与混淆矩阵四项计数。
各模型使用同一批完整样本，审计记录缺失和排除数量。

```bash
cd skills/bvkit-oneclick-charts
python3 scripts/cli.py render --spec references/ex_roc.json --strict
```

示例比较两套模拟语音检测方案。在 1% 误报率限制下，两套方案分别检出 45% 和 60%。

## v2.8.0 带聚类树的热力图

一张「样本 × 指标」表生成带行列聚类树的热力图。相似的样本和指标自动排到一起，
可指定标准化方式、距离与连接方法。审核结果记录重排顺序、标准化参数和合并距离。

```bash
cd skills/bvkit-oneclick-charts
python3 -m pip install scipy
python3 scripts/cli.py render --spec references/ex_cluster_heatmap.json --strict
```

示例将 9 个模拟服务网点聚成 3 组，6 个业务指标聚成 3 对。

## v2.7.0 名单交集图（UpSet）

把多份名单并排放进一张 Excel 或 CSV，按成员 ID 比较精确重叠。
例如「只在 A 和 B」与「也在 C」分开计数。输入也支持成员和名单两列的归属明细。
图上展示最常见的组合，审计包含完整计数，以及可选的成员明细。

```bash
cd skills/bvkit-oneclick-charts
python3 scripts/cli.py render --spec references/ex_upset.json --strict
```

示例有 5 份活动名单和 67 位去重成员。其中 12 人只报了实战课和线上答疑。

## v2.6.0 多阶段桑基图

用一张路径表画出对象经过的连续阶段，例如获客、注册、试用和付费。
设置 `kind: sankey`，用 `params.stages` 指定列顺序。
逐条记录可直接计数，已经分组的数据可指定权重列。
图上每条色带在中间节点延续同一条路径，JSON 审计可以对照阶段节点、相邻转移和完整路径。
已有 `source` / `target` 两列写法继续适用于单段流向。

```bash
cd skills/bvkit-oneclick-charts
python3 scripts/cli.py render --spec references/ex_sankey_stages.json --strict
```

随包提供的示例用 400 位模拟用户展示四阶段路径，其中 143 位最终付费。

## 审计与示例修复

- 桑基图和弦图按有效正权重对账，记录汇总前后的总量以及每个来源的金额。
- 图表审计文件包含规则复核结果。CI 或自动化调用可以加 `render --strict`，明确失败的复核规则会使 CLI 返回 3，待复核项单独记录。
- `data.path` 相对 spec 所在目录解析，`out` 相对运行目录解析。在旧 spec 中使用工作目录相对路径的项目需要更新 `data.path`。
- 四个参数驱动的示例支持直接运行，自测分别报告通过、失败和跳过。

## v2.5.0 改了什么

本版新增**森林图（forest plot，meta 分析效应量图）**——普通软件（Excel）几乎做不出来、手工拼接又极易把置信区间写反的一类图。

- 每行一个研究：**方块 = 点估计**（面积随权重）、**横线 = 95% CI**、**竖虚线 = 无效线**、**菱形 = 合并效应**。
- 支持 OR / RR / HR / MD / SMD 尺度；OR/RR/HR 自动使用对数横轴、无效线 = 1，MD/SMD 无效线 = 0。
- 权重可选：提供则方块面积随权重变化；不提供则等大并明确注明「不虚构权重」。合并效应必须显式声明，未声明不编造汇总值。
- 新增 4 条审计规则：`ci_ordered`（CI 上下限与效应量合法性）、`ref_line_present`（无效线）、`pooled_declared`（合并效应声明）、`effect_scale_declared`（尺度口径）。
- 新增 `kind: forest`（章节 26）、示例 `ex_forest.json` 与 `forest_studies.csv`；关键词加入「森林图」「meta 分析」「效应量」「置信区间」「OR/RR/HR」。

验证：内置 selftest 13 章全通过；边界回归 26 项全通过（新增森林图 5 项）；森林图示例单独渲染通过，4 条规则全满足。

### v2.2.0 — v2.4.0 已并入本仓库

| 版本 | 新增 |
| --- | --- |
| v2.2.0 / v2.2.1 | 柱状图、条形图、饼图、环形图；0 基线、超 8 类合并「其他」、非正值剔除等审计 |
| v2.3.0 | 桑基图、弦图；流量守恒、阈值合并、零/负权重剔除 |
| v2.4.0 | 瀑布图；分项之和核对总变化，差额明确标注，绝不静默抹平 |

## v2.1.1 改了什么

v2.1.0 解决了「名称不直观」和「必须知道第几章才能出图」，但例子还是 5 份散点样例，只能当补充说明看。这一版把**例子本身当成说明书**：17 个类型每个都有一份能跑的 spec 和它自己的数据文件，照着改就能用。

| 问题 | 处理 |
| --- | --- |
| 例子只覆盖 5 个类型，其余要自己读参数表 | 17 个 `kind` 各一份 `ex_<kind>.json` + 自带 csv，共 18 份 spec（另加 1 份 `chapter` 写法） |
| 例子是补充材料，不是说明书 | `references/examples.md` 重写为按「我想看什么」检索的索引：每行给数据形状、该看到什么、换数据改哪几行 |
| 照抄例子仍会踩坑 | 修掉三处会让例子跑不出来或看不清的问题（见下表） |
| 图上的数字看不清 | 矩阵按底色亮度自动取黑/白字；关掉穿过色块的网格线 |
| 类别顺序反直觉 | 矩阵轴改为「数值轴升序、文本轴按首现顺序」，中文不再按码点排（原先是 电话→线上→门店） |

修掉的三处缺陷：

1. `render_multimodal` 把 csv 读出的字符串直接参与音高计算 → `TypeError`。现在统一转数值，非数值报 `BV_ERROR` 并指出是哪一格。
2. `render --spec` 碰到 `review`（01/20 章）直接报 `unknown renderer`。现在走「只评审、不产图」分支，退出码 0/2。
3. `review`/`validate` 不按 spec 目录解析 `data.path`，在包根以外运行就找不到 csv。现在先试 cwd、再试 spec 所在目录。

## v2.1.0 改了什么

v2.0.0 有两个使用层面的问题：市场名称「bvkit 一键出图」看不出是画什么图的；说明要求使用者先知道「第 02 章」才出图，而章节号是内部编号，对外部使用者没有意义。

| 问题 | 处理 |
| --- | --- |
| 名称不直观 | `display_name` 改为「数据图表一键出图」，中英描述改为按意图触发，不再以章节号开场 |
| 不知道选哪章 | 新增 `kind` 意图层（17 个）：`trend`/`heatmap`/`network`/`facets`/… 各自映射到 chapter，spec 只写 `kind` 即可出图 |
| 查不到该选什么 | 新增 `guide` 子命令，按「你想看什么」列出全部 kind 与所需数据形状 |
| 章节号丢失后口径复核失效 | `validate`/`review`/`render` 三处都把解析出的 chapter 注入 spec，规则复核不因用 kind 而跳过 |
| 名称改动波及已发布资产 | `name`（包标识 `bvkit-oneclick-charts`）保持不变，只改展示字段，市场 ID 与版本更新关系不受影响 |

`chapter` 仍可用，与 `kind` 等价；它现在只出现在 `audit.json` 里做溯源，不再是使用前提。

## 目录

```
bv-skills-v3.0.0/
└── skills/bvkit-oneclick-charts/
    ├── SKILL.md                 # agent 入口 + 市场字段（WorkBuddy 8 个必填项已齐）
    ├── scripts/                 # 17 个模块平铺（无子目录）
    │   ├── core.py              # 字体探测/调色板/audit/导出
    │   ├── validate.py          # 编码、类型、年月、缺失、重复、越界
    │   ├── routes.py            # 27 个 kind → 29 章 → renderer、每章口径规则
    │   ├── renderers.py         # timeseries/matrix/network/smallmultiples/geo/volume/multimodal/animation
    │   ├── renderers2.py        # scatter/wordcloud
    │   ├── renderers3.py        # bar/pie
    │   ├── renderers4.py        # chord/sankey
    │   ├── renderers5.py        # waterfall
    │   ├── renderers6.py        # forest（meta 分析森林图）
    │   ├── renderers7.py        # upset（集合交集图）
    │   ├── renderers8.py        # clustered heatmap（带行列树的热力图）
    │   ├── renderers9.py        # roc（二分类 ROC 与阈值导出）
    │   ├── report.py            # v3.0 HTML 报告：体检+自动选图+审计卡+不可信提示
    │   ├── review.py            # 渲染前静态评审 + 渲染后规则复核
    │   ├── selftest.py          # 13 个样例 + 5 个反例
    │   ├── cli.py               # guide/list/inspect/validate/review/render/report/selftest（入口）
    │   └── check_skill.py       # 按 WorkBuddy 规范自检本包
    ├── references/
    │   ├── examples.md          # 说明书：27 行「我想看什么 → 用哪个例子」索引
    │   ├── chapters.md          # 29 章 → 图元 → 参数 → 必做口径（回查用）
    │   ├── params.md            # 17 个模块参数表（含 report）
    │   ├── errors.md            # 错误码、退出码、"图不对但不报错"排查
    │   ├── ex*.json             # 29 份 spec（28 个 kind/chapter + 1 个 report）
    │   └── *.csv                # 22 份示例数据
    └── tests/
        └── edge_cases.py        # 51 项首跑边界回归（含 report 5 项）
```

目录取舍：`bvkit/`、`examples/` 顶层目录名不在 WorkBuddy 白名单内；且市场解析器**只接受两级目录**（根/一级/文件），三级会被判「目录层级超限」。因此 python 模块直接平铺到 `scripts/`（模块间用同目录 `import`，入口 `scripts/cli.py`），spec 与 csv 平铺到 `references/`。`SKILL.md` 位于包根层，zip 解开第一层即是它。

## 装什么

```bash
python3 -m pip install matplotlib numpy
python3 -m pip install networkx wordcloud   # 网络图和词云的可选依赖
python3 -m pip install pandas openpyxl      # 直接读取 .xlsx 时需要
python3 -m pip install scipy                # 聚类热力图需要
```

中文字体（缺了会 `BV_FONT` 中止，不会出豆腐块）：

```bash
sudo apt-get install -y fonts-wqy-microhei    # 或把 ttc 放到 ~/.local/share/fonts/
```

## 先验证，再交付

```bash
cd skills/bvkit-oneclick-charts
python3 scripts/check_skill.py .                          # 市场格式自检（含目录层级）
python3 scripts/cli.py selftest --workdir /tmp/bvkit_selftest
python3 scripts/cli.py guide                              # 该选哪种图（不用记章节）
python3 scripts/cli.py render --spec references/ex_trend.json     # 照抄一个改
python3 scripts/cli.py render --spec references/ex_review.json    # 只评审，不产图
```

一次跑完全部例子：

```bash
for f in references/ex*.json; do python3 scripts/cli.py render --spec "$f"; done
```

`selftest` 会产出 13 张图 + 2 个附件（wav/gif），并跑 5 个反例：

1. `2019.11` 必须解析成 2019.8333（不是 2019.11）
2. 关闭 0 基线且无理由 → 拒绝
3. 双 y 轴 → 拒绝
4. 缺失格 → 不补零、holes 计数正确
5. 时间列口径 → 写入 audit

## v2.5.0 发布时的验证记录

v2.5.0 的验证结果：

| 项 | 结果 |
| --- | --- |
| `check_skill.py` | PASS（8 个必填字段齐、白名单干净、description 安全、examples ≤3、目录 ≤2 层） |
| `selftest` | 13/13 章 PASS，5/5 反例 PASS |
| `tests/edge_cases.py` | 26/26 PASS（新增森林图 5 项：正常、CI 写反、效应越界、列名报错、无权重/无合并） |
| 森林图示例 `ex_forest.json` | PASS；4 条审计规则全满足，从 zip 解压后可独立渲染 |
| 数据表类示例 | 柱状/饼图/桑基/弦图/瀑布/森林等 18 份直接渲染通过；`review` 只出清单 |
| 内联参数类示例 | `route`/`map`/`volume`/`animation` 沿用 selftest 中的参数化样例验证；`ex_*.json` 单独 CLI 运行会因无数据行被拒（既有行为） |
| `wordcloud` | 当前环境缺 `wordcloud` 包，渲染前会明确报安装提示（既有行为） |

`v3.0.0` 的验证结果：

| 项 | 结果 |
| --- | --- |
| `check_skill.py` | PASS（8 个必填字段齐、白名单干净、description 安全、examples ≤3、目录 ≤2 层） |
| `selftest` | 12/12 章 PASS，5/5 反例 PASS |
| `tests/edge_cases.py` | 51/51 PASS（v2.9 基线 46 项 + report 5 项） |
| `report` 模式 | 报告示例 `ex_report.json` 生成单页 HTML + 同目录 `.audit.json`；转 PDF 逐页目检通过；从 zip 解压后可独立生成 |
| 回归 | v2.6~v2.9 新增图表（多阶段桑基/UpSet/聚类热图/ROC）复测无回归 |

**没做的验证**：色盲模拟（只有色板约束，没有模拟渲染）、体数据的独立重建对照、音高的盲听辨识。这三项在 audit 的 `limits` 里写明，也没有替用户判断"某个阈值选得对不对"——那属于分析决策。

## WorkBuddy 提交记录

| 项 | 值 |
| --- | --- |
| 平台 | open.workbuddy.cn 技能市场 |
| 资产 ID（平台侧） | `os_d3402337d1449c2e` |
| 市场技能 ID | `skill_2120874585747382272` |
| 市场展示名称 | 数据可视化一键出图（v2.0.0 时为「bvkit 一键出图」） |
| 市场展示分类 | 数据分析 |
| 服务类目 | 工具 - 图片处理 |
| 价格 | 免费 |
| 版本 | 市场 v2.5.0 已过审发布，v2.9.0 已提交审核；仓库 v3.0.0（HTML 报告模式）待用户测试后提交 |
| 开发者 | 上海老涂 |
| 提交 / 发布 | v2.0.0~v2.5.0 已陆续过审发布；v2.9.0 审核中（2026-12-06 提交）；v3.0.0 先发 GitHub 供测试，暂不提交平台 |

v2.1.0 与 v2.1.1 都走「更新版本」入口，平台沿用同一资产 ID `os_d3402337d1449c2e`，未新建资产。
step2 由包内 frontmatter 自动解析出名称「数据图表一键出图」、能力介绍、3 条示例与版本号；
市场展示分类与类目沿用上次的「数据分析 / 工具 - 图片处理」；step3 汇总无误后提交。

v2.5.0 上传包是 `bvkit-oneclick-charts-2.5.0.zip`（根层 = `SKILL.md` + `references/` + `scripts/` + `tests/`，97 K）。
首轮上传曾失败在「目录层级超限 — 仅支持两级目录」，平铺后解析通过并生成技能 ID；v2.2.0 之后加入的 `tests/` 已随 v2.3.0 过审发布。

**当前版本对齐**：市场 v2.5.0 已过审公开，v2.9.0（含 v2.6~v2.9 全部图表）已提交审核。
v3.0.0 在 v2.9.0 基础上新增 HTML 报告模式，不新增图表类型；先推 GitHub 供测试，测试通过后再更新到开放平台。
上传包为 `bvkit-oneclick-charts-3.0.0.zip`（根层 = `bvkit-oneclick-charts/`，内含 `SKILL.md` + `references/` + `scripts/` + `tests/`）。


## 与原包的关系

- 方法依据：`bv-01`~`bv-20` 的 `references/practice.md`（未复制进本包，需要时回查原包）。
- 路由表：原 `beautiful-visualization-workbench/references/catalog.md` 的 20 章主题，压缩为 `routes.ROUTES`。
- 不是替代关系：原包讲"为什么这样画"，本包只管"按这个方法把图跑出来并留下审计"。
- 20 章里 01/20 的产出是文字结论，本包用 `review` 执行（评审 spec 配置），不产图。这是设计取舍，不是遗漏。

## 已知边界

- 不做交互式图表（D3/ECharts），交付静态图 + 审计。
- 图类型由 `kind` 决定（底层仍是 20 章的方法），不提供"任意数据 → 任意图"的通用绘图，避免口径漂移。
- 07/08/10 的阈值、11 的取数区间、17 的音高映射属分析判断，必须由调用方给；不给会 warn 并记入 audit。
- `map` 与 `route` 共用 `geo` 渲染器，区别只在数据意图：`route` 强调沿途顺序与时长，`map` 强调起点终点。
