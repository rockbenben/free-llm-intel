---
name: verify-state-recovery
description: 修改 state_transaction.py 的事务清单、批量发布、重放或冲突检测，以及 atomic_io.py 的原子写入时，用此技能穷举验证三文件恢复结果。
---

# 事务恢复的有界验证

有效清单中的目标若都处于旧态或新态，恢复必须使全部目标达到新态并清除清单。只要有一个目标冲突，恢复必须抛出 StateError，并保留全部目标和清单的原始字节。
否则一次恢复可能在发现后面的外部编辑前，已经发布了前面的文件，留下不一致的归档。

普通 CI 和每日巡检通过 `tests.ci_suite` 自动运行 `tests/test_state_transaction.py` 中的 `test_exhaustive_three_file_recovery`。调整枚举范围时同步核对该测试的预期计数。

在仓库根目录运行以下命令可单独复查。验证器只依赖 Python 标准库，复现版本为 CPython 3.15.1。

```sh
python .agents/skills/verify-state-recovery/check.py
```

预期输出为 `PASS: 216 completed, 784 conflicts preserved`。脚本在临时目录中用真实 Batch.commit 写入 v1 清单，只在生成清单时拦住首次 _publish。随后对每种初态调用真实 recover，再读磁盘核对目标和 pending.json。

## 范围和假设

- 固定三个不同的 docs/articles/example/*.en.md 目标，各自选择创建、替换或删除。每个目标枚举旧值、新值、缺失和一种外部内容。创建的旧值与删除的新值都是缺失，去重后共 (3 + 4 + 3)³ = 1,000 种状态，包含任意部分已发布的组合。
- 内容按是否等于旧值或新值分类，假设摘要无碰撞。只检查调用结束时的内容和清单状态，不检查中间写入次数。
- 假设单写者、普通文件、有效清单、恢复期间无新干扰且磁盘操作成功。未覆盖任意批量大小、锁、损坏清单、断电持久性或重放中再次中断。中断和锁另跑 `python -m unittest -v tests.test_state_transaction`。

## 定位与同步

覆盖基线为 `23f385c5831d9a2afd74f7e289538c7b8339de70`。运行前用以下命令核对工作树。

```sh
git diff 23f385c5831d9a2afd74f7e289538c7b8339de70 -- state_transaction.py atomic_io.py
```

重点检查 state_transaction.py 的 Batch.put/remove/commit、_target、_current、_digest、recover、_publish，以及 atomic_io.py 的 atomic_write_bytes、_atomic_output 和 replace_with_retry。确认清单生成的拦截点、允许路径、内容分类和清单清理时机仍与代码吻合。

失败时按 ops 和 before 的下标还原三个文件。None 表示缺失。对照 blocked、targets、expected 和 journal_matches 检查拒绝时是否改写前项、成功时是否遗漏删除。若夹具或版本假设已过时，先核实新契约，再更新枚举和预期计数。若契约仍成立，保留反例并报告缺陷。

修改验证器后在临时副本分别移除 _publish 首轮的旧值与新值检查、把删除分支的 path.unlink() 改为 pass。前者应在第三个创建目标被外部改写时暴露前两项被创建，后者应在前两项创建、第三项删除时暴露旧文件残留。丢弃副本后重跑原版。只有确认验证范围与新提交一致后，才将上面两处基线更新到该提交。
