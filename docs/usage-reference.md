# TeSpec 使用接口参考

`qcp-spectest` 的公开输入是：

1. 一份同时包含 QCP spec 和 C implementation 的源文件；
2. spec 引用的本地 QCP headers/strategies，以及 `Import Coq` 对应的 `.v`
   definitions（若有）；
3. 目标函数及可选的 named spec；
4. 可选的 C `main` 或 `binds`，各自提供具体测试入口。

输出按 bind 给出 `PASS / FAIL / CRASH / UNKNOWN / ERROR / INVALID`，并保存特化源文件、QCP
日志和 Coq VC。默认仅在本机检查，需要生成 ITP 候选时可显式启用证明代理。

## 用 C main 提供入口

```sh
python3 -m pip install -e '.[driver]'
python3 -m spectest run cases/add_one/add_one.c --function add_one \
  --main examples/drivers/increment.c --output-dir .spectest/main
```

驱动在 C 中计算 `x + 1`，把 7 交给 `add_one`。工具推得 `With v = 7`，从 QCP 记录目标函数的返回值 8。`main` 自己返回的 0 不参与判定。可以重复 `--main` 传入多份驱动，每份驱动对应一个独立输入。`--main` 与 `--binds` 互斥。

- 驱动使用 `int main(void)` 和一次直接调用。可以只写调用前的局部初始化、赋值和调用，也可以在文件开头给出目标原型与所需的类型声明。目标源码另由 `run SOURCE` 指定。Zig 编译驱动，Wasmtime 在 32 位线性内存中执行前缀。入口传递后不执行 `main` 的后缀。驱动应来自可信源码。
- 自动识别单作用域、直线初始化、取地址的标量、定长数组、指针表、常量下标写入和未初始化槽位。保留空指针、别名、内部偏移及有符号性。普通驱动最多 256 个单元。间接写入、作用域不确定、越界下标或无法定位的指针会导致采集失败。自动标记时也会拒绝将指针转换为数值，以免重定位改变地址关系。
- 可以按值传入具名 `struct`。类型声明需在截获处可见，允许可解析的标量、指针、定长数组和已声明的嵌套结构体。位域、联合体和无法确定布局的字段不在自动采集范围。按值实参需要已初始化的全部字段。每个参数副本最多 4096 字节。传入 `f(x, &x.v)` 时，副本与 `&x.v` 所指的原对象各有一个地址。零填充和字段计算由 C 完成。
- 结构体返回值在 `instance.return_value` 下按 `kind: "struct"`、`tag` 和 `fields` 记录。每个字段包含路径、字节偏移、存储类型和值。QCP 读出返回时的私有对象，再与目标布局逐项核对。填充不参与比较，副本基址不进入终态，字段里的指针值仍需一致。字段缺失时无法确认完整返回。
- 自动导出的驱动可以用 `TESPEC_CELL` 标注结构体字段、全局对象、未初始化状态与目标地址。`TESPEC_REGION` 给没有可读单元的对象保留地址。标注由生成器提供，属于输入。值和指针边取自调用时的内存，Require 仍要在完整入口上验证。无可解析符号的函数指针不能从一个数字恢复。
- 对单个文件作用域的整数定长数组，若 Require 用 `::full` 指定相同的十进制长度，Auto 可从已标记的完整已初始化单元恢复列表。捕获器在目标调用处核验全局对象的实际地址和偏移。入口检查还会核验 QCP 给出的全局符号、长度、逻辑变量和全部拥有的单元。只接受唯一的同类型连续候选。已有显式绑定优先。
- 传递回调时，在 `main` 之前用 `#pragma tespec callback f step` 把目标形参 `f` 关联到当前编译单元的函数 `step`。直接传入 `step` 或 `&step`。编译器检查函数类型，捕获器在入口核对实参与符号相等。传入 QCP 的是本次 Wasm 实例中的非零函数表索引。索引不指向数据内存，也不授予调用权限。回调的函数指针规约和高阶逻辑绑定仍需单独建立。见[带来源的回调驱动](../regression/qcp-398/callbacks/README.md)。
- `artifacts/job.json` 保存驱动路径、摘要和实际捕获的入口。双路报告的 `results[].driver.path` 可再次交给 `--main`。导出只重建 C 存储，可能还需要原规约的类型参数、逻辑见证或外部模型。要逐项核对已有返回值和终态，可用[完整记录](../examples/increment-execution.json)重放。
- 兼容 32 位整数、指针和有限的二进制浮点存储，浮点值按位核对。128 位整数和 `long double` 只允许导入未初始化存储。入口可编码及逻辑值可恢复，不保证递归谓词、数组谓词和高阶关系都能在 Auto 中证明。

### 循环受限后如何继续

双路 Auto 直接运行 `run --main` 时，默认先展开 64 轮。只有已确认同一入口、联合结果为 UNKNOWN、至少一路因 `loop_unroll_limit` 停止且另一路已通过或也触及上限时，才考虑重试。显式指定 `--loop-unroll-limit` 会固定上限。单路、保存的作业、`--binds` 和其他后端均沿用原上限。

1. 对每个输入，从 32、16、8、4、2 倍中选预算允许的最大倍率。达到上限的分支按首次进程用时乘以倍率估算，已通过的一路沿用测得的用时。两者都要能在扣除首次原生执行开销的余额内完成。
2. 只有当同一倍率下的每个输入都能承受同批最大的首次扣款时，才共享作业。扣款包括两路中较高的累计执行、探测和回读成本。`--timeout` 约束每个输入每一路的原生执行，捕获、证明和整批墙钟时间另计。
3. 保留调用者内存、帧、首次推得的变量、类型及规约选择。工具核对程序、执行器、附加定义和两路各自的入口。每个选中的输入最多重试一次，整对采用第二次结果，包括 FAIL 或 UNKNOWN。其余输入保留首轮结果。

`loop_schedule.plan` 记录候选输入的两路耗时和选择。`results[].stage` 标明 `first` 或 `retry`。`loop_schedule.first.report` 保留首次双路报告。单批重试用 `qcp-spectest-scheduled-pair/v1`，见 `loop_schedule.retry.report`。多批用 `qcp-spectest-scheduled-pair/v2`，`results[].retry_job` 从 1 开始编号，对应 `loop_schedule.jobs` 中各批的倍率、输入、预算和 `retry.report`。汇总报告和导出执行仍按输入顺序排列。

## 自动构造具体初态

安装 `python3 -m pip install -e .`。最小作业是 `{"source":"input.c","function":"f"}`。省略 `binds` 时生成一组输入。显式提供时使用[非空数组](binds.schema.json)，每项独立运行一次。命令行 `--binds` 读取同一数组，`analyze --write-binds` 输出可直接填写的模板。

| 字段 | 含义 | 省略时 |
| --- | --- | --- |
| `id` | 作业中唯一的 C 标识符 | 按位置命名，如 `case_001` |
| `spec` | 本次输入选用的具名规约 | 继承作业的选择 |
| `args` | 顶层函数的 C 实参 | 从 Require 和目标布局选取 |
| `values` | `With` 声明的逻辑值 | 由约束和候选内存求出 |
| `types` | `With` 的类型参数 | 普通类型优先尝试 `Z` |
| `memory` | 入口的完整内存单元数组 | 从参数和规约构造候选堆 |
| `outcome` | 重放的返回值和完整终态内存 | 由 inline 记录这次执行 |
| `externals` | 被调函数名到 C 语句串的映射 | 沿用源码和执行器的外部调用语义 |

### 同一次执行的两项检查

Auto 默认采用 `qcp.execution = "both"`。已有完整初始堆时同时启动两路 QCP VCG。需要生成输入时先执行 inline，再固定同一组实参、逻辑变量、类型和观测到的堆运行 modular。两路共用一份目标布局和导入库。汇总前按用例 ID 核对入口，堆按地址、类型和值匹配。

- inline 展开被调函数体，检查调用时的 Require 及其返回时的 Ensure，忽略普通断言，在每个实际到达的循环头上检查适用的不变式，包括被调函数内部。
- modular 检查调用所需的条件与资源，按契约允许的后继状态检查调用者，并检查断言和循环不变式。实测返回值和终态不会进入这些假设。

下面的输入可以直接保存成 `--binds` 文件，用于 [increment_cell](../cases/increment_cell/increment_cell.c)。这里 `return` 为 `null` 表示函数返回 `void`。

```json
[{
  "id": "at_seven",
  "args": {"p": 4096},
  "memory": [{"address": 4096, "type": "int", "value": 7}],
  "outcome": {
    "return": null,
    "memory": [{"address": 4096, "type": "int", "value": 8}]
  }
}]
```

`outcome` 只用于双路作业。检查器从记录的入口重放程序，逐项核对返回值和终态。由初态推得的 `With` 绑定要通过原始 Require。一次检查覆盖报告中的这一组绑定。若需对同一可见输入的所有逻辑绑定做检查，见[声明检查](contract-testing.md#用一次执行实例化规约)。

`report.json` 中的 `results[].replay` 记录 `MATCHED`、`MISMATCH` 或 `INCOMPLETE`，省略 `outcome` 时记录 `CAPTURE`。重放不符报 `ERROR / execution_mismatch`，入口不同报 `ERROR / different_entries`。完整执行、入口相同、两路都通过且重放相符时，汇总判定才是 PASS。使用 `executions` 路径下的数组可重放已确认的执行，包括规约被违反的执行。

`results[].inline` 和 `results[].modular` 各自保留 `auto_status`、`itp_status`、最终 `status` 和原因。双路设置固定，不能额外指定边界开关。诊断时可单独选择 `inline` 或 `modular`。单独的 inline 默认检查循环不变式，可用 `--no-invariant-vc` 关闭。`--call-vc` 和 `--assertion-vc` 分别启用调用和断言检查。只给边界开关的旧作业仍按 inline 处理。单独的 modular 固定开启三项。原生基线用单路策略。


```json
{
  "source": "input.c",
  "function": "bump",
  "spec": "inc",
  "binds": [{"id": "at_seven", "values": {"v": 7}}],
  "qcp": {"execution": "inline", "call_vc": true}
}
```

这里假定 `bump(int *p)` 的 `inc` 规约声明了 `With (v: Z)` 和 `data_at(p, int, v)`。给定 `v=7` 后，工具为 `p` 选择地址。给定 `args`、`values` 或 `types` 中的值保持不变。未填写的输入和 `{"symbolic": true}` 标记的值由工具补全。省略整个 `binds` 可生成一例。分离的规约可用 `--spec-file` 或作业字段 `spec_file`。

需要固定链表内部地址、共享指针或哨兵时，可以直接给出具体堆。下面这组输入固定了上述 `bump` 的指针和初值。

```json
[{
  "id": "at_seven",
  "args": {"p": 4096},
  "values": {"v": 7},
  "memory": [{"address": 4096, "type": "int", "value": 7}]
}]
```

`--main` 和主实验的驱动捕获使用 `qcp.memory_scope = "caller"`。捕获的单元属于调用者，Require 只能取得其中授权的子堆。其余部分记录为 `memory_search.caller_frame`，各路证明只能使用获授权单元。双路报告在比较终态和导出重放时接回完整帧。当前无法排除新分配区域与隐藏帧在中途发生重叠时，会拒绝这份观测。直接提交 `memory` 默认使用 `"owned"`，要求完整匹配被测函数的足迹。重放包含调用者帧的记录时沿用 `"caller"`。

使用 `memory` 时须给齐 C 参数。未指定的普通类型参数优先尝试 `Z`，本次检查只覆盖实际选定的类型实例。工具沿已初始化的指针逐层读取单元，结合 Require 为缺失的逻辑变量提取候选值。每个单元的地址为正整数，类型采用 [JSON Schema](binds.schema.json) 中的 C 拼写。指针类型写作 `void*`，空指针值写作 `0`，未初始化单元的值写作 `null`。空数组表示空堆。最多 256 个单元，按目标字长检查对齐、范围与重叠。Auto 仍要验证原 Require，实际入口必须逐地址、类型和值一致。原生执行器自行建立的入口与指定堆不一致时，报告 `invalid_instance_observation`。经完整堆检查确认的绑定会在 `resolved-binds.json` 保存该堆。

对按值传递的 `struct`，`args` 里的数字表示参数副本的地址。用 `memory` 固定每个字段，退出作用域后参数副本会被释放。对全局结构体，单元还可带 `"lvalue": "origin.x"`。入口证明沿用 QCP 为该全局量生成的符号地址和目标布局偏移，回放按 `&origin.x` 取址，并核对实际数值地址。换执行器或改动源文件后需重新核对地址。

函数、映射等高阶逻辑值可写成 `{"type":"Z -> Z","rocq":"(fun n : Z => n + 1)"}`。类型采用 QCP 拼写，表达式是原目标环境可见的闭合 Rocq 项。入口保留 `With` 变量和对应等式。检查器使用原目标打印的类型，在局部变量作用域外检查项。若类型或导入无法核实，结果不计为已验证的通过。需要用到具体地址的函数指针还必须满足原 `FpSpec` 契约。只有数值地址时，执行器报告 `unresolved_function_pointer_spec`。

如果原程序只声明了带规约的被调函数，可以在同一份绑定里提供依赖的测试实现。例如对 `int step(int x)` 写 `"externals": {"step": "return x + 1;"}`。工具把语句放在该声明的原规约后，只允许补充唯一的声明，禁止覆盖目标或已有实现。两种策略均使用这份翻译单元。inline 执行依赖的语句，modular 依据调用契约生成义务。测试结论取决于所给依赖，不能据此断言依赖对所有输入都符合自己的规约。高阶项与外部语句均应来自可信输入。

1. 生成器从 Require 提取整数比较、加减乘、合取与析取、列表长度、部分下标约束和数组长度关系。Z3 首次求解限时 750 毫秒。仅当结果为 unknown 时，保留全部约束和偏好再试一次，限时 1500 毫秒。自动列表长度上限为 64。默认偏好短列表和互异、对齐的地址。未指定的普通类型参数可尝试 `Z`，浮点输入可用数值或 `fp32(...)`、`fp64(...)` 字面量。类型已知的未约束 With 可以选取一个候选值。对于固定入口，如果无法确定 With 变量的类型，且它未出现在 Require 中，则报告缺失的变量名。生成器不会从返回值或 Ensure 反推这些输入。
2. 新入口把绑定与完整 Require 合取，保留原始规约供递归调用。每个析取分支最多搜索 256 个节点，深度达到 64 就停止该路径。整数存在量和隐式全局变量可以从等式、区间端点和小整数中选值。指针可尝试空指针或不同的对齐地址。执行器检验整个分支的纯条件、值域、存储范围和分离性，无法确认具体堆时跳过函数体。
3. inline 执行器在代入 Ensure 之前记录实际返回值和终态堆。原 QCP 返回检查器把该值代入 `__return`，在实际终态上检查原 Ensure 和资源归属。内存是 QCP 目标机的逻辑内存，按地址比较，未初始化单元的值为 `null`。单精度与双精度保留 IEEE 位串，例如 `fp32:0x3f800000`。目标长双精度字面量以 `fp128:round(1.25)` 记录舍入的原参数，避免依赖宿主机的 `long double` 精度。这里没有编译并运行宿主机的 C 程序。
4. 查看 `results[].generated_inputs` 和 `results[].instance`。后者包含入口分支序号、初末内存、返回次数和返回值。`predicate_unfolds` 统计成功入口路径上用于构造堆的谓词展开次数，包括形状数组和多维数组，不计失败分支。`summary.concrete_executions` 统计完整执行，包含 Ensure 未决的执行。将报告中 `resolved_binds` 指向的文件交给 `--binds` 可重放候选输入。分支选择、局部存在量和隐式全局变量由同一版本的执行器重算。无候选的用例不会写入重放列表。

选择 `"execution": "modular"` 时，`instance` 只报告确认的入口和初始堆。即使判定为 PASS，`return_count` 仍为 0，`return_value` 和 `final_memory` 均为空。两个策略使用相同的候选生成过程。详见[入口和外部调用语义](auto.md#两种策略共用具体入口)。

### 递归谓词和数组

- 遇到 `Let` 定义时，执行器按谓词标识和形参展开，给每个分支的存在量分配新标识。构造子等式可以确定列表头尾。多个子树各自选择地址，最后连同周围的堆一起检查。
- 外部谓词可以使用 QCP 已加载的部分 `core` 策略。只接受以单个目标谓词为右侧、可用已知事实匹配守卫、通过展开子目标或基础分支证明目标的规则。仅有左侧展开或两侧消去规则时，不能据此生成堆。这里沿用 QCP 的策略信任边界，没有为策略另做 Coq 内核认证。
- 对 `With` 的类型推断优先使用具体声明，例如 `IntArray2::full` 的嵌套列表类型比 `Zlength` 的泛型参数提供更多信息。生成器也尝试从外部声明构造有限的有类型项。它不会据此推断不透明函数的含义。
- 整数数组的 `full_shape`、`seg_shape` 可选取具体单元值。`Array2`、`Array3` 按连续布局检查各维长度，`PtrArray2` 单独分配指针表和每一行。多维展开最多处理 1024 个列表元素，包含各层的子列表。传入不规则的连续矩阵时不会自动补齐。
- 常规返回检查未解决目标时，执行器可按类型和地址从返回堆中绑定目标的存在量。每个单元只能匹配一次，纯条件和剩余资源也要检查。找不到这样的见证时，单凭这次搜索失败不能判定 Ensure 错误。

一次 PASS 仅覆盖本次初态。已完全指定的输入违反 Require 时为 INVALID。自动搜索失败或生成的候选被拒绝时为 UNKNOWN。缺少函数体、使用外部契约的符号结果、循环截断、多个返回状态、内存未具体化或存在未决 VC 也可能得到 UNKNOWN。更复杂的高阶谓词、递归堆、自定义归纳类型和多维数组常需显式绑定或额外证明。当前具体堆检查以 32 位目标布局为准。

### 从 C 内存恢复绑定

生成器先根据 C 参数、目标机布局和 Require 的数值约束选择对象大小及地址。它分配有类型的单元，从数组、记录字段和指针连接中读取标量、列表或树，并保留已显式给定的输入。初次尝试失败时可以重试空结构、小结构及非空地址上的零长度结构。原生搜索最多尝试五组偏好，进入新尝试前检查四秒或作业时限中较小的预算。Auto 还可为序列生成一组长度为 1 的小规模候选。每组候选都必须通过对应绑定下的原始 Require 检查。

`results[].memory_search` 中的 `plan` 记录候选单元及逻辑变量的读地址。`exact_memory_match` 比较完整内存，`observed_read_addresses` 在内部节点重分配后核对根地址、字段偏移、类型、值和指针连接。值为 `null` 表示无法从观测确认整个计划。正式判断以 QCP 实际接纳的初态、实际返回值及终态为准。

如果原生报告为 `concrete_entry_unavailable`，Auto 可以对有完整绑定的候选逐一检查。遇到相互关联的标量列表与记录列表，字段数、元素数和构造器能唯一对应时，从同一段数组按组取值。对于只含端点指针的头结构，可分别分配头和链节点，回读一个或两个端点及节点载荷。若两个指针指向同一种单链结构，也会尝试独立的两条链（其中一条为空），或分配一个不计入载荷序列的尾哨兵。它们都是初态建议，仍需通过原谓词检查。

若 C 结构比递归构造器多一个指针，可尝试把它作为指回上层的链接。回读时要验证父节点地址，子节点不能共享或成环。若头文件只声明了递归构造器，Auto 可从当前导入库的同名归纳类型中恢复唯一的零参构造器。补充声明仅写入暂存副本，报告用 `layout.imported_constructors` 记录。多义或不匹配的定义不能作为依据。

局部数组退出作用域时，执行器可以合并独立元素及未初始化区间的权限。需要验证存储类型、范围、无重叠和完整覆盖，不能仅凭下标 0 的单元释放整块数组。

遇到字符指针和整数列表时，可以尝试以零结尾的字符数组，逻辑列表只包含终止符之前的字符。遇到由四字节枚举标签和联合体组成的结构时，可按目标布局选择一个只含标量的成员，按偏移回读构造器参数。成员序号只用来提出标签值。若规约定义的标签或字段对应关系不同，候选仍会在 Require 检查中被拒绝。

`entry_match.status` 为 `MATCHED` 时，`attempts` 记录入口检查用的原始 VC 清单、源码摘要、目标布局大小前提、检查脚本和已审计的依赖。用 `--binds` 加上 `resolved_binds` 指向的文件可以重放选中的绑定。原生报告路径保存在 `native_report`。即使入口匹配，外部函数只留下符号结果、展开超限或出口义务尚未解决时，结论仍可为 `UNKNOWN`。

在同一次双路检查中，如果入口 VC、布局、证明脚本、依赖和编译环境全部一致，另一路可以复用已成功编译的入口证明。`attempts[].proof.compiler.paired_entry` 给出 `owner`、`shared` 和 `request_sha256`。接收方有自己的时限和假设检查。编译失败、超时及执行结论均不共享。若 `Require` 已经证明，后续执行超时由 `execution_timeout_after_entry_proof` 标记，勿将它归为初态绑定失败。

当原始入口无法完成执行时，`physical_replay` 可提供独立的诊断轨迹。该入口把 Require 替换为选中的具体单元。若高阶逻辑变量无法绑定，使用占位的 `Ensure emp` 并记录 `NOT_CHECKED`。必要时仅对诊断副本移除函数体内的证明注释，标为 `body_annotations: OMITTED`。即使保留并提交了原 Ensure，原 Require 仍为 `NOT_ESTABLISHED`，回放不参与整例判定。

## QCP 基准的谓词预检

对一批固定作业，先生成准入记录。命令接收显式的作业文件列表，不读取运行结果。

```sh
python3 scripts/audit-qcp-corpus.py --output out/predicate-audit.json group/*/job.json
```

查看各作业的 `eligible`、`issues`、`aliases` 和 `modules`。缺失模块应补齐该程序依赖的库。多份声明或导入上下文不一致时，在原头文件中写明完整模块名，或在作业的 `dependencies/coq` 下提供准确的逻辑路径。只有 `Extern` 的命题需要提供实际解释。修改输入后重新预检。

`scripts/run-qcp-corpus.py` 在两个执行范围共用的作业上先做预检。被排除的规约进入 `report.json` 的 `excluded`，每条只计一次，不占用 `--limit`，也不计入执行状态。可唯一绑定的短模块名在副本里展开为全名。原始作业与 `predicate-audit.json` 保存在对应的 `artifacts` 子目录。`NEEDS_BINDINGS` 仍表示当前无法生成可执行的绑定模板。

比较两个版本时，应在运行前固定作业与准入名单，并对两个版本采用同一名单。原始覆盖集仍可全部运行，另报全量结果和剔除原因。[500 条实测](evaluation/concrete-instance.md) 给出了这两种统计。

## Auto 后端与原生结果

`run`、`check` 和 `run_job` 默认运行 Auto。使用 `--backend native` 或 `run_job(path, backend="native")` 可直接取得原生报告。预算参数 `--smt-timeout-ms` 和 `--rocq-timeout-ms` 分别控制单次 SMT 查询和单次原始目标内核检查。Python 参数为 `smt_timeout_ms` 和 `rocq_timeout_ms`。默认值为 2000 和 20000，取值范围均为 1 到 60000 毫秒。

双路报告中的 `branches.inline.report` 和 `branches.modular.report` 指向各自的 Auto 报告。每份 Auto 报告包含原生报告路径 `native_report`、逐例 `auto_route` 和尚需处理的 `itp_vcs`。自动生成的绑定见 `resolved_binds` 指向的文件。旧作业要删除 `qcp.spatial_smt` 和 `qcp.spatial_smt_timeout_ms`，这两个字段会触发配置错误。

### 入口绑定与证明预算

两路使用同一组已确认的入参、逻辑绑定和资源。生成调用处的 VC 时，在前件和后件的副本上代入同一份入口值。调用者与被调函数按各自的声明解析名字。当前全局标量从观察点的存储读取，指针槽的所有权不涵盖其指向对象。结构匹配保留字段路径，算术检查单独化简地址。对推导出的恒等延续，生成器显式标注输入值和状态类型。即使等式两侧的逻辑变量都被替换，Rocq 仍能推断表达式的类型。

Auto 按检查方式和义务种类共享 Rocq 预算。默认每组 20 秒，按最多 16 个不同的证明根分批，同一个 VC 的全部根始终在一起。单个 VC 可以超过这个分批阈值。一个批次须先完成编译和依赖核对，才会记录其中的有效证明。后续超时不会抹掉此前批次的证明。

如果仅剩一组还有未决目标，且该组已经成功证明部分 VC，其余全部属于已完成编译的开放目标，Auto 会把本次调用中各组没用完的时间集中给这些目标。最多再试一次，上限是单组预算。成功的凭证用 `recovered_with_slack_ms` 标记本次分配的毫秒数。这个数字是分配上限，实际运行可能更快。

检查 `original_decision.proof.reason` 时，`batch_open_root` 表示该批完成，但至少一个必要的根没有证明。`group_budget_exhausted_before_start` 表示前面的批次用完了本组时间。两种情况都不能用来推断规约为假。未决的原始目标仍可交给 ITP。

## 原生执行后的求解路线

双路检查自动把未决的原始 VC 交给本地 ITP 重放。作业中的 `itp.proof_cache` 或 `run --proof-cache` 可指定证明源码目录。设置 `"itp": {"generate": true}` 或 `run --itp-generate` 允许证明代理在重放不能解决时生成候选。缺少证明或没有可检查的 VC 时保留 UNKNOWN。

独立路线对照命令 `python3 -m spectest routes job.json --output-dir out/test` 默认走 Auto。双路线评测显式指定 `--route both`，只做证明重放使用 `--route itp --itp-replay-only`。作业中的 `qcp.execution` 选择 inline 或 modular。[路线参数和配置示例](auto.md#auto-与-itp-的独立对照)

## 执行语义

一次运行只测试选定的输入。下面的细节适用于 inline。

- `while`、`for`、`do-while` 不要求循环不变式；条件每轮求值并剪枝；
- 有函数体的 callee 直接执行函数体，启用调用检查时额外验证契约；
- 调用发生时自动计算实参，建立 fresh callee 参数栈单元，把当前 heap 带入；
- callee 返回后自动删除其参数栈单元，把返回值和修改后的 heap 合回 caller；
- 支持嵌套调用和有限递归，每次调用使用独立 PSTree 运行帧；
- 具体列表上的 `Zlength`、`Znth` 和列表下标在送入 SMT 前归约；SMT 判真的
  safety VC 进入 `proof_auto.v`，不再重复生成 manual split witness；
- 递归 `Let` 谓词展开时，对构造器等式做通用一阶合一，直接实例化存在变量；
  分支选择只依赖闭合 guard，不在每一层递归调用 SMT；
- 目标函数执行结束后仍按原始 `Ensure` 生成和检查 VC。

自动和 manual 的边界按证明来源固定：

- `qcp_auto`：QCP/SMT 已写入并核验 `proof_auto.v`；
- `manual`：QCP/SMT 未关闭，保持
  `UNKNOWN / residual_vc_requires_proof`，只允许在 `proof_manual.v` 中由模型
  或人完成。

核心不包含 `coq_auto`，也永远不会填写 `proof_manual.v`。自动层不读取程序名、
案例名或 binds id；QCP 归约只处理 assertion AST 上的通用闭合运算和有界量词，
随后统一交给 SMT。

只需指定顶层函数的输入。被调函数的 C 实参由调用点计算。

循环和调用都有防护上限：

- 超过 `loop_unroll_limit`：`UNKNOWN / loop_unroll_limit_exceeded`；
- 超过 `call_depth_limit`：`UNKNOWN / call_depth_limit_exceeded`。

上限不会被当成成功。

## 最短用法

项目已经自带修改版执行器和 QCP/QCIP 运行时资源，不需要
`/home/yangfp/sac_c_parser` 或 `/home/yangfp/QCIP` 才能运行：

- `bin/tespec-symexec`：修改版具体符号执行器；
- `runtime/qcip/QCP_examples`：通用 headers 和 strategies；
- `runtime/qcip/SeparationLogic`：通用 Coq VC 基础库。

领域相关资源不放在全局 runtime。每个回归案例自己保存 C、header、strategy 和
`.v` 依赖；Coq 文件按逻辑模块路径放在
`cases/CASE/dependencies/coq/LOGICAL/MODULE.v`。工具从源码及递归 include
中发现 direct/`From ... Require Import`，本地优先并递归 stage 传递依赖。
不存在项目级 `providers` 兜底目录：源码中的 `include strategies` 必须能从
源码目录或该 job 显式配置的 `qcp.include_dirs` 中解析，避免案例隐式串用依赖。

直接测试仓库外的新题时同样适用这一布局：在 `SOURCE.c` 当前目录或其上级目录
建立 `dependencies/coq/LOGICAL/MODULE.v`。例如
`Import Coq Require Import Logical.Module` 对应
`dependencies/coq/Logical/Module.v`。QCP header/strategy 可以与源码放在一起，
或通过 `-I DIR` / job 的 `qcp.include_dirs` 指定。

Coq definition 与 concrete heap 执行语义是两个层次：`.v` 模块为生成的 VC
提供逻辑定义和证明环境；QCP `Let` separation predicate 可由执行器直接展开，
而只有 `Extern Coq` 声明的 separation predicate 还需要 strategy 才能指导
heap 物化和归约。

可先检查项目内资源和系统依赖：

```bash
scripts/check-runtime.sh
```

先分析目标 spec：

```bash
cd /path/to/specTest
python3 -m spectest analyze SOURCE.c --function FUNCTION [--spec SPEC]
```

如果逻辑签名位于非相对路径可找到的 header，给 analyze 同样的 `-I DIR`。工具会
递归读取本地 quoted includes，仅用于发现 `Extern Coq` 参数类型。

分析结果在 `argument_bindings`、`value_bindings` 和 `type_bindings` 中列出允许填写的名称。示例值只用于说明，模板不会把示例当作固定输入。对于 `Require n == N`，可以固定 `args.n` 或 `values.N` 中任意一个，也可以同时指定并让执行器检查两者是否一致。

创建 binds：

```json
[
  {"id": "empty", "args": {"p": 4096, "n": 0}, "values": {"xs": []}},
  {
    "id": "three",
    "args": {"p": 8192, "n": 3},
    "values": {"xs": [4, 8, 15]}
  }
]
```

然后直接运行：

```bash
python3 -m spectest run SOURCE.c \
  --function FUNCTION \
  --binds BINDS.json \
  --loop-unroll-limit 64 \
  --call-depth-limit 64 \
  --output-dir .spectest/my-run
```

已有 job 也可运行：

```bash
python3 -m spectest check cases/callee_heap/job.json
```

## Binds 输入

`args` 绑定目标函数 C 实参：

- 整数形参用 JSON 整数，浮点形参使用 JSON 数值。
- 指针形参用具体数值地址，例如 `4096`；不同且不可别名的对象使用不同地址；
- 省略要推断的实参。不能包含未知名字。

`values` 绑定 spec 的 value-level `With`：

- `Z`、`nat`、整数型：JSON 整数，如 `-7`；
- `bool`：JSON `true / false`；
- `list Z`：JSON 数组，如 `[1, 2, 3]`，自动编码成 `cons(..., nil)`；
- 嵌套 list（例如 `list (list Z)`、`list (list (list Z))`）直接使用嵌套 JSON
  数组；编码器按 `With` 声明的 Coq 类型递归编码；
- 任意归纳类型的构造子树：
  `{"ctor": "Some", "args": [9], "type_args": ["Z"]}`；
- 显式类型和值：
  `{"type": "option Z", "value": {"ctor": "Some", "args": [9]}}`；
- 任意 Coq/QCP 类型的无损后备形式：
  `{"type": "addr_avl_tree", "qcp": "avl_node_model(...)"}`；
- 已知正确的任意 QCP 逻辑项也可直接写
  `{"qcp": "<QCP expression>"}` 或原始字符串。

`ctor` 可递归嵌套，所以 tree、option、pair、用户自定义 inductive 等不需要
Python 预先认识其类型。QCP 的 C assertion parser 从目标 `With` 类型推断
constructor 的多态实参；`type_args` 用于明确记录/校验输入意图。

例如 `sll(p, xs)` 同时给 `args.p` 一个地址、给 `values.xs` 一个列表；QCP
根据 `Require` 在该地址物化有限 heap。执行器不按 `sll`、struct 名或字段名写
特例：

- QCP `Let P(...) = assertion` 按定义做多态/值参数替换和分支展开；
- 递归或相互组合的 `Let` 谓词不要求预设深度；只要控制下一节点的地址/构造器
  数据已由 binds 闭合，就按实际结构展开，并受 predicate application limit
  保护；
- `Extern Coq` 分离谓词使用源码通过 `include strategies` 声明的规则；
- 只有 Coq declaration、没有 `Let` 或 strategies 的谓词没有可执行语义，工具
  不会猜测它的 heap 布局，只能保留 residual VC 或报告无法执行。

## Job 格式

```json
{
  "source": "callee_heap.c",
  "spec_file": "optional_separate_spec.qcp",
  "function": "callee_heap",
  "spec": "optional_named_spec",
  "binds": [
    {
      "id": "three_increments",
      "args": {
        "p": 4096,
        "n": 3
      },
      "types": {
        "A": "option Z"
      },
      "values": {
        "v": 4,
        "N": 3
      }
    }
  ],
  "output_dir": "../../.spectest/callee_heap",
  "qcp": {
    "loop_unroll_limit": 64,
    "call_depth_limit": 64,
    "include_dirs": ["QCP_examples/QCP_demos_LLM"],
    "timeout_seconds": 30
  }
}
```

`spec_file` 用于公开输入分离为 implementation 与 QCP spec 的情况。工具会在
内存中把该 full spec 附着到 `function`，不会修改任一输入文件。若 `source`
已经包含 full spec，应省略 `spec_file`；两者同时提供会被拒绝。`spec` 仍表示
同一函数存在多个 named spec 时的名称选择，不是文件路径。

`qcip_root` 和 `binary` 通常不需要填写；默认分别解析为当前项目的
`runtime/qcip` 和 `bin/tespec-symexec`。只有显式测试另一套运行时时才覆盖它们。
因此复制整个 `specTest` 目录后，路径会随项目位置自动变化。

每个 bind 可单独覆盖作业的 `spec`。请只填写声明过的变量。空数组、重复的 ID、未知字段都会被拒绝。

## 结果和 residual VC

- `PASS`：QCP/SMT 已关闭全部 VC；
- `INVALID` 表示已完整指定的绑定违反原始 Require。
- `FAIL` 表示进入函数后确认违反规约或已启用的边界条件。
- `UNKNOWN`：路径上限、求解/证明超时或尚未关闭的 VC，不等于 spec 错误；
- `CRASH` 表示在已判定 SAT 的入口下，执行某个被测操作时确认了运行安全违规。已经反证的安全性 VC（例如除零）给出 `invalid_safety_vc`。对于权限违规，报告的 `reason` 区分缺读权限（`missing_read_permission`）、缺写权限（`missing_write_permission`）、读未初始化单元（`uninitialized_read`）或缺被调规约所要求的资源（`missing_call_permission`）。权限尚无法判定时，整例为 `UNKNOWN`。
- `ERROR` 表示输入、parser、执行器、依赖或报告协议故障。执行器进程收到异常信号也属于此类。

例如，从 `Require emp` 进入后执行 `return *p;` 可以得到 `CRASH`。调用 `free(p)` 时，若其合同要求拥有 `p` 对应的单元，而当前路径可确认缺少该资源，则报 `CRASH / missing_call_permission`。这里的权限由当前测试规约和执行策略确定，即使这个地址在宿主机器上可读，也不足以满足该规约的访问要求。

Auto 对可核查的安全中断附带可选字段 `safety_evidence`。双路报告分别查看 `results[].inline.safety_evidence` 和 `results[].modular.safety_evidence`。两路独立检查，沿用原有 `status`。每路所有中断共用一份额外的 Rocq 证明时限。没有证明记录时，不能据此推断该操作安全。

- `kind=denied_access` 记录请求的半开区间、当前拥有的区间与初始化状态，以及第一个阻断字节 `witness.byte`。缺权限的证明以活跃堆未超出记录范围、私有槽没有占用该字节为前提。未初始化读要求明确的 `Noninit` 字节，仅有未指定值的规约不够。
- `kind=safety_vc` 给出原始 VC 的名称和索引、入口存储和满足对齐与分离条件的布局。Rocq 对所有符合条件的布局否证整个原始安全命题。这个结论依赖 QCP 的地址解释参数。
- 两种证明都使用已核对的 32 位大端 QCP 内存模型，要求入口已接受且此前各 VC 均有效。涉及未解释的外部效果、抽象或采样时不生成这两类证明。证明只涉及所给状态的权限或指定 VC，执行可达性由驱动和 QCP 提供。

统计整次测试时读取 `results[].status`。另一个字段 `test_result` 记录原始证明义务的三值合取。权限错误中止执行、且此前没有 VC 被反证时，它是 `UNKNOWN`。若已有 VC 被反证，它是 `FAIL`。两种情况下，已确认权限违规的整次执行都报 `CRASH`。

使用外部调用提案时，原生输出中的 `spec_test.test_result` 和 `phases` 只描述当前候选下的 VC。举例来说，错误的长度提案可能使客户端的返回 VC 成为 `INVALID`。在其前提尚未证明时，原生的 `overall` 仍是 `UNKNOWN`，TeSpec 也不会把它计为规约失败。`instance.result_projections` 将每次使用的提案连到独立的 `guard_vc`。检查 `instance.pending_effect_vcs` 可以定位仍需证明的前提。中断时可能尚未生成根，缺少该列表不能证明执行成功。

在 `instance.result_projections` 中，`N:rel(5,?,[1,2])` 表示查询逻辑关系 `rel`。问号是调用返回值，其他位置已实例化。`value` 为 `"1"` 表示排除零，`"0"` 表示排除所有非零结果。两者都只限定分支，不能用作实际返回地址。`predicate_queries` 记录按需查询，空答案表示没有建议。同一个查询在不同调用处可以共享求值，但每次使用都要核对自己的 `guard_vc`。详见[调用处的分支证明](branches.md#从调用关系里提取分支条件)。

modular 对调用结果做条件推理。一个自相矛盾的后件可以让后续蕴含式平凡成立。仅有 modular 的 `PASS` 不能证明存在合法返回。双路检查还要求 inline 在同一个入口得到有依据的返回值和终态。

已知输出目录的重试会先撤下旧 `report.json`，不删除原证明产物。程序、job 和外置规约的
哈希来自实际读取的字节；发布报告前复核这些输入及执行器二进制，执行中发生变更或
删除则拒绝发布结果，避免把旧执行的 PASS 关联到新输入。

QCP/SMT 未关闭的目标保存到 `vc/manifest.json`，结果为
`UNKNOWN / residual_vc_requires_proof`。只允许修改 manifest 指定的
`proof_manual` 文件，然后运行：

```bash
python3 -m spectest check-proof PATH/TO/vc/manifest.json
```

检查器验证其余 Coq 文件哈希，拒绝 `Admitted`、`Abort`、新公理和关闭检查等绕过方式，
命令写在同一行也会检查。Coq 8.20 编译后，受控模块核对完整原始 `VC_Correct` 接口，
逐目标执行 `Print Assumptions`，核对允许的既有库假设及其完整身份；从依赖文件
导入的未批准公理同样不能产生 PASS。报告保存实际假设，不把有库假设的证明标为 Closed。
假设名完整保留 Unicode 和撇号。Coq 标出的未检查 guardedness、positivity、unsafe
hierarchy、UIP/额外 Theory 或无法识别的审计记录均明确拒绝，不能被同时出现的
允许公理掩盖。编译/审计结束后复核 manifest、证明和依赖哈希；变化或证据缺失时
保存 UNKNOWN。完整证书流程也在内核检查结束后处理证据缺失，不保留陈旧 PASS。

每次检查先移除旧 `proof_report.json`；版本探测超时、编译失败或超时均写回 UNKNOWN，输入校验拒绝
也不会留下旧 PASS。`check-proof` 的 PASS 表示 Coq 编译和假设审计通过，
`independent_kernel_replay` 为 `NOT_RUN`；它不表示 QCP 自动证明或独立内核复核。
需要独立 `coqchk` 的完整证据时使用完整证书检查流程。

测试报告的 `vc/manifest.json` 保存所有原始证明义务。`itp_vcs` 按执行列出仍影响测试结论的目标。
新版执行器为可关联的返回、断言和安全 VC 写出 `proof_roots`。一条诊断 VC 可以对应多个原始 Coq 目标。
映射或证明文件无法核对时保留整组。已确定的功能错误仍可能有影响 `CRASH` 分类的安全义务。

## 执行一次测试的证明任务

```bash
skills/qcp-spec-test/scripts/run-agent.sh OUTPUT/report.json --output PROOF_OUTPUT
```

控制器逐次准备证明候选，核对原始目标、输入、依赖和目标布局。匹配的已有证明源码优先在
本次环境重新编译、审计假设并运行独立内核检查。成功重放的执行消耗 0 个 agent token。
仍需填写证明时，默认请求 `gpt-6.1-sol`。每次尝试的检查开销及实际模型调用分开记录。
`CHECKED_DECISION_VCS` 的内核覆盖范围见 `kernel_checked_goals`，其他原生或 SMT 结果保留各自证据。
`prepare-run-certificates` 的默认完整证书流程仍覆盖整个原始接口。单个 VC 的反证仍需可达性证据才能升级为执行反例。

## Assertion 语法

Python 只解析 function-spec 外壳和 `With`，`Require / Ensure` assertion
主体完整交给项目自带 `bin/tespec-symexec` 中的 QCP assertion parser。详细语法见
[QCP assertion coverage](qcp-assertion-coverage.md)。
