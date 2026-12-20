# 自拟测试

运行：

```bash
cd EXP_05---Modern_Switching_Final_Experiment
python student_tests/test_switch.py
```

也可用 `--old <path>` 对旧版实现运行同一组测试，复现失败记录。

## 覆盖场景（7 个）

1. 故障改路、取消顺序与旧回执：offline 将被中断任务退回队列并立即改路；取消执行中任务先返回 `cancelled` 再派发等待任务；旧节点回执被忽略且不重复交付。
2. 截止边界：同一时刻 tick 到期优先于 done；到期任务只 expire 不 result；截止前完成唯一交付。
3. 前驱并行与汇合：根任务完成后两条分支并行派发，汇合任务等两条分支都成功后才执行，前驱未完成的等待任务被跳过。
4. 重复注册与重复请求：重复注册保留占用并可更新能力；重复任务 ID 不再次派发；新容量约束后续派发。
5. 满载排队与释放调度：容量满时排队，`done` 先返回 `result` 再按等待顺序 `start`；无匹配能力立即 `reject`。
6. 发现、轮询与随机种子：`discover` 包含忙节点、支持 target 过滤；`round_robin` 游标从 0 递增；`random` 固定种子 42 可复现。
7. 取消等待中与执行中任务：取消等待任务只返回 `cancelled`；取消执行任务释放占用并派发队首就绪任务。

## 先失败后通过的真实记录

| 版本 | 提交 | 自拟测试 | 公开测试 | 日志 |
|---|---|---|---|---|
| v1 初版（仅注册/发现/转发/基础排队/超时） | `203f60a` | 2/7，5 项失败 | 23/30 | `student_tests/logs/fail_before_v1.txt` |
| v2 修复故障改路/前驱/取消与完成后调度 | `6b9b9a1` | 7/7 通过 | 30/30 | `student_tests/logs/pass_after_v2.txt` |

v1 失败的 5 项对应缺陷：offline 把任务从 active 删除后未放回等待队列并改路；`request` 派发时未检查前驱是否成功；`done`/`cancel` 后未继续调度等待队列；`round_robin` 游标未在成功派发后递增。

另有初始骨架 `student.py`（commit `7bb6e88` 之前的占位实现，`step()` 返回 `None`）在公开测试中为 0/30，实现后为 30/30。
