# dll_add

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/dll_add/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 2 个函数配对、24 行输入，去重后有 12 个 QCP 输入。主程序验证结果为 CN [兼容头文件下通过](../../results/dll_add/cn/results.json)，QCP [规约已改，待重验](../../results/dll_add/result-cost.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. add · 主变体

`dll_add-2975b86c4ad98859` · `source_reviewed`

- CN [cn_original:Dbl_Linked_List__add](../../programs/dll_add/variants/cn_original_Dbl_Linked_List__add/cn/add.c)，[规约声明](../../programs/dll_add/variants/cn_original_Dbl_Linked_List__add/cn/add.c)，出自 [CN 示例 add.c](../../../arxiv/fulminate-cn/src/examples/Dbl_Linked_List/add.c)
- QCP [qcp_existing:ca69c364e8e3c06211ef](../../programs/dll_add/variants/qcp_existing_ca69c364e8e3c06211ef/qcp/dll_add_orig.qcp.c)，出自 [QCP 翻译 dll_add_orig.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/dll_add_orig/dll_add_orig.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `empty_element_0` | `{"element":-2147483648,"list":[]}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `empty_element_1` | `{"element":-100,"list":[]}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `empty_element_2` | `{"element":-1,"list":[]}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `empty_element_3` | `{"element":0,"list":[]}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `empty_element_4` | `{"element":1,"list":[]}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `empty_element_5` | `{"element":5,"list":[]}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `empty_element_6` | `{"element":2147483647,"list":[]}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `singleton_node` | `{"element":7,"list":[10],"current_index":0}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `head_one_successor` | `{"element":7,"list":[10,20],"current_index":0}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `tail_one_predecessor` | `{"element":7,"list":[30,10],"current_index":1}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `interior_neighbors` | `{"element":7,"list":[30,10,20],"current_index":1}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `interior_two_successors` | `{"element":7,"list":[30,10,20,40],"current_index":1}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |

## 2. add

`dll_add-1a8c3d0fd870fd75` · `no_explicit_cn_contract`

- CN [cn_original:Dbl_Linked_List__add_orig.broken](../../programs/dll_add/variants/cn_original_Dbl_Linked_List__add_orig.broken/cn/add_orig.broken.c)，[规约声明](../../programs/dll_add/variants/cn_original_Dbl_Linked_List__add_orig.broken/cn/add_orig.broken.c)，出自 [CN 示例 add_orig.broken.c](../../../arxiv/fulminate-cn/src/examples/Dbl_Linked_List/add_orig.broken.c)
- QCP [qcp_existing:ca69c364e8e3c06211ef](../../programs/dll_add/variants/qcp_existing_ca69c364e8e3c06211ef/qcp/dll_add_orig.qcp.c)，出自 [QCP 翻译 dll_add_orig.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/dll_add_orig/dll_add_orig.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `empty_element_0` | `{"element":-2147483648,"list":[]}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `empty_element_1` | `{"element":-100,"list":[]}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `empty_element_2` | `{"element":-1,"list":[]}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `empty_element_3` | `{"element":0,"list":[]}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `empty_element_4` | `{"element":1,"list":[]}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `empty_element_5` | `{"element":5,"list":[]}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `empty_element_6` | `{"element":2147483647,"list":[]}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `singleton_node` | `{"element":7,"list":[10],"current_index":0}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `head_one_successor` | `{"element":7,"list":[10,20],"current_index":0}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `tail_one_predecessor` | `{"element":7,"list":[30,10],"current_index":1}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `interior_neighbors` | `{"element":7,"list":[30,10,20],"current_index":1}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
| `interior_two_successors` | `{"element":7,"list":[30,10,20,40],"current_index":1}` | PASS | [PASS](../../results/dll_add/fulminate/results.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) | [PASS](../../results/dll_add/tespec/contract-revision.json) |
