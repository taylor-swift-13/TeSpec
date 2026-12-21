# ref_greater

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/ref_greater/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 5 个函数配对、30 行输入，去重后有 30 个 QCP 输入。主程序验证结果为 CN [客户端资源被拒](../../results/ref_greater/cn/results.json)，QCP [内核通过（含库假设）](../../results/ref_greater/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. ref_greater · 主变体

`ref_greater-182b5c4bf9d84ba8` · `source_reviewed`

- CN [cn_original:slf11_basic_ref_greater](../../programs/ref_greater/variants/cn_original_slf11_basic_ref_greater/cn/slf11_basic_ref_greater.c)，[规约声明](../../programs/ref_greater/variants/cn_original_slf11_basic_ref_greater/cn/slf11_basic_ref_greater.c)，出自 [CN 示例 slf11_basic_ref_greater.c](../../../arxiv/fulminate-cn/src/examples/slf11_basic_ref_greater.c)
- QCP [qcp_existing:d7065cd453df9d6d7f62](../../programs/ref_greater/variants/qcp_existing_d7065cd453df9d6d7f62/qcp/slf11_basic_ref_greater.qcp.c)，出自 [QCP 翻译 slf11_basic_ref_greater.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/slf11_basic_ref_greater.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `exact_bounded_0` | `0` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `exact_bounded_1` | `1` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `exact_bounded_2` | `5` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `exact_bounded_3` | `2147483648` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `exact_bounded_4` | `4294967294` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `exact_bounded_5` | `4294967295` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |

## 2. ref_greater

`ref_greater-7efbf2b2af4d6c7b` · `source_reviewed`

- CN [cn_original:slf11_basic_ref_greater](../../programs/ref_greater/variants/cn_original_slf11_basic_ref_greater/cn/slf11_basic_ref_greater.c)，[规约声明](../../programs/ref_greater/variants/cn_original_slf11_basic_ref_greater/cn/slf11_basic_ref_greater.c)，出自 [CN 示例 slf11_basic_ref_greater.c](../../../arxiv/fulminate-cn/src/examples/slf11_basic_ref_greater.c)
- QCP [qcp_existing:5519eaf1e1a72ffddae4](../../programs/ref_greater/variants/qcp_existing_5519eaf1e1a72ffddae4/qcp/ref-greater.c)，出自 [QCP 翻译 ref-greater.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/ref-greater.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `exact_implicit_0` | `0` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `exact_implicit_1` | `1` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `exact_implicit_2` | `5` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `exact_implicit_3` | `2147483648` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `exact_implicit_4` | `4294967294` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `exact_implicit_5` | `4294967295` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |

## 3. ref_greater

`ref_greater-5782a2a9e51812dc` · `source_reviewed`

- CN [cn_original:slf12_basic_ref_greater_abstract](../../programs/ref_greater/variants/cn_original_slf12_basic_ref_greater_abstract/cn/slf12_basic_ref_greater_abstract.c)，[规约声明](../../programs/ref_greater/variants/cn_original_slf12_basic_ref_greater_abstract/cn/slf12_basic_ref_greater_abstract.c)，出自 [CN 示例 slf12_basic_ref_greater_abstract.c](../../../arxiv/fulminate-cn/src/examples/slf12_basic_ref_greater_abstract.c)
- QCP [qcp_existing:61e7d5c8170da789f8aa](../../programs/ref_greater/variants/qcp_existing_61e7d5c8170da789f8aa/qcp/slf12_basic_ref_greater_abstract.qcp.c)，出自 [QCP 翻译 slf12_basic_ref_greater_abstract.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/slf12_basic_ref_greater_abstract.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `strict_bounded_0` | `0` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `strict_bounded_1` | `1` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `strict_bounded_2` | `5` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `strict_bounded_3` | `2147483647` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `strict_bounded_4` | `4294967293` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `strict_bounded_5` | `4294967294` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |

## 4. ref_greater

`ref_greater-acb2340e7ef323fa` · `source_reviewed`

- CN [cn_original:slf12_basic_ref_greater_abstract](../../programs/ref_greater/variants/cn_original_slf12_basic_ref_greater_abstract/cn/slf12_basic_ref_greater_abstract.c)，[规约声明](../../programs/ref_greater/variants/cn_original_slf12_basic_ref_greater_abstract/cn/slf12_basic_ref_greater_abstract.c)，出自 [CN 示例 slf12_basic_ref_greater_abstract.c](../../../arxiv/fulminate-cn/src/examples/slf12_basic_ref_greater_abstract.c)
- QCP [qcp_existing:9c623da2f02b085cf1ad](../../programs/ref_greater/variants/qcp_existing_9c623da2f02b085cf1ad/qcp/ref-greater-abstract.c)，出自 [QCP 翻译 ref-greater-abstract.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/ref-greater-abstract.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `strict_implicit_0` | `0` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `strict_implicit_1` | `1` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `strict_implicit_2` | `5` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `strict_implicit_3` | `2147483647` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `strict_implicit_4` | `4294967293` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `strict_implicit_5` | `4294967294` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |

## 5. ref_greater_abstract

`ref_greater-9fe90a385dc86f63` · `source_reviewed`

- CN [cn_original:slf_ref_greater](../../programs/ref_greater/variants/cn_original_slf_ref_greater/cn/slf_ref_greater.c)，[规约声明](../../programs/ref_greater/variants/cn_original_slf_ref_greater/cn/slf_ref_greater.c)，出自 [CN 示例 slf_ref_greater.c](../../../arxiv/fulminate-cn/src/examples/slf_ref_greater.c)
- QCP [qcp_existing:3d4874bf60b67c2d1f61](../../programs/ref_greater/variants/qcp_existing_3d4874bf60b67c2d1f61/qcp/slf_ref_greater.qcp.c)，出自 [QCP 翻译 slf_ref_greater.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf_ref_greater.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `weak_ge_0` | `0` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `weak_ge_1` | `1` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `weak_ge_2` | `5` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `weak_ge_3` | `2147483647` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `weak_ge_4` | `4294967293` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
| `weak_ge_5` | `4294967294` | PASS | [PASS](../../results/ref_greater/fulminate/results.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) | [PASS](../../results/ref_greater/tespec/current-executions.json) |
