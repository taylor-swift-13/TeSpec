# CN–QCP 配对实验的 Auto 重放

[逐题目录](../README.md) · [逐输入判定](../cn-qcp/cases.csv) · [批次摘要](auto.json)

共 45 组、1,561 行 CN 配对，去重后 1,528 个 QCP 输入。每个输入分别执行 inline、modular。按实际状态与对应策略预期一致计分，CRASH 还要核对故障码和原始诊断。

本轮 3,056/3,056 次符合预期（100.00%），45/45 组全部符合预期。判定分布为 CRASH 76 次、FAIL 799 次、PASS 2,181 次。

执行器报告执行结束 2,992 次。另外 64 次提前停止，其中 CRASH 58 次、FAIL 6 次。调用前置条件反例和运行故障都可能使执行提前结束。

使用 sac `ab19df9ce1b1`。modular 补做 262 次[调用边界复核](../../docs/auto.md#调用边界复核)，其中 1 次找到合约反例。复核不计入输入总数。结果只覆盖给定绑定和各策略的检查范围，不能据此推断所有输入都满足规约。

| 统计范围 | 符合预期 | ERROR | UNKNOWN | 其他不符 |
| --- | ---: | ---: | ---: | ---: |
| 历史分组汇总 | 2,968/3,056 | 60 | 27 | 1 |
| 改前本机重放 | 2,867/3,056 | 117 | 71 | 1 |
| 本轮 Auto | 3,056/3,056 | 0 | 0 | 0 |
| inline | 1,528/1,528 | 0 | 0 | 0 |
| modular | 1,528/1,528 | 0 | 0 | 0 |

历史汇总有 38/45 组全部符合预期。本轮恢复 88 次，新增不符 0 次。历史列核对各组 latest_results 中的 Auto 计数和异常清单。历史补跑缺少的成功明细不作推断。

- 历史不符的 60 次 ERROR，本轮为 PASS 60 次。
- 历史不符的 1 次 PASS，本轮为 FAIL 1 次。
- 历史不符的 27 次 UNKNOWN，本轮为 FAIL 15 次、PASS 12 次。

改前按相同计划在本机重放，33/45 组全部符合预期，执行器报告执行结束 2,871 次。历史异常中已有 4 次符合预期。相对本机改前，恢复 189 次，新增不符 0 次。改前保留旧路径、布局和运行环境兼容性导致的失败。

Fulminate 沿用归档，1,548/1,561 行符合预期。配对行保留原始 RUNTIME_FAILURE，按预期 FAIL 计分。主程序全称验证、ITP 和历史成本单列，不计入本轮。

## 分组对比

点击题名查看程序和出处，点击本轮计数查看逐次回执。各列显示符合预期次数。

| 组 | 执行数 | 历史 | 改前 | 本轮 | inline | modular |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Dbl_Linked_List__singleton](../programs/Dbl_Linked_List__singleton/README.md) | 14 | 14 | 14 | [14](Dbl_Linked_List__singleton/auto.json) | 7 | 7 |
| [abs](../programs/abs/README.md) | 114 | 114 | 114 | [114](abs/auto.json) | 57 | 57 |
| [abs_mem](../programs/abs_mem/README.md) | 14 | 14 | 14 | [14](abs_mem/auto.json) | 7 | 7 |
| [abs_mem_struct](../programs/abs_mem_struct/README.md) | 14 | 14 | 14 | [14](abs_mem_struct/auto.json) | 7 | 7 |
| [add](../programs/add/README.md) | 220 | 220 | 220 | [220](add/auto.json) | 110 | 110 |
| [add_read](../programs/add_read/README.md) | 16 | 16 | 16 | [16](add_read/auto.json) | 8 | 8 |
| [add_two_array](../programs/add_two_array/README.md) | 16 | 16 | 16 | [16](add_two_array/auto.json) | 8 | 8 |
| [array_load](../programs/array_load/README.md) | 134 | 127 | 127 | [134](array_load/auto.json) | 67 | 67 |
| [const_example](../programs/const_example/README.md) | 14 | 14 | 14 | [14](const_example/auto.json) | 7 | 7 |
| [const_example_lessgood](../programs/const_example_lessgood/README.md) | 2 | 2 | 2 | [2](const_example_lessgood/auto.json) | 1 | 1 |
| [dll_add](../programs/dll_add/README.md) | 24 | 24 | 14 | [24](dll_add/auto.json) | 12 | 12 |
| [dll_remove](../programs/dll_remove/README.md) | 18 | 18 | 0 | [18](dll_remove/auto.json) | 9 | 9 |
| [example_let](../programs/example_let/README.md) | 272 | 272 | 272 | [272](example_let/auto.json) | 136 | 136 |
| [incr](../programs/incr/README.md) | 206 | 206 | 206 | [206](incr/auto.json) | 103 | 103 |
| [incr_first](../programs/incr_first/README.md) | 32 | 32 | 32 | [32](incr_first/auto.json) | 16 | 16 |
| [incr_two](../programs/incr_two/README.md) | 80 | 76 | 76 | [80](incr_two/auto.json) | 40 | 40 |
| [init_array](../programs/init_array/README.md) | 36 | 36 | 24 | [36](init_array/auto.json) | 18 | 18 |
| [init_point](../programs/init_point/README.md) | 12 | 12 | 12 | [12](init_point/auto.json) | 6 | 6 |
| [list_all](../programs/list_all/README.md) | 188 | 179 | 172 | [188](list_all/auto.json) | 94 | 94 |
| [mergesort](../programs/mergesort/README.md) | 34 | 31 | 22 | [34](mergesort/auto.json) | 17 | 17 |
| [quadruple](../programs/quadruple/README.md) | 240 | 240 | 240 | [240](quadruple/auto.json) | 120 | 120 |
| [queue_all](../programs/queue_all/README.md) | 68 | 68 | 24 | [68](queue_all/auto.json) | 34 | 34 |
| [read](../programs/read/README.md) | 122 | 122 | 122 | [122](read/auto.json) | 61 | 61 |
| [ref](../programs/ref/README.md) | 48 | 48 | 48 | [48](ref/auto.json) | 24 | 24 |
| [ref_greater](../programs/ref_greater/README.md) | 60 | 60 | 60 | [60](ref_greater/auto.json) | 30 | 30 |
| [runtime-extras__bad_free](../programs/runtime-extras__bad_free/README.md) | 16 | 16 | 16 | [16](runtime-extras__bad_free/auto.json) | 8 | 8 |
| [runtime-extras__double_free](../programs/runtime-extras__double_free/README.md) | 28 | 24 | 24 | [28](runtime-extras__double_free/auto.json) | 14 | 14 |
| [runtime-extras__down_malloc_up_free](../programs/runtime-extras__down_malloc_up_free/README.md) | 56 | 56 | 56 | [56](runtime-extras__down_malloc_up_free/auto.json) | 28 | 28 |
| [runtime-extras__leaky](../programs/runtime-extras__leaky/README.md) | 14 | 13 | 13 | [14](runtime-extras__leaky/auto.json) | 7 | 7 |
| [runtime-extras__leaky_main](../programs/runtime-extras__leaky_main/README.md) | 14 | 14 | 14 | [14](runtime-extras__leaky_main/auto.json) | 7 | 7 |
| [runtime-extras__return_owned_local](../programs/runtime-extras__return_owned_local/README.md) | 26 | 26 | 25 | [26](runtime-extras__return_owned_local/auto.json) | 13 | 13 |
| [runtime-extras__same_func_malloc_free](../programs/runtime-extras__same_func_malloc_free/README.md) | 42 | 42 | 42 | [42](runtime-extras__same_func_malloc_free/auto.json) | 21 | 21 |
| [runtime-extras__up_malloc_down_free](../programs/runtime-extras__up_malloc_down_free/README.md) | 28 | 28 | 28 | [28](runtime-extras__up_malloc_down_free/auto.json) | 14 | 14 |
| [runway__funcs2](../programs/runway__funcs2/README.md) | 300 | 240 | 240 | [300](runway__funcs2/auto.json) | 150 | 150 |
| [slf17_get_and_free](../programs/slf17_get_and_free/README.md) | 24 | 24 | 24 | [24](slf17_get_and_free/auto.json) | 12 | 12 |
| [slf18_two_dice](../programs/slf18_two_dice/README.md) | 28 | 28 | 28 | [28](slf18_two_dice/auto.json) | 14 | 14 |
| [slf3_basic_inplace_double](../programs/slf3_basic_inplace_double/README.md) | 104 | 104 | 104 | [104](slf3_basic_inplace_double/auto.json) | 52 | 52 |
| [slf_quadruple_mem](../programs/slf_quadruple_mem/README.md) | 14 | 14 | 14 | [14](slf_quadruple_mem/auto.json) | 7 | 7 |
| [slf_sized_stack](../programs/slf_sized_stack/README.md) | 94 | 94 | 94 | [94](slf_sized_stack/auto.json) | 47 | 47 |
| [succ_using_incr](../programs/succ_using_incr/README.md) | 38 | 38 | 38 | [38](succ_using_incr/auto.json) | 19 | 19 |
| [swap](../programs/swap/README.md) | 20 | 20 | 20 | [20](swap/auto.json) | 10 | 10 |
| [swap_array](../programs/swap_array/README.md) | 40 | 40 | 40 | [40](swap_array/auto.json) | 20 | 20 |
| [transfer](../programs/transfer/README.md) | 32 | 32 | 32 | [32](transfer/auto.json) | 16 | 16 |
| [transpose](../programs/transpose/README.md) | 48 | 48 | 48 | [48](transpose/auto.json) | 24 | 24 |
| [zero](../programs/zero/README.md) | 92 | 92 | 92 | [92](zero/auto.json) | 46 | 46 |
