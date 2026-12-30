# 执行引导的规约实例化

[逐输入对照](comparison.csv) · [分层计数](summary.json) · [执行器](engine.json) · [上轮结果](../finite/README.md) · [398 条独立回归](../../../regression/qcp-398/guided/README.md)

## 能否检出人为加入的矛盾

147 题中，110 题有签名一致的 CN 版本。其中 82 题的目标和本地辅助函数的代码词元也相同。每格给出检出的输入数 / 题数，指针列取自这 82 题。

| 系统 | 全部配对 | 代码词元一致 | 其中指针返回 |
| --- | ---: | ---: | ---: |
| 总数 | 273 / 110 | 209 / 82 | 85 / 40 |
| Fulminate 原版 | 80 / 35 | 47 / 19 | 1 / 1 |
| Fulminate 加辅助 | 143 / 55 | 107 / 37 | 1 / 1 |
| 此前 inline | 51 / 23 | 42 / 17 | 0 / 0 |
| 本轮 inline | 90 / 39 | 53 / 22 | 1 / 1 |
| 此前 modular | 53 / 26 | 43 / 18 | 1 / 1 |
| 本轮 modular | 189 / 77 | 143 / 56 | 41 / 20 |
| 本轮 modular 与辅助配置共同检出 | 128 / 51 | 98 / 35 | 1 / 1 |
| 本轮 inline，严格口径 | 80 / 36 | 47 / 20 | 1 / 1 |
| 本轮 modular，严格口径 | 189 / 77 | 143 / 56 | 41 / 20 |

在代码词元一致的输入中，45 个仅由本轮 modular 检出，9 个仅由辅助配置检出。上轮 modular 检出的 43 个输入中，本轮仍检出 43 个。这个实验度量运行时检查覆盖率，不能把人为矛盾计作真实缺陷。

## 哪些阶段取得了进展

用上轮 modular 的首个阻塞原因预先划出三组输入，彼此不重叠。表中各列独立计数。入口已有证明时，程序重放仍可能超时。执行完成后还有安全、断言、调用和返回检查。`Ensure` 列要求执行完成且后置条件通过。

| 原阻塞原因 | 输入 | 入口证明 | 显式堆匹配 | 入口 SAT | 执行完成 | Ensure | 原规约通过 | 检出矛盾 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 声明允许但未能建立执行入口 | 63 | 63 | 63 | 63 | 44 | 29 | 29 | 29 |
| 调用权限不足 | 62 | 62 | 61 | 61 | 53 | 45 | 45 | 45 |
| 指针返回仍有待证义务 | 29 | 28 | 28 | 29 | 29 | 26 | 23 | 22 |

- 入口组全部启动。余下 34 个未决输入中，18 个在后续调用缺少权限，15 个留下验证条件，1 个达到循环上限。
- 调用组仍有 8 个缺少权限，8 个留下验证条件，1 个在入口已获证明后重放超时。
- 指针返回组有 3 个返回义务仍未闭合，另有 3 个后置条件通过但调用义务未闭合。原规约通过的 23 个输入中，有 1 个负对照的返回义务未决。

## 147 题的原规约和具体转移

[入口声明检查](entry.jsonl)覆盖 367 个输入，其中 348 个允许、7 个排除、9 个未决，3 个 double 数组无法表示。[inline](inline.jsonl) 和 [modular](modular.jsonl) 均逐输入保留原始阶段、返回义务以及负对照的证据。

| 策略 | PASS / FAIL / UNKNOWN / 绑定不支持 | 入口 SAT | 执行完成 | 完整具体转移 |
| --- | ---: | ---: | ---: | ---: |
| inline | 116 / 0 / 248 / 3 | 321 | 267 | 123 |
| modular | 225 / 0 / 139 / 3 | 317 | 267 | 0 |

上轮 inline 通过的 62 个输入和 modular 通过的 64 个输入本轮全部保留。两种策略分别新增 54 个和 161 个通过。inline 的 248 个未决输入中，有 141 个外部调用只有符号结果。modular 的 139 个未决输入中，47 个未能建立执行入口，42 个缺调用权限，42 个仍有待证条件，8 个达到循环上限。

对全部 123 条完整 inline 转移另做[观测复查](observations.jsonl)。只传入实参、入口堆、实际返回值和终态堆。去掉执行时选定的逻辑值，重新检查每个合法的 `With` 绑定能否接受该转移。结果为 102 个通过、0 个拒绝、21 个未决。该查询独立于执行产生的验证条件，未用于改变上面的检出计数。其中 15 条在给定逻辑绑定下通过，但去掉逻辑绑定后未决。另有 1 条原始验证条件未闭合，完整转移复查通过。

21 条转移未决的首个原因包括 7 条布尔名称歧义、4 条嵌套列表、4 条无法确定有限区间或列表、2 条有限函数求值受阻，以及 4 条不支持的逻辑项或布尔式。

## 由规约发现的执行器缺陷

修复前，完整转移里有[一条被拒绝](rejected.jsonl)。第 94 题的 L9 要求对最大素数的十进制数位求和。输入中最大素数为 181，正确结果为 10。当时的执行器返回 7，[生成的 Rocq 证明](rejections/p094_skjkasdkd/Observe_Ground.v) 中的 `observed_2` 证明 7 违反了给定输入的输出关系。用 Clang 的 `-O0` 和 `-O2` 分别编译同一函数，均得到 10，数组未变。

第一次迭代跳过含内层循环的分支时，执行器保留了下一条语句的继续位置。再次进入该分支时，执行器跳过了循环后的赋值，仍以 7 为最大素数。修复后重新执行得到 10，重放旧转移仍能拒绝 7。[最小回归测试](../../../tests/test_execution_strategies.py) 仅使用两个循环、条件和整数累加，同时检查正确和错误的返回条件。这个缺陷属于执行器，不计作题目规约错误。

## 统计口径

[来源与规约](../sources.jsonl)和[原始绑定](../results.jsonl)沿用同一份 FormalEval 快照。每行用题名和输入编号定位。两条执行策略都启用了调用和断言检查，循环与调用深度上限均为 64。原始执行器预算 30 秒，SMT 和 Rocq 的单项预算分别为 2 秒和 20 秒。没有加入按题目选择的证明脚本或使用题面答案引导执行。

- `entry` 是独立的声明检查。`*_entry_proof` 记录某次入口尝试已有内核检查的证明。`*_matched` 记录显式堆匹配成功。`*_admitted` 是执行器报告的入口已确认，也包括无需显式堆匹配的作业。`*_finished` 是该策略完成了执行，包括 modular 用契约继续的符号路径。`*_complete` 另要求有可回放的完整具体转移。
- `*_detect` 要求原规约通过，并且把 `0 == 1` 合取进目标 Ensure 后，该检查被定位为失败。所有原返回义务须有效，反例返回义务的每个候选分支都须包含矛盾。`*_strict` 进一步要求负对照中的其他阶段均通过。超时、链接失败、缺权限、异常终止都不能算作检出。
- `same` 按目标和本地辅助函数的 C 词法单元划分，不能保证外部调用、预处理和两种规约完全等价。题数按至少一次检出的题目去重。多个输入共享一道题的定义和代码。
- Fulminate 的 `native` 使用原版 CN 工具链。`diagnostic` 按预先规定的顺序采用可用的最后一种配置，依次是原版、只修复生成 C、补足唯一可确定的逻辑参数、补参数后修复生成 C。仅在编译失败时生成修复配置。每个输入选一次，选择与判定结果无关。
- [CN 重跑摘要](cn.csv)保存每次构建和报告的新哈希。工具链、源文件、桩程序、参数、编辑、判定、位置及错误类别均与[既有完整记录](../runtime/runtime.jsonl)逐字段比对。两者能还原 590 对原始与矛盾运行记录，并核对整批哈希。

## 复现

从仓库根目录执行 `python3 -I -S tools/benchmark/guided_study.py`，只用标准库即可核对归档。以下为重新测量的命令。`B` 为新目录，`F` 为[配套 FormalEval 检出](../README.md)，`EXE` 为[同源执行器](engine.json)，`RT` 为已编译 QCIP 运行库。`RECEIPT` 为[配套 CN 工具链回执](../runtime/README.md)。需保留原始目录供导入器检查。最后一条命令会写入这轮归档。旧执行器被拒绝的转移和证明单独保留。

本轮四批执行作业有时间重叠。原规约和 398 条回归使用 `--schedule-from` 指向同任务的预跑目录，先调度耗时较长的任务。该选项仅读取耗时，首次复现可省略。并发和调度顺序可能影响超时。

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
python3 tools/benchmark/guided_study.py --batch "$B" --binary "$EXE" --root "$F"
```
