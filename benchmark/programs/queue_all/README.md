# queue_all

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/queue_all/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 10 个函数配对、34 行输入，去重后有 34 个 QCP 输入。主程序验证结果为 CN [原模块被拒](../../results/queue_all/cn/results.json)，QCP [待证明](../../results/queue_all/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. push_induction

`queue_all-347fd0dad1bf2362` · `source_reviewed`

- CN [cn_original:queue_all](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，[规约声明](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，出自 [CN 示例 queue_all.c](../../../arxiv/fulminate-cn/src/examples/queue_all.c)
- QCP [qcp_existing:24820f920e1acd20ba09](../../programs/queue_all/variants/qcp_existing_24820f920e1acd20ba09/qcp/queue_push_induction.qcp.c)，出自 [QCP 翻译 queue_push_induction.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/queue-guarded/queue_push_induction.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `24820f92_push_induction_0` | `{"sequence":[],"payload":7}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `24820f92_push_induction_1` | `{"sequence":[1],"payload":-2147483648}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| [`24820f92_push_induction_2`](../../programs/queue_all/variants/qcp_existing_24820f920e1acd20ba09/tests/finite-heap/queue_push_induction.qcp.c) | `{"sequence":[2,-1],"payload":2147483647}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| [`24820f92_push_induction_3`](../../programs/queue_all/variants/qcp_existing_24820f920e1acd20ba09/tests/finite-heap/queue_push_induction.qcp.c) | `{"sequence":[2147483647,0,-2147483648],"payload":-1}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |

## 2. IntQueue_push_induction

`queue_all-8e7b8105e64d6107` · `source_reviewed`

- CN [cn_original:queue_all](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，[规约声明](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，出自 [CN 示例 queue_all.c](../../../arxiv/fulminate-cn/src/examples/queue_all.c)
- QCP [qcp_existing:24820f920e1acd20ba09](../../programs/queue_all/variants/qcp_existing_24820f920e1acd20ba09/qcp/queue_push_induction.qcp.c)，出自 [QCP 翻译 queue_push_induction.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/queue-guarded/queue_push_induction.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `24820f92_IntQueue_push_induction_0` | `{"sequence":[],"payload":7}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `24820f92_IntQueue_push_induction_1` | `{"sequence":[1],"payload":-2147483648}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `24820f92_IntQueue_push_induction_2` | `{"sequence":[2,-1],"payload":2147483647}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `24820f92_IntQueue_push_induction_3` | `{"sequence":[2147483647,0,-2147483648],"payload":-1}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |

## 3. IntQueue_empty

`queue_all-4380edb5ccb934d1` · `source_reviewed`

- CN [cn_original:queue_all](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，[规约声明](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，出自 [CN 示例 queue_all.c](../../../arxiv/fulminate-cn/src/examples/queue_all.c)
- QCP [qcp_existing:e603e457092725dde0ee](../../programs/queue_all/variants/qcp_existing_e603e457092725dde0ee/qcp/queue.c)，出自 [QCP 翻译 queue.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/cases/queue.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `e603e457_IntQueue_empty_0` | `{"sequence":[],"payload":7}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |

## 4. IntQueue_pop

`queue_all-961ebb8a40c676f8` · `source_reviewed`

- CN [cn_original:queue_all](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，[规约声明](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，出自 [CN 示例 queue_all.c](../../../arxiv/fulminate-cn/src/examples/queue_all.c)
- QCP [qcp_existing:e603e457092725dde0ee](../../programs/queue_all/variants/qcp_existing_e603e457092725dde0ee/qcp/queue.c)，出自 [QCP 翻译 queue.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/cases/queue.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `e603e457_IntQueue_pop_0` | `{"sequence":[1],"payload":1}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `e603e457_IntQueue_pop_1` | `{"sequence":[2,-1],"payload":2}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `e603e457_IntQueue_pop_2` | `{"sequence":[2147483647,0,-2147483648],"payload":2147483647}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `e603e457_IntQueue_pop_3` | `{"sequence":[-2147483648],"payload":-2147483648}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |

## 5. IntQueue_push

`queue_all-d082b8f6dc1e0391` · `source_reviewed`

- CN [cn_original:queue_all](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，[规约声明](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，出自 [CN 示例 queue_all.c](../../../arxiv/fulminate-cn/src/examples/queue_all.c)
- QCP [qcp_existing:e603e457092725dde0ee](../../programs/queue_all/variants/qcp_existing_e603e457092725dde0ee/qcp/queue.c)，出自 [QCP 翻译 queue.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/cases/queue.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `e603e457_IntQueue_push_0` | `{"sequence":[],"payload":7}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `e603e457_IntQueue_push_1` | `{"sequence":[1],"payload":-2147483648}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `e603e457_IntQueue_push_2` | `{"sequence":[2,-1],"payload":2147483647}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `e603e457_IntQueue_push_3` | `{"sequence":[2147483647,0,-2147483648],"payload":-1}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |

## 6. push_induction · 主变体

`queue_all-f7e1390ee73bef1a` · `source_reviewed`

- CN [cn_original:queue_all](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，[规约声明](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，出自 [CN 示例 queue_all.c](../../../arxiv/fulminate-cn/src/examples/queue_all.c)
- QCP [qcp_existing:774d9e08f9926ca23e73](../../programs/queue_all/variants/qcp_existing_774d9e08f9926ca23e73/qcp/queue_corrected.qcp.c)，出自 [QCP 翻译 queue_corrected.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/queue-corrected/queue_corrected.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `774d9e08_push_induction_0` | `{"sequence":[],"payload":7}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `774d9e08_push_induction_1` | `{"sequence":[1],"payload":-2147483648}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| [`774d9e08_push_induction_2`](../../programs/queue_all/variants/qcp_existing_774d9e08f9926ca23e73/tests/finite-heap/queue_corrected.qcp.c) | `{"sequence":[2,-1],"payload":2147483647}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| [`774d9e08_push_induction_3`](../../programs/queue_all/variants/qcp_existing_774d9e08f9926ca23e73/tests/finite-heap/queue_corrected.qcp.c) | `{"sequence":[2147483647,0,-2147483648],"payload":-1}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |

## 7. IntQueue_empty · 主变体

`queue_all-ae3b53429c94089c` · `source_reviewed`

- CN [cn_original:queue_all](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，[规约声明](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，出自 [CN 示例 queue_all.c](../../../arxiv/fulminate-cn/src/examples/queue_all.c)
- QCP [qcp_existing:774d9e08f9926ca23e73](../../programs/queue_all/variants/qcp_existing_774d9e08f9926ca23e73/qcp/queue_corrected.qcp.c)，出自 [QCP 翻译 queue_corrected.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/queue-corrected/queue_corrected.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `774d9e08_IntQueue_empty_0` | `{"sequence":[],"payload":7}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |

## 8. IntQueue_pop · 主变体

`queue_all-aa87f92fc6063289` · `source_reviewed`

- CN [cn_original:queue_all](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，[规约声明](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，出自 [CN 示例 queue_all.c](../../../arxiv/fulminate-cn/src/examples/queue_all.c)
- QCP [qcp_existing:774d9e08f9926ca23e73](../../programs/queue_all/variants/qcp_existing_774d9e08f9926ca23e73/qcp/queue_corrected.qcp.c)，出自 [QCP 翻译 queue_corrected.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/queue-corrected/queue_corrected.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `774d9e08_IntQueue_pop_0` | `{"sequence":[1],"payload":1}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `774d9e08_IntQueue_pop_1` | `{"sequence":[2,-1],"payload":2}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `774d9e08_IntQueue_pop_2` | `{"sequence":[2147483647,0,-2147483648],"payload":2147483647}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `774d9e08_IntQueue_pop_3` | `{"sequence":[-2147483648],"payload":-2147483648}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |

## 9. IntQueue_push_induction · 主变体

`queue_all-ece96fc2e6d9ec28` · `source_reviewed`

- CN [cn_original:queue_all](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，[规约声明](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，出自 [CN 示例 queue_all.c](../../../arxiv/fulminate-cn/src/examples/queue_all.c)
- QCP [qcp_existing:774d9e08f9926ca23e73](../../programs/queue_all/variants/qcp_existing_774d9e08f9926ca23e73/qcp/queue_corrected.qcp.c)，出自 [QCP 翻译 queue_corrected.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/queue-corrected/queue_corrected.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `774d9e08_IntQueue_push_induction_0` | `{"sequence":[],"payload":7}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `774d9e08_IntQueue_push_induction_1` | `{"sequence":[1],"payload":-2147483648}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `774d9e08_IntQueue_push_induction_2` | `{"sequence":[2,-1],"payload":2147483647}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `774d9e08_IntQueue_push_induction_3` | `{"sequence":[2147483647,0,-2147483648],"payload":-1}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |

## 10. push_induction

`queue_all-e4feff71eb324724` · `source_reviewed`

- CN [cn_original:queue_all](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，[规约声明](../../programs/queue_all/variants/cn_original_queue_all/cn/queue_all.c)，出自 [CN 示例 queue_all.c](../../../arxiv/fulminate-cn/src/examples/queue_all.c)
- QCP [qcp_existing:1be32f3d3f9a7e3fda7d](../../programs/queue_all/variants/qcp_existing_1be32f3d3f9a7e3fda7d/qcp/push_induction.qcp.c)，出自 [QCP 翻译 push_induction.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/queue-guarded/push_induction.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `1be32f3d_push_induction_0` | `{"sequence":[],"payload":7}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| `1be32f3d_push_induction_1` | `{"sequence":[1],"payload":-2147483648}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| [`1be32f3d_push_induction_2`](../../programs/queue_all/variants/qcp_existing_1be32f3d3f9a7e3fda7d/tests/finite-heap/push_induction.qcp.c) | `{"sequence":[2,-1],"payload":2147483647}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
| [`1be32f3d_push_induction_3`](../../programs/queue_all/variants/qcp_existing_1be32f3d3f9a7e3fda7d/tests/finite-heap/push_induction.qcp.c) | `{"sequence":[2147483647,0,-2147483648],"payload":-1}` | PASS | [PASS](../../results/queue_all/fulminate/results.json) | [PASS](../../results/queue_all/tespec/current-executions.json) | [PASS](../../results/queue_all/tespec/current-executions.json) |
