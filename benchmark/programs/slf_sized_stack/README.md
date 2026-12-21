# slf_sized_stack

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/slf_sized_stack/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 14 个函数配对、47 行输入，去重后有 47 个 QCP 输入。主程序验证结果为 CN [原模块被拒](../../results/slf_sized_stack/cn/results.json)，QCP [内核通过（含库假设）](../../results/slf_sized_stack/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. IntList_cons · 主变体

`slf_sized_stack-440a71a43d55acb1` · `source_reviewed`

- CN [cn_original:slf_sized_stack](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，[规约声明](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，出自 [CN 示例 slf_sized_stack.c](../../../arxiv/fulminate-cn/src/examples/slf_sized_stack.c)
- QCP [qcp_existing:a69204aa541c5d8fb3cd](../../programs/slf_sized_stack/variants/qcp_existing_a69204aa541c5d8fb3cd/qcp/slf_sized_stack.qcp.c)，出自 [QCP 翻译 slf_sized_stack.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/slf_sized_stack.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `IntList_cons_translation0_0` | `{"list":[],"inserted":7}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `IntList_cons_translation0_1` | `{"list":[1],"inserted":-2147483648}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `IntList_cons_translation0_2` | `{"list":[2,1],"inserted":2147483647}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `IntList_cons_translation0_3` | `{"list":[-1,0,3],"inserted":-1}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |

## 2. create · 主变体

`slf_sized_stack-b07dcdac484bd065` · `bounded_32bit_layout`

- CN [cn_original:slf_sized_stack](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，[规约声明](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，出自 [CN 示例 slf_sized_stack.c](../../../arxiv/fulminate-cn/src/examples/slf_sized_stack.c)
- QCP [qcp_existing:a69204aa541c5d8fb3cd](../../programs/slf_sized_stack/variants/qcp_existing_a69204aa541c5d8fb3cd/qcp/slf_sized_stack.qcp.c)，出自 [QCP 翻译 slf_sized_stack.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/slf_sized_stack.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `create_translation0_0` | `{"list":[],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |

## 3. sizeOf · 主变体

`slf_sized_stack-5d098feddb1ef3c8` · `source_reviewed`

- CN [cn_original:slf_sized_stack](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，[规约声明](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，出自 [CN 示例 slf_sized_stack.c](../../../arxiv/fulminate-cn/src/examples/slf_sized_stack.c)
- QCP [qcp_existing:a69204aa541c5d8fb3cd](../../programs/slf_sized_stack/variants/qcp_existing_a69204aa541c5d8fb3cd/qcp/slf_sized_stack.qcp.c)，出自 [QCP 翻译 slf_sized_stack.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/slf_sized_stack.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `sizeOf_translation0_0` | `{"list":[],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `sizeOf_translation0_1` | `{"list":[1],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `sizeOf_translation0_2` | `{"list":[2,1],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `sizeOf_translation0_3` | `{"list":[-1,0,3],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |

## 4. push · 主变体

`slf_sized_stack-629542d20b0692a8` · `source_reviewed`

- CN [cn_original:slf_sized_stack](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，[规约声明](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，出自 [CN 示例 slf_sized_stack.c](../../../arxiv/fulminate-cn/src/examples/slf_sized_stack.c)
- QCP [qcp_existing:a69204aa541c5d8fb3cd](../../programs/slf_sized_stack/variants/qcp_existing_a69204aa541c5d8fb3cd/qcp/slf_sized_stack.qcp.c)，出自 [QCP 翻译 slf_sized_stack.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/slf_sized_stack.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `push_translation0_0` | `{"list":[],"inserted":7}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `push_translation0_1` | `{"list":[1],"inserted":-2147483648}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `push_translation0_2` | `{"list":[2,1],"inserted":2147483647}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `push_translation0_3` | `{"list":[-1,0,3],"inserted":-1}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |

## 5. top · 主变体

`slf_sized_stack-288db13bb1e9282f` · `source_reviewed`

- CN [cn_original:slf_sized_stack](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，[规约声明](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，出自 [CN 示例 slf_sized_stack.c](../../../arxiv/fulminate-cn/src/examples/slf_sized_stack.c)
- QCP [qcp_existing:a69204aa541c5d8fb3cd](../../programs/slf_sized_stack/variants/qcp_existing_a69204aa541c5d8fb3cd/qcp/slf_sized_stack.qcp.c)，出自 [QCP 翻译 slf_sized_stack.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/slf_sized_stack.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `top_translation0_0` | `{"list":[0],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `top_translation0_1` | `{"list":[-2147483648],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `top_translation0_2` | `{"list":[2,1],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `top_translation0_3` | `{"list":[-1,0,3],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |

## 6. pop · 主变体

`slf_sized_stack-7581cd777acb3048` · `source_reviewed`

- CN [cn_original:slf_sized_stack](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，[规约声明](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，出自 [CN 示例 slf_sized_stack.c](../../../arxiv/fulminate-cn/src/examples/slf_sized_stack.c)
- QCP [qcp_existing:a69204aa541c5d8fb3cd](../../programs/slf_sized_stack/variants/qcp_existing_a69204aa541c5d8fb3cd/qcp/slf_sized_stack.qcp.c)，出自 [QCP 翻译 slf_sized_stack.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/slf_sized_stack.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pop_translation0_0` | `{"list":[0],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `pop_translation0_1` | `{"list":[-2147483648],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `pop_translation0_2` | `{"list":[2,1],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `pop_translation0_3` | `{"list":[-1,0,3],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |

## 7. IntList_nil · 主变体

`slf_sized_stack-ca511e86b0736b60` · `source_reviewed`

- CN [cn_original:slf_sized_stack](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，[规约声明](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，出自 [CN 示例 slf_sized_stack.c](../../../arxiv/fulminate-cn/src/examples/slf_sized_stack.c)
- QCP [qcp_existing:a69204aa541c5d8fb3cd](../../programs/slf_sized_stack/variants/qcp_existing_a69204aa541c5d8fb3cd/qcp/slf_sized_stack.qcp.c)，出自 [QCP 翻译 slf_sized_stack.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/slf_sized_stack.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `IntList_nil_translation0_0` | `{"list":[],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |

## 8. IntList_length · 主变体

`slf_sized_stack-1405d9b14097640e` · `source_reviewed`

- CN [cn_original:slf_sized_stack](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，[规约声明](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，出自 [CN 示例 slf_sized_stack.c](../../../arxiv/fulminate-cn/src/examples/slf_sized_stack.c)
- QCP [qcp_existing:a69204aa541c5d8fb3cd](../../programs/slf_sized_stack/variants/qcp_existing_a69204aa541c5d8fb3cd/qcp/slf_sized_stack.qcp.c)，出自 [QCP 翻译 slf_sized_stack.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/slf_sized_stack.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `IntList_length_translation0_0` | `{"list":[],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `IntList_length_translation0_1` | `{"list":[1],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `IntList_length_translation0_2` | `{"list":[2,1],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `IntList_length_translation0_3` | `{"list":[-1,0,3],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |

## 9. IntList_cons

`slf_sized_stack-2448caaee9ef377b` · `source_reviewed`

- CN [cn_original:slf_sized_stack](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，[规约声明](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，出自 [CN 示例 slf_sized_stack.c](../../../arxiv/fulminate-cn/src/examples/slf_sized_stack.c)
- QCP [qcp_existing:8840a459f7b52799efb6](../../programs/slf_sized_stack/variants/qcp_existing_8840a459f7b52799efb6/qcp/stack.c)，出自 [QCP 翻译 stack.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/cases/stack.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `IntList_cons_translation1_0` | `{"list":[],"inserted":7}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `IntList_cons_translation1_1` | `{"list":[1],"inserted":-2147483648}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `IntList_cons_translation1_2` | `{"list":[2,1],"inserted":2147483647}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `IntList_cons_translation1_3` | `{"list":[-1,0,3],"inserted":-1}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |

## 10. create

`slf_sized_stack-bd7134e83ad21652` · `bounded_32bit_layout`

- CN [cn_original:slf_sized_stack](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，[规约声明](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，出自 [CN 示例 slf_sized_stack.c](../../../arxiv/fulminate-cn/src/examples/slf_sized_stack.c)
- QCP [qcp_existing:8840a459f7b52799efb6](../../programs/slf_sized_stack/variants/qcp_existing_8840a459f7b52799efb6/qcp/stack.c)，出自 [QCP 翻译 stack.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/cases/stack.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `create_translation1_0` | `{"list":[],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |

## 11. sizeOf

`slf_sized_stack-80424119e7972131` · `source_reviewed`

- CN [cn_original:slf_sized_stack](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，[规约声明](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，出自 [CN 示例 slf_sized_stack.c](../../../arxiv/fulminate-cn/src/examples/slf_sized_stack.c)
- QCP [qcp_existing:8840a459f7b52799efb6](../../programs/slf_sized_stack/variants/qcp_existing_8840a459f7b52799efb6/qcp/stack.c)，出自 [QCP 翻译 stack.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/cases/stack.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `sizeOf_translation1_0` | `{"list":[],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `sizeOf_translation1_1` | `{"list":[1],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `sizeOf_translation1_2` | `{"list":[2,1],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `sizeOf_translation1_3` | `{"list":[-1,0,3],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |

## 12. push

`slf_sized_stack-f839adc5ca79a4c4` · `source_reviewed`

- CN [cn_original:slf_sized_stack](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，[规约声明](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，出自 [CN 示例 slf_sized_stack.c](../../../arxiv/fulminate-cn/src/examples/slf_sized_stack.c)
- QCP [qcp_existing:8840a459f7b52799efb6](../../programs/slf_sized_stack/variants/qcp_existing_8840a459f7b52799efb6/qcp/stack.c)，出自 [QCP 翻译 stack.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/cases/stack.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `push_translation1_0` | `{"list":[],"inserted":7}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `push_translation1_1` | `{"list":[1],"inserted":-2147483648}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `push_translation1_2` | `{"list":[2,1],"inserted":2147483647}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `push_translation1_3` | `{"list":[-1,0,3],"inserted":-1}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |

## 13. top

`slf_sized_stack-180ae4f5af95f28f` · `source_reviewed`

- CN [cn_original:slf_sized_stack](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，[规约声明](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，出自 [CN 示例 slf_sized_stack.c](../../../arxiv/fulminate-cn/src/examples/slf_sized_stack.c)
- QCP [qcp_existing:8840a459f7b52799efb6](../../programs/slf_sized_stack/variants/qcp_existing_8840a459f7b52799efb6/qcp/stack.c)，出自 [QCP 翻译 stack.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/cases/stack.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `top_translation1_0` | `{"list":[0],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `top_translation1_1` | `{"list":[-2147483648],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `top_translation1_2` | `{"list":[2,1],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `top_translation1_3` | `{"list":[-1,0,3],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |

## 14. pop

`slf_sized_stack-a8a84df532fac95b` · `source_reviewed`

- CN [cn_original:slf_sized_stack](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，[规约声明](../../programs/slf_sized_stack/variants/cn_original_slf_sized_stack/cn/slf_sized_stack.c)，出自 [CN 示例 slf_sized_stack.c](../../../arxiv/fulminate-cn/src/examples/slf_sized_stack.c)
- QCP [qcp_existing:8840a459f7b52799efb6](../../programs/slf_sized_stack/variants/qcp_existing_8840a459f7b52799efb6/qcp/stack.c)，出自 [QCP 翻译 stack.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/cases/stack.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pop_translation1_0` | `{"list":[0],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `pop_translation1_1` | `{"list":[-2147483648],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `pop_translation1_2` | `{"list":[2,1],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
| `pop_translation1_3` | `{"list":[-1,0,3],"inserted":null}` | PASS | [PASS](../../results/slf_sized_stack/fulminate/results.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) | [PASS](../../results/slf_sized_stack/tespec/current-executions.json) |
