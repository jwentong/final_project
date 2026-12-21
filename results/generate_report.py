from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
REPORT_PATH = ROOT / "report" / "REPORT.docx"
RESULTS = ROOT / "results"

PR_URL = "（待创建 PR 后更新：目标仓库 jwentong/final_project 的 main 分支）"
TESTED_COMMIT = "43782f6"


def set_chinese_font(run, name="宋体", size=11, bold=False):
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    run.font.size = Pt(size)
    run.bold = bold


def add_heading(doc, text, level=1):
    p = doc.add_paragraph()
    run = p.add_run(text)
    set_chinese_font(run, name="微软雅黑", size=16 if level == 1 else 13, bold=True)
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(6)
    return p


def add_para(doc, text, indent=True):
    p = doc.add_paragraph()
    run = p.add_run(text)
    set_chinese_font(run, name="宋体", size=11)
    if indent:
        p.paragraph_format.first_line_indent = Pt(22)
    p.paragraph_format.line_spacing = 1.25
    return p


def add_picture_with_caption(doc, image_name, caption):
    img_path = RESULTS / image_name
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(str(img_path), width=Inches(6.0))

    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    crun = cap.add_run(caption)
    set_chinese_font(crun, name="宋体", size=10)


def add_table(doc, headers, rows):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    hdr_cells = table.rows[0].cells
    for i, h in enumerate(headers):
        p = hdr_cells[i].paragraphs[0]
        run = p.add_run(h)
        set_chinese_font(run, name="微软雅黑", size=10, bold=True)

    for row in rows:
        cells = table.add_row().cells
        for i, val in enumerate(row):
            p = cells[i].paragraphs[0]
            run = p.add_run(str(val))
            set_chinese_font(run, name="宋体", size=10)
    doc.add_paragraph()


def main():
    doc = Document(str(REPORT_PATH))

    # 从第二页起撰写正文，保留第一页答题纸与诚信承诺书
    doc.add_page_break()

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    trun = title.add_run("面向 AI Agents 的智能交换网络设计与仿真——AgentSwitch")
    set_chinese_font(trun, name="微软雅黑", size=18, bold=True)

    add_para(
        doc,
        "本报告基于现代交换原理课程期末项目任务书（PRD）完成，实现了面向 AI Agents 的应用层交换机 "
        "AgentSwitch。核心代码位于 student.py，前端操作台位于 frontend/，实验脚本与四张对照图位于 results/。"
        f"受测核心代码版本为 {TESTED_COMMIT}。公开测试 30/30 通过，基础功能得分 50.00/50。",
        indent=False,
    )

    add_heading(doc, "1 原理比较：从电话交换到任务交换", 1)
    add_para(
        doc,
        "传统电话交换的核心机制在 AgentSwitch 中映射为任务交换：号码分析与选路对应按节点 ID 或能力发现候选节点；"
        "信令与接线对应注册、发现、请求、回执推动的任务状态变化；话路占用与释放对应执行节点上的并发位占用与归还；"
        "话单与计费对应每次派发立即计入节点 cost，故障改派产生的重新派发形成新的计费。"
    )
    add_table(
        doc,
        ["传统交换概念", "AgentSwitch 中的实现"],
        [
            ["号码分析与选路", "用节点 ID 指定接收方，或按 skill 能力筛选候选节点并执行调度策略"],
            ["信令与接线", "register / discover / request / done / offline / cancel / tick 事件与动作协议"],
            ["话路占用与释放", "每次 start 占用一个并发位，result / expire / cancelled / offline 释放或回收"],
            ["话单与计费", "每次 start 支付节点 cost；故障改派再次派发，新旧费用均计入"],
        ],
    )
    add_para(
        doc,
        "不同点在于：电话交换追求固定话路接通，而 AgentSwitch 面向的是能力匹配、节点容量、执行时延、费用与截止时间约束下的任务接续与故障改路。"
    )

    add_heading(doc, "2 系统架构与协议设计", 1)
    add_para(
        doc,
        "系统由请求方与操作台、交换机 Switch、模拟服务节点三部分组成。仿真器提供离散事件推进时钟并独立计费，"
        "worker.py 通过标准输入输出与 student.py 交互，前端操作台直接使用同一个 Switch 实例的快照和真实事件日志。"
    )
    add_para(
        doc,
        "Switch 内部维护：在线节点表（id、skills、capacity、delay、cost、busy、online）、任务表（skill、deadline、deps、target、状态、入队序号）、"
        "等待队列、活动会话映射 active（task_id → agent_id）、已完成任务集合 completed、round_robin 游标和固定种子 42 的随机数生成器。"
    )
    add_para(
        doc,
        "事件与动作严格遵循 PROTOCOL.md：register、discover、request、done、offline、cancel、tick；"
        "动作包括 found、start、result、expire、reject、cancelled。一次事件可返回多个动作，顺序为先终态动作，再调度已就绪的等待任务。"
    )
    add_para(
        doc,
        "关键边界处理：无匹配能力立即 reject；匹配节点全忙则进入先到先服务的等待队列；依赖未全部完成不派发，跳过前驱未完成的任务；"
        "同一时刻按“先超时、再完成、最后其他输入”的顺序处理；到达 deadline 即视为到期，必须在截止时刻之前交付；"
        "节点 offline 后其执行中任务回到等待队列并允许立即改路，旧执行节点的 done 回执被忽略；单个任务最多交付一次。"
    )

    add_heading(doc, "3 调度算法与 custom 策略", 1)
    add_para(
        doc,
        "实现五种策略：static（可用节点 ID 最小）、random（固定随机种子 42）、round_robin（游标从 0 开始，成功派发递增）、"
        "least_load（已用容量比例最小，相同按 ID）、custom（自主策略）。"
    )
    add_para(
        doc,
        "custom 策略分两步：先过滤掉在当前仿真时间下即使立即启动也无法在 deadline 之前完成的候选节点；"
        "再在剩余可用候选中按 (busy / capacity, delay, cost, id) 升序选择，即优先低负载、再快、再便宜、最后确定性 ID。"
        "若没有候选满足截止时间条件，则不盲目派发，任务留在等待队列直到出现可用节点或超时。"
    )
    add_para(doc, "伪代码：", indent=False)
    add_para(
        doc,
        "choose_custom(candidates, task, now):\n"
        "  valid = [n for n in candidates if now + n.delay < task.deadline]\n"
        "  if valid is empty: return None  # 留在等待队列\n"
        "  return argmin_{n in valid} (n.busy / n.capacity, n.delay, n.cost, n.id)",
        indent=False,
    )
    add_para(
        doc,
        "复杂度：单次选择对候选数 k 过滤并求最小，时间 O(k)；一次事件中调度等待队列扫描长度 m，最坏 O(m·k)，空间 O(n+m)。"
    )
    add_para(
        doc,
        "反例与取舍：若只按 ID 最小（如 static），在 T1(deadline=5)、A(delay=10,cost=1)、B(delay=2,cost=6) 的异构场景下会派给 A，"
        "导致任务无法按时完成，这正是自拟测试 test_01 在修改前的失败原因；若只按 ID 而不看负载，在 A 已用 1/2、B 空闲 0/2 时"
        "仍派给 A，会造成热点与时延升高，对应 test_02。反过来，custom 也不是全局最优：若同时到达大量任务，"
        "它只看当前 busy/capacity 而不预测队列中尚未派发的任务，在极端突发下可能局部次优；这是基于当前事件在线决策约束下的合理取舍。"
    )

    add_heading(doc, "4 对照实验与结果分析", 1)
    add_para(
        doc,
        "实验通过 results/run_experiments.py 采集 8 类场景 × 5 种策略共 40 组原始数据（results/raw_metrics.json），"
        "通过 results/run_param_experiments.py 完成参数扫描并生成四张对照图。所有实验固定随机种子 42，无协议错误。"
    )

    add_picture_with_caption(doc, "fig1_arrival_rate.png", "图1 到达率 vs 按时完成率（截止时间随到达时间平移）")
    add_para(
        doc,
        "图1 实测：到达率 0.160～2.563 请求/秒时各策略按时完成率均为 100%；在 5.126 请求/秒时 least_load 降至 99%，custom 仍为 100%；"
        "到达 10.252 请求/秒时全部策略降至 99%，说明系统接近容量上限。custom 在高到达率下保持了与最优基线一致或更好的完成率。"
    )

    add_picture_with_caption(doc, "fig2_node_latency.png", "图2 节点数 vs 平均服务时延（同时报告成功率）")
    add_para(
        doc,
        "图2 实测：4 节点时 custom 成功率 78%（其他策略 75%）；8 节点时 custom 成功率 98%（其他 95%），且时延 6.21s 低于其他 6.55～6.61s；"
        "12～30 节点下成功率均为 100%，custom 时延显著更低（12 节点 2.07s vs 3.15～4.10s；30 节点 3.12s vs 4.05～5.84s）。"
        "注意 4 节点时 custom 因接纳了更多原本会失败的任务，成功任务平均时延略高（8.06s vs 7.17s），这提醒我们："
        "时延下降时要同时检查成功率，避免把“拒绝更多难任务”误读为性能提升。"
    )

    add_picture_with_caption(doc, "fig3_offline_rate.png", "图3 故障节点比例 vs 完成率（固定业务与故障时刻）")
    add_para(
        doc,
        "图3 实测：固定 20 节点、200 请求、故障时刻 t=125；0～30% 故障比例下各策略完成率均为 100%，40% 时降为 94%，50% 时降为 84%。"
        "这说明交换机在节点离线时能及时将执行中任务回队列并改派，只有当剩余容量不足以承接全部任务时完成率才下降。"
    )

    add_picture_with_caption(doc, "fig4_strategy_cost.png", "图4 策略名称 vs 单位成功任务成本（8 类场景加权）")
    add_para(
        doc,
        "图4 加权单位成功任务成本（总派发费用 ÷ 按时成功数）：custom 为 5.54 最低，依次为 least_load 5.82、static 5.90、"
        "round_robin 5.97、random 5.99。custom 通过截止时间过滤与低负载/低时延/低成本排序，在减少无效派发和失败重试的同时降低了单位成功成本。"
    )
    add_para(
        doc,
        "8 类公开场景 P 值汇总（G1 常规、G2 大规模、G3 突发、G4 热点、G5 异构高负载、G6 随机离线、G7 并行汇合、G8 混合）："
        "custom 在 G1、G2、G4、G5、G6、G7、G8 均为最高（例如 G1 0.936 vs 次高 0.885，G2 0.879 vs 0.860，"
        "G7 0.825 vs 0.790，G8 0.864 vs 0.774）；G3 突发场景与 random 基本持平（0.868 vs 0.869）。"
    )

    add_heading(doc, "5 AI 协作与独立验证", 1)
    add_para(
        doc,
        "开发过程允许使用 AI 工具辅助需求理解、设计、测试和调试，但所有结论均经过本地命令和提交记录验证。完整记录见 docs/AI_LOG.md 和 docs/ACCEPTANCE.md。"
    )
    add_para(
        doc,
        "主要提交：60572b8 提交 SPEC.md 与 PLAN.md；6a4a3bb 实现基础交换与故障改路，公开测试 30/30；"
        "3648854 实现 custom 策略并保留自拟测试先失败后通过记录；ff067e0 采集 8 类场景原始实验数据；"
        "45a22db 完成四张对照实验图；43782f6 实现本地网页操作台并接入真实 Switch 快照与事件日志。"
    )
    add_para(
        doc,
        "自拟测试 student_tests/test_custom.py 共 3 项：在修改前运行全部 FAIL（证据 student_tests/evidence/custom_before.txt，对应 6a4a3bb）；"
        "修改 custom 后 3 项全部 OK（证据 student_tests/evidence/custom_after.txt），同时公开测试保持 30/30。"
        "这满足“至少三个自拟测试，其中两个保留先失败后通过的真实记录”的要求。"
    )
    add_para(
        doc,
        "独立验证：未读取任何隐藏评测文件，未硬编码公开测试答案，未绕过调度逻辑直接返回结果；"
        "前端所有显示数据均来自同一个 Switch 实例的 snapshot() 与真实 step(event) 动作日志。"
    )

    add_heading(doc, "6 前端操作台与复现说明", 1)
    add_para(
        doc,
        "启动命令：cd C:\\Users\\53490\\final_project 后执行 python -X utf8 frontend\\app.py，浏览器打开 http://127.0.0.1:8000。",
        indent=False,
    )
    add_para(
        doc,
        "操作台支持发起请求、设置节点上线/下线、推进仿真时钟，显示节点拓扑与负载、快照（online / waiting / active）、已交付结果和真实事件动作日志。"
        "内置“运行 PRD 正常路径”和“运行 PRD 故障改路”：正常路径 t=1 派给 A，t=5 返回 [\"result\",\"T1\"]；"
        "故障路径 t=1 派给 A，t=3 A 离线后立即返回 [\"start\",\"T1\",\"B\"]，t=5 A 旧回执返回 []，t=7 B 回执返回 [\"result\",\"T1\"]，最终 online=[\"B\"]、active={}、已交付 [\"T1\"]。"
    )
    add_para(
        doc,
        "复现命令：python run_public_tests.py；python -X utf8 student_tests\\test_custom.py；"
        "python -X utf8 results\\run_experiments.py --groups 1 2 3 4 5 6 7 8 --seeds 42；python -X utf8 results\\run_param_experiments.py。",
        indent=False,
    )

    add_heading(doc, "7 PR 链接与受测代码版本", 1)
    add_para(doc, f"受测核心代码版本：{TESTED_COMMIT}（student.py、frontend/、results/ 对应提交）。", indent=False)
    add_para(doc, f"PR 链接：{PR_URL}", indent=False)
    add_para(
        doc,
        "说明：公开 PR 中不包含手写签名或签名扫描件；签名页留存并按课程通知另行提交。",
        indent=False,
    )

    doc.save(str(REPORT_PATH))
    print(f"报告已生成：{REPORT_PATH}")


if __name__ == "__main__":
    main()