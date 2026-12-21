# slf17_get_and_free

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/slf17_get_and_free/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 2 个函数配对、12 行输入，去重后有 12 个 QCP 输入。主程序验证结果为 CN [原模块被拒](../../results/slf17_get_and_free/cn/results.json)，QCP [内核通过（含库假设）](../../results/slf17_get_and_free/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. get_and_free · 主变体

`slf17_get_and_free-a37c4385c0a3cef6` · `source_reviewed`

- CN [cn_original:slf17_get_and_free](../../programs/slf17_get_and_free/variants/cn_original_slf17_get_and_free/cn/slf17_get_and_free.c)，[规约声明](../../programs/slf17_get_and_free/variants/cn_original_slf17_get_and_free/cn/slf17_get_and_free.c)，出自 [CN 示例 slf17_get_and_free.c](../../../arxiv/fulminate-cn/src/examples/slf17_get_and_free.c)
- QCP [qcp_existing:e4e09abd8e27f86550ef](../../programs/slf17_get_and_free/variants/qcp_existing_e4e09abd8e27f86550ef/qcp/slf17_get_and_free.qcp.c)，出自 [QCP 翻译 slf17_get_and_free.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/slf17_get_and_free.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_free_body_0` | `0` | PASS | [PASS](../../results/slf17_get_and_free/fulminate/results.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) |
| `original_free_body_1` | `1` | PASS | [PASS](../../results/slf17_get_and_free/fulminate/results.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) |
| `original_free_body_2` | `5` | PASS | [PASS](../../results/slf17_get_and_free/fulminate/results.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) |
| `original_free_body_3` | `2147483648` | PASS | [PASS](../../results/slf17_get_and_free/fulminate/results.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) |
| `original_free_body_4` | `4294967294` | PASS | [PASS](../../results/slf17_get_and_free/fulminate/results.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) |
| `original_free_body_5` | `4294967295` | PASS | [PASS](../../results/slf17_get_and_free/fulminate/results.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) |

## 2. get_and_free

`slf17_get_and_free-27270d0ebe8a7873` · `source_reviewed`

- CN [cn_original:slf17_get_and_free](../../programs/slf17_get_and_free/variants/cn_original_slf17_get_and_free/cn/slf17_get_and_free.c)，[规约声明](../../programs/slf17_get_and_free/variants/cn_original_slf17_get_and_free/cn/slf17_get_and_free.c)，出自 [CN 示例 slf17_get_and_free.c](../../../arxiv/fulminate-cn/src/examples/slf17_get_and_free.c)
- QCP [qcp_existing:b2fb38650e59bc71b20e](../../programs/slf17_get_and_free/variants/qcp_existing_b2fb38650e59bc71b20e/qcp/get-free.c)，出自 [QCP 翻译 get-free.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/get-free.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `trusted_free_interface_0` | `0` | PASS | [PASS](../../results/slf17_get_and_free/fulminate/results.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) |
| `trusted_free_interface_1` | `1` | PASS | [PASS](../../results/slf17_get_and_free/fulminate/results.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) |
| `trusted_free_interface_2` | `5` | PASS | [PASS](../../results/slf17_get_and_free/fulminate/results.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) |
| `trusted_free_interface_3` | `2147483648` | PASS | [PASS](../../results/slf17_get_and_free/fulminate/results.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) |
| `trusted_free_interface_4` | `4294967294` | PASS | [PASS](../../results/slf17_get_and_free/fulminate/results.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) |
| `trusted_free_interface_5` | `4294967295` | PASS | [PASS](../../results/slf17_get_and_free/fulminate/results.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) | [PASS](../../results/slf17_get_and_free/tespec/current-executions.json) |
