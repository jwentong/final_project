# 开发计划

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|---|
|T00|环境准备：Fork仓库，创建my-switch分支，运行baseline基准demo|已安装Python3.12、Git|本地环境|`python demo.py --baseline --trace`|□未开始 □进行中 ☑已完成|
|T01|编写SPEC.md系统规格文档，定义事件、内部状态、接口、验收条件|T00完成|docs/SPEC.md|查看文档；git查看文件存在|□未开始 □进行中 ☑已完成|
|T02|编写PLAN.md开发计划任务拆分文档|T01完成|docs/PLAN.md|查看文档；git查看文件存在|□未开始 □进行中 ☑已完成|
|T03|提交SPEC、PLAN到远端my‑switch分支|T01、T02完成|docs/*|`git add docs/SPEC.md docs/PLAN.md`<br>`git commit -m "说明交换协议与验收条件"`<br>`git push -u origin my-switch`|□未开始 □进行中 ☑已完成|
|T1‑01|搭建Switch类骨架：__init__初始化全部内部状态 online_nodes / waiting_tasks / active_sessions / task_meta|T03完成|student.py|无，代码编译无报错|□未开始 □进行中 ☑已完成|
|T1‑02|实现snapshot()接口，严格保证online升序、waiting入队顺序输出|T1‑01完成|student.py|单步调试snapshot返回字典结构|□未开始 □进行中 ☑已完成|
|T1‑03|处理register注册事件；支持重复注册更新参数，保护已占用并发|T1‑02完成|student.py|`python run_public_tests.py` 观察注册相关用例|□未开始 □进行中 ☑已完成|
|T1‑04|处理request任务请求事件：定向派发、能力匹配、reject拒绝、空闲节点start派发、满载入等待队列|T1‑03完成|student.py|`python run_public_tests.py`|□未开始 □进行中 ☑已完成|
|T1‑05|处理result回执事件；保证任务只交付一次；释放并发；触发等待队列调度|T1‑04完成|student.py|`python demo.py --trace`；公开测试#30旧回执场景|□未开始 □进行中 ☑已完成|
|T1‑06|第一阶段整体自测，跑公开测试，确认基础任务交换跑通|T1‑05完成|student.py|`python run_public_tests.py` 记录通过case数目|□未开始 □进行中 ☑已完成|
|T2‑01|处理offline节点下线事件；正在运行任务放回等待队列改派|T1‑06完成|student.py|公开测试故障改派场景|□未开始 □进行中 ☑已完成|
|T2‑02|处理cancel取消事件；释放占用，删除等待任务，唤醒等待队列调度|T2‑01完成|student.py|公开测试#26取消场景|□未开始 □进行中 ☑已完成|
|T2‑03|处理expire到期事件；严格遵守事件处理优先级顺序expire>result>others|T2‑02完成|student.py|`python run_public_tests.py`|□未开始 □进行中 ☑已完成|
|T2‑04|实现分支‑汇合任务逻辑：前驱未就绪任务跳过派发；全部分支完成才可执行汇合任务|T2‑03完成|student.py|构造汇合任务测试用例|□未开始 □进行中 ☑已完成|
|T2‑05|frontend终端操作台开发：展示快照、队列、节点负载；支持手动发起任务、上下线节点|T2‑04完成|frontend/*|写明启动命令，运行操作台验证交互|□未开始 □进行中 ☑已完成|
|T2‑06|编写student_tests至少3个自测用例；其中2个保留先失败后修复的运行输出记录|T2‑05完成|student_tests/*|运行自己写的测试脚本|□未开始 □进行中 ☑已完成|
|T3‑01|实现调度策略框架：static、random(seed42)、round_robin、least_load|T2‑06完成|student.py|`python demo.py --trace`切换策略观察选路结果|□未开始 □进行中 ☑已完成|
|T3‑02|实现custom自定义调度策略，编写伪代码、复杂度分析、反例|T3‑01完成|student.py + report文档|小规模demo运行custom策略|□未开始 □进行中 ☑已完成|
|T3‑03|编写results下仿真脚本，批量跑不同策略仿真，导出原始csv数据；固定随机种子保证可复现|T3‑02完成|results/sim_run.py|`python demo.py --group 8 --size 600 --seed 42`|□未开始 □进行中 ☑已完成|
|T3‑04|绘制四张要求实验图表；标注坐标轴、图例、单位；附带数据趋势解释|T3‑03完成|results/*.png|查看图片文件|□未开始 □进行中 ☑已完成|
|T3‑05|编写docs/AI_LOG.md记录AI使用过程；docs/ACCEPTANCE.md整理全部验收证据与命令|T3‑04完成|docs/AI_LOG.md docs/ACCEPTANCE.md|查看文档|□未开始 □进行中 ☑已完成|
|T3‑06|修复"取消排队任务未回cancelled""节点恢复不唤醒等待队列"两处缺陷，并补两条先失败后通过的自拟用例|T2‑06完成|student.py student_tests/*|`python student_tests/run_all.py` 5/5；`python run_public_tests.py` 30/30|□未开始 □进行中 ☑已完成|
|T4‑01|撰写report/REPORT.docx完整项目报告（学校模板Word），填入PR链接与commit版本号|T3‑05完成|report/REPORT.docx|打开Word核对章节完整|□未开始 ☑进行中 □已完成|
|T4‑02|全部文件git add/commit/push；本地再次运行公开测试确认分数；提交GitHub PR|T4‑01完成|全部工程文件|`python run_public_tests.py`<br>提交PR标题：现代交换期末‑姓名‑学号|□未开始 ☑进行中 □已完成|
|T4‑03|打印A4双面纸质版报告课堂上交，PR保持开放等待教师评测|T4‑02完成|纸质报告|纸质打印|☑未开始 □进行中 □已完成|