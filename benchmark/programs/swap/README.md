# swap

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/swap/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 1 个函数配对、10 行输入，去重后有 10 个 QCP 输入。主程序验证结果为 CN [通过](../../results/swap/cn/results.json)，QCP [内核通过](../../results/swap/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. swap · 主变体

`swap-6fc61a5c65cc8d8c` · `source_reviewed`

- CN [cn_original:swap](../../programs/swap/variants/cn_original_swap/cn/swap.c)，[规约声明](../../programs/swap/variants/cn_original_swap/cn/swap.c)，出自 [CN 示例 swap.c](../../../arxiv/fulminate-cn/src/examples/swap.c)
- QCP [qcp_existing:a9b3242282afbd787167](../../programs/swap/variants/qcp_existing_a9b3242282afbd787167/qcp/swap.qcp.c)，出自 [QCP 翻译 swap.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/swap.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pair_0` | `{"v":0,"w":0,"aliased":false}` | PASS | [PASS](../../results/swap/fulminate/results.json) | [PASS](../../results/swap/tespec/current-executions.json) | [PASS](../../results/swap/tespec/current-executions.json) |
| `pair_1` | `{"v":0,"w":1,"aliased":false}` | PASS | [PASS](../../results/swap/fulminate/results.json) | [PASS](../../results/swap/tespec/current-executions.json) | [PASS](../../results/swap/tespec/current-executions.json) |
| `pair_2` | `{"v":1,"w":0,"aliased":false}` | PASS | [PASS](../../results/swap/fulminate/results.json) | [PASS](../../results/swap/tespec/current-executions.json) | [PASS](../../results/swap/tespec/current-executions.json) |
| `pair_3` | `{"v":5,"w":11,"aliased":false}` | PASS | [PASS](../../results/swap/fulminate/results.json) | [PASS](../../results/swap/tespec/current-executions.json) | [PASS](../../results/swap/tespec/current-executions.json) |
| `pair_4` | `{"v":11,"w":5,"aliased":false}` | PASS | [PASS](../../results/swap/fulminate/results.json) | [PASS](../../results/swap/tespec/current-executions.json) | [PASS](../../results/swap/tespec/current-executions.json) |
| `pair_5` | `{"v":4294967295,"w":0,"aliased":false}` | PASS | [PASS](../../results/swap/fulminate/results.json) | [PASS](../../results/swap/tespec/current-executions.json) | [PASS](../../results/swap/tespec/current-executions.json) |
| `pair_6` | `{"v":0,"w":4294967295,"aliased":false}` | PASS | [PASS](../../results/swap/fulminate/results.json) | [PASS](../../results/swap/tespec/current-executions.json) | [PASS](../../results/swap/tespec/current-executions.json) |
| `pair_7` | `{"v":4294967295,"w":4294967295,"aliased":false}` | PASS | [PASS](../../results/swap/fulminate/results.json) | [PASS](../../results/swap/tespec/current-executions.json) | [PASS](../../results/swap/tespec/current-executions.json) |
| `pair_8` | `{"v":2147483648,"w":2147483647,"aliased":false}` | PASS | [PASS](../../results/swap/fulminate/results.json) | [PASS](../../results/swap/tespec/current-executions.json) | [PASS](../../results/swap/tespec/current-executions.json) |
| `pair_9` | `{"v":2147483647,"w":2147483648,"aliased":false}` | PASS | [PASS](../../results/swap/fulminate/results.json) | [PASS](../../results/swap/tespec/current-executions.json) | [PASS](../../results/swap/tespec/current-executions.json) |
