<div align="center">

# TeSpec

### Concrete specification testing for QCP-annotated C

输入 **C implementation + QCP spec**、spec 引用的 **Coq definitions /
strategies**，可以从 **Require** 自动构造一组输入，也可以提供 **binds**。逐例返回
`PASS / FAIL / CRASH / UNKNOWN / ERROR / INVALID`。

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Coq 8.20.1](https://img.shields.io/badge/Coq-8.20.1-7C3AED)](https://coq.inria.fr/)
[![Automation](https://img.shields.io/badge/Automation-QCP%20%2B%20SMT-0E7490)](#结果解释)
[![Core](https://img.shields.io/badge/Core-model--free-334155)](#结果解释)

[`测试一道新题`](#测试一道新题) ·
[`命令行接口`](#命令行接口) ·
[`Binds`](#binds-输入) ·
[`完整参考`](docs/usage-reference.md) ·
[`CN–QCP 基准`](benchmark/README.md)

</div>

---

TeSpec 先检查实例化的 Require 是否可满足，再检查安全性和 Ensure。手工模式允许部分实例化。自动构造模式要求入口、实际返回值和终态内存都可确定。

## 直接测试一条规约

在仓库根目录运行下面的例子。省略 `--binds` 时，TeSpec 从指定规约的 Require 生成一个候选初态，用 QCP 检查整个前置条件，然后在 QCP 内联执行器中运行函数体。多个规约共用一个函数时，用 `--spec 名称` 选定目标。

```bash
python3 -m pip install -e .
python3 -m spectest run cases/cav_more/source/array_reverse_in_place.c \
  --function array_reverse_in_place --include-dir QCP_examples/QCP_demos_human \
  --output-dir .spectest/reverse
```

这个例子会把 `[1, 2, 3]` 原地反转为 `[3, 2, 1]`。在 `report.json` 的 `results[].instance` 中按地址查看 `initial_memory` 和 `final_memory`。返回值记录在 `return_value`，此例为 `void`。只有 `complete=true` 才有一次完整的具体执行，Ensure 仍可能失败或待证明。

用 `--auto-bind --binds partial.json` 固定部分输入，剩余输入自动生成。用 `--auto-bind --binds .spectest/reverse/native/artifacts/resolved-binds.json` 重放已生成的输入。只传 `--binds` 保留原有手工模式。参见[自动构造的语义与限制](docs/usage-reference.md#自动构造具体初态)和[500 条 QCP 规约的测试记录](docs/evaluation/concrete-instance.md)。

执行策略与 VC 生成范围使用两个独立参数，四种组合均可使用：

| 参数 | 选项 | 行为 |
| --- | --- | --- |
| `--execution` | `inline`（默认） | 执行可用函数体、逐次执行循环；检查注解时保留当前状态 |
| `--execution` | `modular` | 使用函数契约、循环不变式和 assertion 作为边界，保留符号状态继续，不进行边界采样 |
| `--vc-scope` | `entry-exit`（默认） | 检查入口、运行安全性和最终出口，默认不生成中间边界 VC |
| `--vc-scope` | `all-boundaries` | 另外生成调用、assertion 和不变式的检查 VC |

例如：`python3 -m spectest run input.c --function f --binds binds.json --execution modular --vc-scope all-boundaries --output-dir out`。

无函数体的被调用函数在两种策略中都使用契约，保留 QCP 符号后状态和调用者已有资源；调用前后均不采样。入口测试输入仍固定，有函数体的 inline 调用仍展开执行。没有契约时不能继续调用。作为检查目标的只有声明的函数仍只检查 Require，安全性和 Ensure 为 NOT_RUN。旧模式名称 `expand` / `no-expand` 仍分别是 `entry-exit` / `all-boundaries` 的输入别名。

模块化执行保留入口测试绑定、旧值关系、未修改资源及地址分离，在边界使用规约或不变式的符号状态。循环体与出口分别保留不变式加守卫/退出条件，不再选择具体值；所有原始证明义务保留。`--modular-instantiation` 及对应配置字段已删除；直接使用 `--execution modular`。

Auto 在 modular 的 `all-boundaries` 检查通过后，会对有函数体的合约调用补做同绑定 inline 检查。若证据能定位到被调函数的合约反例，最终给出 FAIL。两份报告可分别核对，见[边界检查](docs/auto.md#调用边界复核)。

modular 报告使用 `modular-symbolic/v1`、`contract-symbolic/v1` 和 `result_scope=contract-and-invariant-symbolic`，`sampling_events=[]`。这是固定入口下的模块化检查，不能据此声称真实函数体的完整运行已被验证。inline 的声明调用同样使用 `contract-symbolic/v1`，发生这类调用时报告 `result_scope=inline-with-symbolic-contracts`；没有规约调用时仍为 `concrete-execution`。两种策略的 `sampling_events` 均为空，不能把符号规约结果称为重新选取的一次具体执行。入口不可满足为 INVALID；剩余 VC 为 UNKNOWN；自动流程不启动证明 Agent。

默认执行器为 `bin/tespec-symexec`。输出目录中的 `report.json` 给出最终判定，`native/report.json` 保留同一次执行的原始结果。逐例的 VC、耗时和内存记录可从报告中的路径访问。

[本次实现与验收记录](docs/evaluation/spec-test-implementation.md)包含两种模式的使用方式、实际测试结果和剩余障碍。

`run`、`check` 和 Python 的 `run_job` 默认使用[完整 Auto 后端](docs/auto.md)。Auto 对未决目标统一尝试定义展开、有限堆求解和原始目标的内核检查。仅需原生基线时加 `--backend native`。

作业 JSON 用 `qcp.execution` 和 `qcp.vc_scope` 设置上面两个参数。已有作业中的 `execution_strategy` 和 `execution_mode` 仍可读取。

`python3 -m spectest routes job.json --output-dir out/test` 默认只对原生未决输入运行 Auto。双路线评测显式加 `--route both`，Auto 和 ITP 依次处理同一份原生执行的剩余义务。只重放已有证明可用 `--route itp --itp-replay-only`。各路线的结果和成本保存在输出目录的 `routes.json`。[独立路线与统计口径](docs/auto.md#auto-与-itp-的独立对照)

## 使用流程

每次测试都对应一个具体 bind。程序执行结束后，TeSpec 仍使用实际终态检查
目标函数的原始后置条件；“程序能够运行结束”本身不等于 `PASS`。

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
source；模型只需要填写 binds。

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

顶层函数的全部 C 参数必须出现在 `args`。执行所需的 heap 由具体指针参数、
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
| `run SOURCE --function F --binds binds.json [--spec-file S]` | 用 concrete binds 执行 implementation 并检查原始 spec |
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
| `args` | 顶层 C 形参 | 整数、布尔、具体指针地址、原始 QCP expression |
| `values` | value-level `With` | `Z`、`bool`、嵌套 list、constructor tree、raw QCP term |
| `types` | type-level `With {A}` | `option Z`、`list Z` 或任意合法 Coq 类型 |

常用逻辑值：

```json
{
  "integer": -7,
  "list": [1, 2, 3],
  "nested_list": [[1, 2], [], [3]],
  "constructor": {"ctor": "Some", "args": [9], "type_args": ["Z"]},
  "typed_raw": {"type": "addr_avl_tree", "qcp": "avl_node_model(...)"},
  "large_unread_heap": {"symbolic": true}
}
```

构造子可以递归嵌套，因此 `option`、pair、tree 和用户自定义 inductive 不需要
Python 预先认识。无法唯一推断的任意 Coq 类型可以使用显式 `type + qcp` 形式。

指针地址可以保持符号化；用逻辑值实例化内存内容和结构，别名关系由 Require 中的
等式与空间断言表达。只有测试地址本身的数值性质时才需要绑定具体地址。更多格式见
[binds reference](skills/qcp-spec-test/references/binds.md)。

## 结果解释

| 状态 | 含义 |
|---|---|
| `PASS` | Require 已判定 SAT，执行已完成，所选 VC 已关闭；仅声明的目标另标注 specification-only |
| `INVALID` | 旧协议的入口拒绝标签；当前三值协议将不可满足的 Require 报为 `FAIL / bindings_violate_require` |
| `FAIL` | 入口条件不可满足，或执行中反证了规约义务，例如返回值违反 Ensure |
| `UNKNOWN` | 存在 residual VC，或达到循环/调用深度上限；绝不视为成功 |
| `CRASH` | 合法入口下，被测操作在当前执行策略的路径上违反内存访问、调用资源或 C 运行安全要求（例如除零）；具体原因见 `reason`。 |
| `ERROR` | 输入、解析、依赖、执行器或报告协议发生故障。例如，执行器进程自身崩溃。 |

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

两种模式都从实例化 Require 出发，实际执行循环和有函数体的调用，并持续化简当前公式 P。
Assert、Inv、Require、Ensure 只在副本上生成检查义务，不替换 P。每次调用创建新鲜参数和局部存储，指针所指的堆保持共享，返回全部实际可行结果。

可添加 `--instance-trace`，或设置 `qcp.instance_trace: true`。
该兼容选项记录逐程序点的 P、内存和纯约束；它不维护另一份可变实例状态。
默认 Auto 的轨迹位于 `native/artifacts/<case>/executor.json`，默认关闭。

详见 [形式化](paper/instance-semantics.md) 和
[执行保持语义的回归记录](docs/evaluation/inline-preserve-implementation.md)。

分类端到端测试见 [测试说明](regression/executor_e2e/README.md)：18 类、1,322 次运行，
含原生 C/Python oracle、错误后条件和程序变异；[结果](paper/executor-e2e-results.json)。

## 基准与回归

[Auto 全量重放对比](benchmark/results/auto.md)按不同 QCP 输入和策略计数。[CN–QCP 逐题结果](benchmark/README.md)按 45 个程序组列出出处、主程序验证和逐输入实测。可直接查阅 [289 个函数配对](benchmark/cn-qcp/pairs.csv)和 [1,561 个配对输入](benchmark/cn-qcp/cases.csv)。[配对说明](benchmark/cn-qcp/README.md)介绍如何核对来源、复现输入和比较两端结果。

[回归测试](regression/README.md)单独保存。[QCP 401 逐题基线](regression/qcp-401/cases.csv)列出源码、函数、规约、判定和执行轨迹摘要。

## Experimental baseline environment

CN verification and Fulminate now share the latest upstream build checked on
2026-10-17 (`b4a2f00923`, opam switch `tespec-cn-5.2`). The benchmark drivers lock
the actual binary/runtime identities and reject incompatible old caches. See
[the installed toolchain and checks](docs/experiment-toolchain.md) before starting
a new batch; historical results retain their original build identities.
