# incr_two

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/incr_two/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 6 个函数配对、40 行输入，去重后有 40 个 QCP 输入。主程序验证结果为 CN [通过](../../results/incr_two/cn/results.json)，QCP [内核通过](../../results/incr_two/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. incr_two · 主变体

`incr_two-f79270e4cd012444` · `source_reviewed`

- CN [cn_original:slf4_basic_incr_two](../../programs/incr_two/variants/cn_original_slf4_basic_incr_two/cn/slf4_basic_incr_two.c)，[规约声明](../../programs/incr_two/variants/cn_original_slf4_basic_incr_two/cn/slf4_basic_incr_two.c)，出自 [CN 示例 slf4_basic_incr_two.c](../../../arxiv/fulminate-cn/src/examples/slf4_basic_incr_two.c)
- QCP [qcp_existing:e07decbe6f29957f038b](../../programs/incr_two/variants/qcp_existing_e07decbe6f29957f038b/qcp/slf4_basic_incr_two.qcp.c)，出自 [QCP 翻译 slf4_basic_incr_two.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf4_basic_incr_two.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `{"v":0,"w":0,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_1` | `{"v":0,"w":1,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_2` | `{"v":1,"w":0,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_3` | `{"v":5,"w":11,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_4` | `{"v":4294967295,"w":1,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_5` | `{"v":1,"w":4294967295,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_6` | `{"v":4294967295,"w":4294967295,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_7` | `{"v":4294967294,"w":4294967293,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |

## 2. aliased_call

`incr_two-32a7f5575ee62c1a` · `source_reviewed`

- CN [cn_original:slf5_basic_aliased_call.broken](../../programs/incr_two/variants/cn_original_slf5_basic_aliased_call.broken/cn/slf5_basic_aliased_call.broken.c)，[规约声明](../../programs/incr_two/variants/cn_original_slf5_basic_aliased_call.broken/cn/slf5_basic_aliased_call.broken.c)，出自 [CN 示例 slf5_basic_aliased_call.broken.c](../../../arxiv/fulminate-cn/src/examples/slf5_basic_aliased_call.broken.c)
- QCP [qcp_existing:45ae21373cffd7a2d466](../../programs/incr_two/variants/qcp_existing_45ae21373cffd7a2d466/qcp/aliased_call_bad.qcp.c)，出自 [QCP 翻译 aliased_call_bad.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/aliased_call_bad/aliased_call_bad.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `{"v":0,"w":null,"entry_regions":1}` | FAIL | [FAIL](../../results/incr_two/fulminate/results.json) | [UNKNOWN](../../results/incr_two/tespec/current-executions.json) | [UNKNOWN](../../results/incr_two/tespec/current-executions.json) |
| `input_1` | `{"v":4294967295,"w":null,"entry_regions":1}` | FAIL | [FAIL](../../results/incr_two/fulminate/results.json) | [UNKNOWN](../../results/incr_two/tespec/current-executions.json) | [UNKNOWN](../../results/incr_two/tespec/current-executions.json) |

## 3. aliased_call

`incr_two-25dc624a0008f17f` · `source_reviewed`

- CN [cn_original:slf6_basic_incr_two_aliased_call](../../programs/incr_two/variants/cn_original_slf6_basic_incr_two_aliased_call/cn/slf6_basic_incr_two_aliased_call.c)，[规约声明](../../programs/incr_two/variants/cn_original_slf6_basic_incr_two_aliased_call/cn/slf6_basic_incr_two_aliased_call.c)，出自 [CN 示例 slf6_basic_incr_two_aliased_call.c](../../../arxiv/fulminate-cn/src/examples/slf6_basic_incr_two_aliased_call.c)
- QCP [qcp_existing:d64cb5edec1f9b7e1de2](../../programs/incr_two/variants/qcp_existing_d64cb5edec1f9b7e1de2/qcp/slf6_basic_incr_two_aliased_call.qcp.c)，出自 [QCP 翻译 slf6_basic_incr_two_aliased_call.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf6_basic_incr_two_aliased_call.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `{"v":0,"w":null,"entry_regions":1}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_1` | `{"v":1,"w":null,"entry_regions":1}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_2` | `{"v":5,"w":null,"entry_regions":1}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_3` | `{"v":4294967293,"w":null,"entry_regions":1}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_4` | `{"v":4294967294,"w":null,"entry_regions":1}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_5` | `{"v":4294967295,"w":null,"entry_regions":1}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |

## 4. call_both_better

`incr_two-e945d071772f307c` · `source_reviewed`

- CN [cn_original:slf_incr2](../../programs/incr_two/variants/cn_original_slf_incr2/cn/slf_incr2.c)，[规约声明](../../programs/incr_two/variants/cn_original_slf_incr2/cn/slf_incr2.c)，出自 [CN 示例 slf_incr2.c](../../../arxiv/fulminate-cn/src/examples/slf_incr2.c)
- QCP [qcp_existing:fcd8afaa5e2c0368f78a](../../programs/incr_two/variants/qcp_existing_fcd8afaa5e2c0368f78a/qcp/slf_incr2.qcp.c)，出自 [QCP 翻译 slf_incr2.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf_incr2.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `{"v":0,"w":0,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_1` | `{"v":0,"w":1,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_2` | `{"v":1,"w":0,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_3` | `{"v":5,"w":11,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_4` | `{"v":4294967295,"w":1,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_5` | `{"v":1,"w":4294967295,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_6` | `{"v":4294967295,"w":4294967295,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_7` | `{"v":4294967294,"w":4294967293,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |

## 5. call_both

`incr_two-20034ab0d599d083` · `source_reviewed`

- CN [cn_original:slf_incr2_alias](../../programs/incr_two/variants/cn_original_slf_incr2_alias/cn/slf_incr2_alias.c)，[规约声明](../../programs/incr_two/variants/cn_original_slf_incr2_alias/cn/slf_incr2_alias.c)，出自 [CN 示例 slf_incr2_alias.c](../../../arxiv/fulminate-cn/src/examples/slf_incr2_alias.c)
- QCP [qcp_existing:77232c5d34b4ef92bf50](../../programs/incr_two/variants/qcp_existing_77232c5d34b4ef92bf50/qcp/slf_incr2_alias.qcp.c)，出自 [QCP 翻译 slf_incr2_alias.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf_incr2_alias.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `{"v":0,"w":0,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_1` | `{"v":0,"w":1,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_2` | `{"v":1,"w":0,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_3` | `{"v":5,"w":11,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_4` | `{"v":4294967295,"w":1,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_5` | `{"v":1,"w":4294967295,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_6` | `{"v":4294967295,"w":4294967295,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_7` | `{"v":4294967294,"w":4294967293,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |

## 6. incr2a

`incr_two-0b918cdec93c5001` · `source_reviewed`

- CN [cn_original:slf_incr2_noalias](../../programs/incr_two/variants/cn_original_slf_incr2_noalias/cn/slf_incr2_noalias.c)，[规约声明](../../programs/incr_two/variants/cn_original_slf_incr2_noalias/cn/slf_incr2_noalias.c)，出自 [CN 示例 slf_incr2_noalias.c](../../../arxiv/fulminate-cn/src/examples/slf_incr2_noalias.c)
- QCP [qcp_existing:1fc8ee0a9f9eec44dae6](../../programs/incr_two/variants/qcp_existing_1fc8ee0a9f9eec44dae6/qcp/slf_incr2_noalias.qcp.c)，出自 [QCP 翻译 slf_incr2_noalias.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf_incr2_noalias.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `{"v":0,"w":0,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_1` | `{"v":0,"w":1,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_2` | `{"v":1,"w":0,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_3` | `{"v":5,"w":11,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_4` | `{"v":4294967295,"w":1,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_5` | `{"v":1,"w":4294967295,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_6` | `{"v":4294967295,"w":4294967295,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
| `input_7` | `{"v":4294967294,"w":4294967293,"entry_regions":2}` | PASS | [PASS](../../results/incr_two/fulminate/results.json) | [PASS](../../results/incr_two/tespec/current-executions.json) | [PASS](../../results/incr_two/tespec/current-executions.json) |
