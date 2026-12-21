# slf18_two_dice

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/slf18_two_dice/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 4 个函数配对、14 行输入，去重后有 14 个 QCP 输入。主程序验证结果为 CN [原模块被拒](../../results/slf18_two_dice/cn/results.json)，QCP [内核通过](../../results/slf18_two_dice/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. val_rand · 主变体

`slf18_two_dice-82791a7faefebec5` · `source_reviewed`

- CN [cn_original:slf18_two_dice](../../programs/slf18_two_dice/variants/cn_original_slf18_two_dice/cn/slf18_two_dice.c)，[规约声明](../../programs/slf18_two_dice/variants/cn_original_slf18_two_dice/cn/slf18_two_dice.c)，出自 [CN 示例 slf18_two_dice.c](../../../arxiv/fulminate-cn/src/examples/slf18_two_dice.c)
- QCP [qcp_existing:7b82603b0cbb491bc237](../../programs/slf18_two_dice/variants/qcp_existing_7b82603b0cbb491bc237/qcp/slf18_two_dice.qcp.c)，出自 [QCP 翻译 slf18_two_dice.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/slf18_two_dice.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `bounded_modulus_1` | `{"n":1,"rand_state":"default C library state; external rand missing from QCP execution"}` | PASS | [PASS](../../results/slf18_two_dice/fulminate/results.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) |
| `bounded_modulus_2` | `{"n":2,"rand_state":"default C library state; external rand missing from QCP execution"}` | PASS | [PASS](../../results/slf18_two_dice/fulminate/results.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) |
| `bounded_modulus_6` | `{"n":6,"rand_state":"default C library state; external rand missing from QCP execution"}` | PASS | [PASS](../../results/slf18_two_dice/fulminate/results.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) |
| `bounded_modulus_7` | `{"n":7,"rand_state":"default C library state; external rand missing from QCP execution"}` | PASS | [PASS](../../results/slf18_two_dice/fulminate/results.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) |
| `bounded_modulus_2147483648` | `{"n":2147483648,"rand_state":"default C library state; external rand missing from QCP execution"}` | PASS | [PASS](../../results/slf18_two_dice/fulminate/results.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) |
| `bounded_modulus_4294967295` | `{"n":4294967295,"rand_state":"default C library state; external rand missing from QCP execution"}` | PASS | [PASS](../../results/slf18_two_dice/fulminate/results.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) |

## 2. two_dice · 主变体

`slf18_two_dice-dddb2eb0394bf2c2` · `source_reviewed`

- CN [cn_original:slf18_two_dice](../../programs/slf18_two_dice/variants/cn_original_slf18_two_dice/cn/slf18_two_dice.c)，[规约声明](../../programs/slf18_two_dice/variants/cn_original_slf18_two_dice/cn/slf18_two_dice.c)，出自 [CN 示例 slf18_two_dice.c](../../../arxiv/fulminate-cn/src/examples/slf18_two_dice.c)
- QCP [qcp_existing:7b82603b0cbb491bc237](../../programs/slf18_two_dice/variants/qcp_existing_7b82603b0cbb491bc237/qcp/slf18_two_dice.qcp.c)，出自 [QCP 翻译 slf18_two_dice.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/advanced/slf18_two_dice.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `bounded_two_dice_no_args` | `{"target":"two_dice","arguments":[],"random_state":"default libc state"}` | PASS | [PASS](../../results/slf18_two_dice/fulminate/results.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) |

## 3. val_rand

`slf18_two_dice-fb74ba7ba073b0c4` · `source_reviewed`

- CN [cn_original:slf18_two_dice](../../programs/slf18_two_dice/variants/cn_original_slf18_two_dice/cn/slf18_two_dice.c)，[规约声明](../../programs/slf18_two_dice/variants/cn_original_slf18_two_dice/cn/slf18_two_dice.c)，出自 [CN 示例 slf18_two_dice.c](../../../arxiv/fulminate-cn/src/examples/slf18_two_dice.c)
- QCP [qcp_existing:c7d870bd2d5631fc2f4f](../../programs/slf18_two_dice/variants/qcp_existing_c7d870bd2d5631fc2f4f/qcp/two-dice.c)，出自 [QCP 翻译 two-dice.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/two-dice.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `implicit_range_modulus_1` | `{"n":1,"rand_state":"default C library state; external rand missing from QCP execution"}` | PASS | [PASS](../../results/slf18_two_dice/fulminate/results.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) |
| `implicit_range_modulus_2` | `{"n":2,"rand_state":"default C library state; external rand missing from QCP execution"}` | PASS | [PASS](../../results/slf18_two_dice/fulminate/results.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) |
| `implicit_range_modulus_6` | `{"n":6,"rand_state":"default C library state; external rand missing from QCP execution"}` | PASS | [PASS](../../results/slf18_two_dice/fulminate/results.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) |
| `implicit_range_modulus_7` | `{"n":7,"rand_state":"default C library state; external rand missing from QCP execution"}` | PASS | [PASS](../../results/slf18_two_dice/fulminate/results.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) |
| `implicit_range_modulus_2147483648` | `{"n":2147483648,"rand_state":"default C library state; external rand missing from QCP execution"}` | PASS | [PASS](../../results/slf18_two_dice/fulminate/results.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) |
| `implicit_range_modulus_4294967295` | `{"n":4294967295,"rand_state":"default C library state; external rand missing from QCP execution"}` | PASS | [PASS](../../results/slf18_two_dice/fulminate/results.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) |

## 4. two_dice

`slf18_two_dice-0be9ec5b1490113f` · `source_reviewed`

- CN [cn_original:slf18_two_dice](../../programs/slf18_two_dice/variants/cn_original_slf18_two_dice/cn/slf18_two_dice.c)，[规约声明](../../programs/slf18_two_dice/variants/cn_original_slf18_two_dice/cn/slf18_two_dice.c)，出自 [CN 示例 slf18_two_dice.c](../../../arxiv/fulminate-cn/src/examples/slf18_two_dice.c)
- QCP [qcp_existing:c7d870bd2d5631fc2f4f](../../programs/slf18_two_dice/variants/qcp_existing_c7d870bd2d5631fc2f4f/qcp/two-dice.c)，出自 [QCP 翻译 two-dice.c](../../../arxiv/benchmark-support/selection/qcp-migration/cases/two-dice.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `implicit_range_two_dice_no_args` | `{"target":"two_dice","arguments":[],"random_state":"default libc state"}` | PASS | [PASS](../../results/slf18_two_dice/fulminate/results.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) | [PASS](../../results/slf18_two_dice/tespec/current-executions.json) |
