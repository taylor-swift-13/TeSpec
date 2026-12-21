# transpose

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/transpose/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 3 个函数配对、24 行输入，去重后有 24 个 QCP 输入。主程序验证结果为 CN [通过](../../results/transpose/cn/results.json)，QCP [内核通过](../../results/transpose/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. transpose · 主变体

`transpose-25dce00655bf9ace` · `source_reviewed`

- CN [cn_original:transpose](../../programs/transpose/variants/cn_original_transpose/cn/transpose.c)，[规约声明](../../programs/transpose/variants/cn_original_transpose/cn/transpose.c)，出自 [CN 示例 transpose.c](../../../arxiv/fulminate-cn/src/examples/transpose.c)
- QCP [qcp_existing:3f2b378bf563b856a52e](../../programs/transpose/variants/qcp_existing_3f2b378bf563b856a52e/qcp/transpose.qcp.c)，出自 [QCP 翻译 transpose.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/transpose.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `point_0` | `{"x":0,"y":0}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_1` | `{"x":1,"y":-1}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_2` | `{"x":-1,"y":1}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_3` | `{"x":3,"y":4}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_4` | `{"x":-2147483648,"y":2147483647}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_5` | `{"x":2147483647,"y":-2147483648}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_6` | `{"x":-2147483648,"y":-2147483648}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_7` | `{"x":42,"y":42}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |

## 2. transpose

`transpose-6517581217488952` · `source_reviewed`

- CN [cn_original:transpose.broken](../../programs/transpose/variants/cn_original_transpose.broken/cn/transpose.broken.c)，[规约声明](../../programs/transpose/variants/cn_original_transpose.broken/cn/transpose.broken.c)，出自 [CN 示例 transpose.broken.c](../../../arxiv/fulminate-cn/src/examples/transpose.broken.c)
- QCP [qcp_existing:e63917a76eff6b79befd](../../programs/transpose/variants/qcp_existing_e63917a76eff6b79befd/qcp/transpose_historical.qcp.c)，出自 [QCP 翻译 transpose_historical.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/transpose_historical/transpose_historical.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `point_0` | `{"x":0,"y":0}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_1` | `{"x":1,"y":-1}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_2` | `{"x":-1,"y":1}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_3` | `{"x":3,"y":4}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_4` | `{"x":-2147483648,"y":2147483647}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_5` | `{"x":2147483647,"y":-2147483648}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_6` | `{"x":-2147483648,"y":-2147483648}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_7` | `{"x":42,"y":42}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |

## 3. transpose2

`transpose-5ef8bdff04c3eefb` · `source_reviewed`

- CN [cn_original:transpose2](../../programs/transpose/variants/cn_original_transpose2/cn/transpose2.c)，[规约声明](../../programs/transpose/variants/cn_original_transpose2/cn/transpose2.c)，出自 [CN 示例 transpose2.c](../../../arxiv/fulminate-cn/src/examples/transpose2.c)
- QCP [qcp_existing:8ee7d949d0e57a936e02](../../programs/transpose/variants/qcp_existing_8ee7d949d0e57a936e02/qcp/transpose2.qcp.c)，出自 [QCP 翻译 transpose2.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/transpose2.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `point_0` | `{"x":0,"y":0}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_1` | `{"x":1,"y":0}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_2` | `{"x":0,"y":1}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_3` | `{"x":3,"y":4}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_4` | `{"x":4294967295,"y":0}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_5` | `{"x":0,"y":4294967295}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_6` | `{"x":2147483648,"y":2147483647}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
| `point_7` | `{"x":4294967295,"y":4294967295}` | PASS | [PASS](../../results/transpose/fulminate/results.json) | [PASS](../../results/transpose/tespec/current-executions.json) | [PASS](../../results/transpose/tespec/current-executions.json) |
