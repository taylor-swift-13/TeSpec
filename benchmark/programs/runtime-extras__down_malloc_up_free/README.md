# runtime-extras__down_malloc_up_free

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/runtime-extras__down_malloc_up_free/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 8 个函数配对、28 行输入，去重后有 28 个 QCP 输入。主程序验证结果为 CN [接受（信任目标）](../../results/runtime-extras__down_malloc_up_free/cn/results.json)，QCP [独立运行被拒](../../results/runtime-extras__down_malloc_up_free/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. read_and_free · 主变体

`runtime-extras__down_malloc_up_free-b344ecd20eaeb0f2` · `source_reviewed`

- CN [cn_original:runtime-extras__down_malloc_up_free](../../programs/runtime-extras__down_malloc_up_free/variants/cn_original_runtime-extras__down_malloc_up_free/cn/down_malloc_up_free.c)，[规约声明](../../programs/runtime-extras__down_malloc_up_free/variants/cn_original_runtime-extras__down_malloc_up_free/cn/down_malloc_up_free.c)，出自 [CN 示例 down_malloc_up_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/down_malloc_up_free.c)
- QCP [qcp_existing:5fd68de541b9252b50d9](../../programs/runtime-extras__down_malloc_up_free/variants/qcp_existing_5fd68de541b9252b50d9/qcp/down_free_asserted.qcp.c)，出自 [QCP 翻译 down_free_asserted.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/down_free_asserted/down_free_asserted.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `read_and_free_translation0_0` | `0` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation0_1` | `1` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation0_2` | `5` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation0_3` | `2147483647` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation0_4` | `4294967294` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation0_5` | `4294967295` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |

## 2. main · 主变体

`runtime-extras__down_malloc_up_free-e2d2cad1a37d7a36` · `client_assertions_only`

- CN [cn_original:runtime-extras__down_malloc_up_free](../../programs/runtime-extras__down_malloc_up_free/variants/cn_original_runtime-extras__down_malloc_up_free/cn/down_malloc_up_free.c)，[规约声明](../../programs/runtime-extras__down_malloc_up_free/variants/cn_original_runtime-extras__down_malloc_up_free/cn/down_malloc_up_free.c)，出自 [CN 示例 down_malloc_up_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/down_malloc_up_free.c)
- QCP [qcp_existing:5fd68de541b9252b50d9](../../programs/runtime-extras__down_malloc_up_free/variants/qcp_existing_5fd68de541b9252b50d9/qcp/down_free_asserted.qcp.c)，出自 [QCP 翻译 down_free_asserted.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/down_free_asserted/down_free_asserted.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_main_translation0_only_entry` | `null` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |

## 3. read_and_free

`runtime-extras__down_malloc_up_free-e3967a6bed93a954` · `source_reviewed`

- CN [cn_original:runtime-extras__down_malloc_up_free](../../programs/runtime-extras__down_malloc_up_free/variants/cn_original_runtime-extras__down_malloc_up_free/cn/down_malloc_up_free.c)，[规约声明](../../programs/runtime-extras__down_malloc_up_free/variants/cn_original_runtime-extras__down_malloc_up_free/cn/down_malloc_up_free.c)，出自 [CN 示例 down_malloc_up_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/down_malloc_up_free.c)
- QCP [qcp_existing:429a7dd21eee618cee03](../../programs/runtime-extras__down_malloc_up_free/variants/qcp_existing_429a7dd21eee618cee03/qcp/down_free_asserted_frame.qcp.c)，出自 [QCP 翻译 down_free_asserted_frame.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/down_free_asserted_frame/down_free_asserted_frame.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `read_and_free_translation1_0` | `0` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation1_1` | `1` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation1_2` | `5` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation1_3` | `2147483647` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation1_4` | `4294967294` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation1_5` | `4294967295` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |

## 4. main

`runtime-extras__down_malloc_up_free-685eb776935d9f37` · `client_assertions_only`

- CN [cn_original:runtime-extras__down_malloc_up_free](../../programs/runtime-extras__down_malloc_up_free/variants/cn_original_runtime-extras__down_malloc_up_free/cn/down_malloc_up_free.c)，[规约声明](../../programs/runtime-extras__down_malloc_up_free/variants/cn_original_runtime-extras__down_malloc_up_free/cn/down_malloc_up_free.c)，出自 [CN 示例 down_malloc_up_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/down_malloc_up_free.c)
- QCP [qcp_existing:429a7dd21eee618cee03](../../programs/runtime-extras__down_malloc_up_free/variants/qcp_existing_429a7dd21eee618cee03/qcp/down_free_asserted_frame.qcp.c)，出自 [QCP 翻译 down_free_asserted_frame.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/down_free_asserted_frame/down_free_asserted_frame.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_main_translation1_only_entry` | `null` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |

## 5. read_and_free

`runtime-extras__down_malloc_up_free-723bd42a43ec5cf0` · `source_reviewed`

- CN [cn_original:runtime-extras__down_malloc_up_free](../../programs/runtime-extras__down_malloc_up_free/variants/cn_original_runtime-extras__down_malloc_up_free/cn/down_malloc_up_free.c)，[规约声明](../../programs/runtime-extras__down_malloc_up_free/variants/cn_original_runtime-extras__down_malloc_up_free/cn/down_malloc_up_free.c)，出自 [CN 示例 down_malloc_up_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/down_malloc_up_free.c)
- QCP [qcp_existing:439fc5f952671082f427](../../programs/runtime-extras__down_malloc_up_free/variants/qcp_existing_439fc5f952671082f427/qcp/down_free_asserted_live.qcp.c)，出自 [QCP 翻译 down_free_asserted_live.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/down_free_asserted_live/down_free_asserted_live.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `read_and_free_translation2_0` | `0` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation2_1` | `1` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation2_2` | `5` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation2_3` | `2147483647` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation2_4` | `4294967294` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation2_5` | `4294967295` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |

## 6. main

`runtime-extras__down_malloc_up_free-98302d5d9909cf1c` · `client_assertions_only`

- CN [cn_original:runtime-extras__down_malloc_up_free](../../programs/runtime-extras__down_malloc_up_free/variants/cn_original_runtime-extras__down_malloc_up_free/cn/down_malloc_up_free.c)，[规约声明](../../programs/runtime-extras__down_malloc_up_free/variants/cn_original_runtime-extras__down_malloc_up_free/cn/down_malloc_up_free.c)，出自 [CN 示例 down_malloc_up_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/down_malloc_up_free.c)
- QCP [qcp_existing:439fc5f952671082f427](../../programs/runtime-extras__down_malloc_up_free/variants/qcp_existing_439fc5f952671082f427/qcp/down_free_asserted_live.qcp.c)，出自 [QCP 翻译 down_free_asserted_live.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/down_free_asserted_live/down_free_asserted_live.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_main_translation2_only_entry` | `null` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |

## 7. read_and_free

`runtime-extras__down_malloc_up_free-7988ed2110926e7d` · `source_reviewed`

- CN [cn_original:runtime-extras__down_malloc_up_free](../../programs/runtime-extras__down_malloc_up_free/variants/cn_original_runtime-extras__down_malloc_up_free/cn/down_malloc_up_free.c)，[规约声明](../../programs/runtime-extras__down_malloc_up_free/variants/cn_original_runtime-extras__down_malloc_up_free/cn/down_malloc_up_free.c)，出自 [CN 示例 down_malloc_up_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/down_malloc_up_free.c)
- QCP [qcp_existing:4e9def0ab64fd350e5cf](../../programs/runtime-extras__down_malloc_up_free/variants/qcp_existing_4e9def0ab64fd350e5cf/qcp/down_malloc_up_free.qcp.c)，出自 [QCP 翻译 down_malloc_up_free.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/down_malloc_up_free/down_malloc_up_free.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `read_and_free_translation3_0` | `0` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation3_1` | `1` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation3_2` | `5` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation3_3` | `2147483647` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation3_4` | `4294967294` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
| `read_and_free_translation3_5` | `4294967295` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |

## 8. main

`runtime-extras__down_malloc_up_free-1cf51e972db1c2fb` · `client_assertions_only`

- CN [cn_original:runtime-extras__down_malloc_up_free](../../programs/runtime-extras__down_malloc_up_free/variants/cn_original_runtime-extras__down_malloc_up_free/cn/down_malloc_up_free.c)，[规约声明](../../programs/runtime-extras__down_malloc_up_free/variants/cn_original_runtime-extras__down_malloc_up_free/cn/down_malloc_up_free.c)，出自 [CN 示例 down_malloc_up_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/down_malloc_up_free.c)
- QCP [qcp_existing:4e9def0ab64fd350e5cf](../../programs/runtime-extras__down_malloc_up_free/variants/qcp_existing_4e9def0ab64fd350e5cf/qcp/down_malloc_up_free.qcp.c)，出自 [QCP 翻译 down_malloc_up_free.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/down_malloc_up_free/down_malloc_up_free.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_main_translation3_only_entry` | `null` | PASS | [PASS](../../results/runtime-extras__down_malloc_up_free/fulminate/results.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__down_malloc_up_free/tespec/current-executions.json) |
