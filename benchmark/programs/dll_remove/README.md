# dll_remove

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/dll_remove/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 2 个函数配对、18 行输入，去重后有 9 个 QCP 输入。主程序验证结果为 CN [兼容头文件下通过](../../results/dll_remove/cn/gold.json)，QCP [内核通过（含库假设）](../../results/dll_remove/qcp/gold/receipt.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. remove · 主变体

`dll_remove-1526bed68374dbb1` · `source_reviewed`

- CN [cn_original:Dbl_Linked_List__remove](../../programs/dll_remove/variants/cn_original_Dbl_Linked_List__remove/cn/remove.c)，[规约声明](../../programs/dll_remove/variants/cn_original_Dbl_Linked_List__remove/cn/remove.c)，出自 [CN 示例 remove.c](../../../arxiv/fulminate-cn/src/examples/Dbl_Linked_List/remove.c)
- QCP [qcp_existing:39de642df59971ac1570](../../programs/dll_remove/variants/qcp_existing_39de642df59971ac1570/qcp/dll_remove_orig.qcp.c)，出自 [QCP 翻译 dll_remove_orig.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/dll_remove_orig/dll_remove_orig.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `shape_payload_0` | `{"current":-2147483648,"left":[],"right":[]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
| `shape_payload_1` | `{"current":-1,"left":[],"right":[]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
| `shape_payload_2` | `{"current":0,"left":[],"right":[]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
| `shape_payload_3` | `{"current":1,"left":[],"right":[]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
| `shape_payload_4` | `{"current":5,"left":[],"right":[]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
| `shape_payload_5` | `{"current":2147483647,"left":[],"right":[]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
| `shape_payload_6` | `{"current":7,"left":[2],"right":[]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
| `shape_payload_7` | `{"current":7,"left":[],"right":[3]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
| `shape_payload_8` | `{"current":7,"left":[2],"right":[3]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |

## 2. remove

`dll_remove-81ac2516a3aaff52` · `no_explicit_cn_contract`

- CN [cn_original:Dbl_Linked_List__remove_orig.broken](../../programs/dll_remove/variants/cn_original_Dbl_Linked_List__remove_orig.broken/cn/remove_orig.broken.c)，[规约声明](../../programs/dll_remove/variants/cn_original_Dbl_Linked_List__remove_orig.broken/cn/remove_orig.broken.c)，出自 [CN 示例 remove_orig.broken.c](../../../arxiv/fulminate-cn/src/examples/Dbl_Linked_List/remove_orig.broken.c)
- QCP [qcp_existing:39de642df59971ac1570](../../programs/dll_remove/variants/qcp_existing_39de642df59971ac1570/qcp/dll_remove_orig.qcp.c)，出自 [QCP 翻译 dll_remove_orig.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/dll_remove_orig/dll_remove_orig.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `shape_payload_0` | `{"current":-2147483648,"left":[],"right":[]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
| `shape_payload_1` | `{"current":-1,"left":[],"right":[]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
| `shape_payload_2` | `{"current":0,"left":[],"right":[]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
| `shape_payload_3` | `{"current":1,"left":[],"right":[]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
| `shape_payload_4` | `{"current":5,"left":[],"right":[]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
| `shape_payload_5` | `{"current":2147483647,"left":[],"right":[]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
| `shape_payload_6` | `{"current":7,"left":[2],"right":[]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
| `shape_payload_7` | `{"current":7,"left":[],"right":[3]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
| `shape_payload_8` | `{"current":7,"left":[2],"right":[3]}` | PASS | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) | [PASS](../../results/dll_remove/evidence/gold-validation.json) |
