"""UpSet plots for exact intersections of multiple sets."""
from collections import Counter, defaultdict
from textwrap import wrap

import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

from core import BVDataError, BVSpecError, new_audit
from validate import is_empty_cell


def _label(value):
    if is_empty_cell(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _membership(rows, params):
    membership = defaultdict(set)
    sizes = Counter()
    duplicates = blank_rows = 0
    available = dict.fromkeys(column for row in rows for column in row)

    columns = params.get("set_columns")
    column_mode = "set_columns" in params
    if column_mode:
        if (not isinstance(columns, list) or len(columns) < 2
                or any(not isinstance(name, str) or not name.strip() for name in columns)
                or len(set(columns)) != len(columns)):
            raise BVSpecError("upset 的 set_columns 须为至少两个互不重复的名单列名")
        if "item" in params or "set" in params:
            raise BVSpecError("upset 请择一指定 set_columns 或 item 与 set")
        sizes.update(dict.fromkeys(columns, 0))
    else:
        item_column, set_column = params.get("item"), params.get("set")
        columns = [item_column, set_column]
        if (any(not isinstance(name, str) or not name.strip() for name in columns)
                or item_column == set_column):
            raise BVSpecError("upset 需要 item 与 set 两个不同的列名，或指定 set_columns")

    absent = [name for name in columns if name not in available]
    if absent:
        raise BVSpecError("upset 未找到列 %s；可用列：%s" %
                          ("、".join(absent), "、".join(map(str, available))))

    for row_index, row in enumerate(rows, start=1):
        values = [_label(row.get(column)) for column in columns]
        if not any(values):
            blank_rows += 1
            continue
        if column_mode:
            pairs = [(member, name) for name, member in zip(columns, values) if member]
        else:
            member, name = values
            if not member or not name:
                missing = item_column if not member else set_column
                raise BVDataError("数据第 %d 行的「%s」为空，无法确定归属" % (row_index, missing))
            pairs = [(member, name)]
        for member, name in pairs:
            if name in membership[member]:
                duplicates += 1
                continue
            membership[member].add(name)
            sizes[name] += 1

    if not membership:
        raise BVDataError("upset 没有有效的名单成员")
    return membership, sizes, duplicates, blank_rows


def _draw_upset(shown, set_names, sizes, total, hidden_members, hidden_combinations, params):
    ink, accent, muted = "#182b39", "#176875", "#546476"
    labels = ["\n".join(wrap(name, width=20)) for name in set_names]
    row_lines = max(label.count("\n") + 1 for label in labels)
    set_y = range(len(set_names))
    columns = range(len(shown))
    label_width = max(1.05, min(2.65, max(map(len, labels)) * 0.16))
    matrix_width = max(4.15, 0.49 * len(shown))
    height = 3.65 + max(1.35, (0.34 + (row_lines - 1) * 0.15) * len(set_names))
    fig = plt.figure(figsize=(2.25 + label_width + matrix_width, height))
    grid = fig.add_gridspec(2, 3, width_ratios=[1.5, label_width, matrix_width],
                           height_ratios=[2, height - 2.9], left=0.06, right=0.96,
                           top=0.77, bottom=0.12, wspace=0.06, hspace=0.06)
    bars = fig.add_subplot(grid[0, 2])
    matrix = fig.add_subplot(grid[1, 2], sharex=bars)
    sets = fig.add_subplot(grid[1, 0], sharey=matrix)
    names = fig.add_subplot(grid[1, 1], sharey=matrix)

    counts = [count for _, count in shown]
    bars.bar(columns, counts, width=0.62, color=accent)
    bars.set_xlim(-0.63, len(shown) - 0.37)
    bars.set_ylim(0, max(counts) * 1.25)
    bars.set_title("精确交集成员数", loc="left", fontsize=10, color=ink, pad=5)
    bars.yaxis.set_major_locator(MaxNLocator(nbins=4, integer=True))
    bars.tick_params(axis="x", bottom=False, labelbottom=False)
    bars.tick_params(axis="y", length=0, labelsize=8, colors=muted)
    bars.grid(axis="y", color="#e3e9ed")
    bars.grid(visible=False, axis="x")
    bars.set_axisbelow(True)
    bars.spines["left"].set_visible(False)
    bars.spines["bottom"].set_color("#c0cbd2")
    for column, count in zip(columns, counts):
        bars.annotate(f"{count:,}", (column, count), xytext=(0, 3), textcoords="offset points",
                      ha="center", va="bottom", fontsize=9, color=ink)

    for panel in (matrix, names, sets):
        panel.axis("off")
    matrix.set_ylim(len(set_names) - 0.5, -0.5)
    row_index = {name: index for index, name in enumerate(set_names)}
    for index, label in enumerate(labels):
        if index % 2 == 0:
            for panel in (matrix, names, sets):
                panel.axhspan(index - 0.5, index + 0.5, color="#f1f5f7", zorder=0)
        names.text(0.98, index, label, ha="right", va="center", fontsize=9, color=ink)
    for column, (combination, _) in zip(columns, shown):
        participating = sorted(row_index[name] for name in combination)
        matrix.scatter([column] * len(set_names), list(set_y), s=16, color="#c9d2d8", zorder=1)
        matrix.vlines(column, participating[0], participating[-1], color=accent, lw=2, zorder=2)
        matrix.scatter([column] * len(participating), participating, s=35, color=accent, zorder=3)

    set_sizes = [sizes[name] for name in set_names]
    max_size = max(set_sizes)
    sets.barh(set_y, set_sizes, height=0.53, color="#8aa9b4")
    sets.set_xlim(max_size * 1.44, 0)
    sets.text(1, 1.008, "各名单成员数", transform=sets.transAxes,
              ha="right", va="bottom", fontsize=9, color=muted)
    for index, size in enumerate(set_sizes):
        sets.annotate(f"{size:,}", (size, index), xytext=(-4, 0), textcoords="offset points",
                      ha="right", va="center", fontsize=9, color=ink)

    fig.text(0.059, 0.95, params.get("title") or "名单之间有哪些重叠？", va="top",
             fontsize=17, color=ink, fontweight="bold")
    summary = f"{total:,} 个不同成员   ·   {len(set_names)} 份名单"
    if hidden_combinations:
        summary += f"   ·   图中省略 {hidden_combinations:,} 种组合（{hidden_members:,} 个成员）"
    fig.text(0.059, 0.885, summary, va="top", fontsize=10, color=muted)
    footer = "深色点标出所属名单。每列只统计恰好属于这些名单的成员。"
    if params.get("note"):
        footer += "\n" + params["note"]
    fig.text(0.059, 0.025, footer, va="bottom", fontsize=8, color=muted)
    return fig


def render_upset(rows, params, spec, meta):
    top_n = params.get("top_n", 15)
    include_members = params.get("include_members", False)
    if type(top_n) is not int or not 1 <= top_n <= 40:
        raise BVSpecError("upset 的 top_n 须为 1 到 40 的整数")
    if not isinstance(include_members, bool):
        raise BVSpecError("upset 的 include_members 须为 true 或 false")

    membership, sizes, duplicates, blank_rows = _membership(rows, params)
    set_names = sorted(sizes, key=lambda name: (-sizes[name], name))
    rank = {name: index for index, name in enumerate(set_names)}
    grouped = defaultdict(list)
    for member, names in membership.items():
        combination = tuple(sorted(names, key=rank.__getitem__))
        grouped[combination].append(member)
    ordered = sorted(grouped, key=lambda names: (-len(grouped[names]), -len(names),
                                                 tuple(rank[name] for name in names)))
    intersections = [(names, len(grouped[names])) for names in ordered]
    shown = intersections[:top_n]
    hidden_combinations = len(intersections) - len(shown)
    displayed = sum(count for _, count in shown)
    total = len(membership)
    hidden_members = sum(count for _, count in intersections[top_n:])
    set_recounts = Counter(dict.fromkeys(set_names, 0))
    records = []
    for index, (names, count) in enumerate(intersections):
        set_recounts.update({name: count for name in names})
        record = {"sets": list(names), "count": count, "shown": index < len(shown)}
        if include_members:
            record["members"] = sorted(grouped[names])
        records.append(record)

    fig = _draw_upset(shown, set_names, sizes, total, hidden_members, hidden_combinations, params)
    audit = new_audit(
        chapter=spec.get("chapter"), renderer="upset", n_records=len(rows),
        data_source=(meta or {}).get("path") or "inline",
        params={**{key: params[key] for key in ("item", "set", "set_columns") if key in params},
                "top_n": top_n, "include_members": include_members, "intersection": "exact"},
        checks={
            "exact_intersections": sum(record["count"] for record in records) == total and set_recounts == sizes,
            "display_coverage_recorded": displayed + hidden_members == total and sum(
                record["count"] for record in records if record["shown"]) == displayed,
            "unique_items": total,
            "sets": len(set_names),
            "duplicate_memberships": duplicates,
            "blank_rows": blank_rows,
            "shown_intersections": len(shown),
            "omitted_intersections": hidden_combinations,
            "shown_items": displayed,
            "omitted_items": hidden_members,
        },
        set_sizes=[{"set": name, "count": sizes[name]} for name in set_names],
        intersections=records,
        dropped=[f"{duplicates} 条重复归属已去重"] if duplicates else [],
        missing=[f"{blank_rows} 行名单数据为空"] if blank_rows else [],
        limits=["每个成员仅属于一个精确组合。单份名单的总人数可跨多个组合。",
                "图表按人数排序，审计保留所有组合的计数。"],
    )
    return fig, audit
