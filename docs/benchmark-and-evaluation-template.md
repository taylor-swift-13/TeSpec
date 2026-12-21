# 以 read 为基准的 benchmark 与评测产物模板

当前每组使用同一 [存储规范](benchmark-storage-policy.md)。读取 `result-cost.json#/current_evaluation`，或查看同目录的 CSV 和 Markdown。新增实验只在 ITP 路线调用 `gpt-6.1-sol`（medium），全部尝试分阶段记账。下文的原始 read 批次保留当时的模型与成本口径。

全矩阵比较将历史四工具归档状态与本轮独立测量分开。查看 [同输入交叉表与同原生 VC 成本](../benchmark/results/paired-tool-comparison.md)。`tespec/auto-remaining.json` 记录此前未覆盖的输入；`tespec/auto-on-itp-roots.json` 记录对原始 ITP 输入和 VC 重跑 Auto 的实际耗时、峰值、token 和输出。两份原生报告哈希不同的费用不作逐执行效率比较。Fulminate 无显式合同、合同不同、不同预期与兼容源码的处理见[审计](../benchmark/results/fulminate-coverage.json)。`qcp/standalone/` 保留独立 QCP 对原始主模块的生成结果、完整证书或原始拒绝原因。

以作业启动 `python3 -m spectest routes JOB --output-dir OUT` 时，默认 Auto 在生成 VC 前发现使用抽象 C 字段地址的导入谓词，按该作业的目标布局重新编译相关库。布局绑定记录在 `routes.json#/auto_layout`，包括目标布局、原始和实际模块哈希、时间、最大进程 RSS、模型调用数与 token。布局准备可由同一源码、函数、架构和执行策略的一批输入共享，成本按批计一次。已有布局作业继续验证原绑定。新作业的 `--route both` 共用绑定后的 VC，回放 `--native-report` 始终使用报告原有的定义。

独立 Auto 作业可以使用已由 Coq 证明的谓词投影。最终 VC 新增生成模块时，Auto 按本次实际字段布局检查对齐引理，并在最终导入环境中重新编译投影及其名字绑定证明。复核失败会重新执行无投影的布局作业。复核成本包含在原生执行中，单列时不能再加一次。双路线共用的原生作业继续采用无投影的布局，以保持同一套原始 VC 可比。对旧原生报告的回放沿用该报告的上下文。

本次默认 Auto 布局批次见全局索引的 `default_auto_measurement`，变更组的 `tespec/auto-layout.json` 保存旧新 VC 标识、逐输入结果、分支及成本。相应的组成本表用 `default_auto_layout` 区分这批阶段。原 VC 的双路线对照和 ITP 证书继续按原哈希引用。

带投影的独立 Auto 专项归档在全局索引的 `auto_guard_measurement`。每组 `tespec/auto-guards.json` 保留逐输入旧新 VC、投影复核、原生分支和成本。使用 `python3 tools/benchmark/regress_auto_guards.py --scratch NEW_DIR` 重现目标集和此前匹配集。用同一目录执行 `--retry-timeouts` 可按相同预算串行重试一次超时目标；`--publish` 同时保留首跑和重试证据。残余 VC 的量化堆查询超时时，Auto 可从已有的带类型堆单元构造存在见证，代回完整后条件并检查反例查询是否不可满足。

原生诊断的同名局部变量缺少作用域标识时，独立 Auto 回到哈希锁定的原始 VC。堆匹配采用原始栈槽表达式，并允许不同符号的地址相等。对于可判定的纯条件与空堆分支，Auto 构造固定形式的 Gallina 证明项，由 Coq 在原环境中检查整条目标的类型。每条目标的证据单独标记，原生和 SMT 判定继续沿用各自的证据口径。

当前批次可以分两次执行双路线，先测原生与 Auto，并保留同一份不可变原生报告，再用 `--route itp --native-report` 做独立 ITP。复用执行键和原始报告哈希必须一致。

```sh
python3 tools/benchmark/measure_current_executions.py --scratch "$RUN" --workers 4
python3 tools/benchmark/replay_current_executions.py --scratch "$RUN" --workers 2
python3 tools/benchmark/complete_current_itp.py --follow --scratch "$RUN" --windows-python "$WINDOWS_PYTHON" --task-root "$MODEL_TASKS"
python3 tools/benchmark/collect_current_itp.py --scratch "$RUN"
python3 tools/benchmark/publish_current_tables.py
python3 tools/benchmark/audit_current_tables.py
```

`RUN` 是 WSL 的本次运行目录，`WINDOWS_PYTHON` 是可由 WSL 调用的 Windows Python 路径，`MODEL_TASKS` 是专门用于本轮证明材料的 Windows 挂载目录。单独复现异常使用 `--reproduce --group GROUP --variant VARIANT --case CASE --strategy STRATEGY`，输出写入指定 scratch。历史证书的模型费用和本轮 Coq 重放费用分开记录。


本规范以 2026-10-15 已完成的 `read` 程序组为实例。新增程序组复用其数据结构、评测流程和统计口径；变体数量、测试输入和证明方法按程序调整，不固定正负比例。

来源收录的 76 个 CN 文件已归入 45 个程序组；本文件的完整评测实例是 `read`，不表示其他组已经完成。

当前可执行策略见 [benchmark/protocol.json](../benchmark/protocol.json)。benchmark 与 results 的唯一现行存储规则见 [存储规范](benchmark-storage-policy.md)；本文带日期的历史实验说明不覆盖该规则。`read` 的程序入口为 [程序组清单](../benchmark/programs/read/manifest.json)，结果入口为 [结果索引](../benchmark/results/read/index.json)，四工具总表为 [comparison.csv](../benchmark/results/read/comparison.csv)。

## CN → QCP 严格翻译与配对

当前任务以 CN 每个来源变体为语义基准，保留 CN 原规约，将其严格翻译为 QCP。不能为了通过验证而加强前条件、削弱后条件，也不能因为程序实际保存了数据，就给 CN 的弱规约补上数据相等。强、弱规约分别配对；同名文件、相同返回值或两边验证通过都不构成规约等价证据。本节替代此前与此冲突的配对口径。

每条配对固定 CN/QCP 函数、实现、规约与目标内存布局。逐项检查合法入口、资源所有权及初始化、别名、空/非空分支、返回值、旧值与新值、存在量化自由度、资源交还，以及对应调用合同、不变式和断言。使用 QCP 的形参入口值规则；`With` 用于入口堆内容等必要逻辑量，不为已经可用的标量形参重复引入别名。

`manifest.json` 保存源码身份，`evaluation-plan.json` 保存变体配对与输入。需要显式审查记录时，在组内保存 `contract-alignment.json`，绑定实际源码与函数规约哈希，写明自然语言对应关系、已审查范围和待审查范围。`REVIEWED_STRUCTURAL_CORRESPONDENCE` 表示逐项语义审查，不能宣称已完成跨逻辑形式化等价证明。未审查、无法表达、缺少语义桥接的范围明确记为待办，不进入同规约比较。每个 CN 来源变体都要有对应项；不能通过改配对掩盖遗漏。

仅主程序做 CN/QCP 全称验证，沿用原始 VC、完整证明、假设审计和独立内核检查要求；其余变体做多输入测试。源码或规约改变就使不匹配的旧证据失效。只改配对元数据时，必须审计实际源、输入、预期和执行任务完全相同才能复用结果，保留测量时的原计划哈希与成本，不能把共享测量重复计费。测试模型调用仍只限 ITP 路线，当前规约对齐先不重跑 ITP。

`array_load` 的[对应关系](../benchmark/programs/array_load/contract-alignment.json)区分仅交还数组所有权、保持内容并返回指定元素两类。辅助函数配对的审查不覆盖 `main` / `verify_main` 客户端。执行 `python3 tools/benchmark/audit_contract_alignment.py --group array_load` 检查源码、规约、输入与复用证据的绑定；该检查器不自动证明任意 CN/QCP 规约等价。

## 当前 teSpec 测试口径

新增的效率与能力对照显式使用 `spectest routes job.json --route both --output-dir DIR`，只测 Auto 时省略 `--route both`。两条路线共享同一份原生执行，Auto 的正式测试结果只包含原生与自动空间 SMT；ITP 是对同一批未决输入的独立对照。历史表中“包含 ITP”的成功数仍属于当时的评测。inline 和 modular 各冻结一次实际执行，不把后端数计入输入分母。

每组列出原生状态、Auto 和 ITP 在共同未决输入上的状态矩阵、各自逐输入预期匹配数，以及三者分别的时间、最大进程 RSS 和实际 token。单列从头生成的证明、重放已有证明的执行和缺少候选的执行。`--itp-replay-only` 缺少匹配证明只能说明本次没有可重放的候选。两条路线依次计时，并以一次执行的所有原始待定 VC 为一个 ITP 任务。复现入口见[独立路线说明](auto.md#auto-与-itp-的独立对照)。

### 当前结果的重建与审计

完整双路线比较以当前版本实际产生的残余义务为准。若一个原生报告包含多个输入，逐输入保留该输入的全部义务并单独计量，记录原批次和逐输入报告的 SHA-256。现存证明可在核对目标、输入与依赖后重放。对同一次核验的跨批次复用，分别列出实际绑定成本和共享核验的原始成本。新生成或已改变的目标需要独立 ITP 回执。旧批次单列。[当前双路线对照](../benchmark/results/paired-tool-comparison.md)

组表的 `latest_results` 和 `latest_costs` 给出当前视图。原生批量成本在 `latest-native-costs.json` 中按批计一次，每个输入单独记录分支计数。两条后处理路线采用相同的单输入原生报告。8 秒预算等诊断与主结果分列。模型只用于 ITP，新调用须记录 `gpt-6.1-sol`、`medium`、实际 token、时间和单进程峰值 RSS。Coq 资源失败保留 UNKNOWN。旧证据共享、额外修复与原始历史不可回溯的成本须注明归属。

有同一份原生、Auto、ITP 和其他工具回执时，从仓库根目录依次重建表格并审计。最后一条命令还要求每个当前残余执行都有完整的成本和终态回执。

```sh
python3 -B tools/benchmark/publish_paired_comparison.py --publish
python3 -B tools/benchmark/publish_current_tables.py
python3 -B tools/benchmark/audit_current_tables.py
python3 -B tools/benchmark/audit_latest_comparison.py --require-complete
```

原始配对、经复核的规约差异、补充同合同运行及具体安全诊断分别保存。复核时保留原先预期，复用同一运行的配对只计一份成本。[合同配对](../benchmark/results/fulminate-contract-companions.json) · [客户端内部断言](../benchmark/results/fulminate-client-boundaries.json)

## 1. 数据单位与计数

层级统一为：

```text
程序组
  ├── 主程序：一个确定的实现与 spec 配置
  └── 多个变体：实现、spec 或两者均可改变
        ├── CN / QCP 语言版本及对应范围
        └── 多个测试用例：参数、逻辑输入、初始内存和预期结果
```

- **程序组**：同一类程序及其实现、规约变体的集合。
- **变体配置**：固定实现与 spec 后得到的评测对象。实现或 spec 改变，形成新配置；语义相似不等于源文件或规约完全相同。
- **语言版本记录**：同一配置可能分别由 CN、QCP 文件表示，也可能在一个记录中直接保存两个文件。记录条数不能直接当成独立配置数。
- **测试用例**：某个变体上的具体输入。相同数值用于多个变体时，分别形成不同的“变体×输入”记录。
- **测试执行次数**：工具实际执行次数；ITP 的编译、反证及内核检查是测试阶段产物，不另计为新的测试输入。

`read` 的计数如下：

| 项目 | 数量与解释 |
|---|---|
| 程序组 | 1 个：`read` |
| CN/QCP 配对配置 | 10 个：3 个原始规约配置，7 个已有构造配置 |
| 语言版本记录 | 13 条：3 条原始 CN、7 条构造配对、3 条原有 QCP；后者与原始 CN 配对，不重复增加配置数 |
| 测试记录 | 61 对“变体×输入”：9 个配置各 6 个，1 个配置有 7 个 |
| 工具测试次数 | Fulminate 61 次、teSpec 61 次，共 122 次；不含形式验证、编译和内核检查次数 |
| ITP 处理的测试记录 | 12 条；不额外增加 61 的分母 |

普通输入为 `INT_MIN、-1、0、1、7、INT_MAX`。无读取所有权的配置额外测试空指针。该配置的六个非空输入在 QCP 中没有堆值 binder，因此会折叠为同一个重复的抽象非空输入状态；61 是测试记录数，不宣称有 61 个语义互异的状态。

原始 `read.broken`、`read`、`read2` 保留在同组，分别表达遗漏出口所有权、仅保证所有权、完整返回值与单元保持的规约。原始标签保留，不把所有弱规约都归为错误规约。

## 2. 文件结构

原始上游快照和历史迁移材料放在 `arxiv/`。`benchmark/programs/` 只保存实验输入，`benchmark/results/` 只保存当前结论、成本、哈希与必要证明。完整规则见 [Benchmark 与 Results 存储规范](benchmark-storage-policy.md)。

```text
benchmark/
  programs/<group>/
    manifest.json
    evaluation-plan.json
    variants/<variant>/
      manifest.json
      cn/<source>.c
      qcp/<source>.qcp.c
  results/<group>/
    index.json
    cases.csv
    result-cost.{md,json,csv}
    cn/{results.json,statistics.json}
    qcp/{results.json,statistics.json,proof/}
    fulminate/{results.json,statistics.json}
    tespec/{results.json,statistics.json}
    evidence/{evaluation.json,native-verification.json,inline.json,modular.json}
```

case 输入和预期直接写入 `evaluation-plan.json`；只有无法简洁表示的大型堆或数组才保存独立 fixture。普通运行不得长期创建 `tests/<run-id>`、生成 harness 或 binds 目录。缺少语言版本时记录缺口，不生成占位翻译。

结果目录不按对话、日期或重跑累计。每组只有一个活动结果，由 `index.json` 指向。重跑更新活动摘要；失败和修复尝试进入同一摘要的 `attempts`。原始运行树只在临时目录存在到发布审计完成，不提交 Git。

正式 QCP 证明保留原始 Goal、最终 Candidate、编译/假设审计和独立内核检查收据。相同 Goal 哈希直接引用已有证明，不复制目录。历史冻结材料继续由 `arxiv/` 和历史索引管理，不复制进当前组。

## 3. 四种工具的职责

| 工具 | 评测对象 | 完成要求 |
|---|---|---|
| CN | 每组指定的主程序 | 复用匹配的正式验证记录；确实缺失时才补验证 |
| QCP | 同一主程序的对应版本，使用未绑定具体输入的全称 VC | 完整统计 VC 生成、证明生成、Coq 编译／审计和独立内核检查；不能只报原生自动阶段 |
| Fulminate | 各变体的具体输入 | 运行真实的 CN 插桩测试，保留正常返回、断言失败、运行错误、构建失败等原始状态 |
| teSpec | 各变体的具体输入 | 执行测试，加上必要的 ITP 阶段，再汇总正式结论 |

在本评测中，QCP 是全称验证版本，teSpec 是具体输入测试版本；二者都包含各自必要的证明、编译、假设审计和内核检查，而不是将 QCP 等同于底层可执行文件。

主程序的全称验证每组只计一次，不因变体或输入数量重复计费。其他变体不要求额外做全称验证；其测试生成的具体 VC 若需要 ITP，属于完整测试的一部分。

复用验证、测试和证明必须核对实现、spec、输入、依赖、工具版本及证明上下文。仅同名或同组不能转移 PASS、反例或资源数字。已有共享辅助库可以复用，但须记录复用范围。

`read` 主程序是 `constructed:case_6d90d7cd08323aa9`。CN 验证和 QCP 原生 VC 生成选择了源码哈希匹配的历史 `read2` 第 1 次记录，未重跑，也没有将旧的三次重复实验相加。QCP 另补齐了实际计量的 gpt-6.1-sol 证明生成及 Coq 编译／审计／内核检查，完整回执位于 `benchmark/results/read/20261015-qcp-verify-complete/`。作用范围是 `read` 目标函数，不包含原始 trusted `main`。

## 4. 完整测试流程

```text
冻结变体源码、spec、测试输入和预期结果
    ↓
在临时目录执行测试，汇总逐用例状态、残留 VC 哈希与资源数据
    ↓
对尚未确定的 VC 复用已有检查回执，或运行 ITP
    ├── 证明全部必要义务成立 → 可形成最终 PASS
    ├── 正式反证必要义务，且入口可满足 → 最终 FAIL
    └── 仍无法确定 → 最终 UNKNOWN，测试流程未完成
    ↓
汇总最终结果、预期匹配情况及包含 ITP 的完整开销
```

自动阶段的状态保留原样，不能用后来的结论覆盖；长期摘要保存关键诊断和必要日志哈希，不保存可再生日志目录。但正式 benchmark 成绩使用执行和 ITP 合并后的最终结果，不能把自动阶段正确率当成完整测试正确率。

已有决定性结果无需重复 ITP。ITP 不能通过改 spec、改目标、增加无依据假设或编写 `Admitted` 来得到接受结果。

## 5. 状态与评分

| 状态 | 含义及评分要求 |
|---|---|
| PASS | 当前输入下满足检查要求；错误变体也可能在某些输入上恰好通过 |
| FAIL | 当前输入下存在已确认的违反；与预先确定的错误预期匹配时算正确检出 |
| UNKNOWN | 尚未完成判定；需要 ITP 或其他可审计的求解过程，不算成功检出 |
| CRASH | 固定入口已判 SAT，执行确认被测代码发生访问权限错误、未初始化读取，或得到无效的 C 安全义务。按预置原因码核验。 |
| ERROR | 工具或运行基础设施发生错误，计工具失败。 |

`read` 的 `Require emp` 可以满足。在该空堆执行 `*p` 会得到 `CRASH / missing_read_permission`。同样的最终状态只有在报告中的阶段、入口和原因都与预期相符时才得分。对于 C 安全义务，评分还核验报告中确有无效的 safety VC。无法确认的权限义务保持 UNKNOWN。

新测量读取本组的 `evaluation-plan.json` 和可选的 `tespec-fault-oracle.json`。后者按原计划 SHA、CN/QCP 变体、QCP 源码 SHA 和用例 ID 指定预期 CRASH 原因。两种执行策略及空间 OFF/ON 共用这些具体故障预期。计划与覆盖清单随新测量冻结。历史表格及成本按其原始分类和当次证据审计；已发布的 ERROR 不能直接记为新 CRASH。

错误变体不是每个输入都应 FAIL。例如返回常数 `0` 的错误实现在原值为 `0` 时满足完整 read 规约，这条用例的正确结果就是 PASS。评分必须逐用例确定预期，不能只根据变体的正负标签决定。

不满足该变体前条件的输入应单独标记，不作为实现违反规约的反例。程序没有穷尽所有输入时，不把有限测试通过写成全称验证通过。

## 6. ITP 证据要求

`read` 的 12 个自动 UNKNOWN 来自两个遗漏出口所有权的配置，各 6 条输入。它们的目标要求 `emp`，实际堆中仍有整数单元；正确操作是反证目标，而不是证明错误目标成立。

每条测试记录长期保存 VC SHA-256、入口可满足性结论、最终证明或反证结论、假设审计、独立 `coqchk` 状态，以及模型/token/时间/RSS/尝试次数摘要。正式 QCP/ITP 证明保留一套原始 Goal 和最终 Candidate；同哈希执行引用该证明。逐模式重复 Goal、编译目录和完整日志只用于当次临时审计，发布后删除；必要错误保存摘要和日志哈希。

证明只引用实际目标定义和经核对的辅助库，不导入生成文件中尚含 `Admitted` 的证明模块。`read` 的 12 次需 ITP 的测试执行分别隔离计量，每次由 gpt-6.1-sol 填写该次的三个证明义务，合计 36 项结论。每次分别编译辅助库、目标、候选证明并运行独立 coqchk；失败修复尝试也计入该次成本。只复用已检查的具体堆辅助库，以前的反证解答未提供给模型。辅助库的历史编写成本不追溯计入本次，因此这是一轮明确记录了复用条件的测量，不是从零构造全部证明的冷启动成本。

## 7. 时间、内存和 token

### 时间

- QCP 和 teSpec 均分开报告四阶段：原生生成／测试执行与自动处理、agent 填写证明及修复、Coq 编译与假设审计、独立内核检查。每阶段单列时间、内存和 token，另保留完整总计。
- 完整测试时间包含必要的 ITP 开销和失败尝试。没有实际执行的步骤不填虚构数值。
- 以一次测试执行为 ITP 单位，该次全部待处理 VC、证明修复、编译和内核检查合计一次；每次独立计量，不跨输入共享一次模型调用或内核检查。最终展示逐次实测的算术平均值。历史共享批次单独保留，不纳入新均值。
- 阶段耗时之和是“已测阶段工作量”；分时复用历史执行记录时，不称为同一次连续端到端运行的墙钟时间。
- Fulminate 分开报告插桩／编译／首次执行，以及单独再次执行生成程序的运行时间；不能把包含首次执行的流水线称作纯编译时间。

### 内存

- Linux Coq／测试进程使用 GNU time `%M` 的峰值 RSS，单位 KiB。
- Windows 模型客户端使用采样观察到的进程 `PeakWorkingSet`，保留原始 bytes 及采样间隔。
- 完整流程报告顺序阶段中最大的本地进程驻留内存；它不是所有阶段内存之和，也不是并发进程树总内存，更不包含远端模型服务／GPU 内存。
- 分别保存模型客户端、Coq 编译、内核检查和测试执行的峰值，避免把证明环境的成本误认为 C 程序堆大小。

### Token

- 模型使用 `gpt-6.1-sol`，保存实际命令、尝试次数和 CLI `turn.completed` 用量事件。
- `total_tokens = input_tokens + output_tokens`。
- cached input 是 input 的子集，reasoning output 是 output 的子集，均不重复相加。
- 实际未调用模型的原生阶段可记 0；没有采集到用量的模型调用记缺失，不能记 0。
- 历史未计量的对话编写证明保留为历史。新一轮实际计量不能伪装成旧批次的追溯数据。

结论完整性与资源完整性分别标记：`verdict_complete` 与 `resource_metrics_complete`。任一必需数据缺失时，不把对应标记写成完成。

用户要求对缺测重新运行时，可发布明确标识的 `whole-check-remeasurement/v1` 当前测量集合：冻结原 Goal、Candidate、依赖和目标，对缺测 checker 按完整调用重新计量；当前成本选择整项采用新的时间与 RSS，不能把旧时间和新 RSS 拼成一次观测。原模型调用与其实际 token、其他完整检查继续计入；仅重放证明检查时新增模型调用和 token 为 0。此时完成标记仅依据显式的当前选择口径，并分别保存 `current_resource_metrics_complete` 与 `historical_cumulative_resource_metrics_complete`；全部实际成本包含旧尝试与新重跑各一次，原缺失值保持 null，仍不完整的历史总量只报告已测下界。重跑不增加独立输入或 ITP 执行分母，不改变既有证明结论；结果表须注明“复用同证明的分阶段重测口径”。

## 8. read 的基准结果

以下为本模板对应的固定数据，不是其他程序组的目标成绩。

| 工具 | 范围 | 结果 |
|---|---|---|
| CN | 主程序全称验证，复用一次 | VERIFIED |
| QCP | 主程序全称验证，复用原生阶段并完成证明链路 | 原始全称 VC 的证明及 VC_Correct 模块通过编译、封闭假设审计和独立内核检查 |
| Fulminate | 61 对变体与输入 | 60/61 符合预期 |
| teSpec 完整测试 | 同一批 61 对，包含 ITP | 61/61 符合预期 |

历史版本的 teSpec 自动阶段为 22 PASS、20 FAIL、12 UNKNOWN、7 ERROR；ITP 后的正式结果为 **22 PASS、32 FAIL、7 个预期 ERROR、0 UNKNOWN**。12 条 ITP 结果并未增加测试分母。61/61 是预期匹配率，不是 61 个程序都通过验证。

Fulminate 的一条不匹配是：返回值取负的错误实现，在 `INT_MIN` 输入上存在有符号溢出，实测为 Fulminate PASS、teSpec FAIL。保留该差异，不修改原始结果以凑齐正确率。

### 四工具时间、内存与 token 总表

下表直接取自各工具的 `statistics.json`，与 `comparison.csv` 一致；峰值为各自已计量阶段中最大的本地进程驻留内存。

| 工具 | 计量范围 | 已测阶段总耗时（秒） | 峰值进程内存（MiB） | 总 token |
|---|---|---:|---:|---:|
| CN | 主程序验证一次 | 0.0787 | 43.0273 | 0 |
| QCP | 主程序完整验证一次 | 177.7868 | 1996.0273 | 126,128 |
| Fulminate | 61 对变体与输入 | 7.2791 | 43.2422 | 0 |
| teSpec（包含 ITP） | 61 对变体与输入＋12 次独立 ITP | 2424.8860 | 2035.5195 | 1,534,552 |

- CN、Fulminate 本批未调用模型，因此 token 为实际的 0；不是漏采集。
- QCP 原生阶段的 1 个自动 VC、0 个 manual 不能替代完整证明产物。本批补齐了 gpt-6.1-sol 调用和 Coq 检查，模型 token 按实际回执计入。若其他实例已有完整可检查的自动证明，则可以复用；只有实际未调用模型时才能将相应 token 记为 0。
- Fulminate 表中耗时包含插桩／编译／首次执行 7.0446 秒，以及单独运行 0.2346 秒。仅运行测试时的峰值为 1.3672 MiB；完整已测阶段峰值来自插桩流水线。
- teSpec 完整流程总计用于四工具审计；ITP 最终展示仅采用下方逐次实测的平均值，原始用量回执保留。

原始统计入口：[CN](../benchmark/results/read/cn/statistics.json)、[QCP](../benchmark/results/read/qcp/statistics.json)、[Fulminate](../benchmark/results/read/fulminate/statistics.json)、[teSpec](../benchmark/results/read/tespec/statistics.json)。

QCP 完整验证的阶段耗时为：复用的原生自动阶段 0.006401 秒、模型证明生成 49.3910 秒、Coq 编译／假设审计 1.6964 秒、独立内核检查 126.6930 秒。模型 input 125,511（其中 cached input 118,656），output 617，共 126,128 token。原始未绑定输入的全称 VC、VC_Correct 证明模块及内核检查回执见 [完整 QCP 验证回执](../benchmark/results/read/20261015-qcp-verify-complete/receipt.json)。

### 分阶段原始测量与 ITP 展示

生成／执行与 agent 填写证明、Coq 编译审计、独立内核检查分别计量，各自保存时间、峰值内存和 token。原始阶段总量保存在 statistics.json、[stages.csv](../benchmark/results/read/stages.csv) 和 [stages.json](../benchmark/results/read/stages.json) 中供审计；最终 ITP 展示使用下面的每次执行平均值。

后续 ITP 以一次测试执行为单位：该次执行的所有待处理 VC、所需证明修复与检查合计计量一次。不同测试执行分别测量，不能把一个 VC 或一项定理计作一次 ITP。read 已按 12 次需要 ITP 的测试执行分别独立运行，再计算算术平均值；原先共享批次和均摊估算仅保留在 Git 历史及原始批次回执中。每阶段峰值内存保留原值，不按执行次数相除。

### teSpec ITP 平均开销（展示口径）

12 次需 ITP 的测试执行分别计量，同次执行的全部待处理 VC 合计一次，包含修复尝试。时间、token 和各次进程峰值内存分别取算术平均；不是将一次批次峰值除以 12。

| 阶段 | 平均耗时（秒） | 平均单次进程峰值（MiB） | 平均 token |
|---|---:|---:|---:|
| agent 填写证明 | 69.9816 | 189.0798 | 127879.33 |
| Coq 编译与审计 | 4.1723 | 569.1663 | 0 |
| 独立内核检查 | 127.0494 | 1935.2458 | 0 |
| ITP 合计 | 201.2033 | 1935.2458 | 127879.33 |

平均输入 token 126648.00，平均输出 token 1231.33。模型 gpt-6.1-sol。

Coq 阶段为 GNU time 的单进程峰值 RSS；Windows agent 客户端为 PeakWorkingSet，不含远端模型／GPU。合计内存先取每次执行各阶段的最大值，再对 12 次执行取平均。原始逐次峰值与最大峰值保留在 JSON 供审计。旧共享批次仅作为历史。

CN/QCP 的主程序验证与 Fulminate/teSpec 的变体测试采用不同评测对象和分母，不能据此直接推导相同工作量下的速度或正确率优势。

## 9. 复用与生成入口

从仓库根目录校验[活动配对清单](../benchmark/cn-qcp/README.md)。该命令只读取文件。

```sh
python3 tools/benchmark/catalog.py
```

以下为 read 的历史审计与发布命令，依赖当时的归档版本。[旧归档校验](../benchmark/results/README.md#历史归档校验)存在缺口，不能据此重建当前清单。

```sh
python3 tools/benchmark/validate_read_results.py
python3 tools/benchmark/validate_metered_read_itp.py
python3 tools/benchmark/complete_read_pipeline.py
```

最后一个命令会核对已有证据并重建完整结果、四工具入口和统计视图。数据源及证据保持原样。

确需新跑时，相关驱动如下：

| 驱动 | 作用 |
|---|---|
| `test_read_variants.py` | 实际运行变体的 Fulminate／teSpec 测试；拒绝覆盖已有测量 |
| `prepare_read_itp_model.py` | 在新的 task 目录准备不可变目标、复用辅助库及候选模板 |
| `meter_itp_model_windows.py` | 实际模型调用，采集 token、生成时间及客户端内存 |
| `meter_read_itp_coq.py` | 对该轮候选编译、审计并独立内核检查，采集时间与 RSS |
| `summarize_metered_read_itp.py` | 历史共享批次的计量汇总 |
| `read_itp_per_execution.py` | 为每次执行准备独立证明任务，编译／内核复查、汇总与审计 |
| `run_read_itp_per_execution_windows.py` | 顺序运行各执行的 agent 证明与 Coq 检查，失败修复成本全部保留 |
| `prepare_qcp_primary_model.py` | 准备主程序原始全称 VC 及其 VC_Correct 证明模板，不绑定具体测试输入 |
| `measure_qcp_primary_complete.py` | 复用 QCP 原生阶段，对模型证明编译、审计并独立内核检查，计入完整验证成本 |
| `validate_qcp_primary_complete.py` | 核对全称目标、模型用量、完整证明及资源回执 |
| `publish_read_tool_results.py` | 发布 CN、QCP、Fulminate、teSpec 的独立入口 |

这些驱动位于 `tools/benchmark/`；当前实现绑定 read 的目标、配置和运行目录。扩展到其他组时需替换对应映射与输入策略，不能原样调用后声称覆盖了新程序。重测必须使用新的 run／attempt 位置，不覆盖已发布测量。执行器、编译器和 SMT 实现仍在 teSpec 仓库之外，仅通过二进制接口调用。

## 10. 新程序组交付清单

- 程序组清单明确指定主程序，绑定可复用的 CN/QCP 验证证据及作用范围。
- 多个已有或新构造变体按实现与 spec 身份组织；数量可变，不强制“三正三负”或固定七槽位。
- 每个变体有多个适用输入；CN/QCP 的配对范围、输入差异、重复状态及缺口明确记录。
- 预期结果逐用例确定；CRASH 的预期原因与核验条件明确。
- 两种测试工具均有真实执行记录；残留 UNKNOWN 有已检查的 ITP 结论，或者明确标记未完成。
- ITP 目标与实际执行 VC 哈希一致，证明／反证、假设审计及独立内核回执齐全。
- 四工具均有独立结果与统计入口；正式 teSpec 统计包含测试和必要的 ITP。
- 时间、峰值内存、模型、token、重试、共享工作和复用范围可追溯，无估填或重复计数。
- 原始结果不可改写；最终结论单独汇总。源文件、日志、证明与指标的引用和哈希审计通过。
- 声明完成范围：程序组、变体配置、语言版本记录、测试对数、测试执行次数分别计数，不把有限覆盖写成穷尽验证。

## 11. 每组必备的结果与成本表

每个程序组必须提供 `benchmark/results/<group>/result-cost.md`、`result-cost.json` 和 `result-cost.csv`。Markdown 展示四工具结果及成本，JSON 保存完整字段、计量单位、缺项和证据引用，CSV 供汇总分析。统一入口为 `benchmark/results/group-result-cost-index.md` 及对应 JSON。

结果表包含：主程序身份、语言版本记录数量、CN/QCP 主程序验证结论、Fulminate/teSpec 测试对数及预期匹配数。成本表包含：CN 验证；Fulminate 插桩／编译／首次执行及单独测试；QCP/teSpec 的生成或测试执行、agent 填写证明、Coq 编译审计、独立内核检查及 ITP 平均小计。各项报告时间、峰值进程内存、token 和统计单位。

ITP 按一次执行的全部待处理 VC 合计，展示平均成本；read 已对 12 次需要 ITP 的执行分别调用 agent、编译和独立内核复查，展示实测算术平均值，不再使用共享批次均摊。内存峰值不除以次数。ITP 小计与分项不可重复相加，缺测字段记 null／待补齐，不能补 0。完整状态要求四工具结论及必要资源字段均已发布；历史证据存在但尚未绑定时仍标待补齐，后续核对后复用。

运行 `python3 tools/benchmark/build_group_cost_tables.py` 可从各工具已发布回执重建所有组的表；read 发布器自动调用它，无需重跑模型或证明。当前 45 组均有表格入口，已完成的组和剩余缺项以 `benchmark/results/group-result-cost-index.json` 为准；文件存在不等于评测完成。

read 的最终 ITP 平均表必须同时展示平均耗时、平均 token 和平均单次进程峰值内存。内存均值来自各次独立测量的峰值，不是把总峰值除以次数；原始各次峰值及最大峰值均保留供审计。

## 12. 原生执行与 Auto 对照

用 `--backend native` 取得基线，随后用 `routes --native-report` 在同一次原生执行的剩余义务上运行 Auto。记录实际命令、模块哈希、依赖版本、查询预算、逐例分类、时间、RSS 与 token。使用 `--route both` 时，Auto 与 ITP 独立读取同一份原始证据。已发布的旧版记录保留原始口径。

旧版本 read 已完成 61 对相同用例的两模式对照，共 122 次新执行。关闭复现 22 PASS、20 FAIL、12 UNKNOWN、7 ERROR；开启为 22 PASS、32 FAIL、0 UNKNOWN、7 ERROR，61/61 符合逐例预期，其余 49 条分类不变。12 条查询已重放 SAT，非空四字节反例堆、原始 VC 哈希及历史 Coq 反证逐条一致。开启模式执行阶段平均 0.170630 秒、平均单次峰值 RSS 26.5344 MiB，新增 token 0，本批没有需要 ITP 才能决定的测试结论。

SMT 的 certificate 保持 NOT_CHECKED，不能标为新 Coq 内核证书。20 条本来已 FAIL 的数值错误用例保留 residual 清单，已有决定性 INVALID 足以判 FAIL；清单条数不能当作 UNKNOWN 测试数。关闭模式完整成本仍须包含复用的 12 次 ITP，而不是把本次新调用模型次数为 0 写成没有历史证明成本。

历史产物为 `benchmark/results/<group>/<run>-spatial-smt/{results.json,statistics.json,cases.csv,comparison.md}`；组结果与成本表链接两模式数据。read 测试时功能实现尚未提交，结果保存精确工作区模块哈希并明确这个限制。组件实现的已有未提交工作不混入 benchmark 产物提交。


## 13. 逐组执行入口与成本审计

新组可用 `benchmark/programs/<group>/evaluation-plan.json` 明确 CN/QCP 配对、主程序身份、目标函数、逐输入期望、合法前条件与排除的输入。不能由工具实际输出反推预期。`test_group_variants.py --group <group>` 按计划保留 Fulminate 插桩编译／首次执行、单独运行，以及 teSpec 显式 OFF／ON 的独立计量；单次执行不得被跨用例共享 ITP 所替代。

`prepare_group_primary.py --group <group> --task-dir <隔离目录>` 只用于缺少可复用完整计量的主程序阶段。已有匹配来源、计量和证明应继续复用。原始通用 VC 字节冻结，agent 只修改 Candidate.v，必须实现原始 VC_Correct 模块接口。`measure_group_qcp_complete.py` 计量证明编译、假设审计和独立内核检查；`--attempt N` 继续计入之前所有模型尝试及失败编译。模型调用通过 Windows 计量器实际请求 gpt-6.1-sol，保存 CLI usage 事件和本地进程峰值。

`publish_group_evaluation.py --group <group>` 发布四工具入口，`build_group_cost_tables.py` 重建分组结果成本表，`validate_group_evaluation.py --group <group>` 检查全部语言版本覆盖、输入／源码／日志／VC／证明哈希、预期匹配及阶段加总，不重跑实验。未解决的 UNKNOWN、非预期 ERROR 或缺测不能被发布成完整。无需 ITP 时总成本为 0，但条件均值和内存峰值不适用，不填虚假实测 0。

有标准库同名函数时，使用 `tools/benchmark/gcc-no-builtins.sh` 的 `-fno-builtin`，防止编译器消除被测调用。保存插桩 C 和二进制哈希，工具无误报告不等于目标函数实际执行。`abs` 的错误优化诊断批次明确排除，正式重新计量。

必须逐条记录 Print Assumptions 的真实输出。原始 VC 的类型本身若含运行时参数，例如 `eval_addr_expr : rvalue_expr -> addr`，独立内核可检查相对于该参数的证明，但这不等于 Closed under the global context；保留原始 VC 和参数定义位置，禁止改写目标来隐藏该依赖。

## 14. 运行时库假设与配置重试

Coq 内核通过表示相对于实际审计出的环境假设检查通过，不自动等于 Closed under the global context。若原始 VC 类型依赖抽象 C 类型参数，须保留原始参数和类型审计。若空间库已有引理依赖 Coq 标准函数外延性，只能在组计划明确列出该标准库依赖、独立编译原始 VC 与运行时引理的 Print Assumptions、证明新增依赖确来自该引理后，报告 VERIFIED_KERNEL_CHECKED_WITH_RUNTIME_LIBRARY_ASSUMPTIONS。记录所有依赖名称、原始审计文本、来源位置及作用范围；不得新增公理声明或用任意公理消掉失败 VC。普通无此依赖的组继续按原先更严格的审计处理，不能把这类证书写成无全局假设。

测试配置修正要保留原始 ERROR 和重测记录。只有同一程序/spec/binds 哈希的重测才可关联为已修复配置问题；原始分类不改，最终结果另列。重试时间全部计入，逻辑测试输入数与实际尝试数分开；每个逻辑测试的峰值取其实际各尝试峰值最大值，再对测试取算术平均。匹配的 Fulminate 测量可复用一次，不能重复计费。每轮必须保存实际执行的 evaluation-plan.executed.json；后续成本／假设元数据补注可追加，但不能改变已执行函数、输入配对或逐例预期。


### 同组不同入口与配置修正的证据约束

组内来源可含不同函数名；每个配对可在 evaluation-plan.json 的 function 字段显式覆盖全组默认函数，测试命令必须使用该入口。含 main 或 verify_main 的客户端不得因仅测试 read 帮助函数就算覆盖。无参数入口不把相同执行复制成不同输入。

每次模型调用应在启动时冻结实际 prompt，并按 receipt 的 prompt_sha256 审计；不得用调用结束后被编辑的 prompt 取代。空 ghost 绑定也必须写 values:{}。若首次配置漏写空对象，保留原 ERROR 和成本，只可在两个绑定 JSON 除缺失/显式空 values 外完全相同的条件下关联重跑；不允许忽略参数或实际 ghost 值变化。


### 不完整组和失败的主程序验证

来源或依赖被 CN 拒绝时，失败尝试的时间、RSS、原命令、原日志及关键依赖哈希仍放在组下；未跑工具和证明阶段保留 PENDING，不用 0 代替。coverage-gap.json 单独描述原因和剩余工作；这类未执行的 teSpec 测试不算零异常，也不进入已扫描分母。结果成本表只有在 CN 主程序 VERIFIED 且 QCP 主程序 VERIFIED_KERNEL_CHECKED（含明确披露库依赖的限定结论）、其余阶段齐备时才能计为完整；单纯测量齐全的失败验证不能算完整组。

测试驱动在任何计量前检查显式 values 对象和 (CN variant, case id) 唯一性，避免不同入口覆盖同一个缓存路径。原始测量和生成文件字节不为排版而改写。


### 空间 UNKNOWN 的逐次 ITP 与错误分类

cell_leak_itp.py 为一个拥有 4096 处 4 字节单元但出口要求 emp 的具体执行，分别冻结原始残余空间/返回 VC 与入口 SAT 目标。一个执行独立计量模型填写、所有修复、Coq 编译审计和 coqchk；既有通用具体堆构造可以复用，输入特定反证不能跨执行代填。attach_cell_leak_itp.py 核对源码/绑定/原 VC/模型日志/实际 prompt/原证明哈希、5 个定理全局封闭和内核成功后才追加 FAIL，原始 UNKNOWN 不改写。完整汇总只对所有实际需要 ITP 的执行计算均值，并取逐次最大进程 RSS 的平均，不拿批次峰值除以次数；ITP 未全部完成时保留 PENDING。

预期执行拒绝可分别记录 Fulminate FAIL 与 teSpec CRASH。当前 teSpec 评分核对 SAT 入口及结构化故障证据；解析错误、缺文件和工具 ERROR 不算成功检出。这个映射不能根据运行输出补改预期。


## Coq 证明搜索资源限制

后续逐次 Coq 编译默认设置 90 秒、独立 coqchk 设置 300 秒、两者地址空间上限 4 GiB，使用 GNU timeout/prlimit，外层 GNU time 继续记录真实执行时间和最大单进程 RSS。超时/内存限制失败不能算证明通过，全部实际模型与失败编译成本保留；executed_wrapper_command 和 limits 随回执保存。地址空间限制与 RSS 是不同量，不把 4 GiB 上限当作已用 RSS。该限制不追溯改写已有测量。

无写入实现若入口为 Block/undef 存储而出口要求已初始化零值，可按执行建立真正 Noninit 四字节堆作为反例。prepare_zero_noop_itp.py 只生成该堆定义与五个未填定理，所有新证明由逐次计量的模型完成；入口 undef、否定已初始化出口、两个原始残余 VC 反证、入口 SAT 一起编译审计和内核检查。不能用物理字节碰巧等于零来替代初始化证据，也不能把 Fulminate 的原生误报改成正确。


### 外部接口缺失与主验证阶段独立运行

原 CN 模块因外部函数没有规约或 client main 遗留资源而拒绝时，不能解释为目标函数反例。保留原失败测量后，可显式使用 prepare_group_primary.py --continue-after-cn-failure 独立尝试 QCP；复用原失败 CN 命令须核对原输入和冻结来源哈希。QCP 完整证明单独报告，CN 的失败不得改成通过，整组仍不完整。publish_group_partial.py 保留这种 CN 拒绝与 QCP 已检查证书的组合。

all-boundaries 在声明为外部函数的 malloc/free/rand 处停下、入口 SAT 但执行未完成且没有原始残余 VC 时，测试 ITP 缺少可绑定的完整执行目标；不能用通用函数验证冒充实际执行。相反，执行已完成而留下数组/循环 VC 时，应记录正向证明待完成，不能误归类为无目标或把 UNKNOWN 当作 FAIL。

历史同源证书可按源码、原 VC、证明和原回执 SHA256 绑定保留。当前生成器失败不会推翻历史内核证书；未重放的证书必须明确标为历史证据，缺失的历史阶段成本继续 PENDING，不据此声称当前测量齐全。

冻结来源里的旧绝对策略路径可通过 with_legacy_strategy_locator.py 临时解析到逐字节相同的归档策略；保存实际包装命令、包装器/依赖哈希和来源，成功或失败后清理本次创建的旧路径。禁止改写原 C/spec 或把不同内容放到旧路径；兼容文件是逻辑证明依赖，不能混入执行器源码。


正例 UNKNOWN 可用 positive_execution_itp.py 按执行冻结全部原始残余目标，实际模型只填 Candidate.v。编译后对照原始语句与证明的 Print Assumptions；仅原始类型参数可保留，不增加证明公理。attach_positive_execution_itp.py 核对逐例 report/binds/source/goal/model/prompt/证明/日志哈希和完整内核回执后追加 PASS，原 UNKNOWN 不改；失败尝试、额外审计调用和每次执行所有目标都计入同一任务。残余目标不等同于所有已自动判定的原生 VC，原生结果不冒称重新内核认证。


### 正向测试 ITP 的审计、修复与同目标证书复用

正向证明必须逐一绑定实际残余目标的完整限定类型 ExecutionGoal.<原名字>，不能只比较可编辑模板或定理名字。audit_positive_execution_attempts.py 同时核对全部已检查目标、原始模型 usage/prompt/事件日志以及 Coq 日志哈希；observed-attempt-costs.json 保存已完成的模型、编译和内核阶段实测，包含失败与暂缓的修复。在途阶段未完成，不捏造数值；全体所需执行未完成前，不把部分均值当作最终完整均值，最终仍只展示逐执行平均。

数组重排可使用已存在的运行时引理。当前实际审计 unit_join、join_comm 为全局封闭；join_assoc 依赖 Coq 标准函数外延性。只有组计划明确许可、实际独立打印该引理的假设、证明新增依赖仅为该项时，才接受带限定的证书。原始类型参数与 standard_library_axioms 分栏，不能把函数外延性写成原始类型参数或声称证书全局封闭。额外引入 propositional_extensionality 的候选即使编译通过也被本组审计拒绝，失败成本保留。

正向修复中允许显式引用另一模式的同目标已检查证书，但必须核对整个原始 VC 文件 SHA256、完整残余目标清单、QCP 源码和 binds 哈希均完全一致，保留 proof-reference.json 的来源证书与证明哈希。该历史批次实际调用 gpt-6.1-sol 审阅／填写，并分别编译、假设审计、完整 coqchk；所有之前失败尝试继续计入该执行。此类尝试标为 EXACT_GOAL_CERTIFICATE_REUSE_REPAIR，不宣称从零独立证明搜索，不把原证书的搜索成本重复收费，也不能用一次批次内核检查替代各次检查。此规则不放宽不同输入反例证明的证据绑定，也不能把全称函数证明代替未完成的测试执行。

### 按值结构体的具体入口字段绑定

当输入序列化器不能直接表达按值结构体时，允许组内测试fixture在所选原函数的 Require 中增加各已用字段的具体整数等式；原函数体、后置规约和其他函数字节必须保持不变。qcp_input_fixture 保存原始源码与派生文件SHA256、Require字节位置、唯一插入前缀、参数/结构体类型、全部字段值。runner独立重建整个派生文件，检查前缀仅为这些字段等式且落在正确函数的原规约内。args里的symbolic标记只是序列化兼容方式，不能据此声称输入未绑定；也不能把未绑定的结构体称作具体测试。具体值来自已审计的字段约束或原With快照，仍须如实检查入口SAT、执行完成和全部原始目标。

额外配置/诊断调用全部保存并计入成本，但不得计作额外独立输入。错误的诊断设置明确标记，不作为工具缺陷证据；修正后的调用另外计量。相同临时include定位在不同尝试中的头文件内容发生变化时，各次保存独立、按hash冻结的include上下文和替代定位的复现命令，原实际测量命令不改写。缺少生成的结构体谓词定义等原始Coq上下文时，先计量原目标编译诊断，不使用带Admitted的自动证明占位，不把历史单个手工目标或native自动状态当作当前全部原始VC的内核证书。

## Current CN/Fulminate build policy (2026-10-17)

Subsequent measurements use a shared CN/Fulminate build from the latest official
default-branch commit at batch start, frozen within the batch. The installed
2026-10-17 build is `b4a2f009234d9c80380dbf95a9b2325e36a4705d` in
`tespec-cn-5.2`. See [the toolchain record](experiment-toolchain.md) for the active
lock, installation checks, generator limitations and fresh-batch commands.
Old-source equality alone never authorizes reuse across tool versions. Keep
historical results under their original version; retain new measurements under
`benchmark/results`, with CN/runtime/compiler identities and stage diagnostics.

## 现行 modular 策略：移除边界采样（2026-10-20）

modular 只在函数入口应用测试绑定。函数规约、循环不变式和 assertion 边界保留符号状态，不进入候选搜索；采样事件必须为空。`--modular-instantiation` 和 `qcp.modular_instantiation` 已删除，不再区分 on/off，也不接受 off 兼容开关。直接选择 `qcp.execution=modular`；不能把旧采样执行器输出当作当前 modular 结果。`execution_semantics=modular-symbolic/v1`、`declaration_call_policy=contract-symbolic/v1`、`result_scope=contract-and-invariant-symbolic`。inline 原行为及 VC 范围参数保持独立不变。

以下带日期的采样方案为历史记录，不能用于描述现行默认值。旧结果、成本与二进制哈希原样保留。此次删除不扩大空间 SMT 接入条件；未解决义务仍为 UNKNOWN。详见 [删除记录](modular-no-boundary-sampling.md)。

## 执行策略与 VC 范围的独立评测（2026-10-18）

作业字段 `qcp.execution=inline|modular` 默认 inline。
`qcp.vc_scope=entry-exit|all-boundaries` 只决定 VC 范围。策略、VC 范围、
空间 SMT OFF/ON 都必须写入结果标识，不能合并为同一种测试。无函数体的
调用均使用规约实例化，因此 inline 结果也可能依赖外部函数契约。

结果摘要保存 `declaration_call_policy`、`result_scope` 和影响判定的采样事件计数/结论；完整事件轨迹仅在临时回归目录使用。UNKNOWN 没有合法后继时不计完成执行。只有已有证据证明不可能到达的输入分支可跳过；可达调用的矛盾后条件不能用空后继冒充 PASS。

策略结果归入该组唯一的 `evidence/inline.json` 和 `evidence/modular.json`，保存模式、判定、成本及输入/源码/工具哈希，不建立全局日期运行树。CLI、执行器和空间 SMT 时间为嵌套阶段，不能相加；无模型调用的原生测试 token=0。此项不替代主程序 CN/QCP 全称验证，也不自动复用不同原始 VC 的 ITP 证书。递归谓词 VC 未决时保留 UNKNOWN 和原因；ITP 仍按每次执行的所有残余 VC 计量。


## Inline VC 存储优化的回归要求（2026-10-19）

存储去重不减少原始证明义务。当前仅对 inline 的完全相同 frozen safety 载荷共享内存；每次出现的节点、位置、目标名、名字映射和判定状态独立保留。`spec_test.vc_storage` 计数只描述存储请求和共享命中，不作为 VC 分母或测试通过数量。非空函数指针规约保守保留原存储，modular 不启用该共享。

修改此层时必须在临时回归目录对比原始 Goal、proof_auto、goal_check 的完整字节，以及原生 VC 公式/状态、所有 witness 数量、最终分类；长期只保存比较摘要、两侧哈希和差异结论。仅比较残余 VC 或总 PASS 数量不够。循环专项同时比较启用的实例轨迹，覆盖最后一轮失败、break/continue 和两个独立模式参数。比较只允许规范化输出目录及显式列出的新增诊断字段；不得屏蔽旧字段差异。

已有证明仅在原目标与依赖仍匹配时复用。本轮是原生差分回归，没有新调用 ITP 或独立内核证明，不重写历史四工具成本。完整结果见 [本次审计](https://github.com/taylor-swift-13/TeSpec/blob/ffdc5fdb79aea1dc404bbc4bc8992173f7bdd932/benchmark/results/vc-storage-regressions/20261019-audit/summary.md)。

### 分支判定诊断（2026-10-19）

原生输出可附带 `spec_test.branch_evaluation`（`instance-first-branch-query/v1`）。`pure_queries` 是分支可达性纯查询次数，等于 `evaluated_true + evaluated_false + smt_fallback`。前两项是在已有实例代入后的查询副本上直接算出的结果，第三项才进入残余纯公式 SMT 查询；未知不能用于剪枝。空间策略检查仍保留。

这些计数不代表所有 SMT 调用或 C 分支次数，也不能替代原始 VC 数量、证明文件和逐阶段成本。新旧版本比较仅可明确排除该新增诊断字段；仍需在当次临时回归中比较原有决策、公式、轨迹及完整生成的 Coq 文件；长期保存比较哈希与结论，不能据此省略义务或将 UNKNOWN 计成功。


### 证明型 VC 的求解时序（2026-10-19）

正常具体 teSpec 测试将 safety、entailment、return、which-implies、partial-solve 的自动证明请求排队，执行结束后复用原 QCP 策略和 SMT，空间 SMT 继续随后处理残余 VC。在线保留必要的条件判定和资源匹配 SMT，只有 inline 声明调用保留实例采样，不调用 ITP；SMT 未判定仍为 UNKNOWN。离线 ITP 如另行运行，继续按每次执行的所有残余目标独立计量。全称验证及旧日志/全自动兼容路径保留原求解时序。

求解请求按原节点去重，所有原始义务、源位置、作用域、公式和出现次数保留，提前错误也须保留已产生的义务。spec_test.vc_scheduling 的 solved_witnesses 是已尝试自动求解数量，不是 VALID 数；pending=0 也不等于全部证明成功。策略 inline/modular 与 VC 范围 entry-exit/all-boundaries 仍独立。

精确回归可显式使用 --ignore-runtime-metric branch_evaluation，前提是比较器验证原 schema、完整字段集合、非负整数和 pure_queries=evaluated_true+evaluated_false+smt_fallback，并保存两侧原计数。该共享查询入口也被自动证明调用；减少重复求解会改变计数，不能据此更改逻辑字段。其他旧字段不允许作为运行指标排除；新增诊断仍须证明基线不存在。原始 VC/判定/位置、实例轨迹及 Goal/auto/check 完整字节必须在临时回归中比较，Git 只保存比较哈希和结论。详见 [本次调度审计](https://github.com/taylor-swift-13/TeSpec/blob/ffdc5fdb79aea1dc404bbc4bc8992173f7bdd932/benchmark/results/vc-storage-regressions/20261019-deferred-vc-audit/summary.md)。


### Modular补充表的发布（2026-10-20）

每组执行策略结果并入 `benchmark/results/<group>/evidence/modular.json` 和主 `result-cost` 表，不建立 `<run-id>` 子树；全局索引只指向该组活动证据。历史 modular 日期目录只记录旧实验，不作为现行格式。新增策略的native_run_complete与evaluation_complete分别报告；原生执行覆盖齐全不等于所有预期已判定。

结果必须写明execution_strategy、execution_mode和空间SMT模式。UNKNOWN中只有执行已完成且有原始残余VC的项目才列为待ITP执行；采样失败、无可达返回等未完成执行另列BLOCKED，不能凑成ITP任务。未跑的证明阶段时间/RSS为null；历史ITP结论仅比较预期，不能冒充新目标证书。各组原有CN/QCP/Fulminate与inline成本保留；原生时间/RSS/token及新增证明成本在独立补充表按原口径展示。


### Modular残余VC的逐执行ITP（2026-10-20）

每次执行的原始证明义务完整保存，仍影响测试判定的目标合为一个 ITP 任务。复用证明源码时重新绑定当前目标、输入、依赖和布局，实际执行编译、假设审计和独立 coqchk。重放成功时 agent 调用数和 token 计 0；重放失败后继续计入该次执行的修复、检查和实际模型用量。原始模型与内核回执按各自实验批次保存。QCP 主程序全称验证使用完整原始接口。

每次执行分别计时、分别取各阶段实际单进程峰值；最终只展示各阶段和ITP合计的逐执行均值。ITP合计峰值先对执行内阶段取最大，再取执行均值；合计行与三个分项重叠。需区分native_expected_matches与final_expected_matches，原生UNKNOWN保持原状。未完成执行且没有原始Goal的项目保留BLOCKED/null，不能凭通用证明或人工构造目标把它算作已测成功。对照参数诊断、配置失败与重试另列实际额外成本。


## 历史：Modular 边界实例化消融（2026-10-20）

--modular-instantiation on|off 独立于执行策略和VC范围，默认on。仅modular下off关闭有界整状态选值，保留符号规约/断言/不变式状态、入口绑定、类型限制、资源衔接和原始VC。报告必须明确modular-symbolic/v1、contract-symbolic/v1与sampling_events；不能把范围状态检查当作单个新抽样实例。inline行为不变。具体结果见[实验记录](benchmark-modular-symbolic-20261020.md)。本轮为原生消融，没有新增ITP测量；即使原始Goal与旧内核证书完全相同，也分栏披露历史证据，不填入新模型/内核成本。新残余VC与边界限制均保留UNKNOWN，不计成功。


## 历史：Modular 非阻塞采样与原始父目标的判定（2026-10-20）

modular-instantiation=on使用modular-hybrid/v2：采样只在副本上尽力选值，未找到模型时原样传递符号状态并记录SYMBOLIC_FALLBACK，不据此丢弃路径或生成失败结论。入口实例、未修改的地址/局部值及frame应保留，循环实际可写位置仍可抽象。off保留符号状态；VC生成范围独立。真实矛盾后条件必须保留UNKNOWN等限制，不能将执行图到达出口当作存在合法具体实例。

ITP以整次执行的原始残余目标为单位。自动分解的纯/空间子目标可能只是父目标的某个证明方向；若父目标保留其他可成立的分支，不能仅由一个辅助子目标被反证就将整次测试判FAIL。必须审计子目标与原始父目标的逻辑关系，保留未决父目标。当前收集器拒绝translation12初始控制器的这种过度提升，原始回执保留，正式结果为UNKNOWN。实际编译/内核检查仍是有效子目标证据，其时间、RSS与全部模型修复token继续计入，不因最终测试未决而丢弃。

完整记录及修复回归见[边界修复](benchmark-modular-boundary-fix-20261020.md)。

## 2026-10-21：按执行策略设置预期

每个 case 可添加 `expected_by_execution_strategy: {"inline":"PASS","modular":"FAIL"}`。该覆盖只用于 teSpec，对空间 SMT OFF/ON 一致；未填写时保留原 expected/expected_by_tool。覆盖不能据实际输出自动生成，须由待检查语义或用户明确确认；回归产物记录当前策略预期与历史基线预期。translation12 的弱函数规约客户端是首个明确采用此格式的例子。完整父目标的合法局部环境反例与原目标必须有可检查的关联，不能用辅助引理反证替代完整义务。见[实现与实测](benchmark-strategy-expectations-20261021.md)。

## 独立审查测试预期

测试预期按具体输入及执行策略定义，空间 SMT OFF/ON 共享语义预期。必须从代码、规约和合法输入推导，不能用待测工具的输出反推。缺权访问的预期 CRASH 需核对具体原因；工具内部错误、超时或未完成判定不能冒充成功检出。错误变体在个别输入上也可能合法通过。CN/QCP 配对规约强度不同时，须单列并排除同规约比较；主程序证明不外推至其他变体。

已审查的[前 21 组模板](benchmark-expectation-audit-20261021.md)保存逐例判定依据、源码/绑定哈希及跨模式差异。审查本身不重算时间、RSS 或 token，不改写历史测量。

## 存储规范的执行

现行目录、必存字段、禁止提交项和发布顺序统一见 [Benchmark 与 Results 存储规范](benchmark-storage-policy.md)。发布后必须运行 `compact_group_evidence.py` 并再次通过 `validate_group_evaluation.py`；压缩前运行树不进入 Git。

### 同一QCP输入映射多个CN记录与模型用量缺失

若多个CN变体共享完全相同的QCP源、绑定、依赖和模式，可以在输入计划明确记录共享执行映射；保留所有CN配对覆盖，实际QCP/teSpec执行及ITP费用只收一次。分别报告配对记录、不同QCP输入、实际执行次数和映射后的判定记录，不能把映射条数当作独立运行。

模型超时若没有实际usage事件，保留已测时间/RSS、事件哈希和缺失原因，token必须为null；总量给已知下界，并令resource_metrics_complete=false。后续成功review是新调用，不能替代旧尝试的未知token。对原Goal证明成功与全部历史成本完整分别判断。

证明对象按内容SHA去重。重建Coq工作目录时，使用proof_files字典的原模块文件名及依赖module字段恢复文件名；对象路径末尾只表示第一次保存时的名称，不决定Coq模块身份。例如同字节的ReferenceCandidate.v可引用已存Candidate.v对象，不能因此改写Require Import中的模块名。
