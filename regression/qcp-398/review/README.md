# 398 条 QCP 声明的缺陷复核

[逐条复核表](pairs.csv) · [首轮双输出](../variations.json) · [复跑双输出](rerun.json) · [题面样例](examples.csv) · [浮点边界](domain.csv) · [整数全域检查](scalar.csv) · [算法题复核](../algorithms.md)

2026-12-27。冻结 TeSpec `974e08d7`、sac `57953ea5`、SMT 子模块 `2cb25d2e` 及[原始语料](../../qcp-401/manifest.json)。完整声明回归用配套的 macOS Arm64 构建、3 个进程和原预算，耗时 31.53 秒。7 种查询共 2,225 个逐项结果和前端导出摘要均与[前一轮](../contracts.csv)一致。新求解进程校验了包括对照在内的 3,909 个已判定 SMT 查询，其中 3,002 个 SAT，907 个 UNSAT。无输入时 163 条有一对出口，191 条至多一个，44 条未决。本轮没有重跑 inline 和 modular 的函数体回归。

## 缺陷的判据

用同一入口的两个不同出口定位待查行为。另查合法入口能否得到至少一个正常出口。只有声明允许违反独立书面要求的返回值，或在预期正常返回的接口中出现合法入口却没有任何出口，才记入下表。两类问题共影响 **10 条声明，归为 3 类**。这些是本地语料和逻辑库可复核的性质，尚无维护者确认。其余声明未发现同等强度的证据。部分正确性允许程序不返回，因此空出口一类明确采用正常返回要求。

| 依据 | 原编号 | 可复核证据 | 修改方向 |
|---|---|---|---|
| 空字典返回假、其余按键名判断 | 0、664 | 两份 `2DCharPtrArray.c` 第 2–10 行。空字典允许 0 和 1，原样例中的全小写键也可返回 0 | 将结果与非空且全部键满足同一大小写要求联系起来 |
| 取水次数 | 1、2、665、666 | `2DIntPtrArray.c` 第 2–32 行给出任务和三个答案。两份 `2DIntArray.c` 第 2–3 行明确引用同一任务并改变存储布局。第一组每行分别有 1、1、4 单位水，容量 1，允许返回 6 或 7 | 令返回值等于各行水量除以容量向上取整之和 |
| 浮点恒等函数的空出口 | 133、142、992、996 | `Require emp` 允许 NaN，`Ensure __return == x && emp` 对任何返回值均为假。参见 [FloatLib.v](../../../runtime/qcip/SeparationLogic/SeparationLogic/FloatLib.v#L89-L100) 和 [Rocq 证明](../../../paper/theory/QCPFloatDomain.v) | 如果不接收 NaN，排除 NaN 即可，仍允许无穷大。若要求传递 NaN，显式规定双方均为 NaN 时允许返回 |

**如何避免错误归因。** 取水问题的原始见证有零行，题面要求行列数均为正。我们重新编码题面全部三个非空矩阵并在两种布局上测试。字典使用空字典及题面五个键序列。两套来源合计 24 次输入实例，复用的是 9 组任务输入。每次固定实参、逻辑行和初末完整字节图，只翻转期望返回值的最低位。24 个期望值与 24 个错误值全部获准。另保留正确返回值，删除首个存储单元，原空堆则加一个单元。24 个足迹对照全部被拒绝。这六份 Ensure 都只规定了存储。若目标仅为验证内存安全，题面缺失的功能保证超出了该目标。

**另一种失效。** 对 55 份具有浮点实参的声明，逐一选取 91 个参数槽，分别指定 NaN、正负无穷和正负零，其余槽为正零。独立脚本在浮点关系中用 SMT 表示相等来固定输入，规约内部仍使用数值比较。455 次中 285 次没有合法入口，166 次存在出口，4 次合法入口没有出口，没有超时。后四条的原始双输出均为正负零，两者可合法并存。Rocq 直接调用 QCP 的比较定义，证明任一精度下存在数值相等的返回值当且仅当输入不是 NaN。这与是否能绑定 NaN 的特定位模式是两个问题。

## 163 条如何分组

`category` 和 `basis` 记录对首轮差异的人工判断，`finding` 记录经独立检查支持的规约问题。六份缺少返回要求的声明按复查证据分组。四份 NaN 问题在差异表中归入正负零，不能再把它们加到总数中。程序名、C 的一次行为和另一个更强的规约都不足以单独证明作者意图。

| 类别 | 数量 | 依据与剩余风险 |
|---|---:|---|
| contradiction | 6 | keys 2、wells 4。以题面内输入作上述复验 |
| permitted | 60 | signed-zero 41，数值相等允许异号零。bezout 6，系数满足同一个线性等式。partition 4、permutation 4、workspace 4，见[调用方及数学定义](../algorithms.md)。refinement 1，`spec_derivation.c` 第 1–12 行明确另列仅要求递增的弱规约 |
| representation | 39 | tree 9、expr 3、queue 13、sequence 14。按谓词暴露的树、表达式、队列或序列解释，结点位置或链接可以变化。该判断只涉及抽象值，保留内指针的客户仍可区分两个堆 |
| limited | 46 | array-shape 9、list-shape 13 只要求形状。literal 12 只要求空堆。scope 6、branch 5、range 1 只约束局部范围、分支或资源。没有从演示名称推断完整功能 |
| undetermined | 12 | maximum 3 可返回严格上界，例如 `(-1,-1,-1)` 可返回 0。sort-address 4 未指定原址，indirection 3 可替换二级指针中的中间地址，global-base 2 可换全局数组基址。缺少独立客户约束 |

按首轮可见差异划分，79 对只改变返回值，51 对只改变堆，33 对两者均变。表中 `domain` 指地址集合，`value` 指共同地址上已初始化的内容。两轮有 100 对具体见证变化，不能以求解器任选的一对作为完整行为集合。每轮逐对检查实参、With、全局位置、入口分支与字节图一致，按入口与两个出口分别构造完整成员查询。首轮 323/326、复跑 322/326 个出口获准。余下 7 个出口属于空堆浮点演示，精确 NaN 载荷绑定未决。没有出口被拒绝。成员复验复用相同后端，独立证据来自题面、数学复核和 Rocq。每个 `pair_sha256` 使用键排序的 JSON，保留零的符号。声明行号指函数签名，`annotation_sha256` 指所选注释内部文本。

**与已有执行失败的关系。** 394 个既有观测中 6 次拒绝仍可复现。196、199、203 有额外存储，204 的后置条件只列数据域，实际还保留三个链接。766、926 的代码 `*x++` 移动指针，观测到原值 1，规约要求 2。它们说明执行与声明不符。未用这些差异给规约本身定责。

## 证明与复现

[整数核对](../../../paper/scripts/review-source.py)分别读源注释和导出的分支。选取签名可唯一对应的纯整数仿射断言，空堆、无额外绑定或存在量词。39 份声明的 78 对命名守卫经 Rocq 证明在任意赋值下等价。另有 39 个定理把源查询接到形式化判定器。独立整数公式得到 13 份允许双出口，26 份排除，逐条一致。对这 39 条，合法输入且不存在合法返回的公式均为 UNSAT。文本读取、实际执行器和 SMT 求解不在上述 Rocq 证明中。

从 TeSpec 根目录执行。使用与声明回归相同的二进制及运行时。浮点证明要求用当前 Rocq 工具链编译的 QCIP，可将该目录作为参数传给最后一个脚本。

```sh
d=.spectest/review
a=regression/qcp-398/review
mkdir -p "$d"
python3 tools/contract_regression.py "$d/batch" --examples ../sac_c_parser/examples --jobs 3
python3 paper/scripts/replay-declarations.py "$d/batch"
python3 tools/contract_review.py "$d/batch" "$d/original"
python3 tools/contract_review.py "$d/batch" "$d/repeated" --pairs "$a/rerun.json"
python3 paper/scripts/review-examples.py "$d/batch" "$d/controls"
python3 paper/scripts/review-domain.py "$d/batch" "$d/domain.csv"
python3 paper/scripts/review-algorithms.py "$d/batch" "$d/algorithms"
cmp "$d/controls/examples.csv" "$a/examples.csv"
cmp "$d/domain.csv" "$a/domain.csv"
cmp "$d/algorithms/review.json" "$a/algorithms.json"
python3 paper/scripts/audit-review.py --compare "$d/batch" "$d/original" "$d/repeated"
bash paper/scripts/check-decision-core.sh "$d/batch"
bash paper/scripts/check-float-domain.sh
```

归档核对重放两轮保存的具体出口。要复查新模型，另取新目录，并令 `--pairs` 指向新批次的 `variations.json`。逐项审计不要求第三次搜索选择相同模型。
