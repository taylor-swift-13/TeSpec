# transfer

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/transfer/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 2 个函数配对、16 行输入，去重后有 16 个 QCP 输入。主程序验证结果为 CN [通过](../../results/transfer/cn/results.json)，QCP [内核通过](../../results/transfer/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. transfer · 主变体

`transfer-bd73f51585e1a919` · `source_reviewed`

- CN [cn_original:slf8_basic_transfer](../../programs/transfer/variants/cn_original_slf8_basic_transfer/cn/slf8_basic_transfer.c)，[规约声明](../../programs/transfer/variants/cn_original_slf8_basic_transfer/cn/slf8_basic_transfer.c)，出自 [CN 示例 slf8_basic_transfer.c](../../../arxiv/fulminate-cn/src/examples/slf8_basic_transfer.c)
- QCP [qcp_existing:047fe6e8752e8f409178](../../programs/transfer/variants/qcp_existing_047fe6e8752e8f409178/qcp/slf8_basic_transfer.qcp.c)，出自 [QCP 翻译 slf8_basic_transfer.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf8_basic_transfer.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pair_0` | `{"aliased":false,"v":0,"w":0}` | PASS | [PASS](../../results/transfer/fulminate/results.json) | [PASS](../../results/transfer/tespec/current-executions.json) | [PASS](../../results/transfer/tespec/current-executions.json) |
| `pair_1` | `{"aliased":false,"v":1,"w":0}` | PASS | [PASS](../../results/transfer/fulminate/results.json) | [PASS](../../results/transfer/tespec/current-executions.json) | [PASS](../../results/transfer/tespec/current-executions.json) |
| `pair_2` | `{"aliased":false,"v":0,"w":1}` | PASS | [PASS](../../results/transfer/fulminate/results.json) | [PASS](../../results/transfer/tespec/current-executions.json) | [PASS](../../results/transfer/tespec/current-executions.json) |
| `pair_3` | `{"aliased":false,"v":5,"w":11}` | PASS | [PASS](../../results/transfer/fulminate/results.json) | [PASS](../../results/transfer/tespec/current-executions.json) | [PASS](../../results/transfer/tespec/current-executions.json) |
| `pair_4` | `{"aliased":false,"v":4294967295,"w":1}` | PASS | [PASS](../../results/transfer/fulminate/results.json) | [PASS](../../results/transfer/tespec/current-executions.json) | [PASS](../../results/transfer/tespec/current-executions.json) |
| `pair_5` | `{"aliased":false,"v":4294967295,"w":4294967295}` | PASS | [PASS](../../results/transfer/fulminate/results.json) | [PASS](../../results/transfer/tespec/current-executions.json) | [PASS](../../results/transfer/tespec/current-executions.json) |
| `pair_6` | `{"aliased":false,"v":2147483648,"w":2147483648}` | PASS | [PASS](../../results/transfer/fulminate/results.json) | [PASS](../../results/transfer/tespec/current-executions.json) | [PASS](../../results/transfer/tespec/current-executions.json) |
| `pair_7` | `{"aliased":false,"v":42,"w":99}` | PASS | [PASS](../../results/transfer/fulminate/results.json) | [PASS](../../results/transfer/tespec/current-executions.json) | [PASS](../../results/transfer/tespec/current-executions.json) |

## 2. transfer

`transfer-14bf976a242a2636` · `source_reviewed`

- CN [cn_original:slf9_basic_transfer_aliased](../../programs/transfer/variants/cn_original_slf9_basic_transfer_aliased/cn/slf9_basic_transfer_aliased.c)，[规约声明](../../programs/transfer/variants/cn_original_slf9_basic_transfer_aliased/cn/slf9_basic_transfer_aliased.c)，出自 [CN 示例 slf9_basic_transfer_aliased.c](../../../arxiv/fulminate-cn/src/examples/slf9_basic_transfer_aliased.c)
- QCP [qcp_existing:6b0f45228515c00b3e36](../../programs/transfer/variants/qcp_existing_6b0f45228515c00b3e36/qcp/slf9_basic_transfer_aliased.qcp.c)，出自 [QCP 翻译 slf9_basic_transfer_aliased.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf9_basic_transfer_aliased.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pair_0` | `{"aliased":true,"v":0}` | PASS | [PASS](../../results/transfer/fulminate/results.json) | [PASS](../../results/transfer/tespec/current-executions.json) | [PASS](../../results/transfer/tespec/current-executions.json) |
| `pair_1` | `{"aliased":true,"v":1}` | PASS | [PASS](../../results/transfer/fulminate/results.json) | [PASS](../../results/transfer/tespec/current-executions.json) | [PASS](../../results/transfer/tespec/current-executions.json) |
| `pair_2` | `{"aliased":true,"v":5}` | PASS | [PASS](../../results/transfer/fulminate/results.json) | [PASS](../../results/transfer/tespec/current-executions.json) | [PASS](../../results/transfer/tespec/current-executions.json) |
| `pair_3` | `{"aliased":true,"v":2147483647}` | PASS | [PASS](../../results/transfer/fulminate/results.json) | [PASS](../../results/transfer/tespec/current-executions.json) | [PASS](../../results/transfer/tespec/current-executions.json) |
| `pair_4` | `{"aliased":true,"v":2147483648}` | PASS | [PASS](../../results/transfer/fulminate/results.json) | [PASS](../../results/transfer/tespec/current-executions.json) | [PASS](../../results/transfer/tespec/current-executions.json) |
| `pair_5` | `{"aliased":true,"v":4294967294}` | PASS | [PASS](../../results/transfer/fulminate/results.json) | [PASS](../../results/transfer/tespec/current-executions.json) | [PASS](../../results/transfer/tespec/current-executions.json) |
| `pair_6` | `{"aliased":true,"v":4294967295}` | PASS | [PASS](../../results/transfer/fulminate/results.json) | [PASS](../../results/transfer/tespec/current-executions.json) | [PASS](../../results/transfer/tespec/current-executions.json) |
| `pair_7` | `{"aliased":true,"v":42}` | PASS | [PASS](../../results/transfer/fulminate/results.json) | [PASS](../../results/transfer/tespec/current-executions.json) | [PASS](../../results/transfer/tespec/current-executions.json) |
