"""bvkit renderers5: 瀑布图（waterfall）。

瀑布图回答"一个总数是怎么被一步步拆开的"：期初 → 若干增减 → 期末。
普通软件做不出来（Excel 要靠透明辅助柱手工凑），而它最容易犯的错不是
画不出来，是"分项加起来对不上总数"——所以本渲染器的默认值本身就是审计过的：
  1) 声明了 total（期初/期末）才画连接线；
  2) 分项之和与 total 变动的差额被算出来，对不上就明确标注，绝不悄悄抹平；
  3) 缺失项留空标 *，不补零；
  4) 颜色按 正/负/合计 三态区分，不靠图例也能读懂。
"""
import matplotlib.pyplot as plt
import numpy as np

from core import BVDataError, BVSpecError, color, new_audit
from validate import coerce_number

AGGS = ("sum", "mean", "max", "min", "first")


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


def _agg(rows, xcol, col, cat, how):
    vs = []
    for r in rows:
        if _cat(r.get(xcol)) != cat:
            continue
        v = coerce_number(r.get(col))
        if v is not None:
            vs.append(v)
    if not vs:
        return None
    if how == "mean":
        return sum(vs) / len(vs)
    if how == "max":
        return max(vs)
    if how == "min":
        return min(vs)
    if how == "first":
        return vs[0]
    return sum(vs)


def render_waterfall(rows, p, spec, meta):
    xcol = p.get("x") or p.get("category")
    if not xcol:
        raise BVSpecError("waterfall 需要 params.x（类别列，例如 产品/渠道/月份）")
    ycol = p.get("y") or p.get("value")
    if not ycol:
        have = _need(rows, [xcol], "waterfall")
        for c in have:
            if c != xcol and coerce_number(rows[0].get(c)) is not None:
                ycol = c
                break
        if not ycol:
            raise BVSpecError("waterfall 需要 params.y（数值列）；可用列：%s" % ", ".join(map(str, have)))
    _need(rows, [xcol, ycol], "waterfall")

    agg = str(p.get("agg") or "sum").lower()
    if agg not in AGGS:
        raise BVSpecError("waterfall 的 params.agg 只支持 %s，收到 %r" % ("/".join(AGGS), agg))

    # 类别按数据出现顺序，不自动排序（增减的顺序本身就是信息）
    cats, seen = [], set()
    for r in rows:
        c = _cat(r.get(xcol))
        if c and c not in seen:
            seen.add(c)
            cats.append(c)
    if not cats:
        raise BVDataError("waterfall 的类别列 %r 全为空" % xcol)

    vals = [_agg(rows, xcol, ycol, c, agg) for c in cats]
    gaps = [(c, _fmt(v)) for c, v in zip(cats, vals) if v is None]
    present = [(c, v) for c, v in zip(cats, vals) if v is not None]
    if not present:
        raise BVDataError("waterfall 没有有效数值（%r 列全为空或非数值）" % ycol)

    # 期初 / 期末：可由数据里的标签行给出，也可由 params.start/end 直接声明
    start_label = p.get("start_label") or p.get("first_label")
    end_label = p.get("end_label") or p.get("last_label")
    total_steps = []           # 数据行里被识别成期初/期末的索引
    items = []                 # (类别, 值, 是否合计)
    for c, v in present:
        if start_label and c == str(start_label) and not total_steps:
            total_steps.append((len(items), "start"))
            items.append((c, v, True))
        elif end_label and c == str(end_label):
            total_steps.append((len(items), "end"))
            items.append((c, v, True))
        else:
            items.append((c, v, False))

    start = p.get("start")
    start = coerce_number(start) if start is not None else None
    has_start = start is not None or any(t == "start" for _, t in total_steps)
    if start is None:
        for i, t in total_steps:
            if t == "start":
                start = items[i][1]
                break

    # 分项 = 非合计项；合计项（期初/期末）不参与"分项之和"
    parts = [(c, v) for c, v, is_t in items if not is_t]
    part_sum = sum(v for _, v in parts)

    # 审计核心：分项之和 vs 声明的总变化
    end = p.get("end")
    end = coerce_number(end) if end is not None else None
    if end is None:
        for i, t in total_steps:
            if t == "end":
                end = items[i][1]
                break
    expected = None
    if start is not None and end is not None:
        expected = end - start
    elif p.get("expected_change") is not None:
        expected = coerce_number(p.get("expected_change"))
    delta = None if expected is None else part_sum - expected
    # 容差：避免浮点尾差被误报
    tol = float(p.get("tolerance", 0.01))
    balanced = delta is None or abs(delta) <= tol

    # ---------- 画图 ----------
    n = len(items)
    idx = np.arange(n, dtype=float)
    fig, ax = plt.subplots(figsize=(max(7.4, 0.72 * n + 2.6), 4.9))

    # 计算每根柱的起点（累计）
    if start is not None:
        running = start
    else:
        running = 0.0
    bottoms, tops = [], []
    for c, v, is_t in items:
        if is_t:
            bottoms.append(0.0)
            tops.append(v)
            # 合计柱之后，运行值跳到该合计值
            running = v
        else:
            bottoms.append(running)
            tops.append(running + v)
            running = running + v

    pos_col = p.get("color_up") or "#2e7d32"
    neg_col = p.get("color_down") or "#c23b22"
    tot_col = p.get("color_total") or "#1f4e79"
    for i, (c, v, is_t) in enumerate(items):
        bot, top = bottoms[i], tops[i]
        col = tot_col if is_t else (pos_col if v >= 0 else neg_col)
        ax.bar(i, top - bot, bottom=bot, width=0.62, color=col, zorder=2)
        # 数值标注：柱端外侧
        label_v = v if not is_t else v
        off = 4 if (top - bot) >= 0 else -12
        ax.annotate("%s" % _fmt(label_v), (i, top), textcoords="offset points",
                    xytext=(0, off), ha="center", fontsize=8.2, color="#222222", zorder=4)

    # 连接线：合计柱到下一根之间画虚线，帮助读出"走到哪了"
    for i in range(n - 1):
        if items[i][2] or items[i + 1][2]:
            ax.plot([i + 0.31, i + 0.69], [tops[i], tops[i]],
                    color="#888888", lw=1.0, ls="--", zorder=3)

    # 0 基线（增减为负时必须有参照）
    ax.axhline(0, color="#666666", lw=0.9, zorder=1)

    # 差额提示：对不上时在图上直接写明，不静默抹平
    if delta is not None and not balanced:
        ax.axhline(expected + start if start is not None else expected,
                   color="#b7791f", lw=1.2, ls=":", zorder=3)
        ax.annotate("分项合计与期末差 %s（未抹平）" % _fmt(delta),
                    xy=(0.02, 0.04), xycoords="axes fraction", fontsize=8.6,
                    color="#9c4a1a", zorder=5)

    # 轴与标签
    missing_cats = [c for c, _ in gaps]
    labels = [(c + "*") if c in missing_cats else c for c, _, _ in items]
    rot = 28 if (n > 11 or max([len(c) for c in labels] or [0]) > 8) else 0
    ax.set_xticks(idx)
    ax.set_xticklabels(labels, rotation=rot, ha="right" if rot else "center", fontsize=8.6)
    if p.get("ylabel"):
        ax.set_ylabel(p["ylabel"])
    ax.grid(axis="y", color="#e8e8e8", lw=0.8, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)

    title = p.get("title") or "变化拆解（瀑布图）"
    fig.suptitle(title, x=0.012, y=0.99, ha="left", fontsize=11.5)
    notes = []
    if p.get("note"):
        notes.append(str(p["note"]))
    if gaps:
        notes.append("* 未采集，留空不补零")
    if expected is None:
        notes.append("未声明期初/期末：分项累计展示，无法核对总额")
    elif balanced:
        notes.append("分项之和 %s = 总变化 %s ✓" % (_fmt(part_sum), _fmt(expected)))
    else:
        notes.append("分项之和 %s，总变化 %s，差 %s" % (_fmt(part_sum), _fmt(expected), _fmt(delta)))
    fig.text(0.012, 0.948, "；".join(notes), fontsize=7.8, color="#777777", ha="left")
    fig.tight_layout(rect=[0, 0, 1, 0.90])

    audit = new_audit(
        chapter=spec.get("chapter"), renderer="waterfall",
        data_source=spec.get("data"), n_records=len(rows),
        checks={
            "zero_baseline": True,
            "no_dual_axis": True,
            "parts_sum": part_sum,
            "expected_change": expected,
            "delta": delta,
            "balanced": balanced,
            "start": start,
            "end": end,
            "n_parts": len(parts),
            "n_totals": sum(1 for _, _, t in items if t),
        },
        dropped=[],
        missing=["%s（%s）未采集，不补零" % (c, v) for c, v in gaps],
        params={k: v for k, v in p.items() if k not in ("title", "note")},
        limits=[
            "瀑布图按数据出现顺序累计，不自动排序（顺序本身是信息）",
            "期初/期末合计柱不参与分项求和；差额单独标注，不静默抹平",
        ],
    )
    return fig, audit
