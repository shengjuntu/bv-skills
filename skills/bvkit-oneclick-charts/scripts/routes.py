"""bvkit routes: 20 章 -> 6 图元族 + 每章的口径规则（机器可读）。

设计原则：路由保证「选图」不靠读文档；rules 保证「口径」不靠执行者临场记得。
"""

# chapter -> (renderer, 一句话任务)
ROUTES = {
    "01": ("review", "评审图表有效性并给改版方案（输出检查清单，不产图）"),
    "02": ("timeseries", "把探索结果组织成带明确问题与背景的时间序列叙事"),
    "03": ("wordcloud", "加权词云 + 数值核对视图"),
    "04": ("matrix", "多变量颜色/亮度编码并检查可读性"),
    "05": ("geo", "任务中心的路线图（连接关系、空间、用户定位）"),
    "06": ("geo", "时空轨迹（编号标记 + 采样密度提示）"),
    "07": ("network", "双模网络与共现投影"),
    "08": ("network", "跨期相似网络 + 阈值敏感性"),
    "09": ("scatter", "相似性地图（投影、簇、异常点）"),
    "10": ("network", "网络 + 指标联动分析台"),
    "11": ("timeseries", "版本历史时间线 + 累积曲线（真实提交数据）"),
    "12": ("matrix", "多维分类交叉计数（稀疏交叉表）"),
    "13": ("smallmultiples", "可比小倍数 + 缺失格显式标注"),
    "14": ("matrix", "期望 vs 实际关系矩阵，标出空洞"),
    "15": ("matrix", "实体共现矩阵 + 采集完整性说明"),
    "16": ("matrix", "活动日志聚合（位置×时间窗热图）"),
    "17": ("multimodal", "视觉 + 声音互补映射"),
    "18": ("volume", "体数据正交切片 + 参数记录"),
    "19": ("animation", "动画 + 静态替代"),
    "20": ("review", "视觉论证草图与修辞审计（输出检查清单，不产图）"),
    "21": ("bar", "分类高低对比（柱状/条形），0 基线 + 柱端标值"),
    "22": ("pie", "占比构成（饼/环形），超限合并 + 百分比核对"),
    "23": ("sankey", "流量去向（桑基图），支持两列边表与多阶段路径表"),
    "24": ("chord", "关系弦图，弧长与线宽按权重比例"),
    "25": ("waterfall", "变化拆解（瀑布图），分项之和核对总变化"),
    "29": ("roc", "二分类 ROC 曲线、AUC 与指定误报上限的阈值"),
    "28": ("cluster_heatmap", "带聚类树的热力图，按相似性重排样本与指标"),
    "27": ("upset", "集合交集图，比较多个名单的精确重叠组合"),
    "26": ("forest", "效应量森林图（meta 分析），每行一项研究+CI，合并效应菱形"),
}

# 每章必须满足的口径规则（review 阶段执行；render 阶段自动落到 audit.checks）
RULES = {
    "01": ["must_have_title", "must_state_data_nature", "no_dual_axis", "no_truncated_baseline"],
    "02": ["date_format_declared", "zero_baseline", "events_time_aligned"],
    "03": ["weight_table_public", "checklist_panel", "no_cross_corpus_compare"],
    "04": ["colorblind_safe", "grayscale_separable"],
    "05": ["origin_marked", "task_stated"],
    "06": ["labels_not_overlapping", "sampling_density_noted"],
    "07": ["projection_threshold_declared", "isolated_nodes_placed"],
    "08": ["threshold_declared", "both_periods_same_scale"],
    "09": ["axes_labelled", "outliers_distinguished"],
    "10": ["linked_selection_consistent"],
    "11": ["time_ascending", "date_granularity_fits_span", "no_interpolation"],
    "12": ["counts_sum_to_n", "axis_categories_labelled"],
    "13": ["missing_marked_not_zeroed", "shared_axis"],
    "14": ["expected_actual_pair", "holes_marked"],
    "15": ["collection_completeness_noted", "diagonal_zero"],
    "16": ["window_declared", "scale_declared"],
    "17": ["simulated_vs_observed", "mapping_declared"],
    "18": ["params_recorded", "colorbar_present", "slice_position_stated"],
    "19": ["static_alternative", "identity_preserved"],
    "20": ["claim_evidence_paired"],
    "21": ["zero_baseline", "no_dual_axis", "bar_sorted_declared", "value_labels_present",
           "missing_marked_not_zeroed"],
    "22": ["slices_sum_to_total", "max_slices_declared", "percent_labels_present",
           "nonpositive_dropped"],
    "23": ["flow_conserved", "threshold_declared"],
    "24": ["threshold_declared", "flow_conserved"],
    "25": ["parts_sum_balanced", "zero_baseline"],
    "29": ["roc_curves_reconciled"],
    "28": ["cluster_input_finite", "cluster_order_complete", "colorbar_present"],
    "27": ["exact_intersections", "display_coverage_recorded"],
    "26": ["ci_ordered", "ref_line_present", "pooled_declared", "effect_scale_declared"],
}

# 规则的人类可读说明（同时用于 review 输出与文档生成）
RULE_DOC = {
    "must_have_title": "必须有标题写明问题或口径",
    "must_state_data_nature": "必须声明数据是示例/真实/模拟",
    "no_dual_axis": "禁止双 y 轴（量级不同的指标必须分面）",
    "no_truncated_baseline": "不得截断基线放大差异（比率类除非有正当理由并注明）",
    "date_format_declared": "时间列必须声明解析口径（年是年、月是月）",
    "zero_baseline": "计数/规模类必须 0 起",
    "events_time_aligned": "事件位置必须与真实时间对齐，不得等间距排布",
    "weight_table_public": "词云必须给出权重口径与数值核对",
    "checklist_panel": "词云必须配数值核对视图",
    "no_cross_corpus_compare": "词云面积不可跨语料比较相对频率",
    "colorblind_safe": "分类配色需色觉友好（≥4 类时不得只用红绿）",
    "grayscale_separable": "配色需在灰度下可分离",
    "origin_marked": "路线图必须标出起点/当前位置",
    "task_stated": "必须写明该图的查找/导航任务",
    "labels_not_overlapping": "多轨迹共起点时不得用端点文字标签（改用编号+图例）",
    "sampling_density_noted": "采样密度不足必须注明",
    "projection_threshold_declared": "投影必须声明连边阈值",
    "isolated_nodes_placed": "0 度节点必须单独归置，不混入主布局",
    "threshold_declared": "相似网络必须声明阈值",
    "both_periods_same_scale": "跨期比较需同尺度同口径",
    "axes_labelled": "投影轴必须是具名或有说明的维度",
    "outliers_distinguished": "稀疏/异常点需与簇区分",
    "linked_selection_consistent": "联动视图的选中态配色必须一致",
    "time_ascending": "时间轴必须正序（最新在前需显式声明）",
    "date_granularity_fits_span": "刻度粒度必须能区分跨度（跨度小于两月时不得用月度刻度）",
    "no_interpolation": "累积/时间序列不得插值填补",
    "counts_sum_to_n": "交叉计数之和必须等于样本数",
    "axis_categories_labelled": "并行坐标每轴必须标出类别，不能只有数值刻度",
    "missing_marked_not_zeroed": "缺失格必须显式标注，不补零",
    "shared_axis": "小倍数必须共享尺度以便比较",
    "expected_actual_pair": "关系审计必须同时给期望与实际",
    "holes_marked": "空洞必须在图上标出而非只在文字里说",
    "collection_completeness_noted": "共现图必须提示采集完整性未核",
    "diagonal_zero": "实体共现矩阵对角应为 0 并说明",
    "window_declared": "聚合视图必须写明时间窗与粒度",
    "scale_declared": "聚合视图必须写明尺度",
    "simulated_vs_observed": "多模态必须区分模拟/观测/展示变换",
    "mapping_declared": "数值→感官的映射公式必须写出",
    "params_recorded": "体数据必须记录网格/σ/切片位置",
    "colorbar_present": "带颜色数值编码的图须有色标，多个切片使用统一值域",
    "slice_position_stated": "切片位置必须写在标题里",
    "static_alternative": "动画必须提供静态替代视图",
    "identity_preserved": "动画过渡必须保持对象身份（同色同大小）",
    "claim_evidence_paired": "每个视觉断言必须配可指认证据",
    "bar_sorted_declared": "柱状图的排序方式必须声明（原序/升/降），否则读者无法判断是否在挑数据",
    "value_labels_present": "柱端必须标数值，避免只靠目测比较长度",
    "slices_sum_to_total": "各片占比之和必须等于 100%",
    "max_slices_declared": "饼图切片上限必须声明（默认 8），超出部分合并为「其他」",
    "percent_labels_present": "饼图必须标百分比，只标绝对值无法核对占比",
    "nonpositive_dropped": "零值与负值无法参与占比，必须剔除并记录，不得当成 0% 画",
    "flow_conserved": "流量图必须声明总量，且带宽与流量严格成比例",
    "parts_sum_balanced": "瀑布图分项之和必须等于声明的总变化，差额必须标注，不得静默抹平",
    "roc_curves_reconciled": "各模型使用同一批正负样本，曲线单调且端点对回样本总数",
    "cluster_input_finite": "所有参与聚类的指标均为有限数",
    "cluster_order_complete": "行列按树叶排序，每个样本与指标各出现一次",
    "exact_intersections": "每个成员只计入一个精确组合，并核对各名单人数与去重总数",
    "display_coverage_recorded": "图中省略的交集组合与人数在图上声明，审计保留全部计数",
    "ci_ordered": "森林图每项研究必须满足 下限<=效应量<=上限，写反或越界必须剔除并记录",
    "ref_line_present": "森林图必须画出无效参考线（OR/RR/HR=1，MD/SMD=0），auto 推断需声明",
    "pooled_declared": "森林图合并效应必须显式声明，未声明不得编造汇总值",
    "effect_scale_declared": "森林图必须声明效应尺度（OR/RR/MD 等）及是否对数轴",
}


def route(chapter):
    if chapter not in ROUTES:
        raise KeyError("unknown chapter %r; known: %s" % (chapter, sorted(ROUTES)))
    return ROUTES[chapter]


def rules_for(chapter):
    return RULES.get(chapter, [])


# 意图 -> (chapter, 需要什么数据, 画出来是什么)
# 这是给"不知道该选第几章"的人和 agent 用的入口；chapter 只是内部的实现细节。
KINDS = {
    "trend": ("02", "一列时间 + 一列数值（可选一列事件文字）", "折线走势，下方按真实时间排事件"),
    "heatmap": ("12", "两列分类（或已交叉计数的三列）", "分类×分类的计数热图"),
    "compare": ("14", "期望一组关系 + 实际一组关系（或两列期望/实际值）", "期望 vs 实际双面板，空洞描红"),
    "matrix": ("04", "若干行若干列的多变量数值", "多变量颜色编码矩阵"),
    "cooccurrence": ("15", "实体与实体成对出现（或共现计数）", "实体×实体共现矩阵"),
    "window_heatmap": ("16", "一列时间 + 一列位置/类别", "位置×时间窗的聚合热图"),
    "network": ("07", "两列节点（一行一条关系）", "投影网络，孤立节点单列"),
    "similarity": ("08", "两期相似度或两期指标", "跨期相似网络，阈值可调"),
    "scatter": ("09", "两列坐标或两个可投影的数值", "投影散点，簇与异常点分开"),
    "facets": ("13", "一列分类 + 一列时间 + 一列数值", "小倍数折线，缺失处断开并标注"),
    "route": ("06", "一列顺序 + 两列坐标（经纬或平面）", "时空轨迹，共起点只标一次"),
    "map": ("05", "起点/终点/节点坐标", "路线图，起点标星"),
    "wordcloud": ("03", "一列词 + 一列权重", "加权词云 + 右侧频次核对面板"),
    "volume": ("18", "三维网格数值", "三正交切片，共用值域"),
    "animation": ("19", "逐帧实体位置或状态", "GIF + 起止帧静态替代"),
    "soundmap": ("17", "一列数值序列", "视觉 + 音高映射（可写 wav）"),
    "review": ("01", "已有图或 spec（不产图）", "只输出评审清单与改版建议"),
    "bar": ("21", "一列类别 + 一列数值（可多列做分组）", "柱状/条形对比，0 基线，柱端标数值"),
    "pie": ("22", "一列类别 + 一列数值", "饼图/环形图，超 8 类合并「其他」"),
    "sankey": ("23", "两列节点与权重，或按顺序排列的阶段列与可选权重", "桑基图，带宽=流量，可跨阶段追踪路径"),
    "chord": ("24", "两列节点 + 一列权重（与 network 同格式）", "关系弦图，弧长与线宽按权重比例"),
    "waterfall": ("25", "一列类别 + 一列增减数值（可标期初/期末）", "瀑布图，分项核对总变化，差额标注"),
    "roc": ("29", "真实二分类标签列 + 一个或多个模型得分列", "ROC、AUC、误报上限内的实际阈值及阈值表"),
    "cluster_heatmap": ("28", "一列样本名、两列或更多数值指标", "带聚类树的热力图，按相似性重排行与列"),
    "upset": ("27", "多列独立名单，或成员列 + 名单列", "集合交集图，比较多个名单只在哪些组合中出现"),
    "forest": ("26", "研究名 + 效应量 + CI下限 + CI上限（可选权重）", "森林图（meta 分析），无效线+合并效应菱形"),
}


def kind_info(kind):
    """意图名 -> (chapter, 需要的数据, 画出来是什么)。未知则给可用清单。"""
    key = str(kind or "").strip().lower()
    if key not in KINDS:
        raise KeyError(
            "未知的图表意图 %r；可用: %s" % (kind, ", ".join(sorted(KINDS)))
        )
    return KINDS[key]


def resolve_kind(kind):
    """意图名 -> chapter（供 spec 的 kind/chart 字段使用）。"""
    return kind_info(kind)[0]

