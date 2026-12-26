# 操作台

## 启动

~~~bash
python frontend/console.py
python frontend/console.py 命令脚本.txt
~~~

## 说明

终端界面通过 channel.Channel 启动 worker.py 中的真实 Switch，状态取自 snapshot()，动作来自 step()。

| 命令 | 作用 |
|---|---|
| reg id skill[,skill] capacity delay cost [time] | 注册节点 |
| off id [time] / on id [time] | 节点下线 / 重新上线 |
| req task skill deadline [deps\|-] [target\|-] [time] | 发起请求 |
| done task agent time / cancel task [time] / tick time [task] | 回执 / 取消 / 时钟 |
| mode static\|random\|round_robin\|least_load\|custom | 切换策略 |
| topo / load / queue / path / result / snap | 拓扑、负载、队列、转发路径、结果、快照 |
| reset / help / quit | 重置 / 帮助 / 退出 |
