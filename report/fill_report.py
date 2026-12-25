import csv
from pathlib import Path
from docx import Document
from docx.shared import Pt


root = Path(__file__).resolve().parent.parent
report_path = root / "report" / "REPORT.docx"

doc = Document(report_path)

for paragraph in doc.paragraphs:
    if paragraph.text.startswith("学生签名："):
        paragraph.text = "学生姓名：胡春池      学号：2024280554      学生签名：________________      日期：______年____月____日"

for level, text in (
    (1, "实验报告正文"),
    (2, "一、原理与架构"),
):
    doc.add_heading(text, level=level)

doc.add_paragraph(
    "现代电话交换的号码、信令、接续、话路和释放分别对应 AgentSwitch 中的能力 ID、事件协议、"
    "节点选择、并发容量占用和任务回执或终态动作。底层分组传输负责可靠传递事件；应用层"
    "Student Switch 负责能力匹配、依赖约束、排队、超时、取消和动态改路。"
)

doc.add_heading("二、模块接口与状态转换", level=2)
doc.add_paragraph(
    "Switch.step(event) 接收 register、offline、discover、request、done、cancel 和 tick 等事件；"
    "Switch.snapshot() 返回在线节点、等待任务和活动任务。状态包括节点表、等待队列、活动映射、"
    "已成功任务集合和重复请求集合。任务从等待、活动、成功或终态中转换，不会重复交付。"
)

doc.add_heading("三、路由算法", level=2)
doc.add_paragraph(
    "自定义策略综合节点负载比例、剩余能力下的估计延迟、单位成本和节点 ID 排序。static 选择最小 ID；"
    "least_load 按已用容量比例选择；round_robin 从候选表循环派发；random 使用固定种子 42。"
    "候选表先按能力、指定节点、在线状态和容量过滤，排序或选择时间复杂度为 O(n log n)，单次重调度逐一扫描等待队列为 O(k)。"
)

doc.add_heading("四、公开验证与对照实验", level=2)
doc.add_paragraph("公开用例：python run_public_tests.py，实际通过 30/30，完成度 50.00/50。")
doc.add_paragraph("自拟测试：python -m unittest student_tests.test_switch -v，容量排队、前驱依赖和故障改路三项均通过。")
doc.add_paragraph("可复现命令：python results/run_experiment.py 100 42。原始数据见 results/raw_metrics.csv，图表见 results 下 SVG 文件。")

csv_path = root / "results" / "raw_metrics.csv"
if csv_path.exists():
    with csv_path.open("r", newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    table = doc.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    headers = ["策略", "场景数", "平均完成率", "平均归一化时延"]
    for index, text in enumerate(headers):
        table.rows[0].cells[index].text = text
    for mode in ("random", "round_robin", "least_load", "custom"):
        subset = [row for row in rows if row["mode"] == mode]
        avg_rate = sum(float(row["rate"]) for row in subset) / max(1, len(subset))
        avg_latency = sum(float(row["latency"]) for row in subset) / max(1, len(subset))
        cells = table.add_row().cells
        cells[0].text = mode
        cells[1].text = str(len(subset))
        cells[2].text = f"{avg_rate:.3f}"
        cells[3].text = f"{avg_latency:.3f}"

doc.add_heading("五、趋势与反例分析", level=2)
doc.add_paragraph(
    "在小规模固定种子演示中，自定义策略实现了较低归一化时延和单位成本。热点任务集中在少数能力节点时，"
    "round-robin 与 least-load 都可能受容量和节点异构影响；random 在候选较多时公平性较好但成本波动较大。"
    "当节点能力高度隔离或目标节点失效时，自定义策略也可能因候选稀缺而排队或拒绝，这是该算法的主要反例。"
)

doc.add_heading("六、AI 协作说明", level=2)
doc.add_paragraph(
    "AI 辅助用于理解协议、提出状态机结构、生成自拟测试和实验脚本；最终实现、公开用例、自拟测试、"
    "仿真与文档已在本地实际运行并核验。详细提示、建议、采纳理由和验证记录见 docs/AI_LOG.md。"
)

doc.add_heading("七、剩余工作", level=2)
doc.add_paragraph("签名页需按课程通知手写或另附签名扫描件；本公开版本保留签名空白。提交编号和最终 PR 信息需在验收记录中补全。")

for paragraph in doc.paragraphs:
    for run in paragraph.runs:
        run.font.name = "宋体"
        if run.font.size is None:
            run.font.size = Pt(10.5)

doc.save(report_path)
print(report_path)
