# incr_first

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/incr_first/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 2 个函数配对、16 行输入，去重后有 16 个 QCP 输入。主程序验证结果为 CN [通过](../../results/incr_first/cn/results.json)，QCP [内核通过](../../results/incr_first/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. incr_first · 主变体

`incr_first-de51e46fc19dbfee` · `source_reviewed`

- CN [cn_original:slf7_basic_incr_first](../../programs/incr_first/variants/cn_original_slf7_basic_incr_first/cn/slf7_basic_incr_first.c)，[规约声明](../../programs/incr_first/variants/cn_original_slf7_basic_incr_first/cn/slf7_basic_incr_first.c)，出自 [CN 示例 slf7_basic_incr_first.c](../../../arxiv/fulminate-cn/src/examples/slf7_basic_incr_first.c)
- QCP [qcp_existing:2ff8722e4b58c01463c5](../../programs/incr_first/variants/qcp_existing_2ff8722e4b58c01463c5/qcp/slf7_basic_incr_first.qcp.c)，出自 [QCP 翻译 slf7_basic_incr_first.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf7_basic_incr_first.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pair_0` | `{"v":0,"w":0}` | PASS | [PASS](../../results/incr_first/fulminate/results.json) | [PASS](../../results/incr_first/tespec/current-executions.json) | [PASS](../../results/incr_first/tespec/current-executions.json) |
| `pair_1` | `{"v":1,"w":0}` | PASS | [PASS](../../results/incr_first/fulminate/results.json) | [PASS](../../results/incr_first/tespec/current-executions.json) | [PASS](../../results/incr_first/tespec/current-executions.json) |
| `pair_2` | `{"v":0,"w":1}` | PASS | [PASS](../../results/incr_first/fulminate/results.json) | [PASS](../../results/incr_first/tespec/current-executions.json) | [PASS](../../results/incr_first/tespec/current-executions.json) |
| `pair_3` | `{"v":5,"w":11}` | PASS | [PASS](../../results/incr_first/fulminate/results.json) | [PASS](../../results/incr_first/tespec/current-executions.json) | [PASS](../../results/incr_first/tespec/current-executions.json) |
| `pair_4` | `{"v":4294967295,"w":0}` | PASS | [PASS](../../results/incr_first/fulminate/results.json) | [PASS](../../results/incr_first/tespec/current-executions.json) | [PASS](../../results/incr_first/tespec/current-executions.json) |
| `pair_5` | `{"v":4294967295,"w":4294967295}` | PASS | [PASS](../../results/incr_first/fulminate/results.json) | [PASS](../../results/incr_first/tespec/current-executions.json) | [PASS](../../results/incr_first/tespec/current-executions.json) |
| `pair_6` | `{"v":2147483648,"w":2147483647}` | PASS | [PASS](../../results/incr_first/fulminate/results.json) | [PASS](../../results/incr_first/tespec/current-executions.json) | [PASS](../../results/incr_first/tespec/current-executions.json) |
| `pair_7` | `{"v":42,"w":99}` | PASS | [PASS](../../results/incr_first/fulminate/results.json) | [PASS](../../results/incr_first/tespec/current-executions.json) | [PASS](../../results/incr_first/tespec/current-executions.json) |

## 2. incr_first_frame

`incr_first-2d5c472765b9b637` · `source_reviewed`

- CN [cn_original:bcp_framerule](../../programs/incr_first/variants/cn_original_bcp_framerule/cn/bcp_framerule.c)，[规约声明](../../programs/incr_first/variants/cn_original_bcp_framerule/cn/bcp_framerule.c)，出自 [CN 示例 bcp_framerule.c](../../../arxiv/fulminate-cn/src/examples/bcp_framerule.c)
- QCP [qcp_existing:a65e4acfd79b054f256b](../../programs/incr_first/variants/qcp_existing_a65e4acfd79b054f256b/qcp/bcp_framerule.qcp.c)，出自 [QCP 翻译 bcp_framerule.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/bcp_framerule.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pair_0` | `{"v":0,"w":0}` | PASS | [PASS](../../results/incr_first/fulminate/results.json) | [PASS](../../results/incr_first/tespec/current-executions.json) | [PASS](../../results/incr_first/tespec/current-executions.json) |
| `pair_1` | `{"v":1,"w":0}` | PASS | [PASS](../../results/incr_first/fulminate/results.json) | [PASS](../../results/incr_first/tespec/current-executions.json) | [PASS](../../results/incr_first/tespec/current-executions.json) |
| `pair_2` | `{"v":0,"w":1}` | PASS | [PASS](../../results/incr_first/fulminate/results.json) | [PASS](../../results/incr_first/tespec/current-executions.json) | [PASS](../../results/incr_first/tespec/current-executions.json) |
| `pair_3` | `{"v":5,"w":11}` | PASS | [PASS](../../results/incr_first/fulminate/results.json) | [PASS](../../results/incr_first/tespec/current-executions.json) | [PASS](../../results/incr_first/tespec/current-executions.json) |
| `pair_4` | `{"v":4294967295,"w":0}` | PASS | [PASS](../../results/incr_first/fulminate/results.json) | [PASS](../../results/incr_first/tespec/current-executions.json) | [PASS](../../results/incr_first/tespec/current-executions.json) |
| `pair_5` | `{"v":4294967295,"w":4294967295}` | PASS | [PASS](../../results/incr_first/fulminate/results.json) | [PASS](../../results/incr_first/tespec/current-executions.json) | [PASS](../../results/incr_first/tespec/current-executions.json) |
| `pair_6` | `{"v":2147483648,"w":2147483647}` | PASS | [PASS](../../results/incr_first/fulminate/results.json) | [PASS](../../results/incr_first/tespec/current-executions.json) | [PASS](../../results/incr_first/tespec/current-executions.json) |
| `pair_7` | `{"v":42,"w":99}` | PASS | [PASS](../../results/incr_first/fulminate/results.json) | [PASS](../../results/incr_first/tespec/current-executions.json) | [PASS](../../results/incr_first/tespec/current-executions.json) |
