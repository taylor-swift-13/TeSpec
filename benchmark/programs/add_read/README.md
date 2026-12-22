# add_read

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [本轮 Auto 回执](../../results/add_read/auto.json) · [历史结果和成本](../../results/add_read/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 1 个函数配对、8 行输入，去重后有 8 个 QCP 输入。主程序验证结果为 CN [通过](../../results/add_read/cn/results.json)，QCP [内核通过](../../results/add_read/qcp/results.json)。

Auto 按输入与策略去重，共 16 次，符合预期 16 次，其中 inline 8 次、modular 8 次。执行器报告执行结束 16 次。Fulminate 按配对行统计，符合预期 8/8。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。Fulminate 沿用归档，TeSpec 两列来自同一批 Auto 重跑。点击状态查看回执，原因和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. add · 主变体

`add_read-78272310ebea3be6` · `source_reviewed`

- CN [cn_original:add_read](../../programs/add_read/variants/cn_original_add_read/cn/add_read.c)，[规约声明](../../programs/add_read/variants/cn_original_add_read/cn/add_read.c)，出自 [CN 示例 add_read.c](../../../arxiv/fulminate-cn/src/examples/add_read.c)
- QCP [qcp_existing:c018f56b16c92d5c0f4b](../../programs/add_read/variants/qcp_existing_c018f56b16c92d5c0f4b/qcp/add_read.qcp.c)，出自 [QCP 翻译 add_read.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/add_read.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pair_0` | `{"v":0,"w":0}` | PASS | [PASS](../../results/add_read/fulminate/results.json) | [PASS](../../results/add_read/auto.json) | [PASS](../../results/add_read/auto.json) |
| `pair_1` | `{"v":1,"w":0}` | PASS | [PASS](../../results/add_read/fulminate/results.json) | [PASS](../../results/add_read/auto.json) | [PASS](../../results/add_read/auto.json) |
| `pair_2` | `{"v":0,"w":1}` | PASS | [PASS](../../results/add_read/fulminate/results.json) | [PASS](../../results/add_read/auto.json) | [PASS](../../results/add_read/auto.json) |
| `pair_3` | `{"v":5,"w":7}` | PASS | [PASS](../../results/add_read/fulminate/results.json) | [PASS](../../results/add_read/auto.json) | [PASS](../../results/add_read/auto.json) |
| `pair_4` | `{"v":4294967295,"w":0}` | PASS | [PASS](../../results/add_read/fulminate/results.json) | [PASS](../../results/add_read/auto.json) | [PASS](../../results/add_read/auto.json) |
| `pair_5` | `{"v":4294967295,"w":1}` | PASS | [PASS](../../results/add_read/fulminate/results.json) | [PASS](../../results/add_read/auto.json) | [PASS](../../results/add_read/auto.json) |
| `pair_6` | `{"v":4294967295,"w":4294967295}` | PASS | [PASS](../../results/add_read/fulminate/results.json) | [PASS](../../results/add_read/auto.json) | [PASS](../../results/add_read/auto.json) |
| `pair_7` | `{"v":2147483648,"w":2147483648}` | PASS | [PASS](../../results/add_read/fulminate/results.json) | [PASS](../../results/add_read/auto.json) | [PASS](../../results/add_read/auto.json) |
