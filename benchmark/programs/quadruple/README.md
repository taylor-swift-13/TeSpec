# quadruple

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/quadruple/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 16 个函数配对、120 行输入，去重后有 120 个 QCP 输入。主程序验证结果为 CN [通过](../../results/quadruple/cn/results.json)，QCP [内核通过](../../results/quadruple/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. quadruple · 主变体

`quadruple-e72507c23a118ce9` · `source_reviewed`

- CN [cn_original:slf2_basic_quadruple](../../programs/quadruple/variants/cn_original_slf2_basic_quadruple/cn/slf2_basic_quadruple.c)，[规约声明](../../programs/quadruple/variants/cn_original_slf2_basic_quadruple/cn/slf2_basic_quadruple.c)，出自 [CN 示例 slf2_basic_quadruple.c](../../../arxiv/fulminate-cn/src/examples/slf2_basic_quadruple.c)
- QCP [qcp_existing:0cfc634305e2942d372b](../../programs/quadruple/variants/qcp_existing_0cfc634305e2942d372b/qcp/slf2_basic_quadruple.qcp.c)，出自 [QCP 翻译 slf2_basic_quadruple.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf2_basic_quadruple.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `0` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_1` | `1` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_2` | `5` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_3` | `1073741824` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_4` | `2147483648` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_5` | `3221225472` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_6` | `4294967294` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_7` | `4294967295` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |

## 2. quadruple

`quadruple-3880d6dbc5cac2fc` · `source_reviewed`

- CN [cn_original:slf2_basic_quadruple.signed](../../programs/quadruple/variants/cn_original_slf2_basic_quadruple.signed/cn/slf2_basic_quadruple.signed.c)，[规约声明](../../programs/quadruple/variants/cn_original_slf2_basic_quadruple.signed/cn/slf2_basic_quadruple.signed.c)，出自 [CN 示例 slf2_basic_quadruple.signed.c](../../../arxiv/fulminate-cn/src/examples/slf2_basic_quadruple.signed.c)
- QCP [qcp_existing:a9f9ce1f0fa20d0707cd](../../programs/quadruple/variants/qcp_existing_a9f9ce1f0fa20d0707cd/qcp/slf2_basic_quadruple.signed.qcp.c)，出自 [QCP 翻译 slf2_basic_quadruple.signed.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf2_basic_quadruple.signed.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `-536870912` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_1` | `-1` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_2` | `0` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_3` | `1` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_4` | `5` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_5` | `536870910` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_6` | `536870911` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |

## 3. quadruple

`quadruple-fd10b48412a6030b` · `source_reviewed`

- CN [constructed:case_01cf9f4424bebe00](../../programs/quadruple/variants/constructed_case_01cf9f4424bebe00/cn/cn.c)，[规约声明](../../programs/quadruple/variants/constructed_case_01cf9f4424bebe00/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple.signed/impl_3/cn.c)
- QCP [constructed:case_01cf9f4424bebe00](../../programs/quadruple/variants/constructed_case_01cf9f4424bebe00/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple.signed/impl_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `-536870912` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_1` | `-1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_2` | `0` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_3` | `1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_4` | `5` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_5` | `536870910` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_6` | `536870911` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |

## 4. quadruple

`quadruple-829eaa032b5c9c2b` · `source_reviewed`

- CN [constructed:case_10c4c93e45f94d05](../../programs/quadruple/variants/constructed_case_10c4c93e45f94d05/cn/cn.c)，[规约声明](../../programs/quadruple/variants/constructed_case_10c4c93e45f94d05/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple/spec_1/cn.c)
- QCP [constructed:case_10c4c93e45f94d05](../../programs/quadruple/variants/constructed_case_10c4c93e45f94d05/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple/spec_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `0` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_1` | `1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_2` | `5` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_3` | `1073741824` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_4` | `2147483648` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_5` | `3221225472` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_6` | `4294967294` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_7` | `4294967295` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |

## 5. quadruple

`quadruple-43b518f5d996c6f6` · `source_reviewed`

- CN [constructed:case_14c0522adf178c13](../../programs/quadruple/variants/constructed_case_14c0522adf178c13/cn/cn.c)，[规约声明](../../programs/quadruple/variants/constructed_case_14c0522adf178c13/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple/spec_3/cn.c)
- QCP [constructed:case_14c0522adf178c13](../../programs/quadruple/variants/constructed_case_14c0522adf178c13/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple/spec_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `0` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_1` | `1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_2` | `5` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_3` | `1073741824` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_4` | `2147483648` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_5` | `3221225472` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_6` | `4294967294` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_7` | `4294967295` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |

## 6. quadruple

`quadruple-24f442e5b8202e31` · `source_reviewed`

- CN [constructed:case_16c0da05b8b30e0e](../../programs/quadruple/variants/constructed_case_16c0da05b8b30e0e/cn/cn.c)，[规约声明](../../programs/quadruple/variants/constructed_case_16c0da05b8b30e0e/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple/correct/cn.c)
- QCP [constructed:case_16c0da05b8b30e0e](../../programs/quadruple/variants/constructed_case_16c0da05b8b30e0e/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple/correct/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `0` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_1` | `1` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_2` | `5` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_3` | `1073741824` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_4` | `2147483648` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_5` | `3221225472` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_6` | `4294967294` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_7` | `4294967295` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |

## 7. quadruple

`quadruple-c28700abf8e5a570` · `source_reviewed`

- CN [constructed:case_2edd1ae591c8fcea](../../programs/quadruple/variants/constructed_case_2edd1ae591c8fcea/cn/cn.c)，[规约声明](../../programs/quadruple/variants/constructed_case_2edd1ae591c8fcea/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple/spec_2/cn.c)
- QCP [constructed:case_2edd1ae591c8fcea](../../programs/quadruple/variants/constructed_case_2edd1ae591c8fcea/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple/spec_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `0` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_1` | `1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_2` | `5` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_3` | `1073741824` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_4` | `2147483648` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_5` | `3221225472` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_6` | `4294967294` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_7` | `4294967295` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |

## 8. quadruple

`quadruple-3c0995a10ff5fe3d` · `source_reviewed`

- CN [constructed:case_3c1e724b4af76a18](../../programs/quadruple/variants/constructed_case_3c1e724b4af76a18/cn/cn.c)，[规约声明](../../programs/quadruple/variants/constructed_case_3c1e724b4af76a18/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple.signed/impl_2/cn.c)
- QCP [constructed:case_3c1e724b4af76a18](../../programs/quadruple/variants/constructed_case_3c1e724b4af76a18/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple.signed/impl_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `-536870912` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_1` | `-1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_2` | `0` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_3` | `1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_4` | `5` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_5` | `536870910` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_6` | `536870911` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |

## 9. quadruple

`quadruple-4dbb399c4d7e1772` · `source_reviewed`

- CN [constructed:case_3d6d11fdb06d876b](../../programs/quadruple/variants/constructed_case_3d6d11fdb06d876b/cn/cn.c)，[规约声明](../../programs/quadruple/variants/constructed_case_3d6d11fdb06d876b/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple.signed/correct/cn.c)
- QCP [constructed:case_3d6d11fdb06d876b](../../programs/quadruple/variants/constructed_case_3d6d11fdb06d876b/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple.signed/correct/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `-536870912` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_1` | `-1` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_2` | `0` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_3` | `1` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_4` | `5` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_5` | `536870910` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_6` | `536870911` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |

## 10. quadruple

`quadruple-65bc450e260323a1` · `source_reviewed`

- CN [constructed:case_3e87357a93e0034b](../../programs/quadruple/variants/constructed_case_3e87357a93e0034b/cn/cn.c)，[规约声明](../../programs/quadruple/variants/constructed_case_3e87357a93e0034b/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple.signed/spec_1/cn.c)
- QCP [constructed:case_3e87357a93e0034b](../../programs/quadruple/variants/constructed_case_3e87357a93e0034b/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple.signed/spec_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `-536870912` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_1` | `-1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_2` | `0` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_3` | `1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_4` | `5` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_5` | `536870910` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_6` | `536870911` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |

## 11. quadruple

`quadruple-119e736ac75a6925` · `source_reviewed`

- CN [constructed:case_466885892b5c7a98](../../programs/quadruple/variants/constructed_case_466885892b5c7a98/cn/cn.c)，[规约声明](../../programs/quadruple/variants/constructed_case_466885892b5c7a98/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple.signed/spec_2/cn.c)
- QCP [constructed:case_466885892b5c7a98](../../programs/quadruple/variants/constructed_case_466885892b5c7a98/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple.signed/spec_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `-536870912` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_1` | `-1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_2` | `0` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_3` | `1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_4` | `5` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_5` | `536870910` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_6` | `536870911` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |

## 12. quadruple

`quadruple-b91c0f03b5f9c0f3` · `source_reviewed`

- CN [constructed:case_88261d2f8894d1e2](../../programs/quadruple/variants/constructed_case_88261d2f8894d1e2/cn/cn.c)，[规约声明](../../programs/quadruple/variants/constructed_case_88261d2f8894d1e2/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple.signed/spec_3/cn.c)
- QCP [constructed:case_88261d2f8894d1e2](../../programs/quadruple/variants/constructed_case_88261d2f8894d1e2/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple.signed/spec_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `-536870912` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_1` | `-1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_2` | `0` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_3` | `1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_4` | `5` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_5` | `536870910` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_6` | `536870911` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |

## 13. quadruple

`quadruple-baddbc75a6f7d4f8` · `source_reviewed`

- CN [constructed:case_c67217dba40b0e9d](../../programs/quadruple/variants/constructed_case_c67217dba40b0e9d/cn/cn.c)，[规约声明](../../programs/quadruple/variants/constructed_case_c67217dba40b0e9d/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple/impl_1/cn.c)
- QCP [constructed:case_c67217dba40b0e9d](../../programs/quadruple/variants/constructed_case_c67217dba40b0e9d/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple/impl_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `0` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_1` | `1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_2` | `5` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_3` | `1073741824` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_4` | `2147483648` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_5` | `3221225472` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_6` | `4294967294` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_7` | `4294967295` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |

## 14. quadruple

`quadruple-b2c5a3a3e91050f7` · `source_reviewed`

- CN [constructed:case_cbedc69f000adced](../../programs/quadruple/variants/constructed_case_cbedc69f000adced/cn/cn.c)，[规约声明](../../programs/quadruple/variants/constructed_case_cbedc69f000adced/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple/impl_2/cn.c)
- QCP [constructed:case_cbedc69f000adced](../../programs/quadruple/variants/constructed_case_cbedc69f000adced/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple/impl_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `0` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_1` | `1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_2` | `5` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_3` | `1073741824` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_4` | `2147483648` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_5` | `3221225472` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_6` | `4294967294` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_7` | `4294967295` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |

## 15. quadruple

`quadruple-21e8373990c02ebc` · `source_reviewed`

- CN [constructed:case_d70475b7eb9ee838](../../programs/quadruple/variants/constructed_case_d70475b7eb9ee838/cn/cn.c)，[规约声明](../../programs/quadruple/variants/constructed_case_d70475b7eb9ee838/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple/impl_3/cn.c)
- QCP [constructed:case_d70475b7eb9ee838](../../programs/quadruple/variants/constructed_case_d70475b7eb9ee838/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple/impl_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `0` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_1` | `1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_2` | `5` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_3` | `1073741824` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_4` | `2147483648` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_5` | `3221225472` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_6` | `4294967294` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_7` | `4294967295` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |

## 16. quadruple

`quadruple-cced2b193a4e92d6` · `source_reviewed`

- CN [constructed:case_f5c9f0ae94a35a16](../../programs/quadruple/variants/constructed_case_f5c9f0ae94a35a16/cn/cn.c)，[规约声明](../../programs/quadruple/variants/constructed_case_f5c9f0ae94a35a16/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple.signed/impl_1/cn.c)
- QCP [constructed:case_f5c9f0ae94a35a16](../../programs/quadruple/variants/constructed_case_f5c9f0ae94a35a16/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf2_basic_quadruple.signed/impl_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `n_0` | `-536870912` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_1` | `-1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_2` | `0` | PASS | [PASS](../../results/quadruple/fulminate/results.json) | [PASS](../../results/quadruple/tespec/current-executions.json) | [PASS](../../results/quadruple/tespec/current-executions.json) |
| `n_3` | `1` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_4` | `5` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_5` | `536870910` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
| `n_6` | `536870911` | FAIL | [FAIL](../../results/quadruple/fulminate/results.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) | [FAIL](../../results/quadruple/tespec/current-executions.json) |
