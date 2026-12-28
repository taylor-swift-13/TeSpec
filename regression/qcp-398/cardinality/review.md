# 区间选择、逻辑绑定、凸包与分配容量复核

编号沿用 [398 条声明](../contracts.csv)。复核不执行 C 函数体，结论与逐个逻辑入口的出口计数分开记录。

## 最长子串的并列解

第 581 条的[题面](../../../runtime/qcip/QCP_examples/LLM_bench/Algorithms/manacher/problem.txt)明确允许并列最长的回文子串。区间规则证明存在一个满足[原始规约](../../../runtime/qcip/QCP_examples/LLM_bench/Algorithms/manacher/manacher.c)的共同出口。它保留达到最大值的位置和长度，写出该位置对应的子串和终止符。

对两个样例，另用 [Rocq](../../../paper/theory/SliceReview.v) 直接检查 QCIP 的逻辑输入、输出和字符串表示。

| 输入 | 全部合法结果 | 依据 |
| --- | --- | --- |
| `babad` | `bab`、`aba` | 两者的带终止符字节串不同。`b` 虽然是回文子串，长度不够。 |
| `cbbd` | `bb` | 只有一个长度为 2 的回文子串，且没有更长的。 |

前一个样例排除了题意要求唯一返回内容的解释。这是对纯关系的独立复核，未生成完整堆模型。自动唯一性查询仍为 UNKNOWN，原有 163 对自动见证的统计保持不变。

新增判定的另 11 条中，578、579、583、590 的唯一性已由原查询确认。按[原有复核](../review/pairs.csv)，573、580、589、591 的工作区允许不同内容，612–614 的排列允许不同顺序。都没有发现违反题意的新例子。

## 同一可见初态要求两个不同的写值

第 388 条 `sac/examples/type128_longdouble.c` 第 12–22 行在 `With` 中声明 v。Require 只给出四块未初始化存储。Ensure 要求前三块分别存入 1、2、3，第四块必须存入 v。v 没有对应的 C 参数，入口字节也没有编码它。

[入口证据](entries.json)中，`388.unbound` 的四个地址分别为 16、624、123520、339824。每块长 16 字节，互不重叠。固定全部可见输入，只把 v 从 `0.0L` 改为 `1.0L`，两个入口都通过重放。两个后件要求地址 339824 分别读出 0 和 1。

若这两个常量在相应的存储模型中可区分，而且从一个终态的同一地址读取同一类型只能得到一个值，就不存在能同时满足两个绑定的正常结果。即使执行是非确定的，每个可能的正常结果也要对所有适用的逻辑绑定满足规约。[EntrySynthesis.v](../../../paper/theory/EntrySynthesis.v) 的 `incompatible_ghosts` 证明这一推论，`load_block_functional` 证明字节块读取的唯一性。工具检查两份入口和每个分支的直接存储要求。宽浮点数的解码仍是前提。

这是**正常返回实现的跨绑定冲突**。来源是类型宽度测试，未给出独立的功能题意。它不计入空出口或已确认的题意缺陷。若接口应当写入某个指定的值，需要通过实参或初态把该值提供给程序。若接口只保证写入后单元已初始化，可以将该值量化在 Ensure 内。

## 凸包顶点可以超出输入范围

取 `O=(0,0)`、`U=(1,0)`、`T=(1,1)`、`D=(2,0)`。输入为按字典序排列的 `[O,U,T]`。以 O 为极点时，尾部 `[U,T]` 也按极角排列。几何谓词同时接受 `[O,U,T]` 和 `[O,D,T]`，均返回 3，拒绝 `[O,O,T]`。**输入点都在凸半平面 x≤1 内，D 却在其外**，所以第二个三角形不可能是输入的凸包。

[convex_hull_lib.v 616–618](../../../runtime/qcip/SeparationLogic/examples/Applications_human/convex_hull/convex_hull_lib.v#L616-L618) 允许正反两种顺序。[Maximality.v 1892–1899](../../../runtime/qcip/SeparationLogic/examples/Applications_human/convex_hull/Maximality.v#L1892-L1899) 要求三点转向一致，且每个输入点都落在输出包内（966–990）。这两项都允许更大的包。补上 `incl hull_out base` 可排除该见证。

**意图依据有强弱之别。** 470 的题注明确要求完整凸包。481 说明去重后构造凸包。465、475 是它们通过 `where(high_level_spec)` 选取的辅助声明。Andrew 的两份声明缺少单独的任务说明，依据来自配套的数学模型。六份声明共享同一个几何谓词。仅凭数学模型更强，无法断定每个辅助接口都打算暴露全部保证。

[HullReview.v](../../../paper/theory/HullReview.v) 直接用原始 Rocq 定义检查上述前提、两个许可结果、拒绝对照和半平面反证，还对任意点列证明两种数学算法只返回输入中的点。对应的模型见 [Graham_Scan_M.v 178–188](../../../runtime/qcip/SeparationLogic/examples/Applications_human/convex_hull/Graham_Scan_M.v#L178-L188) 和 [Andrew_Monotone_Chain_M.v 190–201](../../../runtime/qcip/SeparationLogic/examples/Applications_human/convex_hull/Andrew_Monotone_Chain_M.v#L190-L201)。

下表行号对应 [QCIP 凸包声明](../../../runtime/qcip/QCP_examples/Applications_human/convex_hull/)。所有指针和参数保持不变。点占 8 字节，两个整数分别位于偏移 0、4（convex_hull_lib.v 41–65、2338–2347）。`hull=12288`，入口给出未初始化的输出空间，出口写前三点。有 `pts` 的行取 `pts=4096,n=3` 且数组保持原样。有单独极点的行取 `pivot=4096` 存 O，`sorted_tail=8192,tail_n=2` 存 U、T。各区间互不重叠。

| 编号 | 文件及声明行号 | 人工核对的其余约束 |
| --- | --- | --- |
| 470 | graham_scan.c 443–473 | 输入不变满足排列，输出容量 3，长度 3 |
| 481 | graham_scan_dedup.c 590–620 | 输入不全相同，输出长度等于容量 3 |
| 465 | graham_scan.c 178–206、536–537 | 极点、尾数组不变，容量 3，未写后缀为空 |
| 475 | graham_scan_dedup.c 197–228、725–726 | 同上，取 `n_full=3`，额外的区间 [3,3) 为空 |
| 458、460 | andrew_monotone_chain.c 192–215、382–403、421–422 | 输入已排序、不全相同，保持原数组满足排列与排序要求。输出容量 6，后三点保持未初始化 |

## 重合点的单点答案被排除

取两个相同点 [O,O]。470 允许 n=2、pts=[O,O]。465 和 475 取极点 O、尾数组 [O]、tail_n=1，475 再取 n_full=2。复用上表分离的地址，hull 容量为 2。另三份声明要求输入不全相同，排除了这个入口。

[HullReview.v](../../../paper/theory/HullReview.v#L147) 用原始定义证明，对任何非空输入，几何谓词拒绝所有单点输出。根源在 [Maximality.v 的边检查](../../../runtime/qcip/SeparationLogic/examples/Applications_human/convex_hull/Maximality.v#L979-L990)。当输入为 [O,O] 时，返回 2 并写 [O,O] 或 [O,U] 都可通过。后一种输出甚至含有新点。库中的[去重关系](../../../runtime/qcip/SeparationLogic/examples/Applications_human/convex_hull/convex_hull_lib.v#L620-L625)接受 [O]，而两套数学算法在这个入口保留两份 O。

这给出了修订规约时必须考虑的边界。若同时强制顶点互异和顶点来自输入，却沿用几何谓词，所有出口都会消失。若要求去重，还应为全相同输入允许单点结果。原规约有合法出口，故不计入无出口反例，也不把三个接口算成三个独立缺陷。

## 需要额外结点的正常出口

本节保留人工构造的十二个入口。新版本对全部十二份声明自动生成了[独立的压缩入口](capacity.json)。自动布局从地址 4 紧密排列，允许首址、长度和字段值与下表不同。例如 125 的头部占 8 字节，357,913,940 步各占 12 字节，入口共用 4,294,967,288 字节。出口至少需要 4,294,967,300 字节，超过非零四字节对齐块可用的 4,294,967,292 字节。这个限制来自目标地址范围，与求解器的字节预算无关。

39、42、45 的前后件用抽象映射表示内容。检查器先核对插入保持表示关系和不变量，再推导每个非叶结点至多贡献一个不同的键。对从空映射连续插入 n 个不同键的入口，增长上界和支持集下界均为 n。再插入一个新键后，所有表示的秩都至少为 n+1。第 39 条的压缩入口包含 214,748,364 个结点，出口连同头部至少占 4,294,967,304 字节。第 42 和 45 条分别需要 4,294,967,300 和 4,294,967,296 字节。三者均超过可用的 4,294,967,292 字节。

[AbstractImages.v](../../../paper/theory/AbstractImages.v) 中的 `support_rank`、`all_shapes_at_least` 和 `packed_input` 给出这一通用推导。下表保留独立的人工构造。两种方法确认了同一批容量问题。

在 32 位布局中，int 和指针都占 4 字节，地址上限为 2³²−1（[CommonAssertion.v](../../../runtime/qcip/SeparationLogic/SeparationLogic/CommonAssertion.v) 64–77、206–216、325–326、385–387）。下表地址与宽度以字节计。头部是位置固定的指针槽或队列对象。按给出的首址和步长连续放置结点。

| 编号 | 头部地址 / 宽度 | 结点首址 / 步长 | 入口长度 n | 声明文件与行号 |
| --- | --- | --- | ---: | --- |
| 39、40 | 16 / 4 | 20 / 20 | 214748363 | bst_fp_insert.c 14–33 |
| 42、43 | 16 / 4 | 20 / 16 | 268435454 | bst_insert.c 13–32 |
| 45、46 | 无 | 4 / 16 | 268435455 | bst_insert_rec.c 13–32 |
| 125、735、895 | 12 / 8 | 20 / 12 | 357913939 | dll_queue.c 19–22、25–26、23–24 |
| 229 | 8 / 4 | 12 / 8 | 536870910 | functional_queue.c 25–28 |
| 231 | 4 / 8 | 12 / 8 | 536870910 | functional_queue.c 50–53 |
| 369 | 4 / 8 | 12 / 8 | 536870909，另加尾哨兵 | sll_queue.c 32–35 |

**树。** 取右斜树，键为 0 到 n−1，值全为 0，左孩子均空，末尾右孩子为空。39、40 加父指针，根父亲为空。插入新键 n、值 0。39、42、45 的抽象映射恰将这些旧键映到 `Some 0`，其他键映到 `None`。严格递增保证 `SearchTree`，逐键对应满足 `Abs`。插入后，任何表示都必须为 n+1 个不同的键各保留至少一个结点。见 [BinaryTree.v](../../../runtime/qcip/SeparationLogic/auxlibs/BinaryTree.v) 580–585、862–875、1016–1017、1082–1084，以及 [QCIP 逻辑库](../../../runtime/qcip/SeparationLogic/examples/QCP_demos_LLM/) 中 bst_lib.v 195–204、300–314、373–375 和 bst_fp_lib.v 185–194、313–328、364–366。

**链表。** 元素与新值均为 0，逐个链接，首尾按谓词接空指针。双链表写回前驱。231 将所有元素放在第一条链，第二条为空。369 另留一个数据和链接均为 0 的尾哨兵。见同目录 sll_lib.v 24–42、functional_queue_lib.v 22–27、sll_queue_lib.v 24–31 和 dll_queue_lib.v 34–49。735、895 来自 QCP_demos_LLM 和 QCP_demos_human，表内其余声明来自 sac/examples。

**容量证明。** 结点根址非零，头部之前没有足够空间放下一个结点。设结点首址为 a，步长为 d，则最多能放 `floor((2^32−a)/d)` 个。各行恰好达到上限。即使重排全部结点，再加一个也至少要用到字节 4294967299。[CapacityReview.v](../../../paper/theory/CapacityReview.v) 证明区间容量、紧密布局的存在性、保留旧键并插入新键时的长度下界和表中六组不同的容量实例。递归谓词与区间模型的对应由人工核对。这些入口接近 4 GiB，结论依赖导出的字段偏移、有限地址和正常返回要求。部分正确性允许分配失败后不返回。

## 复现

使用与本机 Rocq 匹配且已编译凸包库的 QCIP，第二个参数为 [声明回归](../README.md) 的输出目录。省略第二个参数时只检查证明。

```sh
paper/scripts/check-reviews.sh "$QCIP" .spectest/first
```

脚本对照几何库源文件，检查 18 份前端布局，运行 `coqchk` 并核对 20 个命题的假设。源规约到数学条件的选择、内存构造和意图判断未由这些定理自动验证。
