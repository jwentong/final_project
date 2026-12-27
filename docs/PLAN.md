# 开发计划

先冻结协议与验收条件，再实现、测试、比较和写作。下表“完成情况”以本地仓库 `my-switch` 分支为准。

| 任务 | 前置条件 | 实现/产出文件 | 验收命令或证据 | 完成情况 |
|---|---|---|---|---|
| 读完任务书、协议与公开用例，建立规格 | 课程仓库原始基线 | `docs/SPEC.md`、`docs/PLAN.md` | 基线提交 `31e38d7`；初始公开测试 0/30 留档 | 完成 |
| 建立注册表、能力索引与快照排序 | 规格 | `student.py` | `python run_public_tests.py`；A1/A3 | 完成 |
| 实现兼容并发的唯一派发、完成关联与释放 | 注册与派发 | `student.py` | 公开第 9–21、29–30 项 | 完成 |
| 实现等待队列、依赖、取消、超时 | 活动会话与资源记账 | `student.py` | 公开第 18–26 项；自拟 5–7 | 完成 |
| 实现故障改派、重注册与旧回执隔离 | 活动会话与等待队列 | `student.py` | 公开第 27、30 项；自拟 3、4、8 | 完成 |
| 实现 static、random、round_robin、least_load、custom | 调度器基本正确 | `student.py` | 公开第 14–17 项；`demo.py --group 8` | 完成 |
| 设计并选择 custom 权重 | 基准与可重复实验脚本 | `student.py` 类属性；`results/raw` | 125 组权重训练；种子 100–119 留出；压力变体 | 完成 |
| 自拟边界测试，保留失败→修正→通过证据 | 可单独驱动 `Switch` | `student_tests/test_switch.py`、`docs/evidence` | `python -m unittest discover -s student_tests -v`；最终 8/8 | 完成 |
| 实现操作台并核对同一 Switch | 后端事件循环与前端页面 | `frontend/server.py`、`index.html`、`style.css`、`app.js`、`README.md` | HTTP 接口九任务演示、节点下线恢复；`操作台_API验收.txt` | 完成；浏览器绘制受环境影响，接口与动作已核对 |
| 实现受控实验和官方 H1–H8 本地对照 | 最终策略 | `results/experiments.py`、`results/raw/*.json` | `python results/experiments.py`，640 次运行 | 完成 |
| 生成四张图、汇总表并解释反例 | 原始数据 | `results/plot_results.py`、`results/derived`、`results/figures` | `python results/plot_results.py`；逐图检查 | 完成 |
| 写验收与 AI 协作记录 | 测试、实验、提交记录 | `docs/ACCEPTANCE.md`、`docs/AI_LOG.md` | 每行有证据路径或提交号 | 完成 |
| 填学校模板、排版、打印检查 | 身份信息、真实图表 | `report/REPORT.docx`、PDF 检查件 | 渲染逐页检查；学校模板签字页保留 | 完成，签名与纸质提交由本人完成 |
| 导出提交包并推送开放 PR | 本地提交与 GitHub 登录 | 本地 `my-switch` 分支、`提交说明.md` | 需要本人 `git push -u origin my-switch` 并在网页建 PR | 本地完成；线上推送未执行 |

## 关键里程碑的先后关系

1. 先让一次派发、一次交付、一次释放跑通（A1、A3、A4）。
2. 再让容量、队列、依赖、故障共享同一套资源记账，避免为各场景各写分支。
3. 之后加入选路策略；custom 的参数选择和报告中的“反例”都建立在同一套协议行为上。
4. 最后用独立观测器对成功时延和费用做守恒核对，再写报告，避免用事后挑出的个例代替原始数据。
