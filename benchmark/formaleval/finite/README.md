# 同一批题面输入上的两项实验

[逐输入对照](comparison.csv) · [分层计数](summary.json) · [执行器版本](engine.json) · [原始任务与绑定](../results.jsonl) · [原始配对审查](../../comparison/README.md)

两项实验沿用 [FormalEval 的 147 题](../README.md)。题面、C 实参、堆、逻辑绑定及 CN 配对不变。原版数据来自同一份归档。只有 modular 执行实验需要 C 函数体。题面答案只进入声明实验中专门询问该答案的查询。

## 声明能否接受题面输入和答案

[公共接口](public.jsonl)记录 `query=contract` 的逐条结果。[数学命题](atoms.jsonl)、[证明脚本](proofs.jsonl)、[去掉有限覆盖的查询](imports.jsonl)和[完整查询](queries.jsonl)记录独立的批量证明实验。二者使用相同绑定和相同的剩余约束求解器。

| 范围 | 入口判定 / 364 | 指定答案被允许 / 171 |
| --- | ---: | ---: |
| 直接求解 | 30 | 0 |
| 原版，目标模块的计算与必要条件 | 89 | 22 |
| 原版，再处理整数区间 | 150 | 49 |
| 新版，按顺序加载直接导入，保留简单区间 | 204 | 66 |
| 新版，再用有限覆盖 | 257 | 98 |
| 正式接口，20 秒证明预算，首轮 | 249 | 94 |
| 同一预算，串行复核所有超时作业 | 253 | 98 |

批量证明使用题库对应的数学库，每次编译上限 65 秒，另用 `coqchk` 复核 129 份证明。773 次命题检查中，351 次直接证明，4 次证明否定，208 次由简单区间解决，88 次由有限覆盖解决，122 次未闭合。消融只撤回最后 88 个证明，固定所有其他命题、输入和题面答案，重新求解整个规约。原版到新版的比较还包括入口检查只验证 Require 中用到的符号。

最终批量实验在 99 题上判定 257 个入口，其中 253 个允许，4 个排除。36 题的 98 个指定答案满足规约。证明一个答案可行时，其他答案仍可能可行。四个排除项仍是原有题面使用 `&&`、数学定义要求 `and` 的冲突。此次没有新增已确认的题意错误。其余 3 个题面输入缺少浮点数组绑定，未进入 364 个入口的分母。

| 首个未决原因 | 入口 | 答案 |
| --- | ---: | ---: |
| 未能计算的函数应用 | 30 | 57 |
| 嵌套列表绑定 | 28 | 8 |
| 缺少定义模块或导入过晚 | 20 | 0 |
| 其他不支持的项或表达式 | 28 | 7 |
| 量词展开预算 | 1 | 1 |
| 合计 | 107 | 73 |

正式接口以每份声明为单位，在作业的 Coq 加载路径中编译本地定义，发现证明后从头核对命题和假设。每个作业共享 20 秒，首轮四个并行进程。六份作业发生超时，全部串行重跑一次，复核列保留重跑结果。首轮与批量证明差 8 个入口、4 个答案，复核后仍差 4 个入口。结果表中 `*_old`、`*_imports`、`*_new` 是三组批量结果。`*_public` 是正式接口首轮，`*_retry` 只记录重跑项。

## 对没有显式循环不变式的程序做 modular 检查

[正反例执行证据](modular.jsonl)保留各阶段结论、返回检查、循环记录及报告摘要。367 个原始输入中，20 个原有通过项全部保留，44 个原先缺不变式的输入通过。合计 64 个通过、300 个未决、3 个绑定不支持。原版的 126 个缺不变式输入中，剩余 56 个有待证 VC，13 个缺调用权限，3 个缺读权限，7 个没有可用入口，3 个到达循环上限。独立导入原库证明标注能解决其中 20 个，新规则覆盖这 20 个并多解决 24 个。

| 检出人为加入的矛盾，输入 / 题 | 全部 273 / 110 | 函数体词元一致的 209 / 82 |
| --- | ---: | ---: |
| 原版 modular | 19 / 7 | 19 / 7 |
| 新版 modular | 53 / 26 | 43 / 18 |
| 原版 inline | 51 / 23 | 42 / 17 |
| Fulminate | 80 / 35 | 47 / 19 |
| 新版 modular 与 Fulminate 共同检出 | 40 / 19 | 35 / 14 |

只在原始目标通过、全部返回检查有效、改动后的目标后件有明确反例时计数。105 个改动版本失败，符合该标准的 53 个，全部通过其余阶段。其余 168 个改动版本未决。检测人为矛盾衡量检查能否触及目标后件。原始题意和规约之间的冲突另计。inline 和 Fulminate 使用原配对实验的记录，本轮未重跑。

## 复现

按[原始实验说明](../README.md)设置 `F`、`EXE` 和 `RT`。前三条 Python 命令只检查规约。后续两条运行目标程序，最后一条核对并导出新数据。已有归档只需执行末尾的离线检查。

```sh
D=$(mktemp -d)
python3 tools/benchmark/formaleval_qcp.py "$D/qcp" --root "$F" --binary "$EXE" --runtime "$RT" --jobs 8 --modes entry
python3 tools/benchmark/formaleval_observations.py "$D/qcp" "$D/finite" --root "$F" --runtime "$RT" --closure --jobs 4
python3 tools/benchmark/formaleval_jobs.py "$D" --root "$F" --runtime "$RT" --binary "$EXE" --jobs 4
python3 tools/benchmark/formaleval_qcp.py "$D/qcp" --root "$F" --binary "$EXE" --runtime "$RT" --resume --jobs 8 --modes modular
python3 tools/benchmark/formaleval_controls.py "$D/qcp" "$D/neg" --root "$F" --binary "$EXE" --runtime "$RT" --jobs 8 --modes modular
python3 tools/benchmark/finite_study.py --batch "$D" --root "$F" --binary "$EXE" --out "$D/export"
python3 -I -S tools/benchmark/finite_study.py
```

离线检查核对输入、符号、证明摘要和计数。重新编译和内核检查需要外部数学库。`summary.json` 中三元组依次给出输入数、至少命中一个输入的题数、所有输入都命中的题数。
