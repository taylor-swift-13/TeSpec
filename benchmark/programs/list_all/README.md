# list_all

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/list_all/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 25 个函数配对、94 行输入，去重后有 94 个 QCP 输入。主程序验证结果为 CN [原模块被拒](../../results/list_all/cn/results.json)，QCP [独立运行被拒](../../results/list_all/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. IntList_nil

`list_all-b28cbdb84b489c7b` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:ab15e46be3488118dfcd](../../programs/list_all/variants/qcp_existing_ab15e46be3488118dfcd/qcp/list-all.c)，出自 [QCP 翻译 list-all.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/list-all.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `ab15e46b_IntList_nil_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |

## 2. IntList_cons

`list_all-9d55de2a633d5ad6` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:ab15e46be3488118dfcd](../../programs/list_all/variants/qcp_existing_ab15e46be3488118dfcd/qcp/list-all.c)，出自 [QCP 翻译 list-all.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/list-all.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `ab15e46b_IntList_cons_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_cons_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_cons_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_cons_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 3. IntList_copy

`list_all-f597b847c82de567` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:ab15e46be3488118dfcd](../../programs/list_all/variants/qcp_existing_ab15e46be3488118dfcd/qcp/list-all.c)，出自 [QCP 翻译 list-all.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/list-all.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `ab15e46b_IntList_copy_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_copy_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_copy_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_copy_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 4. IntList_free_list

`list_all-12b551f9fcab3506` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:ab15e46be3488118dfcd](../../programs/list_all/variants/qcp_existing_ab15e46be3488118dfcd/qcp/list-all.c)，出自 [QCP 翻译 list-all.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/list-all.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `ab15e46b_IntList_free_list_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_free_list_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_free_list_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_free_list_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 5. IntList_length

`list_all-d37162434557c3d6` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:ab15e46be3488118dfcd](../../programs/list_all/variants/qcp_existing_ab15e46be3488118dfcd/qcp/list-all.c)，出自 [QCP 翻译 list-all.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/list-all.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `ab15e46b_IntList_length_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_length_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_length_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_length_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 6. IntList_rev_aux

`list_all-ce16eb96b6dcc959` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:ab15e46be3488118dfcd](../../programs/list_all/variants/qcp_existing_ab15e46be3488118dfcd/qcp/list-all.c)，出自 [QCP 翻译 list-all.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/list-all.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `ab15e46b_IntList_rev_aux_0` | `{"list":[],"second_list":[1]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_rev_aux_1` | `{"list":[1],"second_list":[2,-1]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_rev_aux_2` | `{"list":[2,-1],"second_list":[2147483647,0,-2147483648]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_rev_aux_3` | `{"list":[2147483647,0,-2147483648],"second_list":[]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 7. IntList_rev

`list_all-4658d6adb296e712` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:ab15e46be3488118dfcd](../../programs/list_all/variants/qcp_existing_ab15e46be3488118dfcd/qcp/list-all.c)，出自 [QCP 翻译 list-all.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/list-all.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `ab15e46b_IntList_rev_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_rev_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_rev_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_rev_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 8. IntList_append

`list_all-9bc309b610af8258` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:ab15e46be3488118dfcd](../../programs/list_all/variants/qcp_existing_ab15e46be3488118dfcd/qcp/list-all.c)，出自 [QCP 翻译 list-all.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/list-all.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `ab15e46b_IntList_append_0` | `{"list":[],"second_list":[1]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_append_1` | `{"list":[1],"second_list":[2,-1]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_append_2` | `{"list":[2,-1],"second_list":[2147483647,0,-2147483648]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_append_3` | `{"list":[2147483647,0,-2147483648],"second_list":[]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 9. IntList_append2

`list_all-bd41f61ab2ce8117` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:ab15e46be3488118dfcd](../../programs/list_all/variants/qcp_existing_ab15e46be3488118dfcd/qcp/list-all.c)，出自 [QCP 翻译 list-all.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/list-all.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `ab15e46b_IntList_append2_0` | `{"list":[],"second_list":[1]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_append2_1` | `{"list":[1],"second_list":[2,-1]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_append2_2` | `{"list":[2,-1],"second_list":[2147483647,0,-2147483648]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `ab15e46b_IntList_append2_3` | `{"list":[2147483647,0,-2147483648],"second_list":[]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 10. IntList_nil · 主变体

`list_all-176b7750d0be4404` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:11aff98e8bef27844c51](../../programs/list_all/variants/qcp_existing_11aff98e8bef27844c51/qcp/list_all.qcp.c)，出自 [QCP 翻译 list_all.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/list_all.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `11aff98e_IntList_nil_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |

## 11. IntList_cons · 主变体

`list_all-0fadf7b653a326cf` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:11aff98e8bef27844c51](../../programs/list_all/variants/qcp_existing_11aff98e8bef27844c51/qcp/list_all.qcp.c)，出自 [QCP 翻译 list_all.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/list_all.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `11aff98e_IntList_cons_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_cons_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_cons_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_cons_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 12. IntList_copy · 主变体

`list_all-5a93a42490c79a95` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:11aff98e8bef27844c51](../../programs/list_all/variants/qcp_existing_11aff98e8bef27844c51/qcp/list_all.qcp.c)，出自 [QCP 翻译 list_all.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/list_all.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `11aff98e_IntList_copy_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_copy_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_copy_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_copy_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 13. IntList_free_list · 主变体

`list_all-584164ab61ce0f26` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:11aff98e8bef27844c51](../../programs/list_all/variants/qcp_existing_11aff98e8bef27844c51/qcp/list_all.qcp.c)，出自 [QCP 翻译 list_all.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/list_all.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `11aff98e_IntList_free_list_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_free_list_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_free_list_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_free_list_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 14. IntList_length · 主变体

`list_all-188def3ec2812810` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:11aff98e8bef27844c51](../../programs/list_all/variants/qcp_existing_11aff98e8bef27844c51/qcp/list_all.qcp.c)，出自 [QCP 翻译 list_all.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/list_all.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `11aff98e_IntList_length_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_length_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_length_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_length_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 15. IntList_rev_aux · 主变体

`list_all-e30e5508704fb77e` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:11aff98e8bef27844c51](../../programs/list_all/variants/qcp_existing_11aff98e8bef27844c51/qcp/list_all.qcp.c)，出自 [QCP 翻译 list_all.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/list_all.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `11aff98e_IntList_rev_aux_0` | `{"list":[],"second_list":[1]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_rev_aux_1` | `{"list":[1],"second_list":[2,-1]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_rev_aux_2` | `{"list":[2,-1],"second_list":[2147483647,0,-2147483648]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_rev_aux_3` | `{"list":[2147483647,0,-2147483648],"second_list":[]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 16. IntList_rev · 主变体

`list_all-180c43a44bcad4d3` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:11aff98e8bef27844c51](../../programs/list_all/variants/qcp_existing_11aff98e8bef27844c51/qcp/list_all.qcp.c)，出自 [QCP 翻译 list_all.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/list_all.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `11aff98e_IntList_rev_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_rev_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_rev_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_rev_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 17. IntList_append · 主变体

`list_all-fb6ed31d520266ef` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:11aff98e8bef27844c51](../../programs/list_all/variants/qcp_existing_11aff98e8bef27844c51/qcp/list_all.qcp.c)，出自 [QCP 翻译 list_all.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/list_all.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `11aff98e_IntList_append_0` | `{"list":[],"second_list":[1]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_append_1` | `{"list":[1],"second_list":[2,-1]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_append_2` | `{"list":[2,-1],"second_list":[2147483647,0,-2147483648]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_append_3` | `{"list":[2147483647,0,-2147483648],"second_list":[]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 18. IntList_append2 · 主变体

`list_all-49178785aeb34718` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:11aff98e8bef27844c51](../../programs/list_all/variants/qcp_existing_11aff98e8bef27844c51/qcp/list_all.qcp.c)，出自 [QCP 翻译 list_all.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/list_all.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `11aff98e_IntList_append2_0` | `{"list":[],"second_list":[1]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_append2_1` | `{"list":[1],"second_list":[2,-1]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_append2_2` | `{"list":[2,-1],"second_list":[2147483647,0,-2147483648]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_append2_3` | `{"list":[2147483647,0,-2147483648],"second_list":[]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 19. IntList_rev_loop · 主变体

`list_all-33e15bdb8b610a9e` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:11aff98e8bef27844c51](../../programs/list_all/variants/qcp_existing_11aff98e8bef27844c51/qcp/list_all.qcp.c)，出自 [QCP 翻译 list_all.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/list_all.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `11aff98e_IntList_rev_loop_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_rev_loop_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_rev_loop_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_rev_loop_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 20. IntList_split · 主变体

`list_all-1e1213fe2d596d6c` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:11aff98e8bef27844c51](../../programs/list_all/variants/qcp_existing_11aff98e8bef27844c51/qcp/list_all.qcp.c)，出自 [QCP 翻译 list_all.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/list_all.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `11aff98e_IntList_split_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_split_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_split_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_split_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 21. IntList_merge · 主变体

`list_all-f4daae01fab76b22` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:11aff98e8bef27844c51](../../programs/list_all/variants/qcp_existing_11aff98e8bef27844c51/qcp/list_all.qcp.c)，出自 [QCP 翻译 list_all.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/list_all.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `11aff98e_IntList_merge_0` | `{"list":[],"second_list":[1]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_merge_1` | `{"list":[1],"second_list":[2,-1]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_merge_2` | `{"list":[2,-1],"second_list":[2147483647,0,-2147483648]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_merge_3` | `{"list":[2147483647,0,-2147483648],"second_list":[]}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 22. IntList_mergesort · 主变体

`list_all-a00d45f46ef31037` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:11aff98e8bef27844c51](../../programs/list_all/variants/qcp_existing_11aff98e8bef27844c51/qcp/list_all.qcp.c)，出自 [QCP 翻译 list_all.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/list_all.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `11aff98e_IntList_mergesort_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_mergesort_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_mergesort_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_mergesort_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 23. refUnsignedInt · 主变体

`list_all-1bfa58e340f55854` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:11aff98e8bef27844c51](../../programs/list_all/variants/qcp_existing_11aff98e8bef27844c51/qcp/list_all.qcp.c)，出自 [QCP 翻译 list_all.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/list_all.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `11aff98e_refUnsignedInt_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_refUnsignedInt_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_refUnsignedInt_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_refUnsignedInt_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |

## 24. IntList_length_acc_aux · 主变体

`list_all-ba582ee1fd023e64` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:11aff98e8bef27844c51](../../programs/list_all/variants/qcp_existing_11aff98e8bef27844c51/qcp/list_all.qcp.c)，出自 [QCP 翻译 list_all.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/list_all.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `11aff98e_IntList_length_acc_aux_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_length_acc_aux_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_length_acc_aux_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_length_acc_aux_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |

## 25. IntList_length_acc · 主变体

`list_all-1a6d15744139db57` · `source_reviewed`

- CN [cn_original:list_all](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，[规约声明](../../programs/list_all/variants/cn_original_list_all/cn/list_all.c)，出自 [CN 示例 list_all.c](../../../arxiv/fulminate-cn/src/examples/list_all.c)
- QCP [qcp_existing:11aff98e8bef27844c51](../../programs/list_all/variants/qcp_existing_11aff98e8bef27844c51/qcp/list_all.qcp.c)，出自 [QCP 翻译 list_all.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/list_all.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `11aff98e_IntList_length_acc_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [PASS](../../results/list_all/tespec/current-executions.json) | [PASS](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_length_acc_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_length_acc_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
| `11aff98e_IntList_length_acc_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/list_all/fulminate/results.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) | [UNKNOWN](../../results/list_all/tespec/current-executions.json) |
