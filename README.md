# 现代交换原理期末项目 AgentSwitch

> **完成版入口（陈梓潮 / 2024280220）**
>
> - 最终 Word 报告：`report/REPORT.docx`；排版检查预览：`report/REPORT_预览.pdf`。
> - 核心实现：`student.py`；操作台：`frontend/README.md`；对照实验：`results/README.md`。
> - 协议、计划、AI 协作与验收记录：`docs/SPEC.md`、`docs/PLAN.md`、`docs/AI_LOG.md`、`docs/ACCEPTANCE.md`。
> - 本地验证：公开测试 **30/30（50.00/50）**，自拟边界测试 **8/8**；受测代码提交 `600173f`。
> - 推送、公开 PR、纸质打印与手写签名由本人完成，步骤见 `提交说明.md`。

设计一台面向 AI Agents 的交换机。在有限并发容量下，按身份或能力寻找服务节点，转发任务、处理故障，并用数据解释自己的调度策略。个人完成，建议周期三周。采用本地模拟 Agent，标准库即可完成核心项目。

## 课程文件

- [下载学生任务书（Word）](AgentSwitch-PRD.docx?raw=true)
- [下载深圳大学答题纸与报告模板（Word）](report/REPORT.docx?raw=true)

在本地直接编辑 `report/REPORT.docx`，无需另写 Markdown 报告。公开版本不附手写签名或签名扫描件。签名页请留存，按课程通知另行提交。

## 开始实验

### 先看一次完整交换

安装 Python 3.12 和 Git。进入有 student.py 的项目根目录，依次执行以下命令。

~~~bash
python --version
git --version
python demo.py --baseline
python run_public_tests.py
~~~

基准演示独立运行两个数学节点、八个请求，打印 random、round_robin、least_load 的完成率和单位成功成本。加上 --trace 可以查看每次派发、拒绝和回执。该演示满载即拒绝，项目还需自行实现排队和故障恢复。初始测试为 0/30，完成度 0/50。每个用例逐步检查，失败时从提示的第一个事件开始排查。

直接运行 python demo.py 也会启动基准演示。完成 student.py 后，使用下方带 --group 的命令测试自己的实现。

### 开发与提交

1. Fork 本仓库，在自己的 GitHub 账号下复制仓库地址。将下面的 YOUR_NAME 换成账号名。
2. 在 Python 3.12 环境运行初始测试。初始 student.py 用 None 标记未实现的接口，预期 0/30。
3. 阅读 [任务说明](PRD.md) 和 [协议](PROTOCOL.md)。在 docs 下填写 SPEC.md 和 PLAN.md，先提交设计。
4. 实现 student.py。评分只提取此文件，教师提供 baselines.py。可视化界面、报告、学生测试另行提交到同一 PR。
5. 运行公开用例，使用仿真器比较四种策略。完成界面、报告和验收记录。

~~~bash
git clone https://github.com/YOUR_NAME/final_project.git
cd final_project
git switch -c my-switch
python run_public_tests.py
git add docs
git commit -m "明确交换协议和验收场景"
git push -u origin my-switch
~~~

实现后执行以下命令。--trace 打印事件和动作。--size 是单次实验请求数。

~~~bash
python run_public_tests.py
python demo.py --group 1 --size 20 --seed 42 --trace
python demo.py --group 8 --size 600 --seed 42
git add student.py docs frontend student_tests report results
git commit -m "完成交换机、验证和性能分析"
git push
~~~

在 GitHub 选择 Compare & pull request，目标为 jwentong/final_project 的 main。PR 标题严格使用 **现代交换期末-本人姓名-完整学号**，例如 `现代交换期末-示例同学-0000000000`。公开 PR 的标题和内容对外可见。每人保留一个开放 PR，后续推送到同一分支，如有机器人评论，请核对提交编号。若未收到回评，请保留本地测试输出与提交编号。最终版本以教师截止时锁定的开放 PR 为准。具体截止时间及展示安排以课程通知为准。

## 常见问题

- Windows 找不到 python 时，试用 py -3.12 替代命令中的 python。macOS 或 Linux 可使用 python3。
- 找不到脚本时，请在解压后的 final_project-main 或克隆后的 final_project 目录运行。ZIP 可用于体验，提交 PR 请通过 Fork 和 Clone 操作。
- 带 --group 的演示需要先实现 student.py。若提示“动作必须是列表”，检查 step()，没有动作时返回 []。标准输出只传协议消息，调试请打印到 sys.stderr。
- 先检查 PR 的目标是否为 jwentong/final_project 的 main，再核对机器人评论中的版本号与 git log -1 --oneline。绿色工作流表示评测程序运行成功，分数见评论中的通过数。

## 成绩

隐藏评测已增加分层负载和故障场景，所有提交统一复评。公开测试和分值不变，截止前可继续更新原 PR。请阅读[场景调整说明](SCORING.md)。

|项目|分值|依据|
|---|---:|---|
|完成度|50|公开测试通过数 × 50 / 30|
|隐藏评测|30|8 类场景各 10 组，正确性 12 分、性能 18 分|
|报告|20|原理比较 4、架构协议 4、算法 4、对照实验 5、AI 协作 3|
|自愿 Presentation|额外 10|设计 2、演示 3、算法分析 2、现场问答与操作 3|

基础总分 100，展示另加，最高 110。未展示记 0 分加分。公开测试衡量接口行为，界面和实验分析通过报告及演示核验。[完整评分公式](SCORING.md)
