# AI 协作记录

本项目使用 **DeepSeek Harness 的 AI 编程助手（deepseek-flash）** 进行任务书/协议阅读、规格与计划草拟、代码初稿、自拟测试、实验脚本、图表和报告初稿生成。下面记录主要协作点、采纳/拒绝理由、实际验证结果与提交编号；更细的验收命令和证据路径见 `docs/ACCEPTANCE.md`。

|问题与提示词摘要|建议|采纳或拒绝理由|验证结果|提交编号|
|---|---|---|---|---|
|阅读 AgentSwitch PRD、PROTOCOL、SCORING 与公开用例，整理状态/事件边界|用单一 Switch 状态机维护 nodes、tasks、waiting、active、seen、completed；tick 检查所有 deadline ≤ time 的活动任务；节点下线时保留 seq 回到等待队列；重复注册保留 busy|采纳。一次事件只处理当前事件并返回动作列表；这些规则直接对应 PROTOCOL 和公开用例，避免漏处理同时到期任务或静默丢失占用|`python run_public_tests.py` 通过 30/30；自拟测试覆盖故障改路、取消顺序、重复注册、多任务同刻过期|faec002（规格）、11ede73（核心）|
|为所有策略统一加入“完成后必须早于 deadline”的过滤|AI 初稿曾建议在统一候选过滤中做期限可行性检查|拒绝统一过滤。公开用例第 25 项“超时”要求 static 在 delay 超过 deadline 时仍先 start，再由 tick 过期；加入过滤会破坏动作序列。最终只让 custom 做过滤，基准策略保持协议字面行为|公开用例第 25 项 PASS；30/30；`demo.py --group 8 --size 600 --seed 42` 可运行|11ede73、99178ab|
|实现 `Switch.step(event)` 与 `Switch.snapshot()` 的完整事件—动作协议|用内置 dict/set 维护注册表、等待队列、活动映射和游标；只用 Python 标准库与 `baselines.choose`；不读取评测文件|采纳。满足 1 CPU/192 MiB、4 秒/事件、64 KiB 响应的约束；核心不保存完整事件历史|公开测试 30/30；自拟测试 5/5；项目在 `student_tests/evidence` 保留实现前失败、实现后通过的日志|11ede73、e4adfb9、b52b35d|
|在隐藏性能公式中同时考虑完成率、时延、成本与公平性|用与教师 simulator 同口径的累计利用率 u_hist 加入 custom 评分；多组权重在公开生成器 8 类 × 10 种子上比较，最终固定为 delay 1.0、cost 1.0、当前负载 2.0、dispatches/capacity 0.5、u_hist 256.0|采纳。它提高了平均 P 和 Jain 公平性，但会增加部分单位成功成本；该代价在报告中作为反例保留。基线候选和公开协议语义不变|80/80 组 custom 的 P 不低于最优基准；平均 P 0.7835，基准 0.7300–0.7333；`results/validate_seeds.py`、`results/ablate_custom.py` 与对应 CSV 可复现|99178ab、b4e7baa|
|处理自定义策略的代价与反例|去掉公平项（u_hist=0）可把平均成本从 5.32 降到 4.75、平均时延从 0.356 降到 0.346，但 Jain 从 0.969 降到 0.766、平均 P 从 0.7835 降到 0.7725|采纳为明确的反例/边界：若业务只按成本计费而不评价公平性，无公平项的变体更合适；当前评分公式下保留公平项更优|`results/data/custom_ablation_summary.csv`；报告 4.3 节表 4|b4e7baa|
|是否按 deadline 或前驱对等待队列重排|AI 曾建议用 EDF/更早截止优先来提升完成率|拒绝。协议和公开用例要求等待队列按首次入队顺序、跳过前驱未完成；该做法会改变快照顺序并超出“只选节点”的 custom 范围|公开队列/快照/并行汇合用例 PASS；未改 task 的调度次序|11ede73、99178ab|
|frontend 如何证明状态来自真实交换机|同一 `student.Switch` 实例接收所有 UI/自动事件；事件堆按 tick -1、done 0、其他输入 1；每次 step 后取 `snapshot()` 与动作日志；前端只渲染后端 state|采纳。满足“用同一个 Switch 的快照和真实事件日志更新界面”的要求|`python frontend/server.py` 启动；API 场景测试投递、离线改路、取消、容量调整、时钟推进；截图保存于 `report/figures/console.png`|b668703|
|AI 初版操作台事件缺少 mode，界面显示 custom 实际按默认 static 运行|在事件队列构造和发送入口传播当前策略；已排队的 done/tick 发送时使用当时模式；切换策略立即可用|采纳为修正。API 回归测试发现短期限任务被错误启动，修复后按 custom 的严格 deadline 过滤执行；未修改任何评测文件|重跑 API 场景：期限 1 的任务不再被启动并在 tick 过期；故障改路/容量/取消均通过；报告图 4 来自修复后的界面|b668703|
|四组对照实验如何避免只展示有利的单一种子|用 seed=42 做四组固定实验，另在公开生成器 H1–H8 的 seed=1–10 上复跑；所有策略共享相同事件集；保存原始 CSV、参数、图表和脚本|采纳。单种子实验用于展示趋势，80 组补充验证降低偶然性；不声称使用隐藏私有种子|`python results/run_experiments.py`、`results/validate_seeds.py` 可复现；四张图与表 6 由真实数据生成；80/80 组 custom 不低于最优基准|b4e7baa|
|把报告做成学校模板要求的中文 Word 文档|保留学校答题纸和学术诚信承诺书，正文从第二页开始；加入架构图、成功/故障时序图、操作台截图、四张实验图、10 种子表和案例讨论；签名行留空|采纳。不添加手写签名或签名扫描件；使用模板页脚 PAGE/NUMPAGES 字段；生成报告 17 页并检查关键页|`python report/build_report.py`；使用 LibreOffice Kit 渲染全部页面检查版式；可见 `docs/evidence/public_tests.txt` 与报告正文|report/REPORT.docx、最终提交|
|自拟测试是否真的先失败后通过|在实现前运行 5 个测试，保存全部失败；实现后重跑并保存全部通过|采纳。保留原始日志作为证据，而不是只写“全部通过”|`student_tests/evidence/pre_implementation_20261221.txt` 记录 5 个 FAIL；`post_implementation.txt` 记录 5 个 OK；`docs/evidence/public_tests.txt` 记录 30/30|e4adfb9、b52b35d|
|报告中的自定义策略是否只写结论不写限制|把“公平项成本更高”“H4 容量不足”“隐藏种子未知”“操作台是本地演示”列入 4.3 节和 6 节局限，并给出消融数据|采纳。任务书要求给出一个反例；报告不把 public 种子的结果当成隐藏分数|报告 4.3 节表 4、6 节局限；AI_LOG 对应行与 `results/ablate_custom.py` 一致|b4e7baa、report/REPORT.docx|

## 说明

- 以上“提交编号”是本地 Git 提交的前缀；最终的开放 PR 头部提交以用户 push 后的 PR 页面为准。
- AI 生成的代码、测试、数据和报告均保存在仓库中，可运行、可追溯；本人提交前应按课程要求通读代码与报告、运行 `docs/ACCEPTANCE.md` 中的复现命令，并能够解释每个模块。
- 本项目没有读取或使用任何隐藏评测文件；`results/` 的种子均为公开生成器种子。
