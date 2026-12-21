# runtime-extras__bad_free

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/runtime-extras__bad_free/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 3 个函数配对、8 行输入，去重后有 8 个 QCP 输入。主程序验证结果为 CN [接受（信任目标）](../../results/runtime-extras__bad_free/cn/results.json)，QCP [独立运行被拒](../../results/runtime-extras__bad_free/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. bad_free · 主变体

`runtime-extras__bad_free-b4c86c56c4b118d0` · `no_explicit_cn_contract`

- CN [cn_original:runtime-extras__bad_free.broken](../../programs/runtime-extras__bad_free/variants/cn_original_runtime-extras__bad_free.broken/cn/bad_free.broken.c)，[规约声明](../../programs/runtime-extras__bad_free/variants/cn_original_runtime-extras__bad_free.broken/cn/bad_free.broken.c)，出自 [CN 示例 bad_free.broken.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/bad_free.broken.c)
- QCP [qcp_existing:cb114566e2b0eb204891](../../programs/runtime-extras__bad_free/variants/qcp_existing_cb114566e2b0eb204891/qcp/bad_free.qcp.c)，出自 [QCP 翻译 bad_free.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/bad_free/bad_free.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `bad_free_translation0_0` | `4096` | FAIL / CRASH / CRASH | [FAIL](../../results/runtime-extras__bad_free/fulminate/results.json) | [CRASH](../../results/runtime-extras__bad_free/tespec/current-executions.json) | [CRASH](../../results/runtime-extras__bad_free/tespec/current-executions.json) |
| `bad_free_translation0_1` | `8192` | FAIL / CRASH / CRASH | [FAIL](../../results/runtime-extras__bad_free/fulminate/results.json) | [CRASH](../../results/runtime-extras__bad_free/tespec/current-executions.json) | [CRASH](../../results/runtime-extras__bad_free/tespec/current-executions.json) |
| `bad_free_translation0_2` | `12288` | FAIL / CRASH / CRASH | [FAIL](../../results/runtime-extras__bad_free/fulminate/results.json) | [CRASH](../../results/runtime-extras__bad_free/tespec/current-executions.json) | [CRASH](../../results/runtime-extras__bad_free/tespec/current-executions.json) |
| `bad_free_translation0_3` | `16384` | FAIL / CRASH / CRASH | [FAIL](../../results/runtime-extras__bad_free/fulminate/results.json) | [CRASH](../../results/runtime-extras__bad_free/tespec/current-executions.json) | [CRASH](../../results/runtime-extras__bad_free/tespec/current-executions.json) |
| `bad_free_translation0_4` | `20480` | FAIL / CRASH / CRASH | [FAIL](../../results/runtime-extras__bad_free/fulminate/results.json) | [CRASH](../../results/runtime-extras__bad_free/tespec/current-executions.json) | [CRASH](../../results/runtime-extras__bad_free/tespec/current-executions.json) |
| `bad_free_translation0_5` | `24576` | FAIL / CRASH / CRASH | [FAIL](../../results/runtime-extras__bad_free/fulminate/results.json) | [CRASH](../../results/runtime-extras__bad_free/tespec/current-executions.json) | [CRASH](../../results/runtime-extras__bad_free/tespec/current-executions.json) |

## 2. malloc_int · 主变体

`runtime-extras__bad_free-9fa4c0d3314f82f6` · `source_reviewed`

- CN [cn_original:runtime-extras__bad_free.broken](../../programs/runtime-extras__bad_free/variants/cn_original_runtime-extras__bad_free.broken/cn/bad_free.broken.c)，[规约声明](../../programs/runtime-extras__bad_free/variants/cn_original_runtime-extras__bad_free.broken/cn/bad_free.broken.c)，出自 [CN 示例 bad_free.broken.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/bad_free.broken.c)
- QCP [qcp_existing:cb114566e2b0eb204891](../../programs/runtime-extras__bad_free/variants/qcp_existing_cb114566e2b0eb204891/qcp/bad_free.qcp.c)，出自 [QCP 翻译 bad_free.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/bad_free/bad_free.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `malloc_int_only_entry` | `null` | PASS | [PASS](../../results/runtime-extras__bad_free/fulminate/results.json) | [PASS](../../results/runtime-extras__bad_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__bad_free/tespec/current-executions.json) |

## 3. main · 主变体

`runtime-extras__bad_free-2fadd57aecba362e` · `no_explicit_cn_contract`

- CN [cn_original:runtime-extras__bad_free.broken](../../programs/runtime-extras__bad_free/variants/cn_original_runtime-extras__bad_free.broken/cn/bad_free.broken.c)，[规约声明](../../programs/runtime-extras__bad_free/variants/cn_original_runtime-extras__bad_free.broken/cn/bad_free.broken.c)，出自 [CN 示例 bad_free.broken.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/bad_free.broken.c)
- QCP [qcp_existing:cb114566e2b0eb204891](../../programs/runtime-extras__bad_free/variants/qcp_existing_cb114566e2b0eb204891/qcp/bad_free.qcp.c)，出自 [QCP 翻译 bad_free.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/bad_free/bad_free.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_main_translation0_only_entry` | `null` | FAIL | [FAIL](../../results/runtime-extras__bad_free/fulminate/results.json) | [FAIL](../../results/runtime-extras__bad_free/tespec/current-executions.json) | [FAIL](../../results/runtime-extras__bad_free/tespec/current-executions.json) |
