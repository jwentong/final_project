# 自拟测试

`test_switch_extra.py` 仅使用标准库 `unittest`，直接实例化真实 `student.Switch`。在项目根目录运行：

```bash
python -m unittest discover -s student_tests -v
```

|用例|边界与预期|
|---|---|
|01 取消执行中任务|先返回 `cancelled`，同一动作列表再调度等待者；被取消任务的迟到回执与重复取消不得释放新占用或重复交付。|
|02 旧回执与改派|A 下线后 x 改派 B 且 y 在 B 等待；A 的旧回执不得释放 B，只有 B 的有效回执交付 x 后才启动 y。|
|03 截止时刻并列|`start+delay == deadline` 不可交付；`tick` 先令 x 超时，再启动等待的 y；随后旧回执与重复 tick 均静默。|
|04 并行汇合缺分支|y 超时后即便 x 成功、容量闲置，汇合任务 z 仍缺成功前驱；到自身期限时只过期一次，不误启动。|
|05 故障退回次序|A 的 x、y 退回后与既有等待 z 按原到达次序竞争 B；旧回执不能抢占，B 依次执行 x、y、z。|
|06 重复注册与能力更改|同编号增容保留正在执行的占用并立即使用新槽；改技能不中断在途任务，但新不匹配请求被拒绝。|
|07 指定忙节点|指定 A 的 y 在 A 忙而 B 空闲时仍等待 A；新请求指定已离线节点属无路由，立即拒绝。|

原始红绿记录位于 `evidence/logs/`：

- `selftests_before_implementation.log`：在未实现基线上 `Ran 7 tests`、`FAILED (failures=7)`，退出码1（`.exit.txt`）。失败原因均为基线 `step()` 返回 `None`。
- `selftests_after_implementation.log`：最终代码 `Ran 7 tests`、`OK`，退出码0。对应功能提交 `d746059`；红测和基线证据提交 `1fda1cc`。

首次实现后有两个测试断言本身写错：用例04忘记其他事件到达已到期时刻也会先触发协议到期检查；用例05最初没有占满 B，导致 z 按静态策略合法地选了空闲 B。核对 `PROTOCOL.md` 与动作序列后修正的是测试夹具/预期，而不是放宽核心逻辑；修正后7项全部通过。公开测试另见项目根 `run_public_tests.py`，最初 `0/30`、最终 `30/30`，日志同在 `evidence/logs/`。
