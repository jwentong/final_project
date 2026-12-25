"""以学校模板生成期末项目报告 report/REPORT.docx。

用法（在 final_project/ 根目录）：
    python report/build_report.py
依赖：python-docx（生成文档）、matplotlib（report/make_diagrams.py 已先生成示意图）。
"""
import csv
import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TEMPLATE = HERE.parents[1] / "REPORT .docx"
OUT = HERE / "REPORT.docx"
ASSETS = HERE / "assets"
FIGS = ROOT / "results" / "figures"
DATA = ROOT / "results" / "data"

DARK = "1F3864"
HEADER_FILL = "DCE6F5"
ALT_FILL = "F5F8FD"

# ---------------------------------------------------------------- 模板准备
doc = Document(str(TEMPLATE))
doc.core_properties.title = "面向 AI Agents 的智能交换网络设计与仿真——AgentSwitch"
doc.core_properties.author = "卢学翔"
doc.core_properties.subject = "现代交换原理期末项目报告"

table0 = doc.tables[0]


def fill_unique_cell(row_idx, cell_idx, text, size=12):
    tc = table0.rows[row_idx].cells[cell_idx]._tc
    for p in list(tc.findall(qn("w:p"))):
        tc.remove(p)
    p = OxmlElement("w:p")
    tc.append(p)
    cell = table0.rows[row_idx].cells[cell_idx]
    para = cell.paragraphs[0]
    run = para.add_run(text)
    run.font.size = Pt(size)
    run.font.name = "Times New Roman"
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "宋体")


fill_unique_cell(1, 1, "2024280318", size=10)
fill_unique_cell(1, 6, "卢学翔", size=10.5)
fill_unique_cell(1, 10, "通信工程 2024 级", size=10.5)

_tc = table0.rows[1].cells[1]._tc
_tcPr = _tc.get_or_add_tcPr()
_mar = OxmlElement("w:tcMar")
for _side in ("left", "right"):
    _el = OxmlElement(f"w:{_side}")
    _el.set(qn("w:w"), "0")
    _el.set(qn("w:type"), "dxa")
    _mar.append(_el)
_tcPr.append(_mar)

# 从第二页起写正文
doc.add_page_break()


# ---------------------------------------------------------------- 排版工具
TOKEN = re.compile(r"(\*\*.+?\*\*|`.+?`)")


def set_run(run, cn="宋体", en="Times New Roman", size=12, bold=False, color=None, italic=False):
    run.font.name = en
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), cn)
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def add_runs(para, text, size=12, cn="宋体", en="Times New Roman", bold=False, color=None, italic=False):
    for part in TOKEN.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) >= 4:
            r = para.add_run(part[2:-2])
            set_run(r, cn=cn, en=en, size=size, bold=True, color=color, italic=italic)
        elif part.startswith("`") and part.endswith("`") and len(part) >= 2:
            r = para.add_run(part[1:-1])
            set_run(r, cn=cn, en="Consolas", size=max(8.5, size - 1.0), bold=bold, color=color, italic=False)
        else:
            r = para.add_run(part)
            set_run(r, cn=cn, en=en, size=size, bold=bold, color=color, italic=italic)


def h1(text):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(14)
    pf.space_after = Pt(6)
    pf.line_spacing = 1.25
    pf.keep_with_next = True
    r = p.add_run(text)
    set_run(r, cn="黑体", en="Times New Roman", size=15, bold=True, color=DARK)
    return p


def h2(text):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(8)
    pf.space_after = Pt(3)
    pf.line_spacing = 1.3
    pf.keep_with_next = True
    r = p.add_run(text)
    set_run(r, cn="黑体", en="Times New Roman", size=12.5, bold=True, color=DARK)
    return p


def body(text, indent=True, size=12, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=0, space_after=0,
         line=1.5, keep=False, left_indent=None, cn="宋体", color=None):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = align
    pf.line_spacing = line
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    if indent:
        pf.first_line_indent = Pt(size * 2)
    if left_indent is not None:
        pf.left_indent = Cm(left_indent)
    if keep:
        pf.keep_with_next = True
    add_runs(p, text, size=size, cn=cn, color=color)
    return p


def caption(text, before=4, after=4, keep=False):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = 1.15
    if keep:
        pf.keep_with_next = True
    add_runs(p, text, size=10.5, bold=True)
    return p


def add_figure(path, width_cm, cap):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.space_before = Pt(6)
    pf.space_after = Pt(2)
    pf.keep_with_next = True
    p.add_run().add_picture(str(path), width=Cm(width_cm))
    caption(cap, before=0, after=8)


def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def set_cell_margins(table, top=40, bottom=40, left=70, right=70):
    tblPr = table._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for key, val in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        el = OxmlElement(f"w:{key}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tblPr.append(mar)


def add_table(headers, rows, widths, cap, font=9, header_font=9, center_cols=None, first_left=False):
    caption(cap, before=8, after=3, keep=True)
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    tblPr = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)
    set_cell_margins(table)

    center_cols = set(center_cols or [])

    def format_row(row, values, is_header=False):
        trPr = row._tr.get_or_add_trPr()
        cant = OxmlElement("w:cantSplit")
        trPr.append(cant)
        if is_header:
            th = OxmlElement("w:tblHeader")
            trPr.append(th)
        for i, val in enumerate(values):
            cell = row.cells[i]
            cell.width = Cm(widths[i])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            pf = p.paragraph_format
            pf.space_before = Pt(0)
            pf.space_after = Pt(0)
            pf.line_spacing = 1.12
            if is_header or i in center_cols or (i == 0 and not first_left):
                pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
            else:
                pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
            add_runs(p, str(val), size=header_font if is_header else font, bold=is_header)
            if is_header:
                shade(cell, HEADER_FILL)

    format_row(table.rows[0], headers, True)
    for ri, values in enumerate(rows):
        row = table.add_row()
        format_row(row, values, False)
        if ri % 2 == 1:
            for cell in row.cells:
                shade(cell, ALT_FILL)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return table


def code_block(lines):
    for i, line in enumerate(lines):
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.line_spacing = 1.05
        pf.left_indent = Cm(0.45)
        pPr = p._p.get_or_add_pPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), "F4F6FA")
        pPr.append(shd)
        r = p.add_run(line if line else " ")
        set_run(r, cn="宋体", en="Consolas", size=9)


def read_csv(name):
    with open(DATA / name, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def formula(text):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf.space_before = Pt(4)
    pf.space_after = Pt(4)
    pf.line_spacing = 1.3
    r = p.add_run(text)
    set_run(r, cn="宋体", en="Cambria Math", size=11.5)
    return p


# ---------------------------------------------------------------- 标题区
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(0)
p.paragraph_format.space_after = Pt(4)
r = p.add_run("面向 AI Agents 的智能交换网络设计与仿真——AgentSwitch")
set_run(r, cn="黑体", size=17, bold=True, color="13294B")

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(0)
p.paragraph_format.space_after = Pt(4)
r = p.add_run("现代交换原理期末项目实验报告")
set_run(r, cn="黑体", size=14, bold=True, color="13294B")

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(2)
p.paragraph_format.space_after = Pt(2)
r = p.add_run("姓名：卢学翔　　学号：2024280318　　专业年级：通信工程 2024 级　　日期：2026 年 12 月")
set_run(r, size=10.5)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(0)
p.paragraph_format.space_after = Pt(8)
r = p.add_run("课程：现代交换原理（课程编号 1302070002）　　主讲教师：童景文")
set_run(r, size=10.5)

# 摘要
p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(4)
p.paragraph_format.space_after = Pt(2)
p.paragraph_format.line_spacing = 1.4
r = p.add_run("摘　要：")
set_run(r, cn="黑体", size=11, bold=True)
r2 = p.add_run(
    "本文设计并实现了一台面向 AI Agents 的应用层交换机 AgentSwitch，把电话交换中的号码分析、信令接续、"
    "话路占用与计费映射为以能力为地址的注册、发现、请求、排队、并发位占用、故障改派和回执去重。交换机以纯事件驱动的"
    "有限状态机实现，通过 30 项公开协议测试和 6 项自拟测试（其中 2 项保留先失败后通过记录）。本文提出综合"
    "瞬时负载、累计利用率、执行时延与单次成本的四项在线选路打分，并配合“到达为主、截止为辅”的等待队列优先度与截止可行性过滤。"
    "在八类仿真场景、每类 10 个随机种子上的平均综合分 P 为 0.7986，高于 random（0.7559）、round_robin（0.7563）与"
    "least_load（0.7520），在 7/8 类场景领先，H4 热点瓶颈场景为反例。四组对照实验显示：高到达率下 custom 的按时完成率"
    "比随机策略高 2.8 个百分点，40 节点时平均服务时延降低约 41%，60% 节点故障时完成率高 0.7 个百分点，H8 单位成功成本低 9.4%。"
    "最后总结了交换机原理映射、协议不变量、算法复杂度与实验局限。"
)
set_run(r2, size=10.5)
p.paragraph_format.line_spacing = 1.35

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(2)
p.paragraph_format.space_after = Pt(8)
p.paragraph_format.line_spacing = 1.35
r = p.add_run("关键词：")
set_run(r, cn="黑体", size=10.5, bold=True)
r2 = p.add_run("应用层交换；AI Agents；能力寻址；任务调度；故障改派；离散事件仿真")
set_run(r2, size=10.5)

# 分隔线
p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(0)
p.paragraph_format.space_after = Pt(4)
pPr = p._p.get_or_add_pPr()
pBdr = OxmlElement("w:pBdr")
bottom = OxmlElement("w:bottom")
bottom.set(qn("w:val"), "single")
bottom.set(qn("w:sz"), "8")
bottom.set(qn("w:space"), "1")
bottom.set(qn("w:color"), "8FAADC")
pBdr.append(bottom)
pPr.append(pBdr)

# ================================================================ 一
h1("一、交换原理比较：从电话交换到任务交换")
body(
    "电话交换要解决的核心问题是：呼叫到达时依据号码找到被叫所在线路，占用一条从主叫到被叫的通路，并在通话结束后释放。"
    "AgentSwitch 面对的问题形式不同——请求方通常只知道任务需要什么能力（例如 `math`），不知道由谁执行——但基本矛盾相同："
    "如何在有限且动态变化的服务资源之间建立映射，并在执行期间保持状态一致、在结束后回收资源。以下从号码分析与选路、"
    "信令与接续、话路占用与释放、话单与计费四个方面比较电话交换概念在任务交换中的对应与差异。"
)

h2("（一）号码分析与选路")
body(
    "电话网中，号码是用户的稳定标识，交换机按被叫号码进行号码分析，在路由表中查到出局中继或目的交换机；号码本身不描述"
    "“谁能完成什么”，路由结果与对端当前忙闲基本无关（遇忙则听忙音或排队）。AgentSwitch 把寻址对象从“号码”改为“能力”："
    "请求携带 `skill`，交换机在注册表中找出所有在线且具备该能力的节点；若请求额外给出 `target`，则退化为按节点 ID 指定"
    "接收方的传统号码寻址。前者是典型的状态相关选路：候选集随节点上下线、并发位占用、累计利用率而变化，选择依据由"
    "`_free_candidates()` 与 `_select()` 在事件到达时在线计算，而不是预先写死在路由表中。能力查询 `discover` 返回所有"
    "匹配的在线节点（包括正忙节点），让请求方先看见“谁存在”，真正的可用性判断留给随后 `request` 的接续阶段。"
)

h2("（二）信令与接续")
body(
    "电路交换依靠占用、应答、拆线等局间信令在交换机之间同步状态，每一次信令都推动呼叫状态机前进一步。AgentSwitch 用"
    "八类事件承担信令角色：`register` 声明节点能力与资源，`discover` 查询候选，`request` 发起任务，`start` 占用执行节点，"
    "`done` 携带完成回执，`tick` 在截止时刻检查超时，`cancel` 取消任务，`offline` 宣告节点下线。交换机对每个事件返回"
    "离散动作（`start`、`result`、`reject`、`expire`、`cancelled`、`found`），动作可被测试逐步断言，这与信令跟踪的思路一致。"
    "与软交换/IMS 的控制承载分离类似：Switch 只做控制决策，模拟节点负责执行；区别在于本系统是单跳任务派发，没有多段中继、"
    "信令协商与承载建立时延，且任务可以在不通知请求方的情况下被自动重试或改派。"
)

h2("（三）话路占用与释放")
body(
    "电路交换以中继时隙为资源单位，呼叫建立后独占到拆线；分组交换则以统计复用共享链路。AgentSwitch 以节点的并发位为"
    "资源单位：每个在线节点有容量 `capacity`，每启动一个任务占用一个并发位（`busy` 加一，并在 `active` 中记录任务到执行"
    "节点的映射），`done`、`tick`、`cancel`、`offline` 都会归还并发位。与电路交换相同的是“先占用、后使用、用完释放”的"
    "基本流程；不同的是占用粒度是任务槽而非带宽，同一节点可被不同任务共享多个并发位，且同一任务可因故障在不同节点上多次"
    "占用（每次均计费）。当所有匹配节点满载时，请求不会立即失败而是进入等待队列，空闲位释放后再派发，这相当于“有匹配即等待、"
    "无匹配即拒绝”的混合制：既不是纯等待制，也不是纯损失制。排队顺序默认按到达序号，custom 策略在不改变快照顺序的前提下"
    "按温和截止优先选择可派发任务，这是任务交换相对电路交换新增的调度自由度。"
)

h2("（四）话单与计费")
body(
    "电话话单按通话时长与费率计费，失败接续通常只产生少量占线成本。AgentSwitch 的“话单”记录每一次 `start` 动作："
    "任务被派发到哪个节点、在哪个时刻、按该节点的单次成本记账；若节点中途下线导致任务改派，第二次派发会再次记账。"
    "例如图 3 的故障路径先派发给 A（¥2），改派给 B（¥5），虽然任务最终只交付一次，总费用却是 ¥7。因此本文用单位成功任务"
    "成本 `C = 全部派发费用 / 按时成功任务数` 衡量经济性：分子包含失败任务和重试产生的费用，只有成功交付才计入分母。"
    "这一口径会惩罚“便宜但经常失败”的节点，也解释了小额 `cost` 权重的作用——成本应作为选路微调项，而不是压倒按时交付的主因。"
)

add_table(
    ["电话交换概念", "AgentSwitch 对应", "实现位置", "关键差异"],
    [
        ["被叫号码与号码分析", "任务能力 skill；可选 target 节点 ID", "`_on_discover`、`_free_candidates`",
         "地址由预先分配变为按能力匹配，候选集合随实时状态变化"],
        ["局间信令（占用/应答/拆线）", "register、discover、request、done、tick、cancel、offline 事件与动作",
         "`Switch.step()` 与各 `_on_*` 处理函数", "事件驱动状态机替代电路信令，动作可被逐步断言"],
        ["中继时隙与话路占用", "节点并发位 capacity / busy 与 active 映射", "`_start`、`_on_done`、`_on_offline`",
         "资源粒度从带宽变为任务槽；一个任务占一个并发位"],
        ["拆线与重拨", "完成、过期、取消、离线时释放并自动续派", "`_dispatch_waiting`",
         "任务由交换机自动改派，无需请求方重拨；改派再次计费"],
        ["话单与费率", "每次 start 记录节点 cost", "`_start`、仿真器独立计费",
         "以单位成功成本衡量，失败与重试费用进入分子"],
    ],
    widths=[3.0, 4.5, 3.9, 4.6],
    cap="表 1　电话交换概念与 AgentSwitch 机制对照",
    font=8.8,
    first_left=False,
)

body(
    "需要明确模型的边界：本系统假定请求方与交换机、交换机与节点之间的消息传递可靠且时延可忽略，节点执行时延为整数秒，"
    "任务不可抢占执行、不可分段迁移；它更接近“应用层软交换 + 任务级负载均衡”，而不是分组转发或传输层协议。正因为剥离了"
    "传播时延与分组丢失，协议行为和实验指标才可完全复现，但结论不能直接外推到真实电信网络。"
)

# ================================================================ 二
h1("二、系统架构与协议设计")
h2("（一）总体架构")
body(
    "系统由请求方、操作台、核心交换机 Switch、模拟服务节点和外围仿真器组成，如图 1 所示。请求方只表达任务需求"
    "（能力、截止时间、可选前驱依赖与目标节点）；操作台 `frontend/server.py` 把界面操作翻译成协议事件，并把"
    "`Switch.step()` 返回的动作与 `Switch.snapshot()` 的状态整理后展示；Switch 内部维护注册表、等待队列、活动会话和"
    "调度器四个部分，通过统一的事件处理入口推进状态；模拟节点按 `capacity`、`delay`、`cost` 执行任务并产生回执。"
    "外围仿真器 `simulator.py` 只负责事件时钟、产生 `tick`/`done`、按派发记录独立计费与统计指标，不参与选路决策，"
    "因此核心逻辑可以被公开测试、操作台和对照实验以同一种方式驱动。"
)
add_figure(ASSETS / "fig_arch.png", 15.8, "图 1　AgentSwitch 系统架构与接口关系")

body(
    "接口保持最小化：`Switch.step(event)` 输入一个事件并返回动作列表（无动作返回空列表），`Switch.snapshot()` 只读地返回"
    "`online`（按 ID 升序的在线节点）、`waiting`（按入队顺序的等待任务）与 `active`（任务到执行节点的映射）。内部任务记录、"
    "累计容量时间等调试信息不出现在快照中，避免状态泄露与测试耦合。"
)

h2("（二）事件处理与动作")
body(
    "表 2 概括了八类事件的触发条件、核心处理与典型动作。所有处理都满足“只依据当前事件与当前状态在线决策”，不读取未来事件、"
    "不缓存测试答案。"
)
add_table(
    ["事件", "核心处理", "典型动作"],
    [
        ["register", "新增或更新节点能力、容量、耗时与成本；已有节点若在线则保留其在执行任务的占用，新容量立即生效", "依据新状态尝试派发等待任务，可能返回 start"],
        ["discover", "按能力（及可选 target）列出在线匹配节点，包含正忙节点", "found（节点 ID 列表）"],
        ["request", "首次受理任务并入队；重复 ID 忽略；无在线匹配或已到/超过截止时刻立即拒绝", "reject；否则尝试派发返回 start"],
        ["done", "回执校验：任务须在执行中且回执执行者等于 active 中的节点；否则忽略", "result 或 expire，随后续派等待任务"],
        ["tick", "截止时刻检查所有 deadline ≤ now 的等待/执行中任务，释放占用并使其过期", "expire 列表，随后续派等待任务"],
        ["cancel", "等待中任务移出队列；执行中任务释放并发位；终态任务忽略", "cancelled，随后续派等待任务"],
        ["offline", "节点下线，清除占用；其执行中任务按原入队序回到等待队列，并立即尝试改派", "对可接替任务返回 start"],
        ["snapshot", "只读返回当前 online / waiting / active，不改变任何状态", "无（返回快照字典）"],
    ],
    widths=[2.1, 8.5, 5.4],
    cap="表 2　协议事件、处理逻辑与动作",
    font=8.8,
)

h2("（三）状态机与协议不变量")
body(
    "每个任务从受理到终止经历 `waiting → running → done / expired / cancelled`，或在受理时直接进入 `rejected`。"
    "交换机在实现中保持以下不变量，它们也是自拟测试与公开测试的主要检查点："
)
body(
    "① **资源一致**：`active` 中每个执行中任务恰好对应一个在线节点，节点 `busy` 等于 `active` 中映射到它的任务数；完成、"
    "过期、取消或离线时先归还占用再续派。② **队列一致**：`waiting` 只含等待态任务，按任务到达序号排列；custom 在派发时"
    "对队列排序，但不改变 `waiting` 的顺序。③ **依赖一致**：任务所有前驱都在 `completed` 集合中才可启动；前驱失败则后继"
    "留在队列直至过期。④ **严格截止**：只有完成时刻严格早于 `deadline` 才返回 `result`；同一时刻先处理到期事件 `tick`，"
    "再处理完成 `done`，最后处理其他输入，因此“完成时刻等于截止时刻”判为过期。⑤ **唯一交付**：重复 `request` 不重复派发；"
    "改派后旧执行者的回执因执行者不匹配而被忽略；每个任务最多返回一次 `result`。⑥ **离线改派保序**：节点下线后，其任务"
    "按原到达序号插回等待队列，再参与调度，避免被后到任务插队。"
)
body(
    "这些不变量把电话交换中“信令顺序、资源占用与释放、话单一致性”的工程要求转成了可自动验证的命题。例如，若某节点被重复"
    "注册且容量缩小，交换机保留已有占用，仅在忙碌数低于新容量时才派发新任务；若等待任务的前驱尚未全部成功，则跳过该任务"
    "而不是阻塞整个队列。"
)

h2("（四）成功路径时序")
body(
    "图 2 给出单次任务交换的成功路径：时刻 1，请求方发出 T1（math，截止 10），Switch 查注册表发现 A、B 均匹配且 A 空闲，"
    "占用 A 的一个并发位并返回 `start T1→A`；时刻 3 仅产生快照查询，状态不变；时刻 5 节点 A 返回 `done`，交换机核对执行者"
    "与完成时刻（5 < 10）后接受回执，释放并发位，向请求方返回唯一一次 `result T1`。整个过程费用只计一次（A 的单次成本 ¥2）。"
    "若此时有等待任务，`_dispatch_waiting` 会在同一事件内继续返回 `start` 动作，使释放与再占用在一次响应中完成。"
)
add_figure(ASSETS / "fig_seq_success.png", 15.2, "图 2　成功路径时序：T1 在第 5 秒由节点 A 交付")

h2("（五）故障恢复时序")
body(
    "图 3 是任务书给出的故障场景：时刻 1，T1 被派发给 A；时刻 3，A 下线，Switch 将其标记离线、清除占用，T1 按原入队序"
    "回到等待队列并立即改派给空闲的 B，返回 `start T1→B`；时刻 5，A 的旧回执到达，但当前执行者是 B，交换机返回空列表"
    "将其忽略；时刻 7，B 的回执到达并满足 7 < 10，Switch 返回 `result T1`，交付恰好一次。故障路径共派发两次，费用为"
    "A 的 ¥2 加 B 的 ¥5 共 ¥7，全部进入单位成功成本；这正是“话单与计费”在故障场景中的体现。改派保留了 T1 在队列中的"
    "原始次序，使同一节点故障时多个任务按原到达顺序被重新安排。"
)
add_figure(ASSETS / "fig_seq_failure.png", 15.6, "图 3　故障恢复时序：A 下线后改派 B，旧回执被忽略且只交付一次")

h2("（六）操作台与可视化验证")
body(
    "`frontend/server.py` 使用标准库 `ThreadingHTTPServer` 实现本地网页操作台：界面操作以 `POST /api/action` 提交"
    "（`reset`、`register`、`toggle`、`request`、`cancel`、`discover`、`advance`、`set_mode`、`demo_tasks`），响应中直接"
    "返回最新状态；自动运行或轮询时以 `GET /api/state` 读取。后端维护轻量事件堆：`start` 按节点 `delay` 安排 `done`，"
    "`request` 按 `deadline` 安排 `tick`，并在同一时刻按“到期—完成—其他”的优先级弹出，确保操作台看到的过程与仿真器一致。"
    "拓扑、动态路径、排队位置、负载与结果全部来自真实 Switch 的 `step()` 动作和 `snapshot()`，没有前端模拟数据。"
    "在验证测试中，点击“注入演示任务”会提交四个任务并下线 A，界面显示 T1 从 A 改派到 B；继续推进到 t=10，四个任务全部"
    "完成，历史路径记录 T1 为 A→B。开发过程中正是这一验证暴露了前端本地任务状态与 Switch 快照不一致的问题（详见第五节）。"
)

# ================================================================ 三
h1("三、自主选路算法设计")
h2("（一）问题定义与设计目标")
body(
    "在时刻 `t`，对截止时刻为 `d`、所需能力为 `s`、可选目标为 `r` 的任务，可派发候选集为：在线、能力匹配（若给定 `r` 则"
    "节点必须等于 `r`）、且 `busy < capacity` 的节点集合 `C(t)`。算法的目标不是单步贪心最短，而是在隐藏评测的综合分"
    "`P = 0.40R + 0.25(1−L) + R[0.20·min(1, 4/C) + 0.15J]` 上取得较高均值：既要提高按时完成率 `R`、降低归一化时延 `L`，"
    "又要控制单位成功成本 `C` 并保持同能力节点间利用率均衡（Jain 指数 `J`）。这四个分量彼此牵制：只挑最快节点会使热点"
    "拥塞并推高局部利用率，只挑便宜节点会延长时延甚至错过截止，因此需要在线打分折中。"
)

h2("（二）选路依据与参数")
body(
    "对每个可行候选节点 `j`，记其单次执行耗时为 `δ_j`（秒）、容量为 `c_j`、当前占用为 `b_j`、单次成本为 `κ_j`、"
    "自注册以来累计容量时间为 `C_j`、累计占用时间为 `U_j`。任务剩余时间 `remain = d − t`，利用率 `u_j = U_j / C_j`"
    "（`C_j = 0` 时取 0）。custom 按下式计算分数并取最小者，同分再比耗时小、节点 ID 小："
)
formula("score(j) = 1.00·(δ_j / remain) + 0.20·((b_j + 1) / c_j) + 18.00·(U_j / C_j) + 0.50·(κ_j / 10)")
body(
    "只有满足 `t + δ_j < d` 的候选才进入打分；若没有候选可行，任务返回 `None` 留在队列，避免把并发位花在必然过期的任务上。"
    "四项的物理意义分别是：① **时延紧迫度** `δ_j/remain`：按剩余允许时长归一化，越紧急的任务对耗时越敏感；② **瞬时负载** "
    "`(b_j+1)/c_j`：计入本任务后的占用比例，防止把任务堆到即将满载的节点；③ **累计利用率** `U_j/C_j`：刻画节点自上线以来"
    "被使用的历史，主导长程均衡，避免反复偏向同一节点；④ **成本** `κ_j/10`：小权重微调，偏向便宜节点。"
    "参数取值如表 3 所示。初版权重曾取 `latency=1.0, load=0.6, util=0.8, cost=0.08`，在多种子网格扫描中综合分明显低于"
    "现取值（见 AI_LOG 第 3 条）；最终取 `util=18.0` 是因为归一化利用率在 [0,1] 内变化，需要较大系数才能让“历史均衡”"
    "与 0–1 量级的时延、负载项可比；`cost` 系数保持较小，避免为省钱牺牲截止。"
)

add_table(
    ["参数", "取值", "作用与取值依据"],
    [
        ["w_lat（时延紧迫度权重）", "1.00", "δ_j/remain 已在 [0,1]，权重 1 使其成为基础项；越临近截止，耗时差异被放大"],
        ["w_load（瞬时负载权重）", "0.20", "与累计利用率信息部分重叠，仅作轻微修正，过大会使调度近视"],
        ["w_util（累计利用率权重）", "18.00", "主导项：在 [0,1] 的利用率上乘以 18，形成长程均衡，避免热点与重复偏置"],
        ["w_cost（成本权重）", "0.50", "κ/10 范围 0–1，权重 0.5 仅作微调；过高会导致选择慢而便宜的节点并错过截止"],
        ["β（等待队列截止倾斜）", "0.20", "优先度 = β·deadline + (1−β)·arrival，β=0 为纯先到先得，β=1 为纯 EDF；0.2 温和偏向早截止任务"],
        ["可行性过滤", "now + delay < deadline", "严格小于保证结果按时；不满足的候选不启动，任务留队由 tick 收敛"],
    ],
    widths=[3.6, 3.0, 9.4],
    cap="表 3　custom 策略的主要参数",
    font=8.8,
    first_left=True,
)

h2("（三）伪代码")
body(
    "算法 1 为选路过程，算法 2 为等待队列的派发过程。二者均只依赖当前时刻与当前快照，不含随机性，因此同一输入必得同一输出，"
    "便于公开测试逐动作断言。"
)
caption("算法 1　custom 策略的单任务选路", before=6, after=2, keep=True)
code_block([
    "输入: task (skill, deadline, arrival, deps, target), 节点表 nodes, 当前时刻 now",
    "输出: 选中节点 j 或 NONE",
    " 1  remain ← task.deadline − now",
    " 2  if remain ≤ 0 then return NONE",
    " 3  C ← { n | n.online、能力匹配、target 匹配、n.busy < n.capacity }",
    " 4  best ← NONE; best_key ← (+∞, +∞, \"\")",
    " 5  for each n in C do",
    " 6      if n.delay ≥ remain then continue          // 可行性：now + delay < deadline",
    " 7      util ← 0 if n.cum_cap = 0 else n.cum_use / n.cum_cap",
    " 8      inst ← (n.busy + 1) / n.capacity",
    " 9      key ← (w_lat·n.delay/remain + w_load·inst + w_util·util + w_cost·n.cost/10,",
    "10               n.delay, n.id)",
    "11      if key < best_key then best_key ← key; best ← n",
    "12  return best",
])
caption("算法 2　等待队列派发（custom 与基线共用框架）", before=6, after=2, keep=True)
code_block([
    "输入: waiting（按到达序号）, now, fresh_id（本次新到任务，可为空）",
    "输出: 动作列表 actions",
    " 1  if mode = custom then",
    " 2      order ← sort(waiting, key = β·deadline + (1−β)·arrival, 次序键 seq)",
    " 3  else order ← waiting                      // 基线严格先到先服务",
    " 4  actions ← []",
    " 5  for each tid in order do",
    " 6      task ← tasks[tid]",
    " 7      if task.status ≠ waiting then continue",
    " 8      if 存在 dep ∈ task.deps 使 dep ∉ completed then 保留 tid; continue",
    " 9      if now ≥ task.deadline then 保留 tid; continue",
    "10      n ← select(task, free_candidates(task), now)",
    "11      if n = NONE then 保留 tid; continue",
    "12      actions.append(start(tid, n)); task.status ← running",
    "13  waiting ← 仅保留仍为 waiting 的任务（保持原入队序）",
    "14  return actions",
])

h2("（四）复杂度分析")
body(
    "设节点数为 `N`，等待队列长度为 `W`，已受理任务总数为 `T`。一次派发中，custom 对等待队列排序耗时 `O(W log W)`；"
    "对每个等待任务，构造候选集并打分需扫描全部节点，耗时 `O(N)`，最坏 `O(W·N)`。因此一次派发的最坏复杂度为 "
    "`O(W log W + W·N) ⊆ O(W(N + log W))`。在队列为空且只有一个新请求的常见情形，`W = 1`，退化为 `O(N)`。"
    "`register`、`discover`、`offline` 等单事件为 `O(N)`；`snapshot` 为 `O(N + W)`；空间上每个任务与节点各保存常数条"
    "记录，总空间 `O(N + T)`。在公开与仿真规模（`N ≤ 100`，`T ≤ 2000`）下，最坏操作数约 `2×10^5` 量级，单次响应远低于"
    "4 秒限制；即使 `W` 达到数百，排序与扫描仍为毫秒级。"
)

h2("（五）反例与表现较差的场景")
body(
    "**构造反例**：设只有 A、B 两个空闲节点，均支持 math、容量均为 1，任务剩余时间 `remain = 10`。A 耗时 1 秒、单次成本 10，"
    "历史利用率 `u_A = 0.6`；B 耗时 8 秒、单次成本 1，历史利用率 `u_B = 0`。两者都满足 `now + delay < deadline`。"
    "打分得 A：`1.0×(1/10) + 0.2×1 + 18×0.6 + 0.5×(10/10) = 0.1 + 0.2 + 10.8 + 0.5 = 11.6`；B："
    "`1.0×(8/10) + 0.2×1 + 0 + 0.5×(1/10) = 0.8 + 0.2 + 0.05 = 1.05`。算法选择 B，交付时延从 1 秒增至 8 秒，"
    "归一化时延从 0.1 恶化到 0.8；若期间有新任务到达，A 将空闲而新任务只能排在 B 之后。问题根源是 `w_util=18` 使历史"
    "利用率压过了当前空闲状态与执行耗时——节点 A 虽然历史上忙，但此刻同样空闲，惩罚其历史占用并不合理。改进方向是把"
    "历史利用率改为指数滑动平均、或设置“当前空闲时利用率项减半”的条件，使打分更贴近未来而非过去。"
)
body(
    "**实测较差场景 H4（热点）**：20 节点、400 请求、资源高度集中于某类能力时，custom 的按时完成率为 45.22%，"
    "反而略高于 least_load 的 44.28%，但其归一化时延 0.8074 高于 least_load 的 0.7719，导致综合分 `P=0.3476` 低于"
    "least_load 的 0.3501（也是八类场景中唯一落后的一类）。原因是严重瓶颈下所有可行节点都接近满载，利用率项的区分度"
    "退化，而 custom 为了完成更多任务启动了一些耗时很长、接近截止线的任务，拉高了整体归一化时延；这提醒我们，"
    "“完成率更高”并不必然带来“综合分更高”，算法需要在“做更多但更慢”与“做少一点但更快”之间按评测目标权衡。"
    "图 5 的 5 节点小规模场景也显示 custom 的 P（0.5578）略低于基线（0.5584），此时每个能力只有单一候选节点，"
    "打分没有选择空间，可行性过滤反而带来额外等待。"
)

# ================================================================ 四
h1("四、对照实验与结果分析")
h2("（一）实验设计、指标与可复现性")
body(
    "全部实验由 `results/run_experiments.py` 生成，固定业务输入、随机种子与节点池后，同一串事件依次驱动四种策略。"
    "实验设计如表 4 所示：实验 1–4 对应任务书要求的四张图；实验 5 为补充的泛化检验，直接按隐藏评测的八类场景各取 10 个"
    "种子计算综合分 P，用以后验检查 custom 是否只为公开场景过拟合。原始逐种子指标保存在 `results/data/*.json`，按数据点"
    "聚合的均值表保存在同名 CSV，图为 200 dpi PNG。"
)
add_table(
    ["实验", "变量与固定条件", "种子数", "数据与图"],
    [
        ["1 到达率", "到达率 0.5–28 请求/秒共 11 档；30 节点、500 请求、允许时长 12–60 秒；缩放到达时间并同步平移截止时刻以保持允许时长", "3", "exp1_arrival_rate.*；fig1"],
        ["2 节点数", "节点数 5–40 共 9 档；600 请求、到达率 4/秒、允许时长 12–60 秒；从 40 节点池截取前 n 个", "3", "exp2_node_count.*；fig2"],
        ["3 故障比例", "永久下线比例 0–70% 共 8 档（0–14 个节点），在 t=40 秒下线；20 节点、600 请求、到达率 5/秒", "3", "exp3_failure_ratio.*；fig3"],
        ["4 策略成本", "H8 混合业务，40 节点、600 请求；直接比较四种策略的单位成功成本", "1（42）", "exp4_strategy_cost.*；fig4"],
        ["5 泛化检验", "H1–H8 八类场景，每类取 10 个种子（42、7、101、202、303、404、505、606、707、808）计算 P", "10", "exp5_eight_groups.*；fig5"],
    ],
    widths=[2.0, 8.0, 1.8, 4.2],
    cap="表 4　对照实验设计与数据文件",
    font=8.6,
    first_left=False,
)
body(
    "指标口径与 `SCORING.md` 一致：`R` 为按时成功任务数除以总请求数；`L` 为全部请求的归一化时延均值（成功任务按"
    "“耗时 ÷ 允许时长”计，其余记 1）；`C` 为全部派发费用除以按时成功数（含失败与重试）；`J` 为各能力组内节点利用率的"
    "Jain 指数均值，利用率 = 占用并发位时间 ÷ 在线容量时间；"
    "`P = 0.40R + 0.25(1−L) + R[0.20·min(1, 4/C) + 0.15J]`。另外，图 5 的平均服务时延只统计成功任务从到达到交付的"
    "秒数，它与归一化时延 `L` 不同，后者会把未成功请求记为 1 并统一缩放，因此分析时需同时报告成功率，避免“时延下降"
    "仅仅因为拒绝了更多任务”的误判。"
)

h2("（二）实验 1：到达率对按时完成率的影响")
body(
    "图 4 与表 5 给出不同到达率下四种策略的按时完成率。低负载时（实际到达率 0.49 请求/秒）四种策略完成率都在 99.87%"
    "以上，但 custom 的归一化时延 0.128 明显低于 random 的 0.214，单位成功成本 5.609 也低于 6.20，综合分 0.899 对 0.831，"
    "说明在资源充裕时也能通过挑选低耗时、低利用节点获得收益。随着到达率升高，队列变长、候选节点变少，四条曲线均下降，"
    "但 custom 的下降斜率更小：实际到达率约 15.59 请求/秒时 custom 完成率 97.87%，random 为 96.13%；19.45 请求/秒时为"
    "96.73% 对 94.47%；27.24 请求/秒时仍保持 95.73%，random 已降到 92.93%，相差 2.80 个百分点。高负载下 custom 的归一化"
    "时延（0.3267 对 0.3326）和成本（5.995 对 6.029）也更低，综合分 0.826 对 0.803。原因在于累计利用率项把新增负载导向"
    "历史上较闲的节点，避免个别节点形成排队热点；截止可行性过滤则放弃了必然过期的任务，减少无效占用与费用。"
)
add_figure(FIGS / "fig1_arrival_rate_completion.png", 14.8, "图 4　到达率对按时完成率的影响（30 节点、500 请求、3 种子均值）")
exp1 = read_csv("exp1_arrival_rate.csv")
targets = [0.5, 4, 8, 12, 16, 20, 28]
by_point = {}
for row in exp1:
    by_point.setdefault(float(row["target_rate"]), {})[row["mode"]] = row
rows = []
for t in targets:
    d = by_point[t]
    actual = float(next(iter(d.values()))["actual_rate"])
    rows.append([
        f"{actual:.2f}",
        f"{float(d['random']['completion_rate']) * 100:.2f}",
        f"{float(d['round_robin']['completion_rate']) * 100:.2f}",
        f"{float(d['least_load']['completion_rate']) * 100:.2f}",
        f"{float(d['custom']['completion_rate']) * 100:.2f}",
    ])
add_table(
    ["实际到达率（请求/秒）", "random", "round_robin", "least_load", "custom"],
    rows,
    widths=[4.0, 3.0, 3.0, 3.0, 3.0],
    cap="表 5　不同到达率下的按时完成率（%，3 种子均值）",
    font=8.8,
)

h2("（三）实验 2：节点数对平均服务时延的影响")
body(
    "图 5 同时画出平均服务时延与按时完成率。节点数为 5 时，每个能力恰好只能由一个固定节点提供（5 个节点各有一种能力），"
    "三种基线退化为同一条曲线：平均时延约 19.39 秒、完成率 66.94%、P=0.5584；custom 因可行性过滤跳过少数必然超时任务，"
    "完成率略升到 67.28%，但平均时延升到 20.53 秒，综合分 0.5578，略低于基线。当节点数增加到 6 个以上，同一能力出现多个"
    "候选节点，custom 的优势开始显现并随规模扩大：10 节点时完成率 88.33% 对 random 的 87.72%，P 0.7732 对 0.7630；"
    "20 节点时平均时延 6.22 秒对 random 的 7.23 秒，归一化时延 0.200 对 0.246，P 0.8924 对 0.8554；30 节点时平均时延"
    "4.48 秒对 random 的 6.26 秒，P 0.9326 对 0.8687；40 节点时平均时延 3.63 秒对 random 的 6.17 秒（降低约 41%），"
    "成本 4.313 对 5.227，完成率两者均接近或达到 100%，P 0.9509 对 0.8616。"
)
body(
    "这里必须检查“时延下降是否因为拒绝了更多难任务”。数据显示并非如此：在 10–40 节点范围，custom 的按时完成率均不低于"
    "三种基线（40 节点均为 100%，10 节点高 0.6 个百分点），说明时延改善来自把任务分配到更空闲、更快的节点，而不是把难任务"
    "排除在统计之外。5 节点的例外也说明了一个边界：当每个能力只有唯一候选时，选路算法没有自由度，强行做截止可行性判断"
    "反而使部分本可在截止前完成的长任务被延后；此时瓶颈在总容量而非调度顺序。"
)
add_figure(FIGS / "fig2_node_count_latency.png", 14.8, "图 5　节点数对平均服务时延与按时完成率的影响（600 请求、4 请求/秒、3 种子均值）")

h2("（四）实验 3：故障节点比例对完成率的影响")
body(
    "图 6 固定 600 个请求、20 个节点与到达率 5 请求/秒，仅在 t=40 秒时让不同数量的节点永久下线。无故障时 custom 完成率"
    "97.22%、P=0.8815（least_load 为 0.8632）；10% 节点（2 个）下线时 custom 完成率 96.56%、P=0.8745；30%（6 个）时为"
    "94.61%、0.8506；60%（12 个）时仍有 85.94%，比 random 的 85.28% 高 0.7 个百分点，P 0.7695 对 0.7489；70%（14 个）时"
    "为 72.44% 对 71.61%，P 0.6463 对 0.6279。改派带来的相对优势随故障比例增加而保持稳定（完成率高约 0.2–0.9 个百分点，"
    "P 高约 1.8–2.1 个百分点），但绝对完成率在 60% 以后出现明显跳水，因为剩余容量已不足以接纳全部请求，任何调度都无法"
    "凭空增加服务能力。"
)
body(
    "需要说明的是，本实验并没有单独运行“关闭改派”的对照组，因此完成率差值反映的是 custom 选路与改派机制共同作用下的"
    "相对优势，不能把全部差值直接归因为“被改派挽回的任务数”。故障场景中更明显的差异在公平性与综合指标：70% 故障时 custom"
    "的 Jain 指数为 0.939，明显高于 random 的 0.879，说明把下线节点的任务按序转移到低利用节点既减少了重复偏置，也避免了"
    "某些节点被连续压满；同时单位成本 5.448 低于 random 的 5.609，因为成功数更多、单次派发更省。"
)
add_figure(FIGS / "fig3_failure_ratio_completion.png", 14.8, "图 6　故障节点比例对完成率的影响（20 节点、600 请求、t=40 下线、3 种子均值）")

h2("（五）实验 4：路由策略对单位成功任务成本的影响")
body(
    "图 7 在 H8 混合业务（40 节点、600 请求、种子 42）上比较四种策略。custom 完成 592 个任务，单位成功成本 5.034；"
    "random 完成 575 个，成本 5.553；round_robin 完成 573 个，成本 5.579；least_load 完成 576 个，成本 5.257。"
    "以总费用 = 单位成功成本 × 成功数估算，random 共花费约 3193 个费用单位，而 custom 约 2980，节省约 6.7%；"
    "折算到每个成功任务，random 比 custom 高约 10.3%（custom 低约 9.4%）。失败与重试的代价由此直观可见：custom 不仅"
    "减少了失败带来的无效派发，还在 `cost` 项上轻微偏向低成本节点，并通过利用率均衡减少反复重试；两者的共同作用使"
    "单位成功成本最低。least_load 虽然完成率接近 random，但偏好低占用节点时未考虑成本，单位成本比 custom 高 4.2%。"
)
add_figure(FIGS / "fig4_strategy_unit_cost.png", 14.6, "图 7　各策略单位成功任务成本（H8 混合业务、40 节点、600 请求、种子 42）")

h2("（六）补充实验：八类场景的综合分泛化检验")
body(
    "为检验 custom 不是仅对公开样例过拟合，实验 5 按隐藏评测的场景定义（H1 常规、H2 大规模、H3 突发、H4 热点、H5 异构高负载、"
    "H6 随机离线与恢复、H7 并行汇合、H8 混合）各运行 10 个种子，按同一 P 公式计算每类均值，结果见图 8 与表 6。"
    "custom 的八类平均 P 为 0.7986，比 random（0.7559）高 4.27 个百分点，比 round_robin（0.7563）高 4.23 个百分点，"
    "比 least_load（0.7520）高 4.66 个百分点；在 H1、H2、H3、H5、H6、H7、H8 共 7 类领先，领先幅度 2.1–6.6 个百分点，"
    "其中 H5（异构高负载）与 H7（并行汇合）提升最大。"
)
add_figure(FIGS / "fig5_p_score_by_group.png", 14.8, "图 8　八类场景下四种策略的综合性能分 P（每类 10 个种子均值）")
exp5 = read_csv("exp5_eight_groups.csv")
names = {"1": "H1 常规", "2": "H2 大规模", "3": "H3 突发", "4": "H4 热点",
         "5": "H5 异构高负载", "6": "H6 离线与恢复", "7": "H7 并行汇合", "8": "H8 混合"}
p_rows = []
for g in [str(i) for i in range(1, 9)]:
    d = {r["mode"]: float(r["P"]) for r in exp5 if r["group"] == g}
    best_base = max(d["random"], d["round_robin"], d["least_load"])
    diff = d["custom"] - best_base
    p_rows.append([
        names[g], f"{d['random']:.4f}", f"{d['round_robin']:.4f}", f"{d['least_load']:.4f}",
        f"{d['custom']:.4f}", f"{diff:+.4f}",
    ])
add_table(
    ["场景", "random", "round_robin", "least_load", "custom", "相对最强基线"],
    p_rows,
    widths=[2.9, 2.4, 2.7, 2.5, 2.4, 3.1],
    cap="表 6　八类场景 10 种子平均综合分 P",
    font=8.6,
)
body(
    "唯一例外是 H4 热点（custom 0.3476 对 least_load 0.3501，低 0.0025）。该场景 20 节点、400 请求且业务集中于少数"
    "能力，custom 的完成率 45.22% 高于 least_load 的 44.28%，但归一化时延 0.8074 差于 0.7719，说明它在资源严重不足时"
    "完成了更多“擦线”任务却拖慢了整体时延——与第三节构造的反例一致。H6（离线与恢复）上 custom 的领先（0.8985 对最强"
    "基线 0.8550）与它利用空闲节点、避免重复派发到故障前热点节点的行为一致；H5/H7 业务异构、候选多样，利用率均衡与可行性"
    "过滤的收益最大。综合来看，custom 的权重在公开八类场景上调优，仍存在对私有种子与场景分布的过拟合风险；但在 80 组"
    "不同种子与场景上的均值优势不是单点偶然，说明“累计利用率均衡 + 截止可行性”这一结构性思想本身具有泛化性。"
)

h2("（七）实验局限")
body(
    "第一，实验 1–3 每点仅 3 个种子，实验 4 仅 1 个种子，未给出置信区间与显著性检验，结论应理解为趋势而非精确估计；"
    "第二，请求按独立指数分布到达，未考虑突发相关、重尾或请求间依赖（除 H7 的显式依赖外），与真实业务仍有差距；"
    "第三，权重与参数是在公开场景上网格搜索得到，存在过拟合风险，虽然实验 5 用八类场景多随机种子做了后验检验，但调参与"
    "检验使用了相同的场景族；第四，故障实验缺少“关闭改派”的对照，无法分离改派机制与选路策略各自的贡献；第五，所有"
    "费用均为仿真器的抽象单位，不代表真实货币成本。"
)

# ================================================================ 五
h1("五、AI 协作过程与独立验证")
h2("（一）协作方式与原则")
body(
    "本项目使用 WorkBuddy（对话式编码助手）辅助需求梳理、代码草拟、测试设计与实验脚本编写。协作遵循三条原则："
    "先由本人研读 `PROTOCOL.md`、`public_cases.py` 与任务书写出规格和计划，再让 AI 实现；对 AI 的每条关键建议记录"
    "采纳、部分采纳或拒绝的理由，并给出运行验证与提交编号；AI 不读取任何隐藏评测文件，所有代码只使用 Python 标准库与"
    "教师提供的 `baselines.py`，所有决策依据当前事件在线做出。表 7 摘录主要协作记录，完整表格见 `docs/AI_LOG.md`。"
)
add_table(
    ["问题与提示词摘要", "AI 建议", "采纳或拒绝及修正", "验证与提交"],
    [
        ["先写规格：输出 SPEC 与 PLAN，覆盖事件、状态、动作、验收",
         "列出事件/状态机/验收清单；建议快照同时暴露内部任务全状态",
         "采纳规格清单并逐条对照 public_cases 校正字段；拒绝对快照加字段，保持三个字段",
         "无字段错误；公开测试 30/30；aa64a76"],
        ["custom 选路权重如何取",
         "线性加权；初版 w=(1.0, 0.6, 0.8, 0.08)",
         "部分采纳：保留公式，经多种子网格扫描改为 (1.0, 0.2, 18.0, 0.5)",
         "exp5 十种子下 7/8 类领先；75c55d1"],
        ["等待队列是否纯 EDF",
         "按 deadline 升序派发",
         "部分采纳：纯 EDF 会饿死早到任务，改为 β=0.2 的 deadline+arrival 加权，快照顺序不变",
         "自拟测试通过；75c55d1"],
        ["到达即派发是否启动必然过期任务",
         "初版未过滤 now+delay≥deadline",
         "拒绝：加入可行性过滤，必然过期任务留队由 tick 收敛",
         "自测 2/6 失败→修复后 6/6；fd69e9a→75c55d1"],
        ["网页操作台任务状态从何而来",
         "前端根据动作自行维护任务状态",
         "拒绝：演示中 T1 残留 running@A 与快照不符；改为每次事件后用 snapshot 对账",
         "demo 后 waiting=[T1]；t=10 四个完成、T1 路径 A→B；2962944"],
        ["对照实验取多少种子",
         "每点单种子、四张图即可",
         "部分采纳：四张图保留，拒绝单种子；实验 1/3 取 3 种子，泛化检验 8 类×10 种子，并补 H4 反例",
         "结果可复现；2962944"],
    ],
    widths=[3.4, 3.9, 5.3, 3.4],
    cap="表 7　AI 协作记录摘录",
    font=8.3,
    first_left=True,
)

h2("（二）先失败后通过的真实记录")
body(
    "自拟测试共 6 项，放在 `student_tests/test_switch.py`，覆盖取消释放续派、离线保序与旧回执忽略、重复注册保留占用、"
    "同刻到期优先、custom 温和截止优先、custom 可行性过滤。为保留真实过程，先在初始实现（提交 `f72fd4b`）上运行这 6 项，"
    "得到 2 项失败、退出码 1，输出保存为 `docs/evidence/run_tests_fail.txt` 并随测试一起提交为 `fd69e9a`："
)
body(
    "① `test_custom_prefers_urgent_waiting_task` 期望在任务 x 完成释放节点后先派发截止更早的 z，实际顺序为"
    "`[['result','x'], ['start','y','A']]`，期望 `[['result','x'], ['start','z','A']]`——原因是 custom 当时仍按先到先服务"
    "扫描等待队列。② `test_custom_skips_dispatch_that_cannot_finish_before_deadline` 中节点耗时 5 秒、任务截止 3 秒，"
    "期望 `request` 返回 `[]` 并留在队列等待过期，实际返回 `[['start','x','A']]`——原因是尚未做截止可行性过滤。"
    "随后在提交 `75c55d1` 中加入 `β=0.2` 的等待优先度与 `now+delay<deadline` 过滤，重跑 6 项全部 `ok`（耗时 0.001 秒、"
    "退出码 0，见 `docs/evidence/run_tests_pass.txt`）。失败与通过两份日志未经修改，提交历史中 `fd69e9a` 在前、`75c55d1` "
    "在后，可逐行复核。"
)

h2("（三）独立验证证据")
body(
    "除自拟测试外，完成以下独立验证并留存输出：① 公开测试：运行 `python run_public_tests.py`，30 项全部 PASS，"
    "基础功能 50.00/50，输出存于 `docs/evidence/run_public_tests.txt`；② 自拟测试：修复前后两组日志与退出码如上；"
    "③ 操作台真实驱动验证：通过 `POST /api/action` 执行 `reset → demo_tasks → advance 10`，核对 demo 后"
    "`waiting=[T1]`、`active={T2:B, T3:C, T4:D}`，推进到 t=10 后四个任务全部完成且 T1 路径为 A→B；该验证发现并修正了"
    "操作台本地状态残留问题（提交 `2962944`）；④ 实验复现：从头运行 `results/run_experiments.py`，生成与仓库一致的 CSV、"
    "JSON 与 PNG；⑤ 交付前检查：在干净目录按 README 命令启动操作台并访问页面，确认拓扑、路径、队列与指标正常渲染。"
    "本报告中的全部实测数字均来自仓库内保存的 CSV/JSON，可由脚本重新计算。"
)

h2("（四）受测代码版本与提交历史")
body(
    "核心代码 `student.py` 在提交 `75c55d1` 后未再改动；后续提交只增加实验、操作台与文档，因此受测版本为 `415bdfb`"
    "（其 `student.py` 与 `75c55d1` 相同）。全部提交均在个人仓库的 `my-switch` 分支，目标分支为教师仓库 `jwentong/final_project` 的 `main`。"
)
add_table(
    ["提交", "内容", "验证说明"],
    [
        ["aa64a76", "编写 docs/SPEC.md、docs/PLAN.md", "逐条对照协议与公开用例字段"],
        ["f72fd4b", "实现 student.py：注册、发现、请求、排队、依赖、故障改路、超时", "公开测试 30/30"],
        ["fd69e9a", "添加 6 项自拟测试与首次失败日志", "6 项中 2 项失败，退出码 1"],
        ["75c55d1", "custom 加入 β=0.2 等待优先度与截止可行性过滤", "自拟测试 6/6 通过；公开测试 30/30"],
        ["2962944", "添加实验脚本、原始数据、五张图与网页操作台；修复操作台状态对账", "实验可复现；操作台演示改路正确"],
        ["415bdfb", "完善 AI_LOG、ACCEPTANCE、student_tests/README 与 report/REPORT.docx，统一实验图标题", "报告与证据路径一致；PR #19 头提交"],
    ],
    widths=[2.0, 8.4, 5.6],
    cap="表 8　主要提交与验证对应关系",
    font=8.6,
    first_left=False,
)

# ================================================================ 六
h1("六、结论与交付")
body(
    "本文把电话交换的号码分析、信令接续、话路占用与计费映射为以能力为地址的任务交换协议，实现了状态机、三种基线策略"
    "与自研 custom 策略，并通过统一事件接口接入仿真器、公开测试与本地网页操作台。协议实现通过全部 30 项公开测试与 6 项"
    "自拟测试，其中两项自拟测试保留了“先失败、修复后通过”的完整日志与提交证据。custom 以“累计利用率均衡为主、时延紧迫度"
    "与瞬时负载为辅、成本微调”的打分，加上温和截止优先与可行性过滤，在八类场景 10 种子平均综合分达到 0.7986，较最强"
    "基线高约 0.04，且在到达率、节点规模、故障比例与单位成本四组对照实验中均给出可复算的优势与边界条件。"
)
body(
    "工作仍有改进空间：可把历史利用率改为指数滑动平均以减少“历史惩罚”；针对 H4 这类瓶颈场景引入容量感知的准入或降级"
    "策略；在协议层支持任务抢占与多跳协作；操作台增加持久化与回放；实验上补充多随机种子置信区间、重尾到达与关闭改派的"
    "对照组。总体而言，本项目验证了一个核心判断：当被叫从“号码”变成“能力”时，交换机的本质仍是资源状态机与调度器，"
    "传统交换原理中的接续、占用、释放与计费思想依然适用，但需要新的在线算法来应对动态候选与故障改派。"
)
body(
    "**交付物与复现入口**：核心代码 `student.py`；操作台 `frontend/`（`python frontend/server.py --port 8000`）；自拟测试"
    "`student_tests/`（`python -m unittest discover -s student_tests -v`）；实验脚本与数据 `results/`"
    "（`python results/run_experiments.py`）；过程记录 `docs/SPEC.md`、`docs/PLAN.md`、`docs/AI_LOG.md`、`docs/ACCEPTANCE.md`、"
    "`docs/evidence/`；本报告 `report/REPORT.docx`。个人仓库：https://github.com/Lxiang-holl/final_project（分支 `my-switch`）。"
    "开放 PR：https://github.com/jwentong/final_project/pull/19，标题为“现代交换期末-卢学翔-2024280318”，"
    "目标为 `jwentong/final_project` 的 `main` 分支。"
)

# ================================================================ 参考文献
h1("参考文献")
refs = [
    "[1] 现代交换原理课程组. AgentSwitch 协议说明（PROTOCOL.md）[EB/OL]. https://github.com/jwentong/final_project, 2026-12-21.",
    "[2] 现代交换原理课程组. AgentSwitch 期末项目任务书（PRD）[Z]. 深圳大学课程资料, 2026.",
    "[3] 现代交换原理课程组. 评测规则（SCORING.md）[EB/OL]. https://github.com/jwentong/final_project, 2026-12-21.",
    "[4] 现代交换原理课程组. 公开测试用例与仿真器（public_cases.py、simulator.py、baselines.py）[CP/OL]. "
    "https://github.com/jwentong/final_project, 2026-12-21.",
    "[5] 现代交换原理课程组. AgentSwitch 学生操作与评分细则[Z]. 深圳大学课程资料, 2026.",
]
for ref in refs:
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf.line_spacing = 1.3
    pf.space_before = Pt(0)
    pf.space_after = Pt(2)
    pf.left_indent = Cm(0.74)
    pf.first_line_indent = Cm(-0.74)
    add_runs(p, ref, size=10)

doc.save(str(OUT))
print("saved", OUT, OUT.stat().st_size)
