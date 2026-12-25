# 操作台

交互操作台使用 Python 标准库实现，通过 `channel.py` 调用实际运行的 `Switch`，节点、队列、回执和结果都来自真实事件。

## 启动方法

在项目根目录执行：

~~~bash
py -3.12 -B frontend/console.py
~~~

输入 `help` 查看命令。一个最小演示：

~~~text
register A math 1 2 2
register B math 1 5 1
request T1 math 20
show
tick 3
show
offline A
show
online A
show
~~~

界面显示在线节点、拓扑、节点负载、执行中任务、等待队列、路由派发、故障改路和结果统计。
