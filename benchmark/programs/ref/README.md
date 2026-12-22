# ref

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [本轮 Auto 回执](../../results/ref/auto.json) · [历史结果和成本](../../results/ref/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 4 个函数配对、24 行输入，去重后有 24 个 QCP 输入。主程序验证结果为 CN [通过](../../results/ref/cn/results.json)，QCP [内核通过](../../results/ref/qcp/results.json)。

Auto 按输入与策略去重，共 48 次，符合预期 48 次，其中 inline 24 次、modular 24 次。执行器报告执行结束 48 次。Fulminate 按配对行统计，符合预期 24/24。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。Fulminate 沿用归档，TeSpec 两列来自同一批 Auto 重跑。点击状态查看回执，原因和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. refUnsignedInt · 主变体

`ref-5a588c9a8db48cdc` · `source_reviewed`

- CN [cn_original:slf10_basic_ref](../../programs/ref/variants/cn_original_slf10_basic_ref/cn/slf10_basic_ref.c)，[规约声明](../../programs/ref/variants/cn_original_slf10_basic_ref/cn/slf10_basic_ref.c)，出自 [CN 示例 slf10_basic_ref.c](../../../arxiv/fulminate-cn/src/examples/slf10_basic_ref.c)
- QCP [qcp_existing:2e8079edd34b6dab1be7](../../programs/ref/variants/qcp_existing_2e8079edd34b6dab1be7/qcp/slf10_basic_ref.qcp.c)，出自 [QCP 翻译 slf10_basic_ref.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/slf10_basic_ref.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `bounded_0` | `{"v":0,"old_frame":null}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `bounded_1` | `{"v":1,"old_frame":null}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `bounded_2` | `{"v":5,"old_frame":null}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `bounded_3` | `{"v":2147483648,"old_frame":null}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `bounded_4` | `{"v":4294967294,"old_frame":null}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `bounded_5` | `{"v":4294967295,"old_frame":null}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |

## 2. refUnsignedInt

`ref-78e4bca5b6f471c9` · `source_reviewed`

- CN [cn_original:slf10_basic_ref](../../programs/ref/variants/cn_original_slf10_basic_ref/cn/slf10_basic_ref.c)，[规约声明](../../programs/ref/variants/cn_original_slf10_basic_ref/cn/slf10_basic_ref.c)，出自 [CN 示例 slf10_basic_ref.c](../../../arxiv/fulminate-cn/src/examples/slf10_basic_ref.c)
- QCP [qcp_existing:63edc0b0106482ddc211](../../programs/ref/variants/qcp_existing_63edc0b0106482ddc211/qcp/ref.c)，出自 [QCP 翻译 ref.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/ref.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `implicit_range_0` | `{"v":0,"old_frame":null}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `implicit_range_1` | `{"v":1,"old_frame":null}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `implicit_range_2` | `{"v":5,"old_frame":null}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `implicit_range_3` | `{"v":2147483648,"old_frame":null}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `implicit_range_4` | `{"v":4294967294,"old_frame":null}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `implicit_range_5` | `{"v":4294967295,"old_frame":null}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |

## 3. triple_ref_with_frame

`ref-108f9131472a58f0` · `source_reviewed`

- CN [cn_original:slf13_basic_ref_with_frame](../../programs/ref/variants/cn_original_slf13_basic_ref_with_frame/cn/slf13_basic_ref_with_frame.c)，[规约声明](../../programs/ref/variants/cn_original_slf13_basic_ref_with_frame/cn/slf13_basic_ref_with_frame.c)，出自 [CN 示例 slf13_basic_ref_with_frame.c](../../../arxiv/fulminate-cn/src/examples/slf13_basic_ref_with_frame.c)
- QCP [qcp_existing:48fb7ab186214f8f100c](../../programs/ref/variants/qcp_existing_48fb7ab186214f8f100c/qcp/slf13_basic_ref_with_frame.qcp.c)，出自 [QCP 翻译 slf13_basic_ref_with_frame.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/slf13_basic_ref_with_frame.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `bounded_0` | `{"v":0,"old_frame":4294967295}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `bounded_1` | `{"v":1,"old_frame":0}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `bounded_2` | `{"v":5,"old_frame":11}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `bounded_3` | `{"v":2147483648,"old_frame":2147483647}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `bounded_4` | `{"v":4294967294,"old_frame":1}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `bounded_5` | `{"v":4294967295,"old_frame":7}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |

## 4. triple_ref_with_frame

`ref-934d4c636355406d` · `source_reviewed`

- CN [cn_original:slf13_basic_ref_with_frame](../../programs/ref/variants/cn_original_slf13_basic_ref_with_frame/cn/slf13_basic_ref_with_frame.c)，[规约声明](../../programs/ref/variants/cn_original_slf13_basic_ref_with_frame/cn/slf13_basic_ref_with_frame.c)，出自 [CN 示例 slf13_basic_ref_with_frame.c](../../../arxiv/fulminate-cn/src/examples/slf13_basic_ref_with_frame.c)
- QCP [qcp_existing:62e605dd054e85eec227](../../programs/ref/variants/qcp_existing_62e605dd054e85eec227/qcp/ref-frame.c)，出自 [QCP 翻译 ref-frame.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/ref-frame.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `implicit_range_0` | `{"v":0,"old_frame":4294967295}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `implicit_range_1` | `{"v":1,"old_frame":0}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `implicit_range_2` | `{"v":5,"old_frame":11}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `implicit_range_3` | `{"v":2147483648,"old_frame":2147483647}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `implicit_range_4` | `{"v":4294967294,"old_frame":1}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
| `implicit_range_5` | `{"v":4294967295,"old_frame":7}` | PASS | [PASS](../../results/ref/fulminate/results.json) | [PASS](../../results/ref/auto.json) | [PASS](../../results/ref/auto.json) |
