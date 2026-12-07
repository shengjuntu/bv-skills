"""bvkit 边界用例回归：不依赖网络，纯本地，10 秒内跑完。

用法：
    python3 tests/edge_cases.py

每个用例断言「用户能看懂的错误」或「能正常出图」，覆盖首跑最容易踩的坑：
空表、列名写错、时间格式、formats 大小写、缺 out、缺 title、audit 产物路径。
"""
import csv
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CLI = os.path.join(HERE, "..", "scripts", "cli.py")

FOUR_ROWS = "m,v\n2024-01,1\n2024-02,2\n2024-03,3\n2024-04,4\n"
TWO_ROWS = "m,v\n2024-01,1\n2024-02,2\n"

results = []


def run(tmp, spec, *options):
    path = os.path.join(tmp, "spec.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False)
    p = subprocess.run([sys.executable, CLI, "render", "--spec", path, *options],
                       cwd=tmp, capture_output=True, text=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def run_report(tmp, spec, *options):
    path = os.path.join(tmp, "report_spec.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False)
    p = subprocess.run([sys.executable, CLI, "report", "--spec", path, *options],
                       cwd=tmp, capture_output=True, text=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print("  [%s] %s%s" % ("PASS" if cond else "FAIL", name,
                           "" if cond else "  <- " + detail.replace("\n", " ")[:200]))


def base(**kw):
    d = {"kind": "trend", "out": "o", "title": "t", "note": "示例",
         "data": {"path": "d.csv"}, "params": {"x": "m", "series": [{"name": "v", "y": "v"}]}}
    d.update(kw)
    return d


def main():
    with tempfile.TemporaryDirectory() as tmp:
        open(os.path.join(tmp, "d.csv"), "w").write(FOUR_ROWS)
        open(os.path.join(tmp, "d2.csv"), "w").write(TWO_ROWS)
        open(os.path.join(tmp, "empty.csv"), "w").write("")

        print("edge cases:")

        # 1. 只有 2 个时间点（小于 3 条时不触发年月自动识别，过去会 TypeError）
        code, out = run(tmp, base(data={"path": "d2.csv"}))
        check("2 点时间序列能出图", code == 0 and os.path.exists(os.path.join(tmp, "o.png")), out)

        # 2. 空表：要报 BV_DATA，不能 TypeError
        code, out = run(tmp, base(data={"path": "empty.csv"}))
        check("空表报 BV_DATA", "BV_DATA" in out and "空表" in out, out)

        # 3. x 列写错：提示可用列
        code, out = run(tmp, base(params={"x": "nope", "series": [{"name": "v", "y": "v"}]}))
        check("x 列不存在提示可用列", "BV_SPEC" in out and "可用列" in out, out)

        # 4. y 列写错：不能崩在 matplotlib
        code, out = run(tmp, base(params={"x": "m", "series": [{"name": "v", "y": "nope"}]}))
        check("y 列不存在提示可用列", "BV_SPEC" in out and "可用列" in out, out)

        # 5. formats 大写：应生成 .png，不生成 .PNG
        code, out = run(tmp, base(out="o_case", formats=["PNG"]))
        check("formats 大写 PNG 归一化",
              os.path.exists(os.path.join(tmp, "o_case.png"))
              and not os.path.exists(os.path.join(tmp, "o_case.PNG")), out)

        # 6. formats 非法：明确报错而不是静默出别的格式
        code, out = run(tmp, base(out="o_bad", formats=["jpeg"]))
        check("非法 formats 被拒", "BV_SPEC" in out and "png" in out, out)

        # 7. 缺 out：评审拦截并给出对的规则名
        spec = base()
        spec.pop("out")
        code, out = run(tmp, spec)
        check("缺 out 被拦截", code == 3 and "must_have_out" in out, out)

        # 8. 缺 title：不再拦截，用文件名兜底
        spec = base(out="o_notitle")
        spec.pop("title")
        code, out = run(tmp, spec)
        check("缺 title 仍能出图", code == 0 and os.path.exists(os.path.join(tmp, "o_notitle.png")), out)

        # 9. audit 记录产物绝对路径
        audit = os.path.join(tmp, "o_case.audit.json")
        ok = False
        if os.path.exists(audit):
            d = json.load(open(audit, encoding="utf-8"))
            ok = bool(d.get("output")) and os.path.isabs(d["output"][0])
        check("audit.output 记录绝对路径", ok, "audit.json 缺 output")

        # 10. stdout 打印绝对路径，避免产物"跑丢"
        code, out = run(tmp, base(out="o_abs"))
        check("stdout 打印绝对路径", os.path.join(tmp, "o_abs.png") in out, out)

        # ---- bar / pie（v2.2.0 新增类型）----
        with open(os.path.join(tmp, "bar.csv"), "w", encoding="utf-8") as f:
            f.write("cat,val\nA,5\nB,\nC,3\nD,8\n")

        # 11. bar：0 基线出图，缺失类别不补零且记账
        spec = {"kind": "bar", "out": "o_bar", "title": "t", "note": "示例",
                "data": {"path": "bar.csv"}, "params": {"x": "cat", "y": "val"}}
        code, out = run(tmp, spec)
        d = json.load(open(os.path.join(tmp, "o_bar.audit.json"))) if code == 0 else {}
        ok = (code == 0 and os.path.exists(os.path.join(tmp, "o_bar.png"))
              and d.get("checks", {}).get("zero_baseline") is True
              and any(m.startswith("B") for m in d.get("missing", [])))
        check("bar 出图且缺失不补零", ok, out)

        # 12. bar：列名写错给可用列提示
        spec = {"kind": "bar", "out": "o_bar2", "title": "t", "data": {"path": "bar.csv"},
                "params": {"x": "cat", "y": "nope"}}
        code, out = run(tmp, spec)
        check("bar 列名写错给可用列", code != 0 and "可用列" in out, out)

        # 13. bar：top_n 截断必须入 audit
        spec = {"kind": "bar", "out": "o_bar3", "title": "t", "data": {"path": "bar.csv"},
                "params": {"x": "cat", "y": "val", "top_n": 2}}
        code, out = run(tmp, spec)
        d = json.load(open(os.path.join(tmp, "o_bar3.audit.json"))) if code == 0 else {}
        ok = code == 0 and len(d.get("dropped", [])) == 2 and d.get("checks", {}).get("truncated") == 2
        check("bar top_n 截断入 audit", ok, out)

        # 14. pie：超 8 类自动合并「其他」并记账
        with open(os.path.join(tmp, "pie.csv"), "w", encoding="utf-8") as f:
            f.write("k,v\n" + "\n".join("c%d,%d" % (i, 10 + i) for i in range(10)) + "\n")
        spec = {"kind": "pie", "out": "o_pie", "title": "t", "note": "示例",
                "data": {"path": "pie.csv"}, "params": {"x": "k", "y": "v"}}
        code, out = run(tmp, spec)
        d = json.load(open(os.path.join(tmp, "o_pie.audit.json"))) if code == 0 else {}
        ok = (code == 0 and os.path.exists(os.path.join(tmp, "o_pie.png"))
              and any("并入「其他」" in x for x in d.get("dropped", []))
              and d.get("checks", {}).get("slices_sum_to_total") is True)
        check("pie 超 8 类合并并记账", ok, out)

        # 15. pie：负值剔除，不参与占比
        with open(os.path.join(tmp, "pie2.csv"), "w", encoding="utf-8") as f:
            f.write("k,v\nA,6\nB,4\nC,-3\n")
        spec = {"kind": "pie", "out": "o_pie2", "title": "t", "note": "示例",
                "data": {"path": "pie2.csv"}, "params": {"x": "k", "y": "v"}}
        code, out = run(tmp, spec)
        d = json.load(open(os.path.join(tmp, "o_pie2.audit.json"))) if code == 0 else {}
        ok = code == 0 and any(m.startswith("C") for m in d.get("missing", []))
        check("pie 负值剔除并记录", ok, out)

        # 16. sankey：出图，守恒声明，阈值过滤记账
        with open(os.path.join(tmp, "sk.csv"), "w", encoding="utf-8") as f:
            f.write("src,tgt,w\nA,B,100\nB,C,60\nA,C,30\nA,D,5\n")
        spec = {"kind": "sankey", "out": "o_sk", "title": "t", "note": "示例",
                "data": {"path": "sk.csv"},
                "params": {"source": "src", "target": "tgt", "weight": "w", "threshold": 20}}
        code, out = run(tmp, spec)
        d = json.load(open(os.path.join(tmp, "o_sk.audit.json"))) if code == 0 else {}
        ok = (code == 0 and os.path.exists(os.path.join(tmp, "o_sk.png"))
              and d.get("checks", {}).get("flow_conserved") is True
              and any("A→D" in x for x in d.get("dropped", [])))
        check("sankey 出图且阈值记账", ok, out)

        for kind in ("sankey", "chord"):
            collision_spec = dict(spec, kind=kind, out="o_collision", data={"rows": [
                {"src": "甲", "tgt": "其他", "w": 10},
                {"src": "甲", "tgt": "乙", "w": 100},
                {"src": "其他", "tgt": "乙", "w": 5},
            ]})
            code, out = run(tmp, collision_spec)
            audit = json.load(open(os.path.join(tmp, "o_collision.audit.json"))) if code == 0 else {}
            checks = audit.get("checks", {})
            ok = (code == 0 and checks.get("plotted_total") == 115
                  and checks.get("input_by_source") == checks.get("plotted_by_source")
                  and checks.get("aggregation_target") not in (None, "其他")
                  and "flow_conserved" in audit.get("rule_review", {}).get("satisfied", []))
            check("%s 已有「其他」时仍保留权重与来源对账" % kind, ok, out)

        stages = ["渠道", "注册", "试用", "付费"]
        journey = {
            "kind": "sankey", "out": "o_journey", "title": "用户路径", "note": "示例",
            "params": {"stages": stages, "weight": "人数"},
            "data": {"rows": [
                dict(zip(stages, ["搜索", "已注册", "已试用", "已付费"]), 人数=6),
                dict(zip(stages, ["搜索", "已注册", "已试用", "已付费"]), 人数=4),
                dict(zip(stages, ["推荐", "已注册", "已试用", "未付费"]), 人数=5),
                dict(zip(stages, ["搜索", "未注册", "未进入", "未付费"]), 人数=0),
            ]},
        }
        code, out = run(tmp, journey, "--strict")
        audit = json.load(open(os.path.join(tmp, "o_journey.audit.json"))) if code == 0 else {}
        check("多阶段桑基图保留完整路径，重复路径加总且各段守恒",
              code == 0 and audit["checks"]["flow_conserved"]
              and [stage["total"] for stage in audit["stages"]] == [15] * 4
              and [edge["total"] for edge in audit["transitions"]] == [15] * 3
              and audit["paths"] == [
                  {"categories": ["推荐", "已注册", "已试用", "未付费"], "weight": 5},
                  {"categories": ["搜索", "已注册", "已试用", "已付费"], "weight": 10},
              ]
              and audit["checks"]["zero_rows"] == 1, out)

        count_rows = dict(journey, out="o_journey_count", params={"stages": stages},
                          data={"rows": [
                              dict(zip(stages, ["搜索", "", "未进入", "（缺失）"])),
                              dict(zip(stages, ["搜索", None, "未进入", None])),
                              {"渠道": "搜索", "试用": "未进入"},
                          ]})
        code, out = run(tmp, count_rows, "--strict")
        audit = json.load(open(os.path.join(tmp, "o_journey_count.audit.json"))) if code == 0 else {}
        check("多阶段桑基图按行计数，整阶段空值和同名类别各自保留",
              code == 0 and audit["checks"]["total"] == 3
              and audit["stages"][1]["nodes"] == [{"category": None, "weight": 3.0}]
              and audit["stages"][3]["nodes"] == [
                  {"category": "（缺失）", "weight": 1.0}, {"category": None, "weight": 2.0},
              ], out)

        bad_rows = [dict(journey["data"]["rows"][0], 人数=-1)]
        code, out = run(tmp, dict(journey, data={"rows": bad_rows}))
        check("多阶段桑基图拒绝负权重并指出数据行",
              code != 0 and "数据第 1 行" in out and "非负有限数" in out, out)
        code, out = run(tmp, dict(journey, params={"stages": ["渠道", "渠道"]}))
        check("多阶段桑基图拒绝重复阶段", code != 0 and "互不重复" in out, out)

        # 17. chord：出图，负权重剔除
        spec = {"kind": "chord", "out": "o_ch", "title": "t", "note": "示例",
                "data": {"path": "sk.csv"},
                "params": {"source": "src", "target": "tgt", "weight": "w", "threshold": 20}}
        code, out = run(tmp, spec)
        d = json.load(open(os.path.join(tmp, "o_ch.audit.json"))) if code == 0 else {}
        ok = (code == 0 and os.path.exists(os.path.join(tmp, "o_ch.png"))
              and d.get("checks", {}).get("links") == 4
              and d.get("checks", {}).get("threshold_set") is True)
        check("chord 出图且阈值生效", ok, out)

        # 18. sankey：缺列给可用列提示
        spec = {"kind": "sankey", "out": "o_sk2", "title": "t", "data": {"path": "sk.csv"},
                "params": {"source": "src", "target": "nope", "weight": "w"}}
        code, out = run(tmp, spec)
        check("sankey 列名写错给可用列", code != 0 and "可用列" in out, out)

        # 19. waterfall：分项之和 = 总变化，balanced=True
        with open(os.path.join(tmp, "wf.csv"), "w", encoding="utf-8") as f:
            f.write("项目,变化\n期初,100\nA,40\nB,-15\n期末,125\n")
        spec = {"kind": "waterfall", "out": "o_wf", "title": "t", "data": {"path": "wf.csv"},
                "params": {"x": "项目", "y": "变化", "start_label": "期初", "end_label": "期末"}}
        code, out = run(tmp, spec)
        d = json.load(open(os.path.join(tmp, "o_wf.audit.json"))) if code == 0 else {}
        ok = (code == 0 and os.path.exists(os.path.join(tmp, "o_wf.png"))
              and d.get("checks", {}).get("balanced") is True
              and d.get("checks", {}).get("delta") == 0)
        check("waterfall 分项对上总额", ok, out)

        # 20. waterfall：故意对不上，delta 非零且 balanced=False（不静默抹平）
        spec = {"kind": "waterfall", "out": "o_wf2", "title": "t", "data": {"path": "wf.csv"},
                "params": {"x": "项目", "y": "变化", "start_label": "期初", "end_label": "期末", "end": 150}}
        code, out = run(tmp, spec)
        d = json.load(open(os.path.join(tmp, "o_wf2.audit.json"))) if code == 0 else {}
        ok = (code == 0 and d.get("checks", {}).get("balanced") is False
              and d.get("checks", {}).get("delta") == -25)
        check("waterfall 对不上标注差额", ok, out)

        code, out = run(tmp, dict(spec, out="o_wf_strict"), "--strict")
        path = os.path.join(tmp, "o_wf_strict.audit.json")
        audit = json.load(open(path)) if os.path.exists(path) else {}
        check("严格模式返回 3 并保留失败审计",
              code == 3 and "parts_sum_balanced" in audit.get("rule_review", {}).get("not_satisfied", []),
              out)

        # 21. waterfall：缺列给可用列提示
        spec = {"kind": "waterfall", "out": "o_wf3", "title": "t", "data": {"path": "wf.csv"},
                "params": {"x": "nope", "y": "变化"}}
        code, out = run(tmp, spec)
        check("waterfall 列名写错给可用列", code != 0 and "可用列" in out, out)

        # 22. forest：正常出图，CI 有序、合并效应、权重生效
        with open(os.path.join(tmp, "ft.csv"), "w", encoding="utf-8") as f:
            f.write("study,effect,low,high,weight\nA,0.85,0.72,1.00,12\nB,0.92,0.78,1.09,9\n"
                    "C,1.10,0.91,1.33,7\n")
        spec = {"kind": "forest", "out": "o_ft", "title": "t", "data": {"path": "ft.csv"},
                "params": {"study": "study", "effect": "effect", "low": "low", "high": "high",
                           "weight": "weight", "scale": "or", "pooled": 0.95,
                           "pooled_low": 0.85, "pooled_high": 1.06}}
        code, out = run(tmp, spec)
        d = json.load(open(os.path.join(tmp, "o_ft.audit.json"))) if code == 0 else {}
        ok = (code == 0 and os.path.exists(os.path.join(tmp, "o_ft.png"))
              and d.get("checks", {}).get("ci_ordered") is True
              and d.get("checks", {}).get("pooled_declared") is True
              and d.get("checks", {}).get("weight_used") is True
              and d.get("checks", {}).get("n_valid") == 3)
        check("forest 出图且审计完整", ok, out)

        # 23. forest：CI 写反会被剔除并记录，不静默画图
        with open(os.path.join(tmp, "ft_bad.csv"), "w", encoding="utf-8") as f:
            f.write("study,effect,low,high\nA,0.85,1.20,0.72\nB,0.92,0.78,1.09\n")
        spec = {"kind": "forest", "out": "o_ft2", "title": "t", "data": {"path": "ft_bad.csv"},
                "params": {"study": "study", "effect": "effect", "low": "low", "high": "high",
                           "scale": "md", "ref": 0}}
        code, out = run(tmp, spec)
        d = json.load(open(os.path.join(tmp, "o_ft2.audit.json"))) if code == 0 else {}
        ok = (code == 0 and os.path.exists(os.path.join(tmp, "o_ft2.png"))
              and d.get("checks", {}).get("n_invalid_ci") == 1
              and d.get("checks", {}).get("n_valid") == 1
              and any("A" in str(x) for x in d.get("missing", [])))
        check("forest CI 写反被剔除并记录", ok, out)

        # 24. forest：效应量落在区间外也被剔除
        with open(os.path.join(tmp, "ft_out.csv"), "w", encoding="utf-8") as f:
            f.write("study,effect,low,high\nA,2.00,0.72,1.00\nB,0.92,0.78,1.09\n")
        spec = {"kind": "forest", "out": "o_ft3", "title": "t", "data": {"path": "ft_out.csv"},
                "params": {"study": "study", "effect": "effect", "low": "low", "high": "high",
                           "scale": "md", "ref": 0}}
        code, out = run(tmp, spec)
        d = json.load(open(os.path.join(tmp, "o_ft3.audit.json"))) if code == 0 else {}
        ok = (code == 0 and d.get("checks", {}).get("n_invalid_ci") == 1
              and d.get("checks", {}).get("n_valid") == 1)
        check("forest 效应越界被剔除", ok, out)

        # 25. forest：缺效应量列给可用列提示
        spec = {"kind": "forest", "out": "o_ft4", "title": "t", "data": {"path": "ft.csv"},
                "params": {"study": "study", "effect": "nope", "low": "low", "high": "high"}}
        code, out = run(tmp, spec)
        check("forest 列名写错给可用列", code != 0 and "可用列" in out, out)

        # 26. forest：无权重时方块等大（weight_used=False），无合并效应不编造
        with open(os.path.join(tmp, "ft_now.csv"), "w", encoding="utf-8") as f:
            f.write("study,effect,low,high\nA,0.85,0.72,1.00\nB,0.92,0.78,1.09\n")
        spec = {"kind": "forest", "out": "o_ft5", "title": "t", "data": {"path": "ft_now.csv"},
                "params": {"study": "study", "effect": "effect", "low": "low", "high": "high",
                           "scale": "or"}}
        code, out = run(tmp, spec)
        d = json.load(open(os.path.join(tmp, "o_ft5.audit.json"))) if code == 0 else {}
        ok = (code == 0 and d.get("checks", {}).get("weight_used") is False
              and d.get("checks", {}).get("pooled_declared") is False
              and d.get("checks", {}).get("log_scale") is True)
        check("forest 无权重/无合并如实标注", ok, out)

        lists = {
            "kind": "upset", "out": "o_upset", "title": "名单交集", "note": "示例",
            "params": {"set_columns": ["A", "B", "C", "空名单"], "top_n": 1, "include_members": True},
            "data": {"rows": [
                {"A": "001", "B": "1", "C": "", "空名单": ""},
                {"A": "1", "B": "001", "C": "1"},
                {"A": "001", "B": "NA", "C": "NA"},
                {"A": "", "B": "", "C": ""},
            ]},
        }
        code, out = run(tmp, lists, "--strict")
        audit = json.load(open(os.path.join(tmp, "o_upset.audit.json"))) if code == 0 else {}
        check("UpSet 分列名单精确计数，保留前导零、空名单和省略组合",
              code == 0 and audit["checks"]["unique_items"] == 3
              and audit["checks"]["duplicate_memberships"] == 1
              and audit["checks"]["blank_rows"] == 1
              and audit["checks"]["omitted_items"] == 2
              and {"set": "空名单", "count": 0} in audit["set_sizes"]
              and audit["intersections"] == [
                  {"sets": ["B", "A", "C"], "count": 1, "shown": True, "members": ["1"]},
                  {"sets": ["B", "A"], "count": 1, "shown": False, "members": ["001"]},
                  {"sets": ["B", "C"], "count": 1, "shown": False, "members": ["NA"]},
              ], out)

        long_spec = dict(lists, out="o_upset_long",
                         params={"item": "id", "set": "team"},
                         data={"rows": [
                             {"id": "a", "team": "甲"}, {"id": "b", "team": "乙"},
                             {"id": "a", "team": "乙"}, {"id": "a", "team": "甲"},
                         ]})
        code, out = run(tmp, long_spec, "--strict")
        audit = json.load(open(os.path.join(tmp, "o_upset_long.audit.json"))) if code == 0 else {}
        check("UpSet 归属明细按成员去重，默认仅记录人数",
              code == 0 and audit["checks"]["unique_items"] == 2
              and audit["checks"]["duplicate_memberships"] == 1
              and audit["intersections"] == [
                  {"sets": ["乙", "甲"], "count": 1, "shown": True},
                  {"sets": ["乙"], "count": 1, "shown": True},
              ], out)
        code, out = run(tmp, dict(long_spec, data={"rows": [{"id": "a", "team": ""}]}))
        check("UpSet 拒绝归属不完整的明细行", code != 0 and "无法确定归属" in out, out)
        code, out = run(tmp, dict(lists, params={"set_columns": ["A", "写错的列"]}))
        check("UpSet 缺列提示可用列", code != 0 and "可用列" in out, out)

        reference = os.path.abspath(os.path.join(HERE, "..", "references"))
        with open(os.path.join(reference, "ex_cluster_heatmap.json"), encoding="utf-8") as f:
            clustered = json.load(f)
        clustered["data"]["path"] = os.path.join(reference, clustered["data"]["path"])
        clustered["out"] = "o_cluster"
        code, out = run(tmp, clustered, "--strict")
        path = os.path.join(tmp, "o_cluster.audit.json")
        if code == 0:
            with open(path, encoding="utf-8") as f:
                audit = json.load(f)
        else:
            audit = {}
        row_groups = [set(audit.get("row_order", [])[i:i + 3]) for i in range(0, 9, 3)]
        col_groups = [set(audit.get("column_order", [])[i:i + 2]) for i in range(0, 6, 2)]
        check("聚类热力图双轴聚类得到已知的样本组和指标组",
              code == 0 and audit["checks"]["cluster_order_complete"]
              and all(group in row_groups for group in (
                  {"城北站", "高新站", "机场站"}, {"湖滨站", "大学城站", "体育馆站"},
                  {"南港站", "西河站", "老街站"}))
              and all(group in col_groups for group in (
                  {"网站访问", "自助下单"}, {"到店咨询", "现场成交"}, {"预约线索", "回访转化"}))
              and len(audit["clustering"]["rows"]["linkage"]) == 8
              and len(audit["clustering"]["columns"]["linkage"]) == 5
              and audit["scaling"]["ddof"] == 0, out)

        small_params = {"row_label": "id", "columns": ["x", "y"], "scale": "column_zscore"}
        small = dict(clustered, params=small_params, out="o_cluster_small", data={"rows": [
            {"id": "001", "x": "0.1", "y": 1}, {"id": "1", "x": "0.1", "y": 3},
            {"id": "003", "x": "0.1", "y": 5},
        ]})
        code, out = run(tmp, small, "--strict")
        path = os.path.join(tmp, "o_cluster_small.audit.json")
        if code == 0:
            with open(path, encoding="utf-8") as f:
                audit = json.load(f)
        check("聚类热力图按列标准化识别常量列，保留样本编号",
              code == 0 and audit["scaling"]["constant_vectors"] == ["x"]
              and audit["scaling"]["statistics"][0]["std"] == 0
              and set(audit["row_order"]) == {"001", "1", "003"}, out)

        bad_rows = [{"id": "甲", "x": 1, "y": None}, {"id": "乙", "x": 3, "y": 4}]
        code, out = run(tmp, dict(small, data={"rows": bad_rows}))
        check("聚类热力图缺失值报样本和指标", code != 0 and "样本「甲」的指标「y」" in out, out)
        code, out = run(tmp, dict(small, params=dict(small_params, metric="correlation", linkage="ward")))
        check("聚类热力图 Ward 连接法限制为欧氏距离", code != 0 and "需要欧氏距离" in out, out)
        code, out = run(tmp, dict(small, params=dict(small_params, metric="correlation")))
        check("聚类热力图提示相关距离中的常量向量", code != 0 and "聚类向量为常量" in out, out)

        roc_params = {"label": "y", "positive_label": 1, "scores": ["A", "B"], "max_fpr": 0.5}
        roc_rows = [
            {"y": 1, "A": 0.8, "B": 0.91}, {"y": 0, "A": 0.8, "B": 0.30},
            {"y": 1, "A": 0.4, "B": 0.70}, {"y": 0, "A": 0.2, "B": 0.10},
            {"y": 1, "A": "", "B": 0.1}, {"y": 0, "A": 0.9, "B": None},
        ]
        roc = {"kind": "roc", "out": "o_roc", "title": "ROC 测试", "note": "示例",
               "data": {"rows": roc_rows}, "params": roc_params}
        code, out = run(tmp, roc, "--strict")
        if code == 0:
            with open(os.path.join(tmp, "o_roc.audit.json"), encoding="utf-8") as file:
                audit = json.load(file)
            with open(audit["thresholds_csv"], encoding="utf-8-sig", newline="") as file:
                points = list(csv.DictReader(file))
        else:
            audit, points = {}, []
        check("ROC 共用有效样本，同分合并，AUC 与实际阈值可复算",
              code == 0 and audit["checks"]["samples"] == 4
              and audit["excluded_data_rows"] == [5, 6]
              and audit["missing_by_column"] == {"y": 0, "A": 1, "B": 1}
              and [m["auc"] for m in audit["models"]] == [0.625, 1.0]
              and [m["operating_point"]["threshold"] for m in audit["models"]] == [0.4, 0.7]
              and len(points) == 9
              and [(r["tp"], r["fp"], r["tn"], r["fn"]) for r in points if r["selected"] == "True"]
              == [("2", "1", "1", "0"), ("2", "0", "2", "0")], out)
        code, out = run(tmp, dict(roc, out="o_roc_zero", params=dict(roc_params, max_fpr=0)), "--strict")
        if code == 0:
            with open(os.path.join(tmp, "o_roc_zero.audit.json"), encoding="utf-8") as file:
                audit = json.load(file)
        check("ROC 零误报约束能返回不报正例的实际策略",
              code == 0 and audit["models"][0]["operating_point"]["threshold"] is None
              and audit["models"][0]["operating_point"]["decision_rule"] == "no_positive_predictions", out)
        code, out = run(tmp, dict(roc, data={"rows": [roc_rows[0], roc_rows[-1]]}))
        check("ROC 拒绝只有一个类别的共同样本", code != 0 and "共同有效样本" in out, out)
        code, out = run(tmp, dict(roc, data={"rows": [roc_rows[0], dict(roc_rows[1], A="inf")]}))
        check("ROC 非有限得分指出原数据行和列", code != 0 and "数据第 2 行的得分列「A」" in out, out)

        # --- report 模式（v3.0）---
        mixed = ("month,channel,sales,cost\n"
                 "2024-01,A,10,7\n2024-01,B,12,8\n"
                 "2024-02,A,14,9\n2024-02,B,16,10\n"
                 "2024-03,A,18,11\n2024-03,B,20,12\n")
        open(os.path.join(tmp, "report_mixed.csv"), "w", encoding="utf-8").write(mixed)
        report_spec = {"kind": "report", "title": "t", "out": "r1",
                       "data": {"path": "report_mixed.csv"}, "params": {"max_charts": 4}}
        code, out = run_report(tmp, report_spec)
        html_p = os.path.join(tmp, "r1.html")
        audit_p = os.path.join(tmp, "r1.audit.json")
        html_text = open(html_p, encoding="utf-8").read() if os.path.exists(html_p) else ""
        check("report 生成单文件 HTML 与审计", code == 0 and os.path.exists(html_p)
              and os.path.exists(audit_p) and "带口径审计" in html_text
              and "不可信提示" in html_text, out)

        code, out = run_report(tmp, dict(report_spec, out="r2", data={"path": "empty.csv"}))
        check("report 空表报 BV_DATA", code != 0 and "BV_DATA" in out and "空表" in out, out)

        code, out = run_report(tmp, dict(report_spec, out="r3", data={"path": "not_there.csv"}))
        check("report 数据文件不存在可读报错", code != 0 and "not found" in out, out)

        code, out = run_report(tmp, dict(report_spec, out="r4", data={"path": "d.csv"}))
        check("report 只有时间+数值也能出报告", code == 0
              and os.path.exists(os.path.join(tmp, "r4.html")), out)

        code, out = run_report(tmp, dict(report_spec, out="r5", data={"path": "report_mixed.csv"}), "--strict")
        check("report strict 在无规则失败时返回 0", code == 0, out)

    failed = [r for r in results if not r[1]]
    print("\nresult: %s (%d checks, %d failed)" % ("PASS" if not failed else "FAIL",
                                                   len(results), len(failed)))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
