# example_let

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/example_let/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 16 个函数配对、136 行输入，去重后有 136 个 QCP 输入。主程序验证结果为 CN [通过](../../results/example_let/cn/results.json)，QCP [内核通过](../../results/example_let/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. example_let · 主变体

`example_let-23d44b3eb88d531b` · `source_reviewed`

- CN [cn_original:slf1_basic_example_let](../../programs/example_let/variants/cn_original_slf1_basic_example_let/cn/slf1_basic_example_let.c)，[规约声明](../../programs/example_let/variants/cn_original_slf1_basic_example_let/cn/slf1_basic_example_let.c)，出自 [CN 示例 slf1_basic_example_let.c](../../../arxiv/fulminate-cn/src/examples/slf1_basic_example_let.c)
- QCP [qcp_existing:d2784f47c81e4d7e6f68](../../programs/example_let/variants/qcp_existing_d2784f47c81e4d7e6f68/qcp/slf1_basic_example_let.qcp.c)，出自 [QCP 翻译 slf1_basic_example_let.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf1_basic_example_let.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `0` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_1` | `1` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_2` | `2` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_3` | `5` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_4` | `2147483647` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_5` | `2147483648` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_6` | `4294967294` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_7` | `4294967295` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |

## 2. doubled

`example_let-f44605dd6f0ffea4` · `source_reviewed`

- CN [cn_original:slf1_basic_example_let.signed](../../programs/example_let/variants/cn_original_slf1_basic_example_let.signed/cn/slf1_basic_example_let.signed.c)，[规约声明](../../programs/example_let/variants/cn_original_slf1_basic_example_let.signed/cn/slf1_basic_example_let.signed.c)，出自 [CN 示例 slf1_basic_example_let.signed.c](../../../arxiv/fulminate-cn/src/examples/slf1_basic_example_let.signed.c)
- QCP [qcp_existing:183b2523cd3608a976ab](../../programs/example_let/variants/qcp_existing_183b2523cd3608a976ab/qcp/slf1_basic_example_let.signed.qcp.c)，出自 [QCP 翻译 slf1_basic_example_let.signed.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf1_basic_example_let.signed.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `-1073741824` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_1` | `-715827883` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_2` | `-715827882` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_3` | `-1` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_4` | `0` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_5` | `1` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_6` | `715827882` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_7` | `715827883` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_8` | `1073741823` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |

## 3. doubled

`example_let-5603a57f5f5a0e76` · `source_reviewed`

- CN [constructed:case_171a8af978c24602](../../programs/example_let/variants/constructed_case_171a8af978c24602/cn/cn.c)，[规约声明](../../programs/example_let/variants/constructed_case_171a8af978c24602/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let.signed/impl_1/cn.c)
- QCP [constructed:case_171a8af978c24602](../../programs/example_let/variants/constructed_case_171a8af978c24602/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let.signed/impl_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `-1073741824` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_1` | `-715827883` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_2` | `-715827882` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_3` | `-1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_4` | `0` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_5` | `1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_6` | `715827882` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_7` | `715827883` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_8` | `1073741823` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |

## 4. doubled

`example_let-d33c55f2732c9b19` · `source_reviewed`

- CN [constructed:case_1ac99c62143d5b92](../../programs/example_let/variants/constructed_case_1ac99c62143d5b92/cn/cn.c)，[规约声明](../../programs/example_let/variants/constructed_case_1ac99c62143d5b92/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let.signed/correct/cn.c)
- QCP [constructed:case_1ac99c62143d5b92](../../programs/example_let/variants/constructed_case_1ac99c62143d5b92/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let.signed/correct/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `-1073741824` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_1` | `-715827883` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_2` | `-715827882` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_3` | `-1` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_4` | `0` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_5` | `1` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_6` | `715827882` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_7` | `715827883` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_8` | `1073741823` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |

## 5. doubled

`example_let-c2f13268caca909e` · `source_reviewed`

- CN [constructed:case_202bd8a99d3220d7](../../programs/example_let/variants/constructed_case_202bd8a99d3220d7/cn/cn.c)，[规约声明](../../programs/example_let/variants/constructed_case_202bd8a99d3220d7/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let.signed/spec_3/cn.c)
- QCP [constructed:case_202bd8a99d3220d7](../../programs/example_let/variants/constructed_case_202bd8a99d3220d7/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let.signed/spec_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `-1073741824` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_1` | `-715827883` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_2` | `-715827882` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_3` | `-1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_4` | `0` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_5` | `1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_6` | `715827882` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_7` | `715827883` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_8` | `1073741823` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |

## 6. example_let

`example_let-c2bf65656b62a61e` · `source_reviewed`

- CN [constructed:case_36ee50ca772ff7d0](../../programs/example_let/variants/constructed_case_36ee50ca772ff7d0/cn/cn.c)，[规约声明](../../programs/example_let/variants/constructed_case_36ee50ca772ff7d0/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let/spec_3/cn.c)
- QCP [constructed:case_36ee50ca772ff7d0](../../programs/example_let/variants/constructed_case_36ee50ca772ff7d0/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let/spec_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `0` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_1` | `1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_2` | `2` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_3` | `5` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_4` | `2147483647` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_5` | `2147483648` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_6` | `4294967294` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_7` | `4294967295` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |

## 7. example_let

`example_let-b4dbb2c5d1ff9ab7` · `source_reviewed`

- CN [constructed:case_47f05212d3ec50f5](../../programs/example_let/variants/constructed_case_47f05212d3ec50f5/cn/cn.c)，[规约声明](../../programs/example_let/variants/constructed_case_47f05212d3ec50f5/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let/impl_2/cn.c)
- QCP [constructed:case_47f05212d3ec50f5](../../programs/example_let/variants/constructed_case_47f05212d3ec50f5/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let/impl_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `0` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_1` | `1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_2` | `2` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_3` | `5` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_4` | `2147483647` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_5` | `2147483648` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_6` | `4294967294` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_7` | `4294967295` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |

## 8. example_let

`example_let-a12e65681cbd05b3` · `source_reviewed`

- CN [constructed:case_631740e6232b3b04](../../programs/example_let/variants/constructed_case_631740e6232b3b04/cn/cn.c)，[规约声明](../../programs/example_let/variants/constructed_case_631740e6232b3b04/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let/impl_3/cn.c)
- QCP [constructed:case_631740e6232b3b04](../../programs/example_let/variants/constructed_case_631740e6232b3b04/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let/impl_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `0` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_1` | `1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_2` | `2` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_3` | `5` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_4` | `2147483647` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_5` | `2147483648` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_6` | `4294967294` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_7` | `4294967295` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |

## 9. doubled

`example_let-69884651ceaa064e` · `source_reviewed`

- CN [constructed:case_69d8807319157e2a](../../programs/example_let/variants/constructed_case_69d8807319157e2a/cn/cn.c)，[规约声明](../../programs/example_let/variants/constructed_case_69d8807319157e2a/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let.signed/impl_2/cn.c)
- QCP [constructed:case_69d8807319157e2a](../../programs/example_let/variants/constructed_case_69d8807319157e2a/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let.signed/impl_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `-1073741824` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_1` | `-715827883` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_2` | `-715827882` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_3` | `-1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_4` | `0` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_5` | `1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_6` | `715827882` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_7` | `715827883` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_8` | `1073741823` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |

## 10. example_let

`example_let-47ef68fd19adb264` · `source_reviewed`

- CN [constructed:case_a2d0b44efcf15aee](../../programs/example_let/variants/constructed_case_a2d0b44efcf15aee/cn/cn.c)，[规约声明](../../programs/example_let/variants/constructed_case_a2d0b44efcf15aee/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let/impl_1/cn.c)
- QCP [constructed:case_a2d0b44efcf15aee](../../programs/example_let/variants/constructed_case_a2d0b44efcf15aee/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let/impl_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `0` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_1` | `1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_2` | `2` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_3` | `5` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_4` | `2147483647` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_5` | `2147483648` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_6` | `4294967294` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_7` | `4294967295` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |

## 11. doubled

`example_let-48427c70795a705a` · `source_reviewed`

- CN [constructed:case_bccdc426c03dae9f](../../programs/example_let/variants/constructed_case_bccdc426c03dae9f/cn/cn.c)，[规约声明](../../programs/example_let/variants/constructed_case_bccdc426c03dae9f/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let.signed/impl_3/cn.c)
- QCP [constructed:case_bccdc426c03dae9f](../../programs/example_let/variants/constructed_case_bccdc426c03dae9f/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let.signed/impl_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `-1073741824` | FAIL / CRASH / CRASH | [FAIL](../../results/example_let/fulminate/results.json) | [CRASH](../../results/example_let/tespec/current-executions.json) | [CRASH](../../results/example_let/tespec/current-executions.json) |
| `n_1` | `-715827883` | FAIL / CRASH / CRASH | [FAIL](../../results/example_let/fulminate/results.json) | [CRASH](../../results/example_let/tespec/current-executions.json) | [CRASH](../../results/example_let/tespec/current-executions.json) |
| `n_2` | `-715827882` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_3` | `-1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_4` | `0` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_5` | `1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_6` | `715827882` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_7` | `715827883` | FAIL / CRASH / CRASH | [FAIL](../../results/example_let/fulminate/results.json) | [CRASH](../../results/example_let/tespec/current-executions.json) | [CRASH](../../results/example_let/tespec/current-executions.json) |
| `n_8` | `1073741823` | FAIL / CRASH / CRASH | [FAIL](../../results/example_let/fulminate/results.json) | [CRASH](../../results/example_let/tespec/current-executions.json) | [CRASH](../../results/example_let/tespec/current-executions.json) |

## 12. doubled

`example_let-a77c1ebd0a4753af` · `source_reviewed`

- CN [constructed:case_c271b54af16585fe](../../programs/example_let/variants/constructed_case_c271b54af16585fe/cn/cn.c)，[规约声明](../../programs/example_let/variants/constructed_case_c271b54af16585fe/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let.signed/spec_2/cn.c)
- QCP [constructed:case_c271b54af16585fe](../../programs/example_let/variants/constructed_case_c271b54af16585fe/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let.signed/spec_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `-1073741824` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_1` | `-715827883` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_2` | `-715827882` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_3` | `-1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_4` | `0` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_5` | `1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_6` | `715827882` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_7` | `715827883` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_8` | `1073741823` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |

## 13. doubled

`example_let-5b8a8b045fa5dfd4` · `source_reviewed`

- CN [constructed:case_d27b2aefec379a35](../../programs/example_let/variants/constructed_case_d27b2aefec379a35/cn/cn.c)，[规约声明](../../programs/example_let/variants/constructed_case_d27b2aefec379a35/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let.signed/spec_1/cn.c)
- QCP [constructed:case_d27b2aefec379a35](../../programs/example_let/variants/constructed_case_d27b2aefec379a35/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let.signed/spec_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `-1073741824` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_1` | `-715827883` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_2` | `-715827882` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_3` | `-1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_4` | `0` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_5` | `1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_6` | `715827882` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_7` | `715827883` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_8` | `1073741823` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |

## 14. example_let

`example_let-bcb1d15899b04652` · `source_reviewed`

- CN [constructed:case_dab9f92338fd73b6](../../programs/example_let/variants/constructed_case_dab9f92338fd73b6/cn/cn.c)，[规约声明](../../programs/example_let/variants/constructed_case_dab9f92338fd73b6/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let/spec_2/cn.c)
- QCP [constructed:case_dab9f92338fd73b6](../../programs/example_let/variants/constructed_case_dab9f92338fd73b6/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let/spec_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `0` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_1` | `1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_2` | `2` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_3` | `5` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_4` | `2147483647` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_5` | `2147483648` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_6` | `4294967294` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_7` | `4294967295` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |

## 15. example_let

`example_let-60312fcf458d92cb` · `source_reviewed`

- CN [constructed:case_f33bee1aabebbf15](../../programs/example_let/variants/constructed_case_f33bee1aabebbf15/cn/cn.c)，[规约声明](../../programs/example_let/variants/constructed_case_f33bee1aabebbf15/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let/spec_1/cn.c)
- QCP [constructed:case_f33bee1aabebbf15](../../programs/example_let/variants/constructed_case_f33bee1aabebbf15/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let/spec_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `0` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_1` | `1` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_2` | `2` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_3` | `5` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_4` | `2147483647` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_5` | `2147483648` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_6` | `4294967294` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |
| `n_7` | `4294967295` | FAIL | [FAIL](../../results/example_let/fulminate/results.json) | [FAIL](../../results/example_let/tespec/current-executions.json) | [FAIL](../../results/example_let/tespec/current-executions.json) |

## 16. example_let

`example_let-d8f35450a837048d` · `source_reviewed`

- CN [constructed:case_f3e9fc6ab5cacdac](../../programs/example_let/variants/constructed_case_f3e9fc6ab5cacdac/cn/cn.c)，[规约声明](../../programs/example_let/variants/constructed_case_f3e9fc6ab5cacdac/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let/correct/cn.c)
- QCP [constructed:case_f3e9fc6ab5cacdac](../../programs/example_let/variants/constructed_case_f3e9fc6ab5cacdac/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf1_basic_example_let/correct/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `0` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_1` | `1` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_2` | `2` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_3` | `5` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_4` | `2147483647` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_5` | `2147483648` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_6` | `4294967294` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
| `n_7` | `4294967295` | PASS | [PASS](../../results/example_let/fulminate/results.json) | [PASS](../../results/example_let/tespec/current-executions.json) | [PASS](../../results/example_let/tespec/current-executions.json) |
