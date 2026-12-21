# array_load

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/array_load/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 17 个函数配对、67 行输入，去重后有 67 个 QCP 输入。主程序验证结果为 CN [通过](../../results/array_load/cn/results.json)，QCP [内核通过（含库假设）](../../results/array_load/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. array_load_read → read

`array_load-2492230f07e1ed94` · `source_reviewed`

- CN [cn_original:array_load.broken](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，出自 [CN 示例 array_load.broken.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load.broken.c)
- QCP [qcp_existing:243125c058514116446b](../../programs/array_load/variants/qcp_existing_243125c058514116446b/qcp/array_load_weak.qcp.c)，出自 [QCP 翻译 array_load_weak.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/array_load_weak/array_load_weak.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `read_translation3_0` | `{"array":[0],"index":0}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation3_1` | `{"array":[-2147483648],"index":0}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation3_2` | `{"array":[2147483647,-1],"index":1}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation3_3` | `{"array":[0,1,2],"index":0}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation3_4` | `{"array":[0,1,2],"index":2}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation3_5` | `{"array":[-7,0,7,12],"index":1}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |

## 2. array_load_read → read

`array_load-f0041a2b94282e1b` · `source_reviewed`

- CN [cn_original:array_load](../../programs/array_load/variants/cn_original_array_load/cn/array_load.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load/cn/array_load.c)，出自 [CN 示例 array_load.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load.c)
- QCP [qcp_existing:310a3d1747f12d640181](../../programs/array_load/variants/qcp_existing_310a3d1747f12d640181/qcp/array_load.qcp.c)，出自 [QCP 翻译 array_load.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/array_load.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `read_translation4_0` | `{"array":[0],"index":0}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation4_1` | `{"array":[-2147483648],"index":0}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation4_2` | `{"array":[2147483647,-1],"index":1}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation4_3` | `{"array":[0,1,2],"index":0}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation4_4` | `{"array":[0,1,2],"index":2}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation4_5` | `{"array":[-7,0,7,12],"index":1}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |

## 3. array_load_read → read

`array_load-d2c567dd740496d9` · `source_reviewed`

- CN [cn_original:array_load2](../../programs/array_load/variants/cn_original_array_load2/cn/array_load2.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load2/cn/array_load2.c)，出自 [CN 示例 array_load2.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load2.c)
- QCP [qcp_existing:3f5666557099c82f3a7f](../../programs/array_load/variants/qcp_existing_3f5666557099c82f3a7f/qcp/array_client_region.qcp.c)，出自 [QCP 翻译 array_client_region.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/array_client_region/array_client_region.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `read_translation5_0` | `{"array":[0],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation5_1` | `{"array":[-2147483648],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation5_2` | `{"array":[2147483647,-1],"index":1}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation5_3` | `{"array":[0,1,2],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation5_4` | `{"array":[0,1,2],"index":2}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation5_5` | `{"array":[-7,0,7,12],"index":1}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |

## 4. main → verify_main

`array_load-89ba462eee41c932` · `client_assertions_only`

- CN [cn_original:array_load.broken](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，出自 [CN 示例 array_load.broken.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load.broken.c)
- QCP [qcp_existing:3f5666557099c82f3a7f](../../programs/array_load/variants/qcp_existing_3f5666557099c82f3a7f/qcp/array_client_region.qcp.c)，出自 [QCP 翻译 array_client_region.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/array_client_region/array_client_region.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_client_translation5_only_entry` | `{"array":[0,1,2]}` | PASS / PASS / FAIL | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [UNKNOWN](../../results/array_load/tespec/current-executions.json) |

## 5. array_load_read → read

`array_load-d5345ea10e81be5d` · `source_reviewed`

- CN [cn_original:array_load2](../../programs/array_load/variants/cn_original_array_load2/cn/array_load2.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load2/cn/array_load2.c)，出自 [CN 示例 array_load2.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load2.c)
- QCP [qcp_existing:4db2e7679674e4fa189b](../../programs/array_load/variants/qcp_existing_4db2e7679674e4fa189b/qcp/array_main_cast.qcp.c)，出自 [QCP 翻译 array_main_cast.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/array_main_cast/array_main_cast.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `read_translation6_0` | `{"array":[0],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation6_1` | `{"array":[-2147483648],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation6_2` | `{"array":[2147483647,-1],"index":1}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation6_3` | `{"array":[0,1,2],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation6_4` | `{"array":[0,1,2],"index":2}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation6_5` | `{"array":[-7,0,7,12],"index":1}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |

## 6. main

`array_load-c612c07feb0edbbb` · `client_assertions_only`

- CN [cn_original:array_load.broken](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，出自 [CN 示例 array_load.broken.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load.broken.c)
- QCP [qcp_existing:4db2e7679674e4fa189b](../../programs/array_load/variants/qcp_existing_4db2e7679674e4fa189b/qcp/array_main_cast.qcp.c)，出自 [QCP 翻译 array_main_cast.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/array_main_cast/array_main_cast.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_client_translation6_only_entry` | `{"array":[0,1,2]}` | PASS / PASS / FAIL | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [UNKNOWN](../../results/array_load/tespec/current-executions.json) |

## 7. array_load_read → read

`array_load-db7c08940e3d14b7` · `source_reviewed`

- CN [cn_original:array_load2](../../programs/array_load/variants/cn_original_array_load2/cn/array_load2.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load2/cn/array_load2.c)，出自 [CN 示例 array_load2.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load2.c)
- QCP [qcp_existing:601105f7c1b14876ab6b](../../programs/array_load/variants/qcp_existing_601105f7c1b14876ab6b/qcp/array_load_strong_client.qcp.c)，出自 [QCP 翻译 array_load_strong_client.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/array_load_strong_client/array_load_strong_client.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `read_translation7_0` | `{"array":[0],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation7_1` | `{"array":[-2147483648],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation7_2` | `{"array":[2147483647,-1],"index":1}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation7_3` | `{"array":[0,1,2],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation7_4` | `{"array":[0,1,2],"index":2}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation7_5` | `{"array":[-7,0,7,12],"index":1}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |

## 8. main

`array_load-e2d7eef181a5ecf3` · `client_assertions_only`

- CN [cn_original:array_load.broken](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，出自 [CN 示例 array_load.broken.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load.broken.c)
- QCP [qcp_existing:601105f7c1b14876ab6b](../../programs/array_load/variants/qcp_existing_601105f7c1b14876ab6b/qcp/array_load_strong_client.qcp.c)，出自 [QCP 翻译 array_load_strong_client.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/array_load_strong_client/array_load_strong_client.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_client_translation7_only_entry` | `{"array":[0,1,2]}` | PASS / PASS / FAIL | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [UNKNOWN](../../results/array_load/tespec/current-executions.json) |

## 9. array_load_read → read

`array_load-833041a93d427bcb` · `source_reviewed`

- CN [cn_original:array_load2](../../programs/array_load/variants/cn_original_array_load2/cn/array_load2.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load2/cn/array_load2.c)，出自 [CN 示例 array_load2.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load2.c)
- QCP [qcp_existing:b564655252fc58675883](../../programs/array_load/variants/qcp_existing_b564655252fc58675883/qcp/array_client_live.qcp.c)，出自 [QCP 翻译 array_client_live.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/array_client_live/array_client_live.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `read_translation8_0` | `{"array":[0],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation8_1` | `{"array":[-2147483648],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation8_2` | `{"array":[2147483647,-1],"index":1}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation8_3` | `{"array":[0,1,2],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation8_4` | `{"array":[0,1,2],"index":2}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation8_5` | `{"array":[-7,0,7,12],"index":1}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |

## 10. main → verify_main

`array_load-bed52bf1857597b5` · `client_assertions_only`

- CN [cn_original:array_load.broken](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，出自 [CN 示例 array_load.broken.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load.broken.c)
- QCP [qcp_existing:b564655252fc58675883](../../programs/array_load/variants/qcp_existing_b564655252fc58675883/qcp/array_client_live.qcp.c)，出自 [QCP 翻译 array_client_live.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/array_client_live/array_client_live.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_client_translation8_only_entry` | `{"array":[0,1,2]}` | PASS / PASS / FAIL | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [UNKNOWN](../../results/array_load/tespec/current-executions.json) |

## 11. array_load_read → read

`array_load-c9442f3a433d227d` · `source_reviewed`

- CN [cn_original:array_load2](../../programs/array_load/variants/cn_original_array_load2/cn/array_load2.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load2/cn/array_load2.c)，出自 [CN 示例 array_load2.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load2.c)
- QCP [qcp_existing:b81e3635ab64c5e76ceb](../../programs/array_load/variants/qcp_existing_b81e3635ab64c5e76ceb/qcp/array_client_bound.qcp.c)，出自 [QCP 翻译 array_client_bound.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/array_client_bound/array_client_bound.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `read_translation9_0` | `{"array":[0],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation9_1` | `{"array":[-2147483648],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation9_2` | `{"array":[2147483647,-1],"index":1}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation9_3` | `{"array":[0,1,2],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation9_4` | `{"array":[0,1,2],"index":2}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation9_5` | `{"array":[-7,0,7,12],"index":1}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |

## 12. main → verify_main

`array_load-aa48cdaaf8534bde` · `client_assertions_only`

- CN [cn_original:array_load.broken](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，出自 [CN 示例 array_load.broken.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load.broken.c)
- QCP [qcp_existing:b81e3635ab64c5e76ceb](../../programs/array_load/variants/qcp_existing_b81e3635ab64c5e76ceb/qcp/array_client_bound.qcp.c)，出自 [QCP 翻译 array_client_bound.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/array_client_bound/array_client_bound.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_client_translation9_only_entry` | `{"array":[0,1,2]}` | PASS / PASS / FAIL | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [UNKNOWN](../../results/array_load/tespec/current-executions.json) |

## 13. array_load_read → read · 主变体

`array_load-d5ccdb1155949fcc` · `source_reviewed`

- CN [cn_original:array_load2](../../programs/array_load/variants/cn_original_array_load2/cn/array_load2.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load2/cn/array_load2.c)，出自 [CN 示例 array_load2.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load2.c)
- QCP [qcp_existing:d417c38324f31dcc0cc8](../../programs/array_load/variants/qcp_existing_d417c38324f31dcc0cc8/qcp/array_load2.qcp.c)，出自 [QCP 翻译 array_load2.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/array_load2.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `read_translation10_0` | `{"array":[0],"index":0}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation10_1` | `{"array":[-2147483648],"index":0}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation10_2` | `{"array":[2147483647,-1],"index":1}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation10_3` | `{"array":[0,1,2],"index":0}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation10_4` | `{"array":[0,1,2],"index":2}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation10_5` | `{"array":[-7,0,7,12],"index":1}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |

## 14. array_load_read → read

`array_load-ee40d58c13534b91` · `source_reviewed`

- CN [cn_original:array_load2](../../programs/array_load/variants/cn_original_array_load2/cn/array_load2.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load2/cn/array_load2.c)，出自 [CN 示例 array_load2.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load2.c)
- QCP [qcp_existing:ede5a0b94d9e12e5f6e1](../../programs/array_load/variants/qcp_existing_ede5a0b94d9e12e5f6e1/qcp/array_main_verified.qcp.c)，出自 [QCP 翻译 array_main_verified.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/array_main_verified/array_main_verified.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `read_translation11_0` | `{"array":[0],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation11_1` | `{"array":[-2147483648],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation11_2` | `{"array":[2147483647,-1],"index":1}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation11_3` | `{"array":[0,1,2],"index":0}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation11_4` | `{"array":[0,1,2],"index":2}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation11_5` | `{"array":[-7,0,7,12],"index":1}` | PASS | [PASS](../../results/array_load/20261018-evaluation-v3/results.json)（复用） | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |

## 15. main

`array_load-307c2075f1117faf` · `client_assertions_only`

- CN [cn_original:array_load.broken](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，出自 [CN 示例 array_load.broken.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load.broken.c)
- QCP [qcp_existing:ede5a0b94d9e12e5f6e1](../../programs/array_load/variants/qcp_existing_ede5a0b94d9e12e5f6e1/qcp/array_main_verified.qcp.c)，出自 [QCP 翻译 array_main_verified.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/array_main_verified/array_main_verified.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_client_translation11_only_entry` | `{"array":[0,1,2]}` | PASS / PASS / FAIL | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [UNKNOWN](../../results/array_load/tespec/current-executions.json) |

## 16. array_load_read → read

`array_load-187aebb0f6b41d5c` · `source_reviewed`

- CN [cn_original:array_load.broken](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，出自 [CN 示例 array_load.broken.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load.broken.c)
- QCP [qcp_existing:f78ba1fe72ebdd4fb877](../../programs/array_load/variants/qcp_existing_f78ba1fe72ebdd4fb877/qcp/array_load_weak_client.qcp.c)，出自 [QCP 翻译 array_load_weak_client.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/array_load_weak_client/array_load_weak_client.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `read_translation12_0` | `{"array":[0],"index":0}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation12_1` | `{"array":[-2147483648],"index":0}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation12_2` | `{"array":[2147483647,-1],"index":1}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation12_3` | `{"array":[0,1,2],"index":0}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation12_4` | `{"array":[0,1,2],"index":2}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |
| `read_translation12_5` | `{"array":[-7,0,7,12],"index":1}` | PASS | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [PASS](../../results/array_load/tespec/current-executions.json) |

## 17. main

`array_load-1b155b6f3bc262bf` · `client_assertions_only`

- CN [cn_original:array_load.broken](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，[规约声明](../../programs/array_load/variants/cn_original_array_load.broken/cn/array_load.broken.c)，出自 [CN 示例 array_load.broken.c（有修改）](../../../arxiv/fulminate-cn/src/examples/array_load.broken.c)
- QCP [qcp_existing:f78ba1fe72ebdd4fb877](../../programs/array_load/variants/qcp_existing_f78ba1fe72ebdd4fb877/qcp/array_load_weak_client.qcp.c)，出自 [QCP 翻译 array_load_weak_client.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/array_load_weak_client/array_load_weak_client.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_client_translation12_only_entry` | `{"array":[0,1,2]}` | PASS / PASS / FAIL | [PASS](../../results/array_load/fulminate/results.json) | [PASS](../../results/array_load/tespec/current-executions.json) | [UNKNOWN](../../results/array_load/tespec/current-executions.json) |
