# AI 协作记录

|问题与提示词摘要|建议|采纳或拒绝理由|验证结果|提交编号|
|---|---|---|---|---|
|阅读 PRD/PROTOCOL/SCORING，梳理输入事件、动作、状态转换与资源约束|用能力索引（skill→在线节点集合）+ FIFO 等待队列 + 活动会话表实现单文件 Switch；终态动作先返回、再按队列调度；同刻 tick→done→其他|采纳：与协议第 38、25 条完全对应；先写 docs/SPEC.md 再实现|SPEC.md 与 PLAN.md 先行提交|9a140c6|
|实现 student.py 的 Switch|在 __init__ 维护 nodes/skill_index/tasks/waiting/active/completed/cursor/rng；register 更新时保留 busy；offline 将被中断任务按 seq 插回等待队列后立即改路|采纳：既满足“重复注册保留占用”，也满足“下线立即改路”；seq 保证改路回退不破坏 FIFO|run_public_tests.py 30/30|6b9b9a1|
|custom 策略如何设计|候选先过滤 finish≥deadline；对剩余节点按 lat/cost/load 三项加权和升序，同分按 ID|采纳：三项分别可解释（时延、成本、负载）；权重用隐藏指标 P 网格搜索验证后取均匀权重 (1,1,1)，避免过拟合|P 在 8 类场景 × 3 种子均值 0.7585（搜索最优 0.7642，差 0.6%）|6b9b9a1|
|“为省时间 custom 先只做静态选路”|简化选路|拒绝：隐藏评测固定使用 custom，且用户要求设计自己的策略；按加权和实现并做实验验证|8 类场景 custom 的 P 均高于基线|6b9b9a1|
|故障改路、前驱依赖、取消/完成后的调度|offline 把 active 中该节点任务放回等待队列；_dispatch 检查 deps 全部在 completed；done/cancel/expire 后统一调用 _dispatch；成功派发后 cursor+1|采纳：修复了 v1 初版 5 项失败原因；v1 日志保存为 fail_before_v1.txt，修复后 7/7 通过|自拟测试 2/7→7/7，公开测试 23/30→30/30|6b9b9a1|
|随机事件 fuzz 校验状态不变量|写 300 个种子 × 300 步随机事件检查器（派发容量、前驱、截止时刻、busy 与 active 一致性、重复交付）|初次报 5 例“cap”失败，排查后为检查模型未考虑“重复注册缩容保留既占用”，非交换机缺陷；修正模型后 0 失败|fuzz 0 失败；容量收缩场景手工回放确认不再超派发|6b9b9a1|
|操作台如何“来自同一 Switch 实例”|python 标准库 http.server + 内嵌 HTML/JS，服务端单例 Console 持有 Switch，所有按钮转成 step(event)，状态读 snapshot() 与日志|采纳：无需第三方包；通过预览驱动按钮验证 T1→B、推进 5s 完成、A 下线后 T2→B|frontend/server.py 与 index.html 实测；README 写入启动方法|ef351e1|
|实验 1 的节点参数|初版 20 节点时延 1–12 秒、容量 1–4，导致完成率始终 100%|拒绝初版：曲线无区分度；改为 20 个窄域节点、时延 8–18 秒、容量 1–2，到达率 0.5–10 请求/秒|图 1 出现明显饱和趋势，custom 48.0% 对基线 32%|ef351e1|
|图 2 平均时延与成功率同时报告|双纵轴：左轴成功任务交付-到达均值，右轴 random 成功率|采纳：防止只看时延下降而忽略样本筛选；README 已说明|图 2 数据与 CSV 核对|ef351e1|
|图 4 单位成功任务成本|按“到达率实验”与“节点数实验”分别画折线，缺失(无成功任务)标注无可用数据|采纳：比条形图更能体现随负载变化；无成功任务路径单独验证 cost=None|成本均值 custom 3.22/5.04 对基线 4.73–5.51|ef351e1|
|评分自测与提交前核对|results/self_score.py 复现 SCORING.md 隐藏评测公式（8 组 × 10 种子、custom）；逐项核对 PRD 第 05 节清单，修正 SPEC 中 custom 描述，报告补写受测版本与 PR 链接占位|采纳：25.68/30 自测与检查项由脚本输出；EDF 派发变体仅 +0.17 且让热点组略降，拒绝以免过拟合|`python results/self_score.py`；`results/data/self_score_summary.csv`；公开 30/30、自拟 7/7|6b9b9a1（受测 student.py 版本；文档修订提交见 git log）|
|报告正文生成|report/fill_report.py 用 python-docx 在模板封面两页之后追加摘要、原理比较、架构协议、算法、实验、测试与 AI 协作|采纳：保留封面/承诺书原样，正文另起一页；python-docx 仅用于生成报告，student.py 仍只用标准库|REPORT.docx 5 张图、4 张表、63 段|d387f50（自测脚本与文档核对修订提交见后）|
