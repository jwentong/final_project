# 终端操作台

在项目根目录运行 python frontend/console.py，Windows 也可双击本目录的 start.cmd。Python 3.12 标准库即可。默认有 A、B 两个数学节点。时间只随 go 命令推进，事件按到期、完成、输入排序。每次操作后读取同一 Switch 的快照；log 显示完整事件、动作与快照。路径中多个节点代表先后尝试。终态记录显示任务结果，分母包括仍未完成的请求。

## 复现故障改路
逐行输入以下命令，或从根目录运行 python frontend/console.py --demo。

~~~text
find math
go 1
req T1 math 9
go 2
off A
go 2
go 2
log
~~~

第 1 秒派给 A，第 3 秒 A 下线改派 B，第 5 秒收到 A 的回执无动作，第 7 秒 B 交付，合计 6。命令 req 的时间是相对允许时长，操作台换算为绝对截止时间。

## 现场操作
重新启动后逐行输入，观察排队、依赖与取消。用 up A math 2 4 2 可在运行中提高容量。help 给出完整格式。

~~~text
mode static
req x math 20 A
req y math 20 A
req z math 30 - y
cancel x
go 4
go 4
quit
~~~
