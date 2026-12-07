"""bvkit report: 自动生成带审计卡的单页 HTML 报告。

设计要点：
- 不替用户下业务结论：只做数据体检 + 机械选图 + 口径审计。
- 复用已有渲染器与审计规则，不另造一套画图逻辑。
- 单文件 HTML：图以内联 base64 嵌入，打印即可存 PDF。
- 缺失不补零、双轴不偷偷用、规则不满足要显式写进「不可信提示」。
"""
import base64
import datetime
import html
import json
import math
import os
import tempfile

from core import BVDataError, BVSpecError, VERSION, setup_style
from renderers import render_matrix, render_timeseries
from renderers3 import render_bar
from review import review_audit
from validate import load_table, validate


MAX_CATEGORIES = 20
MAX_BAR_CATS = 12
_DISTRUST = "不可信提示"


def _esc(value):
    return html.escape(str(value), quote=True)


def _load(spec):
    data = spec.get("data") or {}
    path = data.get("path")
    if path:
        if not os.path.isabs(path) and data.get("_spec_dir"):
            path = os.path.join(data["_spec_dir"], path)
        rows, meta = load_table(path, sheet=data.get("sheet"))
    elif data.get("rows"):
        rows, meta = data["rows"], {"path": "inline"}
    else:
        raise BVDataError("报告需要 data.path 或 data.rows")
    if not rows:
        raise BVDataError("空表：没有可生成报告的数据行")
    return rows, meta


def _columns(report, prepared):
    """按 profile 推断时间/数值/类别列。只按字段类型机械判断，不猜业务含义。"""
    time_cols, num_cols, cat_cols = [], [], []
    for p in report["columns"]:
        name, kind = p["name"], p["kind"]
        low = str(name).lower()
        time_hint = any(k in low for k in ("date", "time", "month", "year", "日期", "时间", "月份", "年"))
        if kind == "period_ym" or (kind == "number" and time_hint):
            time_cols.append(name)
        elif kind == "number":
            num_cols.append(name)
        elif kind in ("text", "category") and p.get("n", 0) > 0:
            uniq = {str(r.get(name)).strip() for r in prepared if str(r.get(name) or "").strip()}
            if 1 <= len(uniq) <= MAX_CATEGORIES:
                cat_cols.append(name)
    return time_cols, num_cols, cat_cols


def _pearson(pairs):
    if len(pairs) < 3:
        return None
    n = len(pairs)
    sx = sum(a for a, _ in pairs)
    sy = sum(b for _, b in pairs)
    mx, my = sx / n, sy / n
    dx = [(a - mx) for a, _ in pairs]
    dy = [(b - my) for _, b in pairs]
    den = math.sqrt(sum(v * v for v in dx) * sum(v * v for v in dy))
    if den == 0:
        return None
    val = sum(a * b for a, b in zip(dx, dy)) / den
    return val if math.isfinite(val) else None


def _make_plans(report, prepared, raw_rows, max_charts):
    time_cols, num_cols, cat_cols = _columns(report, prepared)
    plans = []

    if time_cols and num_cols:
        t = time_cols[0]
        # 不同量级的指标不塞进同一根轴：默认只画第一个数值列。
        # 同一时间点有多行（如多个渠道）时按均值聚合，避免折线在月内来回跳。
        primary = num_cols[0]
        groups = {}
        for raw, prep in zip(raw_rows, prepared):
            label = str(raw.get(t) or "").strip()
            value = prep.get(primary)
            xval = prep.get(t)
            if not label or not isinstance(value, float) or not isinstance(xval, float):
                continue
            g = groups.setdefault(label, {"x": xval, "values": []})
            g["values"].append(value)
        trend_rows = [{"_x": g["x"], primary: sum(g["values"]) / len(g["values"])}
                      for label, g in sorted(groups.items())]
        labels = [label for label, g in sorted(groups.items())]
        if trend_rows:
            plans.append({
                "kind": "trend", "chapter": "02", "renderer": "timeseries",
                "title": "趋势走势：%s（按时间点均值）" % primary,
                "rows": trend_rows,
                "params": {"x": "_x", "series": [{"name": primary, "y": primary}],
                           "x_labels": labels, "zero_baseline": True, "label_points": True},
            })

    if cat_cols and num_cols:
        c, v = cat_cols[0], num_cols[0]
        uniq = len({str(r.get(c)).strip() for r in prepared if str(r.get(c) or "").strip()})
        plans.append({
            "kind": "bar", "chapter": "21", "renderer": "bar",
            "title": "分类对比：%s 的 %s" % (v, c),
            "rows": prepared,
            "params": {"x": c, "y": v, "sort": "desc", "top_n": min(MAX_BAR_CATS, uniq)},
        })

    if len(cat_cols) >= 2:
        a, b = cat_cols[0], cat_cols[1]
        counts = {}
        for r in prepared:
            av = str(r.get(a) or "").strip()
            bv = str(r.get(b) or "").strip()
            if not av or not bv:
                continue
            counts[(av, bv)] = counts.get((av, bv), 0) + 1
        heat_rows = [{"报告行": k[0], "报告列": k[1], "计数": n} for k, n in sorted(counts.items())]
        if heat_rows:
            plans.append({
                "kind": "heatmap", "chapter": "12", "renderer": "matrix",
                "title": "交叉计数：%s × %s" % (a, b),
                "rows": heat_rows,
                "params": {"rows": "报告行", "cols": "报告列", "value": "计数"},
            })

    if len(num_cols) >= 2:
        corr_rows = []
        for i, a in enumerate(num_cols):
            for b in num_cols[i + 1:]:
                pairs = [(r[a], r[b]) for r in prepared
                         if isinstance(r.get(a), float) and isinstance(r.get(b), float)
                         and math.isfinite(r[a]) and math.isfinite(r[b])]
                val = _pearson(pairs)
                if val is None:
                    continue
                corr_rows.append({"变量A": a, "变量B": b, "相关系数": round(val, 4)})
        if corr_rows:
            plans.append({
                "kind": "matrix", "chapter": "04", "renderer": "matrix",
                "title": "数值相关性矩阵（Pearson，n=%d 对）" % len(corr_rows),
                "rows": corr_rows,
                "params": {"rows": "变量A", "cols": "变量B", "value": "相关系数"},
            })

    return plans[:max(1, int(max_charts or 4))], (time_cols, num_cols, cat_cols)


def _render_chart(plan, spec, meta, style, tmpdir, idx, dpi):
    import matplotlib.pyplot as plt
    png_path = os.path.join(tmpdir, "chart_%02d.png" % idx)
    params = dict(plan.get("params") or {})
    params.setdefault("title", plan["title"])
    chart_spec = {
        "chapter": plan["chapter"],
        "title": plan["title"],
        "out": png_path,
        "data_source": (meta or {}).get("path") or "inline",
    }
    fn = {
        "timeseries": render_timeseries,
        "bar": render_bar,
        "matrix": render_matrix,
    }[plan["renderer"]]
    try:
        fig, audit = fn(plan["rows"], params, chart_spec, meta)
        fig.savefig(png_path, dpi=dpi, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        with open(png_path, "rb") as f:
            image = base64.b64encode(f.read()).decode("ascii")
        review = review_audit(audit, plan["chapter"])
        audit["rule_review"] = review
        return {
            "title": plan["title"], "kind": plan["kind"], "chapter": plan["chapter"],
            "image": image, "audit": audit, "review": review, "error": None,
        }
    except Exception as exc:  # 单张图失败不打断整份报告，显式记出来
        try:
            plt.close("all")
        except Exception:
            pass
        return {
            "title": plan["title"], "kind": plan["kind"], "chapter": plan["chapter"],
            "image": None, "audit": None, "review": None,
            "error": "%s: %s" % (type(exc).__name__, exc),
        }


def _json_block(obj):
    return "<pre class='audit'>%s</pre>" % _esc(json.dumps(obj, ensure_ascii=False, indent=2))


def _build_html(spec, profile, issues, charts, meta, cols_meta, generated, distrust, limits):
    source = (meta or {}).get("path") or "内联数据"
    errors = [i for i in issues if i["level"] == "error"]
    warns = [i for i in issues if i["level"] == "warn"]
    ok_charts = [c for c in charts if not c["error"]]
    css = """
:root{--ink:#1b2430;--muted:#637083;--line:#e3e8ef;--bg:#f6f8fb;--accent:#1f4e79;--warn:#b7791f;--bad:#c23b22;--good:#2e7d32}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:28px 22px 60px}
header{background:#fff;border:1px solid var(--line);border-radius:14px;padding:24px 26px;margin-bottom:18px}
h1{font-size:24px;margin:0 0 8px}h2{font-size:17px;margin:0 0 12px;padding-left:10px;border-left:4px solid var(--accent)}
.sub{color:var(--muted);font-size:13px}.badge{display:inline-block;background:#eaf2fb;color:var(--accent);border-radius:999px;padding:3px 10px;font-size:12px;margin-left:8px}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:18px}
.kpi{background:var(--bg);border-radius:10px;padding:12px 14px}.kpi b{display:block;font-size:21px}.kpi span{color:var(--muted);font-size:12px}
section{background:#fff;border:1px solid var(--line);border-radius:14px;padding:22px 26px;margin-bottom:18px}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:600}tr:last-child td{border-bottom:none}
.chart{margin:0 0 26px;padding-bottom:22px;border-bottom:1px dashed var(--line)}.chart:last-child{border-bottom:none;padding-bottom:0}
.chart img{width:100%;border:1px solid var(--line);border-radius:8px;background:#fff}
details{margin-top:10px;border:1px solid var(--line);border-radius:8px;padding:8px 12px;background:#fbfcfe}
summary{cursor:pointer;color:var(--accent);font-weight:600}
pre.audit{white-space:pre-wrap;word-break:break-word;font-size:11.5px;color:#374151;background:#f7f9fc;border-radius:6px;padding:10px;max-height:320px;overflow:auto}
ul{padding-left:20px;margin:6px 0}.warn{color:var(--warn)}.bad{color:var(--bad)}.good{color:var(--good)}
.empty{color:var(--muted);font-style:italic}footer{text-align:center;color:var(--muted);font-size:12px;padding:10px}
@media print{body{background:#fff}.wrap{max-width:none;padding:0}header,section{border:none;border-radius:0;padding:12px 0}.chart{page-break-inside:avoid}details{display:none}}
"""
    parts = ["<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>",
             "<meta name='viewport' content='width=device-width,initial-scale=1'>",
             "<title>%s</title><style>%s</style></head><body><div class='wrap'>" % (_esc(spec.get("title") or "数据分析报告"), css)]

    parts.append("<header><h1>%s<span class='badge'>带口径审计</span></h1>" % _esc(spec.get("title") or "数据分析报告"))
    parts.append("<div class='sub'>数据源：%s ｜ 生成时间：%s ｜ 生成器：bvkit v%s report</div>" % (_esc(source), _esc(generated), _esc(VERSION)))
    parts.append("<div class='kpis'><div class='kpi'><b>%d</b><span>数据行</span></div>"
                 "<div class='kpi'><b>%d</b><span>字段</span></div>"
                 "<div class='kpi'><b>%d</b><span>缺失单元格</span></div>"
                 "<div class='kpi'><b>%d / %d</b><span>错误 / 警告</span></div></div></header>" %
                 (profile["n_rows"], len(profile["columns"]), profile["missing_cells"], len(errors), len(warns)))

    parts.append("<section><h2>一、数据体检</h2>")
    parts.append("<table><thead><tr><th>列</th><th>类型</th><th>有效值</th><th>缺失</th><th>发现</th></tr></thead><tbody>")
    issue_map = {}
    for i in issues:
        if i.get("col") and i["col"] != "*":
            issue_map.setdefault(i["col"], []).append(i)
    for p in profile["columns"]:
        notes = issue_map.get(p["name"], [])
        note_html = "；".join("<span class='%s'>%s</span>" % (
            "bad" if n["level"] == "error" else "warn", _esc(n["msg"])) for n in notes) or "<span class='empty'>无</span>"
        parts.append("<tr><td>%s</td><td>%s</td><td>%d</td><td>%d</td><td>%s</td></tr>" %
                     (_esc(p["name"]), _esc(p["kind"]), p.get("n", 0), p.get("missing", 0), note_html))
    parts.append("</tbody></table>")
    parts.append("<p class='sub'>自动识别列：时间 %s ｜ 数值 %s ｜ 类别 %s</p>" %
                 (_esc("、".join(cols_meta[0]) or "无"), _esc("、".join(cols_meta[1]) or "无"),
                  _esc("、".join(cols_meta[2]) or "无")))
    parts.append("</section>")

    parts.append("<section><h2>二、自动选图（每张图附审计卡）</h2>")
    if not charts:
        parts.append("<p class='empty'>未生成图表：当前字段组合不足以机械选图。仍可查看上方体检结论。</p>")
    for idx, c in enumerate(charts, 1):
        parts.append("<div class='chart'><h3>%d. %s <span class='sub'>[%s / 第%s章]</span></h3>" %
                     (idx, _esc(c["title"]), _esc(c["kind"]), _esc(c["chapter"])))
        if c["error"]:
            parts.append("<p class='bad'>此图生成失败：%s</p>" % _esc(c["error"]))
        else:
            parts.append("<img alt='%s' src='data:image/png;base64,%s'>" % (_esc(c["title"]), c["image"]))
            review = c["review"] or {}
            sat = review.get("satisfied") or []
            unsat = review.get("not_satisfied") or []
            unver = review.get("unverified") or []
            parts.append("<details open><summary>口径审计卡：%d 通过 / %d 未满足 / %d 待复核</summary>" %
                         (len(sat), len(unsat), len(unver)))
            parts.append("<ul><li class='good'>通过：%s</li>" % (_esc("、".join(sat) or "无")))
            parts.append("<li class='bad'>未满足：%s</li>" % (_esc("、".join(unsat) or "无")))
            parts.append("<li class='warn'>待人工复核：%s</li></ul>" % (_esc("、".join(unver) or "无")))
            parts.append(_json_block(c["audit"]))
            parts.append("</details>")
        parts.append("</div>")
    parts.append("</section>")

    parts.append("<section><h2>三、%s</h2><ul>" % _DISTRUST)
    for item in distrust:
        parts.append("<li>%s</li>" % _esc(item))
    parts.append("</ul></section>")

    parts.append("<section><h2>四、方法边界</h2><ul>")
    parts.append("<li>自动选图按字段类型机械判断，不推断业务因果；相关性不等于因果。</li>")
    parts.append("<li>缺失值显式标注，不补零；不同量级指标不偷偷共用双轴。</li>")
    for item in limits:
        parts.append("<li>%s</li>" % _esc(item))
    parts.append("</ul></section>")
    parts.append("<footer>bvkit report · 审计产物与本报告同目录（.audit.json）· 可用浏览器打印为 PDF</footer>")
    parts.append("</div></body></html>")
    return "".join(parts)


def build_report(spec, out_path=None, force=False):
    """生成单页 HTML 报告。返回路径与审计摘要。"""
    out_path = out_path or spec.get("out")
    if not out_path:
        raise BVSpecError("spec 缺少 out（报告路径，如 out/sales_report 或 out/report.html）")
    out_path = os.path.abspath(out_path)
    if out_path.lower().endswith(".html"):
        html_path = out_path
        base = out_path[:-5]
    else:
        base = out_path
        html_path = base + ".html"
    os.makedirs(os.path.dirname(html_path) or ".", exist_ok=True)

    rows, meta = _load(spec)
    profile, prepared = validate(rows, spec={}, meta=meta)
    issues = list(profile["issues"])
    max_charts = (spec.get("params") or {}).get("max_charts", 4)
    plans, cols_meta = _make_plans(profile, prepared, rows, max_charts)

    style = setup_style(spec.get("font_path"), dpi=int(spec.get("dpi", 140)))
    dpi = int(spec.get("dpi", 140))
    generated = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with tempfile.TemporaryDirectory(prefix="bvkit_report_") as tmpdir:
        charts = [_render_chart(plan, spec, meta, style, tmpdir, i, dpi)
                  for i, plan in enumerate(plans, 1)]
        html_text = _build_html(spec, profile, issues, charts, meta, cols_meta, generated, [], [])

    distrust, limits = [], []
    for i in issues:
        if i["level"] in ("error", "warn"):
            distrust.append("[%s] %s：%s" % (i["level"], i.get("col") or "*", i["msg"]))
    chart_errors = []
    not_satisfied = []
    for c in charts:
        if c["error"]:
            chart_errors.append("%s：%s" % (c["title"], c["error"]))
            distrust.append("%s 生成失败：%s" % (c["title"], c["error"]))
            continue
        review = c["review"] or {}
        for rule in review.get("not_satisfied") or []:
            not_satisfied.append(rule)
            distrust.append("%s：规则 %s 未满足" % (c["title"], rule))
        for rule in review.get("unverified") or []:
            distrust.append("%s：规则 %s 需人工复核" % (c["title"], rule))

    # 把不可信提示和边界回填进 HTML（先算完再写，避免两遍渲染图片）
    html_text = _build_html(spec, profile, issues, charts, meta, cols_meta,
                            generated, distrust or ["未发现明确口径冲突；自动选图不替代业务判断，请人工确认指标定义与时间口径。"], limits)
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html_text)

    sidecar = {
        "version": VERSION, "generated": generated,
        "source": (meta or {}).get("path") or "inline",
        "profile": {"n_rows": profile["n_rows"], "columns": profile["columns"],
                    "missing_cells": profile["missing_cells"]},
        "issues": issues, "charts": [
            {"title": c["title"], "kind": c["kind"], "chapter": c["chapter"],
             "audit": c["audit"], "error": c["error"]} for c in charts],
        "distrust": distrust, "chart_errors": chart_errors,
        "not_satisfied": not_satisfied,
    }
    audit_path = base + ".audit.json"
    with open(audit_path, "w", encoding="utf-8") as f:
        json.dump(sidecar, f, ensure_ascii=False, indent=2)

    errors = [i for i in issues if i["level"] == "error"]
    warns = [i for i in issues if i["level"] == "warn"]
    return {"html": html_path, "audit": audit_path, "charts": charts,
            "chart_errors": chart_errors, "not_satisfied": not_satisfied,
            "errors": errors, "warnings": warns, "force": force}
