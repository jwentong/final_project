"""生成 report/REPORT.docx：在课程模板（封面 + 诚信承诺书）后追加报告正文。

用法（在项目根目录）：
    python report/build_report.py

依赖：python-docx（本地 Anaconda 自带），matplotlib 生成的图位于 results/figures/。
封面学号与姓名由 COVER_FIELDS 填写，专业年级、签名与日期留空手写；承诺书原样保留，正文从新的一页开始。
"""

import copy
import json
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "report" / "template_cover.docx"   # 原始封面 + 承诺书（未改动）
OUT = ROOT / "report" / "REPORT.docx"
FIG = ROOT / "results" / "figures"
RAW = ROOT / "results" / "raw"

BODY_FONT = "宋体"
HEAD_FONT = "黑体"
ASCII_FONT = "Times New Roman"
MONO_FONT = "Consolas"

# 封面表格第 2 行（索引 1）中各字段值单元格的列索引；专业年级留空由本人手写
COVER_FIELDS = {"学号": (1, "2023280241"), "姓名": (6, "陈泓帆")}
COVER_LABEL_CELL = 4  # 含“姓名”标签的单元格，用于复制字号与字体


def fill_cover(doc):
    row = doc.tables[0].rows[1]
    cells = row.cells
    style_run = cells[COVER_LABEL_CELL].paragraphs[0].runs[0]._r
    rpr = style_run.find(qn("w:rPr"))
    for label, (idx, value) in COVER_FIELDS.items():
        para = cells[idx].paragraphs[0]
        if para.runs:
            para.runs[0].text = value
            continue
        run = para.add_run(value)
        if rpr is not None:
            run._r.insert(0, copy.deepcopy(rpr))
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER


def set_run_font(run, cn=BODY_FONT, ascii_font=ASCII_FONT, size=None, bold=None, color=None):
    run.font.name = ascii_font
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), ascii_font)
    rfonts.set(qn("w:hAnsi"), ascii_font)
    rfonts.set(qn("w:eastAsia"), cn)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if color is not None:
        run.font.color.rgb = RGBColor(*color)


class Builder:
    def __init__(self, doc):
        self.doc = doc
        self.first_para = True

    def para(self, text="", indent=True, size=10.5, bold=False, align=None,
             space_after=3, line_spacing=1.35, cn=BODY_FONT, ascii_font=ASCII_FONT):
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_after = Pt(space_after)
        pf.space_before = Pt(0)
        pf.line_spacing = line_spacing
        if indent:
            pf.first_line_indent = Pt(size * 2)
        if align is not None:
            p.alignment = align
        if text:
            r = p.add_run(text)
            set_run_font(r, cn=cn, ascii_font=ascii_font, size=size, bold=bold)
        return p

    def rich(self, parts, indent=True, size=10.5, align=None, space_after=3, line_spacing=1.35):
        """parts: [(text, bold)] 混排段落。"""
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_after = Pt(space_after)
        pf.space_before = Pt(0)
        pf.line_spacing = line_spacing
        if indent:
            pf.first_line_indent = Pt(size * 2)
        if align is not None:
            p.alignment = align
        for text, bold in parts:
            r = p.add_run(text)
            set_run_font(r, size=size, bold=bold)
        return p

    def heading(self, text, level=1):
        size = 15 if level == 1 else 12.5
        before = 12 if level == 1 else 8
        p = self.doc.add_paragraph()
        p.style = self.doc.styles["Heading 1" if level == 1 else "Heading 2"]
        pf = p.paragraph_format
        pf.space_before = Pt(before)
        pf.space_after = Pt(4)
        pf.keep_with_next = True
        r = p.add_run(text)
        set_run_font(r, cn=HEAD_FONT, ascii_font="Arial", size=size, bold=True, color=(0x1F, 0x2A, 0x44))
        return p

    def bullet(self, text, marker="•", size=10.5):
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.left_indent = Pt(size * 2)
        pf.first_line_indent = Pt(-size * 1.0)
        pf.space_after = Pt(2)
        pf.line_spacing = 1.3
        r = p.add_run(f"{marker} {text}")
        set_run_font(r, size=size)
        return p

    def code(self, lines, size=8.5):
        for line in lines:
            p = self.doc.add_paragraph()
            pf = p.paragraph_format
            pf.left_indent = Pt(10)
            pf.space_after = Pt(0)
            pf.space_before = Pt(0)
            pf.line_spacing = 1.0
            pf.keep_together = True
            r = p.add_run(line if line else " ")
            set_run_font(r, cn=MONO_FONT, ascii_font=MONO_FONT, size=size)

    def table(self, headers, rows, widths=None, font_size=9, header_bold=True):
        table = self.doc.add_table(rows=1, cols=len(headers))
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        hdr = table.rows[0].cells
        for i, h in enumerate(headers):
            hdr[i].text = ""
            p = hdr[i].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(1)
            r = p.add_run(h)
            set_run_font(r, cn=HEAD_FONT, ascii_font="Arial", size=font_size, bold=header_bold)
        for row in rows:
            cells = table.add_row().cells
            for i, val in enumerate(row):
                cells[i].text = ""
                p = cells[i].paragraphs[0]
                p.paragraph_format.space_after = Pt(1)
                p.paragraph_format.line_spacing = 1.15
                r = p.add_run(str(val))
                set_run_font(r, size=font_size)
        if widths:
            for row in table.rows:
                for i, w in enumerate(widths):
                    row.cells[i].width = Cm(w)
        # 表后空一行
        self.para("", indent=False, space_after=2)
        return table

    def caption(self, text, size=9):
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(6)
        r = p.add_run(text)
        set_run_font(r, size=size, bold=True)
        return p

    def figure(self, filename, caption_text, width_cm=15.2):
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        p.add_run().add_picture(str(FIG / filename), width=Cm(width_cm))
        self.caption(caption_text)


def fmt_pct(x):
    return f"{x * 100:.1f}%"


def load(name):
    return json.loads((RAW / name).read_text(encoding="utf-8"))


def build():
    doc = Document(str(TEMPLATE))
    fill_cover(doc)
    # 统一 Normal 样式字体
    normal = doc.styles["Normal"]
    normal.font.name = ASCII_FONT
    normal.font.size = Pt(10.5)
    rpr = normal.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), BODY_FONT)

    b = Builder(doc)
    doc.add_page_break()

    # 标题与摘要
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run("面向 AI Agents 的智能交换网络设计与仿真——AgentSwitch")
    set_run_font(r, cn=HEAD_FONT, ascii_font="Arial", size=17, bold=True, color=(0x1F, 0x2A, 0x44))

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(12)
    r = p.add_run("《现代交换原理》期末项目报告")
    set_run_font(r, size=10.5, color=(0x64, 0x74, 0x8B))

    b.rich([("摘  要：", True), (
        "面向 AI Agents 的任务交换需要在有限并发容量下完成“请求方只说明需要什么能力、由交换机决定谁来执行”的路由问题。"
        "本文设计并实现应用层交换机 AgentSwitch：以注册表、等待队列、活动会话与已完成集合为核心状态，"
        "按“事件—状态—动作”模型处理注册、发现、请求、回执、取消、下线与超时七类事件，支持按节点编号或技能匹配选路、"
        "并发位占用与释放、前驱依赖与并行汇合、故障改路、截止时间控制与结果恰好一次交付。"
        "在四种对照策略之外，设计了融合归一化时延、成本、瞬时负载与累计利用率的 custom 综合评分策略，"
        "并通过 8 类仿真场景、36 组权重的网格搜索与留出种子验证确定参数。"
        "公开用例 30/30 通过；自拟 7 项测试中 2 项保留先失败后通过的真实记录；"
        "留出种子上 custom 的平均评分 P 为 0.7717，高于最好的对照策略 round_robin 的 0.7277。"
        "四组对照实验验证了到达率、节点数、故障比例对完成率与时延的影响，以及各策略单位成功任务成本的差异。"
        "另实现零依赖的本地网页操作台与回放功能，用同一个 Switch 的快照与真实事件日志展示拓扑、选路、负载与队列。", False)])
    b.rich([("关键词：", True), ("应用层交换；任务调度；AI Agent；截止时间；离散事件仿真", False)])
    b.para("")

    # 1 原理比较
    b.heading("1  原理比较：从电话交换到任务交换", 1)
    b.para("传统电话交换解决的是“给定被叫号码，如何在交换网络中建立一条通路”的问题，核心机制可以归纳为寻址、接续、"
           "控制与统计四个方面：号码分析与选路完成寻址，信令与接续建立和拆除通路，话路占用与释放实现控制，话单与计费完成统计。"
           "AgentSwitch 把交换对象从比特流连接换成计算任务，但上述四类机制仍然一一对应，同时增加了截止时间、任务依赖与故障改路等新约束。"
           "表 1 按寻址、接续、控制、统计四个维度给出逐项对应关系。")
    b.caption("表 1  电话交换机制与 AgentSwitch 的对应关系")
    b.table(["维度", "电话交换概念", "在 AgentSwitch 中的应用"], [
        ["寻址", "号码分析、选路", "用节点 ID（task.target）指定接收方，或按技能（task.skill）匹配候选节点，再由 static / random / "
         "round_robin / least_load / custom 策略选路；discover 查询某技能的在线节点"],
        ["接续", "信令、建立与拆除通路", "register、offline、discover、request、done、cancel、tick 七类事件推动任务状态变化，"
         "交换机返回 found、start、result、expire、reject、cancelled 六类动作；done 回执与当前执行节点匹配才算接续完成"],
        ["控制", "话路占用与释放", "节点并发位 busy/capacity：start 占用 1 位，result、expire、cancelled 归还；offline 回收该节点全部占用，"
         "并把执行中的任务改派到其他节点；tick 过期超过截止时间的任务"],
        ["统计", "话单与计费", "每次 start 立即按节点 cost 计费；故障改派、重试与过期前的派发都产生新费用；"
         "最终统计按时完成率 rate、平均服务时延、单位成功任务成本与 Jain 公平指数"],
        ["状态表", "交换状态表", "注册表（节点能力与参数）、等待队列（按到达序号）、活动会话（任务→执行节点）、已完成集合（依赖判断）"],
    ], widths=[1.5, 3.0, 11.3], font_size=9)
    b.para("与电路交换相比，任务交换有三点本质差异。第一，选路依据不再只是目标地址，还包括执行时长 delay、费用 cost、"
           "当前负载与累计利用率，且必须保证“现在开始能在截止时刻之前交付”。第二，交换的对象有生命周期：执行中的任务会回执，"
           "迟到的旧回执必须失效，同一个任务的结果只能交付一次，节点随时下线时还要把执行中的任务改派到其他节点。"
           "第三，任务之间存在前驱依赖：只有全部前驱成功完成后，汇合任务才能派发，这与电话交换中互不相关的通话有本质不同。"
           "因此，交换机不仅要“接通”，还要在截止时间、成本、负载均衡与公平性之间权衡，这也是第三阶段对照实验要检验的内容。")

    # 2 架构与协议
    b.heading("2  系统架构与协议设计", 1)
    b.heading("2.1  总体架构与模块划分", 2)
    b.para("系统由四个部分组成：评测进程 worker.py 通过标准输入输出逐行收发 JSON；仿真器（教师提供）独立维护节点表、"
           "运行中任务、负载、已完成集合、超时与计费，并只把当前事件发给交换机；学生实现的 Switch 是纯状态机，"
           "根据事件更新内部状态并返回动作列表；本地操作台（frontend/）在浏览器中持有同一个 Switch 实例，"
           "用 snapshot() 与真实事件日志驱动拓扑、队列与统计展示。交换机不读取评测文件、不保存跨场景状态，"
           "每个场景由 reset 新建实例。图 A 给出各部分的边界与数据流向。")
    b.figure("figA_architecture.png", "图 A  AgentSwitch 系统架构与事件—动作边界", width_cm=15.5)
    b.para("这种“交换机只做决策、仿真器负责执行与校验”的划分使协议边界清晰：所有动作都会经过仿真器合法性检查，"
           "例如节点必须在线、任务未在运行、并发位未满、前驱已完成、未过截止时间且符合 target 约束，任一违反即判非法调度。")

    b.heading("2.2  状态模型", 2)
    b.para("节点用字典保存：id、skills（集合）、capacity、delay、cost、busy（已占并发位）、online，以及用于公平性判断的"
           "last_t、online_time、busy_time（惰性结算：每次访问节点时把 now − last_t 区间按当时的 busy 累加进去，"
           "节点离线期间不累计）。任务的状态转换如下：")
    b.bullet("WAITING → ACTIVE：被调度器选中并 start，占用 1 个并发位；", "•")
    b.bullet("ACTIVE → WAITING：执行节点 offline，任务回到等待队列（按原到达序号插回，允许立即改派）；", "•")
    b.bullet("WAITING/ACTIVE → DONE：收到与当前执行节点匹配的 done 回执并返回 result，加入 completed 集合；", "•")
    b.bullet("WAITING/ACTIVE → EXPIRED：tick 到达且 deadline ≤ now，释放占用；", "•")
    b.bullet("WAITING → CANCELLED：cancel 到达且任务未结束，释放占用并先返回 cancelled；", "•")
    b.bullet("新任务 → REJECTED：无任何在线节点具备该技能、target 不在线或无该技能，或 deadline ≤ now；", "•")
    b.bullet("重复请求（任务编号已见）直接忽略并返回空列表；终态任务保留在 tasks 中用于去重与依赖判断。", "•")
    b.para("交换机自身维护：nodes（节点表）、tasks（任务表）、seen（已提交任务编号）、waiting（等待队列，始终按任务到达序号升序）、"
           "active（活动任务→节点）、completed（成功任务集合）、cursor（轮询游标）、rng（固定种子 42 的随机源）、mode 与 seq。")

    b.heading("2.3  事件处理流程", 2)
    b.para("step(event) 先记录事件携带的 mode，再按事件类型分发到对应处理函数，每个处理函数遵循同一模式："
           "更新状态 → 生成终态动作 → 调用 _schedule(now) 派发已就绪的等待任务。终态动作永远排在 start 之前。"
           "调度循环按等待队列顺序单遍扫描：跳过前驱未全部完成、已到期或暂无可用节点的任务，继续检查后面的任务，"
           "不因队首阻塞而停止；被选中的任务移出队列并占用并发位。")
    b.code([
        "step(event):",
        "    mode ← event.mode;  now ← event.time",
        "    register:  新增/更新节点（已存在则保留 busy）→ schedule",
        "    offline:   删除节点，busy←0；其上 ACTIVE 任务回到 waiting（按到达序号排序）→ schedule",
        "    discover:  返回 [found, 在线且技能匹配的节点编号（升序，含忙节点）]",
        "    request:   已见过 → [];  无匹配或 deadline≤now → [reject];  否则入队 → schedule",
        "    done:      active[id]==agent 才有效 → 归还并发位、加入 completed → [result] + schedule；否则 []",
        "    cancel:    仅 WAITING/ACTIVE 生效 → 归还资源 → [cancelled] + schedule",
        "    tick:      把所有 deadline≤now 的未结束任务按到达序号过期 → [expire...] + schedule",
    ])
    b.para("")

    b.heading("2.4  关键规则与边界处理", 2)
    b.para("实现中严格对齐了协议与教师仿真器的校验逻辑，以下规则是正确性的关键：")
    b.bullet("同刻次序：仿真器按“超时（tick）→ 完成（done）→ 其他输入”投递，同类按入队次序。交换机逐事件处理；"
             "tick 到达时把所有 deadline ≤ now 的未结束任务一并过期，因此完成时刻恰好等于截止时刻的任务先过期、"
             "迟到的回执被忽略（公开用例 25）。", "1.")
    b.bullet("先到先服务：等待队列按到达序号排序，调度时跳过前驱未完成的任务而不停止扫描；"
             "节点下线时执行中的任务按原到达序号插回队列。", "2.")
    b.bullet("无匹配立即拒绝、满载排队：request 到达时若无在线匹配节点则立即 reject；有匹配但无空位（或前驱未完成）则入队，"
             "在 register、offline、request、done、cancel、tick 之后都会重新尝试派发。", "3.")
    b.bullet("旧回执与唯一交付：只有 active[id] == agent 的 done 才交付 result；节点下线改派后旧回执返回空列表，"
             "已交付或已取消的任务再次收到 done 也返回空列表。", "4.")
    b.bullet("取消顺序：cancel 先返回 cancelled，再派发因此释放出的并发位可以接手的等待任务（公开用例 26）。", "5.")
    b.bullet("接口与约束：只依赖 Python 标准库与教师 baselines.py；标准输出留给协议，调试只写 sys.stderr；"
             "每个场景新建实例，状态不跨场景残留。", "6.")
    b.para("需要说明的一个实现取舍是：四种对照策略不做“现在开始能否赶在截止前完成”的可行性过滤，"
           "因为公开用例 25 明确要求 static 对 deadline=1、delay=2 的任务照常 start 再在 tick 过期；"
           "只有 custom 策略使用该过滤，这属于自定义策略的自由度，已在 SPEC 中写明。")

    b.heading("2.5  成功接续与故障恢复时序", 2)
    b.para("图 B 与图 C 用同一组参与者（请求方、交换机、节点 A、节点 B）对比正常接续与故障恢复两条时序。"
           "图 B 中，A（delay 2、cost 3）与 B（delay 5、cost 2）均注册后，T1 在 t=1 到达；A 的归一化时延项 2/9≈0.22 明显低于 B 的 5/9≈0.56，"
           "custom 选择更快的 A。A 在 t=3 回执 done，交换机核对当前执行者后返回 result，任务结果恰好交付一次，并发位归还。")
    b.figure("figB_success_sequence.png", "图 B  成功接续时序：注册 → 派发 → 回执 → 唯一交付", width_cm=15.5)
    b.para("图 C 展示故障恢复：T1 先派给 A 并立即计费，t=3 时 A 下线，交换机回收 A 的并发位并把 T1 按原到达序号放回等待队列，"
           "随即改派给 B 并再次计费；t=5 到达的旧回执 done T1@A 因当前执行者已是 B 而被忽略（返回空列表），"
           "直到 t=7 收到 done T1@B 才返回 result。该时序与自拟测试“故障改路与旧回执”、操作台演示脚本中的下线改派步骤一致。")
    b.figure("figC_fault_sequence.png", "图 C  故障恢复时序：下线改路 → 旧回执失效 → 新回执唯一交付", width_cm=15.5)
    b.para("")

    # 3 算法
    b.heading("3  调度算法设计", 1)
    b.heading("3.1  候选过滤与四种对照策略", 2)
    b.para("所有策略共享同一候选过滤：节点在线、任务技能属于节点技能集合、target 为空或等于节点编号、busy < capacity。"
           "四种对照策略的行为与教师 baselines.choose 一致，如表 2。")
    b.caption("表 2  四种对照策略")
    b.table(["策略", "选择规则"], [
        ["static", "候选中编号最小者"],
        ["random", "以固定种子 42 的 random.Random.choice 从按编号排序的候选中随机选择"],
        ["round_robin", "按编号排序的候选 pool[cursor % len(pool)]，每次成功派发后 cursor 加 1"],
        ["least_load", "(busy / capacity, id) 最小者"],
    ], widths=[3.0, 12.8])

    b.heading("3.2  custom 综合评分策略", 2)
    b.para("custom 在候选过滤基础上增加可行性条件：now + delay < deadline（严格早于截止时刻交付），"
           "避免把并发位和费用浪费在必然过期的派发上。在可行候选中计算综合分并取最小者，平分按节点编号升序：")
    b.code([
        "slack = deadline - now",
        "load  = (busy + 1) / capacity",
        "util  = busy_time / online_time          （online_time > 0，否则记 0）",
        "score = W1·(delay / slack) + W2·(cost / 4) + W3·load + W4·util",
        "W = (1.0, 0.1, 0.5, 1.5)",
    ])
    b.para("")
    b.para("四项分别对应评分公式中的关注点：delay/slack 是归一化时延，截止越紧迫越偏向快节点，直接影响按时完成率 R 与"
           "平均归一化时延 L；cost/4 以评分公式的成本参考值 4 为尺度，降低单位成功任务成本 C；"
           "load 是派发后的瞬时占用比例，用于并发均衡；util 是节点当前累计占用时间与在线时间之比，"
           "优先选择累计利用率低的节点，使同技能节点的利用率比值趋于相等，从而提升 Jain 公平指数 J。")

    b.heading("3.3  伪代码与复杂度", 2)
    b.code([
        "function SELECT(task, now):",
        "    C ← {n ∈ nodes | n.online ∧ task.skill ∈ n.skills",
        "                     ∧ (task.target = null ∨ n.id = task.target)",
        "                     ∧ n.busy < n.capacity}",
        "    if C = ∅: return null",
        "    if mode = custom:",
        "        F ← {n ∈ C | now + n.delay < task.deadline}",
        "        if F = ∅: return null",
        "        return argmin_{n ∈ F} (score(n, task, now), n.id)",
        "    return baselines.choose(C, mode, cursor, rng)",
        "",
        "function SCHEDULE(now):",
        "    actions ← []",
        "    i ← 0",
        "    while i < len(waiting):",
        "        task ← waiting[i]",
        "        if task.state ≠ WAITING: remove(waiting, i); continue",
        "        if now ≥ task.deadline ∨ ¬(task.deps ⊆ completed): i ← i + 1; continue",
        "        node ← SELECT(task, now)",
        "        if node = null: i ← i + 1; continue",
        "        remove(waiting, i); node.busy ← node.busy + 1",
        "        active[task.id] ← node.id; task.state ← ACTIVE",
        "        if mode = round_robin: cursor ← cursor + 1",
        "        actions.append([\"start\", task.id, node.id])",
        "    return actions",
    ])
    b.para("")
    b.para("复杂度：每次派发需要扫描至多 N 个候选节点计算评分，为 O(N)；单个场景最坏 O(E·N)，其中 E 为事件数、"
           "N ≤ 100。其余事件处理（过期扫描、队列维护）均为线性。本地实测 group 2（100 节点、2000 请求）"
           "custom 策略进程内总耗时约 0.18 s，单次响应远低于 4 s 限制，响应体也远小于 64 KiB。")

    b.heading("3.4  反例：贪心评分的近视性", 2)
    b.para("综合评分只使用当前时刻的信息，不知道未来会到达什么任务，因此在“共享节点承担多种技能”的场景下会被未来任务惩罚。"
           "构造两个节点：A 支持 math，capacity=1、delay=1、cost=10；B 支持 math 与 code，capacity=1、delay=5、cost=1。"
           "t=0 到达任务 T1（math，deadline=20）；t=1 到达任务 T2（code，deadline=7）。")
    b.para("T1 到达时两节点均空闲且可行：score(A) = 1.0×(1/20) + 0.1×(10/4) + 0.5×1 = 0.800，"
           "score(B) = 1.0×(5/20) + 0.1×(1/4) + 0.5×1 = 0.775，custom 选择更便宜的 B。"
           "t=1 时 T2 只有 B 支持 code，但 B 正忙到 t=5；t=5 时 B 空闲，但 5 + 5 = 10 ≥ deadline 7 不可行，"
           "T2 只能等待到 t=7 过期。结果为 T1 成功、T2 过期，完成率 50%，总费用 1.0。"
           "如果 T1 派给 A（least_load 的选择），A 在 t=1 完成，T2 随即在 B 上执行、t=6 完成，完成率 100%，总费用 5.5。")
    b.para("这个反例说明：以单位成功任务成本为目标时，当前评分在“便宜节点恰好是未来任务唯一候选”时可能损失完成率；"
           "改进方向是把等待队列中未来任务的技能需求纳入评分，或在 custom 模式下使用截止时间优先的队列排序。"
           "在 8 类随机仿真场景的平均意义上，该近视性带来的损失小于评分收益，custom 的平均 P 仍高于所有对照策略（见 3.5 节）。")

    b.heading("3.5  权重调优与公平性修正", 2)
    b.para("权重通过 results/tune_custom.py 调优：在 8 类场景 × 种子 1–4 上搜索 36 组权重"
           "（W1∈{0.5,1.0}，W2∈{0.05,0.1,0.25}，W3∈{0.5,1.0}，W4∈{1.0,1.5,2.5}），目标为 8 类场景等权平均的 P = 0.40R + "
           "0.25(1−L) + R×[0.20·min(1, 4/C) + 0.15J]。当前权重 (1.0, 0.1, 0.5, 1.5) 排名第 1/36（mean P 0.7699，"
           "mean J 0.9170，mean R 0.8887，mean L 0.3632，mean C 5.388），第二名 (1.0, 0.25, 1.0, 2.5) 为 0.7691，差距在噪声范围内。")
    b.para("在未参与选参的留出种子 7、13、42 上验证：custom 平均 P 0.7717（J 0.9046、R 0.8911、L 0.3234、C 5.776），"
           "高于 round_robin 0.7277、random 0.7248、least_load 0.7241、static 0.7008。分场景看，"
           "H7 并行汇合（0.829 vs 0.755）与 H8 混合（0.837 vs 0.721）优势最明显；H4 热点（0.344 vs 0.313）与 "
           "H5 异构高负载（0.655 vs 0.625）本身过载，所有策略都低，custom 仅略优。")
    b.para("调优过程中还修正了一个公平性缺陷：初版 util 采用“预估完成后的利用率” (busy_time + delay)/(online_time + delay)，"
           "把 delay 计入分子分母，导致慢节点即使空闲也被算成高利用率而被饿死（异构场景中 B 的 5/7 大于 A 的 2/3，"
           "即使 W4 放大到 2.5 仍选 A）。改为当前累计比值 busy_time/online_time 后，饥饿场景的 Jain 指数由 0.5 升到 0.988，"
           "group 1/2/7（seed 1）平均 J 由 0.6892 升到 0.8979。")

    # 4 对照实验
    b.heading("4  对照实验", 1)
    b.heading("4.1  实验方法", 2)
    b.para("四组实验均由 results/run_experiments.py 调用教师 simulator.simulate 完成，再由 results/plot_experiments.py 出图。"
           "每个实验点固定业务输入与随机种子（seed 1、2、3 取均值），分别运行 static、random、round_robin、least_load，"
           "并把 custom 作为参考一并绘制。除仿真器返回的 rate、latency、cost、fairness 外，"
           "实验在 sender 包装中按 done 事件统计成功任务的平均服务时延（交付时刻 − 到达时刻）与按 start 动作累加的总费用。"
           "需要特别说明的是，图 2 的“平均服务时延”与隐藏评分公式中的归一化时延 latency 口径不同：前者只在成功任务上按 "
           "done 事件统计（交付时刻 − 到达时刻），不含失败任务；后者对超时、取消等未按时完成的任务记为 1（满值）。"
           "因此图 2 的秒数不能直接与 SCORING.md 中的 L 或 P 值比较，本报告在计算 P 时一律使用仿真器口径。"
           "原始数据保存每个点、每个种子、每个策略的全部指标与参数（results/raw/exp*.json）。")

    b.heading("4.2  到达率与按时完成率", 2)
    b.para("取 scenario(1, seed, 100)（10 节点、100 请求）的请求，按比例缩放到达时间，并按“新到达时间 + 原允许时长”"
           "平移截止时刻，使每个任务的允许时长保持不变，到达率覆盖 0.1–4.0 请求/秒。")
    b.figure("fig1_arrival_rate.png", "图 1  到达率与按时完成率（10 节点，100 请求，3 个种子均值）")
    b.para("实测数据：到达率 0.1–0.75 请求/秒时所有策略按时完成率均为 100%；1.0 时均为 99.3%；1.5 时 custom 97.0%、"
           "其余 96.0%；3.0 时 custom 92.0%、其余 91.0%–91.3%；4.0 时 custom 90.7%、random 88.7%、其余 88.3%。"
           "解释：10 个节点的平均服务能力约为 3.8 请求/秒，低于 1 请求/秒时容量充裕，策略差异无法体现；"
           "进入拥塞区后排队变长，custom 的可行性过滤减少了无效派发，使其比对照策略少丢约 1–2.4 个百分点，"
           "但完成率整体由容量决定，单靠选路策略无法突破。")

    b.heading("4.3  节点数与平均服务时延、成功率", 2)
    b.para("固定 300 请求、到达率 1.5 请求/秒、3 种技能、允许时长 12–60 秒，只改变节点数（同一 seed 下前 k 个节点参数不变）。"
           "平均服务时延只对成功任务计算交付时刻减到达时刻的均值，下方子图同时给出成功率，以检查时延下降是否来自拒绝更多难任务。")
    b.figure("fig2_nodes_delay.png", "图 2  节点数与平均服务时延、成功率（300 请求，到达率 1.5 请求/秒，3 个种子均值）")
    b.para("实测数据（custom）：2 节点时平均服务时延 24.07 s、成功率 44.3%；4 节点 18.29 s、73.7%；8 节点 5.47 s、100%；"
           "30 节点 3.37 s、100%。对照策略在 30 节点时为 static 6.56 s、random 6.11 s、round_robin 6.06 s、least_load 5.39 s。"
           "解释：节点少时系统严重过载，即使成功的任务也经历了长时间排队；从 8 节点起成功率已达 100%，"
           "之后时延从 6.41 s 降到 3.37 s 并不是靠拒绝难任务换来的，而是 custom 优先选择低时延、低负载的节点；"
           "static 总选编号最小的节点，时延稳定在约 6.56 s（接近节点平均执行时长）。")

    b.heading("4.4  故障节点比例与完成率", 2)
    b.para("固定 10 节点、300 请求、到达率 4.0 请求/秒。每个种子预先固定节点下线顺序与故障时刻（业务时间窗 10%–80% 均匀分布，"
           "下线后不恢复），比例 r 取前 round(r×10) 个节点，使各比例点的故障集合嵌套、可横向比较；"
           "具体故障节点与时刻记录在原始数据的 failures 字段中。")
    b.figure("fig3_failure_ratio.png", "图 3  故障节点比例与完成率（10 节点，300 请求，到达率 4.0 请求/秒，3 个种子均值）")
    b.para("实测数据（custom）：0% 故障 96.1%、10% 89.9%、20% 89.9%、30% 87.4%、40% 79.1%、50% 74.8%；"
           "static 从 94.6% 降至 72.0%。10% 与 20% 两点相同，是因为第二个下线节点故障时刻较晚（例如 seed 1 的 N00 在 39.6 s 才下线），"
           "其余同技能节点吸收了负载。解释：故障比例升高直接减少可用容量与技能覆盖，完成率随之下降；"
           "custom 在每个比例上比对照策略高 1–3 个百分点，得益于下线后立即改派且不向赶不上截止的节点派发。")

    b.heading("4.5  策略与单位成功任务成本", 2)
    b.para("统计 8 类场景（group 1–8）× 种子 1–3，指标为总派发费用除以按时成功任务数；每类场景先对种子取均值，"
           "再对 8 类等权平均（与隐藏评测口径一致）。本次所有策略均至少完成一个任务，无“无可用数据”情形。")
    b.figure("fig4_strategy_cost.png", "图 4  各策略的单位成功任务成本（8 类场景 × 3 个种子，等权均值）")
    b.para("实测数据：custom 5.54，round_robin 6.15，random 6.17，least_load 6.19，static 6.34；"
           "对应按时完成率 custom 87.2%，其余 84.3%–84.7%。解释：费用在每次 start 时立即计入，"
           "重试与过期前的无效派发都会抬高成本；custom 的可行性过滤与成本项权重降低了无效派发，单位成功成本最低；"
           "static 只看编号不看负载，容易把任务派给昂贵的空闲节点，成本最高。")

    b.heading("4.6  讨论与局限", 2)
    b.para("四组实验的趋势与机制分析一致，但仍有以下局限：第一，H4 热点与 H5 异构高负载本身过载，所有策略的 P 都偏低，"
           "custom 的优势空间有限；第二，每个实验点使用 3 个种子，曲线存在小幅波动（如图 2 中 30 与 40 节点的时延接近）；"
           "第三，故障实验设定下线后不恢复，未覆盖 H6 的恢复场景；第四，3.4 节的反例说明贪心评分在对抗构造下可能被 least_load 击败，"
           "后续可考虑把未来任务的技能需求纳入评分或采用截止时间优先的队列排序。")

    # 5 AI 协作
    b.heading("5  AI 协作与独立验证", 1)
    b.heading("5.1  AI 工具的使用方式", 2)
    b.para("本项目使用 Claude Code（Claude Fable 5）辅助完成需求分析、架构设计、代码实现、测试用例设计、调优脚本与报告草稿。"
           "所有 AI 交互的“问题与提示词摘要、建议、采纳或拒绝理由、验证结果、提交编号”均记录在 docs/AI_LOG.md 中。"
           "本人对 AI 建议逐条核对协议与仿真器源码后决定取舍，并对每个模块的通信原理、关键参数与实验结果负责。")

    b.heading("5.2  AI_LOG 中的关键决策", 2)
    b.caption("表 3  AI 协作中的代表性决策")
    b.table(["问题", "AI 建议与取舍", "验证结果"], [
        ["四种对照策略是否也做可行性过滤", "拒绝。公开用例 25 要求 static 对 deadline=1、delay=2 的任务照常 start 再过期，"
         "对照策略必须与 baselines.choose 一致，只在 custom 中过滤", "公开用例 25、17 通过"],
        ["tick 到达时过期全部到期任务还是只过期指定任务", "采纳“过期全部 deadline ≤ now 的任务”（按到达序号升序返回 expire）",
         "公开用例 25 通过，group 1–8 无协议错误"],
        ["custom 公平性失败后只调大 W4 能否修复", "拒绝仅调权重。旧 util 公式把 delay 计入分子分母，慢节点空闲时预估利用率反而更高"
         "（5/7 > 2/3），改为当前累计比值 busy_time/online_time 后再标定权重", "自拟测试 7/7 通过，Jain 0.5→0.988"],
        ["T9 是否替换为网格搜索的次优权重", "采纳保留 (1.0, 0.1, 0.5, 1.5)：调优种子排名 1/36，留出种子 P 0.7717 高于对照",
         "results/raw/tune_custom.json"],
        ["服务时延口径与故障实验抽样", "拒绝直接用 simulator 的 normalized latency（失败记 1）；改为按 done 事件统计成功任务时延；"
         "故障节点改为嵌套抽样（固定顺序与时刻）", "四组实验数据见 results/raw/exp*.json"],
    ], widths=[3.6, 8.6, 3.6], font_size=8.5)

    b.heading("5.3  先失败后通过的真实测试记录", 2)
    b.para("自拟测试位于 student_tests/test_switch.py，共 7 项：5 项协议边界用例（第一阶段完整流程、故障改路与旧回执、"
           "取消后先释放再调度、重复注册保留占用、完成时刻等于截止时刻先过期）与 2 项 custom 公平性性质用例。"
           "在提交 0c8c159 首次运行测试时，5 项通过、2 项失败，失败输出保存于 student_tests/evidence/2026-12-21_fail_before_fix.txt："
           "异构双节点场景（A：delay 1、cost 1；B：delay 5、cost 5）中 5 个任务全部派给 A，B 从未被使用；"
           "group 1/2/7（seed 1）上 custom 平均 Jain 指数 0.6892，低于 random 的 0.8671。")
    b.para("提交 20143a9 把 _score 中的 util 改为当前累计占用/在线时间比值并重新标定权重后，同一条命令 7/7 通过，"
           "输出保存于 student_tests/evidence/2026-12-21_pass_after_fix.txt；公开用例仍 30/30。"
           "这两项用例保留了从失败提交到通过提交的真实记录。")

    b.heading("5.4  独立验证手段", 2)
    b.bullet("公开用例 30/30 通过，基础功能 50.00/50（run_public_tests.py）；", "•")
    b.bullet("自拟测试 7/7 通过（python -m unittest discover -s student_tests -v）；", "•")
    b.bullet("300 组随机事件序列 × 5 种策略在教师仿真器上运行，0 次协议错误（临时 fuzz 脚本，覆盖随机下线、恢复、取消、"
             "重复请求、依赖与指定节点）；", "•")
    b.bullet("8 类场景 × 种子 1–4 的 36 组权重网格搜索 + 留出种子 7/13/42 验证；", "•")
    b.bullet("四组对照实验的原始数据、脚本与图表（results/），每张图引用实测数据解释趋势；", "•")
    b.bullet("本地网页操作台与轨迹回放的浏览器实测：在项目根目录执行 python frontend/server.py --port 8000（或双击等价命令），"
             "浏览器打开 http://127.0.0.1:8000/，实测提交请求、推进时钟、节点下线改派、调整容量、取消任务与回放逐事件检查，"
             "启动与操作说明见 frontend/README.md；", "•")
    b.bullet("本地解释器为 Python 3.13.9，代码只使用 3.12 兼容语法与标准库，未依赖第三方包（实验绘图脚本除外，"
             "仅本地运行，不参与评测）。", "•")

    b.heading("5.5  代码版本与提交记录", 2)
    b.para("受测代码版本：student.py 自提交 20143a9（custom 公平性修复）起未再变更，公开测试、自拟测试、调优与实验均针对该版本；"
           "报告撰写时分支 my-switch 的最新提交为课堂评分细则核对提交（含图 A/B/C、六分钟展示脚本与操作台时钟修复，哈希见 PR 页面）。关键提交如表 4。")
    b.caption("表 4  关键提交记录")
    b.table(["提交", "内容"], [
        ["92eab18", "说明交换协议与验收条件（docs/SPEC.md、docs/PLAN.md）"],
        ["1f61f86", "实现交换机状态机骨架、排队调度与五种策略，公开用例 30/30"],
        ["0c8c159", "新增自拟测试：首次运行 5 过 2 败（custom 公平性）"],
        ["20143a9", "修复 custom 公平性（util 改当前累计比值并重标权重），自拟测试 7/7"],
        ["687fbd3", "T9 权重调优脚本与原始数据（36 组权重、留出种子验证）"],
        ["d1f5657", "T10 操作台：本地网页后端、界面与轨迹回放"],
        ["69e74a8", "T11 四组对照实验：脚本、原始数据与四张图"],
        ["e75d790", "记录 T11 实验结果与 AI 协作说明"],
        ["83fa816", "T12 报告生成脚本与 report/REPORT.docx"],
        ["d2601e1", "T15 展示脚本 docs/PRESENTATION.md（3 分钟演示与答辩准备）"],
        ["5834eb8", "补全验收记录与展示说明"],
        ["本轮提交", "按课堂评分细则补充架构图、成功/故障时序图与六分钟展示脚本，修复操作台链式派发时钟（哈希见 PR 页面）"],
    ], widths=[2.4, 13.4])
    b.para("PR 链接：https://github.com/jwentong/final_project/pull/7（标题“现代交换期末-陈泓帆-2023280241”，"
           "来源分支 lio-Granna/final_project:my-switch，目标分支 jwentong/final_project:main，状态 Open）。")

    # 6 总结
    b.heading("6  总结与不足", 1)
    b.para("本项目完成了任务书的全部要求：交换机核心状态机与协议边界、排队与故障改路、依赖与汇合、五种策略与 custom 调优、"
           "自拟测试与先失败后通过记录、零依赖网页操作台与回放、四组对照实验与四张图、AI 协作与验收文档。"
           "公开用例 30/30 通过，留出种子上 custom 的平均 P 高于四种对照策略，对照实验验证了到达率、节点数、"
           "故障比例与成本之间的预期关系。")
    b.para("不足与改进方向：custom 评分是近视贪心，3.4 节的反例说明它在对抗场景下可能被 least_load 击败，"
           "可引入未来任务技能需求或截止时间优先的队列排序；热点与异构高负载场景的提升空间有限；"
           "实验种子数量可以进一步增加；操作台目前是单机演示，未提供多用户并发。")

    # 附录
    b.heading("附录 A  交付物与复现命令", 1)
    b.table(["文件 / 目录", "内容", "复现命令"], [
        ["student.py", "交换机核心实现（仅标准库 + baselines.py）", "python run_public_tests.py"],
        ["frontend/", "本地网页操作台与轨迹回放", "python frontend/server.py"],
        ["student_tests/", "7 项自拟测试与先失败后通过证据", "python -m unittest discover -s student_tests -v"],
        ["results/", "调优与四组实验的脚本、原始数据、图表", "python results/run_experiments.py；python results/plot_experiments.py"],
        ["docs/", "SPEC、PLAN、AI_LOG、ACCEPTANCE", "—"],
        ["report/", "本报告与生成脚本 build_report.py", "python report/build_report.py"],
    ], widths=[3.0, 6.0, 6.8], font_size=8.5)

    b.heading("附录 B  参考资料", 1)
    b.bullet("课程仓库 jwentong/final_project：PRD.md、PROTOCOL.md、SCORING.md、simulator.py、baselines.py、public_cases.py、"
             "README.md（访问日期 2026-12-21）；", "•")
    b.bullet("Python 3.12 标准库文档（random、collections、heapq 等）；", "•")
    b.bullet("Matplotlib 文档（仅用于本地绘制实验结果图，不参与评测）。", "•")
    b.para("说明：本报告正文在 AI 工具辅助下整理与排版，所有设计决策、数据与结论均来自本人实现、运行与核对的结果，"
           "AI 使用记录见 docs/AI_LOG.md。")

    out = OUT
    doc.save(str(out))
    print(f"saved {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    build()
