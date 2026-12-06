"""Hierarchically clustered heatmaps with auditable row and column orders."""
from dataclasses import dataclass
from textwrap import wrap

import matplotlib.pyplot as plt
import numpy as np

from core import BVDataError, BVSpecError, new_audit
from validate import is_empty_cell


METRICS = {"euclidean": "欧氏距离", "cityblock": "曼哈顿距离", "correlation": "相关距离"}
LINKAGES = {"average": "平均连接", "complete": "完全连接", "single": "单连接", "ward": "Ward"}
SCALES = {"none": "原始值", "column_zscore": "按列 Z 分数", "row_zscore": "按行 Z 分数"}


@dataclass
class Cluster:
    labels: list
    linkage: np.ndarray
    tree: dict

    @property
    def order(self):
        return self.tree["leaves"]

    @property
    def ordered_labels(self):
        return [self.labels[i] for i in self.order]

    def audit(self):
        return {"input_labels": self.labels, "leaf_indices": self.order,
                "linkage": self.linkage.tolist()}


def load_cluster_matrix(rows, params):
    row_label = params.get("row_label")
    columns = params.get("columns")
    if not isinstance(row_label, str) or not row_label.strip():
        raise BVSpecError("cluster_heatmap 需要 row_label 指定样本名称列")
    if (not isinstance(columns, list) or len(columns) < 2
            or any(not isinstance(name, str) or not name.strip() for name in columns)
            or len(set(columns)) != len(columns) or row_label in columns):
        raise BVSpecError("cluster_heatmap 的 columns 须为至少两个不同的数值列名，且不含 row_label")
    if len(rows) < 2:
        raise BVDataError("聚类热力图需要至少两行样本")
    available = dict.fromkeys(key for row in rows for key in row)
    absent = [column for column in [row_label, *columns] if column not in available]
    if absent:
        raise BVSpecError("cluster_heatmap 未找到列 %s；可用列：%s" %
                          ("、".join(absent), "、".join(map(str, available))))
    labels = []
    used_labels = set()
    values = np.empty((len(rows), len(columns)), dtype=float)
    for row_number, row in enumerate(rows, start=1):
        cell = row.get(row_label)
        if is_empty_cell(cell):
            raise BVDataError("数据第 %d 行的样本名「%s」为空" % (row_number, row_label))
        label = str(cell).strip()
        if label in used_labels:
            raise BVDataError("数据第 %d 行的样本名「%s」重复" % (row_number, label))
        labels.append(label)
        used_labels.add(label)
        for j, column in enumerate(columns):
            cell = row.get(column)
            try:
                number = float(cell) if not isinstance(cell, bool) else np.nan
            except (TypeError, ValueError, OverflowError):
                number = np.nan
            if not np.isfinite(number):
                raise BVDataError("样本「%s」的指标「%s」缺失或不是有限数" % (label, column))
            values[row_number - 1, j] = number
    return labels, columns, values


def _standardize(values, scale, row_labels, columns):
    if scale == "none":
        return values, {"mode": scale}
    by_col = scale == "column_zscore"
    axis = 0 if by_col else 1
    names = columns if by_col else row_labels
    first = np.take(values, [0], axis=axis)
    constant = np.all(values == first, axis=axis, keepdims=True)
    with np.errstate(over="ignore", invalid="ignore"):
        mean = np.where(constant, first, values.mean(axis=axis, keepdims=True))
        std = np.where(constant, 0.0, values.std(axis=axis, ddof=0, keepdims=True))
        scaled = np.divide(values - mean, std, out=np.zeros_like(values), where=std != 0)
    if (np.any((std == 0) & ~constant)
            or not (np.isfinite(mean).all() and np.isfinite(std).all() and np.isfinite(scaled).all())):
        raise BVDataError("标准化数值超出浮点范围，请先调整数据量级")
    stats = [{"label": label, "mean": float(mu), "std": float(sigma)}
             for label, mu, sigma in zip(names, mean.flat, std.flat)]
    return scaled, {"mode": scale, "ddof": 0, "statistics": stats,
                    "constant_vectors": [stat["label"] for stat in stats if stat["std"] == 0]}


def _cluster(values, labels, metric, method):
    from scipy.cluster.hierarchy import dendrogram, linkage
    from scipy.spatial.distance import pdist

    if metric == "correlation":
        constant = np.flatnonzero(np.all(values == values[:, :1], axis=1))
        if constant.size:
            raise BVDataError("「%s」的聚类向量为常量，无法计算相关距离；可改用欧氏距离"
                              % labels[constant[0]])
    distances = pdist(values, metric=metric)
    if not np.isfinite(distances).all():
        raise BVDataError("聚类距离超出数值范围，请调整数据量级或选择其他距离")
    try:
        merges = linkage(distances, method=method)
    except ValueError as exc:
        raise BVDataError("无法计算聚类：%s" % exc) from exc
    if not np.isfinite(merges).all():
        raise BVDataError("聚类合并距离超出数值范围，请先调整数据量级")
    return Cluster(labels, merges, dendrogram(merges, no_plot=True))


def _draw_tree(ax, cluster, side):
    extent = max(float(cluster.linkage[:, 2].max()) * 1.05, 1e-15)
    for positions, distances in zip(cluster.tree["icoord"], cluster.tree["dcoord"]):
        if side == "left":
            ax.plot(-np.asarray(distances), positions, color="#627786", lw=1.15)
        else:
            ax.plot(positions, distances, color="#627786", lw=1.15)
    if side == "left":
        ax.set_xlim(-extent, 0)
    else:
        ax.set_ylim(0, extent)
    ax.axis("off")


def _draw_heatmap(values, row_cluster, col_cluster, params):
    rows, cols = values.shape
    scale = params["scale"]
    left_width = max(1.1, min(2.5, max(map(len, row_cluster.labels)) * 0.14 + 0.25))
    matrix_width = max(3.8, min(12.0, cols * 0.66))
    matrix_height = max(2.5, min(10.0, rows * 0.42))
    fig = plt.figure(figsize=(1.8 + matrix_width + left_width, 3.1 + matrix_height))
    grid = fig.add_gridspec(
        2, 4, width_ratios=[1.15, matrix_width, left_width, 0.18],
        height_ratios=[0.95, matrix_height], left=0.055, right=0.90,
        top=0.78, bottom=0.20, wspace=0.07, hspace=0.04,
    )
    heat = fig.add_subplot(grid[1, 1])
    left = fig.add_subplot(grid[1, 0], sharey=heat)
    top = fig.add_subplot(grid[0, 1], sharex=heat)
    row_names = fig.add_subplot(grid[1, 2], sharey=heat)
    colorbar = fig.add_subplot(grid[1, 3])
    _draw_tree(left, row_cluster, "left")
    _draw_tree(top, col_cluster, "top")

    color_opts = {"cmap": "viridis"}
    if scale != "none":
        limit = float(np.abs(values).max()) or 1.0
        color_opts = {"cmap": "RdBu_r", "vmin": -limit, "vmax": limit}
    image = heat.imshow(values, extent=(0, 10 * cols, 10 * rows, 0), origin="upper",
                        interpolation="nearest", aspect="auto", **color_opts)
    heat.set_xlim(0, 10 * cols)
    heat.set_ylim(10 * rows, 0)
    heat.grid(False)
    heat.tick_params(axis="both", length=0, labelsize=9, pad=5)
    heat.tick_params(axis="y", left=False, labelleft=False)
    heat.spines[:].set_visible(False)
    col_step = max(1, (cols + 15) // 16)
    col_ticks = range(0, cols, col_step)
    col_labels = col_cluster.ordered_labels
    heat.set_xticks([10 * index + 5 for index in col_ticks],
                    ["\n".join(wrap(col_labels[index], 14)) for index in col_ticks],
                    rotation=28, ha="right")
    row_step = max(1, (rows + 23) // 24)
    row_names.axis("off")
    row_labels = row_cluster.ordered_labels
    for i in range(0, rows, row_step):
        row_names.text(0.02, 10 * i + 5, "\n".join(wrap(row_labels[i], 17)),
                       va="center", fontsize=9, color="#24323d")
    if params["annotate"]:
        for i, row in enumerate(values):
            for j, value in enumerate(row):
                red, green, blue, _ = image.cmap(image.norm(value))
                lightness = 0.2126 * red + 0.7152 * green + 0.0722 * blue
                heat.text(10 * j + 5, 10 * i + 5, "%.2g" % value, ha="center", va="center",
                          color="#182632" if lightness > 0.58 else "white", fontsize=8)
    cbar = fig.colorbar(image, cax=colorbar)
    cbar.set_label(SCALES[scale], fontsize=9)
    cbar.ax.tick_params(labelsize=8, length=2)
    cbar.ax.grid(False)

    fig.text(0.055, 0.95, params.get("title") or "哪些样本与指标表现相似？",
             va="top", fontsize=17, color="#192935", fontweight="bold")
    description = "%d 个样本 × %d 个指标   ·   %s / %s   ·   %s" % (
        rows, cols, METRICS[params["metric"]], LINKAGES[params["linkage"]], SCALES[scale])
    if row_step > 1 or col_step > 1:
        description += "   ·   完整排序见审计"
    fig.text(0.055, 0.888, description, va="top", fontsize=10, color="#546476")
    if params.get("note"):
        fig.text(0.055, 0.027, params["note"], va="bottom", fontsize=8, color="#546476")
    return fig


def render_cluster_heatmap(rows, params, spec, meta):
    try:
        import scipy
    except ImportError as exc:
        raise BVSpecError("cluster_heatmap 需要 SciPy，请运行 python3 -m pip install scipy") from exc

    metric = params.get("metric", "euclidean")
    method = params.get("linkage", "average")
    scale = params.get("scale", "none")
    for field, selected, choices in (("metric", metric, METRICS), ("linkage", method, LINKAGES),
                                     ("scale", scale, SCALES)):
        if not isinstance(selected, str) or selected not in choices:
            raise BVSpecError("%s 可选：%s" % (field, "、".join(choices)))
    if method == "ward" and metric != "euclidean":
        raise BVSpecError("Ward 连接法需要欧氏距离（metric: euclidean）")
    labels, columns, matrix = load_cluster_matrix(rows, params)
    annotate = params.get("annotate", matrix.size <= 72)
    if not isinstance(annotate, bool):
        raise BVSpecError("annotate 须为 true 或 false")
    values, scaling = _standardize(matrix, scale, labels, columns)
    row_cluster = _cluster(values, labels, metric, method)
    col_cluster = _cluster(values.T, columns, metric, method)
    plotted = values[np.ix_(row_cluster.order, col_cluster.order)]
    effective = dict(params, metric=metric, linkage=method, scale=scale, annotate=annotate)
    fig = _draw_heatmap(plotted, row_cluster, col_cluster, effective)
    order_complete = (sorted(row_cluster.order) == list(range(len(labels)))
                      and sorted(col_cluster.order) == list(range(len(columns))))
    audit = new_audit(
        chapter=spec.get("chapter"), renderer="cluster_heatmap", n_records=len(rows),
        data_source=(meta or {}).get("path") or "inline",
        checks={"cluster_order_complete": order_complete, "cluster_input_finite": bool(np.isfinite(matrix).all()),
                "colorbar": True, "samples": len(labels), "indicators": len(columns)},
        params={key: effective[key] for key in ("row_label", "columns", "metric", "linkage", "scale", "annotate")},
        row_order=row_cluster.ordered_labels, column_order=col_cluster.ordered_labels,
        clustering={"scipy_version": scipy.__version__,
                    "linkage_columns": ["left_id", "right_id", "distance", "observation_count"],
                    "rows": row_cluster.audit(), "columns": col_cluster.audit()},
        scaling=scaling,
        limits=["颜色与聚类使用同一份矩阵。树枝高度为合并距离。",
                "群组结构会随指标、标准化、距离和连接方法而变化。"],
    )
    return fig, audit
