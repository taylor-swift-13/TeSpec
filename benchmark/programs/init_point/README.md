# init_point

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/init_point/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 1 个函数配对、6 行输入，去重后有 6 个 QCP 输入。主程序验证结果为 CN [通过](../../results/init_point/cn/results.json)，QCP [内核通过](../../results/init_point/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. init_point · 主变体

`init_point-d4fcca89f0c30e72` · `source_reviewed`

- CN [cn_original:init_point](../../programs/init_point/variants/cn_original_init_point/cn/init_point.c)，[规约声明](../../programs/init_point/variants/cn_original_init_point/cn/init_point.c)，出自 [CN 示例 init_point.c](../../../arxiv/fulminate-cn/src/examples/init_point.c)
- QCP [qcp_existing:476459c98ec1bb030189](../../programs/init_point/variants/qcp_existing_476459c98ec1bb030189/qcp/init_point.qcp.c)，出自 [QCP 翻译 init_point.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/init_point.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `region_0` | `{"region_index":0,"byte_offset":0,"entry_fields":"uninitialized (Block/undef ownership)"}` | PASS | [PASS](../../results/init_point/fulminate/results.json) | [PASS](../../results/init_point/tespec/current-executions.json) | [PASS](../../results/init_point/tespec/current-executions.json) |
| `region_1` | `{"region_index":1,"byte_offset":8,"entry_fields":"uninitialized (Block/undef ownership)"}` | PASS | [PASS](../../results/init_point/fulminate/results.json) | [PASS](../../results/init_point/tespec/current-executions.json) | [PASS](../../results/init_point/tespec/current-executions.json) |
| `region_2` | `{"region_index":2,"byte_offset":16,"entry_fields":"uninitialized (Block/undef ownership)"}` | PASS | [PASS](../../results/init_point/fulminate/results.json) | [PASS](../../results/init_point/tespec/current-executions.json) | [PASS](../../results/init_point/tespec/current-executions.json) |
| `region_3` | `{"region_index":3,"byte_offset":24,"entry_fields":"uninitialized (Block/undef ownership)"}` | PASS | [PASS](../../results/init_point/fulminate/results.json) | [PASS](../../results/init_point/tespec/current-executions.json) | [PASS](../../results/init_point/tespec/current-executions.json) |
| `region_4` | `{"region_index":4,"byte_offset":32,"entry_fields":"uninitialized (Block/undef ownership)"}` | PASS | [PASS](../../results/init_point/fulminate/results.json) | [PASS](../../results/init_point/tespec/current-executions.json) | [PASS](../../results/init_point/tespec/current-executions.json) |
| `region_5` | `{"region_index":5,"byte_offset":40,"entry_fields":"uninitialized (Block/undef ownership)"}` | PASS | [PASS](../../results/init_point/fulminate/results.json) | [PASS](../../results/init_point/tespec/current-executions.json) | [PASS](../../results/init_point/tespec/current-executions.json) |
