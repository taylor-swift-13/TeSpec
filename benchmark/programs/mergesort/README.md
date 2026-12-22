# mergesort

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [本轮 Auto 回执](../../results/mergesort/auto.json) · [历史结果和成本](../../results/mergesort/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 5 个函数配对、17 行输入，去重后有 17 个 QCP 输入。主程序验证结果为 CN [原模块被拒](../../results/mergesort/cn/results.json)，QCP [独立运行被拒](../../results/mergesort/qcp/results.json)。

Auto 按输入与策略去重，共 34 次，符合预期 34 次，其中 inline 17 次、modular 17 次。执行器报告执行结束 34 次。Fulminate 按配对行统计，符合预期 17/17。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。Fulminate 沿用归档，TeSpec 两列来自同一批 Auto 重跑。点击状态查看回执，原因和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. IntList_nil · 主变体

`mergesort-0e3194893bcd30ed` · `source_reviewed`

- CN [cn_original:mergesort](../../programs/mergesort/variants/cn_original_mergesort/cn/mergesort.c)，[规约声明](../../programs/mergesort/variants/cn_original_mergesort/cn/mergesort.c)，出自 [CN 示例 mergesort.c](../../../arxiv/fulminate-cn/src/examples/mergesort.c)
- QCP [qcp_existing:480d4273c94f321477a8](../../programs/mergesort/variants/qcp_existing_480d4273c94f321477a8/qcp/mergesort.qcp.c)，出自 [QCP 翻译 mergesort.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/merge-sort/mergesort.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `IntList_nil_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |

## 2. IntList_cons · 主变体

`mergesort-97e73d0a3add6923` · `source_reviewed`

- CN [cn_original:mergesort](../../programs/mergesort/variants/cn_original_mergesort/cn/mergesort.c)，[规约声明](../../programs/mergesort/variants/cn_original_mergesort/cn/mergesort.c)，出自 [CN 示例 mergesort.c](../../../arxiv/fulminate-cn/src/examples/mergesort.c)
- QCP [qcp_existing:480d4273c94f321477a8](../../programs/mergesort/variants/qcp_existing_480d4273c94f321477a8/qcp/mergesort.qcp.c)，出自 [QCP 翻译 mergesort.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/merge-sort/mergesort.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `IntList_cons_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |
| `IntList_cons_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |
| `IntList_cons_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |
| `IntList_cons_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |

## 3. IntList_split · 主变体

`mergesort-093f905559c014f8` · `source_reviewed`

- CN [cn_original:mergesort](../../programs/mergesort/variants/cn_original_mergesort/cn/mergesort.c)，[规约声明](../../programs/mergesort/variants/cn_original_mergesort/cn/mergesort.c)，出自 [CN 示例 mergesort.c](../../../arxiv/fulminate-cn/src/examples/mergesort.c)
- QCP [qcp_existing:480d4273c94f321477a8](../../programs/mergesort/variants/qcp_existing_480d4273c94f321477a8/qcp/mergesort.qcp.c)，出自 [QCP 翻译 mergesort.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/merge-sort/mergesort.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `IntList_split_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |
| `IntList_split_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |
| `IntList_split_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |
| `IntList_split_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |

## 4. IntList_merge · 主变体

`mergesort-526477d2c4beb270` · `source_reviewed`

- CN [cn_original:mergesort](../../programs/mergesort/variants/cn_original_mergesort/cn/mergesort.c)，[规约声明](../../programs/mergesort/variants/cn_original_mergesort/cn/mergesort.c)，出自 [CN 示例 mergesort.c](../../../arxiv/fulminate-cn/src/examples/mergesort.c)
- QCP [qcp_existing:480d4273c94f321477a8](../../programs/mergesort/variants/qcp_existing_480d4273c94f321477a8/qcp/mergesort.qcp.c)，出自 [QCP 翻译 mergesort.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/merge-sort/mergesort.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `IntList_merge_0` | `{"list":[],"second_list":[1]}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |
| `IntList_merge_1` | `{"list":[1],"second_list":[2,-1]}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |
| `IntList_merge_2` | `{"list":[2,-1],"second_list":[2147483647,0,-2147483648]}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |
| `IntList_merge_3` | `{"list":[2147483647,0,-2147483648],"second_list":[]}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |

## 5. IntList_mergesort · 主变体

`mergesort-8c2038d8b8ed57e7` · `source_reviewed`

- CN [cn_original:mergesort](../../programs/mergesort/variants/cn_original_mergesort/cn/mergesort.c)，[规约声明](../../programs/mergesort/variants/cn_original_mergesort/cn/mergesort.c)，出自 [CN 示例 mergesort.c](../../../arxiv/fulminate-cn/src/examples/mergesort.c)
- QCP [qcp_existing:480d4273c94f321477a8](../../programs/mergesort/variants/qcp_existing_480d4273c94f321477a8/qcp/mergesort.qcp.c)，出自 [QCP 翻译 mergesort.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/merge-sort/mergesort.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `IntList_mergesort_0` | `{"list":[],"second_list":null}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |
| `IntList_mergesort_1` | `{"list":[1],"second_list":null}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |
| `IntList_mergesort_2` | `{"list":[2,-1],"second_list":null}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |
| `IntList_mergesort_3` | `{"list":[2147483647,0,-2147483648],"second_list":null}` | PASS | [PASS](../../results/mergesort/fulminate/results.json) | [PASS](../../results/mergesort/auto.json) | [PASS](../../results/mergesort/auto.json) |
