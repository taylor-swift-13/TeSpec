# FormalEval 的 147 条 QCP 规约

[367 次 C 调用对照](witnesses.csv) · [实验分析](../../docs/witnesses.md) · [Fulminate 配对](../comparison/witnesses/formaleval.csv) · [上一轮](observers.csv) · [Scalar 独立复跑](streams-repeat.csv)

[从 C main 启动双路检查](../../docs/main-study.md) · [147 道题的 367 个输入逐项对照](main-study.csv) · [此前的跨调用资源组合实验](composition/README.md)

[题面、规约和 CN 来源](sources.jsonl) · [逐输入结果](cases.csv) · [具体绑定和检查证据](results.jsonl) · [证明标注核对](alignment.json) · [运行时对照](runtime/README.md) · [联合统计](../comparison/README.md)

来源为 [FormalEval 7699d9d8](https://github.com/taylor-swift-13/FormalEval/tree/7699d9d863b64a90e4a24c465b9d21b068aab822)，其 QualifiedCProgramming 子模块为 `8ed089eb91746e14ab04ad99eb97e29effa4ecc6`。保留原始路径、UTF-8 字符位置、各段 SHA-256 和完整输入。复跑需要可读的外部检出及依赖。题面只读取 `raw/humaneval` 中参考实现标题之前的文本，题面摘要也仅覆盖该范围。

[返回值唯一性实验](uniqueness/README.md)复查同一批输入。160 个答案对应唯一的 C 整数，另外 11 个允许返回 1 或 2。按题面要求的整数和布尔值比较，171 个答案全部唯一。另附 5 道题的 CN 规约对照。

[指定答案和替换答案实验](outputs/README.md)在相同绑定上判定 355 个入口。59 道题的 171 个指定答案均有合法终态。替换一个返回值后，首轮排除 167 个，串行复核后共排除 168 个，余下 3 个单独给预算后均被排除。

[结构化关系实验](structured/README.md)复查了 147 道题的原始声明。364 个入口中判定 348 个，171 个指定答案中证实 117 个满足规约。

[有限覆盖实验](finite/README.md)在同一批绑定上重跑 modular 和声明检查。下文保留原始版本，便于核对每一步的增量。

## 输入与对照

- 从题面抽取 310 条，另有 51 条需人工校对参数表示、6 条手工填写，均在[输入补充](inputs.json)标注来源。对未由参数、数组或长度唯一给出的 7 组逻辑值，按[原始前件](witnesses.json)逐项补充。期望答案只用于规约的出口查询。
- 共享输入以对象内容、指针边、容量和初始化情况为准。TeSpec 采用 32 位大端布局，CN 依本机布局。3 条双精度数组输入在 QCP 端保留 `UNSUPPORTED_BIND`。其余 364 条均执行入口检查和两种程序测试。策略都检查函数边界与断言。
- 147 份 `input` 与 `annotated_input` 的 C 词元、目标和辅助函数契约、依赖及测试绑定一致。对布局编号做一致重命名后，导出的契约一致。标注变化和顶层上下文变化在 `alignment.json` 分列。只改内部标注的 135 题有 334 个输入。补入标注后，modular 保留原来的 20 个通过结果，另有 20 个从未决变为通过，全部增加量都来自这个子集。
- 110 个目标有主 CN 版本，273 条共享输入。一个替代版本保留来源，不参与主比较。209 条的目标及辅助函数体词元相同。对每个目标分别将矛盾加入后件。QCP 将原式整体加括号再合取假命题，CN 在原检查后增加 `false;`。运行时检查顺序与逻辑合取的求值方式不同。正例通过且负例的目标返回 VC 无效、每个出口分支均出现假命题，才计为 QCP 检出。其他标注的未决状态另存。
- 全部输入的 inline 和 modular 分别通过 62 和 20 条。在 273 个两端都有版本的输入上，Fulminate、inline、modular 对照分别检出 80、51、19 条。只看匹配函数体的 209 条则为 47、42、19 条。仅统计矛盾后件上的 FAIL 会得到 inline 71、modular 27。加上原版通过条件后是 51 和 19。再要求其余各项全部通过，去掉负例中仍有未决断言的 6 次 inline 运行，剩 45 和 19。交叉比较没有把 CN 作为题意判定标准。

## 无需实现的检查

[独立模型提取](intent/README.md)从题面恢复 36 个条件，8 个有答案公式。原来未决的 12 条中，11 条按相同条件通过，另一条手工条件被题面示例否决。

[全域检查](domain/README.md)直接搜索实参、初态和错误返回值，并将独立的题意条件与返回值唯一性分开统计。

[逐命题](observations/atoms.jsonl) · [生成的 Rocq 脚本](observations/proofs.jsonl) · [完整入口和答案查询](observations/queries.jsonl)

先固定输入。对导出断言的每个析取分支取共同的顶层纯命题，限于直接导入、参数已固定的具名应用。后件只在固定了整数答案时使用对应证明，布尔字面量映射为 0 或 1。候选证明在原数学定义上重新编译，检查假设并运行 `coqchk`。一条证明不能替代其他条件。保留未化简的子式、私有见证和所有堆要求，重新检查整个查询。`direct` 是原始 Auto，`plain` 加入直接计算和必要元素证明，`reduced` 再加入有限整数区间归约。程序执行实验不使用这些新增证明。

| 检查 | 分母 | direct | plain | reduced |
| --- | ---: | ---: | ---: | ---: |
| 给定绑定是否满足入口 | 364 | 30 | 89 | 150 |
| 指定整数答案是否允许 | 171 | 0 | 22 | 49 |

689 个纯命题中 470 个得到闭合证明。119 个使用区间归约。最终在 63 题上判定 146 个满足入口的绑定和 4 个被排除的绑定。另有 214 个未决。入口判定不使用出口答案。能对照到具体整数结果命题的 59 题中，有 19 题共 49 个答案被完整规约允许，122 个未决。单个答案的可行性不排除另有答案，输出编码的对应关系也需单独核实。

`p067_fruit_distribution` 的 L11–L14 都写成 `&&`，而原数学谓词要求含有 `and` 的片段。每个样例都缺少字节 100。四个否定命题使用原库证明。CN 前件也要求对应字节。题面、C 文件首部描述与数学库的文档用词有差异，现有证据只能确定两份描述矛盾。此结论不依赖执行函数体。

## 复跑

准备 Coq 8.20.1、TeSpec 的执行器和配套的已编译 QCIP 库。`F` 指向带子模块的外部仓库，`EXE` 和 `RT` 指向当前平台的执行器和运行库。只运行前两步即可重做声明实验，后两步需要真实程序。运行时对照另见 [CN 构建和重放](runtime/README.md)。

```sh
D=$(mktemp -d)
python3 tools/benchmark/formaleval_qcp.py "$D/qcp" --root "$F" --binary "$EXE" --runtime "$RT" --modes entry
python3 tools/benchmark/formaleval_observations.py "$D/qcp" "$D/intervals" --root "$F" --runtime "$RT"
python3 tools/benchmark/formaleval_qcp.py "$D/qcp" --root "$F" --binary "$EXE" --runtime "$RT" --resume --modes inline modular
python3 tools/benchmark/formaleval_controls.py "$D/qcp" "$D/neg" --root "$F" --binary "$EXE" --runtime "$RT"
python3 tools/benchmark/formaleval_annotated.py "$D/qcp" "$D/annotated" --root "$F" --binary "$EXE" --runtime "$RT"
python3 tools/benchmark/formaleval_results.py "$D" "$D/results" --root "$F" --binary "$EXE"
```

输出按 `task, id` 关联。证明只接受当前输入实际实例化的命题。`proofs.jsonl` 每行给出一个模块，字段 `script` 为完整脚本，复跑时生成到 `$D/intervals/Observe_*.v`。源定义仍使用原始外部库。离线一致性检查为 `python3 -I -S tools/benchmark/comparison.py`。
