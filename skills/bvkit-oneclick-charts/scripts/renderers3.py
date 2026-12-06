"""bvkit renderers3: 分类对比（bar）与占比（pie）。

这两个族最容易犯的错不是画不出来，而是画得"看着对"：
柱状图截断基线放大小差异、饼图超过八片无法比较、负值混进占比、
同类别多行悄悄求和却不声明聚合口径。所以和通用绘图库的差别在于——
默认值本身就是审计过的，且每一处妥协都写进 audit。
"""
import matplotlib.pyplot as plt
import numpy as np

from core import BVDataError, BVSpecError, color, new_audit
from validate import coerce_number

AGGS = ("sum", "mean", "max", "min", "first")


def _cat(v):
    """类别标签：整数浮点还原成整数，避免 2024 变成 2024.0。"""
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


def _need(rows, cols, kind):
    if not rows:
        raise BVDataError("%s 没有可画的数据行" % kind)
    have = list(rows[0].keys())
    for c in cols:
        if c not in have:
            raise BVSpecError(
                "%s 的列 %r 不存在；可用列：%s" % (kind, c, ", ".join(map(str, have)))
            )
    return have


def _ordered_cats(rows, xcol):
    """按数据里首次出现的顺序取类别（不自动排序，排序是显式选择）。"""
    cats, seen = [], set()
    for r in rows:
        c = _cat(r.get(xcol))
        if c and c not in seen:
            seen.add(c)
            cats.append(c)
    return cats


def _cell(rows, xcol, col, cat, agg):
    vs = []
    for r in rows:
        if _cat(r.get(xcol)) != cat:
            continue
        v = coerce_number(r.get(col))
        if v is not None:
            vs.append(v)
    if not vs:
        return None
    if agg == "mean":
        return sum(vs) / len(vs)
    if agg == "max":
        return max(vs)
    if agg == "min":
        return min(vs)
    if agg == "first":
        return vs[0]
    return sum(vs)


def _repeats(rows, xcol):
    """同一类别出现多行 -> 需要聚合，得如实记账。"""
    seen, rep = set(), []
    for r in rows:
        c = _cat(r.get(xcol))
        if not c:
            continue
        if c in seen and c not in rep:
            rep.append(c)
        seen.add(c)
    return rep


# ---------------------------------------------------------------- bar
def render_bar(rows, p, spec, meta):
    xcol = p.get("x") or p.get("category")
    if not xcol:
        raise BVSpecError("bar 需要 params.x（类别列，例如 渠道 / 地区 / 产品）")
    ycol = p.get("y") or p.get("value")
    series = p.get("series")
    have = _need(rows, [xcol], "bar")
    if not series:
        if not ycol:
            for c in have:
                if c != xcol and coerce_number(rows[0].get(c)) is not None:
                    ycol = c
                    break
        if not ycol:
            raise BVSpecError("bar 需要 params.y（数值列）；可用列：%s" % ", ".join(map(str, have)))
        series = [{"name": ycol, "y": ycol}]
    for s in series:
        _need(rows, [s.get("y")], "bar.series")

    agg = str(p.get("agg") or "sum").lower()
    if agg not in AGGS:
        raise BVSpecError("bar 的 params.agg 只支持 %s，收到 %r" % ("/".join(AGGS), agg))

    cats = _ordered_cats(rows, xcol)
    if not cats:
        raise BVDataError("bar 的类别列 %r 全为空" % xcol)

    repeated = _repeats(rows, xcol)
    sort = str(p.get("sort") or "as_is").lower()
    if sort not in ("as_is", "desc", "asc", "none"):
        raise BVSpecError("bar 的 params.sort 只支持 as_is/desc/asc，收到 %r" % sort)
    if sort in ("desc", "asc"):
        first = series[0]["y"]

        def key(c):
            v = _cell(rows, xcol, first, c, agg)
            return (v is None, -(v or 0) if sort == "desc" else (v or 0))

        cats = sorted(cats, key=key)
    else:
        sort = "as_is"

    dropped, top_n = [], p.get("top_n")
    if top_n:
        top_n = int(top_n)
        if top_n < 1:
            raise BVSpecError("bar 的 params.top_n 必须 >= 1")
        if len(cats) > top_n:
            dropped = cats[top_n:]
            cats = cats[:top_n]

    horizontal = bool(p.get("horizontal") or p.get("barh"))
    k, n = len(series), len(cats)
    label_values = p.get("label_values", k == 1)
    zero_base = p.get("zero_baseline", True) is not False

    if horizontal:
        fig, ax = plt.subplots(figsize=(8.4, max(2.9, 0.46 * n + 1.5)))
    else:
        fig, ax = plt.subplots(figsize=(max(6.6, 0.66 * n + 2.4), 4.8))

    idx = np.arange(n, dtype=float)
    span = 0.78
    w = span / max(k, 1)
    all_vals = []
    gaps = []  # (类别, 系列) 缺值对，缺失不补零、不画零高柱
    for si, s in enumerate(series):
        vals = [_cell(rows, xcol, s["y"], c, agg) for c in cats]
        all_vals.extend([v for v in vals if v is not None])
        for c, v in zip(cats, vals):
            if v is None:
                gaps.append((c, s.get("name") or s["y"]))
        pos = idx + (si - (k - 1) / 2.0) * w if k > 1 else idx
        present = [(pos[i], vals[i]) for i in range(n) if vals[i] is not None]
        if not present:
            continue
        col = color(si) if k > 1 else color(0)
        thickness = w * 0.92 if k > 1 else 0.62
        if horizontal:
            bars = ax.barh([q for q, _ in present], [v for _, v in present],
                           height=thickness, color=col,
                           label=(s.get("name") or s["y"]), zorder=2)
        else:
            bars = ax.bar([q for q, _ in present], [v for _, v in present],
                          width=thickness, color=col,
                          label=(s.get("name") or s["y"]), zorder=2)
        if label_values:
            for rect, (_, v) in zip(bars, present):
                if horizontal:
                    off = 3 if v >= 0 else -3
                    ax.annotate(_fmt(v), (rect.get_width(), rect.get_y() + rect.get_height() / 2),
                                textcoords="offset points", xytext=(off, 0), va="center",
                                ha="left" if v >= 0 else "right", fontsize=7.5, color="#333333")
                else:
                    off = 3 if v >= 0 else -11
                    ax.annotate(_fmt(v), (rect.get_x() + rect.get_width() / 2, rect.get_height()),
                                textcoords="offset points", xytext=(0, off), ha="center",
                                fontsize=7.5, color="#333333")

    missing_cats = [c for c in cats if any(c == g[0] for g in gaps)]
    labels = [(c + "*") if c in missing_cats else c for c in cats]
    rot = 28 if (not horizontal and (len(cats) > 12 or max([len(c) for c in cats] or [0]) > 8)) else 0
    if horizontal:
        ax.set_yticks(idx)
        ax.set_yticklabels(labels, fontsize=8.5)
        ax.invert_yaxis()
    else:
        ax.set_xticks(idx)
        ax.set_xticklabels(labels, rotation=rot, ha="right" if rot else "center", fontsize=8.5)

    if zero_base:
        if horizontal:
            ax.set_xlim(left=0)
        else:
            ax.set_ylim(bottom=0)
    elif all_vals:
        lo, hi = min(all_vals), max(all_vals)
        if horizontal:
            ax.set_xlim(lo * 1.08 if lo < 0 else lo * 0.92, hi * 1.08)
            ax.axvline(0, color="#666666", lw=0.9, zorder=1)
        else:
            ax.set_ylim(lo * 1.08 if lo < 0 else lo * 0.92, hi * 1.08)
            ax.axhline(0, color="#666666", lw=0.9, zorder=1)

    ax.grid(axis="x" if horizontal else "y", color="#e8e8e8", lw=0.8, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    if p.get("xlabel"):
        ax.set_xlabel(p["xlabel"])
    if p.get("ylabel"):
        ax.set_ylabel(p["ylabel"])

    title = p.get("title") or "分类对比"
    fig.suptitle(title, x=0.012, ha="left", fontsize=11.5)
    note = p.get("note")
    notes = []
    if note:
        notes.append(note)
    if not zero_base:
        notes.append("基线已截断：%s" % (p.get("baseline_reason") or "未说明理由"))
    if missing_cats:
        notes.append("* 未采集，不按 0 画")
    if agg != "first" and repeated:
        notes.append("同类别多行按 %s 聚合（%d 个类别有重复行）" % (agg, len(repeated)))
    if dropped:
        notes.append("仅显示前 %d 个类别，其余 %d 个未画" % (top_n, len(dropped)))
    if notes:
        fig.text(0.012, 0.905, "；".join(notes), fontsize=7.8, color="#777777", ha="left")

    if k > 1:
        ax.legend(frameon=False, fontsize=8, loc="upper right", ncol=min(k, 4))
    fig.tight_layout(rect=[0, 0, 1, 0.9 if notes else 0.94])

    checks = {
        "zero_baseline": bool(zero_base),
        "dual_axis": False,
        "missing_not_zeroed": True,
        "facets": n,
        "categories": n,
        "series": k,
        "sorted": sort,
        "value_labels": bool(label_values),
        "truncated": len(dropped),
        "aggregate": agg,
        "horizontal": horizontal,
        "palette": "okabe_ito",
    }
    audit = new_audit(
        chapter=spec.get("chapter"), renderer="bar",
        data_source=(meta or {}).get("path") or "inline", n_records=len(rows),
        checks=checks,
        dropped=["%s（超出 top_n=%d）" % (c, top_n) for c in dropped],
        missing=["%s · %s 未采集（标 *，不补零）" % (c, nm) for c, nm in gaps],
        limits=[
            "柱状图 0 基线%s" % ("已强制" if zero_base else "被关闭，差异会被放大"),
            "同类别多行按 %s 聚合" % agg if repeated else "每个类别一行，无需聚合",
        ],
        params={"x": xcol, "y": [s["y"] for s in series], "agg": agg,
                "sort": sort, "top_n": top_n, "horizontal": horizontal,
                "label_values": bool(label_values)},
    )
    return fig, audit


# ---------------------------------------------------------------- pie
def render_pie(rows, p, spec, meta):
    xcol = p.get("x") or p.get("category")
    ycol = p.get("y") or p.get("value")
    if not (xcol and ycol):
        raise BVSpecError("pie 需要 params.x（类别列）与 params.y（数值列）")
    _need(rows, [xcol, ycol], "pie")

    agg = str(p.get("agg") or "sum").lower()
    if agg not in AGGS:
        raise BVSpecError("pie 的 params.agg 只支持 %s，收到 %r" % ("/".join(AGGS), agg))
    max_slices = int(p.get("max_slices", 8))
    if not 2 <= max_slices <= 12:
        raise BVSpecError("pie 的 params.max_slices 应在 2-12 之间（超过 12 片无法比较）")

    cats = _ordered_cats(rows, xcol)
    items, nonpositive = [], []
    for c in cats:
        v = _cell(rows, xcol, ycol, c, agg)
        if v is None:
            nonpositive.append((c, None))
            continue
        if v <= 0:
            nonpositive.append((c, v))
            continue
        items.append((c, v))
    if not items:
        raise BVDataError("pie 没有正数值可画（负值与 0 无法参与占比）：%s" % nonpositive[:5])

    items.sort(key=lambda t: -t[1])
    merged = []
    if len(items) > max_slices:
        rest = items[max_slices - 1:]
        merged = [c for c, _ in rest]
        items = items[: max_slices - 1] + [("其他（%d 项）" % len(rest), sum(v for _, v in rest))]

    names = [c for c, _ in items]
    vals = [v for _, v in items]
    total = sum(vals)
    pcts = [100.0 * v / total for v in vals]
    donut = bool(p.get("donut") or p.get("ring"))
    n = len(vals)

    fig, ax = plt.subplots(figsize=(5.9, 4.9))
    cols = [color(i) for i in range(n)]
    inline = n <= 6 and min(pcts) >= 6
    labels = ["%s\n%.0f%%" % (nm, pc) for nm, pc in zip(names, pcts)] if inline else [""] * n
    wedgeprops = ({"width": 0.42, "edgecolor": "white", "linewidth": 1.6} if donut
                  else {"edgecolor": "white", "linewidth": 1.6})

    def _pct_label(pct):
        return "%.0f%%" % pct if pct >= 4 else ""

    pie_res = ax.pie(
        vals, labels=labels, colors=cols, startangle=90, counterclock=False,
        wedgeprops=wedgeprops, labeldistance=1.04, pctdistance=0.72,
        autopct=None if inline else _pct_label, textprops={"fontsize": 8.5},
    )
    # autopct=None 时 matplotlib 只返回 (wedges, texts)
    wedges, _texts = pie_res[0], pie_res[1]
    autotexts = pie_res[2] if len(pie_res) > 2 else []
    for t, wdg in zip(autotexts or [], wedges):
        r, g, b = wdg.get_facecolor()[:3]
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        t.set_fontsize(7.8)
        t.set_color("#222222" if lum > 0.55 else "white")
    ax.set_aspect("equal")

    if donut:
        ax.text(0, 0, "合计\n%s" % _fmt(total), ha="center", va="center",
                fontsize=10, color="#333333", linespacing=1.5)

    if not inline:
        ax.legend(wedges, ["%s  %.1f%%" % (nm, pc) for nm, pc in zip(names, pcts)],
                  loc="center left", bbox_to_anchor=(1.0, 0.5), frameon=False, fontsize=8)

    title = p.get("title") or "占比构成"
    fig.suptitle(title, x=0.02, ha="left", fontsize=11.5)
    notes = []
    if p.get("note"):
        notes.append(p["note"])
    notes.append("合计 %s，n=%d 类" % (_fmt(total), n))
    if merged:
        notes.append("末尾 %d 类合并为「其他」" % len(merged))
    if nonpositive:
        notes.append("%d 类为零或负，未参与占比" % len(nonpositive))
    fig.text(0.02, 0.925, "；".join(notes), fontsize=7.6, color="#777777", ha="left")
    fig.tight_layout(rect=[0, 0, 1, 0.92])

    checks = {
        "slices_sum_to_total": abs(sum(pcts) - 100.0) < 0.5,
        "max_slices": max_slices,
        "percent_labels": True,
        "nonpositive_dropped": True,
        "slices_capped": len(merged) > 0 or n <= max_slices,
        "no_3d": True,
        "total": total,
        "dual_axis": False,
        "palette": "okabe_ito",
    }
    audit = new_audit(
        chapter=spec.get("chapter"), renderer="pie",
        data_source=(meta or {}).get("path") or "inline", n_records=len(rows),
        checks=checks,
        dropped=["%s 并入「其他」" % c for c in merged],
        missing=["%s 为零或负（%s），不参与占比" % (c, "空" if v is None else _fmt(v))
                 for c, v in nonpositive],
        limits=[
            "占比之和 %.2f%%（按类别值归一化）" % sum(pcts),
            "最多 %d 片，超出部分合并为「其他」" % max_slices,
            "饼图只表达构成，不表达绝对量级差异" if n > 1 else "单类构成，无比较意义",
        ],
        params={"x": xcol, "y": ycol, "agg": agg, "max_slices": max_slices,
                "donut": donut},
    )
    return fig, audit
