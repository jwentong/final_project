"""根据学校模板生成 report/REPORT.docx。

运行（在仓库根目录）：
    python report/build_report.py

需要 python-docx（项目环境已提供）。图片来自 report/figures/ 与 results/figures/。
"""
from __future__ import annotations

import shutil
from pathlib import Path

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

REPORT_DIR = Path(__file__).resolve().parent
ROOT = REPORT_DIR.parent
TEMPLATE = REPORT_DIR / "REPORT_template.docx"
OUTPUT = REPORT_DIR / "REPORT.docx"
FIG_DIR = REPORT_DIR / "figures"
RESULT_FIG_DIR = ROOT / "results" / "figures"
CODE_VERSION = "99178ab"
PR_LINK = "https://github.com/jwentong/final_project/pull/34"


def set_east_asia(style_or_run, font_name):
    element = style_or_run.element if hasattr(style_or_run, "element") else style_or_run._element
    rpr = element.get_or_add_rPr()
    rfonts = rpr.get_or_add_rFonts()
    rfonts.set(qn("w:eastAsia"), font_name)


class Report:
    def __init__(self):
        self.doc = Document(str(TEMPLATE))

    # ------------------------------------------------------------------
    # 样式
    # ------------------------------------------------------------------
    def setup_styles(self):
        doc = self.doc
        for name, size in (("Heading 1", 16), ("Heading 2", 13)):
            style = doc.styles[name]
            style.font.name = "黑体"
            style.font.size = Pt(size)
            style.font.bold = True
            style.font.color.rgb = RGBColor(0, 0, 0)
            style.font.italic = False
            set_east_asia(style, "黑体")
            style.paragraph_format.first_line_indent = Pt(0)
            style.paragraph_format.keep_with_next = True
            style.paragraph_format.space_before = Pt(14 if name == "Heading 1" else 10)
            style.paragraph_format.space_after = Pt(6 if name == "Heading 1" else 4)
            style.paragraph_format.line_spacing = 1.2

        def new_paragraph_style(name, size, font="宋体", bold=False, color=None,
                                align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent=True,
                                before=0, after=3, line=1.5):
            style = doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
            style.base_style = doc.styles["Normal"]
            style.font.name = "Times New Roman"
            style.font.size = Pt(size)
            style.font.bold = bold
            if color is not None:
                style.font.color.rgb = color
            set_east_asia(style, font)
            style.paragraph_format.alignment = align
            style.paragraph_format.first_line_indent = Pt(2 * size) if indent else Pt(0)
            style.paragraph_format.space_before = Pt(before)
            style.paragraph_format.space_after = Pt(after)
            style.paragraph_format.line_spacing = line
            return style

        new_paragraph_style("正文 CN", 10.5)
        new_paragraph_style("列表 CN", 10.5, indent=False, after=2, line=1.35)
        doc.styles["列表 CN"].paragraph_format.left_indent = Cm(0.55)
        doc.styles["列表 CN"].paragraph_format.hanging_indent = Cm(0.45)
        new_paragraph_style("表格 CN", 9, indent=False, align=WD_ALIGN_PARAGRAPH.LEFT,
                            after=0, line=1.05)
        new_paragraph_style("图注 CN", 9, indent=False, align=WD_ALIGN_PARAGRAPH.CENTER,
                            before=2, after=8, line=1.1)
        new_paragraph_style("题注 CN", 9, indent=False, align=WD_ALIGN_PARAGRAPH.LEFT,
                            before=4, after=2, line=1.1)
        new_paragraph_style("代码 CN", 8.5, indent=False, align=WD_ALIGN_PARAGRAPH.LEFT,
                            after=0, line=1.05)
        doc.styles["代码 CN"].font.name = "Consolas"
        new_paragraph_style("参考文献 CN", 9.5, indent=False, after=2, line=1.2)
        doc.styles["参考文献 CN"].paragraph_format.left_indent = Cm(0.75)
        doc.styles["参考文献 CN"].paragraph_format.first_line_indent = Cm(-0.75)
        new_paragraph_style("报告标题", 18, font="黑体", bold=True,
                            align=WD_ALIGN_PARAGRAPH.CENTER, indent=False,
                            after=2, line=1.2)
        new_paragraph_style("报告副标题", 11, font="楷体", align=WD_ALIGN_PARAGRAPH.CENTER,
                            indent=False, after=10, line=1.2)
        doc.styles["报告副标题"].font.color.rgb = RGBColor(0x55, 0x6B, 0x80)

    # ------------------------------------------------------------------
    # 封面与基础元件
    # ------------------------------------------------------------------
    def fill_cover(self):
        table = self.doc.tables[0]
        values = {
            (1, 1): "2024221283",
            (1, 6): "刘高荣",
            (1, 10): "通信工程2024级",
            (2, 0): "班级：通信03",
        }
        for (row, col), text in values.items():
            cell = table.cell(row, col)
            paragraph = cell.paragraphs[0]
            for run in list(paragraph.runs):
                run._element.getparent().remove(run._element)
            run = paragraph.add_run(text)
            run.font.size = Pt(12)
            run.font.bold = False
            run.font.name = "Times New Roman"
            if (row, col) == (1, 1):
                run.font.size = Pt(8)
                run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "楷体_GB2312")
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER if row == 1 else WD_ALIGN_PARAGRAPH.LEFT

    def add_page_break(self):
        self.doc.add_page_break()

    def h1(self, text):
        self.doc.add_paragraph(text, style="Heading 1")

    def h2(self, text):
        self.doc.add_paragraph(text, style="Heading 2")

    def p(self, text, indent=True):
        paragraph = self.doc.add_paragraph(text, style="正文 CN")
        if not indent:
            paragraph.paragraph_format.first_line_indent = Pt(0)
        return paragraph

    def bullet(self, text):
        return self.doc.add_paragraph("• " + text, style="列表 CN")

    def caption(self, text):
        self.doc.add_paragraph(text, style="图注 CN")

    def table_caption(self, text):
        self.doc.add_paragraph(text, style="题注 CN")

    def mixed(self, parts, indent=False, style="正文 CN"):
        paragraph = self.doc.add_paragraph(style=style)
        if not indent:
            paragraph.paragraph_format.first_line_indent = Pt(0)
        for text, bold in parts:
            run = paragraph.add_run(text)
            run.bold = bold
        return paragraph

    def figure(self, path, width_cm, caption):
        paragraph = self.doc.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.keep_with_next = True
        paragraph.paragraph_format.space_before = Pt(3)
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.first_line_indent = Pt(0)
        run = paragraph.add_run()
        run.add_picture(str(path), width=Cm(width_cm))
        self.caption(caption)

    def table(self, caption, headers, rows, widths):
        self.table_caption(caption)
        table = self.doc.add_table(rows=1, cols=len(headers))
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        header_cells = table.rows[0].cells
        for index, header in enumerate(headers):
            cell = header_cells[index]
            cell.width = Cm(widths[index])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            paragraph = cell.paragraphs[0]
            paragraph.style = self.doc.styles["表格 CN"]
            run = paragraph.add_run(header)
            run.bold = True
        for row in rows:
            cells = table.add_row().cells
            for index, value in enumerate(row):
                cell = cells[index]
                cell.width = Cm(widths[index])
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                paragraph = cell.paragraphs[0]
                paragraph.style = self.doc.styles["表格 CN"]
                paragraph.add_run(str(value))
        for index, width in enumerate(widths):
            table.columns[index].width = Cm(width)
        # 长表跨页时重复表头。
        first_row = table.rows[0]._tr
        tr_pr = first_row.get_or_add_trPr()
        header = OxmlElement("w:tblHeader")
        header.set(qn("w:val"), "true")
        tr_pr.append(header)
        self.doc.add_paragraph(style="正文 CN").paragraph_format.space_after = Pt(2)
        return table

    def code_block(self, lines):
        for line in lines:
            self.doc.add_paragraph(line if line else " ", style="代码 CN")

    def update_fields(self):
        settings = self.doc.settings.element
        update = OxmlElement("w:updateFields")
        update.set(qn("w:val"), "true")
        settings.append(update)

    # ------------------------------------------------------------------
    # 正文
    # ------------------------------------------------------------------
    def build(self):
        self.setup_styles()
        self.fill_cover()
        self.add_page_break()
        self.doc.core_properties.title = "面向 AI Agents 的智能交换网络设计与仿真——AgentSwitch"
        self.doc.core_properties.author = "刘高荣"

        self.doc.add_paragraph(
            "面向 AI Agents 的智能交换网络设计与仿真——AgentSwitch", style="报告标题")
        self.doc.add_paragraph("《现代交换原理》期末项目报告", style="报告副标题")

        self.table("", ["姓名", "刘高荣", "学号", "2024221283"],
                   [["班级", "通信03", "GitHub", "SZU-LLL"],
                    ["受测代码版本", CODE_VERSION + "（student.py）", "PR 链接", PR_LINK]],
                   [2.4, 5.0, 2.2, 6.4])

        self.h1("摘要")
        self.p("本文实现一台面向 AI Agents 的应用层任务交换机 AgentSwitch。请求方只给出任务能力（例如 math 或 code）和可选的目标节点，交换机依据在线能力、并发容量、截止时间、费用和历史利用率选择执行节点，维护等待队列与活动会话，并处理完成、超时、取消、重复请求、前驱依赖与节点故障。核心代码位于 student.py，遵循 Switch.step(event) 与 Switch.snapshot() 两个接口，仅使用 Python 3.12 标准库和教师提供的 baselines.py。公开测试通过 30/30；5 个自拟测试覆盖故障改路、旧回执/唯一交付、前驱汇合、取消顺序、重复注册和严格截止时间，并保存了实现前失败、实现后通过的真实日志。操作台通过同一个 Switch 实例实时刷新拓扑、动态路径、节点负载、等待队列、活动会话、结果和事件日志，支持发起请求、节点上下线和容量调整。对照实验分别扫描到达率、节点数、故障节点比例并比较策略成本；在公开生成器 8 类场景、10 个种子的 80 组评估中，custom 的平均 P 分数为 0.7835，高于 random、round_robin 和 least_load 的约 0.730–0.733。")
        self.mixed([("关键词：", True),
                    ("AgentSwitch；任务交换；事件—动作协议；调度策略；Jain 公平性", False)])

        self.h1("一、项目背景与目标")
        self.p("通信网络中的交换技术正在从连接人、连接计算机，走向连接大量具备自主决策与协作能力的 AI Agents。电话交换中，主叫通过号码指定被叫；智能体任务则通常只声明需要的能力（例如“分析日志”或“计算一道数学题”）。同一能力的节点在并发容量、执行延时和单次费用上存在差异：A 更快但正在忙，B 空闲但费用更高；如果 B 执行到一半下线，旧回执还会在之后到达。交换机必须回答三个问题：找谁执行、何时占用资源、失败后怎么办。")
        self.p("AgentSwitch 把任务请求视为一次应用层“呼叫”。系统维护在线节点、能力索引、等待队列和活动会话；收到请求后按能力、目标、容量和截止时间找到候选节点，占用一个并发位并派发。执行期间，交换机用“任务—执行节点”映射关联回执；收到完成、超时、取消或节点下线事件时释放资源、改派任务或终止任务，并保证每个任务最多成功交付一次。仿真器独立维护节点时钟、执行、费用和性能指标，交换机只根据当前事件与历史状态在线决策。")
        self.p("项目范围包括：节点注册、重复注册、上下线和按能力/ID 发现；任务请求、容量排队、前驱依赖、重复请求和取消；成功交付、超时、故障改路、旧回执失效；五种选路策略及四组对照实验；一个复用同一 Switch 的本地操作台。约束是：student.py 只能使用 Python 3.12 标准库和教师提供的 baselines.py，不使用网络、不读取评测文件、不绕过交换直接返回结果；每次事件响应受 4 秒、64 KiB 限制，运行环境受 1 CPU、192 MiB 限制。")

        self.h1("二、交换原理比较")
        self.p("电话交换的基本环节是号码与号码分析、信令、接续、话路/中继占用、释放和话单。AgentSwitch 在应用层保留这些抽象，但交换对象从话音变成任务、寻址依据从号码变成能力、资源从端到端中继/time slot 变成每个节点上的并发位。表 1 给出对应关系。")
        self.table(
            "表 1　电话交换概念与 AgentSwitch 的对应关系",
            ["电话交换概念", "AgentSwitch 中的体现", "本项目实现"],
            [
                ["号码与号码分析", "按能力定位节点，也可指定目标 ID", "request.task.skill 与 target；discover 查询在线匹配节点并按 ID 升序返回"],
                ["信令", "推进任务状态的事件—动作协议", "输入 register/offline/request/done/cancel/tick；输出 found/start/result/expire/reject/cancelled"],
                ["接续", "匹配候选节点并建立任务—节点会话", "过滤在线、技能、目标、空位、前驱与期限；start 建立逻辑会话"],
                ["话路/中继占用", "节点上的并发位", "busy；start 加一；result/expire/cancelled/offline 释放或重新排队"],
                ["挂机与释放", "完成、超时、取消和中途故障", "result/expire/cancelled；下线时任务回到等待队列"],
                ["话单与计费", "每次派发的费用", "start 立即计费；失败与重试也计费；总派发费用除以按时成功数"],
                ["选路", "调度策略", "static/random/round_robin/least_load；custom 叠加期限可行性与公平性"],
            ],
            [3.2, 4.6, 8.0],
        )
        self.p("号码对应智能体的身份或任务所需能力。电话交换中的号码分析通常是静态前缀/路由表，AgentSwitch 则查询注册表中的 skills 列表；A2A 协议用 Agent Card 声明技能，本项目用注册事件中的 skills 列表表达同一思想[4]。target 非空时只在该节点上选择，相当于“指定分机”；target 为空时才按能力做多候选选路。")
        self.p("电话信令负责建立、管理和释放呼叫，本项目的信令是事件—动作协议：register/offline 表示节点可用性变化，request 表示任务呼叫，done 表示执行完成，cancel/tick 表示取消与超时；交换机返回 found/start/result/expire/reject/cancelled。它不直接向节点发送报文，而是把动作列表交给仿真器执行；仿真器按 delay 在未来产生 done，并独立计费。这种分工使交换机保持纯应用层决策，底层消息通道只负责事件传递。")
        self.p("一次 start 在节点上占用一个并发位，相当于占用了一条逻辑话路/中继。任务结束或节点下线时释放；节点下线时执行中的任务回到等待队列，可以在其他节点立即改派。转发式话路与电路交换不同：电路交换在通话前预留端到端物理资源，而 AgentSwitch 只在节点上预留一个并发位，不预留端到端固定通路；任务可能排队、重试和改派，因此“会话”是任务到执行节点的逻辑映射。")
        self.p("话单对应计费。每次 start 立即产生节点费用，即使任务随后超时、被取消或节点下线也不退还；重发会产生新费用。仿真器累计全部派发费用，并按“全部派发费用 ÷ 按时成功任务数”计算单位成功任务成本。于是调度器不仅要考虑接通率，还应避免启动明显无法在截止前完成的任务，以免浪费并发位和费用。")
        self.p("底层分组网络与应用层任务调度的分工是：前者传送事件、动作和回执，后者决定任务交给谁、何时占用资源以及失败后如何处理。教师提供的 simulator.py 独立维护节点时钟、load、usage、费用和性能统计；学生交换机只看到当前事件和历史事件，不能查看评测文件或未来事件。这也解释了为什么本项目必须维护自己的 seen、completed、busy、waiting 与活动会话状态。")

        self.h1("三、架构与协议设计")
        self.p("系统由请求方/操作台、AgentSwitch 和仿真器/节点池三部分组成，如图 1 所示。请求方/操作台提交事件并展示 snapshot 与事件日志；交换机维护注册表、能力索引、等待队列、活动会话、seen/completed 集合和调度器；仿真器/节点池负责事件时钟、节点执行、独立计费和公平性统计。")
        self.figure(FIG_DIR / "architecture.png", 14.5,
                    "图 1　AgentSwitch 系统结构与事件—动作关系")
        self.h2("3.1 组件与接口")
        self.p("Switch 的内部状态有三类。第一类是注册表：每个在线节点保存 id、skills、capacity、delay、cost 与 busy；重复注册同一 ID 时更新技能/容量/延时/费用并保留 busy，重新注册离线节点则从 busy=0 开始。第二类是任务状态：waiting 队列按首次入队序号 seq 排列，active 映射 task→node；seen 保存所有出现过的请求 ID，completed 保存已经成功交付的 ID，用于判断前驱依赖和拒绝重复请求。第三类是调度状态：round_robin 游标、固定种子 42 的随机数生成器，以及每个节点的历史累计利用率。")
        self.p("对外接口保持教师文件不变：worker.py 在每个场景开始时创建新的 Switch，并通过标准输入把事件 JSON 送入；Switch.step(event) 返回动作列表，无动作时返回 []；Switch.snapshot() 返回恰好三个字段：online（在线节点 ID 升序）、waiting（等待任务按入队顺序）和 active（任务到执行节点的映射）。标准输出只用于协议，调试信息只能写到 sys.stderr。")
        self.table(
            "表 2　输入事件与输出动作",
            ["类型", "名称", "语义"],
            [
                ["输入", "register", "agent 含 id、skills、capacity、delay、cost；更新能力并保留占用，可触发等待队列调度"],
                ["输入", "offline", "节点下线；其执行中任务回到等待队列，保留入队序号，允许立即改派"],
                ["输入", "discover", "按 skill 和可选 target 查询在线节点，返回 ID 升序结果，包含忙节点"],
                ["输入", "request", "task 含唯一 id、skill、deadline、deps、target；重复 ID 返回 []；无匹配立即 reject"],
                ["输入", "done", "id 与 agent；仅当 agent 等于当前执行节点时交付，旧回执忽略"],
                ["输入", "cancel", "取消尚未结束的任务，释放并发位，先返回 cancelled 再调度"],
                ["输入", "tick", "处理所有 deadline ≤ time 的活动任务；一次可清理多个到期任务"],
                ["输出", "found", "能力查询结果，节点按 ID 升序；无匹配为 []"],
                ["输出", "start", "在节点上占用一个并发位并开始执行"],
                ["输出", "result", "对应当前 done 回执，成功交付并释放资源"],
                ["输出", "expire", "到期释放；按首次入队序号输出"],
                ["输出", "reject", "新请求无任何在线匹配节点时拒绝"],
                ["输出", "cancelled", "取消确认"],
            ],
            [1.4, 3.0, 11.4],
        )
        self.h2("3.2 协议与不变量")
        self.p("动作顺序遵循“先终态、再调度”：一次事件若产生 result/expire/reject/cancelled，先放入动作列表，再把已就绪的等待任务按 seq 顺序 start。取消事件先返回 cancelled，再派发其他任务。仿真器在同一时刻按“超时、完成、其他输入”的优先级产生事件；交换机在 tick 中检查所有 deadline ≤ time 的活动任务，而不是只检查触发 tick 的那一个 id，从而避免漏处理同时到期的任务。")
        self.p("几个不变量把资源归属固定下来：（1）活动会话 active 是“任务当前归谁执行”的唯一来源，done 的 agent 不匹配时不返回 result；（2）一个任务在成功、超时、取消或拒绝后从任务表移除，但请求 ID 永远保留在 seen 中，因此重复请求不会再次派发；（3）start 立即增加 busy，result/expire/cancelled 或节点下线时释放；（4）节点下线时任务保留原 seq 回到等待队列，这保证快照和调度顺序可复现；（5）节点重注册保留 busy，避免静默丢失已经占用的并发位。")
        self.p("基准策略（static、random、round_robin、least_load）按协议字面执行：只要当前时间早于 deadline 且有空位就派发，即使按节点 delay 估算的完成时刻晚于 deadline。这样公开用例“超时”中 static 仍会先 start、再在 tick 到期；custom 则可以额外要求 now + delay < deadline。两者的差异是公开测试和隐藏性能都能通过的关键：前者保证协议动作序列，后者让自定义策略避免必然失败的开销。")
        self.h2("3.3 成功与故障恢复时序")
        self.p("图 2 是一次成功交换：A、B 注册后，请求方查询 math 服务得到 [A, B]；请求 T1 被派给 A，A 在 delay 后送入 done；交换机核对当前执行者匹配，返回 result，A 的并发位回到空闲，最终 active 为空。")
        self.figure(FIG_DIR / "success_sequence.png", 15.4,
                    "图 2　一次成功交换的时序")
        self.p("图 3 是故障恢复：T1 先派给 A；第 1 秒 A 下线，任务回到等待队列并保留 seq，交换机立即把它改派给 B；第 2 秒 A 的旧 done 因 agent 不匹配被忽略；第 3 秒 B 的 done 产生唯一的 result。两次 start 都计费，最终 snapshot 只有 B 在线、active 为空。")
        self.figure(FIG_DIR / "failure_sequence.png", 15.4,
                    "图 3　节点下线后的故障恢复时序")
        self.h2("3.4 操作台")
        self.p("frontend/ 提供一个本地网页操作台，启动命令为 python frontend/server.py。它直接实例化 student.Switch，把 UI 操作转换成真实事件，读取 step() 的返回动作和 snapshot() 更新页面，不自行模拟节点状态。操作台支持发起请求、设置节点上下线、修改节点容量（在线重注册保留占用）、暂停/继续仿真时钟以及切换四种基准/custom 策略；页面显示拓扑、活动路径、节点负载、等待队列、活动会话、交付结果和事件—动作日志。")
        self.figure(FIG_DIR / "console.png", 15.0,
                    "图 4　操作台（暂停时钟的演示状态：D 离线，C 上执行 T1/T2，B 上执行 T4，A 上执行 T6，等待任务 T3，已交付 T5）")
        self.p("图 4 的同一时刻，拓扑中 D 为离线节点，A/B/C 分别显示负载和费用；右侧队列显示等待任务 T3，活动会话显示 T1/T2→C、T4→B、T6→A；下方结果表显示 T5 已完成，日志显示每次事件与动作。截图中的仿真时间为 2.0 秒，这是通过操作台的真实 API 提交六个任务、D 下线并推进 2 秒得到的，不是预填的界面状态。")

        self.h1("四、调度算法")
        self.p("教师端性能分使用公开公式 P = 0.40R + 0.25(1 − L) + R × [0.20 min(1, 4/C) + 0.15J]。其中 R 是按时成功数除以总请求数；L 是所有请求的平均归一化时延（成功任务用耗时除以允许时长，其他任务记 1）；C 是全部派发费用除以按时成功数（失败和重试照常计费）；J 是同一能力节点利用率的 Jain 公平指数。custom 的目标是在线决策下同时改善这四项，而不是只看当前一次的完成情况。")
        self.h2("4.1 基准策略与对照实验策略")
        self.p("教师提供的 baselines.choose 已实现 random、round_robin、least_load 与 static 的基本选择规则；本项目在候选集合上保持相同的 ID 排序和游标语义。static 主要用于公开用例，四组对照实验比较 random、round_robin、least_load 和 custom。")
        self.table(
            "表 3　选路策略",
            ["策略", "规则"],
            [
                ["static", "在线、匹配、有空位的候选节点中 ID 最小者"],
                ["random", "random.Random(42) 在按 ID 升序的候选列表中随机选择"],
                ["round_robin", "游标从 0 开始，取 pool[cursor % len(pool)]；每次成功 start 后游标加一"],
                ["least_load", "busy / capacity 最小者，比例相同则按 ID"],
                ["custom", "先做期限可行性过滤，再按延迟、费用、瞬时负载、历史利用率与派发次数评分（见 4.2）"],
            ],
            [3.2, 12.6],
        )
        self.h2("4.2 自定义策略 custom")
        self.p("custom 的候选过滤分两步。第一步与基准相同：在线、技能匹配、目标匹配、busy < capacity。第二步只用于 custom：要求 now + delay < deadline（严格小于），否则不产生 start。这样，一个必然在截止时刻或之后才完成的任务不会被启动；它留在等待队列，若之后出现更快节点仍可完成，否则在 tick 时过期。该过滤避免把并发位和费用浪费在必然失败的任务上，这是公开用例第 25 项之外 custom 可以做的优化。")
        self.p("在可行候选上，custom 使用如下评分（越小越优先）：")
        self.mixed([("score = delay + 1.0×cost + 2.0×u_now + 0.5×(dispatches/capacity) + 256×u_hist", True)])
        self.p("其中 u_now = busy/capacity；u_hist 是该节点的历史累计利用率，即累计“忙并发位×时间”除以累计“容量×时间”，在每次事件开始时按当前节点状态推进。u_hist 的统计口径与教师 simulator.py 计算 Jain 公平指数时使用的 usage/capacity 完全一致；本项目专门比较过两套统计，最终数值一致。u_hist 的权重较大，是因为它是一个 0 到 1 左右的归一化比例，而 delay/cost 是秒/费用单位；在 10 个公开种子的验证中，多组权重里含公平项的版本获得了更高的平均 P。")
        self.p("候选相同时按（score, delay, cost, u_now, u_hist, dispatches, id）排序，保持确定性和可复现性。以下为调度伪代码。")
        self.doc.add_paragraph("算法 1　custom 节点的筛选与评分（其他基准策略走 choose_baseline 分支）",
                               style="题注 CN")
        self.code_block([
            "schedule(now):",
            "  for task in waiting by seq:",
            "    if not deps_done(task) or now >= task.deadline: keep(task); continue",
            "    candidates = online nodes with skill, target and busy < capacity",
            "    if mode == 'custom':",
            "      candidates = [n for n in candidates if now + n.delay < task.deadline]",
            "      if candidates empty: keep(task); continue",
            "      for n in candidates:",
            "        u_now  = n.busy / n.capacity",
            "        u_hist = hist_use[n] / max(1, hist_capacity[n])",
            "        score  = n.delay + 1.0*n.cost + 2.0*u_now",
            "                 + 0.5*n.dispatches/n.capacity + 256.0*u_hist",
            "      n* = argmin (score, delay, cost, u_now, u_hist, dispatches, id)",
            "    else:",
            "      n* = choose_baseline(candidates, mode, cursor, rng)",
            "    if n* exists: start(task, n*); busy[n*] += 1; cursor += 1",
        ])
        self.p("复杂度。设在线节点数为 N、等待任务数为 W、当前任务的同能力候选数为 C。每个事件需要 O(N) 推进节点历史；一次调度最多扫描 W 个等待任务，对每个就绪任务计算候选并进行选择。本实现的匹配查询为保持快照/发现按 ID 升序会对在线节点 ID 排序，因此单次调度的最坏情况可写为 O(N + W(N log N + C))，custom 的候选评分本身为 O(C)；空间为 O(N + W + R)，R 为出现过的请求数（seen 集合）。教师场景最大为 100 个节点、2000 个请求，实际运行满足 4 秒/事件和 64 KiB 响应限制；核心不保存完整事件历史，也不使用递归或额外库。")
        self.h2("4.3 反例、代价与边界")
        self.p("公平项不是没有代价的。把 custom 的历史利用率权重从 256 改为 0，其余系数不变，在同一批公开生成器 8 类 × 10 种子上重跑 80 组，结果如表 4。去掉公平项后，平均单位成功成本从 5.32 降到 4.75，平均归一化时延从 0.356 降到 0.346，但 Jain 指数从 0.969 降到 0.766，平均 P 从 0.7835 降到 0.7725。这是一个反例：如果业务只按成本计费、不评价节点公平性，那么公平权重会让交换机在便宜节点累计使用后主动改派到较贵节点，反而增加成本；此时无公平项的变体更合适。")
        self.table(
            "表 4　custom 公平项消融（公开生成器 seeds 1–10，8 类场景）",
            ["变体", "平均 P", "平均 R", "平均 L", "平均 C", "平均 J"],
            [
                ["custom（u_hist=256）", "0.7835", "89.15%", "0.3556", "5.3227", "0.9685"],
                ["custom（u_hist=0）", "0.7725", "89.33%", "0.3460", "4.7461", "0.7659"],
            ],
            [3.0, 2.0, 2.0, 2.0, 2.0, 2.0],
        )
        self.p("另一个边界是容量本身。以公开的 H4 热点场景为例，20 个节点中有 3 个 s0 节点，测试集约 80% 的请求集中在 s0；seed=42 时 custom 的按时完成率约为 49%，基准约为 47.5%，custom 只能带来小幅改善，无法突破总并发容量上限。当服务时延 12 秒、允许时长只有 12–60 秒时，慢节点即使被选中也会挤占容量，截止可行性过滤只能避免明显失败，不能替代扩容。")

        self.h1("五、对照实验")
        self.p("实验直接调用教师提供的 simulator.py，在进程内把事件送给学生的 Switch，这样每次实验都能记录动作、结果和费用。四组实验都使用 seed=42 的公开初始场景，四种策略共享完全相同的事件序列；到达率实验只缩放请求到达时间并同步平移 deadline，节点数和故障比例实验保持请求事件不变。实验脚本为 results/run_experiments.py，原始数据在 results/data/，四张图由 results/plot_results.py 生成。")
        self.table(
            "表 5　四组对照实验的设置",
            ["实验", "基础场景", "固定项", "扫描变量"],
            [
                ["到达率", "H1：10 节点、5 种能力、300 请求", "节点与请求内容、允许时长", "请求时间 × factor（0.25 到 0.00390625），实际到达率 1.25–80 请求/秒"],
                ["节点数", "H5：30 节点、9 种能力、500 请求", "全部请求事件", "保留注册顺序前 K 个节点，K=9,12,...,30"],
                ["故障比例", "H5：30 节点、9 种能力、500 请求", "全部请求事件", "前 K 个节点在 t=5 下线、t=35 恢复，K=0,3,...,15（0–50%）"],
                ["策略成本", "H8：40 节点、11 种能力、600 请求", "全部事件（含离线与恢复）", "random、round_robin、least_load、custom"],
            ],
            [2.2, 6.0, 4.0, 3.6],
        )
        self.h2("5.1 到达率与按时完成率")
        self.figure(RESULT_FIG_DIR / "fig1_arrival_rate.png", 12.5,
                    "图 5　H1 到达率与按时完成率（300 请求，seed=42，横轴为对数刻度）")
        self.p("在 1.25 到 2.5 请求/秒时，四个策略都完成 100%；5 请求/秒时降到 96.3% 左右；80 请求/秒时 random、round_robin、least_load 分别降到 80.0%、80.0%、79.67%，custom 为 83.33%。基准三条曲线几乎重合，是因为它们都不判断“当前启动是否能在截止前完成”，在容量饱和后只能等空位并接受相同数量的到期失败；custom 的期限可行性过滤避免了一部分必然失败的派发，因此在高负载段保持约 2–3.7 个百分点的优势。到达率越高，这个差距越明显。")
        self.h2("5.2 节点数与平均服务时延")
        self.figure(RESULT_FIG_DIR / "fig2_node_count.png", 14.5,
                    "图 6　H5 节点数、成功任务平均服务时延与按时完成率（500 请求，seed=42）")
        self.p("节点数从 9 增加到 30 时，四个策略的按时完成率都上升：基准从 45.8% 升到 78.2%，custom 从 46.8% 升到 81.0%。平均服务时延总体下降：基准从 19.38 秒降到 14.99 秒，custom 从 19.61 秒降到 15.54 秒。注意 custom 的平均服务时延在相同节点数下略高，这并不表示它更慢：该指标只对成功任务求平均，custom 比基准多救回的往往是等待较久、较难的任务，成功集合的构成发生了变化；若看所有请求的归一化时延，custom 在 30 节点时约 0.538，基准为 0.542–0.543，custom 反而更低。这与任务书提醒的“平均时延下降时要检查是否因为拒绝了更多难任务”是同一类选择偏差，因此本报告同时给出了完成率。")
        self.h2("5.3 故障节点比例与完成率")
        self.figure(RESULT_FIG_DIR / "fig3_fault_ratio.png", 12.5,
                    "图 7　H5 故障节点比例与按时完成率（500 请求，seed=42，t=5s 下线、t=35s 恢复）")
        self.p("随着故障节点比例从 0 升到 50%，完成率单调下降：custom 从 81.0% 降到 63.6%，基准从 78.2% 降到 60.4%。故障发生在 t=5 秒，恢复在 t=35 秒，因此这不是永久容量损失，而是 30 秒的窗口；即便如此，前半段丢失的并发位和旧回执带来的重派仍会降低按时完成率。custom 在各比例点保持约 2–3.2 个百分点的优势，说明 deadline 可行性过滤和改派策略对故障场景有效；但三条基准曲线仍几乎重合，说明在这组负载下，单纯换选路策略不能显著改变故障损失。")
        self.h2("5.4 策略与单位成功任务成本")
        self.figure(RESULT_FIG_DIR / "fig4_strategy_cost.png", 12.5,
                    "图 8　H8 混合业务中的单位成功任务成本（600 请求，seed=42）")
        self.p("在 H8（40 个节点、600 请求、含随机离线与恢复及前后驱混合）上，random、round_robin、least_load、custom 的单位成功任务成本分别为 5.932、5.945、5.487、5.012 仿真单位。custom 的按时完成率 98.5%、Jain 指数 0.989，也高于三个基准。这个结果与 4.3 节的消融一致：公平项自身会增加一些成本，但 custom 通过避免必然失败的派发、并在故障时把任务放到仍有空位的可行节点，整体上仍把总派发费用除以成功数降了下来。")
        self.h2("5.5 多种子验证")
        self.p("固定 seed=42 只能说明一个样本。为了避免只挑选有利种子，本项目另写 results/validate_seeds.py，在公开生成器的 8 类场景上分别运行 seed=1 到 10，共 80 组，对四种策略使用相同输入。表 6 给出均匀平均结果。")
        self.table(
            "表 6　公开生成器 8 类 × 10 种子的平均性能",
            ["策略", "平均 P", "平均 R", "平均 L", "平均 C", "平均 J"],
            [
                ["random", "0.7333", "86.64%", "0.3922", "5.8112", "0.8654"],
                ["round_robin", "0.7332", "86.70%", "0.3926", "5.8119", "0.8641"],
                ["least_load", "0.7300", "86.99%", "0.3787", "5.7881", "0.7958"],
                ["custom", "0.7835", "89.15%", "0.3556", "5.3227", "0.9685"],
            ],
            [3.0, 2.0, 2.0, 2.0, 2.0, 2.0],
        )
        self.p("按 P 比较，custom 在 80/80 组上均不低于三个基准中的最优者，平均 P 比最好的基准高约 0.050；平均完成率高约 2.2 个百分点，平均单位成功成本低约 0.47，平均 Jain 公平指数高约 0.11。这些是公开生成器的独立种子，不是隐藏私有种子；它们不能保证隐藏分数，但说明参数选择不是偶然依赖 seed=42。原始逐组数据见 results/data/seed_validation.csv。")

        self.h1("六、AI 协作与独立验证")
        self.p("本项目使用 DeepSeek Harness 的 AI 编程助手参与任务书与协议阅读、规格/计划草稿、代码初稿、自拟测试、实验脚本、图表和报告初稿。AI 的参与没有替代验证：关键建议和拒绝理由逐条记录在 docs/AI_LOG.md，且每一项重要结论都要求能在本地命令中复现。本报告所引用的公开测试、自拟测试、10 种子仿真和操作台状态均由真实代码运行产生。")
        self.p("典型的采纳与拒绝包括：")
        self.bullet("采纳：tick 应清理所有 deadline ≤ time 的活动任务，而不是只处理触发 tick 的 id；按首次入队序号输出 expire。该决定由公开用例和自拟测试中的多任务同时到期场景验证。")
        self.bullet("拒绝：为 static/random/round_robin/least_load 全部加入“完成后必须早于 deadline”的过滤。公开用例“超时”要求 static 在 delay 超过 deadline 时仍先 start，再由 tick 过期；加入过滤会破坏第 25 项，因此只让 custom 使用期限可行性过滤。")
        self.bullet("采纳：重复注册保留 busy；离线后重新注册从 busy=0 开始。该不变量由 test_reregister_preserves_busy_and_capacity 和公开用例“恢复”验证；若丢失，仿真器会检测到 busy/capacity 不一致。")
        self.bullet("拒绝：按 deadline 对等待队列重排（EDF）。协议要求等待队列按入队顺序，公开用例和快照也依赖这一顺序；本项目只在节点选择上做优化，不改 task 的调度次序。")
        self.bullet("修正：操作台最初构造的事件没有携带 mode，导致界面虽然显示 custom、实际 Switch 按默认 static 执行；API 回归测试发现短期限任务被错误启动，随后在事件队列和发送入口都传播当前策略，截图与操作台行为均在修复后重新验证。")
        self.bullet("采纳并度量：custom 加入历史利用率公平项。10 种子验证显示平均 P 提升 0.011，但成本上升；该代价被保留在 4.3 节的反例讨论中，而不是被隐藏。")
        self.p("验证证据如下：run_public_tests.py 通过 30/30；student_tests 5/5 通过，evidence/pre_implementation_20261221.txt 记录实现前全部失败，evidence/post_implementation.txt 记录实现后通过；种子验证 80/80 组 custom 的 P 不低于最优基准；前端通过 API 测试并产生图 4 的截图；results/run_experiments.py 与 results/plot_results.py 可重新生成图 5–8 和表 6 的数据。受测 student.py 版本为 " + CODE_VERSION + "；完整提交与 PR 链接见报告首页提交信息和老师仓库的开放 PR。")
        self.p("局限也需要说明。自定义权重是在公开生成器的 10 个种子上调的，隐藏私有种子仍可能改变排名；H4 这类热点/容量不足场景下 custom 只能小幅改善；操作台是本地教学演示，使用预置节点，不接入真实网络或模型服务；公平项只有在业务确实关心节点利用率均衡时才划算。后续可以提高自适应权重的做法（例如根据队列长度和剩余时间动态调整公平项），或者在允许的业务场景中以预留容量/更严格的 EDF 换取更高的按时完成率。")

        self.h1("七、结论与改进")
        self.p("本项目完成了一台可运行、可观察、可验证的应用层任务交换机：student.py 在协议约束下实现了注册/发现、容量队列、前驱依赖、超时/取消、故障改路、重复请求与唯一交付，通过了 30 个公开用例和 5 个自拟用例。与直接返回答案不同，交换机的决策依赖当前事件与历史状态；公开测试、自拟测试和多种子实验都从真实的 step()/snapshot() 输出复现。")
        self.p("从数据看，custom 在公开生成器的 8 类 × 10 种子上取得了 0.7835 的平均 P，完成率、时延、成本和公平性四项都优于三个基准；代价是它的公平权重会增加成本，并且在容量不足的热点场景中无法突破物理容量。今后可考虑：按负载与剩余时间自适应调节公平/成本权重；为短期限任务预留快节点；增加随机化和故障注入的属性测试；在 1 CPU、192 MiB 的容器内做更严格的资源基准；把本地操作台升级为事件流推送，接入真实 Agent Card/服务发现。")

        self.h1("参考文献")
        refs = [
            "现代交换原理课程组. AgentSwitch 期末项目任务书（PRD）[Z]. 2026–2027 学年第一学期.",
            "jwentong. final_project: AgentSwitch 课程项目（PROTOCOL.md、SCORING.md、simulator.py、public_cases.py）[EB/OL]. GitHub, 2026. https://github.com/jwentong/final_project.",
            "Jain R, Chiu D M, Hawe W. A Quantitative Measure of Fairness and Discrimination for Resource Allocation in Shared Computer Systems[R]. DEC-TR-301, 1984.",
            "Google Developers. Announcing the Agent2Agent Protocol (A2A)[EB/OL]. 2025. https://developers.googleblog.com/en/a2a-a-new-era-of-agent-interoperability/.",
        ]
        for index, reference in enumerate(refs, 1):
            self.doc.add_paragraph(f"[{index}] {reference}", style="参考文献 CN")

        self.h1("附录 A　复现命令与提交物")
        self.p("以下命令均在仓库根目录执行；plot_results.py 和 make_diagrams.py 需要 matplotlib，核心 student.py 仅依赖标准库和教师 baselines.py。")
        self.code_block([
            "python run_public_tests.py",
            "python -m unittest discover -s student_tests -p \"test_*.py\" -v",
            "python demo.py --group 8 --size 600 --seed 42",
            "python results/run_experiments.py",
            "python results/plot_results.py",
            "python results/validate_seeds.py",
            "python results/ablate_custom.py",
            "python report/make_diagrams.py",
            "python frontend/server.py",
        ])
        self.p("提交物包括 student.py、frontend/、student_tests/、docs/（SPEC.md、PLAN.md、AI_LOG.md、ACCEPTANCE.md）、results/（脚本、原始数据、表格和图）以及 report/REPORT.docx。所有实验的种子、参数和逐组数据在 results/data/ 中；docs/ACCEPTANCE.md 保存验收命令、证据路径和提交编号。")
        self.p("受测 student.py 版本：" + CODE_VERSION + "。GitHub 用户名：SZU-LLL。分支：my-switch。PR 标题按课程要求使用“现代交换期末-刘高荣-2024221283”；正式 PR 链接：" + PR_LINK + "。")
        self.update_fields()

    def save(self):
        self.doc.save(str(OUTPUT))


def main():
    report = Report()
    report.build()
    report.save()
    print("saved", OUTPUT)


if __name__ == "__main__":
    main()
