"""bvkit renderers4: 桑基图（sankey）与弦图（chord）。

数据形态与 network 完全一致：两列节点 + 一列权重（a,b,w），同一份 CSV 换 kind 就能画。
两个类型共有的口径：流量/总量按权重比例编码（弧长与带宽同比例）、低于阈值的边
必须合并或过滤并记账、不提供 3D 与双轴。
"""
import math
from collections import defaultdict
from textwrap import wrap

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import PathPatch
from matplotlib.path import Path

from core import BVDataError, BVSpecError, PALETTE, color, new_audit
from validate import coerce_number, is_blank_stage

TWO_PI = 2 * np.pi


def _need_cols(rows, cols, kind):
    if not rows:
        raise BVDataError("%s 没有可画的数据行" % kind)
    _check_cols(rows[0], cols, kind)


def _check_cols(have, cols, kind):
    for c in cols:
        if c not in have:
            raise BVSpecError("%s 的列 %r 不存在；可用列：%s" % (kind, c, ", ".join(map(str, have))))


def _cat(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _fmt(v):
    if v is None:
        return "—"
    if v == int(v) and abs(v) < 1e15:
        return "{:,.0f}".format(v)
    a = abs(v)
    if a >= 100:
        return "%.0f" % v
    if a >= 1:
        return "%.2f" % v
    return "%.3g" % v


def _edges(rows, scol, tcol, wcol):
    """聚合重复的 (source,target) 对；零与负权重不参与比例编码，单独记账。"""
    agg, skipped = {}, []
    for r in rows:
        s, t = _cat(r.get(scol)), _cat(r.get(tcol))
        w = coerce_number(r.get(wcol))
        if not s or not t or w is None:
            continue
        if not math.isfinite(w):
            raise BVDataError("流量权重必须是有限数：%s → %s" % (s, t))
        if w <= 0:
            skipped.append((s, t, w))
            continue
        key = (s, t)
        agg[key] = agg.get(key, 0.0) + w
    return agg, skipped


def _apply_threshold(agg, params):
    threshold = coerce_number(params.get("threshold"))
    if threshold is None or threshold == 0:
        return dict(agg), [], None
    if not math.isfinite(threshold) or threshold < 0:
        raise BVSpecError("threshold 必须是非负有限数")
    if not any(weight < threshold for weight in agg.values()):
        return dict(agg), [], None
    occupied = {node for edge in agg for node in edge}
    other = "其他"
    suffix = 1
    while other in occupied:
        other = "其他（低流量汇总 %d）" % suffix
        suffix += 1
    edges, merged = {}, []
    for (source, target), weight in agg.items():
        if weight < threshold:
            merged.append((source, target, weight))
            target = other
        edge = (source, target)
        edges[edge] = edges.get(edge, 0.0) + weight
    return edges, merged, other


def _flow_balance(input_edges, plotted_edges):
    def source_totals(edges):
        totals = {}
        for (source, _), weight in edges.items():
            totals.setdefault(source, []).append(weight)
        return {source: math.fsum(weights) for source, weights in totals.items()}

    input_total = math.fsum(input_edges.values())
    plotted_total = math.fsum(plotted_edges.values())
    before = source_totals(input_edges)
    after = source_totals(plotted_edges)
    conserved = math.isclose(input_total, plotted_total, rel_tol=1e-12) and (
        before.keys() == after.keys()
        and all(math.isclose(weight, after[source], rel_tol=1e-12)
                for source, weight in before.items())
    )
    return {
        "flow_conserved": conserved,
        "input_total": input_total,
        "plotted_total": plotted_total,
        "flow_difference": plotted_total - input_total,
        "input_by_source": before,
        "plotted_by_source": after,
    }


def _add_ribbon(ax, x0, x1, top_left, top_right, height, facecolor, alpha):
    mid = (x0 + x1) / 2
    bottom_left = top_left - height
    bottom_right = top_right - height
    verts = [(x0, top_left), (mid, top_left), (mid, top_right), (x1, top_right),
             (x1, bottom_right), (mid, bottom_right), (mid, bottom_left),
             (x0, bottom_left), (x0, top_left)]
    codes = [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4,
             Path.LINETO, Path.CURVE4, Path.CURVE4, Path.CURVE4, Path.CLOSEPOLY]
    ax.add_patch(PathPatch(Path(verts, codes), facecolor=facecolor,
                           alpha=alpha, edgecolor="white", lw=0.4, zorder=1))


def _path_weights(rows, stages, weight_column):
    grouped = defaultdict(list)
    zero_rows = []
    for row_number, row in enumerate(rows, start=1):
        weight = 1.0
        if weight_column is not None:
            raw_weight = row.get(weight_column)
            try:
                weight = float(raw_weight) if not isinstance(raw_weight, bool) else math.nan
            except (ValueError, TypeError, OverflowError):
                weight = math.nan
            if not math.isfinite(weight) or weight < 0:
                raise BVDataError("数据第 %d 行：权重列「%s」须为非负有限数"
                                  % (row_number, weight_column))
        if weight == 0:
            zero_rows.append(row_number)
            continue
        path = tuple(None if is_blank_stage(row.get(stage)) else _cat(row[stage])
                     for stage in stages)
        grouped[path].append(weight)
    if not grouped:
        raise BVDataError("多阶段桑基图没有正权重路径")
    try:
        weights = {path: math.fsum(values) for path, values in grouped.items()}
        total = math.fsum(weights.values())
    except OverflowError as exc:
        raise BVDataError("多阶段桑基图权重合计超出数值范围") from exc
    return weights, total, zero_rows


def _stage_nodes(paths, weights, index):
    groups = defaultdict(list)
    for path in paths:
        groups[path[index]].append(path)
    totals = {label: math.fsum(weights[path] for path in members)
              for label, members in groups.items()}
    return sorted(groups, key=lambda label: (label is None, -totals[label], label or "")), groups, totals


def _staged_sankey(rows, p, spec, meta):
    stages = p["stages"]
    if (not isinstance(stages, list) or len(stages) < 2
            or any(not isinstance(stage, str) or not stage.strip() for stage in stages)
            or len(set(stages)) != len(stages)):
        raise BVSpecError("params.stages 须为按顺序排列的至少两个互不重复的列名")
    if any(p.get(key) is not None for key in ("source", "target")):
        raise BVSpecError("多阶段桑基图用 stages 指定列，请移除 source 和 target")
    if p.get("threshold") is not None and coerce_number(p["threshold"]) != 0:
        raise BVSpecError("多阶段桑基图保留完整路径，threshold 只接受 0")
    weight_column = p.get("weight", p.get("value"))
    if weight_column is not None and (
            not isinstance(weight_column, str) or not weight_column.strip() or weight_column in stages):
        raise BVSpecError("params.weight 须为独立的数值列名")
    columns = dict.fromkeys(key for row in rows for key in row)
    _check_cols(columns, stages + ([weight_column] if weight_column else []), "sankey")
    weights, total, zero_rows = _path_weights(rows, stages, weight_column)
    paths = sorted(weights, key=lambda path: tuple((label is None, label or "") for label in path))
    layout = [_stage_nodes(paths, weights, i) for i in range(len(stages))]
    origin_colors = {label: color(i) for i, label in enumerate(layout[0][0])}
    ranks = [{label: i for i, label in enumerate(ordered)} for ordered, _, _ in layout]
    path_order = {path: tuple(rank[label] for rank, label in zip(ranks, path)) for path in paths}

    missing_label = "（缺失）"
    occupied = {label for ordered, _, _ in layout for label in ordered}
    while missing_label in occupied:
        missing_label = "（" + missing_label + "）"
    max_nodes = max(len(ordered) for ordered, _, _ in layout)
    gap = min(0.08, 0.50 / max_nodes)
    flow_height = 1 - gap * (max_nodes - 1)
    node_width = 0.054
    fig, ax = plt.subplots(figsize=(3.05 * len(stages) + 1.2, max(5.0, 0.63 * max_nodes + 2.25)))
    fig.subplots_adjust(left=0.035, right=0.97, top=0.78, bottom=0.09)
    ax.set(xlim=(-0.08, len(stages) - 0.27), ylim=(-0.015, 1.07))
    ax.axis("off")

    # 同一条路径在中间节点共享进出位置，便于跨过节点继续追踪。
    slots, stage_audit, missing = [], [], []
    for index, (ordered, groups, totals) in enumerate(layout):
        top = (1 + flow_height + gap * (len(ordered) - 1)) / 2
        stage_slots = {}
        for label in ordered:
            height = totals[label] / total * flow_height
            y = top
            for path in sorted(groups[label], key=path_order.__getitem__):
                stage_slots[path] = y
                y -= weights[path] / total * flow_height
            fill = origin_colors[label] if index == 0 else "#344556"
            if label is None:
                fill = "#777777"
                missing.append("%s 存在未记录状态，权重 %s" % (stages[index], _fmt(totals[label])))
            ax.add_patch(plt.Rectangle((index - node_width / 2, top - height), node_width, height,
                                       facecolor=fill, edgecolor="none", zorder=2))
            name = missing_label if label is None else label
            label_text = "\n".join(wrap("%s  %s" % (name, _fmt(totals[label])), width=18))
            ax.text(index + node_width / 2 + 0.023, top - height / 2, label_text,
                    va="center", fontsize=9, color="#24323d", zorder=3,
                    bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.91, "pad": 1.3})
            top -= height + gap
        ax.text(index, 1.07, stages[index], ha="left", va="bottom",
                fontsize=11, color="#24323d", fontweight="bold")
        slots.append(stage_slots)
        stage_audit.append({
            "column": stages[index],
            "total": math.fsum(totals.values()),
            "nodes": [{"category": label, "weight": totals[label]} for label in ordered],
        })

    transitions = []
    node_balances = []
    for index, (left, right) in enumerate(zip(slots, slots[1:])):
        edge_weights = defaultdict(list)
        outgoing, incoming = defaultdict(list), defaultdict(list)
        for path, top_left in left.items():
            weight = weights[path]
            _add_ribbon(ax, index + node_width / 2, index + 1 - node_width / 2,
                        top_left, right[path], weight / total * flow_height,
                        origin_colors[path[0]], 0.46)
            edge_weights[(path[index], path[index + 1])].append(weight)
        edges = [{"source": source, "target": target, "weight": math.fsum(values)}
                 for (source, target), values in edge_weights.items()]
        for edge in edges:
            outgoing[edge["source"]].append(edge["weight"])
            incoming[edge["target"]].append(edge["weight"])
        for observed, expected in ((outgoing, layout[index][2]), (incoming, layout[index + 1][2])):
            node_balances.append(observed.keys() == expected.keys() and all(
                math.isclose(math.fsum(observed[label]), weight, rel_tol=1e-12)
                for label, weight in expected.items()))
        transitions.append({
            "source_column": stages[index],
            "target_column": stages[index + 1],
            "total": math.fsum(edge["weight"] for edge in edges),
            "edges": edges,
        })
    flow_conserved = all(node_balances) and all(
        math.isclose(item["total"], total, rel_tol=1e-12) for item in stage_audit + transitions)

    unit = p.get("unit") or ("条" if weight_column is None else "")
    text = "总流量 %s%s  ·  %d 个阶段  ·  路径按起始类别着色" % (_fmt(total), unit, len(stages))
    fig.text(0.036, 0.95, p.get("title") or "多阶段桑基图",
             va="top", fontsize=17, color="#192935", fontweight="bold")
    fig.text(0.036, 0.894, text, va="top", fontsize=10, color="#586674")
    if p.get("note"):
        fig.text(0.036, 0.028, p["note"], va="bottom", fontsize=8, color="#586674")
    limits = ["每行记录一条按列排列的完整路径；空值显示为缺失，不推断流失"]
    if len(origin_colors) > len(PALETTE):
        limits.append("起始类别超过色板容量，部分路径颜色重复")
    audit = new_audit(
        chapter=spec.get("chapter"), renderer="sankey", n_records=len(rows),
        data_source=(meta or {}).get("path") or "inline",
        checks={"flow_conserved": flow_conserved, "threshold_set": True,
                "input_total": total, "total": total,
                "stage_count": len(stages), "path_count": len(paths), "zero_rows": len(zero_rows)},
        params={"stages": stages, "weight": weight_column, "unit": unit, "threshold": 0},
        stages=stage_audit, transitions=transitions,
        paths=[{"categories": list(path), "weight": weights[path]} for path in paths],
        missing=missing, dropped=["权重为 0 的数据行：%s" % zero_rows] if zero_rows else [],
        limits=limits,
    )
    return fig, audit


# ---------------------------------------------------------------- sankey
def render_sankey(rows, p, spec, meta):
    if "stages" in p:
        return _staged_sankey(rows, p, spec, meta)
    scol, tcol = p.get("source"), p.get("target")
    wcol = p.get("weight") or p.get("value")
    if not (scol and tcol and wcol):
        raise BVSpecError("sankey 需要 params.source / params.target / params.weight（数值列）")
    _need_cols(rows, [scol, tcol, wcol], "sankey")

    notes = []
    if p.get("note"):
        notes.append(p["note"])
    agg, skipped = _edges(rows, scol, tcol, wcol)
    if not agg:
        raise BVDataError("sankey 没有有效流量行（source/target/weight 三列都非空）")
    edges, dropped, other = _apply_threshold(agg, p)

    src_out, tgt_in = {}, {}
    for (s, t), w in edges.items():
        src_out[s] = src_out.get(s, 0.0) + w
        tgt_in[t] = tgt_in.get(t, 0.0) + w
    total = sum(edges.values())
    if total <= 0:
        raise BVDataError("sankey 的权重合计为 0，无法按比例编码")

    srcs = sorted(src_out, key=lambda k: (-src_out[k], k))
    tgts = sorted(tgt_in, key=lambda k: (-tgt_in[k], k))

    H, GAP, X0, X1 = 0.72, 0.055, 0.10, 0.90
    n_rows = max(len(srcs), len(tgts))
    GAP = min(GAP, H / (2 * n_rows))
    unit = (H - GAP * (n_rows - 1)) / total

    def stack(order, side):
        """返回各节点的上下边界。"""
        pos, y = {}, H
        for nd in order:
            v = src_out[nd] if side == "src" else tgt_in[nd]
            h = v * unit
            pos[nd] = (y, y - h)
            y = y - h - GAP
        return pos

    spos = stack(srcs, "src")
    tpos = stack(tgts, "tgt")

    # 每个源节点内按目标顺序分配子区间，目标同理按源顺序，减少交叉
    by_src = {}
    for (s, t) in edges:
        by_src.setdefault(s, []).append((t, edges[(s, t)]))

    fig, ax = plt.subplots(figsize=(10.0, 6.6))
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.03, 0.76)
    ax.axis("off")

    seg_w = 0.016
    for nd in srcs:
        y1, y0 = spos[nd]
        ax.add_patch(plt.Rectangle((X0 - seg_w, y0), seg_w, y1 - y0,
                                   facecolor=color(srcs.index(nd)), edgecolor="none"))
        ax.text(X0 - seg_w - 0.012, (y0 + y1) / 2, "%s  %s" % (nd, _fmt(src_out[nd])),
                ha="right", va="center", fontsize=8.5, color="#333333")
    for nd in tgts:
        y1, y0 = tpos[nd]
        ax.add_patch(plt.Rectangle((X1, y0), seg_w, y1 - y0,
                                   facecolor=color(tgts.index(nd) + 3), edgecolor="none"))
        ax.text(X1 + seg_w + 0.012, (y0 + y1) / 2, "%s  %s" % (nd, _fmt(tgt_in[nd])),
                ha="left", va="center", fontsize=8.5, color="#333333")

    target_order = {target: i for i, target in enumerate(tgts)}
    tcur = {target: tpos[target][0] for target in tgts}
    for i, s in enumerate(srcs):
        flows = sorted(by_src[s], key=lambda flow: target_order[flow[0]])
        cur = spos[s][0]
        for t, w in flows:
            h = w * unit
            _add_ribbon(ax, X0, X1, cur, tcur[t], h, color(i), 0.32)
            cur -= h
            tcur[t] -= h

    title = p.get("title") or "流量去向"
    fig.suptitle(title, x=0.012, ha="left", fontsize=11.5)
    notes.insert(0, "总流量 %s；左=来源，右=去向，带宽与数值成比例" % _fmt(total))
    if dropped:
        notes.append("%d 条原始边低于阈值并入「%s」" % (len(dropped), other))
    fig.text(0.012, 0.945, "；".join(notes), fontsize=7.8, color="#777777", ha="left")
    fig.tight_layout(rect=[0, 0, 1, 0.92])

    checks = {
        **_flow_balance(agg, edges),
        "threshold_set": p.get("threshold") is not None,
        "aggregation_target": other,
        "flows": len(edges),
        "nodes": len(srcs) + len(tgts),
        "total": total,
        "dual_axis": False,
        "palette": "okabe_ito",
    }
    audit = new_audit(
        chapter=spec.get("chapter"), renderer="sankey",
        data_source=(meta or {}).get("path") or "inline", n_records=len(rows),
        checks=checks,
        dropped=["%s→%s（%s）低于阈值并入「%s」" % (s, t, _fmt(w), other) for s, t, w in dropped],
        missing=["%s→%s 权重 %s（≤0），不参与流量编码" % (s, t, _fmt(w)) for s, t, w in skipped],
        limits=["带宽按权重比例编码，总流量 %s" % _fmt(total),
                "两列布局表达一跳流向；多阶段路径可用 params.stages"],
        params={"source": scol, "target": tcol, "weight": wcol,
                "threshold": p.get("threshold"), "flows": len(edges)},
    )
    return fig, audit


# ---------------------------------------------------------------- chord
def render_chord(rows, p, spec, meta):
    scol, tcol = p.get("source"), p.get("target")
    wcol = p.get("weight") or p.get("value")
    if not (scol and tcol and wcol):
        raise BVSpecError("chord 需要 params.source / params.target / params.weight（数值列）")
    _need_cols(rows, [scol, tcol, wcol], "chord")

    notes = []
    if p.get("note"):
        notes.append(p["note"])
    agg, skipped = _edges(rows, scol, tcol, wcol)
    if not agg:
        raise BVDataError("chord 没有有效关系行（source/target/weight 三列都非空）")
    edges, dropped, other = _apply_threshold(agg, p)

    # 无向节点总度数
    degree, order = {}, []
    for (s, t), w in edges.items():
        for nd in (s, t):
            if nd not in degree:
                degree[nd] = 0.0
                order.append(nd)
            degree[nd] += w
    total = sum(edges.values())
    if total <= 0:
        raise BVDataError("chord 的权重合计为 0，无法按比例编码")

    R, GAP, CX, CY = 1.0, 0.035, 0.0, 0.0
    GAP = min(GAP, TWO_PI / (2 * len(order)))
    unit = (TWO_PI - GAP * len(order)) / math.fsum(degree.values())

    # 弧段：从顶部开始，按出现顺序
    arcs, a = {}, np.pi / 2
    for nd in order:
        span = degree[nd] * unit
        arcs[nd] = (a, a - span)
        a = a - span - GAP

    fig, ax = plt.subplots(figsize=(8.6, 8.0))
    ax.set_xlim(-1.34, 1.34)
    ax.set_ylim(-1.32, 1.36)
    ax.set_aspect("equal")
    ax.axis("off")

    ci = {nd: i for i, nd in enumerate(order)}

    def pt(ang, r=R):
        return (CX + r * np.cos(ang), CY + r * np.sin(ang))

    # 弧块：R 附近的窄环段，不是从圆心出发的扇形
    RW = 0.05
    for nd in order:
        a1, a2 = arcs[nd]
        th_out = np.linspace(a2, a1, 48)
        th_in = np.linspace(a1, a2, 48)
        xs = np.concatenate([CX + R * np.cos(th_out), CX + (R - RW) * np.cos(th_in)])
        ys = np.concatenate([CY + R * np.sin(th_out), CY + (R - RW) * np.sin(th_in)])
        ax.fill(xs, ys, color=color(ci[nd]), lw=0.8, edgecolor="white")
        mid = (a1 + a2) / 2
        lx, ly = pt(mid, R + 0.10 + (0.05 if (a1 - a2) < 0.12 else 0))
        rot = np.degrees(mid) % 360
        if 90 < rot < 270:
            rot += 180
            ha = "right"
        else:
            ha = "left"
        ax.text(lx, ly, "%s %s" % (nd, _fmt(degree[nd])), rotation=rot, rotation_mode="anchor",
                ha=ha, va="center", fontsize=8.2, color="#333333")

    # 入边与出边共用弧段游标，每条边占用两个端点的容量。
    cursor = {node: arcs[node][0] for node in order}
    max_w = max(edges.values())
    for (source, target), weight in edges.items():
        span = weight * unit
        start = cursor[source] - span / 2
        cursor[source] -= span
        end = cursor[target] - span / 2
        cursor[target] -= span
        points = [pt(start), pt(start, 0.55), pt(end, 0.55), pt(end)]
        path = Path(points, [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4])
        ax.add_patch(PathPatch(path, fill=False, edgecolor=color(ci[source]),
                               lw=5.0 * weight / max_w, alpha=0.30, zorder=1))

    title = p.get("title") or "关系弦图"
    fig.suptitle(title, x=0.02, y=0.99, ha="left", fontsize=11.5)
    notes.insert(0, "总量 %s；弧长与线宽均按权重比例" % _fmt(total))
    if dropped:
        notes.append("%d 条关系低于阈值已并入「%s」" % (len(dropped), other))
    fig.text(0.02, 0.945, "；".join(notes), fontsize=7.8, color="#777777", ha="left")
    fig.tight_layout(rect=[0, 0, 1, 0.90])

    checks = {
        "threshold_set": p.get("threshold") is not None,
        "aggregation_target": other,
        **_flow_balance(agg, edges),
        "links": len(edges),
        "nodes": len(order),
        "total": total,
        "dual_axis": False,
        "palette": "okabe_ito",
    }
    audit = new_audit(
        chapter=spec.get("chapter"), renderer="chord",
        data_source=(meta or {}).get("path") or "inline", n_records=len(rows),
        checks=checks,
        dropped=["%s↔%s（%s）低于阈值并入「%s」" % (s, t, _fmt(w), other) for s, t, w in dropped],
        missing=["%s↔%s 权重 %s（≤0），不参与编码" % (s, t, _fmt(w)) for s, t, w in skipped],
        limits=["弧长按节点总权重比例、线宽按单条关系占比编码，总量 %s" % _fmt(total),
                "关系过多时弦会交叉变密，超过 30 条建议改用 network"],
        params={"source": scol, "target": tcol, "weight": wcol,
                "threshold": p.get("threshold"), "links": len(edges)},
    )
    return fig, audit
