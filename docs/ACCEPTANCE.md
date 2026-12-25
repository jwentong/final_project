# 验收记录

Python 3.12.14，Windows。教师原版 7bb6e88，规格 57504e4，测试初版 f477bf2，核心 7083da8，原报告受测项目 ae02172，当前受测版本为本地 student.py 的 SHA-256 前缀 6f1fd64cc060（统一 LF）。以下命令在仓库根目录运行，日志位于 docs/evidence/。历史失败输出在实现前产生，保留断言内容并省去本机工作目录前缀。

|场景|预期与实测|复现命令|证据|受测版本|
|---|---|---|---|---|
|基准与初始状态|基准 8 项中成功 7 项，空实现 0/30|python demo.py --baseline --trace 与 python run_public_tests.py|baseline.txt、before.txt|7bb6e88|
|取消补位|原返回 None，修复后依次 cancelled x、start y A，忽略旧回执|python -m unittest discover -s student_tests -v|red.txt、green.txt|f477bf2 → 7083da8|
|截止碰撞|原返回 None，修复后 expire x、expire y、start z A，重复 tick 无动作|同上|red.txt、green.txt|f477bf2 → 7083da8|
|自拟测试总计|6 失败、1 错误变为 7 项全过|同上|red.txt、green.txt|f477bf2 → 7083da8|
|公开协议|每步动作与快照通过 30/30，功能项 50/50|python run_public_tests.py|public.txt|新版 6f1fd64cc060|
|定向任务、同名恢复|发现 A/B，T1 指定 B，重复回执无效。第二条轨迹验证同名恢复|python student_tests/trace.py|trace.jsonl|新版 6f1fd64cc060|
|故障演示|1 秒开始，3 秒改派，5 秒忽略旧回执，7 秒交付，费用 6|python frontend/console.py --demo|console.txt|新版 6f1fd64cc060|
|交互命令|取消 x，y 执行后解锁 z，最终两节点空闲|python frontend/console.py，输入 frontend/README.md 第二段交互命令|interactive.txt|新版 6f1fd64cc060|
|教师小规模|四个策略完成运行|python demo.py --group 1 --size 20 --seed 42 --trace|small.txt|新版 6f1fd64cc060|
|教师混合|新版 custom 按时交付 597/600|python demo.py --group 8 --size 600 --seed 42|mixed.txt|新版 6f1fd64cc060|
|八类本地仿真|默认规模、种子 42，custom 经原版 Channel，无协议中断|python student_tests/groups.py|groups.txt|新版 6f1fd64cc060|
|对照与复算|19 个点，76 次运行，45,600 条逐项收费和时间记录通过复核|python results/experiment.py，python results/check.py，python results/plot.py|audit.txt、results/ 下的数据与图片|新版 6f1fd64cc060|

## 解释和边界

- trace.jsonl 前六行依次为注册 B、注册 A、发现、定向派发、交付和重复回执。后六行为同名节点中断与恢复。相同任务、节点和时刻的回执在协议中没有单独的尝试编号，按仿真器的当前有效执行处理。
- 活动回执只在匹配当前绑定时接受。节点下线的任务等待恢复或改派；初次无匹配立即拒绝。custom 可能保留当前没有可按时完成节点的任务，直至新注册或到期。并行依赖只有成功才唤醒。
- 教师公开生成器与自建实验仅反映本地固定输入。未运行私有种子及教师 Docker 资源限制下的评分，不能据此给出隐藏得分。报告封面专业年级已填写，公开版签名和日期留空。

## 课件核对与新版复测

保留 red.txt 与 green.txt 的原版记录。新测试、对照和图表均在本地完成，新版代码及全部复核材料对应提交 3b74e71。以 compare.txt 中的完整源码摘要核验版本。

|检查|实际结果|命令及证据|
|---|---|---|
|单元回归|原七项和新增三项全过|python -m unittest discover -s student_tests -v，retest.txt|
|性能估测|开发集 25.915 到 26.428，独立验证集 25.904 到 26.433|python results/compare.py，compare.txt 和 results/comparison.csv|
|同源轨迹|正常和故障各交付一次，故障路径保留两次费用|python results/paths.py 和 python results/diagrams.py，results/paths.json 及三图|
|演练|故障改派后扩容，三个请求全部交付，费用 14|python frontend/console.py，逐行输入 frontend/答辩演练.md 中命令，rehearsal.txt|
|故障计费|60% 下线时 custom 重派成功 18 项，额外费用 58|python results/check.py，audit.txt、results/summary.csv 和 tasks.csv|

公开附件不附手写签名，签名页按课程要求另行提交。

## 交付版本

[课程 PR #12](https://github.com/jwentong/final_project/pull/12) 对应个人仓库 my-switch 分支。新版受测代码和实验记录见 [3b74e71](https://github.com/SofiaRuby845/final_project/commit/3b74e71cbe6d8c26857893264e17652dcc8ce38e)。后续仅补充报告链接和版本记录，未修改 student.py。公开分支使用 GitHub 隐私邮箱，文中引用该分支的提交编号。

[教师仓库公开评测回执](https://github.com/jwentong/final_project/pull/12#issuecomment-7901343038) 对应 3b74e71c，公开测试通过 30/30，基础功能 50.00/50。
