# 16 组算法规约的双出口复核

[无输入归档](variations.json)中，这 16 组见证都固定了同一入口。**12 组差异符合任务允许的自由度，另 4 组涉及同一个尚无独立依据的要求，即排序是否必须返回原缓冲区。** 现有证据不足以将其中任何一组认定为规约缺陷。

下文行号对应 [QCP 声明与题面](../../runtime/qcip/QCP_examples/)及其[同目录结构的 Rocq 定义](../../runtime/qcip/SeparationLogic/examples/)。复核只判断已展示的两个出口。

## 分区位置与数据表示

四个分区都覆盖完整区间 `[0,1]`，两个出口的数组相同，返回下标分别取 0 和 1。规约要求区间内的元素构成原排列，并按返回位置分区。两种位置都满足相应次序，后续递归只处理左右子区间。

| 编号 | 两个位置都成立的原因 | 声明、调用位置与定义 |
| --- | --- | --- |
| 456 | `[(0,0),(1,1)]` 按字典序递增，左侧允许相等，右侧元素须大于枢轴 | andrew_monotone_chain.c 102–123、184–188，convex_hull_lib.v 79–84、964–970 |
| 575 | `[0,0]` 两侧都允许相等，指定枢轴值仍无法区分位置 | dual_loop_quicksort.c 28–38、107–112，dual_loop_quicksort_lib.v 35–45 |
| 586 | `[1,0]` 变为 `[0,1]`，选 0 时右侧严格较大，选 1 时左侧较小 | int_array_quicksort.c 26–36、73–78，int_array_quicksort_lib.v 36–46 |
| 594 | 以原点为参照，`(0,0)` 和 `(1,1)` 属于同一半平面，叉积为 0，距离平方为 0 和 2 | sort_point.c 127–145、211–216，sort_point_lib.v 32–86、125–130 |

**480 去重。** 两个出口均返回 2。点序颠倒时最左点下标从 0 变为 1，所指的点仍为 `(0,0)`。题注要求前缀内每种点恰好保留一份，随后把最左点移到首位并重排其余点。见 graham_scan_dedup.c 477–503、590–598 和 convex_hull_lib.v 88–94、520–525、543–577。

**612、613、614 优先队列。** 插入、建堆和弹出后的有效区均可为 `[2,1,0]` 或 `[2,0,1]`。两种排列的元素重数一致，父节点均不小于子节点。弹出还要求返回最大值 3，并把 3 放到末尾。见 priority_queue.c 22–38、123–136、181–196 和 priority_queue_lib.v 11–38、65–84、143–153。

## 标志位、工作区与无效表项

| 编号 | 区分的字及其语义 | 依据 |
| --- | --- | --- |
| 573 | 空币集、目标 0 时，最大可达金额为 0。`dp[0]` 取 1 或 2 均表示可达 | coin_change/problem.txt 5–10，coin_change.c 15–30，coin_change_lib.v 10–24、32–35 |
| 580 | 输入 `[0]`，最长不降子序列长度均为 1。`tails` 取 `[0]` 或 `[1]`，只有前者保持最小末值。题面把该性质用于算法内部，将数组列为工作区 | longest_nondecreasing_subsequence/problem.txt 3–15，longest_nondecreasing_subsequence.c 12–27，longest_nondecreasing_subsequence_lib.v 25–50 |
| 589 | 对 `[0,0]` 和 `K=2`，仅 `st[3]` 不同。此项覆盖越界区间 `[1,3)`，其余三项均为对应区间的最大值 0 | rmq.c 19–37、279–294，rmq_lib.v 12–27、43–52、66–67 |
| 591 | 输入 `[0]`、窗口宽 1 时输出均为 `[0]`。题面明确将 `q` 作为临时数组，结束时的 0 或 1 不参与输出约束 | sliding_window_maximum/problem.txt 3–7，sliding_window_maximum.c 16–32，sliding_window_maximum_lib.v 10–32 |

## 排序返回地址

819、820、821、976 均要求返回地址处保存输入的非降排列，并正确写回长度。见 QCP_demos_LLM 下的 sortArray.c 10–14、sortArray2.c 11–15、sortArray3.c 11–15 和 QCP_demos_human/sortArray.c 10–14。非降序定义见 [ListLib.v 933–943](../../runtime/qcip/SeparationLogic/auxlibs/ListLib.v#L933-L943)。

除归档见证外，每份声明都用同一组对照。输入 `[2,1]` 位于 4096，长度槽位于 4104。两版原型仅相差出口条件 `__return == nums@pre`。下表统计允许的出口数。

| 固定输入与出口 | 原规约 | 加入地址相等 |
| --- | ---: | ---: |
| 四组归档出口平移至正地址 | 8/8 | 1/8 |
| 返回 4096，原址存放 `[1,2]` | 4/4 | 4/4 |
| 返回 8192，异址存放 `[1,2]` | 4/4 | 0/4 |
| 返回地址与数组位置不符、逆序、长度错、元素错，每份各测四次 | 0/16 | 0/16 |

归档中仅 819 的第二个出口返回原址。加强条件恰好排除了七个异址出口。这个实验定位了接口对地址的约束，题面是否需要该约束仍待确认。

## 复现

在仓库根目录运行。已有 [声明回归](README.md) 的首轮结果时可跳过第一行，第二行的输出目录须为新目录。

```sh
python3 tools/contract_regression.py .spectest/first --examples ../sac_c_parser/examples
python3 paper/scripts/review-algorithms.py .spectest/first .spectest/algorithm-review
```

[审计脚本](../../paper/scripts/review-algorithms.py)按 [CommonAssertion.v 97–102](../../runtime/qcip/SeparationLogic/SeparationLogic/CommonAssertion.v#L97-L102) 的高字节在前规则解码归档，核对内存区域互不重叠及上述有限数学关系。随后对每组的输入、两个出口和指针统一平移，令最小字节地址为 4096，再固定所有观测查询声明。共查询 88 次，包括 32 个平移出口、8 个加强后的排序出口和两版各 24 个对照。原规约接受全部 32 个平移出口。输出的 `review.json` 记录解码值、平移量和逐项结论。实验不执行函数体，脚本中的逐题核对仅用于复核归档。
