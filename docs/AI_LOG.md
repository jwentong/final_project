# AI 协作记录

|问题与提示词摘要|建议|采纳或拒绝理由|验证结果|提交编号|
|---|---|---|---|---|
|需求澄清：先把 AgentSwitch 的协议、状态、动作、评分规则讲清，再决定实现边界|AI 建议先读 PROTOCOL.md、public_cases.py、simulator.py、SCORING.md 与 baselines.py，确认“交换机只返回动作、状态由仿真器独立维护”，并列出事件表与动作表|采纳：仿真器会在收到 start 时自己记账、在 done/tick 时会校验动作合法性，交换机不能自己推进时间或凭空返回 result|通读五个文件后在 docs/SPEC.md 写出输入、状态、动作、约束与验收条件|0fcaaf0|
|TDD：先写取消释放、tick 同刻到期、offline 改路与旧回执、并行汇合、custom 截止可行性五个自拟测试|AI 建议先让桩实现跑出真实失败并保存日志，再实现功能|采纳：5 个测试先得到 5 failed（AssertionError/None），实现后同样命令 5 passed|python -m pytest student_tests -q：失败 5 failed in 0.08s（tdd_red.log），通过 5 passed in 0.01s（tdd_green.log）|d93c3e7|
|核心状态机：如何维护节点注册表、等待队列、活动映射与完成集合|AI 建议把等待队列保持为到达顺序，offline 时把执行中任务放回并按原 seq 排序；dependents 用 completed 集合判断；tick 一次性过期所有 deadline≤now 的任务|采纳：这样公开用例 18–24、26–30 的“先终态动作、再调度等待任务”顺序能对上；不改教师用例|python run_public_tests.py：30/30 PASS，基础功能 50.00/50|d93c3e7|
|custom 策略设计：评分公式含 R、L、C、J 四项，需在 8 组基础场景上无协议错误|AI 先实现线性加权 时延 + 0.15*费用 + 负载比 并做网格搜索，后将评分改为 时延/剩余时限 + 2*负载比 + 0.05*费用，且只选 now+delay<deadline 的可行节点；等待队列用 EDF 排序|采纳：8 组场景×种子 1/2/3 的 24 组平均综合 P（按 SCORING.md 公式）四种基线为 0.6665–0.7054，custom 为 0.7511；在种子 1/2/3/42 对比多个参数后取该组，同时证明不可行节点会被跳过（自拟测试 5）|results/data/exp4_strategy_cost.json：custom 平均单位成功成本 5.15，四种基线 6.15–6.34；平均按时完成率 88.6% vs 84.3–84.7%|d93c3e7|
|故障与改路：offline 后旧 done 必须失效，资源要回到等待队列|AI 建议在 offline 时从 active 移除并清空该节点 busy，旧回执按“active.get(id)==agent”校验|采纳：public_cases 第 27、30 项均通过；自拟测试覆盖旧 agent 回执返回 []|python run_public_tests.py 第 27、30 项 PASS|d93c3e7|
|实验结果：四张对照图、种子与原始数据||时间先后冲突的风险：先跑 custom 调参再写实验，实验脚本固定种子 1/2/3 与教师 scenario，原始数据由脚本当场生成|results/run_experiments.py 重跑生成 results/data/*.json 与 fig1–fig4；图 1 到达率 8 时 custom 88.0% vs 基线 76.8–77.0%|74dc36e|
|操作台：本地网页显示拓扑、选路、负载、队列与结果|AI 建议标准库 HTTP 服务 + 原生 JS，所有操作走同一个 Switch.step，并在 advance 时按协议补 tick 与 done|采纳；自测发现 advance 把毫秒当秒用，修复为秒后 1s 未完成、再 2s 收到 result；旧 done 校验保持|frontend_smoke.py：注册→请求 start→+1s 仍 active→+2s result=1；python frontend/server.py 启动 http://127.0.0.1:8060|74dc36e|
|Word 报告：使用学校模板，保留答题纸与诚信承诺书，从第二页起写正文|AI 建议用 python-docx 在原模板后追加：原理比较、架构协议、算法与伪代码、四张实测图与分析、AI 协作独立验证与局限|采纳：不去掉模板任何承诺内容，正文四章均可对应 PRD 报告 20 分的五项要求|python-docx 重新打开 100 段、11 页、4 张图片；document_render 检查版面正常|d93c3e7/74dc36e|
