# Dbl_Linked_List__singleton

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [本轮 Auto 回执](../../results/Dbl_Linked_List__singleton/auto.json) · [历史结果和成本](../../results/Dbl_Linked_List__singleton/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 1 个函数配对、7 行输入，去重后有 7 个 QCP 输入。主程序验证结果为 CN [兼容头文件下通过](../../results/Dbl_Linked_List__singleton/cn/results.json)，QCP [待证明](../../results/Dbl_Linked_List__singleton/result-cost.json)。

Auto 按输入与策略去重，共 14 次，符合预期 14 次，其中 inline 7 次、modular 7 次。执行器报告执行结束 14 次。Fulminate 按配对行统计，符合预期 7/7。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。Fulminate 沿用归档，TeSpec 两列来自同一批 Auto 重跑。点击状态查看回执，原因和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. singleton · 主变体

`Dbl_Linked_List__singleton-b43e0d4dc0fa3d93` · `source_reviewed`

- CN [cn_original:Dbl_Linked_List__singleton](../../programs/Dbl_Linked_List__singleton/variants/cn_original_Dbl_Linked_List__singleton/cn/singleton.c)，[规约声明](../../programs/Dbl_Linked_List__singleton/variants/cn_original_Dbl_Linked_List__singleton/cn/singleton.c)，出自 [CN 示例 singleton.c](../../../arxiv/fulminate-cn/src/examples/Dbl_Linked_List/singleton.c)
- QCP [qcp_existing:8f229e47d6649f2a2eb8](../../programs/Dbl_Linked_List__singleton/variants/qcp_existing_8f229e47d6649f2a2eb8/qcp/dll_singleton.qcp.c)，出自 [QCP 翻译 dll_singleton.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/dll_singleton/dll_singleton.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `element_0` | `-2147483648` | PASS | [PASS](../../results/Dbl_Linked_List__singleton/fulminate/results.json) | [PASS](../../results/Dbl_Linked_List__singleton/auto.json) | [PASS](../../results/Dbl_Linked_List__singleton/auto.json) |
| `element_1` | `-100` | PASS | [PASS](../../results/Dbl_Linked_List__singleton/fulminate/results.json) | [PASS](../../results/Dbl_Linked_List__singleton/auto.json) | [PASS](../../results/Dbl_Linked_List__singleton/auto.json) |
| `element_2` | `-1` | PASS | [PASS](../../results/Dbl_Linked_List__singleton/fulminate/results.json) | [PASS](../../results/Dbl_Linked_List__singleton/auto.json) | [PASS](../../results/Dbl_Linked_List__singleton/auto.json) |
| `element_3` | `0` | PASS | [PASS](../../results/Dbl_Linked_List__singleton/fulminate/results.json) | [PASS](../../results/Dbl_Linked_List__singleton/auto.json) | [PASS](../../results/Dbl_Linked_List__singleton/auto.json) |
| `element_4` | `1` | PASS | [PASS](../../results/Dbl_Linked_List__singleton/fulminate/results.json) | [PASS](../../results/Dbl_Linked_List__singleton/auto.json) | [PASS](../../results/Dbl_Linked_List__singleton/auto.json) |
| `element_5` | `5` | PASS | [PASS](../../results/Dbl_Linked_List__singleton/fulminate/results.json) | [PASS](../../results/Dbl_Linked_List__singleton/auto.json) | [PASS](../../results/Dbl_Linked_List__singleton/auto.json) |
| `element_6` | `2147483647` | PASS | [PASS](../../results/Dbl_Linked_List__singleton/fulminate/results.json) | [PASS](../../results/Dbl_Linked_List__singleton/auto.json) | [PASS](../../results/Dbl_Linked_List__singleton/auto.json) |
