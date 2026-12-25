# PR 提交说明（复制到 GitHub PR 正文）

**PR 标题**：现代交换期末-张志伟-2024280016

**PR 链接**：https://github.com/jwentong/final_project/pull/18

**目标仓库与分支**：`jwentong/final_project` 的 `main`；来源分支：个人 Fork 的 `my-switch`

**受测代码版本**：`student.py @ 3fe8168`

## 实现概述

- `student.py`：完整实现 `Switch.step(event)` 与 `Switch.snapshot()`，支持 register / offline / discover / request / done / cancel / tick 七类事件与 found / start / result / expire / reject / cancelled 六类动作。
- 边界行为：重复请求去重、无匹配立即拒绝、满载排队、FIFO 等待队列、依赖并行与汇合、取消释放后派发、`tick` 批量到期、下线按原到达序回队改派、旧回执核对当前执行者、唯一交付、重复注册保留占用。
- `custom` 策略“均衡最早截止期”：可行性过滤（`now + delay < deadline`）+ 任务优先级 `deadline + 3 × arrival` + 累计利用率预测评分（含成本与时延小权重）。
- `frontend/`：Python 标准库本地网页操作台，服务端持有真实 `Switch` 实例，支持请求、节点上下线、discover、拓扑/队列/活动会话/结果/事件日志展示。启动：`python frontend/app.py`。
- `student_tests/`：7 项自拟测试 + 两次“先失败后通过”真实回归日志（`evidence/`）。
- `results/`：四组对照实验（到达率、节点数、故障比例、单位成本）与八类场景 P 对比的脚本、参数、原始 CSV 与 5 张图。
- `docs/`：`SPEC.md`、`PLAN.md`、`AI_LOG.md`、`ACCEPTANCE.md`。
- `report/REPORT.docx`：学校模板 Word 报告（22 页，封面 + 诚信承诺书 + 目录 + 正文 + 附录，9 图 9 表）。

## 本地验证结果

| 检查 | 命令 | 结果 |
|---|---|---|
| 公开测试 | `python run_public_tests.py` | 通过 30/30，基础功能 50.00/50 |
| 自拟测试 | `python -m unittest discover -s student_tests -p "test_*.py" -v` | Ran 7 tests ... OK |
| 回归证据 A | `student_tests/evidence/fail_tick_without_id.txt` / `pass_tick_without_id.txt` | 先失败（exit 1）后通过（exit 0） |
| 回归证据 B | `student_tests/evidence/fail_stale_receipt.txt` / `pass_stale_receipt.txt` | 先失败（exit 1）后通过（exit 0） |
| 对照实验 | `python results/run_experiments.py` | 生成 `results/data/*.csv`、`parameters.json`、`fig1`–`fig5` |
| 隐藏风格评估 | `python results/evaluate_hidden_like.py` | 8 类场景 × 10 种子平均 P=0.7975，估算隐藏得分 26.35/30 |
| H8 seed=42 校准 | `python demo.py --group 8 --size 600 --seed 42` | random 5.932 / round_robin 5.945 / least_load 5.487（与课件参考值一致）；custom 4.939，完成率 99.0% |
| 前端冒烟 | `python frontend/app.py` 后访问 `http://127.0.0.1:8000` | 拓扑、请求、上下线、队列、结果、日志、指标均正常 |

## 关键数据

- 8 类场景综合得分 P（5 种子均值）：H1 0.903、H2 0.916、H3 0.898、H4 0.323、H5 0.747、H6 0.914、H7 0.861、H8 0.858，custom 在全部八类场景中最高。
- 10 种子隐藏风格评估：H1 0.8940、H2 0.9083、H3 0.8839、H4 0.3783、H5 0.7403、H6 0.9009、H7 0.8446、H8 0.8295，平均 0.7975。

## 提交前核对

- [x] `student.py` 仅依赖 Python 标准库与 `baselines.py`，标准输出无调试信息
- [x] 公开测试 30/30
- [x] 自拟测试 ≥3 项（实际 7 项），保留两次失败→通过证据
- [x] `docs/SPEC.md`、`docs/PLAN.md`、`docs/AI_LOG.md`、`docs/ACCEPTANCE.md` 齐全
- [x] `frontend/` 写明启动方法并由真实 Switch 驱动
- [x] `results/` 含脚本、参数、原始数据、≥4 张对照图
- [x] `report/REPORT.docx` 使用学校模板，含原理比较、架构/时序图、算法伪代码/复杂度/较差场景、四图分析、AI 协作
- [x] 封面已填写：张志伟 / 2024280016 / 24通信
- [x] 附录 B 的 PR 链接已回填（PR #18）
- [x] 已推送到个人 Fork 的 `my-switch` 分支，并向 `jwentong/final_project:main` 发起开放 PR #18
