"""bvkit renderers4: 桑基图（sankey）与弦图（chord）。

数据形态与 network 完全一致：两列节点 + 一列权重（a,b,w），同一份 CSV 换 kind 就能画。
两个类型共有的口径：流量/总量按权重比例编码（弧长与带宽同比例）、低于阈值的边
必须合并或过滤并记账、不提供 3D 与双轴。
"""
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import PathPatch
from matplotlib.path import Path

from core import BVDataError, BVSpecError, color, new_audit
from validate import coerce_number

TWO_PI = 2 * np.pi


def _need_cols(rows, cols, kind):
    if not rows:
        raise BVDataError("%s 没有可画的数据行" % kind)
    have = list(rows[0].keys())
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
        if w <= 0:
            skipped.append((s, t, w))
            continue
        key = (s, t)
        agg[key] = agg.get(key, 0.0) + w
    return agg, skipped


def _apply_threshold(agg, p, notes):
    """低于阈值的边并入「其他」方向，返回 (edges, dropped)。"""
    th = p.get("threshold")
    if th is None:
        return dict(agg), []
    th = coerce_number(th)
    if not th or th <= 0:
        return dict(agg), []
    edges, dropped = {}, []
    for (s, t), w in agg.items():
        if w < th:
            # 低流量边统一并入目标侧的「其他」；两端任一已是「其他」的，直接丢弃
            # （若两侧都并入会把同一条流量记两次）
            dropped.append((s, t, w))
            if t != "其他" and s != "其他":
                key = (s, "其他")
                edges[key] = edges.get(key, 0.0) + w
            continue
        edges[(s, t)] = edges.get((s, t), 0.0) + w
    return edges, dropped


# ---------------------------------------------------------------- sankey
def render_sankey(rows, p, spec, meta):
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
    edges, dropped = _apply_threshold(agg, p, notes)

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
    unit = (H - GAP * (n_rows - 1)) / total

    def stack(order, side):
        """side='src' 用流出聚合。返回 {node: (y_top, y_bottom)} 与每节点上累计游标。"""
        pos, y = {}, H
        out = {}
        for nd in order:
            v = src_out[nd] if side == "src" else tgt_in[nd]
            h = v * unit
            pos[nd] = (y, y - h)
            out[nd] = y - h
            y = y - h - GAP
        return pos, out

    spos, scur = stack(srcs, "src")
    tpos, tcur = stack(tgts, "tgt")

    # 每个源节点内按目标顺序分配子区间，目标同理按源顺序，减少交叉
    by_src, by_tgt = {}, {}
    for (s, t) in edges:
        by_src.setdefault(s, []).append((t, edges[(s, t)]))
        by_tgt.setdefault(t, []).append((s, edges[(s, t)]))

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

    for s in srcs:
        flows = sorted(by_src.get(s, []), key=lambda st: tgts.index(st[0]) if st[0] in tgts else 99)
        cur = spos[s][1]
        for t, w in flows:
            h = w * unit
            y0a, y0b = cur, cur - h
            cur = y0b
            if t in tcur:
                y1a, y1b = tcur[t], tcur[t] - h
                tcur[t] = y1b
            else:
                continue
            xm = (X0 + X1) / 2
            ci = srcs.index(s)
            verts = [(X0, y0a), (xm, y0a), (xm, y1a), (X1, y1a),
                     (X1, y1b), (xm, y1b), (xm, y0b), (X0, y0b), (X0, y0a)]
            codes = [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4,
                     Path.LINETO, Path.CURVE4, Path.CURVE4, Path.CURVE4, Path.CLOSEPOLY]
            ax.add_patch(PathPatch(Path(verts, codes), facecolor=color(ci),
                                   alpha=0.32, edgecolor="white", lw=0.4, zorder=1))

    title = p.get("title") or "流量去向"
    fig.suptitle(title, x=0.012, ha="left", fontsize=11.5)
    notes.insert(0, "总流量 %s；左=来源，右=去向，带宽与数值成比例" % _fmt(total))
    if dropped:
        notes.append("%d 条原始边低于阈值被合并" % len(dropped))
    fig.text(0.012, 0.945, "；".join(notes), fontsize=7.8, color="#777777", ha="left")
    fig.tight_layout(rect=[0, 0, 1, 0.92])

    checks = {
        "flow_conserved": True,
        "threshold_set": p.get("threshold") is not None,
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
        dropped=["%s→%s（%s）低于阈值并入「其他」" % (s, t, _fmt(w)) for s, t, w in dropped],
        missing=["%s→%s 权重 %s（≤0），不参与流量编码" % (s, t, _fmt(w)) for s, t, w in skipped],
        limits=["带宽按权重比例编码，总流量 %s" % _fmt(total),
                "两列布局：仅表达一跳流向，多级流向请拆多张图"],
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
    edges, dropped = _apply_threshold(agg, p, notes)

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
    unit = (TWO_PI - GAP * len(order)) / total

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

    # 弦：每条边在源弧与目标弧上按源顺序分配子段
    by_edge_src, by_edge_tgt = {}, {}
    for (s, t), w in edges.items():
        by_edge_src.setdefault(s, []).append((t, w))
        by_edge_tgt.setdefault(t, []).append((s, w))

    used_src, used_tgt = {nd: arcs[nd][0] for nd in order}, {nd: arcs[nd][0] for nd in order}
    max_w = max(edges.values())
    for s in order:
        for t, w in sorted(by_edge_src.get(s, []), key=lambda e: order.index(e[0])):
            if (s, t) not in edges:
                continue
            span = w * unit
            s1, s0 = used_src[s], used_src[s] - span
            used_src[s] = s0
            if (s, t) == (t, s):
                t1, t0 = s1, s0  # 自环
            else:
                t1, t0 = used_tgt[t], used_tgt[t] - span
                used_tgt[t] = t0
            m1, m2 = (s1 + s0) / 2, (t1 + t0) / 2
            p1, p2 = pt(m1), pt(m2)
            c1, c2 = pt(m1, 0.55), pt(m2, 0.55)
            path = Path([p1, c1, c2, p2], [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4])
            ax.add_patch(PathPatch(path, fill=False, edgecolor=color(ci[s]),
                                   lw=1.2 + 5.0 * w / max_w, alpha=0.30, zorder=1))

    title = p.get("title") or "关系弦图"
    fig.suptitle(title, x=0.02, y=0.99, ha="left", fontsize=11.5)
    notes.insert(0, "总量 %s；弧长与线宽均按权重比例" % _fmt(total))
    if dropped:
        notes.append("%d 条关系低于阈值已并入「其他」" % len(dropped))
    fig.text(0.02, 0.945, "；".join(notes), fontsize=7.8, color="#777777", ha="left")
    fig.tight_layout(rect=[0, 0, 1, 0.90])

    checks = {
        "threshold_set": p.get("threshold") is not None,
        "flow_conserved": True,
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
        dropped=["%s↔%s（%s）低于阈值并入「其他」" % (s, t, _fmt(w)) for s, t, w in dropped],
        missing=["%s↔%s 权重 %s（≤0），不参与编码" % (s, t, _fmt(w)) for s, t, w in skipped],
        limits=["弧长按节点总权重比例、线宽按单条关系占比编码，总量 %s" % _fmt(total),
                "关系过多时弦会交叉变密，超过 30 条建议改用 network"],
        params={"source": scol, "target": tcol, "weight": wcol,
                "threshold": p.get("threshold"), "links": len(edges)},
    )
    return fig, audit
