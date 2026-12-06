"""bvkit renderers6: 森林图（forest plot，meta 分析效应量图）。

森林图回答"多个研究的效应量是否一致、合并后有多大"：每行一个研究，
方块=点估计、横线=置信区间、菱形=合并效应、竖线=无效参考线。
这是普通软件（Excel）几乎做不出来、而手工拼接极易出错的图：
最容易错的不是画不出来，而是"置信区间上下限写反""合并效应没声明口径"
"用了对数尺度却没说"——所以本渲染器把口径直接写进图与审计：
  1) 每个研究校验 low <= effect <= high，写反直接报错，不静默画图；
  2) 无效参考线必须声明（OR/RR 默认 1，MD 默认 0），图上明确画出；
  3) 合并效应可由数据行给出，也可由 params.pooled 声明；未声明不编造，图上注明；
  4) 方块大小按权重（可选），权重缺失不虚构，统一大小并注明；
  5) 对数尺度（log_scale）在标题与审计中声明，避免读者误读。
"""
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Polygon

from core import BVDataError, BVSpecError, color, new_audit
from validate import coerce_number


def _fmt(v):
    if v is None:
        return "—"
    if isinstance(v, str):
        return v
    if v == int(v) and abs(v) < 1e15:
        return "{:,.2f}".format(v)
    a = abs(v)
    if a >= 100:
        return "%.1f" % v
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


def _find_col(rows, p, keys, exclude=()):
    """按候选名找列；显式指定但列名不存在时直接报可用列（不静默回退）。"""
    have = list(rows[0].keys())
    lower = {str(c).strip().lower(): c for c in have}
    # 用户显式写出的列名必须存在，否则报错——避免"以为指定了，其实用了同名列"
    for k in keys:
        if p.get(k) is not None and str(p[k]) not in have:
            raise BVSpecError(
                "列名 %r（params.%s）不存在；可用列：%s"
                % (p[k], k, ", ".join(map(str, have)))
            )
    for k in keys:
        if p.get(k) is not None and str(p[k]) in have:
            return p[k]
        if str(k) in lower:
            return lower[str(k)]
    return None


def render_forest(rows, p, spec, meta):
    _need(rows, [], "forest")  # 仅确认非空
    have = list(rows[0].keys())

    # ---- 列解析 ----
    study_col = _find_col(rows, p, ("study", "name", "label", "study_name", "研究"))
    effect_col = _find_col(rows, p, ("effect", "est", "estimate", "or", "rr", "md", "效应量", "效应"))
    low_col = _find_col(rows, p, ("low", "lower", "ci_low", "lcl", "下限", "低"))
    high_col = _find_col(rows, p, ("high", "upper", "ci_high", "ucl", "上限", "高"))
    weight_col = _find_col(rows, p, ("weight", "w", "权重"))

    if not study_col:
        # 第一个非数值列当研究名
        from validate import coerce_number as _cn
        for c in have:
            if _cn(rows[0].get(c)) is None:
                study_col = c
                break
    if not effect_col:
        raise BVSpecError(
            "forest 需要效应量列（params.effect 或列名 effect/est/estimate/or/rr/md/效应量）；可用列：%s"
            % ", ".join(map(str, have))
        )
    if not low_col or not high_col:
        raise BVSpecError(
            "forest 需要置信区间上下限列（params.low/high 或列名 low/high/ci_low/ci_high/下限/上限）；可用列：%s"
            % ", ".join(map(str, have))
        )
    _need(rows, [effect_col, low_col, high_col], "forest")
    if study_col and study_col not in have:
        raise BVSpecError("forest 的研究名列 %r 不存在；可用列：%s" % (study_col, ", ".join(map(str, have))))

    # ---- 数据整理与审计 ----
    studies = []
    invalid_ci = []   # CI 写反
    missing_ci = []   # 区间缺失
    dropped = []
    for i, r in enumerate(rows):
        name = str(r.get(study_col, "")).strip() if study_col else ("研究 %d" % (i + 1))
        if not name:
            name = "研究 %d" % (i + 1)
        est = coerce_number(r.get(effect_col))
        lo = coerce_number(r.get(low_col))
        hi = coerce_number(r.get(high_col))
        w = coerce_number(r.get(weight_col)) if weight_col else None
        if est is None or lo is None or hi is None:
            missing_ci.append("%s（效应/区间不全，留空不补零）" % name)
            dropped.append({"row": i + 1, "study": name, "reason": "effect/ci incomplete"})
            continue
        if lo > hi:
            invalid_ci.append("%s（下限 %s > 上限 %s）" % (name, _fmt(lo), _fmt(hi)))
            continue
        if not (lo <= est <= hi):
            # 点估计落在区间外：明确拒绝，不静默挪动
            invalid_ci.append("%s（效应 %s 不在 [%s, %s] 内）" % (name, _fmt(est), _fmt(lo), _fmt(hi)))
            continue
        studies.append({"name": name, "est": est, "lo": lo, "hi": hi, "w": w})
    if not studies:
        raise BVDataError("forest 没有有效研究行（效应量与置信区间均缺失或非法）")

    # 权重：全部缺失则统一大小并注明
    weights = [s["w"] for s in studies]
    has_weight = all(w is not None and w > 0 for w in weights)
    if has_weight:
        wmax, wmin = max(weights), min(weights)
        sizes = [40 + 220 * (w - wmin) / (wmax - wmin) if wmax > wmin else 120 for w in weights]
    else:
        sizes = [110] * len(studies)

    # ---- 无效参考线 ----
    effect_scale = str(p.get("scale") or p.get("effect_scale") or "auto").strip()
    if effect_scale not in ("auto", "or", "rr", "md", "smd", "hr", "log"):
        raise BVSpecError("forest 的 params.scale 只支持 auto/or/rr/md/smd/hr/log，收到 %r" % effect_scale)
    if p.get("ref") is not None:
        ref = coerce_number(p["ref"])
        ref_declared = True
    else:
        if effect_scale in ("or", "rr", "hr"):
            ref, ref_declared = 1.0, True
        elif effect_scale in ("md", "smd"):
            ref, ref_declared = 0.0, True
        else:
            # auto：数据里多数 >0 则默认 1，否则 0，并在图上注明是推断
            ref = 1.0 if sum(1 for s in studies if s["est"] > 0) > len(studies) / 2 else 0.0
            ref_declared = False
    log_scale = bool(p.get("log_scale") or effect_scale in ("or", "rr", "hr"))
    if log_scale and ref <= 0:
        # 对数轴不能有 0 参考线：改用 1 并注明
        ref = 1.0
        ref_declared = False

    # ---- 合并效应 ----
    pooled = None
    if p.get("pooled") is not None:
        pooled = coerce_number(p["pooled"])
    elif p.get("pooled_low") is not None and p.get("pooled_high") is not None:
        pooled = (coerce_number(p["pooled_low"]), coerce_number(p["pooled_high"]))
    if pooled is None:
        # 从数据里找名为"合并/pooled/总体/total"的行
        for i, s in enumerate(studies):
            if s["name"].strip().lower() in ("合并", "汇总", "总体", "pooled", "overall", "total"):
                pooled = (s["est"], s["lo"], s["hi"])
                studies = studies[:i] + studies[i + 1:]  # 从研究列表移除，单独画菱形
                sizes = sizes[:i] + sizes[i + 1:]
                break
    pooled_declared = pooled is not None

    # ---- 画图 ----
    n = len(studies)
    fig_h = max(3.6, 0.52 * n + 2.2)
    fig, ax = plt.subplots(figsize=(8.2, fig_h))
    ypos = list(range(n - 1, -1, -1))  # 第一行在最上

    all_lo = [s["lo"] for s in studies] + ([pooled[1]] if isinstance(pooled, tuple) else ([pooled] if pooled is not None else []))
    all_hi = [s["hi"] for s in studies] + ([pooled[2]] if isinstance(pooled, tuple) else ([pooled] if pooled is not None else []))
    xmin, xmax = min(all_lo), max(all_hi)
    if log_scale:
        span_lo = min(v for v in all_lo if v > 0) if any(v > 0 for v in all_lo) else 0.1
        span_hi = max(all_hi)
        ax.set_xscale("log")
        pad = 0.35
        ax.set_xlim(span_lo * (1 - pad * 0.5), span_hi * (1 + pad))
    else:
        pad = (xmax - xmin) * 0.12 if xmax > xmin else 1.0
        ax.set_xlim(xmin - pad, xmax + pad)

    # 无效参考线
    ax.axvline(ref, color="#888888", lw=1.3, ls="--", zorder=1)
    ax.text(ref, n - 0.32, "无效线 %s" % _fmt(ref), ha="center", va="bottom",
            fontsize=8, color="#777777")

    study_color = p.get("color_study") or color(0)
    pooled_color = p.get("color_pooled") or color(3)

    for y, s, sz in zip(ypos, studies, sizes):
        # CI 横线 + 端帽
        ax.plot([s["lo"], s["hi"]], [y, y], color=study_color, lw=1.5, zorder=2)
        cap = 0.16
        ax.plot([s["lo"], s["lo"]], [y - cap, y + cap], color=study_color, lw=1.3, zorder=2)
        ax.plot([s["hi"], s["hi"]], [y - cap, y + cap], color=study_color, lw=1.3, zorder=2)
        # 方块（点估计）
        ax.scatter([s["est"]], [y], s=sz, marker="s", color=study_color, zorder=3,
                   edgecolors="white", linewidths=0.6)

    # 合并效应：菱形
    if pooled is not None:
        if isinstance(pooled, tuple):
            pc, plo, phi = pooled[0], pooled[1], pooled[2]
        else:
            pc, plo, phi = pooled, None, None
        yp = -1.2
        if plo is not None and phi is not None:
            ax.plot([plo, phi], [yp, yp], color=pooled_color, lw=1.4, zorder=2)
        half = 0.34
        diamond = Polygon([[pc, yp + half], [pc + (xmax - xmin) * 0.035, yp],
                           [pc, yp - half], [pc - (xmax - xmin) * 0.035, yp]],
                          closed=True, facecolor=pooled_color, edgecolor="white", zorder=4)
        ax.add_patch(diamond)

    # 左侧研究名 + 右侧数值（表头）
    ax.set_yticks(ypos)
    ax.set_yticklabels([s["name"] for s in studies], fontsize=8.8)
    ax.text(-0.01, n + 0.05, "研究", transform=ax.get_yaxis_transform(),
            ha="right", va="center", fontsize=8.2, fontweight="bold", color="#555555")
    ax.text(1.015, n + 0.05, "效应量 [95% CI]", transform=ax.get_yaxis_transform(),
            ha="left", va="center", fontsize=8.2, fontweight="bold", color="#555555")
    ax.set_xlabel(p.get("xlabel") or ("效应量（对数尺度）" if log_scale else "效应量"), fontsize=9)
    for y, s in zip(ypos, studies):
        txt = "%s [%s, %s]" % (_fmt(s["est"]), _fmt(s["lo"]), _fmt(s["hi"]))
        ax.text(1.015, y, txt, transform=ax.get_yaxis_transform(), va="center", ha="left",
                fontsize=8.2, color="#333333")
    if pooled is not None:
        if isinstance(pooled, tuple):
            pc, plo, phi = pooled[0], pooled[1], pooled[2]
            pool_txt = "合并 %s [%s, %s]" % (_fmt(pc), _fmt(plo), _fmt(phi))
        else:
            pool_txt = "合并 %s" % _fmt(pooled)
        ax.text(1.015, -1.2, pool_txt, transform=ax.get_yaxis_transform(),
                va="center", ha="left", fontsize=8.6, fontweight="bold", color=pooled_color)

    ax.set_ylim(-2.0, n + 0.4)
    ax.grid(axis="x", color="#eeeeee", lw=0.7, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis="y", length=0)

    # 标题与说明
    title = p.get("title") or "森林图：多项研究效应量与合并结果"
    fig.suptitle(title, x=0.012, y=0.99, ha="left", fontsize=11.5)
    notes = []
    if p.get("note"):
        notes.append(str(p["note"]))
    notes.append("方块=点估计（面积随权重），横线=95%%CI，竖虚线=无效线%s" % ("" if ref_declared else "（按数据推断，请核对）"))
    if not has_weight:
        notes.append("未提供权重，方块等大（未虚构权重）")
    if not pooled_declared:
        notes.append("未声明合并效应，图中不编造汇总值")
    if log_scale:
        notes.append("横轴为对数尺度")
    if invalid_ci:
        notes.append("剔除非法区间 %d 项（下限>上限或效应不在区间内，未在图中出现）" % len(invalid_ci))
    if missing_ci:
        notes.append("留空不补零 %d 项" % len(missing_ci))
    fig.text(0.012, 0.945, "；".join(notes), fontsize=7.6, color="#777777", ha="left", wrap=True)
    fig.tight_layout(rect=[0, 0, 1, 0.90])

    audit = new_audit(
        chapter=spec.get("chapter"), renderer="forest",
        data_source=spec.get("data"), n_records=len(rows),
        checks={
            "ci_ordered": True,
            "ref_line_present": True,
            "ref": ref,
            "ref_declared": ref_declared,
            "pooled_declared": pooled_declared,
            "pooled": pooled,
            "effect_scale": effect_scale,
            "log_scale": log_scale,
            "weight_used": has_weight,
            "n_valid": len(studies),
            "n_invalid_ci": len(invalid_ci),
            "n_missing_ci": len(missing_ci),
        },
        dropped=dropped,
        missing=missing_ci + invalid_ci,
        params={k: v for k, v in p.items() if k not in ("title", "note")},
        limits=[
            "森林图校验每项研究的 low<=effect<=high，写反或效应落在区间外直接剔除并记录，不静默画图",
            "无效参考线必须核对：OR/RR/HR 默认为 1，MD/SMD 默认为 0；auto 为按数据推断，需在论文中声明",
            "合并效应未声明时不绘制汇总值；对数尺度在标题与审计中显式声明",
        ],
    )
    return fig, audit
