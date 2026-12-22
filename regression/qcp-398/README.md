# QCP 398 条规约与参考测试

[逐题结果](results.csv) · [按原编号查输入](references.json) · [C 测试](c/) · [统计与摘要](results.json) · [上版结果](../qcp-401/boundary-review.csv)

每行用原编号、源文件、函数和具名规约标识一道题。122 个源文件里有 367 个不同的目标函数。224 条规约来自 外部 sac 示例，174 条来自 [QCIP 示例](../../runtime/qcip/QCP_examples/)。原 359、360、361 只声明了目标函数 `merge_sort2`，已从现行清单移除，其余编号不变。历史比较在相同的 398 条上重算。这一组独立于 [CN–QCP 主实验](../../benchmark/cn-qcp/README.md)。

## 运行一题

在 TeSpec 仓库根目录运行。按[原始清单](../qcp-401/manifest.json)校验源码、头文件与策略文件。默认使用 `../sac_c_parser/examples`、`bin/tespec-symexec` 和 `runtime/qcip`。可分别传入 `--examples`、`--binary`、`--runtime`。每次选择新的输出目录。

```sh
python3 tools/qcp_regression.py --check
python3 tools/qcp_reference.py --id 119 --verify --output .spectest/ref-119
python3 tools/qcp_reference.py --id 350 --verify --output .spectest/ref-350
python3 tools/qcp_reference.py --verify --output .spectest/ref-all
```

119 使用两个不同的指针单元，二者都指向同一个双向链表节点。350 直接编译原始 `merge` 并检查三个节点的值和连接。默认串行运行，`--kind qcp` 和 `--kind c` 可分别筛选。宿主机 C 测试使用 Clang，须支持 `_BitInt(128)`。用 `--cc` 指定编译器。macOS 直接调用命令行工具目录里的 Clang 时，可先运行 `export SDKROOT="$(xcrun --sdk macosx --show-sdk-path)"`。

`--verify` 对照已发布的参考结果，检查是否完成、QCP 判定、入口摘要与完整轨迹摘要。返回码 0 表示复现了参考结果，其中包含已知的失败和未决目标。去掉 `--verify` 时只检查能否执行或通过 C 断言。查看输出目录里的 `references.json` 和 `runs/<编号>/` 可找到每题的判定、作业和证据，或 C 测试编译命令及日志。

## 参考测试

| 路径 | 数量 | 复核结果 |
| --- | ---: | --- |
| 固定输入，QCP inline 检查原规约 | 365 | 344 PASS、5 FAIL、16 UNKNOWN，全部完成具体执行 |
| 宿主机 C 断言 | 33 | 33 条通过，QCP 判定列留空 |

365 条输入没有重新生成实参、逻辑变量或类型参数。64 条显式记录 [`binds[].memory`](../../docs/usage-reference.md#自动构造具体初态)。361 条沿用上版成功执行过的输入，入口和完整轨迹均一致。39 条使用了报告列出的外部调用模型。118、119 使用手写的单节点堆。186、1030 取 `x = 49`，仍须迭代 51 次，参考测试将循环上限调到 128。四条均通过原 Require 和 Ensure 检查。固定输入首轮用 4 个进程，127、737、897 超时后按相同预算逐一复测。

5 条 FAIL 的编号为 196、199、203、766、926。16 条 UNKNOWN 已执行到终态，仍有义务未证明。逐题见 `reference_qcp_status` 和 `reference_qcp_reason`。测试覆盖与证明通过率分开统计。

其余 33 条由 21 个 C 测试文件覆盖，多个规约可共用原函数的一组输入。各测试按清单单独编译原始翻译单元，`TARGET` 指向该行的目标函数。检查返回值、内存或回调效果。分配、释放、外部合并、排序和回调依赖由相应测试文件提供。362–364 只走短链表分支，若调用无实现的 `merge_sort2` 则测试立即失败。C 测试使用宿主机布局，无法验证抽象映射、高阶续延、分离逻辑所有权或原始 QCP 规约。

## 默认输入的双策略对比

以下结果使用原来的自动输入和统一预算，不混入上表的参考测试。inline 关闭调用边界与断言 VC，modular 固定开启两项。二者都检查原始入口。循环和调用上限各为 16，执行器时限 6 秒，SMT 2 秒，Rocq 20 秒。使用同一 sac、SMT 版本的 macOS arm64 Release 构建，版本与二进制摘要见 [results.json](results.json)。

| 轮次 | 确认入口 | 完整具体执行 | PASS | FAIL | UNKNOWN |
| --- | ---: | ---: | ---: | ---: | ---: |
| inline 上版 | 367 | 361 | 339 | 5 | 54 |
| inline 本轮并发 | 363 | 357 | 335 | 5 | 58 |
| inline 本轮复核后 | 367 | 361 | 340 | 5 | 53 |
| modular 上版 | 366 | — | 269 | 4 | 125 |
| modular 本轮并发 | 362 | — | 289 | 4 | 105 |
| modular 本轮复核后 | 366 | — | 293 | 4 | 101 |

两种策略共同确认的 366 个入口逐条一致。591 只有 inline 确认入口，modular 运行超时。其余 31 条两边都未确认入口。上版 PASS 与 FAIL 的判定全部保持。原先 inline 通过、modular 未决的 74 条降至 51 条。371 在两种策略下同时转为 PASS。modular 的 FAIL 包括 186 和 1030 的循环义务，参考输入的 inline 执行通过不代表循环不变式已经证明。

```sh
python3 tools/qcp_regression.py --execution inline --jobs 4 --output .spectest/inline
python3 tools/qcp_regression.py --execution modular --jobs 8 --output .spectest/modular
python3 tools/qcp_regression.py --pair .spectest/inline .spectest/modular > .spectest/primary.csv
python3 tools/qcp_regression.py --execution modular --id 127 --output .spectest/retry-127
```

`--pair` 输出首轮结果。对上版有入口、本轮因超时未确认入口的作业，用原作业、相同预算和单进程重跑。inline 为 127、370、737、897，modular 为 127、369、370、897。inline 354 的 `Permutation` 可见性检查未能完成，单独复测后恢复 PASS。表中 `*_primary` 与 `*_retry` 保留首次判定与是否复测。运行器另与最早的 [cases.csv](../qcp-401/cases.csv) 比较，113、114、330、331 因当时使用空指针输入而产生轨迹差异，故 inline 命令可返回 1。使用最早的固定绑定回放，四条均 PASS 且轨迹与最早记录相同。

## 谓词相关的 40 条

按[上版复核记录](../qcp-401/boundary-review.csv)中 inline PASS、modular 剩余 VC 未决的四类原因固定分组。新的[通用求值步骤](../../docs/auto.md#按需加载和求值)解决 23 条。

| 上版阻塞点 | 原数 | 新增 PASS | 仍未决 |
| --- | ---: | ---: | ---: |
| 定义导入未能核验 | 21 | 12 | 9 |
| 辅助证明命令超出解析范围 | 11 | 7 | 4 |
| 定义上下文含不支持的声明 | 5 | 1 | 4 |
| 原始导入未能加载 | 3 | 3 | 0 |

剩余 17 条都有已确认的具体入口。下表列出仍需检查的义务，原始行号见 `open_modular_vcs`。

| 编号 | 剩余义务 |
| --- | --- |
| 46 | 从局部字段恢复存在量，再对符号树做构造子分类 |
| 320、324 | 证明长度上界、链段拆分和尾指针条件 |
| 340、342、819、820、821、976 | 找到列表拆分见证，并证明更新后的排列与有序关系 |
| 47、717 | 检查循环分支不可达条件和数组交换后的不变式 |
| 758、918 | 建立多数元素见证和前后缀投票关系 |
| 583、589、597、612 | 在含类型类的上下文中证明递推、区间更新与循环状态保持 |

全部 101 条 modular UNKNOWN 中，29 条仍有剩余 VC，32 条缺少确认入口，10 条边界堆匹配未完成，10 条注解未绑定，12 条调用或读取权限未确定，7 条涉及循环不变式覆盖或缺失，1 条涉及契约返回类型。各项按整题首要原因计数。
