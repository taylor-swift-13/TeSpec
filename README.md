<div align="center">

# TeSpec

### Testing QCP contracts before and after implementation

只给 **QCP 函数声明**就能检查一个结果是否允许，寻找无合法出口的输入，或找出同一入口的两种合法结果。
有函数体时，可以再用 **inline** 和 **modular** 检查实现及其内部断言。

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Coq 8.20.1](https://img.shields.io/badge/Coq-8.20.1-7C3AED)](https://coq.inria.fr/)
[![Automation](https://img.shields.io/badge/Automation-QCP%20%2B%20SMT-0E7490)](#结果解释)
[![Core](https://img.shields.io/badge/Core-model--free-334155)](#结果解释)

[`只测声明`](docs/contract-testing.md) · [`论文`](paper/popl.pdf) · [`实验`](docs/signatures.md) · [`测试一道新题`](#测试一道新题) ·
[`命令行接口`](#命令行接口) ·
[`Binds`](#binds-输入) ·
[`完整参考`](docs/usage-reference.md) ·
[`与 Fulminate 对照`](docs/signatures.md#与-fulminate-对照)

</div>

---

## 只有函数声明时

```sh
python3 -m pip install -e .
python3 -m spectest check examples/contracts/vary.json --output-dir .spectest/vary
```

这个[声明](examples/contracts/observations.c)要求返回读到的值。Auto 在没有实参和内存的情况下，找到两种返回值相同但终态内容不同的合法结果。详见[规约测试](docs/contract-testing.md)和[逐项实验](regression/qcp-398/contracts.csv)。

用 `{"check":"function"}` 同时检查每个合法入口是否**至少有一个**和**至多有一个**正常出口。[示例](examples/contracts/cardinality.json)中，声明要求返回整数后继。Auto 找到最大有符号整数作为无出口反例。单独检查可用 `total` 或 `unique`。

用 `{"check":"realizable"}` 检查同一可见初态下所有逻辑绑定能否共享返回值和终态存储。[三种绑定的例子](examples/contracts/realizable.json)两两都有共同出口，三者一起却没有。见[检查步骤与判定边界](docs/contract-testing.md#同一可见初态的共同出口)。

用 [`law`](docs/contract-testing.md#按调用者的要求检查规约) 检查指定输入能否进入、规约是否允许错误答案、是否排除了正确答案。[398 条声明的语义实验](regression/qcp-398/behavior/README.md)定位了一条有唯一共同出口却拒绝题面合法输入的规约。运行[只读要求示例](examples/contracts/laws.json)可以看到，同一个入口允许保持内容和保证保持内容是两件事。

[预期语义提取实验](regression/qcp-398/expectations/README.md)从数学定义、具名接口关系和题面提取待检查的观察。56 条总且唯一却违反通用假设的规约中，51 条找到了数学模型或可对照的不同声明。当前证据未确认新的唯一错误答案。

[398 条声明的联合实验](regression/qcp-398/cardinality/README.md)中，未给定输入时，Auto 能为 394 条[构造合法入口](docs/contract-testing.md#从声明构造入口)。373 条对每个可见初态都有共同出口，16 条有无出口反例，9 条未决。其中 190 条对每个逻辑入口恰好有一个出口。[符号长度与量化区间](docs/contract-testing.md#符号长度与量化区间)新增 12 个共同出口证明。另见[题意与有限容量复核](regression/qcp-398/cardinality/review.md)及[此前 163 对出口的逐项分析](regression/qcp-398/review/README.md)。

对有递归谓词或不透明函数的规约，Auto 用已展开的部分寻找见证，用覆盖剩余分支的必要条件排除不可能的观测。两侧都不能决定时返回 `UNKNOWN`。[判定边界](docs/contract-testing.md#为什么只展开一部分也能判定) · [递归谓词分析](docs/contract-testing.md#从递归定义推导必要条件) · [判定证明](paper/theory/ContractBounds.v) · [归纳规则证明](paper/theory/PredicateAnalysis.v) · [多类型归纳关系证明](paper/theory/InductiveRelations.v) · [符号约束证明](paper/theory/SymbolicConstraints.v) · [可判定核心](docs/contract-testing.md#可判定范围) · [准入与判定证明](paper/theory/DecisionCore.v) · [398 条规约的版本对照](regression/qcp-398/README.md)


## 有函数体时

写一个普通的 C `main`，指定要测试的函数。下面的[驱动](examples/drivers/reverse.c)用数组 `{1, 2, 3}` 调用原地反转函数。TeSpec 从调用点恢复逻辑列表，检查 Require，再从同一个入口启动两路 QCP。

```sh
python3 -m pip install -e '.[driver]'
python3 -m spectest run cases/cav_more/source/array_reverse_in_place.c \
  --function array_reverse_in_place --main examples/drivers/reverse.c \
  -I QCP_examples/QCP_demos_human --output-dir .spectest/from-main
```

| 检查 | 调用时 | 普通断言 | 显式循环不变式 |
| --- | --- | --- | --- |
| inline | 展开函数体，核对调用前后条件 | 忽略 | 在实际访问点检查，包括被调函数内部 |
| modular | 检查调用前提，按规约允许的结果继续推演 | 检查 | 检查初始化、保持和出口 |

`main` 的初始化代码在受限的 wasm32 环境中执行到一次目标调用。目标函数体由 QCP 内联执行。返回值、终态和覆盖的循环头可在报告中核对。对完整执行，`results[].driver` 给出导出的 C 驱动或无法导出的原因。双路 Auto 默认从 64 轮开始，若只有循环深度受限且预计耗时允许，可在同一入口加深一次。指定 `--loop-unroll-limit` 会固定上限。详见[输入范围](docs/usage-reference.md#用-c-main-提供入口)和[双路回归](docs/signatures.md)。

外部函数只有声明时，可直接从规约尝试构造调用结果。这个[例子](examples/call-effects/client.c)中，`main` 传入数组中间的单元，外部函数只要求写权限。Auto 核验全称后置条件，恢复返回值 0 和终态 `[7, 0, 5]`。两边的单元仍归调用者。详见[外部调用的证据](docs/auto.md#只有声明的外部调用)。

```sh
python3 -m spectest run examples/call-effects/client.c --function client \
  --main examples/call-effects/main.c --output-dir .spectest/call-effects
```

[跨调用读取两个单元](examples/local-transfer/client.c)的例子同时用到外部声明和局部蕴涵。`main` 传入两个地址，Auto 从第二个单元推出 `n = 9`。inline 从 `put` 的声明构造写入效果，读回 `7 + 9`。modular 按 `save` 的后件得到 `saved(p, 7)`，证明它允许读取 `p` 的同时保留 `q` 的所有权。两路都检查返回条件。[局部蕴涵如何检查](docs/auto.md#局部蕴涵的适用性和后继)

```sh
python3 -m spectest run examples/local-transfer/client.c --function client \
  --main examples/local-transfer/main.c -I QCP_examples/QCP_demos_human \
  --output-dir .spectest/local-transfer
```

还可以从[数学定义](examples/computed-effect/Opposites.v)恢复外部调用的数组内容。`make_pair` 只有声明。驱动传入 9，inline 构造两个整数单元并独立证明 `opposites(9) = [9, -9]`，modular 按声明检查 `client`。在报告中可查看 `effect_queries` 和 `instance.external_calls`。

```sh
python3 -m spectest run examples/computed-effect/client.c --function client \
  --main examples/computed-effect/main.c -I QCP_examples/QCP_demos_human \
  --output-dir .spectest/computed-effect
```

[连续调用示例](examples/adaptive-calls/client.c)中，`shift` 的数学关系唯一确定整数结果，`classify` 在命中时允许任意非零值，只有声明的 `record` 负责写回。两个驱动分别传入 3 和 9。inline 按函数体算出 6 和 12，最后读回 0 和 1。modular 先证明关系的结果唯一，再证明应排除哪个分支，保留其他可能的非零值。两路都要检查写回的权限。

```sh
for driver in main above; do
  python3 -m spectest run examples/adaptive-calls/client.c --function client \
    --main "examples/adaptive-calls/$driver.c" -I QCP_examples/QCP_demos_human \
    --output-dir ".spectest/adaptive-$driver"
done
```

[嵌套调用示例](examples/nested-calls/client.c)中，`main` 传入 3 和 8。`distance` 递归时交换参数，再调用只有声明的 `difference`。内层的 `a` 和 `b` 分别为 8 和 3，Auto 据此构造返回值 5。两路都能通过。

```sh
python3 -m spectest run examples/nested-calls/client.c --function client \
  --main examples/nested-calls/main.c --output-dir .spectest/nested-calls
```

[另一个外部声明](examples/call-effects/choice.c)允许返回区间内的任一整数或 12。驱动传入 3，客户端只接受 3。inline 可以选到 3 并通过，modular 会报告 FAIL。第二个例子把[结构体](examples/by-value/main.c)按值传入，Auto 从字段恢复 `k=22` 和 `m=3`，按目标布局读出返回字段 `key=23`。

```sh
python3 -m spectest run examples/call-effects/choice.c --function client \
  --main examples/call-effects/bounds.c --output-dir .spectest/choice
python3 -m spectest run examples/by-value/advance.c --function advance \
  --main examples/by-value/main.c --output-dir .spectest/advance
```

两路共用实参、逻辑绑定和初始堆。实测返回值与终态只用于核对 inline 执行。若实现恰好返回 0，而它的规约允许 0 和 1，要求返回 0 的调用者可能得到 inline PASS、modular FAIL。

在 `report.json` 中查看 `results[].inline` 和 `results[].modular`。每路先用 Auto，剩余可证明的 VC 自动交给本地 ITP 重放。没有对应证明时保留 UNKNOWN。如需调用证明代理生成新候选，在 `run` 时加 `--itp-generate`，或在作业中设置 `"itp": {"generate": true}`。证明通过 Rocq 检查后才会更新结果。

## 直接测试一条规约

在仓库根目录运行下面的例子。省略 `--main` 和 `--binds` 时，TeSpec 从指定规约的 Require 生成一个候选初态，用 QCP 检查整个前置条件，然后在 QCP 内联执行器中运行函数体，再用同一入口检查 modular 义务。多个规约共用一个函数时，用 `--spec 名称` 选定目标。

```bash
python3 -m pip install -e .
python3 -m spectest run cases/cav_more/source/array_reverse_in_place.c \
  --function array_reverse_in_place --include-dir QCP_examples/QCP_demos_human \
  --output-dir .spectest/reverse
```

这个例子会把 `[1, 2, 3]` 原地反转为 `[3, 2, 1]`。在 `report.json` 的 `results[].instance` 中按地址查看 `initial_memory` 和 `final_memory`。返回值记录在 `return_value`，此例为 `void`。只有 `complete=true` 才有一次完整的具体执行，Ensure 仍可能失败或待证明。

### 固定输入与选择检查范围

同一份绑定可以用于两种执行策略。用 `--binds partial.json` 指定输入，未填写的变量自动补全。重放时把报告中 `resolved_binds` 指向的文件直接传给 `--binds`。绑定文件保存实参、逻辑变量和类型参数。可用 [`memory`](docs/usage-reference.md#自动构造具体初态) 固定完整初始堆，执行器重新核验每个单元。

例如 [add_one](cases/add_one/add_one.c) 要求 `x == v`。下面的作业测两次。第一条固定 C 参数 `x = 7`，推得 `v = 7`，返回 8。第二条固定逻辑变量 `v = -5`，推得 `x = -5`，返回 −4。

```json
{
  "source": "cases/add_one/add_one.c",
  "function": "add_one",
  "binds": [
    {"id": "given_arg", "args": {"x": 7}},
    {"id": "given_with", "values": {"v": -5}}
  ]
}
```

把作业存为仓库根目录的 `job.json`，执行 `python3 -m spectest check job.json`。只想测试一组自动生成的输入时，省略整个 `binds`。命令行的 `--binds` 文件只需写上面的数组。详见[绑定规则](docs/usage-reference.md#自动构造具体初态)和 [JSON Schema](docs/binds.schema.json)。

两种策略都检查原始 Require、运行安全和 Ensure。

| 选项 | 作业中的字段 | 行为 |
| --- | --- | --- |
| `--execution both`（Auto 默认） | `qcp.execution` | 对同一入口执行上表中的两项检查，固定边界策略 |
| `--execution inline` | `qcp.execution` | 执行函数体和循环，默认检查显式不变式 |
| `--call-vc` | `qcp.call_vc` | 额外检查 inline 调用边界的契约 |
| `--assertion-vc` | `qcp.assertion_vc` | 额外检查 inline 访问的普通断言 |
| `--[no-]invariant-vc` | `qcp.invariant_vc` | 单独运行 inline 时控制逐轮检查，默认开启 |
| `--execution modular` | `qcp.execution` | 固定开启三项检查，按契约、断言和循环不变式继续符号推演 |

单独运行 inline 时三个开关相互独立，所有中间检查都在状态副本上进行。只有声明的调用可能使用经契约检查的具体模型，见 `instance.external_calls`。modular 不允许将任一项设为 `false`，报告的 `instance.entry_only=true` 表示只观察了初态。仅单独运行 modular 时，Auto 对通过的用例中有定义的被调函数补做同绑定 inline 检查，详见[边界复核](docs/auto.md#调用边界复核)。

`result_scope` 区分 `concrete-execution`、`inline-with-concrete-models`、`inline-with-symbolic-contracts` 和 `contract-and-invariant-symbolic`。只有前两类可计入完整具体执行。作为测试目标的函数缺少实现时，无法从声明得到实际终态。判定细节见[调用和入口策略](docs/auto.md#两种策略共用具体入口)和 [398 条规约对照](regression/qcp-398/README.md)。

默认执行器为 `bin/tespec-symexec`。双路报告的 `branches.inline.report` 和 `branches.modular.report` 分别指向完整 Auto 报告，内含原生报告和每条 VC 的证据路径。`executions` 指向可直接交给 `--binds` 重放的完整执行记录。

[早期实现与验收记录](docs/evaluation/spec-test-implementation.md)保留历史测试结果。

`run`、`check` 和 Python 的 `run_job` 默认使用[完整 Auto 后端](docs/auto.md)。Auto 对未决目标统一尝试定义展开、有限堆求解和原始目标的内核检查。仅需原生基线时加 `--backend native`。

各分支 Auto 报告的 `results[i].support` 给出每组绑定的[核心支持范围和具体原因](docs/auto.md#自动判定的核心范围)。`status` 表示执行判定，`support.status` 区分完整支持、语言限制、证据缺失和资源超限。


`python3 -m spectest routes job.json --output-dir out/test` 默认只对原生未决输入运行 Auto。按需兜底加 `--itp-fallback`，仅把 Auto 仍为 UNKNOWN 的输入交给 ITP。双路线评测显式加 `--route both`，Auto 和 ITP 依次处理同一份原生执行的剩余义务。只重放已有证明可用 `--route itp --itp-replay-only`。各路线的结果和成本保存在输出目录的 `routes.json`。[独立路线与统计口径](docs/auto.md#auto-与-itp-的独立对照)

## 使用流程

每次测试对应一个 bind。inline 完整执行后，TeSpec 使用实际终态检查目标函数的原始后置条件。程序能够运行结束时，检查仍可能失败或留下未决目标。

## 快速开始

```bash
git clone https://github.com/taylor-swift-13/TeSpec.git
cd TeSpec
python3 -m pip install -e .
scripts/check-runtime.sh
```

仓库附带的执行器是静态链接的 Linux x86-64 程序，Python 接口需要 3.10+。要使用 Auto 的内核判定或检查手写证明，请安装与 QCP 运行库匹配的 Coq 8.20.1。内核判定使用 opam 的 `qcp-8.20` switch；未安装 opam 时从 PATH 读取 `coqc`。若设置了 `COQC`，它须指向同一个编译器。

运行时无需 QCP/sac 源码，使用仓库自带的 `bin/tespec-symexec` 和
`runtime/qcip`（验证头文件、策略和逻辑库）。重新构建执行器才需要仓库外的
sac checkout；teSpec 不收录 sac 执行器、编译器或 SMT solver 源码。

## 测试一道新题

新题不需要复制到 `cases/`，也不需要登记或修改项目文件。准备包含目标
implementation 与 QCP spec 的 C 文件；如果 spec 导入了 Coq 模块或 strategy，
同时提供这些依赖文件。

若公开题面把两者保存为独立的 `impl.c` 和 `spec.qcp`，保持两份输入不变并在
下面的命令中添加 `--spec-file spec.qcp`。TeSpec 会确定性组装供 QCP 使用的临时
source。可以按需固定输入。

推荐把一道新题组织成：

```text
my-problem/
├── SOURCE.c
├── predicates.h                  # 可选：QCP declarations / Let definitions
├── predicates.strategies         # 可选：QCP strategy rules
└── dependencies/coq/
    └── Logical/Module.v          # 可选：Import Coq 对应的逻辑模块路径
```

例如源码包含 `Import Coq Require Import Logical.Module` 时，对应文件放在
`dependencies/coq/Logical/Module.v`。其传递导入也按逻辑模块路径保存；工具会
递归发现并复制到每个 bind 的 VC 目录。

### 1. 自动发现需要绑定的变量

```bash
python3 -m spectest analyze /path/to/SOURCE.c \
  --function FUNCTION \
  --write-binds binds.json
```

分离输入等价写法：

```bash
python3 -m spectest analyze impl.c \
  --spec-file spec.qcp \
  --function FUNCTION \
  --write-binds binds.json
```

`analyze` 会列出：

- `argument_bindings`：目标函数的全部 C 形参；
- `value_bindings`：spec 中需要具体化的 value-level `With`；
- type-level `With {A}`：需要具体类型实例时填入 `types`。

如果同一函数有多个 full spec，添加 `--spec SPEC_NAME`。如果 QCP declaration
或 `include strategies` 位于其他目录，可重复传入 `-I INCLUDE_DIR`。

### 2. 填入具体测试输入

编辑刚生成的 `binds.json`。一个文件可以放任意多条测试：

```json
[
  {
    "id": "no_wrap",
    "args": {
      "state": 4096,
      "data_length": 2,
      "area_length": 8,
      "force": 0
    },
    "values": {
      "l": [1, 3, 0]
    }
  },
  {
    "id": "wrap_and_force",
    "args": {
      "state": 8192,
      "data_length": 3,
      "area_length": 8,
      "force": 1
    },
    "values": {
      "l": [1, 7, 0]
    }
  }
]
```

`args` 只需填写想固定的顶层 C 参数。执行所需的 heap 由具体指针参数、
`values` 和 `Require` 一起物化；callee 的参数在调用点自动计算。

### 3. 直接运行

```bash
python3 -m spectest run /path/to/SOURCE.c \
  --function FUNCTION \
  --binds binds.json \
  --output-dir .spectest/my-run
```

分离输入使用同一份 binds：

```bash
python3 -m spectest run impl.c \
  --spec-file spec.qcp \
  --function FUNCTION \
  --binds binds.json \
  --output-dir .spectest/my-run
```

有限循环或递归较深时，可显式调整安全上限：

```bash
python3 -m spectest run /path/to/SOURCE.c \
  --function FUNCTION \
  --binds binds.json \
  --loop-unroll-limit 128 \
  --call-depth-limit 128 \
  --timeout 60
```

命令会在终端打印逐 bind 结果，并在输出目录保存 `report.json`、特化后的
`specialized.c`、QCP 日志和对应 VC 证据。

## 命令行接口

| 接口 | 用途 |
|---|---|
| `analyze SOURCE --function F [--spec-file S]` | 分析内嵌或独立 spec，并可用 `--write-binds` 生成模板 |
| `run SOURCE --function F [--binds binds.json] [--spec-file S]` | 用 concrete binds 执行 implementation 并检查原始 spec |
| `check job.json` | 运行已保存、可复用的 job |
| `check-proof vc/manifest.json` | 检查已填写的 manual residual Coq 证明 |

查看任意接口的完整选项：

```bash
python3 -m spectest analyze --help
python3 -m spectest run --help
python3 -m spectest check --help
python3 -m spectest check-proof --help
```

## Binds 输入

| 区域 | 绑定对象 | 支持的友好输入 |
|---|---|---|
| `args` | 顶层 C 形参 | 整数、浮点数、具体指针地址 |
| `memory` | 完整初态 | 带地址、类型和值的单元数组 |
| `outcome` | 要重放的执行结果 | `return` 和完整终态 `memory`，须同时给出入口 `args` 和 `memory` |
| `values` | value-level `With` | `Z`、`bool`、嵌套 list、constructor tree、raw QCP term |
| `types` | type-level `With {A}` | `option Z`、`list Z` 或任意合法 Coq 类型 |

常用逻辑值：

```json
{
  "integer": -7,
  "list": [1, 2, 3],
  "nested_list": [[1, 2], [], [3]],
  "constructor": {"ctor": "Some", "args": [9], "type_args": ["Z"]},
  "typed_raw": {"type": "addr_avl_tree", "qcp": "avl_node_model(...)"}
}
```

构造子可以递归嵌套，因此 `option`、pair、tree 和用户自定义 inductive 不需要
Python 预先认识。无法唯一推断的任意 Coq 类型可以使用显式 `type + qcp` 形式。

指针地址可以省略。工具结合逻辑值和 Require 选择地址，再检查别名关系和空间断言。更多格式见
[binds reference](skills/qcp-spec-test/references/binds.md)。

## 结果解释

| 状态 | 含义 |
|---|---|
| `PASS` | 入口已确认，所选义务全部成立。inline 已完成具体执行，modular 已完成符号推演 |
| `INVALID` | 已完整指定的绑定违反 Require，原因记为 `bindings_violate_require` |
| `FAIL` | 发现规约义务不成立，例如返回值违反 Ensure 或循环不变式无法保持 |
| `UNKNOWN` | 没有可确认的候选入口、超过执行上限或仍有未决义务 |
| `CRASH` | 合法入口下，被测操作在当前执行策略的路径上违反内存访问、调用资源或 C 运行安全要求（例如除零）；具体原因见 `reason`。 |
| `ERROR` | 输入、解析、依赖、执行器或报告协议发生故障。例如，执行器进程自身崩溃。 |

若执行因访问权限、未初始化读取或有符号溢出而停止，Auto 会尝试从入口重放相关的 C 表达式。报告的 `safety_evidence` 记录原始安全命题或字节条件，`safety_realization` 记录通过 Rocq 检查的具体堆或越界证据。对访问失败，若能在同一份堆上证明原始前件并否证局部访问规则，还会给出 `safety_refutation`。

`safety_check` 进一步从捕获的参数和堆出发，验证到达第一个失败操作的路径。两路的入口、操作和源文件都一致且证明通过时，`prefix_safety.status` 为 `REFUTED`。缺少任一证据时为 `UNKNOWN`。这两种情况都保留 `CRASH`，不推断函数返回值或后件。详见[支持范围](docs/auto.md#从入口检查首个失败操作)。

原生执行器将自动解决的义务写入 `proof_auto.v`。遇到原生未决输入时，Auto 还会尝试堆约束求解和原始 Coq 目标的确定性判定。后者在具体绑定下计算可判定的命题，核验成功的入口或 VC 在 `auto/report.json` 中有独立的 `KERNEL_CHECKED` 记录。整例还依赖原生执行及其他义务，Auto 更新的整例证据仍标为 `NOT_CHECKED`。未决原因和对应的原始目标可在 `auto_route` 的逐条记录中查看。[Auto 的原始目标判定](docs/auto.md#auto-对原始目标的内核判定)

`Import Coq` 引入的 `.v` 文件提供逻辑定义和证明环境；它不自动等价于可执行的
heap 规则。自定义 separation predicate 如果使用 QCP `Let` 定义，可以直接展开；
如果只用 `Extern Coq` 声明，还必须提供相应 strategy，执行器不会猜测其内存布局。

如果产生 residual VC，可由人或模型填写 manifest 指定的 manual proof，再运行：

```bash
python3 -m spectest check-proof .spectest/my-run/CASE/vc/manifest.json
```

检查器会拒绝 `Admitted`、`Abort`、新增公理等 proof escape，并通过 Coq 8.20.1
内核检查证明。manual 结果始终与 QCP/SMT 自动证明分开标记。

## 支持的测试对象

- 标量、指针、数组和数组切片；
- 闭合结构体及其字段内数组；
- QCP `Let` 分离谓词；
- 有策略定义的 `Extern Coq` predicate；
- 单链表、双链表与数组/结构体的递归组合；
- 有限循环、嵌套循环、函数调用和有限递归；
- `Z`、`bool`、嵌套 `list`、多态类型和任意 constructor tree；
- 整数与当前 QCP store 支持的闭合浮点路径。

当前承诺范围以数组、闭合结构体、单/双链表及其组合为主；树和一般图暂不在承诺
范围内。完整 assertion 语法见
[QCP assertion coverage](docs/qcp-assertion-coverage.md)。

## 模型辅助（可选）

仓库按职责提供三个独立 skill：

- [qcp-spec-test](skills/qcp-spec-test/SKILL.md)：测试已有 QCP spec，填写
  binds、诊断 `FAIL / UNKNOWN`、检查 residual proof；
- [tespec-e2e](skills/tespec-e2e/SKILL.md)：从实现出发创建或修复 spec，
  生成 30 个 binds 并进行 mutation 回归，产物统一写入 `e2e/`；
- [tespec-artifacts](skills/tespec-artifacts/SKILL.md)：初始化、清理、哈希索引和
  校验上述任务产物。

人已经填写的 binds 会原样保留。模型不参与核心执行和自动结果分类。

完整 job schema、执行语义与证据文件说明见
[使用参考](docs/usage-reference.md)。

---

<div align="center">
<sub>Concrete tests · explicit proof provenance · no hidden model calls</sub>
</div>

### 执行状态与诊断

两种策略从同一套具体绑定出发。inline 逐轮执行循环，有函数体的调用共享指针指向的堆，每次调用单独建立参数和局部存储。额外检查在副本上生成义务，保留当前执行状态。modular 在边界按契约、断言及不变式构造后继状态。遇到无不变式的循环，它逐层计算符号状态并收集退出路径。达到上限后仍有路径可继续时，报告 `UNKNOWN`。

可添加 `--instance-trace`，或设置 `qcp.instance_trace: true`。
该兼容选项记录逐程序点的 P、内存和纯约束；它不维护另一份可变实例状态。
诊断默认关闭。开启后可按各分支报告的 `results[].stdout` 路径查看。

详见 [形式化](paper/instance-semantics.md) 和
[执行保持语义的回归记录](docs/evaluation/inline-preserve-implementation.md)。

分类端到端测试见 [测试说明](regression/executor_e2e/README.md)：18 类、1,322 次运行，
含原生 C/Python oracle、错误后条件和程序变异；[结果](paper/executor-e2e-results.json)。

## 基准与回归

[765 次 C 调用](paper/evidence/signatures-resumed-c-main.csv)覆盖 398 条 QCP 规约和 FormalEval 的 147 道题。Auto 首轮判定 **727 次（95.03%）**，加深循环后判定 **739 次（96.60%）**，其中 732 次通过、7 次失败。另有 5 次被前件排除、21 次未决。全程未调用 ITP。四个回调均已捕获，在检查回调规约时停止。原先被外部声明阻断的 169 次输入中，168 次首轮双路通过。与[上版](docs/events.md)相比，三次判定转为未决。独立重检证明了这三次调用的全部 25 条剩余 VC。另做的一轮按诊断重试耗时 106.58 秒，恢复了这 3 次判定，达到 742/765，外部调用组为 169/169。见[重试、解释依赖和运行时间](docs/signatures.md)。

[固定答案的唯一性检查](benchmark/formaleval/uniqueness/README.md)无需实现即可检查同一输入是否有别的合法返回值。FormalEval 的 171 个答案中，160 个确定唯一的 C 整数，另 11 个允许同一布尔值的多种整数编码。

[执行引导的规约实例化](docs/auto.md#从一次执行恢复逻辑绑定)支持[复查完整转移](examples/contracts/execution.json)。[此前的 FormalEval 对照](benchmark/formaleval/composition/README.md)和[398 条固定输入复跑](regression/qcp-398/composition/README.md)分别列出入口、执行、原始规约与反例检查的结果。可按[跨调用资源组合](docs/auto.md#跨调用资源组合)核对每次调用的可行分支与剩余义务。

[与 Fulminate 的配对实验](benchmark/comparison/README.md)涵盖原有 45 组和新增的 [147 题 FormalEval](benchmark/formaleval/README.md)。[192 组索引](benchmark/comparison/tasks.csv)按组列出结果，分开统计 203 个可配对的函数目标和各自输入。新增任务还提供[仅使用声明的入口与答案检查和 modular 重跑](benchmark/formaleval/finite/README.md)。[结构化值与递归关系复查](benchmark/formaleval/structured/README.md)在固定输入上判定 348 个入口，另有 16 个未决。分别运行 `python3 -I -S tools/benchmark/comparison.py` 和 `python3 -I -S tools/benchmark/finite_study.py` 可离线核对原实验与扩展实验。

[Auto 全量重放对比](benchmark/results/auto.md)按不同 QCP 输入和策略计数。[CN–QCP 逐题结果](benchmark/README.md)按 45 个程序组列出出处、主程序验证和逐输入实测。可直接查阅 [289 个函数配对](benchmark/cn-qcp/pairs.csv)和 [1,561 个配对输入](benchmark/cn-qcp/cases.csv)。[配对说明](benchmark/cn-qcp/README.md)介绍如何核对来源、复现输入和比较两端结果。

[回归测试](regression/README.md)单独保存。[QCP 398 逐题对照](regression/qcp-398/results.csv)列出来源、函数、规约、两种策略的变化和参考测试结果。[复测说明](regression/qcp-398/README.md)提供逐题运行命令和[固定输入索引](regression/qcp-398/references.json)。

## Experimental baseline environment

The paired studies use CN `b4a2f00923`. See the [replay protocol](benchmark/cn-qcp/replay/README.md)
for the pinned build and the [historical environment](docs/experiment-toolchain.md)
for older measurements.
