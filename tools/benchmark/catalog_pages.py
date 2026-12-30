"""Render the benchmark landing page and the per-program input tables."""

from collections import Counter, defaultdict
from pathlib import Path

ORIGINS = {
    "original_cn": "CN 示例",
    "constructed_paired": "配对变体",
    "existing_qcp_translation": "QCP 翻译",
}
VERDICTS = {
    "VERIFIED": "通过",
    "VERIFIED_WITH_COMPAT_HEADERS": "兼容头文件下通过",
    "VERIFIED_KERNEL_CHECKED": "内核通过",
    "VERIFIED_KERNEL_CHECKED_WITH_RUNTIME_LIBRARY_ASSUMPTIONS": "内核通过（含库假设）",
    "ACCEPTED_TARGETS_TRUSTED": "接受（信任目标）",
    "ACCEPTED_WITH_NEGATIVE_TARGETS_TRUSTED": "接受（信任负例目标）",
    "CLIENT_MAIN_RESOURCE_REJECTED": "客户端资源被拒",
    "ORIGINAL_MODULE_REJECTED": "原模块被拒",
    "ORIGINAL_CN_MODULE_REJECTED": "原模块被拒",
    "STANDALONE_NATIVE_REJECTED": "独立运行被拒",
    "VC_GENERATED_PROOF_PENDING": "待证明",
    "REFUTED_KERNEL_CHECKED": "内核确认反例",
    "NOT_RERUN_ON_CHANGED_SOURCE": "源码已改，待重验",
    "NOT_RECHECKED_AFTER_SPEC_REVISION": "规约已改，待重验",
    "STALE_SOURCE": "源码不符",
}
TOOLS = ("fulminate", "tespec_inline", "tespec_modular")


def link(text, path, depth=3):
    path = path.split("#")[0]
    if path.startswith("benchmark/"):
        path = path.removeprefix("benchmark/")
        depth -= 1
    return f"[{text}]({'../' * depth}{path})"


def origin(pair, lang):
    name = pair[lang + "_origin"]
    kind = pair[lang + "_origin_kind"]
    label = ORIGINS[kind] + " " + Path(name).name
    if pair[lang + "_origin_sha256"] != pair[lang + "_sha256"]:
        label += "（有修改）"
    return link(label, name)


def verdict(group, lang, depth):
    status = group[lang + "_verdict"]
    return link(VERDICTS.get(status, status), group[lang + "_evidence"], depth)


def counts(rows, tool):
    if tool.startswith("tespec_"):
        rows = {r["qcp_input_id"]: r for r in rows}.values()
    tally = Counter(row["actual_" + tool] for row in rows)
    return " · ".join(f"{s} {n}" for s, n in sorted(tally.items()))


def case_line(row):
    expected = [row["expected_" + tool] for tool in TOOLS]
    oracle = expected[0] if len(set(expected)) == 1 else " / ".join(expected)
    actual = [link(row["actual_" + tool], row[tool + "_evidence"]) for tool in TOOLS]
    if row["fulminate_relinked"]:
        actual[0] += "（复用）"
    value = row["value_json"].replace("|", "\\|")
    ident = f"`{row['case_id']}`"
    if row["qcp_fixture"]:
        ident = link(ident, row["qcp_fixture"])
    return f"| {ident} | `{value}` | {oracle} | " + " | ".join(actual) + " |"


def group_page(group, pairs, rows):
    by_pair = defaultdict(list)
    for row in rows:
        by_pair[row["pair_id"]].append(row)
    lines = [
        f"# {group['group']}",
        "",
        "[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · "
        + link("本轮 Auto 回执", group["auto_results"])
        + " · " + link("历史结果和成本", group["results"])
        + " · [统计口径](../../cn-qcp/README.md)",
        "",
        (
            f"本组有 {len(pairs)} 个函数配对、{len(rows)} 行输入，去重后有 {group['qcp_inputs']} 个 QCP 输入。"
            f"主程序验证结果为 CN {verdict(group, 'cn', 3)}，QCP {verdict(group, 'qcp', 3)}。"
        ),
        "",
        (
            f"Auto 按输入与策略去重，共 {group['auto_executions']} 次，符合预期 {group['auto_matches']} 次，"
            f"其中 inline {group['inline_matches']} 次、modular {group['modular_matches']} 次。"
            f"执行器报告执行结束 {group['auto_completed']} 次。"
            f"Fulminate 按配对行统计，符合预期 {group['fulminate_matches']}/{group['cases']}。"
        ),
        "",
        (
            "预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。"
            "Fulminate 沿用归档，TeSpec 两列来自同一批 Auto 重跑。点击状态查看回执，原因和故障码见[输入表](../../cn-qcp/cases.csv)。"
            "带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。"
        ),
    ]
    for n, pair in enumerate(pairs, 1):
        fn = pair["cn_function"]
        if fn != pair["qcp_function"]:
            fn += " → " + pair["qcp_function"]
        primary = " · 主变体" if pair["primary_variants"] else ""
        lines.extend(
            [
                "",
                f"## {n}. {fn}{primary}",
                "",
                f"`{pair['pair_id']}` · `{pair['scope']}`",
                "",
                (
                    f"- CN {link(pair['cn_variant'], pair['cn_source'])}，"
                    f"{link('规约声明', pair['cn_declaration'])}，出自 {origin(pair, 'cn')}"
                ),
                f"- QCP {link(pair['qcp_variant'], pair['qcp_source'])}，出自 {origin(pair, 'qcp')}",
                "",
                "| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |",
                "| --- | --- | --- | --- | --- | --- |",
            ]
        )
        lines.extend(case_line(row) for row in by_pair[pair["pair_id"]])
    return "\n".join(lines) + "\n"


def pages(bench, groups, pairs, cases, upstream, auto):
    targets, inputs = defaultdict(list), defaultdict(list)
    yield bench / "results/auto.md", comparison(groups, cases, auto)
    for pair in pairs:
        targets[pair["group"]].append(pair)
    for case in cases:
        inputs[case["group"]].append(case)
    lines = [
        "# CN–QCP 配对基准",
        "",
        "[跨调用资源组合复跑](formaleval/composition/README.md)给出本轮结果，以下链接保留原始实验。",
        "",
        "[配对实验](comparison/README.md)保留本页 45 组，另有 [147 题 FormalEval](formaleval/README.md)。[逐组对照](comparison/tasks.csv)列出配对范围和判定数。",
        "",
        (
            f"共 {len(groups)} 组、{len(pairs)} 个函数配对、{len(cases):,} 行配对输入。"
            "点击题名查看两端源码、规约出处和每条输入的预期及实测结果。点击验证结论查看主程序回执。"
        ),
        "",
        (
            "[配对方法与重放](cn-qcp/README.md) · [程序组](cn-qcp/groups.csv) · "
            "[函数与出处](cn-qcp/pairs.csv) · [逐输入结果](cn-qcp/cases.csv) · "
            "[评测协议](protocol.json) · [证据说明](results/README.md)"
        ),
        "",
        (
            f"题目来自 [rems-project/cn-tutorial]({upstream['repository']}/tree/{upstream['revision']}/src/examples) "
            f"的 `{upstream['branch']}` 分支，固定在 [`{upstream['revision'][:12]}`](../{upstream['lock']})。"
            f"共 {upstream['files']} 份 CN 示例，另有对应的 QCP 翻译和构造变体。"
        ),
        "",
        "[12 月 27 日逐项重跑](cn-qcp/auto-20261227.csv)有 2,529 次符合计划，527 次 UNKNOWN，详见[版本对照](cn-qcp/README.md)。下表保留原归档。",
        "",
        (
            f"[归档 Auto 对比](results/auto.md)使用 sac `{auto['executor']['sac_revision'][:8]}`，"
            f"{auto['matches']:,}/{auto['executions']:,} 次符合预期，"
            f"{auto['matching_groups']}/{len(groups)} 组两种策略全部符合预期。"
        ),
        "",
        (
            "CN、QCP 两列只描述主程序验证。Fulminate 沿用归档，按配对输入统计。"
            "TeSpec 各策略按不同 QCP 输入统计，同一输入共享的执行只计一次。"
            "FAIL 可符合负例预期。结果包含受限配对。"
        ),
        "",
        "| 题目 | CN 示例出处 | 配对 / 输入 | CN | QCP | Fulminate | TeSpec inline | TeSpec modular |",
        "| --- | --- | ---: | --- | --- | --- | --- | --- |",
    ]
    for n, group in enumerate(groups, 1):
        name = group["group"]
        group_pairs, rows = targets[name], inputs[name]
        page = bench / "programs" / name / "README.md"
        yield page, group_page(group, group_pairs, rows)
        sources = sorted(
            {
                x["cn_origin"]
                for x in group_pairs
                if x["cn_origin_kind"] == "original_cn"
            }
        )
        origins = "<br>".join(
            link(path.split("/examples/")[-1], path, 1) for path in sources
        )
        results = " | ".join(counts(rows, tool) for tool in TOOLS)
        lines.append(
            f"| {n}. [{name}](programs/{name}/README.md) | {origins} | {len(group_pairs)} / {len(rows)} "
            f"| {verdict(group, 'cn', 1)} | {verdict(group, 'qcp', 1)} | {results} |"
        )
    lines.extend(
        [
            "",
            (
                "表格由 `python3 tools/benchmark/catalog.py --write` 生成。"
                "直接运行 `python3 tools/benchmark/catalog.py` 校验来源、配对、证据和所有表格。"
            ),
        ]
    )
    yield bench / "README.md", "\n".join(lines) + "\n"

def comparison(groups, cases, auto):
    old = auto["archive"]
    before = auto.get("before")
    total = auto["executions"]
    matched = sum(c["fulminate_match"] for c in cases)
    previous_groups = sum(g["archive_matches"] == g["auto_executions"] for g in groups)
    local_groups = sum(g["before_matches"] == g["auto_executions"] for g in groups)
    outcomes = "、".join(f"{status} {n:,} 次" for status, n in auto["statuses"].items())
    stopped = "、".join(f"{status} {n} 次" for status, n in auto["early_stops"].items())
    audits = auto["boundary_checks"]
    rows = [
        "# CN–QCP 配对实验的 Auto 重放",
        "",
        "[逐题目录](../README.md) · [逐输入判定](../cn-qcp/cases.csv) · [批次摘要](auto.json)",
        "",
        (f"共 {len(groups)} 组、{len(cases):,} 行 CN 配对，去重后 {total // 2:,} 个 QCP 输入。"
        "每个输入分别执行 inline、modular。按实际状态与对应策略预期一致计分，CRASH 还要核对故障码和原始诊断。"),
        "",
        (f"本轮 {auto['matches']:,}/{total:,} 次符合预期（{auto['matches']/total:.2%}），"
        f"{auto['matching_groups']}/{len(groups)} 组全部符合预期。"
        f"判定分布为 {outcomes}。"),
        "",
        f"执行器报告执行结束 {auto['completed']:,} 次。"
        + (f"另外 {total - auto['completed']} 次提前停止，其中 {stopped}。" if stopped else "")
        + "调用前置条件反例和运行故障都可能使执行提前结束。",
        "",
        (f"使用 sac `{auto['executor']['sac_revision'][:12]}`。"
        f"modular 补做 {audits['replays']} 次[调用边界复核](../../docs/auto.md#调用边界复核)，"
        f"其中 {audits['refutations']} 次找到合约反例。复核不计入输入总数。"
        "结果只覆盖给定绑定和各策略的检查范围，不能据此推断所有输入都满足规约。"),
        "",
        "| 统计范围 | 符合预期 | ERROR | UNKNOWN | 其他不符 |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]

    def line(label, stats, statuses):
        misses = stats.get("executions", total) - stats["matches"]
        errors, unknown = statuses.get("ERROR", 0), statuses.get("UNKNOWN", 0)
        rows.append(f"| {label} | {stats['matches']:,}/{stats.get('executions', total):,} | {errors} | {unknown} | {misses-errors-unknown} |")

    line("历史分组汇总", old, old["mismatches"])
    if before:
        line("改前本机重放", before, before["statuses"])
    line("本轮 Auto", auto, auto["statuses"])
    for mode, stats in auto["strategies"].items():
        line(mode, stats, stats["statuses"])
    rows.extend([
        "",
        (f"历史汇总有 {previous_groups}/{len(groups)} 组全部符合预期。"
        f"本轮恢复 {old['recovered']} 次，新增不符 {old['regressions']} 次。"
        "历史列核对各组 latest_results 中的 Auto 计数和异常清单。历史补跑缺少的成功明细不作推断。"),
        "",
    ])
    for status, counts_ in old["transitions"].items():
        values = "、".join(f"{key} {value} 次" for key, value in counts_.items())
        rows.append(f"- 历史不符的 {sum(counts_.values())} 次 {status}，本轮为 {values}。")
    if before:
        rows.extend([
            "",
            (f"改前按相同计划在本机重放，{local_groups}/{len(groups)} 组全部符合预期，"
            f"执行器报告执行结束 {before['completed']:,} 次。历史异常中已有 {before['archive_already_matched']} 次符合预期。"
            f"相对本机改前，恢复 {before['recovered']} 次，新增不符 {before['regressions']} 次。"
            "改前保留旧路径、布局和运行环境兼容性导致的失败。"),
        ])
    rows.extend([
        "",
        (f"Fulminate 沿用归档，{matched:,}/{len(cases):,} 行符合预期。"
        "配对行保留原始 RUNTIME_FAILURE，按预期 FAIL 计分。"
        "主程序全称验证、ITP 和历史成本单列，不计入本轮。"),
        "",
        "## 分组对比",
        "",
        "点击题名查看程序和出处，点击本轮计数查看逐次回执。各列显示符合预期次数。",
        "",
        "| 组 | 执行数 | 历史 | 改前 | 本轮 | inline | modular |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for g in groups:
        name = g["group"]
        rows.append(
            f"| [{name}](../programs/{name}/README.md) | {g['auto_executions']} | {g['archive_matches']} "
            f"| {g['before_matches']} | [{g['auto_matches']}]({name}/auto.json) "
            f"| {g['inline_matches']} | {g['modular_matches']} |"
        )
    return "\n".join(rows) + "\n"
