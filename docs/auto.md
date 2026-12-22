# Auto 规约测试后端

`run`、`check` 和 `run_job` 默认先运行原生执行器，再由 Auto 检查尚未解决的入口和剩余验证条件。入口绑定、判定后端和是否启动交互证明是三个独立选择。

```sh
python3 -m pip install -e .
python3 -m spectest run sample.c --function read --output-dir out/read
python3 -m spectest check job.json --smt-timeout-ms 2000 --rocq-timeout-ms 20000
python3 -m spectest check job.json --backend native --output-dir out/baseline
```

省略 `--binds` 时，`run` 尝试按 Require 构造初态。JSON 作业用顶层 `auto_bind` 控制这一步。Auto 只在证据齐全时处理剩余验证条件（VC）。对自动构造的输入，两种策略都要核对执行器给出的初态。inline 还要核对返回值和最终内存。

Python 使用 `run_job(path, backend="auto", smt_timeout_ms=2000, rocq_timeout_ms=20000)`。只取基线用 `backend="native"`。已有的原生报告可交给 `run_auto` 重新求解。命令行与 Python 共用相同的预算范围，每次查询或内核检查为 1 到 60000 毫秒。旧空间求解开关、Python 参数和可选安装包均已移除。

[原生结果与独立路线](#auto-与-itp-的独立对照) · [求解规则](#调用与判定) · [报告和证据](#产物与证据) · [401 条规约复测及历次对照](evaluation/concrete-instance.md)

## 两种策略共用具体入口

`auto_bind` 补全未指定的 C 实参、逻辑变量和类型参数。两种策略按同一顺序生成候选，使用相同的 inline 探测过程。探测只用于选择输入，正式运行会按指定策略从头检查。报告中的 `arguments`、`bindings`、`type_bindings`、`target_layout` 和 `instance.initial_memory` 可用于比对实际入口。只有原始 Require 成立，入口分支有效且初始堆可读取时才确认入口。

| 执行策略 | 进入函数之后 | 如何看待 PASS |
| --- | --- | --- |
| inline | 展开可用函数体和循环，记录一次返回及终态堆 | 在该次执行和报告列出的外部效果下，安全性和出口检查通过 |
| modular | 在调用、断言、循环处使用契约或不变式推演，保留未修改的堆 | 在该入口及边界假设下，所选范围的义务成立 |

两种策略下，`entry-exit` 都检查入口、运行安全和出口。若还要检查边界本身，使用 `all-boundaries`。modular 设置 `entry_only=true`，接纳入口后设置 `entry_confirmed=true`。它的 `execution_completed` 反映符号推演是否结束，`instance.complete` 始终为假。缺少可用的不变式分支、边界变量超出作用域或无法确认剩余堆时，保留未决原因。

### 只有声明的外部调用

在 32 位 inline、`entry-exit`、`auto_bind` 同时启用时，执行器先匹配被调函数的 Require，再从调用者已有的同类型单元读取前置存在量。它可以对闭合整数运算求值，或在有界搜索内构造分配、原地写入、释放的见证。按字段路径匹配失败时，只对能由目标布局解析的字段重试数值地址匹配。重试保留调用者的纯条件和绑定等式。

新的分配要与已有单元分离，写入要有同地址、同类型的权限，返回值要符合 C 类型。所选结果必须满足被调方的后置约束。执行器保留调用者未交出的资源，并在 `instance.external_calls` 中顺序记录函数、返回值和后置断言。Auto 对照原生事件计数检查记录。报告中的 `checked-effects/v1` 标明使用了这项能力。模型只展示一个可行环境，外部实现是否遵守契约仍需独立验证。

若外部结果只能保持符号形式，inline 不能把该轨迹计作完整具体执行。modular 一直使用符号契约。普通手工绑定和 `all-boundaries` 的声明调用仍遵循原有策略。

## 调用边界复核

modular 的状态传递依据被调函数的合约。如果合约声称消耗了一块实际仍然存活的内存，仅凭该合约运行的调用者可能通过检查。对于 `all-boundaries` 下已通过且确实使用了本翻译单元函数定义的输入，Auto 另做一次 inline 重放，保留原有绑定、展开上限和目标布局。

只有重放入口可满足、执行完成、安全检查通过，且有实际受检调用对应的被调函数返回合约反例时，Auto 才将最终判定改为 `FAIL`，原因为 `defined_callee_contract_refuted`。反例必须对应原始验证条件。其他断言失败、单个候选分支反例和未完成的重放都不能触发改判。原生 modular 报告保留原结论，最终报告的 `boundary_check` 列出独立重放的路径、摘要及被反驳的义务。未发现反例仍只表示在所选语义和预算下通过。单独运行 `--backend native` 或仅离线处理旧的验证条件不会补做这次执行。

## 已绑定状态的判定

- 大量独立纯析取会使析取范式出现指数个分支。超过原分支上限时，执行器保留标量比较及其布尔组合，继续限制空间分支。读取指针字段、解引用、索引和谓词调用不进入这项合并。
- 调用时缺少匹配的堆帧只能说明搜索失败。执行器另检查可满足的调用路径，寻找分离单元必定重叠或实参所需单元确实可以缺失的证据。具体地址缺少权限时仍报告对应的访问故障。
- 数组下标可按有界整数穷举。分割只替换逻辑公式中的出现位置，保留 C 局部槽位的名字。子查询全部成立且排除已枚举值后的约束不可满足时才能证明原目标。
- 有多个候选分支的原始目标，反例检查会按各自量词作用域重建堆。已消去的绑定不在后续分支中重新引入。链表循环的归纳步骤使用列表连接和反转的等式，退出时根据列表构造子拆分，仍对原始目标检查。

## 谓词的归属与基准准入

不同程序可以定义同名谓词。决定含义的是当前翻译单元、选中的规约及它导入的逻辑库。单独出现的 `Extern` 只给出类型。若作业没有指定库，不能从另一条规约中借用同名实现，也不能把没有定义的命题当作真。

尚未绑定布局时，Auto 对待确认的入口和带短模块导入的未决出口检查原文件、随作业提供的依赖、显式包含目录及指定运行库。对于旧示例的短模块名，只在打包后的示例库中按相对目录找候选。若有多份候选，比较去除注释后的声明序列、导入和作用域命令，递归核对同目录依赖。字段字符串也参与比较。允许封闭的 `Qed` 辅助引理有所增减或证明脚本不同，同名引理的陈述必须一致。这个检查只能确认声明符合上述规则，不能证明任意两个库逻辑等价。

通过检查后，Auto 在工作目录的副本上把导入改为完整模块名。原文件和原生报告保持不变。对已完整执行的作业，还要确认重跑后仍处于相同的未决状态，入口仍为 SAT，实参、规约、逻辑与类型绑定、目标布局和执行记录逐项相同。真正使用的库保留完整定义与证明，按照 C 布局重新编译。`layout.predicate_imports` 保存候选摘要、所选路径、谓词来源和未通过原因。`layout.resolved_report` 指向重新绑定后的原生报告。遇到未解析的布局、缺失声明或冲突时，Auto 不会仅凭候选堆确认入口。

基准收集先检查依赖，再运行测试。对已有作业，可用 [预检脚本](../scripts/audit-qcp-corpus.py) 记录准入名单。检查使用所选规约中的外部命题与空间谓词，以及翻译单元的直接逻辑导入。源码扫描不能确定由函子、重导出或预置库生成的名字时，再由 Rocq 检查可见性。缺少检查环境单独记为 `visibility_unverified`。准入只说明通过了这项依赖检查，无法保证布局、数值约束、递归展开、外部调用和出口判定均能完成。

## 从绑定后的堆建立入口

开启 `auto_bind` 时，若原生执行器没有进入任何分支，且仅留下一个未决的 Require 入口目标，Auto 会尝试检查完整候选堆。目前该检查支持 32 位 `naive_C_Rules`。已确定的原生结果不会进入此流程。单独把历史报告交给 `run_auto` 只会处理已有义务，建立新入口需要运行原作业。

1. 固定目标布局、原始目标文件、库和参数。在绑定后的原始入口目标中保留存在量词、参数与 With 等式、纯约束和空间断言。改变候选绑定时，重新生成该绑定对应的原始入口目标。
2. 在原始目标环境中检查一个蕴含。若状态满足候选堆的全部有类型单元，则该状态满足绑定后的 Require。按布局解析的聚合类型大小作为显式前提记录。检查会展开透明谓词，尝试从指针单元反推存在变量，并验证分离合取。各候选共用入口的 Rocq 时间预算。同一进程中的布局准备、入口和出口检查可以复用已核对过的编译依赖。缓存最多保存 8 组、合计 32 MiB，按编译器、预置库、运行库、模块归属和各文件的内容摘要区分。具体目标、候选和结论均重新检查。
3. 第一个通过检查的候选固定后，用具体单元建立独立入口，保留原函数体、注解、调用合同和 Ensure，重新执行。逐项核对实参、逻辑绑定、依赖、布局和实际初始内存。只要有一项不一致，保留未决结论。不会根据返回值或 Ensure 的判定更换输入。
4. 对完整执行，出口判定可以从实际终态提取列表见证，在原返回目标上检查堆和纯条件。`entry_match` 只记录入口证据。诊断轨迹 `memory_search.physical_replay` 始终单列，不参与结果写回。

### 入口和出口如何匹配

对按地址排列的分离合取，匹配器先用结合律整理顺序，逐项消去相同单元，余下资源和纯条件仍需证明。地址或单元顺序不符时保留通用蕴含检查。验证有限索引时，先证明索引落在可枚举的范围内。对于形如“空列表与未知列表满足某关系”的前提，只有从非空分支推出矛盾后才能代入空列表。

出口可以按地址将实际终态中的连续有符号整数分段。地址空洞、指针和未初始化单元会断开分段。匹配器尝试用入口记录列表中的构造器和字段数将各段还原成列表，也可尝试空列表或整堆见证。分段最多取 64 个整数，最多生成 8 个分段见证，嵌套搜索最多 3 层。每个建议都要在原始目标上证明，包括实际返回值、量词、纯性质和完整堆。

对于入口已经核对的聚合类型大小，出口可使用本次布局库中对应的声明。先核对库内容摘要、目标布局摘要、唯一别名和入口大小前提，再在 Rocq 中检查声明的精确等式类型和完整模块名。证明依赖中实际使用的大小事实记录在 `checked_layout_sizes`。这里只认可该次布局下的大小事实，其他领域公理仍受原有的依赖审计约束。

## 跑道组具体结构体输入复测

在 300 个执行配置中，translation1 和 translation2 分别声明了 30 个专用输入文件。两种执行策略共重跑 120 项，其余 180 项沿用原记录。新记录保留原变体、校验过的专用文件以及入口绑定后实际输入文件的 SHA-256。先前的路线脚本只选择变体文件，translation1 的入口字段没有固定，translation2 另有六个 With 绑定。[本次逐案来源与成本](../benchmark/results/runway__funcs2/tespec/routes.json)

## 跑道组 inline 结构体按值调用（上次全量重跑）

inline 调用按值传递结构体时，执行器将实参临时副本登记为调用方资源。在比较实际返回状态与规约后置状态时，只补回调用前已登记、可确认仍由调用方拥有的字段。遇到可能占用该副本的不透明谓词、无法确定归属的间接地址或后置已给出不同字段值时，保留原证明义务。

在相同的 300 个配置上重跑，得到 216 PASS、84 ERROR。12 个原来未达到预期的 inline 输入均在原生阶段通过了调用规约检查，其中 9 个原为 UNKNOWN，3 个原为 FAIL。两个执行策略各有 108 个 PASS 和 42 个原生 ERROR。本组没有调用 Auto 增量求解或 ITP。另对其他 44 组重放了 2,307 项，所有判定与基线一致。其中 2,306 项符合预期，另有 1 个历史上预期 FAIL 却得到 PASS 的 modular 用例，本次仍为 PASS。[上次全量重跑记录](https://github.com/taylor-swift-13/TeSpec/blob/4c402934575bd49b30dceddc35dc185584ae19b0/benchmark/results/runway__funcs2/tespec/routes.json)

## 跑道组 modular 结构体返回（上一版执行器）

在相同的 300 个配置上重新运行 Auto 路线，得到 204 PASS、3 FAIL、9 UNKNOWN、84 ERROR。第 3 个变体原有 12 个 modular 输入在调用辅助函数时遇到结构体返回类型限制。新执行器完成了这 12 次测试，入口均为 SAT，安全性、后置条件和中间断言均在原生阶段通过。其余 288 个配置逐项保持原结果。另对其他 44 组先前符合预期的 2,306 个确定结果做了回归，1,469 个 PASS、761 个 FAIL 和 76 个预期 CRASH 的判定均与原结果一致。[构建、逐输入状态与成本](https://github.com/taylor-swift-13/TeSpec/blob/c4b4a77f249e95c43020f2a17109655ac882ccd9/benchmark/results/runway__funcs2/tespec/routes.json)

## 跑道组按值结构体入口字段复测（上一版执行器）

跑道组的第 3、4、5 个 QCP 变体在 `Require` 中用六个 `With` 变量绑定 `struct State s` 的入口字段，在 `Ensure` 中保留对实际返回字段的约束。三个变体各有 30 个输入，每个输入在 inline 和 modular 下各跑一次，VC 范围为 all-boundaries。两轮都固定了相同的六个字段值，全部 360 次入口检查均为 SAT。旧规约使用带入口字段常量的用例源码，新规约通过逻辑变量传入数值。

| 规约 | PASS | FAIL | UNKNOWN | ERROR |
|---|---:|---:|---:|---:|
| 原规约，同输入重跑 | 0 | 0 | 156 | 24 |
| 入口字段用 `With` 记录 | 132 | 3 | 21 | 24 |

上次冻结回放中跑道组的 135 个 UNKNOWN，按旧 Goal 哈希定位并按变体、用例和模式关联，本次得到 123 PASS、9 UNKNOWN、3 个非预期 FAIL。旧冻结回放中的修订前测试未为这三个变体绑定六个具体字段，同输入的直接比较以上表为准。

新规约的 132 个 PASS 都由原生阶段判定。另有 9 个 inline 输入在调用边界留下空间义务，12 个 modular 输入遇到不支持的结构体合同返回。3 个非预期 FAIL 均来自第 3 版 `tick` 的 inline 输入 1、3、6，Auto 在内联调用的合同检查中报告父 VC 反例，三次的 safety、execution 和 postcondition 阶段均通过。独立执行 C 时，这三个输入及其他 87 个输入的纯前后条件均成立，该检查只覆盖具体执行的纯断言。第 4 版的 24 个 ERROR 仍发生在把整个结构体用作调用标注的值时。[逐输入结果、对照与成本](https://github.com/taylor-swift-13/TeSpec/blob/1d35ccecad165499d931c3d26a8e5695ef9288d3/benchmark/results/runway__funcs2/tespec/routes.json)

## Auto 的列表见证、公共堆资源和父 VC 反例（原规约冻结回放）

在已有 Auto 结果的 20 组、532 个配置上，按相同输入、执行模式和原始 Goal 回放，得到 290 PASS、101 FAIL、141 UNKNOWN。上一轮的 366 个确定判定逐项保持。新增的 3 个 PASS 和 22 个 FAIL 都与原有测试预期一致。196 个已核对布局的配置按原测试键覆盖旧上下文，每个测试键只计一次。40 次定向 Auto CLI 运行记录了时间和峰值 RSS，均为零模型调用、零 token。[逐配置成本、原始 Goal、见证与重放摘要](../benchmark/results/tespec-unexpected/auto-finite-evidence-replay.json)

- **有限列表切分。** 对后件中必须成立的 `rev(a) ++ b = [1, 2]`，列表拼接允许三个切点。Auto 依次得到 `(a,b) = ([],[1,2])`、`([1],[2])`、`([2,1],[])`，并保留各候选的其他纯条件和完整堆。规则接受两个不同的存在变量、可选的左右反转，以及至多 12 个具体整数。链表反转的 3 个非空输入因此得到 PASS。6 条循环注解的前件均为 SAT，导出的反例查询重放均为 UNSAT。
- **公共堆资源。** 如果相同谓词在原目标的前后件都是分离合取因子，而且实参在两侧指向同一局部对象或整数常量，Auto 可以先证明其余堆的蕴含，再用分离合取的单调性恢复该谓词。此规则只能给出正向证明。两个组的 `split_2` 和 `mergesort_2` 分别多证明一条 VC。
- **原始父目标。** 对受支持的直线标量程序，如果原始父 VC 是多个全称蕴含的析取，Auto 为每个蕴含找一个满足全部前件的实际堆。只有在各个后件备选都要求不同的精确所有权字节数，且既有的来源和栈帧检查通过时，才把这个反例写回测试。由此确认了 `return_owned_local` 的 12 次、`succ_using_incr` 的 7 次、`incr` 的 2 次和 `bad_free` 的 1 次预期 FAIL。
- **量化堆反例。** 当有限精确堆的前后件字节数不同，Auto 可先求一个前件模型，再固定所有权、初始化状态、内存字节及变量，提交含全部原始后件的反例查询。只有重放 SAT 才接受候选。`tick` 以前超时的 202 条局部 VC 由此得到 INVALID，28 条不同的规范化查询均已独立重放。

该次冻结回放剩余 141 个配置，原始义务如下。

| 配置 | 次数 | 证据边界 |
|---|---:|---|
| `runway__funcs2` | 135 | 原始返回 VC 的前件缺少按值结构体的私有栈字段。108 个配置的每个后件备选都要求更多字节。其余 27 个 `tick` 配置中，唯一字节数相同的备选还要求两个标志位均为 1 且总和不超过 1。这些模型解释了 VC 失败，不能归因于源程序违反规约。 |
| `list_all`、`mergesort` | 4 | 两组各有一个拆分和一个排序配置。原始返回路径允许非空尾节点地址为 0，已保存的路径缺少从非空链表恢复该非零条件的绑定。两条排序执行还存在局部变量同名、作用域无法对应的问题。 |
| `array_load` | 1 | 反驳完整父 VC 需要在原始局部数组和标量地址上构造可分离的堆。当前证据未确定这些栈地址的布局。 |
| `down_malloc_up_free` | 1 | 断言后件要求仍存活的局部变量 `res` 的单元，两个原始前件都只有空堆。缺少该栈单元到执行状态的对应证据。 |

## Auto 如何拆分列表并核对堆

Auto 可以从分支中必须成立的整数列表等式推导前缀或后缀。整个列表要有具体元素，拼接的另一段要有确定的长度。例如 `[2, -1, INT_MAX] = prefix ++ [last]` 唯一确定 `prefix = [2, -1]`，逐元素比较还要求 `last = INT_MAX`。Auto 只在相应的作用域内代入切片，把原等式的元素约束和所有堆资源一并交给求解器。这条固定长度规则要求一段的边界已知。对后件中的两个存在变量，可另用上面的有限切分规则。

队列的后件还要求存在正确的头指针、尾指针和中间节点。Auto 从前件已知地址处同类型内存单元的值提取候选见证，沿指针寻找其余候选。它把候选代入原量化后件的一个分支，让 Z3 检查完整前件能否推出这个实例。完整查询包含指针链接、数据值、初始化、内存所有权和地址互不重叠等条件。只有反例查询为 UNSAT 才能据此消解 VC。候选失败时，原量化查询继续参与求解。

`queue_all` 此前未决的 9 个非空入队配置均得到预期 PASS。每个返回 VC 的前件都实际得到 SAT，6、8 或 10 个带类型单元的堆检查均得到 UNSAT，导出的 9 条查询也分别重放通过。20 组 532 个配置合计 287 PASS、79 FAIL、166 UNKNOWN。此前 357 个确定判定全部保留。每次 Auto 的实测成本、Goal 与 SMT 查询哈希见[队列拆分回归记录](../benchmark/results/tespec-unexpected/auto-queue-split-replay.json)。

## Auto 如何排除长度矛盾的列表路径

Auto 在展开路径 VC 的堆谓词之前，检查前件各分支中必须成立的列表等式。它从带整数类型标记的 `nil`、`cons` 和 `app` 计算长度下界；未知列表的长度至少为零。对 `[] = prefix ++ [last]`，左侧长度恰为 0，右侧长度至少为 1。因此这条路径要求 `1 ≤ 0`。Auto 在查询副本上用空间 SMT 检查这个矛盾，并在 VC 记录的 `infeasible_list_branches` 中保存原等式、分支序号和长度依据。

各前件分支单独处理。只要还有可能成立的分支，就继续用原后件检查其堆资源。例如 `[7] = prefix ++ [last]` 有解，可以取 `prefix = []`、`last = 7`，此时长度检查没有消解任何义务。整次测试沿用原有的入口、执行和父目标覆盖检查。

在 20 组的 532 个回归配置中，队列空输入的 3 个配置从 UNKNOWN 转为预期 PASS，之前的 354 个确定判定全部保留。回归合计 278 PASS、79 FAIL、175 UNKNOWN。在该次回归中，队列组另外 9 个配置仍需确定列表拆分并检查堆。12 个配置的 Auto 耗时、峰值 RSS、原始 Goal 哈希及判定依据见[逐项记录](../benchmark/results/tespec-unexpected/auto-list-path-replay.json)。

## Auto 归约闭合的 Coq 函数调用

准备目标布局时，teSpec 从纯 Coq 模块的编译接口读取参数和结果类型，并记录原始编译对象的 SHA-256。Auto 遇到显式调用时，可以计算由具体整数和有限整数列表组成的参数。函数按其原始定义执行，支持结构递归、嵌套调用和可计算的良基递归。

例如原始 VC 的后件要求 `sll(p, cn_merge([], [1]))`。Auto 用相同源码重新编译模块，核对编译对象后计算右边的列表，再让 Coq 内核用 `eq_refl` 检查 `cn_merge [] [1] = [1]` 并审计假设。检查通过才把 `[1]` 代回诊断用的后件，再由空间 SMT 判断整个蕴含。原始 Goal 哈希和原始测试输入随报告保留。VC 日志的 `ground_equalities` 记录函数、参数、值和编译对象哈希。

这一步计入 Auto 的墙钟时间和峰值 RSS，模型调用和 token 均为零。相同执行内可以复用已核对的等式。旧记录缺少编译对象哈希、仍有符号参数、编译环境不匹配、超预算或等式核验失败时，继续保留未决义务。该扩展只接在 Auto 的剩余路径 VC 上。

### 前后件中的存在地址

例如，前件给出某个地址 `a` 保存整数 3，后件要求存在一个地址 `b` 保存 3。Auto 可以把前件的 `a` 作为后件 `b` 的候选值。当两侧各只有一个分支、存在变量数和空间原子数相同，Auto 按绑定顺序尝试代入。只有代入后的每个约束都已出现在化简后的前件中，才把这个实例加入 SMT 查询。查询保留原有的存在量词。若后件要求该地址保存 4，这个候选值无法满足要求，求解器仍检查完整后件。

在 20 组共 532 个回归配置中，Auto 得到 275 PASS、79 FAIL、178 UNKNOWN，之前的 330 个确定结果全部保留。196 个有经核对布局的配置复用了同一原始 Goal 哈希。针对 `list_all`、`mergesort` 的 28 个原生 UNKNOWN，先归约闭合函数得到 20 个预期 PASS，再加入存在地址的候选值，得到另外 4 个。剩余 4 个是两组的 `split_2` 和 `mergesort_2` 内联配置。它们都含未绑定的结构体谓词和局部反例，两个排序配置另有同名局部变量无法区分。每次 Auto 实测的时间、峰值 RSS 和原始目标哈希见[回归记录](../benchmark/results/tespec-unexpected/auto-ground-replay.json)。28 次均为零模型调用、零 token。

## 628baeef3d 版本的导入、列表见证和私有栈资源回归

在准备目标布局时，teSpec 可以用 Coq 读取纯 Gallina 辅助模块的导出名称，包括 `Program Fixpoint` 自动生成的名称。Auto 核对源码与名称清单的哈希。只引用其他透明定义的 VC 仍可求解；该版本实际用到不透明函数或常量时保留 `UNKNOWN`。带自定义记号、强制转换或未知命令的模块无法使用这项优化。由整数字段构成的普通 `Record` 声明也可以与无关的堆义务共存。这一步只在准备模块时调用 Coq，不生成 ITP 证明。

对入口纯等式 `whole = prefix ++ suffix`，如果 `whole` 和一端的列表形状已知，另一端的位置就由长度唯一确定。Auto 取出这段列表后，将原等式连同元素值和其他堆约束一起交给求解器。例如 `[] = prefix ++ [last]` 无解。两个未知片段的切分以及后件中需要结合堆结构推导的存在见证还需要额外支持。

按值结构体的字段可以出现在返回 VC 的后件里，而原始前件只保存了返回对象。内联调用也可能在精确堆后件中只保留编译器临时返回对象的部分字段。这两种情形都会产生真实的空间 VC 反例。Auto 保存反例和父目标，在 `auto_route.writeback_diagnostics` 记录原因。只有能独立归因到被测程序或规约的反例才参与整次执行的失败判定。跑道组有 27 次由错误的 `FAIL` 回到 `UNKNOWN`，对应两个不同的原始 Goal 哈希。[逐变体与输入记录](../benchmark/results/tespec-unexpected/aggregate-frame-replay.json)

此次回归按输入、变体和执行模式去重。532 次冻结回放得到 102 PASS、79 FAIL、351 UNKNOWN。另对其中 196 次重新生成经过 Coq 检查的目标布局，得到 153 PASS、43 UNKNOWN，其中 14 次另起作业关闭可选的 guard 投影。12 次因生成模块与预检时的哈希绑定不一致，另外 2 次因原生策略达到 4096 步上限。每次都重新生成和求解该作业的原始义务。两种上下文的 Goal 哈希不同，历史正式评测和成本表继续保留原始记录。

以重新生成的 196 次结果替换相同键的冻结回放，532 个唯一测试键中有 251 PASS、79 FAIL、202 UNKNOWN。330 个确定结果均符合既有预期。202 次未决分布如下。

| 次数 | 仍需的证据或求解能力 |
|---:|---|
| 135 | 跑道组需要把结构体参数副本或临时返回对象的字段与源程序所有权对应起来。 |
| 28 | `list_all` 和 `mergesort` 实际调用拆分、合并或良基递归排序函数。例如 `cn_merge [] [1]` 可计算，当前 Auto 尚不能归约导入模块中的这段嵌套递归。 |
| 15 | 队列 12 次、链表反转 3 次需要为路径 VC 的存在量词构造中间列表，并且同时满足分离堆约束。 |
| 24 | 已得到局部 VC 反例，尚未建立同一反例也推翻原始父目标的其余选择。 |

## Auto 与 ITP 的独立对照

```sh
python3 -m spectest routes job.json --route both --output-dir out/comparison
python3 -m spectest routes job.json --output-dir out/test
python3 -m spectest routes --native-report out/comparison/native/report.json --route itp --itp-replay-only --output-dir out/replay
```

`routes` 先运行一次原生执行器，或者通过 `--native-report PATH` 读取已有的原生报告及其配套产物。原生已确定的输入保留原始判断，两条后续路线均记为 `NOT_RUN`。对于尚有可能改变最终判断的原始义务，两条路线独立读取相同的报告、输入和 VC。默认只运行 Auto。显式选择 `--route both` 时依次计时，选择 `--route itp` 时只运行 ITP。Auto 的判定过程使用固定规则，可以调用本地 Coq 编译器，模型调用数和 token 数均为零。ITP 从原始目标重放匹配的证明源码，必要时调用 `gpt-6.1-sol`，并由本地检查器核验。指定 `--itp-replay-only` 时，仅尝试已有候选；没有匹配证明的执行保留原判，并在 ITP 报告给出 `missing_candidates`。

`--itp-config FILE` 读取独立的 JSON 对象，可覆盖以下默认值。两个超时以秒计，实际配置记录在双路线或 ITP 的 `routes.json` 中。Auto 的单次 SMT 查询默认 2000 毫秒（`--smt-timeout-ms`），每次原始目标的 Rocq 检查默认 20000 毫秒（`--rocq-timeout-ms`）。

```json
{"switch": "qcp-8.20", "agent_timeout": 900, "check_timeout": 600}
```

迁移旧 `routes` 命令时，原先依赖默认双路线的脚本需加 `--route both`，并删除 `--parallel`。将 `REPORT --from-native` 改为 `--native-report REPORT`，将 `--replay-only` 改为 `--itp-replay-only`。原先的 `--switch`、`--agent-timeout`、`--check-timeout` 改填上面的配置文件。

Auto 分别查询入口堆可满足性和路径蕴含。对于绑定的透明定义，在查询副本上化简可解释的定义、列表及空间谓词，保留原始堆语义、量词、布局和目标身份。未知递归尾、无法翻译的语法、超出预算和缺失的原始目标对应关系都会限制自动判定。Auto 的 SMT 判定沿用 `NOT_CHECKED` 证据口径；ITP 的内核证书独立保存。

扩展 Auto 时，规则依据原始 VC 的运算、类型、绑定作用域以及可核对的库定义。程序组、变体名、测试输入 ID 和预期结果只用于回归对照。新规则应覆盖独立构造的正反例，并检查改名、相邻分支或边界值对结论的影响。固定库版本的兼容处理需要单独说明适用范围。现有 `sll_lib` 适配核对库内容哈希，其中的抽象字段地址仍需独立的布局依据。

带类型的空间存在量词 `EX` 在入口和透明断言定义中使用同一套作用域规则。分支内的必要等式可以确定整数列表的结构，所有原等式仍参与求解。已知列表结构即可计算 `Zlength`，元素值可以是符号。QCP 的 `Z.rem` 对任意整数除数都有定义，C 执行的除零安全条件仍是独立义务。取余编码的算术等价性可用 Coq 重放。[取余等价证明](../tools/finite_spatial_smt/rem_abs_encoding.v)

`routes.json` 按执行记录 `native_status`、`auto_status`、`itp_status`。能力比较以实际分流的执行数为分母，分别报告 PASS、FAIL、CRASH、UNKNOWN 和工具错误；有用例预期时另核对逐例匹配数。两条路线对同一输入给出相反的确定判断会列入 `conflicts`。效率比较单列原生成本及两条路线的额外成本：墙钟时间、整个阶段内单个进程的最大 RSS、实际 token。ITP 另列模型、Coq 编译审计及独立内核的成本，命中已有证明源码的任务计入本次重放成本。重放缺少候选、从头调用模型和成功重放应分别标注。

重放存档的逐例对照时，显式指定双路线，并使用空输出目录。例如：

```sh
python3 tools/benchmark/replay_complementary_routes.py read --route both --output out/read-paired
python3 tools/benchmark/replay_complementary_routes.py dll_remove --route both --output out/dll-paired
```

已发布的双路线对照覆盖 `dll_remove` 和 `read`。每个输入分别执行 inline 与 modular。`dll_remove` 的 18 次未决执行在两条路线都得到 PASS，其中 ITP 使用已有证明源码并逐执行通过内核重放。`read` 的 24 次未决执行由 Auto 判为预期的 FAIL；ITP 在本批仅查找匹配证明，24 次均未命中。两组同时保存原始判断、逐执行成本和比较范围。[dll_remove 结果](../benchmark/results/dll_remove/residual-routes/comparison.json) · [read 结果](../benchmark/results/read/residual-routes/comparison.json)

## Auto 对原始目标的内核判定

原生执行器和 SMT 已经解决的目标直接参与汇总。Auto 只为仍未解决、能准确关联到原始规约的目标调用 Rocq。整例的 `PASS` 表示这一次执行通过规约测试。只有单独带 `KERNEL_CHECKED` 的目标获得了内核检查。

对于仅有源码的依赖，Auto 沿 `Require` 记录传递依赖，遇到已有编译对象时停止。私有目录内最多并行编译三个相互独立的模块，共享本次判定的时限。旧样例缺少直接路径时，可以在不同发行目录中按原有的子目录查找。候选源码必须逐字节一致。缺库、同名定义冲突或编译超时都会留在判定记录中。

对具体整数列表，Auto 可从前件数组中取候选见证，尝试全列表区间，并按元素逐次匹配排列中的重复值。对整数下标，先尝试证明上下界唯一确定了值，或证明所有可能值均在 0 到 7 内，之后再分情况判定。范围无法证明时不会截断量词。所有见证都要满足完整的原始目标。

运行下面的命令可以测试仓库自带的校验和规约。每次运行须指定空输出目录。

```sh
python3 -m spectest routes cases/ip_check_cal08/job.json --route auto --output-dir out/checksum
```

Auto 先尝试既有的入口和空间规则。对仍待判定的入口，若只有一个待定入口根，Auto 可在原始 Coq 命题上构造见证或证明它不成立。对剩余 VC，执行器的 `proof_roots` 须能关联到原始接口。Auto 展开 QCP 蕴含和纯断言，用等式代入实际绑定，再尝试构造逻辑证明，或用 `DecidableClass.Decidable P` 实例计算并证明 `P`。测试依赖中定义的可计算实例也可参与。对形如 `∃ l r, l ++ r = xs ∧ P l r` 的纯断言，若 `xs` 是具体列表，Auto 可以枚举其全部切分，构造满足条件的见证，或逐一排除所有切分。[列表切分及变异测试](../tests/test_auto_list_cuts.py)

Coq 在冻结目标及其依赖的上下文中检查完整证明，Auto 逐根审计 `Print Assumptions` 输出及获准公理的身份。

有些 QCP 运行库只分发源码。若清单明确记录没有对象且磁盘上确实没有对应的 `.vo`，Auto 按原逻辑模块名在临时目录编译已固定哈希的源码。它与作业依赖共用编译预算和导入审计。内核通过时，`compiler.compiled_runtime_sources` 记录这些源码的 SHA-256。已有对象缺失、哈希不符、未声明的依赖或不受信的加载路径都会阻止该证明生效。

内核检查要求 `VCPrelude.v` 源码哈希匹配，且在检查前后核对同一份 `VCPrelude.vo`。目前接受仓库随附的对象和 macOS ARM64 上用 Coq 8.20.1、OCaml 4.14.1 重建的对象，具体 SHA-256 见[校验代码](../spectest/auto_original_arm.py)。后者经过两次独立构建，产物逐字节相同，并通过 `coqchk`。证明记录包含实际对象的哈希。其他构建不能据此自动获得信任。

要复核本机对象，在 `runtime/qcip` 的全新副本中移除已有编译产物，并从副本的 `SeparationLogic` 目录运行以下命令。将作业的 `qcp.qcip_root` 指向副本的根目录。仓库内的发布文件保持原样。

```sh
set -- $(cat _CoqProject)
printf '%%.vo: %%.v\n\tcoqc -q %s $<\n' "$*" > rebuild.mk
coqdep "$@" $(find . -name '*.v') >> rebuild.mk
make -f rebuild.mk Verification/VCPrelude.vo
coqchk -silent "$@" SimpleC.Verification.VCPrelude
shasum -a 256 Verification/VCPrelude.vo
```

一个返回值的负证书需要证明每个原始根的否定，覆盖其中所有析取分支。当前这条反证规则处理已完成的具体 inline 执行，要求入口 SAT、诊断的 LOCAL 和堆为空，且原始蕴含的前件为 `TT && emp`、后件为纯断言与 `emp`。各分支须给出相同的绑定。支持 `Z`、`bool` 及最多 128 项的字面量 `list Z`，反例记录绑定值与实际 QCP 空状态。调用只有契约的函数时，执行范围会标为 `inline-with-symbolic-contracts`，超出这条反证规则的范围。整例产生返回规约失败还须通过父目标覆盖和 safety 检查。开放量词、缺少可计算定义或实例、堆义务或预算耗尽都可能留下 `UNKNOWN`。

`auto/report.json` 的 `results[].auto_route.entry` 保存入口证据，`results[].auto_route.results[].artifact` 指向逐 VC 的 JSON。新判定路径成功时，证据含 `proof_roots`、原始 `goal_sha256`、`proof_program`、证明程序哈希和审计过的 `assumptions`，并标为 `KERNEL_CHECKED`。内核尝试未决时，`original_decision` 保存超时、编译失败或见证不适用等原因。整例的 `evidence.certificate` 在 Auto 更新结论时为 `NOT_CHECKED`。编译依赖、检查原始目标和审计均需本机时间，计入 Auto 路线耗时。`--rocq-timeout-ms` 默认 20000 毫秒，每次内核判定的依赖和目标编译共享该次预算。一个用例可先后尝试多条 VC、正证和反证，整例耗时可以超过该值。

在同一原生报告上复测，`CheckCal08Fun` 的 `empty`、`singleton` 和 `wraparound` 由 `UNKNOWN` 变为 `PASS`，三条返回 VC 均获得内核正证。另一项定向检查使用返回原参数的函数和后置条件 `Z.testbit result 1 = true`。输入 2 得到 `PASS`，输入 4 得到 `FAIL`，两条返回 VC 均有内核证书。[校验和作业及具体绑定](../cases/ip_check_cal08/job.json) · [入口正反例](../tests/test_auto_entry_decide.py) · [返回正反例及作用域测试](../tests/test_auto_decide.py)

## 让外部谓词使用本次 C 程序的字段布局

已有作业可以显式生成一个使用目标布局的新作业。选择声明谓词的 Coq 模块，可重复传入 `--module`。准备步骤从原作业读取实际布局，使用兼容 QCP 运行时的 Coq 8.20 编译整份库及其原有引理。当前环境的 `coqc` 版本不符时，可以通过 `--coqc PATH` 指定编译器。

```sh
python -m spectest prepare-layout-job job.json --module MyPredicates --output prepared
python -m spectest routes prepared/job.json --output-dir results/target-layout
```

`layout-job.json` 记录源库、活动模块、文件哈希及布局哈希。新 VC 直接导入活动模块，Auto 和 ITP 因而读取相同的谓词定义。运行时核对实际布局、运行时版本、库文件哈希及目标的导入关系。字段地址只在声明该定义时已经绑定计算布局的作用域内展开，支持字段地址作为存储位置、值或辅助谓词的参数，以及结构体内嵌字段。无法解析的字段保留未知。

准备新作业时，teSpec 也检查所选库中由 C 规约声明的谓词。若某个构造子分支蕴含与存在量词见证无关的纯条件，准备器用 Coq 检查 `P = (P && 条件)`，并在程序实际的 Coq 导入环境里核对符号和记号。例如非空链表节点要求地址非零。执行器通过已有的专用规约化接口，在常规策略丢弃谓词前保留该条件和原有堆资源。规则对 inline 和 modular 都生效。每个准备目录的 `layout-job.json` 记录通过检查的谓词、规则数量及未通过的候选，`guards/` 保存实际启用的策略和对应的 Coq 源文件。要在既有用例上启用，请从原作业重新运行上面的准备命令，输出到新目录。

旧作业和旧证书属于原先的地址语义。比较两种设置时应按证明上下文区分结果。每个准备目录可复用已检查的字段布局。Auto 决定尝试原始目标时，会另外调用 Coq 检查该目标。

在 `list_all` 和 `slf_sized_stack` 的 94 次字段布局回归中，开启已检查的纯条件规则后，原有 62 次 PASS 保持，32 次 UNKNOWN 转为 PASS。94 次均由 Auto 完成入口判定，未调用测试 ITP。这批回归单独使用新生成的 VC，历史结果与正式成本表按原执行保留。

## 调用与判定

Auto 先核对结构体布局与依赖，执行器在原始程序上处理分支、循环和调用。Auto 随后读取相同执行的 JSON、Coq 目标和清单。达到上限、执行中断或来源不明的事件保留原始结果。入口到出口模式允许只记录函数体内联执行。检查中间契约时仍核对调用与契约事件。

Auto 只对待判定的 VC 工作。直接导入和定义展开后都经过同一套堆编码、存在变量见证搜索、超时处理和反例回放。每条验证条件按原生 kind 选择堆语义。

| VC kind | 空间解释 |
| --- | --- |
| return、entailment、which_implies | exact，保留完整堆义务 |
| partial_solve | frame，允许剩余资源 |
| 后件显式为 `Q ** memory_rules.truep` 的 entailment | frame；原始公式本身要求存在满足 Q 的子堆 |
| safety | 纯后件，按 frame 编码；后件 LOCAL/SEP 非空则拒绝导入 |
| 其他或语义无法确认 | 逐条记录 UNKNOWN，保留 ITP |

新增 kind 的单条判定不等于已完成其 Coq 父目标绑定。尤其 partial_solve 的
`_pure` / `_aux` 与自动父目标结构不同，不能仅扩展目标名正则就清除整组 ITP。
仍未建立完整映射的组不因此变成 PASS。

适配层依据已核对的原生 VC kind 显式传递 exact/frame 模式；不会根据是否经过
循环决定模式。
支持 `store`、`has_permission`、具体长度内置数组 `full` / `undef_full` / `seg` / `undef_seg`，
以及有限 `missing_i`。后者按库定义拆为缺失索引前后的数组段，要求完整列表长度
与范围一致且 `lo <= i < hi`；未知长度、未知索引或越界保留 UNKNOWN。

非空 LOCAL 只接受每侧无重名的 `Temp name expression`：每个目标绑定都必须在
每个前件分支中具有同名同表达式，表达式不得依赖局部存在变量。所有绑定都保留
为环境符号与逻辑表达式的纯等式；新增/变更目标绑定、影子变量歧义和符号冲突
拒绝导入，不丢弃 SEP 中的真实存储资源。64 位 PtrArray 尚未建立与当前库固定
步长一致的解释，保留 UNKNOWN；普通 64 位指针单元不受此限制。

递归谓词、自定义函数、不支持的布局、缺少依赖、异常、超时均保留 ITP 后备。
支持新旧原生打印形式：内建列表的 `{Z_1}` 类型参数、裸 PTR，以及按目标布局和
存储类型计算步长的三参数 pointer_offset；旧四参数形式核对显式步长。
前件 EX 名称与后件自由变量交叉时，未建立原生共同绑定映射则保留 UNKNOWN。

反例写回另有作用域检查：exact entailment/which_implies 的前件 LOCAL 绑定在后件
消失时，当前 JSON 缺少完整的局部栈 frame 与父目标替代分支关联。即使原始查询 SAT，
也只保存 `solver_status=INVALID` 和反模型，正式 VC 保持 UNKNOWN，原因是
`local_stack_frame_requires_original_obligation_check`。不删除栈单元、不推测 frame、
不修改预期；原始 exact VALID 不受该反例限制。

- 语义和作用域检查通过的 SAT 反例对应 INVALID VC；具备执行判定条件时才汇总为 FAIL。
- 完成执行、入口 SAT、各阶段通过且原始目标全部得到覆盖时，才可把执行改判为 PASS。
- 使用原生打印的 `proof_roots` 关联原始 Coq 目标、模块接口和清单。行号和数量无法确定父目标。文件、布局或身份不符时保留原判定。
- 反驳含多个选择的父目标需要覆盖所有选择。局部反例只作为诊断保留。对于可解释的具体数组，Auto 可以按目标布局还原常量字节偏移，在相同实参下逐支回放完整内存模型。

## 产物与证据

默认输出的 `report.json` 记录最终结果、`native_report` 和布局准备状态 `layout`。原生报告、`executor.json`、Coq 目标和原始清单保留在各自的路径。复测同一输出目录时按报告里的路径读取当次证据。

- `results[].auto_route` 保存原生结果、原始目标的归属、入口检查、各次求解和剩余证明任务。
- `vc_results[].auto_decision` 指向对应 VC 的 JSON 及其 SHA-256。记录包括原始输入、判定理由和可用的反例。产生 SMT 查询时保存 SMT-LIB 和摘要。
- `residual_vcs` 与 `vc.residual_goals` 保留原始完整清单。`itp_vcs` 列出判定仍需的任务。Auto 不启动证明代理。
- SMT 判定使用 `NOT_CHECKED`。原始目标的内核判定单独标为 `KERNEL_CHECKED`，该标记仅覆盖核验过的目标。

## 测试位置

- 主流程集成回归：`tests/test_auto_backend.py`。
- return 原始产物绑定回归：`tests/test_spatial_return_binding.py`，实际原生正例及文件缺失/修改负例。
- 编码模块单元测试：`tools/finite_spatial_smt/test_*.py`，包括通用 missing_i 和 LOCAL 的正反例。
- 已完成组实际回归：`tools/finite_spatial_smt/regress_completed_groups.py`，读取发布的基线并
  在全新目录实际执行 OFF/ON，不覆盖旧源、预期或证据。旧 UNKNOWN 的新判定对照既有 ITP，
  不把旧 Coq 证书搬给新执行；空间 SMT 结果仍为 `NOT_CHECKED`。
- 2026-10-18 接入结果：见 `benchmark/results/spatial-smt-regressions/`；首轮 array_load
  两客户端先导实验另存 `benchmark/results/spatial-smt-integration/20261018-array-load-pilot/`。
- 2026-10-18 接入与验证说明：[中间断言与有限数组接入](spatial-smt-annotation-array-integration-20261018.md)。
- 初次 return 接入测试：`tools/finite_spatial_smt/results/20261015-integration/`。

这些组件测试不计入程序 benchmark，也不覆盖历史 benchmark 测试分类。

## 2026-11-06 Python 接入检查（原执行器 020aae13fbe1）

- 78 项调度、真实循环、结构化义务清单及原生集成回归通过；137 项导入器回归通过。
- 22 组、901 输入对的 inline/modular 共 1802 次原生运行，同一批不可变结果分别
  交给旧、新后端。46 个预期 ERROR 和所有原始 VC/Coq 文件保持不变；没有重新运行
  CN/Fulminate、ITP 或内核证明，也不覆盖正式组成本。
- 旧后端已符合预期的 1796 条全部保持；modular translation7 和 translation12
  分别由 UNKNOWN 转为 PASS、FAIL。最终 1798/1802 匹配。
- 该轮发现四条既存缺口（已由下述原生修复解决）：translation9 两策略原生 FAIL（预期 PASS），inline
  translation7/12 为 UNKNOWN（预期 PASS）。局部栈作用域不完整的反例没有误报 FAIL。
  此次不修改它们的程序、规约或预期，也不声称全量 benchmark 已通过。
- 热后端的 1802 次调用总耗时由约 0.402 秒变为 0.993 秒；有未决 VC 的调用中位数
  为 5.65/5.60 毫秒。新增时间集中在此前未编码的数组 VC。开发机负载未受控，
  这些数字仅为开销核对，不是正式性能评测。
- 曾运行的更大组件套件中，旧 `test_no_unconstrained_list_length_guess` 断言
  与有限列表展开行为不符。现有组件测试分别覆盖 `IntArray.full` 由 `store_array_Zlength` 确定长度的情况，以及只有长度下界时保留未知的情况。

该轮只改 Python 接入与测试，未修改执行器二进制和 sac 源码。临时回放树不提交。

最小回归与异常收据：[current-executor-replay.json](../benchmark/results/tespec-unexpected/current-executor-replay.json)。

## 原生绑定与断言目标修复（db632c3ceb）

后续原生修复在函数体语义分析前绑定所选入口规约的 With 变量，避免断言捕获
其他规约的同名变量 ID；并在模板展开后恢复观察目标的局部地址映射与已有 C 标量
栈资源。不会改写实际执行状态、补齐任意用户堆或删除原始证明义务。

新发布二进制定向复核 translation7/9/12 的 inline/modular 共六次：前两者均 PASS，
translation12 为 inline PASS、modular FAIL，全部符合原有预期且无需 ITP。
137 项 teSpec 定向回归、608 项 sac 回归通过；新增六项回归含 15 个执行配置，
另经 ASan 检查。该次不重跑 1802 次历史回放，不覆盖正式组成本或证明证书。
上述反例作用域保护仍保留；递归谓词等能力边界没有扩大。

## 内联辅助函数与递归帧修复（b36b30773c）

修复辅助函数原始 With ID 与本次调用实例的连接，覆盖显式 where 绑定及当前函数内
同名同类型的多规约变量。两阶段替换隔离嵌套、递归调用；先完成被调用函数的局部
地址准备，再合并调用者 frame，保留旧栈地址及全部 SEP/PROP。
这些是原生观察目标的修复，空间 SMT 编码和反例写回保护没有放宽。

当前发布版本通过 147 项 teSpec、608 项 sac 回归；16 项入口/断言测试的 36 个配置
另经 ASan 检查。translation7/9/12 的六个控制结果保持原预期。未重跑整组评测或 ITP。

## Which-implies 前件适用性

inline 的观察检查同时保留当前状态对注解前件的适用性检查和注解自身的蕴含检查。
QCP 匹配无法决定前件时，生成真实的 `P |-- EX with, Q ** memory_rules.truep`，
继续原执行；不会伪造匹配成功或丢弃这条义务。空间后端仅将已确认内存模型的无参
`naive_C_Rules.truep` / `naive_C_Rules64.truep` 顶层后件 SEP 解释为 frame。
前件 truep、模型不匹配、嵌套/带参使用、exact/frame 混合析取均保留 UNKNOWN。

不可能的纯前件和缺资源前件现在为 FAIL；不透明谓词的前件保留 UNKNOWN 和原始 Coq
证明任务。原有反例写回保护及其他义务覆盖检查继续生效。147 项导入器回归和新增
10 个原生观察控制通过，完整定向 teSpec 套件为 157 项；不覆盖历史正式评测结果。

生成的原始 Goal 通过补齐运行时 `SimpleC.Verification.VCPrelude` 导入入口恢复可编译。
兼容入口只重新导出现有定义；不改原始 Goal、不加入新假设。专用纯控制例的三个原始
目标完成证明、闭合假设审计和递归 `coqchk`；frame 控制仅核对原样编译，不宣称它已证明。
这项兼容检查不将空间 SMT 的 `NOT_CHECKED` 改写为 Coq 证书。

## 已完成执行的边界诊断

`modular_boundary_frame_unknown` 可能伴随完整执行和已生成的原始 VC。调度器须检查执行完成、符号边界事件、残余根及原始文件绑定，再把完整待定义务送入执行后的 Auto；不能仅凭诊断标签跳过求解。Auto 仍需覆盖全部原始父义务，未完成的执行或不完整义务不能提升为成功。共享准入修正不改变 ITP 证明规则；ITP 继续显式选择，在线执行不调用 ITP。

若没有任何残余，只有所有原生阶段/VC 有效、入口 SAT、完成标志为真，且原始接口与自动义务清单、源和文件哈希相符时，teSpec 才清除遗留的边界 UNKNOWN 标记。这个复核不调用 SMT、Auto 或 ITP。原始执行器状态仍保留在 `executor_reported_status` 和 `native_boundary_finalization` 中；原始 Goal 和自动证明文件不修改。这属于原生测试结果归并，不是 Coq 内核证书。

## 有界符号整数的穷尽分解

Auto 在空间编码因符号数组长度或有限列表长度而无法继续时，可以尝试整数分解。此步骤在执行结束后进行，不改变执行状态或原始 VC，也不调用 ITP。

从单一前件的全部可解析纯条件建立 SMT 查询。候选必须是空间项中出现的自由整数；前后件的存在变量、LOCAL 环境条目、导入常量和引号中的名称均排除。逐次求模型并排除已找到的整数值，只有最终 UNSAT 才说明枚举覆盖了纯前件允许的全部值。纯条件是完整堆前件的必要条件，因此这个枚举可以多检查不可能的堆分支，但不会遗漏合法堆。

例如前件包含 `0 <= j && j < 3`，空间后件含 `repeat_Z(0,j+1)`：必须完整检查 j=0、1、2。每一支仍走同一完整空间求解器，检查该分支的全部前后件。只有全部 VALID 才产生 VALID，随后仍须通过原始父义务覆盖和回写检查。一个分支 INVALID 不直接提升为父 VC 或整次测试的反例；UNKNOWN 也不能变成成功。

当前每次尝试共享剩余查询预算，最多穷尽 64 个值。范围无上界、超出预算、语法/作用域不支持或任一分支未通过时保留 UNKNOWN。候选、全部值、覆盖 UNSAT 查询和各分支结果保存于决策产物，证书仍为 `NOT_CHECKED`。这是一条通用的有限域证明规则，不按程序名、地址或测试长度特判，也不是边界采样。组件和实际循环回归见 `tests/test_auto_finite_cases.py`、`tests/test_modular_frame_transfer.py`。

## 原始父 VC 的完整有限模型反例

Auto 对原始父目标的反证增加了有限模型路径，补充原有的堆大小差异规则。对于“forall ...，P |-- Q”构成的析取，必须让每个析取项都失败；不同析取项可用不同堆。本实现保守地共享标量、列表和地址解释，分别编码每项的完整前件与后件否定，联合 SAT 后再固定所有字节堆和标量回放 SAT。存在量词后件仍由完整编码处理，不能用选错一个见证来反证。

列表仅在固定有限长度内表示为元素变量。原始局部地址项作为共享的未解释值，必须与同一原生 VC 的 LOCAL 作用域 ID 及 C 声明对应。对象字节范围和 ABI 对齐逐项检查；候选地址的分离要求只限制反例搜索，不加入原始 VC 的证明前提。没有默认地址、没有固定相邻布局，也不将单个辅助目标 INVALID 直接回写为整次 FAIL。值反例规则还要求每个前后件分支具有相同的具名 C 对象字节足迹，避免被擦除的局部 frame 造成伪反例。

该路径目前只用于 modular 的已完成执行：入口恰为 Require emp，无形参和额外逻辑/类型输入，安全阶段已通过，候选前的 VC 全部 VALID，源码是无分支、无递归的标量/定长数组片段。C 头文件须仅含规约注释。分支、宏、聚合、未绑定输入、范围越界、歧义作用域、导入定义或预算不足均保留 UNKNOWN。原始文件与依赖哈希、父根覆盖及其他回写保护继续生效。

此证据标为 NOT_CHECKED，表示支持内存模型中的完整父 VC 反例，不冒充 Coq 内核接受的否定证明。Auto 不调用 ITP。实现及正反控制见 spectest/auto_parent_model.py、tests/test_auto_parent_model.py；Auto 依赖 pycparser，用其 C AST 拒绝不在支持片段中的程序。安装现有 spatial-smt 依赖组即可包含它。

## 已知区间长度与任意列表内容

Auto 可从锁定运行库的内置数组 seg 谓词推出 Zlength(list)=hi-lo。对于 cons 前缀，可进一步推出尾列表长度。存在列表在自己的量词范围内增加该必要长度事实，由原导入器产生存在元素；前件中的自由列表则用任意自由元素元组表示，覆盖固定长度的全部列表，而非选择一个具体内容。

仅改写求解查询副本，全部原始父义务和回写保护保留。导入定义、同名局部环境项、歧义量词、冲突或超预算长度不会获得无根据的展开。其他符号长度原子不妨碍使用已知的列表长度；它们仍需完整有限分解。模块为 spectest/auto_segment_lists.py，正反控制包括任意非零元素、空区间、不同堆足迹、存在变量遮蔽及冲突长度。ITP 与原生 QCP 均不改动。
