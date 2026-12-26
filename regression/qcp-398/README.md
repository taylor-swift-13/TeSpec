# 398 条 QCP 规约的固定输入回归

[逐题结果](results.csv) · [固定输入](references.json) · [统计和构建摘要](results.json) · [来源清单](../qcp-401/manifest.json)

每个原编号对应一个源文件、目标函数、原规约和一份固定输入。具名规约按原名称选择。224 条来自外部 sac 示例，174 条来自 [QCIP 示例](../../runtime/qcip/QCP_examples/)。原编号 359、360、361 的目标函数只有声明，已从现行清单移除。回归集与 [CN–QCP 主实验](../../benchmark/cn-qcp/README.md)分开统计。

## 本轮固定输入对比

与[上版逐题结果](https://github.com/taylor-swift-13/TeSpec/blob/905391a129e42e0e89eb41101a094c0fb6fe5b10/regression/qcp-398/results.csv)相比，两种模式的已有 PASS 全部保留。modular 多判定出两个反例。398 份输入、394 份已确认的入口和 inline 完整轨迹均未改变，没有 ERROR。下表的判定率为 (PASS + FAIL) / 398。

| 策略和轮次 | PASS | FAIL | UNKNOWN | 判定率 |
| --- | ---: | ---: | ---: | ---: |
| inline 上版 | 388 | 6 | 4 | 99.0% |
| inline 并发首轮 | 388 | 6 | 4 | 99.0% |
| inline 配对复核后 | 388 | 6 | 4 | 99.0% |
| modular 上版 | 330 | 3 | 65 | 83.7% |
| modular 并发首轮 | 328 | 5 | 65 | 83.7% |
| modular 配对复核后 | 330 | 5 | 63 | 84.2% |

### 两个新增的 modular 反例

第 203 和 204 条的调用契约允许三个节点的值分别落在开区间 (0, 100)，无法推出三者之和严格小于 100。两份反例的和分别为 101 和 195。检查器核对调用前缀、局部对象、字段偏移和所有原始析取分支，固定变量与堆后再次求解。原查询和具体重放均返回 SAT。证据见 `comparison.modular_new_refutations`，标为 `NOT_CHECKED`，未经过 Rocq 内核检查。

这两条在 inline 的固定执行中原本就因出口堆不符而 FAIL。modular 检出的是中间断言反例，两种失败的原因不同。第 198 条仍只有 modular 失败。

### 可独立重放的核心范围

[准入算法](../../docs/auto.md#自动判定的核心范围)要求入口已建立、执行完整、所有目标归属明确，且整个作业能归约成无量词的有限堆和线性整数查询。工具先判定结构能否归约，再用独立求解器重放。准入条件不读执行结论，未准入的行也保留在上述 398 条中。覆盖率以规约为单位，后三列以路径 VC 为单位。

| 策略 | 上版 → 本轮规约 | 覆盖率 | 新增 / 退出 | 路径 VC | UNSAT | SAT | UNKNOWN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| inline | 103 → 248 | 62.3% | +145 / −0 | 2143 | 2137 | 6 | 0 |
| modular | 99 → 146 | 36.7% | +47 / −0 | 370 | 368 | 2 | 0 |

两种模式共同覆盖的规约从 94 条增至 146 条。核心范围内，inline 有 242 条 PASS、6 条 FAIL、0 条 UNKNOWN，modular 有 144 条 PASS、2 条 FAIL、0 条 UNKNOWN。表中 SAT 表示路径反例候选。原始执行结论还需核对目标归属和反例覆盖范围。逐题表的 `previous_*_fragment` 和 `*_fragment` 可用于查看准入变化，`*_replayed_vcs`、`*_replay_sat` 和 `*_replay_unknown` 记录重放数。

新增覆盖按上版未准入的首个原因分组。这些数字说明哪些公式现在能独立重放，不代表它们此前都未能判定。

| 上版未准入原因 | inline 新增 | modular 新增 |
| --- | ---: | ---: |
| 存在额外导入 | 63 | 19 |
| 目标归属未处理 | 58 | 16 |
| 原始父命题含析取 | 9 | 7 |
| 残留量词 | 3 | 1 |
| 其余表达式或作用域限制 | 12 | 4 |

### 运行效率

| 策略 | 首轮墙钟秒数，上版 → 本轮 | 复核后各作业 Auto 秒数之和，上版 → 本轮 |
| --- | ---: | ---: |
| inline | 412 → 290 | 634.0 → 411.9 |
| modular | 1172 → 830 | 4142.6 → 3007.5 |

首轮计时从启动到生成整批结果，包含作业准备与执行，不含串行重试。Auto 合计取每条最终选用报告的 `auto_route.wall_seconds`，未调用 Auto 记为 0，并发等待会重复计时。两轮机器负载未固定，本轮有部分单测及独立复核同时运行，不能仅凭墙钟时间推断加速比。

为单独比较归约和求解成本，用新旧两版交替单进程重放上版核心集的同一批报告，每版三次。inline 的 165 条路径用时中位数从 0.370 秒降至 0.271 秒，modular 的 222 条从 0.712 秒降至 0.505 秒，全部仍为 UNSAT。这里不含重新生成 VC 和新增的 Rocq 目标提取开销。原始计时见 `timing.previous_core_replay`。

### 两种模式的差异

| inline / modular | PASS | FAIL | UNKNOWN |
| --- | ---: | ---: | ---: |
| PASS | 330 | 1 | 57 |
| FAIL | 0 | 4 | 2 |
| UNKNOWN | 0 | 0 | 4 |

inline 通过而 modular 未决仍有 57 条。上版其中 28 条留有原始证明义务，未决路径数从 221 变为 216，Auto 合计从 3288.6 秒变为 2413.6 秒。第 480、580、589 条分别减少了 3、1、1 条未决路径，新增的 5 条证明均经 Rocq 内核检查。这组 28 条仍无整条规约转为 PASS 或 FAIL，主要障碍包括未定长度的序列、抽象关系和缺失的定义。inline 失败编号为 196、199、203、204、766、926，modular 失败编号为 198、203、204、766、926。

| modular 未决原因 | 全集 | inline 已通过 | inline 已通过的原编号 |
| --- | ---: | ---: | --- |
| 仍有证明义务 | 30 | 28 | 47、48、49、187、188、325、326、355、356、372、459、466、476、480、573、579、580、589、591、598、612、717、718、719、819、820、821、976 |
| 缺少读权限 | 8 | 8 | 35、37、40、43、327、339、341、350 |
| 注解变量未绑定 | 7 | 7 | 36、39、42、354、458、465、475 |
| 缺少调用权限 | 6 | 6 | 231、232、460、470、481、594 |
| 边界堆未匹配 | 5 | 5 | 581、613、735、736、737 |
| 函数指针契约未建立 | 4 | 0 | — |
| 缺少循环不变式 | 2 | 2 | 316、317 |
| 调用契约返回类型不支持 | 1 | 1 | 139 |

## 历史回归子集

此前有 35 条规约在 inline 中完成具体执行后，Ensure 仍未决。本轮重新核对它们的原始目标摘要和返回证据，仍为 34 PASS、1 FAIL。筛选 `inline_return_evidence` 非空的行可查看这批规约。原始目标、证明及堆反例摘要见 `comparison.return_evidence`。

**第 204 条的反例**来自 `sac/features/rename.c` 的 `try_rename7`。在本次外部调用模型下，三次 `oracle` 把三个节点的 `data` 写成 1，三个 `next` 仍为 0。实际堆含 24 字节。Ensure 只拥有三个 `data`，共 12 字节，且以 `emp` 结束。原始返回目标的另一分支消去三个 `data` 后，还需从 12 字节的 `next` 推出空堆。两项在精确堆语义下均不成立。SMT 模型的绑定、地址、初始化状态和字节均与实际终态匹配。报告标为 `NOT_CHECKED`，此反例没有 Rocq 证书。

## 原先缺少固定 QCP 输入的 33 条

历史列 `previous_fixed_inline` 保留最初 365 份绑定的结果，空白对应后来补齐的 33 份。与上版的同输入比较使用 `previous_inline` 和 `previous_modular`。全部 33 条都向 QCP 提交原函数和原规约。

| 策略 | 确认入口 | PASS | FAIL | UNKNOWN |
| --- | ---: | ---: | ---: | ---: |
| inline | 29 | 29 | 0 | 4 |
| modular | 29 | 18 | 0 | 15 |

- 1035、1049、1050、1077 的 `Require` 依赖函数指针契约。前三条使用未提供定义的抽象谓词，1077 需要嵌套函数规约。给定地址只能固定指针值，当前没有把具体回调与这些契约关联起来的证据。两种模式均报告 `unresolved_function_pointer_spec`，不计为进入函数体。
- 121、362–364、1047、1048 在 `externals` 中补充了原文件只声明的被调函数。121 用三个非空节点，362 用三节点链表。363、364 用空表。合并、长度、插入排序和外部标记函数的语句都随输入保存。原目标、原先决条件、后置条件和依赖声明的规约均保留。结果限于给出的依赖和输入，不证明这些依赖的所有调用。

## 重放和复核

在 TeSpec 根目录执行。默认读取 `../sac_c_parser/examples`、`bin/tespec-symexec` 和 `runtime/qcip`。可以用 `--examples`、`--binary`、`--runtime` 指定等价的本机构建。输出目录必须不存在。

```sh
python3 tools/qcp_regression.py --fixed --check
python3 tools/qcp_regression.py --fixed --execution inline --id 121 --verify --output .spectest/one
python3 tools/qcp_regression.py --fixed --execution inline --jobs 5 --output .spectest/inline
python3 tools/qcp_regression.py --fixed --execution modular --jobs 5 --output .spectest/modular
python3 -m tools.qcp_fragment .spectest/inline/runs/*/report.json .spectest/modular/runs/*/report.json
python3 tools/qcp_regression.py --pair .spectest/inline .spectest/modular > .spectest/pair.csv
for mode in inline modular; do
  python3 tools/qcp_regression.py --fixed --execution "$mode" --jobs 1 --verify --id 9 --id 121 --output ".spectest/serial-$mode"
  python3 tools/qcp_regression.py --fixed --execution "$mode" --jobs 1 --verify --min-timeout-seconds 30 --id 127 --id 737 --id 897 --output ".spectest/retry-$mode"
done
```

`--fixed` 读取 [references.json](references.json) 的一个绑定，拒绝自动补值或换规约。省略它会运行输入生成实验。加 `--verify` 核对已发布的逐题判定、入口摘要及 inline 执行轨迹，已知 FAIL 也应精确复现。输出中的 `comparison.json` 还会与历史 [cases.csv](../qcp-401/cases.csv) 比较，历史输入可以不同。`--pair` 要求两次运行的原编号、执行器、清单、固定输入摘要与时限覆盖参数一致。单题证据在 `runs/<编号>/job.json` 和 `report.json` 中。

- 两边使用同一份 [绑定格式](../../docs/usage-reference.md#自动构造具体初态)。88 条显式提供了完整内存单元，其余从已固定的实参、逻辑值和原规约建立堆。入口摘要覆盖这些值、具名规约、目标布局、分支、实际初始堆和补充的依赖。轨迹摘要还覆盖实际执行观察。结果表列出了入口与终态单元数和实际返回值，`null` 表示无返回值，空白表示没有观察到完整执行。未确认入口时不填写摘要。
- inline 关闭边界和断言 VC，modular 固定开启两项。默认循环及调用深度上限各 16，原生时限 6 秒，SMT 2 秒，Rocq 20 秒。186、242、598、1030 的循环上限为 128。242 的全局数组循环和 591 的滑动窗口分别用 180 秒与 60 秒的原生时限。首轮预算都由同一输入表给出。
- 首轮与复核后判定不同的编号，inline 没有变化，modular 为 127、897。两种策略沿用上版的复核清单，9、121 用相同预算单进程复核，127、737、897 提高到 30 秒原生时限单进程复核。逐题表保留首轮结果和实际时限。
- 实测使用 macOS arm64 Release，交付二进制为 Linux x86-64。两者由 sac `b4fe8f2de437` 和 SMT `2cb25d2e32f4` 构建。二进制、运行库和结果文件的摘要见 [results.json](results.json)。
