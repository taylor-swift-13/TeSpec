# 只给 QCP 声明，怎样测试规约

下面的接口承诺返回原值，允许最后一个单元保存任意整数。

```c
int weak(int *p)
/*@ With v
    Require *p == v
    Ensure exists w, __return == v && data_at(p, int, w) */;
```

仅凭这条声明，可以检查“返回值是否唯一”和“原单元是否可能被改写”。运行 [vary.json](../examples/contracts/vary.json) 即可同时检查两者。它没有提供实参、逻辑变量、内存或预期输出。

```sh
python3 -m pip install -e .
python3 -m spectest check examples/contracts/vary.json --output-dir .spectest/vary
```

```json
{
  "query": "contract",
  "source": "observations.c",
  "function": "weak",
  "binds": [
    {"id": "stable_result", "vary": "return", "expect": "reject"},
    {"id": "two_final_heaps", "vary": "memory"}
  ]
}
```

第一项找不到两个不同的返回值，符合预期。第二项给出同一入口下的两种终态，说明调用者不能依靠这条规约推断原值仍在。把函数换成同文件的 `read`，第二项就会失败。函数体即使存在也不会执行。文件必须能被 QCP 前端解析，指针是布局模型中的数值，整个过程不访问相应的主机地址。

## 选择要问的问题

| 每个 bind 的内容 | Auto 回答的问题 |
| --- | --- |
| `{}` 或省略整个 binds | 能否找到满足 Require 且至少有一个合法输出的入口 |
| `{"args":{"p":4096},"values":{"v":7}}` | 固定这些参数后能否找到一对入口和出口 |
| `{"outcome":{"return":7}}` | 是否存在一个入口允许这个返回值 |
| `{"vary":"return"}` | 同一入口能否返回不同的结果 |
| `{"vary":"memory"}` | 同一入口的终态能否在某个字节的所有权、初始化或内容上有差异 |
| `{"vary":"outcome"}` | 返回值或终态内存中是否至少有一项可能不同 |

所有查询都可以部分指定 `args`、`values` 和 `memory`。用 `spec` 指定具名规约。`vary` 和 `outcome` 互斥。前者的两份 Ensure 共享实参、With 变量、入口分支和入口堆，分别选择返回值、终态、局部存在变量和出口分支。未持有或未初始化的存储内容不参与比较。浮点返回值区分正负零，合并 NaN 载荷。若要断言结果唯一，先用同一输入检查存在合法结果，再用 `vary` 期望排除差异。空关系也无法产生两个输出。

[read.json](../examples/contracts/read.json) 展示了如何指定一对观测。假设初始内存有一个值为 7 的 int，提出返回 7 并把内容改成 8。

```json
{
  "memory": [{"address": 4096, "type": "int", "value": 7}],
  "outcome": {
    "return": 7,
    "memory": [{"address": 4096, "type": "int", "value": 8}]
  },
  "expect": "reject"
}
```

省略某个端点的 `memory` 会让求解器选择该端点的完整足迹。给出数组就固定整个足迹，`[]` 表示空堆，单元的 `value: null` 表示占有但未初始化。求解器可从观测反推绑定。入口检查得到的第一个模型不会限制后续搜索。

## 判定与证据

- `entry=UNSAT` 给出 `INVALID_INPUT`。前置条件矛盾不能让负例通过。
- `entry=SAT` 后，`relation=ADMITTED` 表示存在所求见证，`REJECTED` 表示所求关系不可满足。`expect` 默认是 `admit`，也可写 `reject`。满足预期给出 `PASS`，违背预期给出 `FAIL`。
- 未支持的语言结构、定义上下文和求解超时给出 `UNKNOWN`，查看 `stage` 和 `reason`。无法解析的作业或前端错误由命令行报错。
- 结果在 `report.json`。有解时查看 `witness`，找到差异时再看 `alternative`。字节按模型地址排序。每个查询在 `contracts/<id>/` 下保存前端输出和已生成的 `entry.smt2`、`relation.smt2`。
- 所有声明结果都标记 `execution=NOT_RUN`。合约允许两种结果可能是有意的抽象。对实际代码的路径安全、内部断言、调用权限或可达性，使用执行测试。

## 可判定范围

声明测试使用 Auto 和 32 位 QCP 布局。整数、指针、精确的有类型单元、长度可确定的整数数组和列表、可有限展开的量词与透明谓词可组合使用。[trail.json](../examples/contracts/trail.json) 给出了以整数列表为递归参数的 [Fixpoint](../examples/contracts/Trail.v)。纯浮点规约支持 fp32、fp64 和最近偶数舍入。每个状态最多 512 字节，显式整数列表和量词区间最多 128 项，前后分支组合最多 64 组。具体表达式仍须能翻译到支持的运算。

任意 Rocq 证明脚本、高阶绑定、未确定长度的递归结构、歧义导入、混合浮点堆等可能留下未决项。声明任务不生成供 ITP 处理的执行 VC。不要指定 `externals`、`execution` 或边界开关。可选 `qcp` 字段为 `binary`、`qcip_root`、`include_dirs`、`architecture_bits`、`timeout_seconds`。内置二进制适用于 Linux，其他平台可用 `qcp.binary` 指向同版本的本机执行器。

[固定输入、无输入和历史观测的逐项结果](../regression/qcp-398/README.md) · [执行测试的 Auto 与 ITP](auto.md)
