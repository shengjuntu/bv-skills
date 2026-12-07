# 例子即说明书

23 个图表类型各有一份可跑 spec，另有 1 份 HTML 报告模式 spec，再加 1 份 `chapter` 写法示例。每份都自带数据文件，复制就行，不用先读参数表。

在 skill 根目录（含 `SKILL.md` 的那一层）执行：

```bash
python3 scripts/cli.py guide                                  # 先看有哪些类型
python3 scripts/cli.py render --spec references/ex_trend.json  # 照抄一个改
python3 scripts/cli.py report --spec references/ex_report.json  # 出 HTML 分析报告
```

## 一、按“我想看什么”找例子

| 我想看什么 | 例子 | 数据文件 | 数据长什么样 | 图上该看到 |
| --- | --- | --- | --- | --- |
| 一键生成带审计的 HTML 分析报告 | `ex_report.json` | `report_sales.csv` | 月份、渠道、地区、销售额、成本、用户数，含 1 个缺失 | 体检表 + 4 张自动选图 + 每图审计卡 + 不可信提示 |
| 类别之间比高低 | `ex_bar.json` | `bar_channel.csv` | `渠道,成交额,备注` | 降序柱 + 柱端标值；「线下活动*」留空不补零，0 基线 |
| 各部分占多少 | `ex_pie.json` | `pie_mix.csv` | `业务线,收入` | 环形 + 中心合计；末尾 3 类并入「其他」，占比之和 100% |
| 变化从哪来到哪去 | `ex_waterfall.json` | `waterfall_revenue.csv` | `项目,变化` | 阶梯式增减；分项之和核对总变化，对不上明确标注 |
| 多项研究的效应量/合并结果 | `ex_forest.json` | `forest_studies.csv` | `study,effect,low,high,weight` | 方块+CI 横线+无效线+合并菱形；区间写反会被剔除并记录 |
| 流量从哪来到哪去 | `ex_sankey.json` | `sankey_flow.csv` | `来源,去向,金额` | 左进右出，带宽=流量；总量写在说明行 |
| 用户经过哪些阶段，在哪一步流失 | `ex_sankey_stages.json` | `sankey_journey.csv` | 每列一个阶段，每行是一条路径和人数 | 400 人经过四个阶段，143 人最终付费 |
| 比较 5 份名单的精确重叠 | `ex_upset.json` | `upset_members.csv` | 每列一份名单，格内是成员 ID | 67 位去重成员，其中 12 人只报了实战课和线上答疑，另有 8 人还参加主题讨论 |
| 哪些样本、指标表现相似 | `ex_cluster_heatmap.json` | `cluster_outlets.csv` | 样本名与数值指标 | 9 个网点重排为 3 个相似组，6 个指标聚成 3 对 |
| 误报率不超过 1% 时，哪个模型检出更多 | `ex_roc.json` | `roc_vad.csv` | 真实标签与两列语音检测得分 | 使用 300 条共同有效样本，方案 A 检出 45%，方案 B 检出 60% |
| 多方关系一眼看完 | `ex_chord.json` | `chord_rel.csv` | `系统A,系统B,调用次数` | 弧长与线宽按比例；低于阈值的边并入「其他」 |
| 随时间的走势 | `ex_trend.json` | `narrative.csv` | `ym,event,cat,v` | 折线从 0 起；事件按真实时间落在下方面板，不等间距 |
| 两类别的交叉计数 | `ex_heatmap.json` | `heat_region.csv` | `region,channel,count` | 每格有数字；计数之和等于样本数 |
| 期望和实际差在哪 | `ex_compare.json` | `cmp_team.csv` | `row,col,actual`（空格=空洞） | 双面板；空格被红框标出，不是白底凑数 |
| 多变量的整体形态 | `ex_matrix.json` | `mtx_item.csv` | `row,col,value` | 单面板色块；灰度下仍能分辨深浅 |
| 谁和谁一起出现 | `ex_cooccurrence.json` | `cooc_pair.csv` | `row,col,count` | 对角线为 0 并在图上说明 |
| 时间窗里的位置分布 | `ex_window_heatmap.json` | `win_zone.csv` | `zone,hour,count` | 标题写明窗口与尺度 |
| 关系网络 | `ex_network.json` | `affiliation.csv` | `a,b,w` | 低于阈值的一次性连接被滤掉，0 度节点单独一列 |
| 两期是否相似、阈值怎么定 | `ex_similarity.json` | `affiliation.csv` | `a,b,w` | 与 `ex_network` 同一份数据、只把 `threshold` 从 2 放到 1：桥接边进来，两派变连通 |
| 分布与异常点 | `ex_scatter.json` | `sc_cluster.csv` | `x,y,cluster` | 稀疏点标注为“稀疏/异常”，不混进簇 |
| 分渠道对比，缺口要看出来 | `ex_facets.json` | `facets.csv` | `channel,month,active` | 缺的月份（整行缺失也算）折线断开 + 灰虚线 + “未采集：N”，不补零 |
| 一条路怎么走 | `ex_route.json` | 内联 `params.routes` | 每点 `lon,lat,t` | 共起点只标一个星；终点用编号，全名在图例 |
| 起点终点与路线 | `ex_map.json` | 内联 `params.routes` | 同上 | 起点标星，终点编号 |
| 词的重要性 | `ex_wordcloud.json` | `wc_term.csv` | `term,weight` | 右侧有频次核对面板，不是只有一朵云 |
| 三维数据内部 | `ex_volume.json` | 内联 `params.peaks` | 峰位置与幅度 | 三片过峰值、共用值域、各自 colorbar |
| 过程怎么演变 | `ex_animation.json` | 内联 `params` | `points,frames,fps` | 同时产出 GIF 和起止帧静态图 |
| 数值与声音对应 | `ex_soundmap.json` | `snd_metric.csv` | `name,value` | 图上写出音高公式；可选导出 wav |
| 这图站不站得住 | `ex_review.json` | `narrative.csv` | 任意 | 不产图，只打印评审清单 |
| （回查）章节写法 | `ex02_narrative.json` | `narrative.csv` | 同上 | 与 `ex_trend` 等价，只是写 `chapter` 而非 `kind` |

## 二、三个完整例子，直接改

**趋势图**（`ex_trend.json`）——最常用，一份时间列 + 一份数值列：

```json
{
  "kind": "trend",
  "out": "out/ex_trend",
  "title": "示例：月度规模走势（下方事件按真实时间对齐）",
  "note": "示例数据，5 个时间点",
  "date_format": "ym",
  "date_columns": ["ym"],
  "data": {"path": "narrative.csv"},
  "params": {
    "x": "ym",
    "series": [{"name": "月活（万）", "y": "v"}],
    "events": {"col": "event", "at": "ym", "cat": "cat"},
    "y_label": "万"
  }
}
```

`ym` 里的 `2019.3` 会被当成 2019 年 3 月（不是小数 2019.3），这正是 `date_format` 存在的原因。

**网络图**（`ex_network.json`）——一行一条关系，加阈值就过滤弱连接：

```json
{
  "kind": "network",
  "out": "out/ex_network",
  "data": {"path": "affiliation.csv"},
  "params": {"source": "a", "target": "b", "weight": "w", "threshold": 2}
}
```

**关系审计**（`ex_compare.json`）——`expected` 用 `行|列` 作键，`actual` 留空即空洞：

```json
{
  "kind": "compare",
  "out": "out/ex_compare",
  "data": {"path": "cmp_team.csv"},
  "params": {
    "rows": "row", "cols": "col", "value": "actual",
    "expected": {"仓储|补货": 1, "财务|报销": 1, "客服|退款": 1}
  }
}
```

## 三、换自己的数据

1. 复制最接近的那份 json，只改 `data.path`、`title`、`note`。
2. 数据文件的列名照抄原例子，就不用改 `params`。
3. 跑之前可以先 `python3 scripts/cli.py validate --spec 我的.json` 只验数据；再 `review` 只查配置。
4. 产物写到 `out` 前缀（相对 cwd），旁边同时生成 `.audit.json` 与 `.audit.md`，口径与丢弃项都记在里面。

## 四、四类例子不需要数据文件

`route`、`map`、`volume`、`animation` 的输入是坐标或参数，直接写在 `params` 里；`review` 只输出清单。这五类和其余例子一样可以直接跑，但换数据时要改的是 `params` 而不是 csv。

## 五、例子之间的取舍

- 例子只放**必需参数 + 一个体现口径的可选项**（如 `threshold`、`expected`、`outlier_labels`），不堆全部参数；完整参数见 `params.md`。
- 每个例子都标注“示例数据”，图上不会冒充真实结论。
- 每份 spec 都能被 `selftest` 之外单独跑通；改过参数表后要重跑一遍全部例子（`scripts/cli.py render --spec references/ex_*.json`）。
