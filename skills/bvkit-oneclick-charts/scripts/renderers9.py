"""Binary ROC curves evaluated on shared complete cases."""
import csv
import math
import os
import tempfile
from contextlib import suppress
from dataclasses import dataclass
from typing import Optional

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import PercentFormatter

from core import BVDataError, BVSpecError, color, new_audit
from validate import is_empty_cell


@dataclass
class RocInput:
    score_columns: list
    positive_label: str
    negative_label: str
    labels: np.ndarray
    scores: np.ndarray
    missing: dict
    excluded_rows: list
    max_fpr: Optional[float]


def _label(value):
    if is_empty_cell(value):
        return None
    if isinstance(value, float):
        if not math.isfinite(value):
            raise BVDataError("真实标签不能是非有限数")
        if value.is_integer():
            return str(int(value))
    return str(value).strip()


def load_roc_data(rows, params):
    label_column = params.get("label")
    columns = params.get("scores")
    if not isinstance(label_column, str) or not label_column.strip():
        raise BVSpecError("roc 的 label 须指定真实标签列")
    if (not isinstance(columns, list) or not columns
            or any(not isinstance(name, str) or not name.strip() for name in columns)
            or len(set(columns)) != len(columns) or label_column in columns):
        raise BVSpecError("roc 的 scores 须列出一个或多个不同的模型得分列名")
    positive = params.get("positive_label")
    if not isinstance(positive, (str, int, float)) or (
            isinstance(positive, float) and not math.isfinite(positive)) or _label(positive) is None:
        raise BVSpecError("roc 需要 positive_label 指定真实标签中的正类")
    positive = _label(positive)
    max_fpr = params.get("max_fpr")
    if max_fpr is not None and (isinstance(max_fpr, bool)
                                or not isinstance(max_fpr, (int, float)) or not 0 <= max_fpr <= 1):
        raise BVSpecError("max_fpr 须为 0 到 1 的比例，1% 写作 0.01")

    available = dict.fromkeys(key for row in rows for key in row)
    absent = [name for name in [label_column, *columns] if name not in available]
    if absent:
        raise BVSpecError("roc 未找到列 %s；可用列：%s" %
                          ("、".join(absent), "、".join(map(str, available))))
    labels, scores, excluded = [], [], []
    observed = set()
    missing = dict.fromkeys([label_column, *columns], 0)
    for row_number, row in enumerate(rows, start=1):
        label = _label(row.get(label_column))
        if label is None:
            missing[label_column] += 1
        else:
            observed.add(label)
        row_scores = []
        for column in columns:
            cell = row.get(column)
            if is_empty_cell(cell):
                missing[column] += 1
                row_scores.append(None)
                continue
            try:
                score = float(cell) if not isinstance(cell, bool) else math.nan
            except (ValueError, TypeError, OverflowError):
                score = math.nan
            if not math.isfinite(score):
                raise BVDataError("数据第 %d 行的得分列「%s」须为有限数" % (row_number, column))
            row_scores.append(score)
        if label is None or None in row_scores:
            excluded.append(row_number)
        else:
            labels.append(label == positive)
            scores.append(row_scores)

    if len(observed) != 2 or positive not in observed:
        raise BVDataError("ROC 需要两类真实标签且包含指定正类「%s」；当前标签：%s" %
                          (positive, "、".join(sorted(observed)) or "无"))
    if not any(labels) or all(labels):
        raise BVDataError("共同有效样本须同时包含正类和负类；已排除 %d 行缺失" % len(excluded))
    negative = next(iter(observed - {positive}))
    return RocInput(columns, positive, negative, np.asarray(labels), np.asarray(scores),
                    missing, excluded, max_fpr)


@dataclass
class Curve:
    name: str
    thresholds: np.ndarray
    tp: np.ndarray
    fp: np.ndarray
    positives: int
    negatives: int
    auc: float
    selected_index: Optional[int]

    @property
    def tpr(self):
        return self.tp / self.positives

    @property
    def fpr(self):
        return self.fp / self.negatives

    def point(self, index):
        tp, fp = int(self.tp[index]), int(self.fp[index])
        return {"threshold": float(self.thresholds[index - 1]) if index else None,
                "decision_rule": "score_gte_threshold" if index else "no_positive_predictions",
                "tpr": tp / self.positives, "fpr": fp / self.negatives,
                "tp": tp, "fp": fp, "tn": self.negatives - fp, "fn": self.positives - tp}


def _compute_curve(name, labels, scores, max_fpr):
    ordered = np.argsort(scores)[::-1]
    sorted_scores = scores[ordered]
    # 每个相同得分组只计算一个实际可用阈值。
    ends = np.flatnonzero(np.r_[sorted_scores[1:] != sorted_scores[:-1], True])
    tp = np.r_[0, np.cumsum(labels[ordered])[ends]]
    fp = np.r_[0, ends + 1 - tp[1:]]
    positives = int(tp[-1])
    negatives = len(labels) - positives
    tpr, fpr = tp / positives, fp / negatives
    auc = math.fsum(np.diff(fpr) * (tpr[:-1] + tpr[1:]) / 2)
    selected = None
    if max_fpr is not None:
        valid = np.flatnonzero(fpr <= max_fpr)
        selected = int(max(valid, key=lambda index: (tp[index], -fp[index])))
    return Curve(name, sorted_scores[ends], tp, fp, positives, negatives, auc, selected)


def _draw_axes(ax, curves, max_fpr, limit, legend=False):
    ax.plot([0, 1], [0, 1], linestyle=":", color="#7a8994", lw=1.25, zorder=1)
    if max_fpr is not None:
        ax.axvline(max_fpr, color="#7a8994", linestyle="--", lw=1, zorder=1)
    styles = ("-", "--", "-.", ":")
    for index, curve in enumerate(curves):
        ax.plot(curve.fpr, curve.tpr, color=color(index), lw=2.0, zorder=2,
                linestyle=styles[index % len(styles)], label=f"{curve.name}  AUC {curve.auc:.3f}")
        if curve.selected_index is not None:
            point = curve.point(curve.selected_index)
            ax.scatter(point["fpr"], point["tpr"], color=color(index), s=42, edgecolor="white",
                       linewidth=0.8, zorder=3, clip_on=False)
    ax.set_xlim(0, limit)
    ax.set_ylim(0, 1.035)
    ax.xaxis.set_major_formatter(PercentFormatter(xmax=1))
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=1))
    ax.grid(color="#e5eaee")
    ax.set_axisbelow(True)
    ax.tick_params(labelsize=8, colors="#435263", length=0, pad=5)
    ax.spines["left"].set_color("#b9c5ce")
    ax.spines["bottom"].set_color("#b9c5ce")
    if legend:
        ax.legend(loc="lower right", fontsize=9, frameon=True, facecolor="white", edgecolor="none")


def _draw_roc(curves, data, params):
    ink, muted = "#182b39", "#546476"
    zoom = data.max_fpr is not None and data.max_fpr <= 0.12
    height = max(5.2, 2.8 + len(curves) * 0.95) if zoom else max(4.9, 1.9 + len(curves) * 0.62)
    has_panel = data.max_fpr is not None
    fig = plt.figure(figsize=(9.1 if has_panel else 6.8, height))
    grid = fig.add_gridspec(2, 2 if has_panel else 1, height_ratios=[1.05, max(1, len(curves) * .66)],
                           width_ratios=[1.52, 1] if has_panel else [1],
                           left=0.105, right=0.952, bottom=0.16, top=0.765, wspace=0.31, hspace=0.40)
    ax = fig.add_subplot(grid[:, 0])
    _draw_axes(ax, curves, data.max_fpr, 1, legend=True)
    ax.set_xlabel("误报率（FPR）", fontsize=10, color=ink, labelpad=8)
    ax.set_ylabel("检出率（TPR）", fontsize=10, color=ink, labelpad=8)

    if has_panel:
        if zoom:
            detail = fig.add_subplot(grid[0, 1])
            _draw_axes(detail, curves, data.max_fpr, max(0.02, data.max_fpr * 2.5))
            detail.set_title("低误报区放大", loc="left", fontsize=10, color=ink, pad=8)
        summary = fig.add_subplot(grid[1, 1] if zoom else grid[:, 1])
        summary.axis("off")
        summary.text(0, 1.01, f"误报率上限 {data.max_fpr:.2%}", va="bottom",
                     fontsize=11, fontweight="bold", color=ink)
        gap = min(0.48, 0.99 / len(curves))
        for index, curve in enumerate(curves):
            point = curve.point(curve.selected_index)
            y = 0.90 - gap * index
            summary.text(0, y, f"{curve.name}   检出 {point['tpr']:.1%}",
                         va="top", fontsize=10, color=color(index), fontweight="bold")
            decision = "不报正例" if point["threshold"] is None else f"得分 ≥ {point['threshold']}"
            summary.text(0, y - 0.29 * gap, f"{decision}\n误报 {point['fp']} / {curve.negatives}（{point['fpr']:.2%}）",
                         va="top", fontsize=8, color=muted, linespacing=1.25)

    fig.text(0.053, 0.955, params.get("title") or "相同误报限制下，哪个方案检出更多？",
             va="top", fontsize=17, fontweight="bold", color=ink)
    caption = f"{len(data.labels)} 个共同有效样本  ·  {curves[0].positives} 正类 / {curves[0].negatives} 负类"
    if data.excluded_rows:
        caption += f"  ·  {len(data.excluded_rows)} 行缺失已排除"
    fig.text(0.053, 0.89, caption, va="top", fontsize=10, color=muted)
    footer = "每个标记对应一个实际阈值。" if has_panel else "横纵轴均使用同一批有效样本。"
    if params.get("note"):
        footer += "\n" + params["note"]
    fig.text(0.053, 0.028, footer, va="bottom", fontsize=8, color=muted)
    return fig


def write_roc_thresholds(base, points):
    path = base + ".thresholds.csv"
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8-sig", newline="",
                                         dir=os.path.dirname(path) or ".", delete=False) as file:
            temp_path = file.name
            fields = ["model", "threshold", "decision_rule", "fpr", "tpr", "tp", "fp", "tn", "fn", "selected"]
            writer = csv.DictWriter(file, fieldnames=fields)
            writer.writeheader()
            for point in points:
                name = point["model"]
                if name.lstrip().startswith(("=", "+", "-", "@")) or name.startswith(("\t", "\r", "\n")):
                    name = "'" + name
                writer.writerow(dict(point, model=name))
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            with suppress(FileNotFoundError):
                os.unlink(temp_path)
    return path


def render_roc(rows, params, spec, meta):
    data = load_roc_data(rows, params)
    curves = [_compute_curve(name, data.labels, data.scores[:, index], data.max_fpr)
              for index, name in enumerate(data.score_columns)]
    model_audit, threshold_rows = [], []
    for curve in curves:
        choice = curve.selected_index
        model_audit.append({"name": curve.name, "auc": curve.auc,
                            "operating_point": curve.point(choice) if choice is not None else None})
        threshold_rows.extend(dict(curve.point(index), model=curve.name, selected=index == choice)
                              for index in range(len(curve.tp)))
    positives, negatives = int(data.labels.sum()), int((~data.labels).sum())
    curve_totals_match = all(
        curve.tp[0] == 0 and curve.fp[0] == 0 and curve.tp[-1] == positives
        and curve.fp[-1] == negatives and np.all(np.diff(curve.tp) >= 0)
        and np.all(np.diff(curve.fp) >= 0) and 0 <= curve.auc <= 1
        for curve in curves)
    audit = new_audit(
        chapter=spec.get("chapter"), renderer="roc", n_records=len(rows),
        data_source=(meta or {}).get("path") or "inline",
        checks={"roc_curves_reconciled": curve_totals_match, "samples": len(data.labels),
                "positives": positives, "negatives": negatives, "excluded": len(data.excluded_rows)},
        params={"label": params["label"], "positive_label": data.positive_label,
                "negative_label": data.negative_label, "scores": data.score_columns, "max_fpr": data.max_fpr,
                "sample_policy": "complete_cases_across_models"},
        models=model_audit, missing_by_column=data.missing, excluded_data_rows=data.excluded_rows,
        threshold_rows=threshold_rows,
        missing=[f"「{name}」缺失 {count} 行" for name, count in data.missing.items() if count],
        dropped=[f"共同样本比较排除 {len(data.excluded_rows)} 行缺失"] if data.excluded_rows else [],
        limits=["得分越高越倾向正类，相同得分使用同一个阈值；AUC 使用梯形积分。",
                "误报上限内优先选检出数最多的实际阈值，检出数相同时选误报数更少的点。"],
    )
    return _draw_roc(curves, data, params), audit
