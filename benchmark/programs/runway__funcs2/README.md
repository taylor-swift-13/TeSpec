# runway__funcs2

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/runway__funcs2/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 40 个函数配对、150 行输入，去重后有 150 个 QCP 输入。主程序验证结果为 CN [原模块被拒](../../results/runway__funcs2/cn/results.json)，QCP [独立运行被拒](../../results/runway__funcs2/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. increment_Plane_Counter

`runway__funcs2-dce6d0d401f25264` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../../arxiv/fulminate-cn/src/examples/runway/funcs1.h)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:0cb8f24f0043303f340c](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/qcp/runway_funcs2.qcp.c)，出自 [QCP 翻译 runway_funcs2.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2/runway_funcs2.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| [`increment_Plane_Counter_translation1_0`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/increment_Plane_Counter_0.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`increment_Plane_Counter_translation1_1`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/increment_Plane_Counter_1.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":3,"Runway_Time":5,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`increment_Plane_Counter_translation1_2`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/increment_Plane_Counter_2.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":0,"Runway_Time":3,"Plane_Counter":1}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |

## 2. reset_Plane_Counter

`runway__funcs2-157e9615156aee4f` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../../arxiv/fulminate-cn/src/examples/runway/funcs1.h)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:0cb8f24f0043303f340c](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/qcp/runway_funcs2.qcp.c)，出自 [QCP 翻译 runway_funcs2.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2/runway_funcs2.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| [`reset_Plane_Counter_translation1_0`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/reset_Plane_Counter_0.qcp.c) | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`reset_Plane_Counter_translation1_1`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/reset_Plane_Counter_1.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":1,"Runway_Time":5,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`reset_Plane_Counter_translation1_2`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/reset_Plane_Counter_2.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":3,"Runway_Time":3,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |

## 3. increment_Runway_Time

`runway__funcs2-37e63948e1fa5fe9` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:0cb8f24f0043303f340c](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/qcp/runway_funcs2.qcp.c)，出自 [QCP 翻译 runway_funcs2.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2/runway_funcs2.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| [`increment_Runway_Time_translation1_0`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/increment_Runway_Time_0.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`increment_Runway_Time_translation1_1`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/increment_Runway_Time_1.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":2,"W_D":1,"Runway_Time":4,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`increment_Runway_Time_translation1_2`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/increment_Runway_Time_2.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":2,"Runway_Time":2,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |

## 4. reset_Runway_Time

`runway__funcs2-cc5cc902430ffdcf` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:0cb8f24f0043303f340c](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/qcp/runway_funcs2.qcp.c)，出自 [QCP 翻译 runway_funcs2.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2/runway_funcs2.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| [`reset_Runway_Time_translation1_0`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/reset_Runway_Time_0.qcp.c) | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`reset_Runway_Time_translation1_1`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/reset_Runway_Time_1.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":1,"Runway_Time":5,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`reset_Runway_Time_translation1_2`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/reset_Runway_Time_2.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":3,"Runway_Time":3,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |

## 5. arrive

`runway__funcs2-2fc7499a3dca7734` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:0cb8f24f0043303f340c](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/qcp/runway_funcs2.qcp.c)，出自 [QCP 翻译 runway_funcs2.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2/runway_funcs2.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| [`arrive_translation1_0`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/arrive_0.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`arrive_translation1_1`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/arrive_1.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":1,"Runway_Time":1,"Plane_Counter":1}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`arrive_translation1_2`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/arrive_2.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":3,"W_D":2,"Runway_Time":5,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |

## 6. depart

`runway__funcs2-d7bf8ee5bd5a318f` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:0cb8f24f0043303f340c](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/qcp/runway_funcs2.qcp.c)，出自 [QCP 翻译 runway_funcs2.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2/runway_funcs2.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| [`depart_translation1_0`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/depart_0.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`depart_translation1_1`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/depart_1.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":2,"Runway_Time":1,"Plane_Counter":1}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`depart_translation1_2`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/depart_2.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":2,"W_D":3,"Runway_Time":5,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |

## 7. switch_modes

`runway__funcs2-11b87e2dd2f4f652` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:0cb8f24f0043303f340c](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/qcp/runway_funcs2.qcp.c)，出自 [QCP 翻译 runway_funcs2.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2/runway_funcs2.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| [`switch_modes_translation1_0`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/switch_modes_0.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`switch_modes_translation1_1`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/switch_modes_1.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":0,"Runway_Time":5,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`switch_modes_translation1_2`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/switch_modes_2.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":2,"Runway_Time":3,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |

## 8. tick

`runway__funcs2-69406091a218f872` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:0cb8f24f0043303f340c](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/qcp/runway_funcs2.qcp.c)，出自 [QCP 翻译 runway_funcs2.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2/runway_funcs2.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| [`tick_translation1_0`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/tick_0.qcp.c) | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`tick_translation1_1`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/tick_1.qcp.c) | `{"ModeA":0,"ModeD":0,"W_A":1,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`tick_translation1_2`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/tick_2.qcp.c) | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`tick_translation1_3`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/tick_3.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`tick_translation1_4`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/tick_4.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":1,"Runway_Time":0,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`tick_translation1_5`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/tick_5.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`tick_translation1_6`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/tick_6.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`tick_translation1_7`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/tick_7.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":4,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |
| [`tick_translation1_8`](../../programs/runway__funcs2/variants/qcp_existing_0cb8f24f0043303f340c/tests/20261016-aggregate-entry/tick_8.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":0,"W_D":0,"Runway_Time":5,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) | [ERROR](../../results/runway__funcs2/tespec/current-executions.json) |

## 9. increment_Plane_Counter · 主变体

`runway__funcs2-96df7497df83039c` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../../arxiv/fulminate-cn/src/examples/runway/funcs1.h)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:15ab9261f3b027c78fe6](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/qcp/runway_snapshot.qcp.c)，出自 [QCP 翻译 runway_snapshot.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_snapshot/runway_snapshot.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| [`increment_Plane_Counter_translation2_0`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/increment_Plane_Counter_0.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`increment_Plane_Counter_translation2_1`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/increment_Plane_Counter_1.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":3,"Runway_Time":5,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`increment_Plane_Counter_translation2_2`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/increment_Plane_Counter_2.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":0,"Runway_Time":3,"Plane_Counter":1}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 10. reset_Plane_Counter · 主变体

`runway__funcs2-71335e6fd072e742` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../../arxiv/fulminate-cn/src/examples/runway/funcs1.h)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:15ab9261f3b027c78fe6](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/qcp/runway_snapshot.qcp.c)，出自 [QCP 翻译 runway_snapshot.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_snapshot/runway_snapshot.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| [`reset_Plane_Counter_translation2_0`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/reset_Plane_Counter_0.qcp.c) | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`reset_Plane_Counter_translation2_1`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/reset_Plane_Counter_1.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":1,"Runway_Time":5,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`reset_Plane_Counter_translation2_2`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/reset_Plane_Counter_2.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":3,"Runway_Time":3,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 11. increment_Runway_Time · 主变体

`runway__funcs2-5395baa9704baa2f` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:15ab9261f3b027c78fe6](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/qcp/runway_snapshot.qcp.c)，出自 [QCP 翻译 runway_snapshot.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_snapshot/runway_snapshot.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| [`increment_Runway_Time_translation2_0`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/increment_Runway_Time_0.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`increment_Runway_Time_translation2_1`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/increment_Runway_Time_1.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":2,"W_D":1,"Runway_Time":4,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`increment_Runway_Time_translation2_2`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/increment_Runway_Time_2.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":2,"Runway_Time":2,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 12. reset_Runway_Time · 主变体

`runway__funcs2-f36a8e917eb2df35` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:15ab9261f3b027c78fe6](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/qcp/runway_snapshot.qcp.c)，出自 [QCP 翻译 runway_snapshot.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_snapshot/runway_snapshot.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| [`reset_Runway_Time_translation2_0`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/reset_Runway_Time_0.qcp.c) | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`reset_Runway_Time_translation2_1`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/reset_Runway_Time_1.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":1,"Runway_Time":5,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`reset_Runway_Time_translation2_2`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/reset_Runway_Time_2.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":3,"Runway_Time":3,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 13. arrive · 主变体

`runway__funcs2-0f157c523379ac7f` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:15ab9261f3b027c78fe6](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/qcp/runway_snapshot.qcp.c)，出自 [QCP 翻译 runway_snapshot.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_snapshot/runway_snapshot.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| [`arrive_translation2_0`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/arrive_0.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`arrive_translation2_1`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/arrive_1.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":1,"Runway_Time":1,"Plane_Counter":1}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`arrive_translation2_2`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/arrive_2.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":3,"W_D":2,"Runway_Time":5,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 14. depart · 主变体

`runway__funcs2-a52ccaf9089a6ce7` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:15ab9261f3b027c78fe6](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/qcp/runway_snapshot.qcp.c)，出自 [QCP 翻译 runway_snapshot.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_snapshot/runway_snapshot.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| [`depart_translation2_0`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/depart_0.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`depart_translation2_1`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/depart_1.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":2,"Runway_Time":1,"Plane_Counter":1}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`depart_translation2_2`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/depart_2.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":2,"W_D":3,"Runway_Time":5,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 15. switch_modes · 主变体

`runway__funcs2-4dbfa08816b32ed3` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:15ab9261f3b027c78fe6](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/qcp/runway_snapshot.qcp.c)，出自 [QCP 翻译 runway_snapshot.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_snapshot/runway_snapshot.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| [`switch_modes_translation2_0`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/switch_modes_0.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`switch_modes_translation2_1`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/switch_modes_1.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":0,"Runway_Time":5,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`switch_modes_translation2_2`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/switch_modes_2.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":2,"Runway_Time":3,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 16. tick · 主变体

`runway__funcs2-e5e69b62507d20b4` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:15ab9261f3b027c78fe6](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/qcp/runway_snapshot.qcp.c)，出自 [QCP 翻译 runway_snapshot.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_snapshot/runway_snapshot.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| [`tick_translation2_0`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/tick_0.qcp.c) | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`tick_translation2_1`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/tick_1.qcp.c) | `{"ModeA":0,"ModeD":0,"W_A":1,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`tick_translation2_2`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/tick_2.qcp.c) | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`tick_translation2_3`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/tick_3.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`tick_translation2_4`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/tick_4.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":1,"Runway_Time":0,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`tick_translation2_5`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/tick_5.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`tick_translation2_6`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/tick_6.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`tick_translation2_7`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/tick_7.qcp.c) | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":4,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| [`tick_translation2_8`](../../programs/runway__funcs2/variants/qcp_existing_15ab9261f3b027c78fe6/tests/20261016-aggregate-entry/tick_8.qcp.c) | `{"ModeA":0,"ModeD":1,"W_A":0,"W_D":0,"Runway_Time":5,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 17. increment_Plane_Counter

`runway__funcs2-fe91304f8bc250ba` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../../arxiv/fulminate-cn/src/examples/runway/funcs1.h)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:2d535d29c019cf5f69db](../../programs/runway__funcs2/variants/qcp_existing_2d535d29c019cf5f69db/qcp/runway_funcs2_linear.qcp.c)，出自 [QCP 翻译 runway_funcs2_linear.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2_linear/runway_funcs2_linear.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `increment_Plane_Counter_translation3_0` | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `increment_Plane_Counter_translation3_1` | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":3,"Runway_Time":5,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `increment_Plane_Counter_translation3_2` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":0,"Runway_Time":3,"Plane_Counter":1}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 18. reset_Plane_Counter

`runway__funcs2-c0096ee5e205d106` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../../arxiv/fulminate-cn/src/examples/runway/funcs1.h)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:2d535d29c019cf5f69db](../../programs/runway__funcs2/variants/qcp_existing_2d535d29c019cf5f69db/qcp/runway_funcs2_linear.qcp.c)，出自 [QCP 翻译 runway_funcs2_linear.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2_linear/runway_funcs2_linear.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `reset_Plane_Counter_translation3_0` | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `reset_Plane_Counter_translation3_1` | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":1,"Runway_Time":5,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `reset_Plane_Counter_translation3_2` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":3,"Runway_Time":3,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 19. increment_Runway_Time

`runway__funcs2-c4c8707d328ae080` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:2d535d29c019cf5f69db](../../programs/runway__funcs2/variants/qcp_existing_2d535d29c019cf5f69db/qcp/runway_funcs2_linear.qcp.c)，出自 [QCP 翻译 runway_funcs2_linear.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2_linear/runway_funcs2_linear.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `increment_Runway_Time_translation3_0` | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `increment_Runway_Time_translation3_1` | `{"ModeA":0,"ModeD":1,"W_A":2,"W_D":1,"Runway_Time":4,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `increment_Runway_Time_translation3_2` | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":2,"Runway_Time":2,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 20. reset_Runway_Time

`runway__funcs2-0c71eb536693e8e8` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:2d535d29c019cf5f69db](../../programs/runway__funcs2/variants/qcp_existing_2d535d29c019cf5f69db/qcp/runway_funcs2_linear.qcp.c)，出自 [QCP 翻译 runway_funcs2_linear.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2_linear/runway_funcs2_linear.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `reset_Runway_Time_translation3_0` | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `reset_Runway_Time_translation3_1` | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":1,"Runway_Time":5,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `reset_Runway_Time_translation3_2` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":3,"Runway_Time":3,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 21. arrive

`runway__funcs2-cbc70483cd1186af` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:2d535d29c019cf5f69db](../../programs/runway__funcs2/variants/qcp_existing_2d535d29c019cf5f69db/qcp/runway_funcs2_linear.qcp.c)，出自 [QCP 翻译 runway_funcs2_linear.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2_linear/runway_funcs2_linear.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `arrive_translation3_0` | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `arrive_translation3_1` | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":1,"Runway_Time":1,"Plane_Counter":1}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `arrive_translation3_2` | `{"ModeA":1,"ModeD":0,"W_A":3,"W_D":2,"Runway_Time":5,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 22. depart

`runway__funcs2-0fbc64f2bb956022` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:2d535d29c019cf5f69db](../../programs/runway__funcs2/variants/qcp_existing_2d535d29c019cf5f69db/qcp/runway_funcs2_linear.qcp.c)，出自 [QCP 翻译 runway_funcs2_linear.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2_linear/runway_funcs2_linear.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `depart_translation3_0` | `{"ModeA":0,"ModeD":1,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `depart_translation3_1` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":2,"Runway_Time":1,"Plane_Counter":1}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `depart_translation3_2` | `{"ModeA":0,"ModeD":1,"W_A":2,"W_D":3,"Runway_Time":5,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 23. switch_modes

`runway__funcs2-2717358f853f9634` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:2d535d29c019cf5f69db](../../programs/runway__funcs2/variants/qcp_existing_2d535d29c019cf5f69db/qcp/runway_funcs2_linear.qcp.c)，出自 [QCP 翻译 runway_funcs2_linear.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2_linear/runway_funcs2_linear.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `switch_modes_translation3_0` | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `switch_modes_translation3_1` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":0,"Runway_Time":5,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `switch_modes_translation3_2` | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":2,"Runway_Time":3,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 24. tick

`runway__funcs2-9d07cd46825ace53` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:2d535d29c019cf5f69db](../../programs/runway__funcs2/variants/qcp_existing_2d535d29c019cf5f69db/qcp/runway_funcs2_linear.qcp.c)，出自 [QCP 翻译 runway_funcs2_linear.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2_linear/runway_funcs2_linear.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `tick_translation3_0` | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation3_1` | `{"ModeA":0,"ModeD":0,"W_A":1,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation3_2` | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation3_3` | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation3_4` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":1,"Runway_Time":0,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation3_5` | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation3_6` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation3_7` | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":4,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation3_8` | `{"ModeA":0,"ModeD":1,"W_A":0,"W_D":0,"Runway_Time":5,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 25. increment_Plane_Counter

`runway__funcs2-a8a49eb101359f81` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../../arxiv/fulminate-cn/src/examples/runway/funcs1.h)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:62db5030dd2d2bfc466e](../../programs/runway__funcs2/variants/qcp_existing_62db5030dd2d2bfc466e/qcp/call-binding-crash.qcp.c)，出自 [QCP 翻译 call-binding-crash.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2_linear/call-binding-crash.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `increment_Plane_Counter_translation4_0` | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `increment_Plane_Counter_translation4_1` | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":3,"Runway_Time":5,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `increment_Plane_Counter_translation4_2` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":0,"Runway_Time":3,"Plane_Counter":1}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 26. reset_Plane_Counter

`runway__funcs2-a4f1d752756c520a` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../../arxiv/fulminate-cn/src/examples/runway/funcs1.h)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:62db5030dd2d2bfc466e](../../programs/runway__funcs2/variants/qcp_existing_62db5030dd2d2bfc466e/qcp/call-binding-crash.qcp.c)，出自 [QCP 翻译 call-binding-crash.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2_linear/call-binding-crash.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `reset_Plane_Counter_translation4_0` | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `reset_Plane_Counter_translation4_1` | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":1,"Runway_Time":5,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `reset_Plane_Counter_translation4_2` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":3,"Runway_Time":3,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 27. increment_Runway_Time

`runway__funcs2-e62f42f93cfc146a` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:62db5030dd2d2bfc466e](../../programs/runway__funcs2/variants/qcp_existing_62db5030dd2d2bfc466e/qcp/call-binding-crash.qcp.c)，出自 [QCP 翻译 call-binding-crash.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2_linear/call-binding-crash.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `increment_Runway_Time_translation4_0` | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `increment_Runway_Time_translation4_1` | `{"ModeA":0,"ModeD":1,"W_A":2,"W_D":1,"Runway_Time":4,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `increment_Runway_Time_translation4_2` | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":2,"Runway_Time":2,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 28. reset_Runway_Time

`runway__funcs2-8362cdeb5913180b` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:62db5030dd2d2bfc466e](../../programs/runway__funcs2/variants/qcp_existing_62db5030dd2d2bfc466e/qcp/call-binding-crash.qcp.c)，出自 [QCP 翻译 call-binding-crash.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2_linear/call-binding-crash.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `reset_Runway_Time_translation4_0` | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `reset_Runway_Time_translation4_1` | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":1,"Runway_Time":5,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `reset_Runway_Time_translation4_2` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":3,"Runway_Time":3,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 29. arrive

`runway__funcs2-fc7ec34c3685d07e` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:62db5030dd2d2bfc466e](../../programs/runway__funcs2/variants/qcp_existing_62db5030dd2d2bfc466e/qcp/call-binding-crash.qcp.c)，出自 [QCP 翻译 call-binding-crash.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2_linear/call-binding-crash.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `arrive_translation4_0` | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `arrive_translation4_1` | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":1,"Runway_Time":1,"Plane_Counter":1}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `arrive_translation4_2` | `{"ModeA":1,"ModeD":0,"W_A":3,"W_D":2,"Runway_Time":5,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 30. depart

`runway__funcs2-7517d3d3156da93d` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:62db5030dd2d2bfc466e](../../programs/runway__funcs2/variants/qcp_existing_62db5030dd2d2bfc466e/qcp/call-binding-crash.qcp.c)，出自 [QCP 翻译 call-binding-crash.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2_linear/call-binding-crash.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `depart_translation4_0` | `{"ModeA":0,"ModeD":1,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `depart_translation4_1` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":2,"Runway_Time":1,"Plane_Counter":1}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `depart_translation4_2` | `{"ModeA":0,"ModeD":1,"W_A":2,"W_D":3,"Runway_Time":5,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 31. switch_modes

`runway__funcs2-24c97388233db1fd` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:62db5030dd2d2bfc466e](../../programs/runway__funcs2/variants/qcp_existing_62db5030dd2d2bfc466e/qcp/call-binding-crash.qcp.c)，出自 [QCP 翻译 call-binding-crash.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2_linear/call-binding-crash.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `switch_modes_translation4_0` | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `switch_modes_translation4_1` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":0,"Runway_Time":5,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `switch_modes_translation4_2` | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":2,"Runway_Time":3,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 32. tick

`runway__funcs2-6f5dbfd9903dbc8c` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:62db5030dd2d2bfc466e](../../programs/runway__funcs2/variants/qcp_existing_62db5030dd2d2bfc466e/qcp/call-binding-crash.qcp.c)，出自 [QCP 翻译 call-binding-crash.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_funcs2_linear/call-binding-crash.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `tick_translation4_0` | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation4_1` | `{"ModeA":0,"ModeD":0,"W_A":1,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation4_2` | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation4_3` | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation4_4` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":1,"Runway_Time":0,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation4_5` | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation4_6` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation4_7` | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":4,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation4_8` | `{"ModeA":0,"ModeD":1,"W_A":0,"W_D":0,"Runway_Time":5,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 33. increment_Plane_Counter

`runway__funcs2-7a5d00407712cf86` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../../arxiv/fulminate-cn/src/examples/runway/funcs1.h)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:d511787d57ee285fba92](../../programs/runway__funcs2/variants/qcp_existing_d511787d57ee285fba92/qcp/runway_inline.qcp.c)，出自 [QCP 翻译 runway_inline.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_inline/runway_inline.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `increment_Plane_Counter_translation5_0` | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `increment_Plane_Counter_translation5_1` | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":3,"Runway_Time":5,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `increment_Plane_Counter_translation5_2` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":0,"Runway_Time":3,"Plane_Counter":1}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 34. reset_Plane_Counter

`runway__funcs2-a840adc68c63665a` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../../arxiv/fulminate-cn/src/examples/runway/funcs1.h)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:d511787d57ee285fba92](../../programs/runway__funcs2/variants/qcp_existing_d511787d57ee285fba92/qcp/runway_inline.qcp.c)，出自 [QCP 翻译 runway_inline.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_inline/runway_inline.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `reset_Plane_Counter_translation5_0` | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `reset_Plane_Counter_translation5_1` | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":1,"Runway_Time":5,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `reset_Plane_Counter_translation5_2` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":3,"Runway_Time":3,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 35. increment_Runway_Time

`runway__funcs2-19944c9abf16f62e` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:d511787d57ee285fba92](../../programs/runway__funcs2/variants/qcp_existing_d511787d57ee285fba92/qcp/runway_inline.qcp.c)，出自 [QCP 翻译 runway_inline.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_inline/runway_inline.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `increment_Runway_Time_translation5_0` | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `increment_Runway_Time_translation5_1` | `{"ModeA":0,"ModeD":1,"W_A":2,"W_D":1,"Runway_Time":4,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `increment_Runway_Time_translation5_2` | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":2,"Runway_Time":2,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 36. reset_Runway_Time

`runway__funcs2-46a0d8c0a3f07107` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:d511787d57ee285fba92](../../programs/runway__funcs2/variants/qcp_existing_d511787d57ee285fba92/qcp/runway_inline.qcp.c)，出自 [QCP 翻译 runway_inline.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_inline/runway_inline.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `reset_Runway_Time_translation5_0` | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `reset_Runway_Time_translation5_1` | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":1,"Runway_Time":5,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `reset_Runway_Time_translation5_2` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":3,"Runway_Time":3,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 37. arrive

`runway__funcs2-12aec12216186b42` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:d511787d57ee285fba92](../../programs/runway__funcs2/variants/qcp_existing_d511787d57ee285fba92/qcp/runway_inline.qcp.c)，出自 [QCP 翻译 runway_inline.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_inline/runway_inline.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `arrive_translation5_0` | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `arrive_translation5_1` | `{"ModeA":1,"ModeD":0,"W_A":2,"W_D":1,"Runway_Time":1,"Plane_Counter":1}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `arrive_translation5_2` | `{"ModeA":1,"ModeD":0,"W_A":3,"W_D":2,"Runway_Time":5,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 38. depart

`runway__funcs2-cd4fb568a9e1b49c` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:d511787d57ee285fba92](../../programs/runway__funcs2/variants/qcp_existing_d511787d57ee285fba92/qcp/runway_inline.qcp.c)，出自 [QCP 翻译 runway_inline.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_inline/runway_inline.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `depart_translation5_0` | `{"ModeA":0,"ModeD":1,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `depart_translation5_1` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":2,"Runway_Time":1,"Plane_Counter":1}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `depart_translation5_2` | `{"ModeA":0,"ModeD":1,"W_A":2,"W_D":3,"Runway_Time":5,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 39. switch_modes

`runway__funcs2-c40818b3b6f4e7d5` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:d511787d57ee285fba92](../../programs/runway__funcs2/variants/qcp_existing_d511787d57ee285fba92/qcp/runway_inline.qcp.c)，出自 [QCP 翻译 runway_inline.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_inline/runway_inline.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `switch_modes_translation5_0` | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `switch_modes_translation5_1` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":0,"Runway_Time":5,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `switch_modes_translation5_2` | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":2,"Runway_Time":3,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |

## 40. tick

`runway__funcs2-57bc58837b955a22` · `source_reviewed`

- CN [cn_original:runway__funcs2](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，[规约声明](../../programs/runway__funcs2/variants/cn_original_runway__funcs2/cn/funcs2.c)，出自 [CN 示例 funcs2.c](../../../arxiv/fulminate-cn/src/examples/runway/funcs2.c)
- QCP [qcp_existing:d511787d57ee285fba92](../../programs/runway__funcs2/variants/qcp_existing_d511787d57ee285fba92/qcp/runway_inline.qcp.c)，出自 [QCP 翻译 runway_inline.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runway_inline/runway_inline.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `tick_translation5_0` | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation5_1` | `{"ModeA":0,"ModeD":0,"W_A":1,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation5_2` | `{"ModeA":0,"ModeD":0,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation5_3` | `{"ModeA":1,"ModeD":0,"W_A":1,"W_D":1,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation5_4` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":1,"Runway_Time":0,"Plane_Counter":2}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation5_5` | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":1,"Runway_Time":0,"Plane_Counter":3}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation5_6` | `{"ModeA":0,"ModeD":1,"W_A":1,"W_D":0,"Runway_Time":0,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation5_7` | `{"ModeA":1,"ModeD":0,"W_A":0,"W_D":0,"Runway_Time":4,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
| `tick_translation5_8` | `{"ModeA":0,"ModeD":1,"W_A":0,"W_D":0,"Runway_Time":5,"Plane_Counter":0}` | PASS | [PASS](../../results/runway__funcs2/fulminate/results.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) | [PASS](../../results/runway__funcs2/tespec/current-executions.json) |
