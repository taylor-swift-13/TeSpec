# succ_using_incr

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/succ_using_incr/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 4 个函数配对、19 行输入，去重后有 19 个 QCP 输入。主程序验证结果为 CN [原模块被拒](../../results/succ_using_incr/cn/results.json)，QCP [内核通过（含库假设）](../../results/succ_using_incr/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. succ_using_incr · 主变体

`succ_using_incr-ff6e6e357eab16e4` · `source_reviewed`

- CN [cn_original:slf16_basic_succ_using_incr](../../programs/succ_using_incr/variants/cn_original_slf16_basic_succ_using_incr/cn/slf16_basic_succ_using_incr.c)，[规约声明](../../programs/succ_using_incr/variants/cn_original_slf16_basic_succ_using_incr/cn/slf16_basic_succ_using_incr.c)，出自 [CN 示例 slf16_basic_succ_using_incr.c](../../../arxiv/fulminate-cn/src/examples/slf16_basic_succ_using_incr.c)
- QCP [qcp_existing:1166e89889f03269c675](../../programs/succ_using_incr/variants/qcp_existing_1166e89889f03269c675/qcp/slf16_basic_succ_using_incr.qcp.c)，出自 [QCP 翻译 slf16_basic_succ_using_incr.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/slf16_basic_succ_using_incr.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `bounded_0` | `0` | PASS | [PASS](../../results/succ_using_incr/fulminate/results.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) |
| `bounded_1` | `1` | PASS | [PASS](../../results/succ_using_incr/fulminate/results.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) |
| `bounded_2` | `5` | PASS | [PASS](../../results/succ_using_incr/fulminate/results.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) |
| `bounded_3` | `2147483647` | PASS | [PASS](../../results/succ_using_incr/fulminate/results.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) |
| `bounded_4` | `4294967294` | PASS | [PASS](../../results/succ_using_incr/fulminate/results.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) |
| `bounded_5` | `4294967295` | PASS | [PASS](../../results/succ_using_incr/fulminate/results.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) |

## 2. succ_using_incr

`succ_using_incr-a75bdb5c46f33277` · `source_reviewed`

- CN [cn_original:slf16_basic_succ_using_incr](../../programs/succ_using_incr/variants/cn_original_slf16_basic_succ_using_incr/cn/slf16_basic_succ_using_incr.c)，[规约声明](../../programs/succ_using_incr/variants/cn_original_slf16_basic_succ_using_incr/cn/slf16_basic_succ_using_incr.c)，出自 [CN 示例 slf16_basic_succ_using_incr.c](../../../arxiv/fulminate-cn/src/examples/slf16_basic_succ_using_incr.c)
- QCP [qcp_existing:255c1bb549691b2216a6](../../programs/succ_using_incr/variants/qcp_existing_255c1bb549691b2216a6/qcp/succ-alloc-free.c)，出自 [QCP 翻译 succ-alloc-free.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/succ-alloc-free.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `implicit_range_0` | `0` | PASS | [PASS](../../results/succ_using_incr/fulminate/results.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) |
| `implicit_range_1` | `1` | PASS | [PASS](../../results/succ_using_incr/fulminate/results.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) |
| `implicit_range_2` | `5` | PASS | [PASS](../../results/succ_using_incr/fulminate/results.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) |
| `implicit_range_3` | `2147483647` | PASS | [PASS](../../results/succ_using_incr/fulminate/results.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) |
| `implicit_range_4` | `4294967294` | PASS | [PASS](../../results/succ_using_incr/fulminate/results.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) |
| `implicit_range_5` | `4294967295` | PASS | [PASS](../../results/succ_using_incr/fulminate/results.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) |

## 3. succ_using_incr_attempt

`succ_using_incr-62707c7bb23cad19` · `source_reviewed`

- CN [cn_original:slf14_basic_succ_using_incr_attempt.broken](../../programs/succ_using_incr/variants/cn_original_slf14_basic_succ_using_incr_attempt.broken/cn/slf14_basic_succ_using_incr_attempt.broken.c)，[规约声明](../../programs/succ_using_incr/variants/cn_original_slf14_basic_succ_using_incr_attempt.broken/cn/slf14_basic_succ_using_incr_attempt.broken.c)，出自 [CN 示例 slf14_basic_succ_using_incr_attempt.broken.c](../../../arxiv/fulminate-cn/src/examples/slf14_basic_succ_using_incr_attempt.broken.c)
- QCP [qcp_existing:b19235c1c172af223d85](../../programs/succ_using_incr/variants/qcp_existing_b19235c1c172af223d85/qcp/succ_attempt_leak.qcp.c)，出自 [QCP 翻译 succ_attempt_leak.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/succ_attempt_leak/succ_attempt_leak.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `leak_0` | `0` | FAIL | [FAIL](../../results/succ_using_incr/fulminate/results.json) | [FAIL](../../results/succ_using_incr/tespec/current-executions.json) | [FAIL](../../results/succ_using_incr/tespec/current-executions.json) |
| `leak_1` | `1` | FAIL | [FAIL](../../results/succ_using_incr/fulminate/results.json) | [FAIL](../../results/succ_using_incr/tespec/current-executions.json) | [FAIL](../../results/succ_using_incr/tespec/current-executions.json) |
| `leak_2` | `5` | FAIL | [FAIL](../../results/succ_using_incr/fulminate/results.json) | [FAIL](../../results/succ_using_incr/tespec/current-executions.json) | [FAIL](../../results/succ_using_incr/tespec/current-executions.json) |
| `leak_3` | `2147483647` | FAIL | [FAIL](../../results/succ_using_incr/fulminate/results.json) | [FAIL](../../results/succ_using_incr/tespec/current-executions.json) | [FAIL](../../results/succ_using_incr/tespec/current-executions.json) |
| `leak_4` | `4294967294` | FAIL | [FAIL](../../results/succ_using_incr/fulminate/results.json) | [FAIL](../../results/succ_using_incr/tespec/current-executions.json) | [FAIL](../../results/succ_using_incr/tespec/current-executions.json) |
| `leak_5` | `4294967295` | FAIL | [FAIL](../../results/succ_using_incr/fulminate/results.json) | [FAIL](../../results/succ_using_incr/tespec/current-executions.json) | [FAIL](../../results/succ_using_incr/tespec/current-executions.json) |

## 4. main

`succ_using_incr-5bb8ca1ab666fa60` · `no_explicit_cn_contract`

- CN [cn_original:slf15_basic_succ_using_incr_attempt_](../../programs/succ_using_incr/variants/cn_original_slf15_basic_succ_using_incr_attempt_/cn/slf15_basic_succ_using_incr_attempt_.c)，[规约声明](../../programs/succ_using_incr/variants/cn_original_slf15_basic_succ_using_incr_attempt_/cn/slf15_basic_succ_using_incr_attempt_.c)，出自 [CN 示例 slf15_basic_succ_using_incr_attempt_.c](../../../arxiv/fulminate-cn/src/examples/slf15_basic_succ_using_incr_attempt_.c)
- QCP [qcp_existing:ca03651391d237613ddc](../../programs/succ_using_incr/variants/qcp_existing_ca03651391d237613ddc/qcp/slf15_basic_succ_using_incr_attempt_.qcp.c)，出自 [QCP 翻译 slf15_basic_succ_using_incr_attempt_.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf15_basic_succ_using_incr_attempt_.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `empty_driver_only_entry` | `null` | PASS | [PASS](../../results/succ_using_incr/fulminate/results.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) | [PASS](../../results/succ_using_incr/tespec/current-executions.json) |
