# init_array

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/init_array/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 3 个函数配对、18 行输入，去重后有 18 个 QCP 输入。主程序验证结果为 CN [通过](../../results/init_array/cn/results.json)，QCP [内核通过（含库假设）](../../results/init_array/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. init_array

`init_array-428adb151629668d` · `source_reviewed`

- CN [cn_original:init_array](../../programs/init_array/variants/cn_original_init_array/cn/init_array.c)，[规约声明](../../programs/init_array/variants/cn_original_init_array/cn/init_array.c)，出自 [CN 示例 init_array.c](../../../arxiv/fulminate-cn/src/examples/init_array.c)
- QCP [qcp_existing:09ff1e3f190f0fff7ac4](../../programs/init_array/variants/qcp_existing_09ff1e3f190f0fff7ac4/qcp/init_array.qcp.c)，出自 [QCP 翻译 init_array.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/simple/init_array.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `length_0` | `{"n":0,"initial_char_values":[],"storage":"owned initialized chars"}` | PASS | [PASS](../../results/init_array/20261016-evaluation/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |
| `length_1` | `{"n":1,"initial_char_values":[127],"storage":"owned initialized chars"}` | PASS | [PASS](../../results/init_array/20261016-evaluation/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |
| `length_2` | `{"n":2,"initial_char_values":[127,40],"storage":"owned initialized chars"}` | PASS | [PASS](../../results/init_array/20261016-evaluation/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |
| `length_3` | `{"n":3,"initial_char_values":[127,40,81],"storage":"owned initialized chars"}` | PASS | [PASS](../../results/init_array/20261016-evaluation/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |
| `length_5` | `{"n":5,"initial_char_values":[127,40,81,122,35],"storage":"owned initialized chars"}` | PASS | [PASS](../../results/init_array/20261016-evaluation/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |
| `length_8` | `{"n":8,"initial_char_values":[127,40,81,122,35,76,117,30],"storage":"owned initialized chars"}` | PASS | [PASS](../../results/init_array/20261016-evaluation/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |

## 2. init_array2 · 主变体

`init_array-d523b2342d7a638c` · `source_reviewed`

- CN [cn_original:init_array2](../../programs/init_array/variants/cn_original_init_array2/cn/init_array2.c)，[规约声明](../../programs/init_array/variants/cn_original_init_array2/cn/init_array2.c)，出自 [CN 示例 init_array2.c](../../../arxiv/fulminate-cn/src/examples/init_array2.c)
- QCP [qcp_existing:2ec41f4ccb0e80bbe3cb](../../programs/init_array/variants/qcp_existing_2ec41f4ccb0e80bbe3cb/qcp/init_array2.qcp.c)，出自 [QCP 翻译 init_array2.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/simple/init_array2.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `length_0` | `{"n":0,"initial_char_values":null,"storage":"uninitialized char storage"}` | PASS | [PASS](../../results/init_array/fulminate/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |
| `length_1` | `{"n":1,"initial_char_values":null,"storage":"uninitialized char storage"}` | PASS | [PASS](../../results/init_array/fulminate/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |
| `length_2` | `{"n":2,"initial_char_values":null,"storage":"uninitialized char storage"}` | PASS | [PASS](../../results/init_array/fulminate/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |
| `length_3` | `{"n":3,"initial_char_values":null,"storage":"uninitialized char storage"}` | PASS | [PASS](../../results/init_array/fulminate/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |
| `length_5` | `{"n":5,"initial_char_values":null,"storage":"uninitialized char storage"}` | PASS | [PASS](../../results/init_array/fulminate/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |
| `length_8` | `{"n":8,"initial_char_values":null,"storage":"uninitialized char storage"}` | PASS | [PASS](../../results/init_array/fulminate/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |

## 3. init_array2

`init_array-831e8a0031814344` · `source_reviewed`

- CN [cn_original:init_array_rev](../../programs/init_array/variants/cn_original_init_array_rev/cn/init_array_rev.c)，[规约声明](../../programs/init_array/variants/cn_original_init_array_rev/cn/init_array_rev.c)，出自 [CN 示例 init_array_rev.c](../../../arxiv/fulminate-cn/src/examples/init_array_rev.c)
- QCP [qcp_existing:b7a4a77f7787fb355002](../../programs/init_array/variants/qcp_existing_b7a4a77f7787fb355002/qcp/init_array_rev.qcp.c)，出自 [QCP 翻译 init_array_rev.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/simple/init_array_rev.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `length_1` | `{"n":1,"initial_char_values":null,"storage":"uninitialized char storage"}` | PASS | [PASS](../../results/init_array/20261016-evaluation/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |
| `length_2` | `{"n":2,"initial_char_values":null,"storage":"uninitialized char storage"}` | PASS | [PASS](../../results/init_array/20261016-evaluation/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |
| `length_3` | `{"n":3,"initial_char_values":null,"storage":"uninitialized char storage"}` | PASS | [PASS](../../results/init_array/20261016-evaluation/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |
| `length_5` | `{"n":5,"initial_char_values":null,"storage":"uninitialized char storage"}` | PASS | [PASS](../../results/init_array/20261016-evaluation/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |
| `length_8` | `{"n":8,"initial_char_values":null,"storage":"uninitialized char storage"}` | PASS | [PASS](../../results/init_array/20261016-evaluation/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |
| `length_13` | `{"n":13,"initial_char_values":null,"storage":"uninitialized char storage"}` | PASS | [PASS](../../results/init_array/20261016-evaluation/results.json) | [PASS](../../results/init_array/tespec/current-executions.json) | [PASS](../../results/init_array/tespec/current-executions.json) |
