# 开发计划

|次序|任务与依赖|修改范围|验收命令或方法|初始状态|
|---|---|---|---|---|
|1|从原版基线观察动作，先约定规格|docs/SPEC.md、PLAN.md|python demo.py --baseline --trace 和 python run_public_tests.py|基线 0/30，设计完成|
|2|先写失败用例，固定取消与改路语义|student_tests/|python -m unittest discover -s student_tests -v|待测|
|3|实现注册、队列、会话、故障和策略|student.py|复跑自测和公开测试，运行小组跟踪和混合组|待实现|
|4|复用核心，提供交互与可回放事件|frontend/|python frontend/console.py --demo|待实现|
|5|固定业务轨迹，计算时延与费用，绘制四图|results/|python results/experiment.py|待实验|
|6|依据实测记录填写学校模板并验收|report/REPORT.docx、docs/|核对逐页打印效果、版本、图表数据、协作与局限|待整理|

每一步在本地分支保存可复查的版本。实测状态写入 ACCEPTANCE.md。远端发布与正式 PR 链接回填在确认后进行。
