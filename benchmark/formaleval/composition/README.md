# 跨调用资源组合实验

[逐输入对照](comparison.csv) · [统计](summary.json) · [上轮基线](../guided/README.md) · [执行器](engine.json) · [398 条回归](../../../regression/qcp-398/composition/README.md)

## 147 题的原始规约

固定 [367 个输入](../results.jsonl)。两种执行策略均检查调用与断言。完整通过要求入口成立、执行结束、返回和其他选定义务全部通过。三个双精度数组输入无法编码，仍计入分母。

| 策略 | PASS | FAIL | INVALID | UNKNOWN | 不支持绑定 | 完成执行 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 上轮 inline | 116 | 0 | 0 | 248 | 3 | 267 |
| 上轮 modular | 225 | 0 | 0 | 139 | 3 | 267 |
| 本轮 inline | 126 | 0 | 5 | 233 | 3 | 319 |
| 本轮 modular | 258 | 0 | 5 | 101 | 3 | 303 |

## 追踪原有 139 个 modular 未决输入

按上一轮的首个阻塞原因分组，保留所有输入。执行完成和后置条件通过分别计数。仅在执行完成后才将后置条件记为通过。

| 原因 | 输入 | 执行完成 | Ensure 通过 | PASS | FAIL | INVALID | UNKNOWN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 入口 | 47 | 18 | 8 | 8 | 0 | 5 | 34 |
| 调用权限 | 42 | 21 | 1 | 1 | 0 | 0 | 41 |
| 剩余 VC | 42 | 39 | 27 | 27 | 0 | 0 | 15 |
| 循环上限 | 8 | 0 | 0 | 0 | 0 | 0 | 8 |

其中 36 个转为通过，5 个固定输入经否证原始 Require 确认为无效，98 个仍未决。另有 3 个旧版通过的输入本轮未决。两种策略的全部退步按原预算逐输入[单独复测](review.csv)。inline 的 1 个和 modular 的 1 个恢复通过，另有 2 个 modular 返回条件仍未闭合。复测不覆盖主表。

[modular 记录](modular.jsonl)和 [inline 记录](inline.jsonl)包含原始与变异判定、入口证明摘要、调用计数、未闭合 VC 的类别以及批量证明中的逐目标回执。在 modular 通过的输入中，145 个发生了 441 次符号调用。86 个输入使用了类型化单元匹配。5 个输入有调用保留了多个后继，共 55 次这样的调用。计数只核对后继覆盖，不能证明分离蕴涵。

从原有 42 个调用权限问题看，8 个仍受权限阻塞，13 个在入口证明后重放超时，21 个到达出口。后者只有一个通过了全部检查。20 个仍有验证条件的输入说明，找到被调函数所需资源后，调用方还要证明所有合法返回都满足后续约束。

原规约的 45 个 modular 证明未决输入共留下 223 条返回或调用义务，其中 181 条的原始证明批次超时，25 条所在批次完成但该目标未闭合，17 条未找到适用的证明策略。超时按受影响的义务数统计，同一批的多条义务共享一次超时。`modular_diagnostics` 保留每个输入的分类。

入口与完整执行分开统计。[单独查询入口](entry.jsonl)得到 347 个通过、7 个排除、10 个未决和 3 个不支持绑定。与[上轮](../guided/README.md)相比，有一个嵌套列表绑定从通过变为未决。执行检查能直接否证 5 个原始入口，另两个涉及额外的终止零单元。将 128 个完整 inline 观测重新放回规约、对所有合法绑定检查，得到 [104 个通过、24 个未决](observations.jsonl)。

### 本轮 modular 未决原因

| 当前阶段 | 输入 |
| --- | ---: |
| 返回 VC | 42 |
| 入口证明后重放超时 | 25 |
| 入口关系未闭合 | 11 |
| 循环达到展开上限 | 11 |
| 调用权限 | 9 |
| 调用残余与返回 VC | 3 |

## 与 Fulminate 的同输入对照

每格为输入数 / 至少命中一次的题数。将原后置条件与恒假条件合取。只有原始检查通过且变异后的返回检查确被反驳才计一次。严格口径还要求变异检查的其余阶段均通过。110 题签名相同，82 题的目标及本地辅助函数代码词元也相同。外部实现、宏和规约可能不同。

| 系统 | 签名一致 | 程序体一致 | 其中指针返回 |
| --- | ---: | ---: | ---: |
| 总数 | 273 / 110 | 209 / 82 | 85 / 40 |
| Fulminate 原版 | 80 / 35 | 47 / 19 | 1 / 1 |
| Fulminate 加辅助 | 143 / 55 | 107 / 37 | 1 / 1 |
| 上轮 inline | 90 / 39 | 53 / 22 | 1 / 1 |
| 本轮 inline | 101 / 43 | 59 / 24 | 1 / 1 |
| 上轮 modular | 189 / 77 | 143 / 56 | 41 / 20 |
| 本轮 modular | 212 / 84 | 157 / 60 | 49 / 22 |
| 本轮 inline 严格 | 91 / 40 | 53 / 22 | 1 / 1 |
| 本轮 modular 严格 | 212 / 84 | 157 / 60 | 49 / 22 |
| 本轮 modular 和辅助配置都检出 | 130 / 52 | 98 / 35 | 1 / 1 |

在 209 个程序体一致的输入中，59 个只有 modular 检出，9 个只有辅助配置检出。再限制到对应 CN 配置能同时生成原始与变异二进制的输入，得到下表。

| CN 配置 | 可生成两份程序 | Fulminate 检出 | inline 检出 | modular 检出 |
| --- | ---: | ---: | ---: | ---: |
| 原版 | 49 | 47 | 48 | 48 |
| 加辅助 | 121 | 107 | 56 | 106 |

辅助配置无法生成两份二进制的输入中，modular 仍检出 51 个，其中 48 个遇到链接失败、3 个遇到编译失败。能够编译并链接的子集上，两者只差 1 个检出。总体差异主要来自跨越缺失实现的调用。

[CN 重跑摘要](cn.csv)与[工具链](../runtime/README.md)绑定。辅助配置补齐能唯一推断的逻辑参数并修复生成代码的编译问题。两个系统使用各自的规约。modular 可以依靠被调函数契约继续，Fulminate 需要可运行的程序。上表度量检查覆盖，注入的矛盾不计作真实缺陷。

## 复现

从仓库根目录执行 `python3 -I -S tools/benchmark/composition_study.py`，只用标准库即可核对归档。以下为重新测量的命令。`B` 为新目录，`F` 为[配套 FormalEval 检出](../README.md)，`EXE` 为[同源执行器](engine.json)，`RT` 为已编译 QCIP 运行库。`RECEIPT` 为[配套 CN 工具链回执](../runtime/README.md)。需保留原始目录供导入器检查。最后一条命令会写入这轮归档。

本轮四批执行作业有时间重叠。原规约和 398 条回归使用 `--schedule-from` 指向上一轮的原始运行目录，先调度耗时较长的任务。该选项仅读取耗时，首次复现可省略。并发和调度顺序可能影响超时。

```sh
mkdir -p "$B/fe" "$B/reg" "$B/cn-run-data"
python3 tools/benchmark/formaleval_qcp.py "$B/fe/qcp" --root "$F" --binary "$EXE" --runtime "$RT" --jobs 5
python3 tools/benchmark/formaleval_controls.py "$B/fe/qcp" "$B/fe/neg" --root "$F" --binary "$EXE" --runtime "$RT" --jobs 2
python3 tools/benchmark/guided_study.py --observations "$B/fe"
C="$B/cn-run-data"
python3 tools/benchmark/formaleval_cn.py "$C/cn" --root "$F" --receipt "$RECEIPT" --jobs 3
python3 tools/benchmark/formaleval_repair.py "$C/cn" "$C/repaired" --receipt "$RECEIPT" --jobs 2
python3 tools/benchmark/formaleval_ghost.py "$C/cn" "$C/ghost" --root "$F" --receipt "$RECEIPT" --jobs 2
python3 tools/benchmark/formaleval_runtime.py "$C" "$C/runtime.jsonl" --root "$F" --receipt "$RECEIPT"
python3 tools/qcp_regression.py --fixed --execution modular --binary "$EXE" --runtime "$RT" --jobs 4 --output "$B/reg/modular"
python3 tools/qcp_regression.py --fixed --execution inline --binary "$EXE" --runtime "$RT" --jobs 2 --output "$B/reg/inline"
python3 tools/benchmark/finite_regression.py --recheck "$B/reg" --binary "$EXE" --runtime "$RT"
python3 tools/benchmark/composition_study.py --review "$B/fe"
python3 tools/benchmark/composition_study.py --review-fixed --runtime "$RT" --batch "$B" --binary "$EXE" --root "$F"
```
