# incr

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/incr/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 18 个函数配对、103 行输入，去重后有 103 个 QCP 输入。主程序验证结果为 CN [通过](../../results/incr/cn/results.json)，QCP [内核通过](../../results/incr/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. incr · 主变体

`incr-ae5ccf8001302418` · `source_reviewed`

- CN [cn_original:slf0_basic_incr](../../programs/incr/variants/cn_original_slf0_basic_incr/cn/slf0_basic_incr.c)，[规约声明](../../programs/incr/variants/cn_original_slf0_basic_incr/cn/slf0_basic_incr.c)，出自 [CN 示例 slf0_basic_incr.c](../../../arxiv/fulminate-cn/src/examples/slf0_basic_incr.c)
- QCP [qcp_existing:6266af4c5648b32dedb7](../../programs/incr/variants/qcp_existing_6266af4c5648b32dedb7/qcp/slf0_basic_incr.qcp.c)，出自 [QCP 翻译 slf0_basic_incr.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf0_basic_incr.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `0` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_1` | `1` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_2` | `5` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_3` | `2147483648` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_4` | `4294967294` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_5` | `4294967295` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |

## 2. incr

`incr-3450a2f2a87aaaf0` · `source_reviewed`

- CN [cn_original:slf0_basic_incr.signed](../../programs/incr/variants/cn_original_slf0_basic_incr.signed/cn/slf0_basic_incr.signed.c)，[规约声明](../../programs/incr/variants/cn_original_slf0_basic_incr.signed/cn/slf0_basic_incr.signed.c)，出自 [CN 示例 slf0_basic_incr.signed.c](../../../arxiv/fulminate-cn/src/examples/slf0_basic_incr.signed.c)
- QCP [qcp_existing:649cc687a17c1e978540](../../programs/incr/variants/qcp_existing_649cc687a17c1e978540/qcp/slf0_basic_incr.signed.qcp.c)，出自 [QCP 翻译 slf0_basic_incr.signed.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf0_basic_incr.signed.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `-2147483648` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_1` | `-1` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_2` | `0` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_3` | `1` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_4` | `5` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_5` | `2147483645` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_6` | `2147483646` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |

## 3. incr

`incr-3096893582113148` · `source_reviewed`

- CN [cn_original:slf0_basic_incr.signed.broken](../../programs/incr/variants/cn_original_slf0_basic_incr.signed.broken/cn/slf0_basic_incr.signed.broken.c)，[规约声明](../../programs/incr/variants/cn_original_slf0_basic_incr.signed.broken/cn/slf0_basic_incr.signed.broken.c)，出自 [CN 示例 slf0_basic_incr.signed.broken.c](../../../arxiv/fulminate-cn/src/examples/slf0_basic_incr.signed.broken.c)
- QCP [qcp_existing:8c930c120c9ede42e31e](../../programs/incr/variants/qcp_existing_8c930c120c9ede42e31e/qcp/uninit_signed.qcp.c)，出自 [QCP 翻译 uninit_signed.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/uninit_signed/uninit_signed.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `{"pointer":4096,"initial":"undef"}` | FAIL / CRASH / CRASH | [PASS](../../results/incr/fulminate/results.json) | [CRASH](../../results/incr/tespec/current-executions.json) | [CRASH](../../results/incr/tespec/current-executions.json) |
| `input_1` | `{"pointer":8192,"initial":"undef"}` | FAIL / CRASH / CRASH | [PASS](../../results/incr/fulminate/results.json) | [CRASH](../../results/incr/tespec/current-executions.json) | [CRASH](../../results/incr/tespec/current-executions.json) |
| `input_2` | `{"pointer":16384,"initial":"undef"}` | FAIL / CRASH / CRASH | [PASS](../../results/incr/fulminate/results.json) | [CRASH](../../results/incr/tespec/current-executions.json) | [CRASH](../../results/incr/tespec/current-executions.json) |

## 4. incr

`incr-143b928c80d2de00` · `unmatched_block_output`

- CN [cn_original:slf0_incr.broken](../../programs/incr/variants/cn_original_slf0_incr.broken/cn/slf0_incr.broken.c)，[规约声明](../../programs/incr/variants/cn_original_slf0_incr.broken/cn/slf0_incr.broken.c)，出自 [CN 示例 slf0_incr.broken.c](../../../arxiv/fulminate-cn/src/examples/slf0_incr.broken.c)
- QCP [qcp_existing:9de1cc48228b3e633996](../../programs/incr/variants/qcp_existing_9de1cc48228b3e633996/qcp/uninit_incr.qcp.c)，出自 [QCP 翻译 uninit_incr.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/uninit_incr/uninit_incr.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `{"pointer":4096,"initial":"undef"}` | FAIL / CRASH / CRASH | [PASS](../../results/incr/fulminate/results.json) | [CRASH](../../results/incr/tespec/current-executions.json) | [CRASH](../../results/incr/tespec/current-executions.json) |
| `input_1` | `{"pointer":8192,"initial":"undef"}` | FAIL / CRASH / CRASH | [PASS](../../results/incr/fulminate/results.json) | [CRASH](../../results/incr/tespec/current-executions.json) | [CRASH](../../results/incr/tespec/current-executions.json) |
| `input_2` | `{"pointer":16384,"initial":"undef"}` | FAIL / CRASH / CRASH | [PASS](../../results/incr/fulminate/results.json) | [CRASH](../../results/incr/tespec/current-executions.json) | [CRASH](../../results/incr/tespec/current-executions.json) |

## 5. incr

`incr-dec23f4eff222e91` · `source_reviewed`

- CN [constructed:case_2539813035c8f593](../../programs/incr/variants/constructed_case_2539813035c8f593/cn/cn.c)，[规约声明](../../programs/incr/variants/constructed_case_2539813035c8f593/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr.signed.broken/impl_1/cn.c)
- QCP [constructed:case_2539813035c8f593](../../programs/incr/variants/constructed_case_2539813035c8f593/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr.signed.broken/impl_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `-2147483648` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_1` | `-1` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_2` | `0` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_3` | `1` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_4` | `5` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_5` | `2147483645` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_6` | `2147483646` | FAIL / CRASH / CRASH | [FAIL](../../results/incr/fulminate/results.json) | [CRASH](../../results/incr/tespec/current-executions.json) | [CRASH](../../results/incr/tespec/current-executions.json) |

## 6. incr

`incr-77691afe128e0f4e` · `source_reviewed`

- CN [constructed:case_2e28b35274593024](../../programs/incr/variants/constructed_case_2e28b35274593024/cn/cn.c)，[规约声明](../../programs/incr/variants/constructed_case_2e28b35274593024/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr/spec_3/cn.c)
- QCP [constructed:case_2e28b35274593024](../../programs/incr/variants/constructed_case_2e28b35274593024/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr/spec_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `0` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_1` | `1` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_2` | `5` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_3` | `2147483648` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_4` | `4294967294` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_5` | `4294967295` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |

## 7. incr

`incr-60ba56db3e0301b6` · `source_reviewed`

- CN [constructed:case_38efbc731a3c4f20](../../programs/incr/variants/constructed_case_38efbc731a3c4f20/cn/cn.c)，[规约声明](../../programs/incr/variants/constructed_case_38efbc731a3c4f20/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr/impl_1/cn.c)
- QCP [constructed:case_38efbc731a3c4f20](../../programs/incr/variants/constructed_case_38efbc731a3c4f20/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr/impl_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `0` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_1` | `1` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_2` | `5` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_3` | `2147483648` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_4` | `4294967294` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_5` | `4294967295` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |

## 8. incr

`incr-5864e7ec11444816` · `source_reviewed`

- CN [constructed:case_48b6281ad8e51e2c](../../programs/incr/variants/constructed_case_48b6281ad8e51e2c/cn/cn.c)，[规约声明](../../programs/incr/variants/constructed_case_48b6281ad8e51e2c/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr.signed.broken/spec_3/cn.c)
- QCP [constructed:case_48b6281ad8e51e2c](../../programs/incr/variants/constructed_case_48b6281ad8e51e2c/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr.signed.broken/spec_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `-2147483648` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_1` | `-1` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_2` | `0` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_3` | `1` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_4` | `5` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_5` | `2147483645` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_6` | `2147483646` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |

## 9. incr

`incr-280051f219c75910` · `source_reviewed`

- CN [constructed:case_53363fda1fe0903f](../../programs/incr/variants/constructed_case_53363fda1fe0903f/cn/cn.c)，[规约声明](../../programs/incr/variants/constructed_case_53363fda1fe0903f/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr.signed.broken/impl_2/cn.c)
- QCP [constructed:case_53363fda1fe0903f](../../programs/incr/variants/constructed_case_53363fda1fe0903f/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr.signed.broken/impl_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `-2147483648` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_1` | `-1` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_2` | `0` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_3` | `1` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_4` | `5` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_5` | `2147483645` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_6` | `2147483646` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |

## 10. incr

`incr-0a04a0646fd4014b` · `source_reviewed`

- CN [constructed:case_54414d87268e03c6](../../programs/incr/variants/constructed_case_54414d87268e03c6/cn/cn.c)，[规约声明](../../programs/incr/variants/constructed_case_54414d87268e03c6/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr.signed.broken/spec_2/cn.c)
- QCP [constructed:case_54414d87268e03c6](../../programs/incr/variants/constructed_case_54414d87268e03c6/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr.signed.broken/spec_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `{"pointer":4096,"outside_footprint_initial":0}` | FAIL / CRASH / CRASH | [FAIL](../../results/incr/fulminate/results.json) | [CRASH](../../results/incr/tespec/current-executions.json) | [CRASH](../../results/incr/tespec/current-executions.json) |
| `input_1` | `{"pointer":8192,"outside_footprint_initial":1}` | FAIL / CRASH / CRASH | [FAIL](../../results/incr/fulminate/results.json) | [CRASH](../../results/incr/tespec/current-executions.json) | [CRASH](../../results/incr/tespec/current-executions.json) |
| `input_2` | `{"pointer":12288,"outside_footprint_initial":5}` | FAIL / CRASH / CRASH | [FAIL](../../results/incr/fulminate/results.json) | [CRASH](../../results/incr/tespec/current-executions.json) | [CRASH](../../results/incr/tespec/current-executions.json) |

## 11. incr

`incr-e34c628740335f0b` · `source_reviewed`

- CN [constructed:case_61eda5643045db24](../../programs/incr/variants/constructed_case_61eda5643045db24/cn/cn.c)，[规约声明](../../programs/incr/variants/constructed_case_61eda5643045db24/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr.signed.broken/correct/cn.c)
- QCP [constructed:case_61eda5643045db24](../../programs/incr/variants/constructed_case_61eda5643045db24/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr.signed.broken/correct/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `-2147483648` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_1` | `-1` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_2` | `0` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_3` | `1` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_4` | `5` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_5` | `2147483645` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_6` | `2147483646` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |

## 12. incr

`incr-196e994b305e0281` · `source_reviewed`

- CN [constructed:case_81cc114e9e38037b](../../programs/incr/variants/constructed_case_81cc114e9e38037b/cn/cn.c)，[规约声明](../../programs/incr/variants/constructed_case_81cc114e9e38037b/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr.signed.broken/impl_3/cn.c)
- QCP [constructed:case_81cc114e9e38037b](../../programs/incr/variants/constructed_case_81cc114e9e38037b/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr.signed.broken/impl_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `-2147483648` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_1` | `-1` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_2` | `0` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_3` | `1` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_4` | `5` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_5` | `2147483645` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_6` | `2147483646` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |

## 13. incr

`incr-44636acc3d9483df` · `source_reviewed`

- CN [constructed:case_8e41085ef0a298c2](../../programs/incr/variants/constructed_case_8e41085ef0a298c2/cn/cn.c)，[规约声明](../../programs/incr/variants/constructed_case_8e41085ef0a298c2/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr/impl_2/cn.c)
- QCP [constructed:case_8e41085ef0a298c2](../../programs/incr/variants/constructed_case_8e41085ef0a298c2/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr/impl_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `0` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_1` | `1` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_2` | `5` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_3` | `2147483648` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_4` | `4294967294` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_5` | `4294967295` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |

## 14. incr

`incr-232f5962937a98cd` · `source_reviewed`

- CN [constructed:case_9b10a591f9250976](../../programs/incr/variants/constructed_case_9b10a591f9250976/cn/cn.c)，[规约声明](../../programs/incr/variants/constructed_case_9b10a591f9250976/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr/correct/cn.c)
- QCP [constructed:case_9b10a591f9250976](../../programs/incr/variants/constructed_case_9b10a591f9250976/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr/correct/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `0` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_1` | `1` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_2` | `5` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_3` | `2147483648` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_4` | `4294967294` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
| `input_5` | `4294967295` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |

## 15. incr

`incr-3fb664db127d02e4` · `source_reviewed`

- CN [constructed:case_a82e1399f86bf9a8](../../programs/incr/variants/constructed_case_a82e1399f86bf9a8/cn/cn.c)，[规约声明](../../programs/incr/variants/constructed_case_a82e1399f86bf9a8/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr/spec_2/cn.c)
- QCP [constructed:case_a82e1399f86bf9a8](../../programs/incr/variants/constructed_case_a82e1399f86bf9a8/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr/spec_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `{"pointer":4096,"outside_footprint_initial":0}` | FAIL / CRASH / CRASH | [FAIL](../../results/incr/fulminate/results.json) | [CRASH](../../results/incr/tespec/current-executions.json) | [CRASH](../../results/incr/tespec/current-executions.json) |
| `input_1` | `{"pointer":8192,"outside_footprint_initial":1}` | FAIL / CRASH / CRASH | [FAIL](../../results/incr/fulminate/results.json) | [CRASH](../../results/incr/tespec/current-executions.json) | [CRASH](../../results/incr/tespec/current-executions.json) |
| `input_2` | `{"pointer":12288,"outside_footprint_initial":5}` | FAIL / CRASH / CRASH | [FAIL](../../results/incr/fulminate/results.json) | [CRASH](../../results/incr/tespec/current-executions.json) | [CRASH](../../results/incr/tespec/current-executions.json) |

## 16. incr

`incr-755fdb6ae1b0c86c` · `source_reviewed`

- CN [constructed:case_b4c6de3f8d0eed42](../../programs/incr/variants/constructed_case_b4c6de3f8d0eed42/cn/cn.c)，[规约声明](../../programs/incr/variants/constructed_case_b4c6de3f8d0eed42/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr.signed.broken/spec_1/cn.c)
- QCP [constructed:case_b4c6de3f8d0eed42](../../programs/incr/variants/constructed_case_b4c6de3f8d0eed42/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr.signed.broken/spec_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `-2147483648` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_1` | `-1` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_2` | `0` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_3` | `1` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_4` | `5` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_5` | `2147483645` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_6` | `2147483646` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |

## 17. incr

`incr-6add6760746878e2` · `source_reviewed`

- CN [constructed:case_b560ffdefab53c52](../../programs/incr/variants/constructed_case_b560ffdefab53c52/cn/cn.c)，[规约声明](../../programs/incr/variants/constructed_case_b560ffdefab53c52/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr/spec_1/cn.c)
- QCP [constructed:case_b560ffdefab53c52](../../programs/incr/variants/constructed_case_b560ffdefab53c52/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr/spec_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `0` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_1` | `1` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_2` | `5` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_3` | `2147483648` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_4` | `4294967294` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_5` | `4294967295` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |

## 18. incr

`incr-2dc58d8595165550` · `source_reviewed`

- CN [constructed:case_ccd9a7d918de3930](../../programs/incr/variants/constructed_case_ccd9a7d918de3930/cn/cn.c)，[规约声明](../../programs/incr/variants/constructed_case_ccd9a7d918de3930/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr/impl_3/cn.c)
- QCP [constructed:case_ccd9a7d918de3930](../../programs/incr/variants/constructed_case_ccd9a7d918de3930/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf0_basic_incr/impl_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `input_0` | `0` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_1` | `1` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_2` | `5` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_3` | `2147483648` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_4` | `4294967294` | FAIL | [FAIL](../../results/incr/fulminate/results.json) | [FAIL](../../results/incr/tespec/current-executions.json) | [FAIL](../../results/incr/tespec/current-executions.json) |
| `input_5` | `4294967295` | PASS | [PASS](../../results/incr/fulminate/results.json) | [PASS](../../results/incr/tespec/current-executions.json) | [PASS](../../results/incr/tespec/current-executions.json) |
