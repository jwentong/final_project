# 验收记录

环境：Windows，Python 3.12.10。仓库使用原有教师仿真器与 `baselines.py`。本记录中的测试均在当前工作区运行；尚未提交 Git commit。

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|初始接口|未实现时公开用例失败|初始运行 0/30；首个 `register` 返回 `None`|`python run_public_tests.py`|未提交|
|排队/汇合修正前|30 项公开场景全通过|28/30；用例 24 汇合回执、用例 25 超时任务启动与预期不符|`python run_public_tests.py`|未提交|
|公开协议回归|30/30|30/30，50.00/50|`python run_public_tests.py`|未提交|
|自拟回归|所有自拟场景通过|5/5 通过|`python -m unittest discover -s student_tests -v`|未提交|
|默认仿真 H1–H8|每类 4 种策略均无协议异常|完整实验按 simulator 默认规模运行 80 组策略测量，均完成；另有 `demo.py` 每组 100 请求冒烟|`python results/run_experiments.py --seed 42`；`python demo.py --group N --seed 42`，N=1…8|未提交|
|可复现实验|同一事件序列比较四种策略，输出 CSV 和 4 图|80 条测量写入 CSV；4 个 SVG 均通过 XML 解析|`python results/run_experiments.py --seed 42`|未提交|
|交互操作台|真实驱动 Switch 并展示状态|脚本化注册、前驱任务、推进到完成并显示活动快照，退出码 0|见 `frontend/README.md`|未提交|
|Word 报告|保留模板，包含三张架构/时序图、四张实验图与相应说明|DOCX ZIP/XML 校验通过；7 个 SVG 均嵌入且关系完整，原封面保留，重复生成不重复追加|`python report/build_report.py`|未提交|
|语法与补丁格式|无 Python 语法错误、无空白错误|`student.py` Pylance 语法检查通过，`git diff --check` 通过|Pylance / `git diff --check`|未提交|

## 先失败后通过

1. 初始空实现的注册测试实际返回 `None`，预期动作列表 `[]`。加入状态维护和空动作列表后，公开测试从 0/30 前进。
2. 首轮实现中用例 24 汇合任务的完成回执被过度限制，用例 25 的短 deadline 任务未按协议先启动；该轮为 28/30。依据公开事件逐项修正后，两项均通过，最终公开测试为 30/30。
3. 首次完整实验在热点组发现：deadline 已到的等待任务可能因另一个任务释放资源而被启动，教师仿真器拒绝该非法调度。调度器加入到期检查后，公开测试保持 30/30，完整实验重新运行成功并生成 80 条记录。

初始和中间结果来自真实命令输出，不代表隐藏评测分数。公开版本不含个人身份或签名信息。
