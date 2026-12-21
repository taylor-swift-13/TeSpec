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
        + link("结果和成本", group["results"])
        + " · [统计口径](../../cn-qcp/README.md)",
        "",
        (
            f"本组有 {len(pairs)} 个函数配对、{len(rows)} 行输入，去重后有 {group['qcp_inputs']} 个 QCP 输入。"
            f"主程序验证结果为 CN {verdict(group, 'cn', 3)}，QCP {verdict(group, 'qcp', 3)}。"
        ),
        "",
        (
            "预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。"
            "后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。"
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


def pages(bench, groups, pairs, cases, upstream):
    targets, inputs = defaultdict(list), defaultdict(list)
    for pair in pairs:
        targets[pair["group"]].append(pair)
    for case in cases:
        inputs[case["group"]].append(case)
    lines = [
        "# CN–QCP 配对基准",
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
        (
            "CN、QCP 两列只描述主程序验证。后三列按配对输入统计已有测试记录，含负例及受限配对。"
            "同一 QCP 执行可能对应多行。FAIL 表示实测判定，符合负例预期时也会出现。"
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
