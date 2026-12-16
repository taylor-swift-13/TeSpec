# 从 Require 构造单次执行的回归记录

测试日期为 2026 年 12 月 17 日。sac 本地版本为 `5c590005`，SMT 子模块为 `2cb25d2e`。执行器版本和 SHA-256 见 [构建记录](../../bin/tespec-symexec.build.json)。

## 样本与结果

从 sac 的 examples 和随 TeSpec 发布的 QCP_examples 选取常规 QCP 能处理、能定位完整规约的 500 条目标。按路径和函数名去重后是 140 个 C 文件、457 个函数，其中 326 条来自 sac，174 条来自 TeSpec。不同目录的同内容示例分别计数。每条规约只生成一个候选输入。这个样本无法代表所有 QCP 程序。

| 检查范围 | 完整执行 | PASS | FAIL | UNKNOWN | ERROR |
| --- | ---: | ---: | ---: | ---: | ---: |
| 入口、安全性和出口 | 239 | 184 | 2 | 314 | 0 |
| 上一行的 53 个未决终态追加空间 SMT | 239 | 187 | 2 | 311 | 0 |
| 另测所有中间注解和调用边界 | 222 | 165 | 4 | 313 | 18 |

默认检查使用 32 位布局、inline、循环和调用深度上限各 16。macOS ARM64 原生执行器使用 6 秒超时。Linux x86-64 静态执行器经 Blink 在同一台 Mac 上复测，超时设为 30 秒，快速排序有一例用 180 秒额度复跑。两端 500 条的绑定、入口分支、完整性、返回值、按地址比较的内存快照和判定一致。未在原生 Linux 主机上运行。空间 SMT 和全边界两行是 macOS 原生结果。空间 SMT 每条查询限时 1500 毫秒，串行和三线程重跑一致，新增通过的三条都叫 `chars_initialize`。

默认检查的两条 FAIL 来自 QCP_demos_human 和 QCP_demos_LLM 中的 `simple_arith/add.c`。两个 `add1_2` 都执行了 `*x++`，移动了指针。地址 4096 的整数初值为 1，返回时仍为 1，Ensure 要求该位置变为 2。可以直接复测其中一个目标。

```bash
python3 -m pip install -e '.[instance]'
python3 -m spectest run runtime/qcip/QCP_examples/QCP_demos_human/simple_arith/add.c \
  --function add1_2 --include-dir QCP_examples/QCP_demos_human \
  --output-dir .spectest/add1_2
```

## 尚未判定的情况

默认检查的 314 条 UNKNOWN 中，有 53 条已获得完整终态。其余 261 条没有形成完整执行。

| 原因 | 条数 |
| --- | ---: |
| 无法生成候选，如高阶参数、自定义类型、嵌套列表 | 119 |
| 无法确认入口谓词或展开为具体堆 | 108 |
| 依赖无函数体的外部契约 | 20 |
| 自动候选被完整 Require 拒绝 | 6 |
| 无法确定返回值或终态堆 | 5 |
| 循环达到上限 | 2 |
| 目标没有函数体 | 1 |

全边界检查的 18 条 ERROR 涉及派生规约下的注解变量作用域或调用处无法解析的旧状态引用。默认入口出口检查不检查这些注解。

## 其他回归

另取 55 份现有作业，去掉绑定后生成 55 个候选任务，33 PASS、5 FAIL、16 UNKNOWN、1 ERROR。其中部分作业把预期返回值作为未受 Require 约束的 With 变量，自动取值可能与实际结果不符。对同一批作业的 135 组人工输入启用具体执行检查，82 PASS、1 FAIL、2 INVALID、49 UNKNOWN、1 ERROR。两组的 ERROR 都是 StructFilter 对程序变量使用了当前 QCP 注解不接受的下标语法。

[新增的端到端测试](../../tests/test_concrete_instance.py)覆盖析取绑定、命名规约、单独改错内存或返回值、固定部分输入、局部存在量、别名冲突、数组、浮点和提前返回等情形。sac 的 1,168 项常规测试通过。运行单项回归可使用以下命令。

```bash
python3 -m unittest tests.test_concrete_instance
```
