# dll_remove_strong 结果与成本

| 项目 | 结果 |
|---|---|
| CN 主程序 | 验证通过，使用已有 CN 5.2 兼容谓词 |
| QCP 主程序 | 19/19 原始 VC，Coq 编译、假设审计和独立内核检查通过 |
| teSpec Auto | inline 9/9、modular 9/9 PASS |
| Fulminate | 9/9 PASS |
| 重建节点控制 | CN/Fulminate 与两种 Auto 均为预期 FAIL |
| 测试 ITP | 按本轮范围暂缓 |

原始 VC 的证明保留既有运行库假设：地址解释、函数外延性、命题外延性。候选证明不含 admit 或新增公理。跨工具语义对应经过结构核对与对照测试，尚无独立的形式化等价定理。

[gold 定义](../../programs/dll_remove_strong/gold.json) · [输入、输出与完整阶段回执](evidence/gold-validation.json)

| 工具 | 策略 | 阶段 | 范围 | 累计秒 | 峰值 KiB | CLI token |
|---|---|---|---|---:|---:|---:|
| cn | — | verification | gold_validation | 2.072554485988803 | 46892 | 0 |
| qcp | — | generation | gold_validation | 0.5434812809689902 | 90084 | 0 |
| qcp | — | coq_compile | gold_validation | 14.78473034891067 | 695432 | 0 |
| qcp | — | kernel | gold_validation | 120.98136476997752 | 1737020 | 0 |
| qcp | — | assumption_audit | gold_validation | 2.2515116190188564 | 591828 | 0 |
| qcp | — | proof_source_preparation | proof_origin | 0 | — | 0 |
| tespec | inline | auto_layout | gold_validation | 53.96604762983043 | 550632 | 0 |
| tespec | inline | native | gold_validation | 3.0309792519547045 | 21652 | 0 |
| tespec | inline | auto | gold_validation | 1.0803134470479563 | 57536 | 0 |
| tespec | modular | auto_layout | gold_validation | 55.17357168509625 | 550616 | 0 |
| tespec | modular | native | gold_validation | 2.9994558800244704 | 21664 | 0 |
| tespec | modular | auto | gold_validation | 1.0675885830423795 | 57552 | 0 |
| fulminate | — | pipeline | gold_validation | 2.806836387142539 | 46616 | 0 |
| fulminate | — | test | gold_validation | 0.024746366951148957 | 1920 | 0 |
| tespec | inline | auto_layout | gold_control | 5.998670645989478 | 550208 | 0 |
| tespec | inline | native | gold_control | 0.3567226700251922 | 21628 | 0 |
| tespec | inline | auto | gold_control | 0.18668976001208648 | 58596 | 0 |
| tespec | modular | auto_layout | gold_control | 6.392959831980988 | 550576 | 0 |
| tespec | modular | native | gold_control | 0.36626616097055376 | 21340 | 0 |
| tespec | modular | auto | gold_control | 0.19786881399340928 | 58576 | 0 |
| fulminate | — | pipeline | gold_control | 0.3361767600290477 | 46524 | 0 |
| fulminate | — | test | gold_control | 0.0029519099625758827 | 1920 | 0 |

本轮无模型 CLI 调用。原组新证明的入口编辑与单节点证明调整来自本会话，缺少独立作者阶段时间、RSS 和 token 遥测，按未知保存。已测执行、编译、审计、内核及控制的成本均保留。
