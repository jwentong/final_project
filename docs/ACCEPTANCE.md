# 验收记录

测试环境：Windows 11，Python 3.12.14（DSh bundled interpreter），Git 2.56.0.windows.4；核心`student.py`仅标准库及教师`baselines.py`。受测最终核心提交`d746059`，文件SHA-256 `eb12ad712c58193c9975085b5785029a1538f17dca961f6747d1b57f07280290`。证据日志均由实际命令重定向生成，`.exit.txt`为进程退出码。

|场景|预期|实际|命令及证据路径|提交编号|
|---|---|---|---|---|
|未实现基线公开用例|暴露未实现，不计为最终成绩|`0/30`，基础功能`0.00/50`；每步实际`None`|`python run_public_tests.py`；`evidence/logs/public_before_implementation.log`|`1fda1cc`（测试/证据），代码为`e2629d1`基线|
|未实现基线自拟7项|先真实失败，保留记录|`Ran 7 tests`，`FAILED (failures=7)`，退出码1|`python -m unittest discover -s student_tests -v`；`evidence/logs/selftests_before_implementation.log`、`.exit.txt`|`1fda1cc`|
|最终公开协议用例|30项全部PASS|`30/30`，基础功能`50.00/50`，退出码0|同公开命令；`evidence/logs/public_after_implementation.log`、`.exit.txt`|`d746059`|
|最终自拟边界用例|7项全部通过|`Ran 7 tests`，`OK`，退出码0|`python -m unittest discover -s student_tests -v`；`evidence/logs/selftests_after_implementation.log`、`.exit.txt`|`d746059`|
|独立基准演示|无需学生核心即可运行|random/round_robin/least_load按时完成率均87.5%，单位成功成本4.86/4.29/5.43|`python demo.py --baseline`；`evidence/logs/demo_baseline.log`|教师`demo.py`，与核心无关|
|真实子进程H8混合|四策略合法运行且与课件三基准一致|random/round_robin/least_load成本5.9322638/5.9448529/5.4866310；custom成本4.7288、完成率98.33%|`python demo.py --group 8 --size 600 --seed 42`；`results/data/strategy_cost_raw.csv`；`evidence/logs/demo_H8_seed42.log`|`d746059`核心，`4248dd8`数据|
|到达率扫描|固定业务仅改到达时刻，四策略同输入；看到高负载完成率下降|11个倍率×4策略，44行；实测到达率0.2771～13.3请求/秒；倍率48时按时完成率random84.50%、round_robin84.00%、least_load84.25%、custom86.00%|`python results/experiment.py`；`results/data/arrival_rate_raw.csv`；`evidence/logs/experiment_run.log`、`.exit.txt`=0|`d746059`、`4248dd8`|
|节点数扫描|固定600请求只增删同构节点，同时得成功平均耗时与成功率|9个节点数×4策略，36行；2节点时基准成功率33.00%、custom38.17%；节点数≥6全部按时完成；12节点起成功平均耗时5.000秒|同上；`results/data/node_count_raw.csv`|`d746059`、`4248dd8`|
|故障比例扫描|固定20节点与请求、固定故障时刻，只改离线个数|9个比例×4策略，36行；0%～20%均100%；30%时基准90.20%、custom91.40%；80%时基准约41.8%～42.4%、custom42.60%|同上；`results/data/fault_fraction_raw.csv`|`d746059`、`4248dd8`|
|策略单位成功成本|按总派发费用/按时成功数，原样H8 seed42|random5.932264、round_robin5.944853、least_load5.486631、custom4.728814；成功数561/544/561/590（共600）|同上；`results/data/strategy_cost_raw.csv`|`d746059`、`4248dd8`|
|补充公开基础八类|原样教师场景只作稳健性核对|H1～H8默认规模共32次，全部由仿真器返回合法指标；原始值另存，不作为四图替代或隐藏分预测|`results/data/official_groups_raw.csv`、`evidence/logs/experiment_run.log`（总计152次独立仿真，退出码0）|`d746059`、`4248dd8`|
|custom反例|诚实定位一个表现较差场景|三节点单根两分支：custom与random按时完成率33.33%、P=0.283333；least_load与round_robin完成率100%、P=0.756737|`python results/counterexample.py`；`results/data/counterexample_raw.csv`、`counterexample_traces.json`；`evidence/logs/counterexample_run.log`、`.exit.txt`=0|`d746059`、`4248dd8`|
|交互操作台|真实Switch完成发起、排队、下线、改派、取消、恢复、延迟回执|最终HTTP测试退出码0；4请求终态3成功1取消、累计费用22；包含旧回执动作`[]`与真实`tick`。`node --check`退出0、DOM引用无缺失|`python frontend/server.py`；`evidence/logs/frontend_api_test.log`、`.exit.txt`、`frontend_api_transcript.json`；启动说明`frontend/README.md`|`4248dd8`及随后文档提交|
|报告与数据一致性|DOCX正文数值来自上述最终实测、四图嵌入最终PNG、封面保留学校原版|最终文档检查见`evidence/report_checks.json`与预览PDF；交付前仍待本人确认封面身份与内容|`work_agentswitch/build_report.py`生成，渲染/数值核对记录写入`evidence/`|报告稿，待本人确认|
|全文文字黑色（最终验收新增要求）|论文内所有文字为黑色，包括标题、正文、表头、表注、页眉页脚、公式、代码块与插图文字|初稿不满足，已修订。最终合入学生新稿后DOCX可见text run合计348个（文档343、页眉1、封面页脚1、正文页脚3），全部显式`000000`，非纯黑0个；7张PNG逐张查看，文字均为黑色，数据线/柱/底纹保留颜色。|实际审计`word/document.xml`、`header1.xml`、`footer1.xml`、`footer2.xml`并重渲染；`evidence/report_checks.json`的`text_color`；最终预览PDF17页。|`99f3191`、`198bc76`|
|算法复杂度与日志事实复核|复杂度和证据计数准确|已修正：补充无可行空位时排序预计完成时刻的`logKmax`因子，明确前驱数`Dmax`；AI_LOG教师快照文件数由误写46更正为实测26。|报告3.3节与`docs/SPEC.md`同式；`evidence/report_checks.json`的`complexity_text_updated=true`；原始快照实际26文件。|`99f3191`|
|学生新稿的AI协作口径、删参考资料与版式统一|AI协作以学生第一人称叙述为准，可补充；参考资料的删留尊重作者决定，最终正文格式统一|已合入学生新稿4段原文，仅补充有实证的接口联调缺陷与定稿纠错两句；未恢复其删除的参考资料；未保留旧的AI表6。学生原稿只读留档，最终Word由生成器统一正文样式并重渲染。|`evidence/report_checks.json::collaboration`核对4段原文及补充；最终报告17页、7图5表、封面1页；预览第16页为AI协作、第17页结论与提交信息，逐页查看版式与纯黑文字。|`198bc76`|
|表格底纹与装饰性蓝灰线最终清理|报告表格白底黑字，不保留渐变色块或装饰蓝线|用户反馈后已去除全部表格单元格底纹/交替行底色，算法框也改白底；一级标题底线、页眉线及模板Header样式继承边框全部移除；表内分隔与局部边框改中性灰，顶底线黑。|`evidence/report_checks.json::monochrome_layout`：底纹0、装饰段落边框[]、Header继承边框false，边框颜色仅`000000`/`B7B7B7`/`auto`，无蓝色；预览PDF重生成17页，逐页查看标题、表1–5和算法框均白底无蓝线，文字仍纯黑。|`2948885`|
|上游相对计分规则更新与原始数据重产|2026-12-25后提交须按最新规则说明，不能沿用旧参考分|发现教师main已到ac5dcc5a；读取新SCORING，P不变，隐藏单组为1.5+1.5P+0.75Q，Q依赖同组三基准均值B。更新实验脚本只保存可独立核验的P、去除旧group_score并重跑152次；报告4.1写新规则、表5仅实测六列，不估算隐藏分。|`results/data/*.csv`无旧group_score；`evidence/report_checks.json::scoring_rules_current`为true；预览第9页及表5、17页信息核对；核心哈希未变。|报告回写提交`862abd70`|
|GitHub真实Fork、推送、开放PR与机器人回评|按用户授权在mxju账号完成真实提交|Fork mxju/final_project，基于教师main ac5dcc5a创建my-switch提交862abd70；PR #32标题“现代交换期末-李苏轩-2024280078”，目标jwentong/final_project:main，OPEN非草稿。机器人评论SHA 862abd70，公开30/30、基础功能50.00/50。|`work_agentswitch/github_initial_result.json`；`work_agentswitch/pr_create.log`；GitHub Actions运行52079645545；PR评论；最终报告提交信息。|`862abd70`、PR #32|

## 两次真实先失败后通过

1. **公开协议测试**：未实现基线实际`0/30`，逐项首步返回`None`；在`d746059`最终核心上`30/30`。前后日志均为真实执行，未修改教师用例。
2. **自拟边界测试**：先写7项再运行，基线`FAILED (failures=7)`退出码1；实现后经修正两处测试自身错误，最终`OK`退出码0。核心没有针对公开用例编号或自测数据写特判。

## 剩余问题与未完成事项

- **GitHub公开提交已完成**：学生在Edge以mxju登录并完成GitHub CLI设备授权；AI创建真实Fork `mxju/final_project`，通过Git Data API将最终文件作为提交`862abd70af08fef01dc0e909e12909d4dec4549c`推送到`my-switch`，以教师最新main `ac5dcc5a`为父。已创建开放PR #32：https://github.com/jwentong/final_project/pull/32 ，机器人2026-12-27评论公开评测`862abd70`通过`30/30`、基础功能`50.00/50`（运行52079645545）。报告已回写真实链接、远端版本、新规则版本及评测结果。本机Git schannel仍不可用，但未阻碍API完成真实提交。
- **封面信息以学生新稿为据**：学生2026-12-27提交的自撰新稿保留“李苏轩、2024280078、通信工程2024级”，最终稿沿用；提交前本人最后一次核对即可。签名和日期仍留空手写。
- **本人复核待办**：AI协作第5节和`docs/AI_LOG.md`已以学生本人提供的对话整理为准；学生仍需能解释注册/发现、会话关联、FIFO/依赖、取消/超时/改派、custom评分与反例，并对最终稿负责。
- **隐藏评测不可见**：未读取、未推测任何隐藏种子或私有用例。自设异构/突发压力实验只是开发验证，不承诺隐藏30分或额外展示分。
- **可选截图受环境限制**：尝试一次无界面Edge截图时遇到`拒绝访问(0x5)`，按要求未反复尝试。前端静态资源、真实HTTP生命周期、JS语法与DOM引用已验证；浏览器最终视觉效果请本人首次打开确认。原始教师文件未覆盖；报告与提交均在工作区另存。
- **最终验收当日状态（2026-12-27）**：复跑公开`30/30`、自拟`7/7 OK`，核心哈希未变；随后上游发现ac5dcc5a相对计分更新，已把报告与原始数据列改为最新口径并重新生成17页纯黑无底纹报告。最终真实远端提交862abd70已获机器人公开30/30。剩余仅纸质打印、手写签名/日期、按通知交签名页、本人答辩准备及教师隐藏正式评分。
