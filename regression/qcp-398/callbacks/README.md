# 回调入口的独立复验

四份 C 文件逐字节取自 TeSpec 提交 [`bd854b9047`](https://github.com/taylor-swift-13/TeSpec/tree/bd854b904721fd59e8ab01a290a5d9bc26e248f4/regression/qcp-398/c)。
[当时的清单](https://github.com/taylor-swift-13/TeSpec/blob/bd854b904721fd59e8ab01a290a5d9bc26e248f4/regression/qcp-398/references.json#L8409)
按编号记录了每个驱动。[旧运行器](https://github.com/taylor-swift-13/TeSpec/blob/bd854b904721fd59e8ab01a290a5d9bc26e248f4/tools/qcp_reference.py#L27-L52)
用 `-include` 引入目标源文件，用 `-DTARGET` 指定函数，在宿主机上检查 C 断言。
[本地清单](manifest.json) 记录原提交、路径、两个文件各自的 SHA-256 和回调实参。

| 编号 | sac 示例源文件 | 目标函数 | 回调形参 | 驱动与实参 |
| --- | --- | --- | --- | --- |
| 1035 | `features/abstract_spec.c` | `test` | `f` | [test.c](test.c) 中的 `callback` |
| 1049 | `features/fp_spec_print.c` | `trigger` | `f` | [trigger.c](trigger.c) 中的 `preserve`，同时传入指向整数 7 的指针 |
| 1050 | `features/fp_spec_print.c` | `trigger_poly` | `hash` | [trigger_poly.c](trigger_poly.c) 中的 `constant` |
| 1077 | `features/nested_spec.c` | `nested_spec` | `f` | [nested_spec.c](nested_spec.c) 中的 `nested` |

## 复现

从仓库根目录运行。使用与[主实验](../../../docs/main-study.md)相同的 QCP 驱动清单、执行器和运行库，指定一个空输出目录。

```sh
python3 tools/benchmark/callback_study.py "$OUT" \
    --qcp "$QCP_MAIN/manifest.json" --binary "$EXECUTOR" --runtime "$RUNTIME"
```

工具在输出目录内展开 `TARGET`，把 `assert.h` 替换成条件失败时触发 trap 的宏，并在文件头声明 `#pragma tespec callback 形参 符号`。
驱动只执行到目标调用处。捕获器检查实际传入的函数与声明的回调符号是否相等，记录该 WebAssembly 实例的函数表索引和数据内存。
各驱动独立编译，相同的索引可以指向不同的函数。

双路 Auto 只接收这次调用的实参和内存。历史数值地址 65536、逻辑值、类型赋值、驱动提供的外部函数体及返回后的断言均不作为 QCP 证明依据。
回调的契约仍需独立验证。结果保存在 `$OUT/callbacks.json`，
`main` 路径相对输出目录，`archive` 相对本目录，`source` 使用[来源清单](../../qcp-401/manifest.json)的路径。
`original_vcs` 统计每路 `vc_results` 条数，`residual_vcs` 单列剩余证明目标。入口未确认时，可能已有前置证明目标而尚未生成函数体 VC。
