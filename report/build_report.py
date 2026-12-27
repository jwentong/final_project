# -*- coding: utf-8 -*-
"""在课程答题纸模板上生成 report/REPORT.docx（正文从第 2 页开始）。"""
import os
import re

import docx
from docx.shared import Pt, Cm, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.table import Table

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORT = os.path.join(ROOT, "report", "REPORT.docx")
TEMPLATE = os.path.join(ROOT, "report", "REPORT_template.docx")
DIAG = os.path.join(ROOT, "report", "diagrams")
FIGS = os.path.join(ROOT, "results", "figures")
PR_URL = "https://github.com/jwentong/final_project/pull/33"
CODE_COMMIT = "5e03aa9"

doc = docx.Document(TEMPLATE)
SECTION = doc.sections[0]
CONTENT_W = SECTION.page_width - SECTION.left_margin - SECTION.right_margin


# ---------------- 基础排版工具 ----------------
def set_font(run, name="宋体", size=10.5, bold=False, color=None):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), name)
    rfonts.set(qn("w:ascii"), "Times New Roman")
    rfonts.set(qn("w:hAnsi"), "Times New Roman")
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def add_rich(p, text, name="宋体", size=10.5):
    for part in re.split(r"(\*\*[^*]+\*\*)", text):
        if not part:
            continue
        bold = part.startswith("**") and part.endswith("**")
        run = p.add_run(part[2:-2] if bold else part)
        set_font(run, name, size, bold)


def H1(text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_font(r, "黑体", 14, True)


def H2(text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_font(r, "黑体", 11.5, True)


def P(text, indent=True, size=10.5, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
    p = doc.add_paragraph()
    p.alignment = align
    pf = p.paragraph_format
    pf.line_spacing = 1.28
    pf.space_before = Pt(2)
    pf.space_after = Pt(2)
    if indent:
        pf.first_line_indent = Pt(21)
    add_rich(p, text, size=size)
    return p


def bullet(text, size=10.5):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.line_spacing = 1.25
    pf.left_indent = Pt(21)
    pf.first_line_indent = Pt(-10.5)
    pf.space_before = Pt(1)
    pf.space_after = Pt(1)
    add_rich(p, "· " + text, size=size)


def code(lines, size=8.6):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.left_indent = Cm(0.4)
    pf.line_spacing = 1.0
    pf.space_before = Pt(3)
    pf.space_after = Pt(3)
    ppr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), "F2F2F2")
    ppr.append(shd)
    for i, line in enumerate(lines):
        run = p.add_run(line)
        set_font(run, "Consolas", size)
        if i < len(lines) - 1:
            run.add_break()


def caption(text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(8)
    r = p.add_run(text)
    set_font(r, "宋体", 9)


def picture(path, width=6.0):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(0)
    p.add_run().add_picture(path, width=Inches(width))


def shade(cell, color="D9E2F3"):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    tcpr.append(shd)


def table(headers, rows, widths=None, size=9, header_size=9):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = True
    for i, h in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(1)
        r = p.add_run(h)
        set_font(r, "黑体", header_size, True)
        shade(cell)
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.1
            add_rich(p, str(val), size=size)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    return t


# ---------------- 填写封面信息 ----------------
def cell_margins(cell, left=0.03, right=0.03):
    tcpr = cell._tc.get_or_add_tcPr()
    mar = OxmlElement("w:tcMar")
    for side, val in (("left", left), ("right", right)):
        el = OxmlElement("w:" + side)
        el.set(qn("w:w"), str(int(val * 567)))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tcpr.append(mar)


def cell_text(cell, text, size=9.5):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(text)
    set_font(r, "宋体", size)


tbl = doc.tables[0]
cell_text(tbl.rows[1].cells[1], "2024280127", 8.8)
cell_text(tbl.rows[1].cells[6], "姚智烁", 10)
cell_text(tbl.rows[1].cells[10], "通信工程2024级", 9.5)
for ci in (1, 6, 10):
    cell_margins(tbl.rows[1].cells[ci])

# 让 Word 打开时更新页码域
settings = doc.settings.element
uf = settings.find(qn("w:updateFields"))
if uf is None:
    uf = OxmlElement("w:updateFields")
    settings.append(uf)
uf.set(qn("w:val"), "true")

# ---------------- 正文：从第 2 页开始 ----------------
doc.add_page_break()

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(4)
r = p.add_run("面向 AI Agents 的智能交换网络设计与仿真——AgentSwitch")
set_font(r, "黑体", 16, True)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(2)
r = p.add_run("姓名：姚智烁　　学号：2024280127　　专业年级：通信工程2024级")
set_font(r, "宋体", 10.5)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(10)
r = p.add_run("受测代码版本：commit %s（my-switch 分支，student.py）；PR：%s" % (CODE_COMMIT, PR_URL))
set_font(r, "宋体", 9, False, "595959")

# ============================================================
H1("一、交换原理比较")

P("电话交换解决的是“主叫知道被叫号码时，网络如何选路、建立话路并把双方接通”的问题；"
  "AgentSwitch 面对的是“请求方只知道任务需要什么能力，交换机应该把任务交给哪个智能体执行”。"
  "两者处理的是同一组交换问题——寻址、接续、控制与统计，只是交换对象从“话音连接”变成了“任务执行”。"
  "本学期课程中学习的号码分析、信令接续、话路占用与释放、话单计费，在 AgentSwitch 中都有直接对应，见表 1。")

caption("表 1  数字程控电话交换与 AgentSwitch 的对应关系")
table(["交换环节", "数字程控电话交换", "AgentSwitch 中的实现"],
      [["寻址", "主叫拨被叫号码，交换机按号码分析结果选路",
        "request 可携带 target 直接指定节点 ID；未指定时按 skill 能力查找候选节点，discover 返回按 ID 升序的 found 列表（包含忙节点）"],
       ["接续", "预留中继资源，建立双向话路，记录通话双方",
        "start 在节点上占用一个并发位（busy+1），并把任务与当前执行节点关联；回执由（任务编号，执行节点）共同校验"],
       ["控制", "振铃、应答、超时、挂机等信令推动呼叫状态",
        "register/offline 维护在线表；request 入队；done 交付；tick 触发超时 expire；cancel 返回 cancelled；节点离线触发改派"],
       ["话路占用与释放", "通话期间占用中继，挂机或超时后释放",
        "运行期间占用并发位；result、expire、cancel 释放；offline 时原节点的占用清零，任务回到等待队列"],
       ["话单与计费", "记录通话时长与费用，用于结算",
        "每次 start 立即计费 cost；改派会再次 start，失败与重试照常计费；单位成功成本 = 总派发费用 ÷ 按时成功数"]],
      widths=[2.2, 6.2, 9.2])

P("从交换原理的角度看，有三点关键变化。第一，**寻址方式从“号码”变成“能力 + 状态”**：电话交换只需要号码就能找到被叫，"
  "而 AgentSwitch 在能力匹配之后还要看节点的容量、执行耗时、费用和任务截止时间，才能决定谁来执行。"
  "第二，**信令从“呼叫控制”变成“任务生命周期控制”**：注册、发现、请求、回执、取消、超时构成一套应用层信令，"
  "交换机依据这些事件维护等待队列与活动会话。第三，**资源从“中继/话路”变成“并发位与截止时间”**："
  "节点离线时，原任务要回到等待队列并允许立即改派，旧回执必须被丢弃——这相当于电话交换中的“故障改路/重路由”，"
  "但改路后还要保证同一任务只交付一次、两次派发费用都如实计入。")

P("计费规则同样延续了话单思想：任务在 start 时立即产生一次费用，节点下线时已发起的计算仍计费，"
  "改派重新 start 会产生第二笔费用，因此“单位成功任务成本”不仅反映节点价格，也反映失败与重试的代价。"
  "这一点决定了调度策略不能只追求“便宜”，还要尽量避免无谓的失败派发，与后面 custom 策略的设计直接相关。")

# ============================================================
H1("二、系统架构与协议")

H2("2.1 模块划分与事件流")

P("系统由五个部分组成，如图 1 所示。**student.Switch** 是交换核心：维护注册表、等待队列、活动会话、并发位与已完成集合，"
  "对每个事件返回动作列表。**worker.py / channel.py** 负责协议边界：worker 从标准输入按行读取 JSON 事件，"
  "调用 Switch.step 或 snapshot，标准输出只写协议响应；channel 用子进程（评测时用只读、断网、192 MiB 内存的容器）隔离学生代码，"
  "并对每次响应施加 4 秒与 64 KiB 的限制。**simulator.py** 是仿真器与时钟：它产生事件、推进时间、"
  "根据 start 动作派生 done 回执、在 deadline 时刻插入 tick，并独立维护节点占用与费用。"
  "**frontend/console.py** 是终端操作台，使用同一个 Switch 实例和真实事件/动作日志显示拓扑、负载、队列与结果；"
  "**baselines.py** 提供 random、round_robin、least_load 的选路函数。")

picture(os.path.join(DIAG, "arch.png"), 6.05)
caption("图 1  AgentSwitch 系统结构：请求方/操作台、Switch、模拟节点与仿真器之间的数据流")

P("任务在交换机中的状态迁移为：request 到达后进入 waiting；满足前驱条件且有可用候选节点时，"
  "start 使其进入 running；随后由 done 触发 result 进入 done，或在 deadline 被 tick 触发 expire，"
  "或被 cancel 触发 cancelled；到达时没有任何在线节点匹配 skill/target 的任务立即 reject。"
  "终止动作（result/expire/reject/cancelled）总是先于新调度的 start 返回，这个顺序对评测器的资源校验是必要的："
  "只有先释放完成任务的并发位，才能在同一动作列表中启动下一个等待任务。")

caption("表 2  事件与动作摘要")
table(["事件", "关键字段", "语义与典型动作"],
      [["register", "agent: id, skills, capacity, delay, cost", "节点上线或更新能力；重复注册保留已有占用；返回 []"],
       ["offline", "id", "移除节点；其运行中任务回到等待队列并允许立即改派；返回新的 start"],
       ["discover", "skill, target(可选)", "按能力查询在线节点（含忙节点）；返回 found，按 ID 升序，无匹配为空列表"],
       ["request", "task: id, skill, deadline, deps, target", "重复 id 忽略；无匹配立即 reject；匹配节点全忙则排队；可返回 start"],
       ["done", "id, agent", "仅接受当前执行者的回执；返回 result，释放并发位，随后调度等待任务"],
       ["cancel", "id", "撤销未结束任务，先返回 cancelled 再派发已就绪的等待任务"],
       ["tick", "id（可省略）", "到达截止时刻仍未结束的任务返回 expire 并释放占用"],
       ["snapshot", "—", "由 worker 转接，返回 online、waiting、active 三个字段"]],
      widths=[2.0, 5.4, 10.2])

H2("2.2 成功接续时序")

P("正常路径如图 2 所示。t=0 时节点 A 注册（math、容量 1、耗时 2、费用 6）；请求方提交 T1（math、deadline=10），"
  "交换机在候选集合中选中 A，返回 [[start, T1, A]]，A 的并发位被占用并立即计费 6；"
  "t=2 时 A 返回回执 done T1 A，交换机核对当前执行者确为 A，返回 [[result, T1]]，释放 A 的并发位并交付结果。"
  "若等待队列中还有任务，则在同一次响应中紧接 result 之后继续返回 start 动作。"
  "交付完成后快照为 online=[A]、waiting=[]、active={}，任务只交付一次。")

picture(os.path.join(DIAG, "success_seq.png"), 5.9)
caption("图 2  成功接续时序图：注册 → 请求 → 派发 → 回执 → 交付并释放")

H2("2.3 故障改路与旧回执")

P("故障路径如图 3 所示。t=0 时 A、B 均注册并支持 math；请求 T1 未指定节点，交换机选择 A 并返回 start T1 A；"
  "t=1 时 A 下线，交换机删除 A，把 T1 放回等待队列并立即改派 B，返回 [[start, T1, B]]，同时计费 B；"
  "t=2 时 A 的旧回执 done T1 A 到达，此时 active[T1] 已是 B，交换机核对执行者不一致，返回 [] 忽略该回执；"
  "t=3 时 B 的回执 done T1 B 到达，交换机返回 [[result, T1]] 并释放 B。"
  "整条路径共派发两次（A、B 各一次），费用都计入，但任务只交付一次；"
  "t=3 的快照为 online=[B]、waiting=[]、active={}，这也正是公开用例第 30 项的检查内容。")

picture(os.path.join(DIAG, "fault_seq.png"), 5.9)
caption("图 3  故障改路与旧回执处理时序图：A 下线改派 B，忽略 A 的旧回执，B 交付一次")

P("协议实现中还有三条容易被忽略的规则。其一是**同刻事件顺序**：仿真器把到达 deadline 的 tick 以优先级 −1 入堆、done 以 0、"
  "其他事件以 1，因此同一时刻总是先处理到期、再处理完成、最后处理其他输入；交换机在每次 step 开头也会先检查并处理已到期任务，"
  "对同一时刻多个到期任务按（deadline, 入队序号）依次 expire，避免在 done 到达后才补超时。"
  "其二是**重复请求**：同一 id 的 request 只能被接受一次，重复到达时返回 []，不得再次派发，也不得触发任何调度动作。"
  "其三是**队列纪律**：等待队列按到达顺序排列；调度时按顺序尝试，前驱未完成的任务被跳过，"
  "但不会阻塞其后已就绪的任务；节点离线时回队列的任务按其原始到达序号插回，保持先到先服务。")

# ============================================================
H1("三、调度算法设计")

H2("3.1 策略概览与选路依据")

P("项目实现五种策略。其中 static、random、round_robin、least_load 用于对照：static 在可用节点中取 ID 最小者；"
  "random 使用固定随机种子 42 在候选中随机选择；round_robin 从游标 0 开始轮询，每次成功派发后游标加一；"
  "least_load 比较 busy/capacity 的已用容量比例，比例相同再按 ID 选取。"
  "这四种策略都只看“当前哪些节点还能接活”，不判断任务能否在截止时间前完成，也不区分任务的紧迫程度。")

P("custom 策略面向评分公式 P = 0.40R + 0.25(1−L) + R×[0.20 min(1, 4/C) + 0.15J] 设计："
  "R 是按时完成率（权重最大），L 是全部请求的归一化时延，C 是单位成功成本，J 是同能力节点利用率的 Jain 指数。"
  "因此 custom 的选路依据由四部分组成：（1）用 EDF（最早截止优先）决定等待队列中先调度谁，"
  "优先处理最紧迫的任务；（2）过滤掉 now + delay ≥ deadline 的候选节点，避免做注定超时、还占用并发位并计费的派发；"
  "（3）在可行候选中综合执行耗时、费用与当前负载打分；（4）引入基于累计利用率偏差的公平项，"
  "让同一技能组内各节点的忙闲程度接近，避免热点始终压在少数节点上。")

H2("3.2 评分函数与伪代码")

P("对任务 t 与可行候选节点 v，记 window = deadline(t) − arrival(t)，"
  "util(v) = usage(v) / capacity_time(v) 为节点 v 到目前为止的累计利用率（usage 为累计 busy×时长，capacity_time 为累计容量×时长），"
  "mean_util 为同技能在线节点的平均利用率。评分函数为：")

code([
    "score(v, t) = 2.0 * delay(v) / window              # 执行耗时占允许时长的比例",
    "            + 0.6 * cost(v) / 4                    # 成本（4 为评分参考值）",
    "            + 0.5 * (busy(v) + 1) / capacity(v)    # 当前负载",
    "            + 0.5 * delay(v) / 10                  # 速度偏好",
    "            + 16.0 * (util(v) - mean_util)         # 累计利用率公平项",
])

P("候选节点必须同时满足：在线、skills 包含任务技能、符合 target（若指定）、"
  "busy < capacity、now + delay(v) < deadline(t)。选择 score 最小者，平手取 ID 较小者。调度伪代码如下：")

code([
    "function schedule(now):",
    "    ready <- [t in waiting | deps(t) subset of completed]",
    "    sort ready by (deadline(t), arrival_seq(t))        # EDF",
    "    for t in ready:",
    "        cand <- {v | v online, skill(t) in skills(v),",
    "                      target(t) in {null, v},",
    "                      busy(v) < capacity(v),",
    "                      now + delay(v) < deadline(t)}",
    "        if cand is empty: continue                     # 留在队列等后续事件",
    "        v* <- argmin_{v in cand} score(v, t)",
    "        emit [start, t, v*]; busy(v*) += 1; active[t] <- v*",
    "    end for",
    "    return emitted actions",
])

P("调度发生在 register、offline、request、done、cancel 以及 tick/超时之后；"
  "discover 只返回 found，不改变队列；重复 request 直接返回 []。"
  "当节点离线时，运行中的任务被放回等待队列并按到达序号重排，然后立即重新执行上面的调度过程，因此可以在同一个 offline 事件中返回新的 start。")

H2("3.3 复杂度分析")

P("设在线节点数为 N、等待队列长度为 W、到期堆大小为 T。每个事件至多遍历一次等待队列并对每个就绪任务扫描一次在线节点，"
  "时间复杂度的最坏情况为 O(W·N)；到期检查用最小堆，每次请求插入、每个到期任务弹出，均摊 O(log T)；"
  "快照与取消需要 O(N + W + T) 的线性扫描，快照中 waiting 的排序与重排为 O(W log W)。"
  "空间复杂度为 O(N + W + T)。在 100 节点、2000 请求的 H2 大规模场景中，custom 策略完成一次完整仿真约 0.2 秒，"
  "远低于评测对单次响应 4 秒的限制；公开 30 项用例的总运行时间在毫秒量级。")

H2("3.4 表现较差的场景（反例）")

P("custom 并非在所有场景都优于基线。在 20 个同技能节点、到达率仅 0.15 请求/秒、60 个请求、允许时长 20–80 秒的**低负载**场景中"
  "（results/counterexample.py，随机种子 686，节点参数由该种子生成），custom 的 P 反而低于 round_robin，结果见表 3。")

caption("表 3  custom 反例场景的实测指标（20 节点、60 请求、λ=0.15、种子 686）")
table(["策略", "R（按时完成率）", "L（归一化时延）", "C（单位成功成本）", "J（公平性）", "P"],
      [["random", "1.000", "0.155", "4.87", "0.451", "0.843"],
       ["round_robin", "1.000", "0.158", "4.30", "0.678", "0.898"],
       ["least_load", "1.000", "0.127", "4.17", "0.149", "0.833"],
       ["custom", "1.000", "0.047", "1.95", "0.190", "0.867"]],
      widths=[2.4, 2.8, 2.8, 3.2, 2.4, 2.0])

P("可以看到，custom 的 L=0.047、C=1.95 明显优于 round_robin 的 L=0.158、C=4.30，按时完成率也都是 1.000；"
  "但 custom 的 J=0.190 远低于 round_robin 的 0.678，0.15×J 一项相差约 0.073，"
  "超过了它在时延与成本上获得的约 0.04 的收益，最终 P 低 0.031。"
  "原因在于：低到达率时大部分节点在大部分时间处于空闲，节点间累计利用率（usage/capacity_time）的差异只有 0.001–0.01 量级，"
  "而成本项与延迟项是 0.1–1 量级，权重 16 的公平项不足以抵消“只挑便宜、快速节点”的偏好，"
  "于是任务集中在少数节点上，Jain 指数很低。"
  "这提示公平项应改为相对偏差（除以均值）或按近期利用率归一化，并且在低负载时适当降低成本权重。")

P("另一个绝对表现较差的是 H4 热点场景：20 个节点、400 个请求、80% 的请求集中在一个技能上，"
  "而该技能只有 3 个节点（容量 1–4、耗时 1–12 秒）。此时所有策略的按时完成率都只有约 35%，P 在 0.28–0.35 之间；"
  "custom 通过避免不可行派发和 EDF 把 P 从基线平均约 0.314 提升到 0.345，但无法创造额外容量，"
  "大量任务只能排队到超时。这说明调度策略只能在给定资源条件下优化，容量不足时首先要扩容或分流。")

# ============================================================
H1("四、对照实验")

H2("4.1 实验设置与原始数据")

P("四组对照实验均由 results/experiment.py 生成，模型与评测使用同一个 simulate()，"
  "只改变待测变量并保持其他条件一致；原始数据保存在 results/data/ 的 CSV 中，参数与种子记录在 params.json，"
  "图保存在 results/figures/。所有实验都让 random、round_robin、least_load、custom 四种策略运行同一批事件，"
  "每组用 2 个种子（42、1）取平均以减小随机波动。具体口径如下：")

bullet("**到达率实验（图 4）**：20 节点、5 种技能、300 个请求。先按 1 请求/秒生成到达时刻，再按比例缩放到达时间，"
       "deadline 同步平移，保持每个任务的允许时长（12–60 秒）不变。")
bullet("**节点数实验（图 5）**：请求固定为 300 个、到达率 2、种子固定；节点取同一组节点（随机种子 7 生成）的前 10/20/30/40/60 个，"
       "服务时延只对成功任务计算（交付时刻 − 到达时刻），同时统计按时完成率。")
bullet("**故障实验（图 6）**：20 节点、300 请求、到达率 4；在 t=10 秒让 0/20/40/60/80% 的节点离线，"
       "离线节点清单与故障时刻保存在 exp3_offline_nodes.json（按节点编号前 k 个选取，各技能组均有节点受影响）。")
bullet("**成本实验（图 7）**：直接使用 simulator.scenario(8, 42)，即 H8 混合业务、40 节点、600 请求；"
       "单位成功成本 = 总派发费用 ÷ 按时成功数，无成功任务记为无可用数据。")

H2("4.2 到达率对按时完成率的影响（图 4）")

picture(os.path.join(FIGS, "exp1_arrival_rate.png"), 5.9)
caption("图 4  不同到达率下的按时完成率（20 节点、300 请求、2 个种子平均）")

P("低到达率（1–8 请求/秒）时系统容量充足，四种策略的按时完成率都在 99% 以上，差距不明显。"
  "到达率升到 15 请求/秒时，random、round_robin、least_load 分别降到 93.3%、94.3%、93.7%，custom 仍为 100%；"
  "到 90 请求/秒时，三种基线约为 87.3%–87.7%，而 custom 为 99.7%。"
  "从数据看，基线策略在过载时仍按 static/轮询/最小负载把任务派给“当前可用”的节点，"
  "大量任务在到达时已经接近 deadline，即使立刻执行也来不及，却仍占用了并发位并计费；"
  "custom 先用 EDF 把紧迫任务提前，再过滤掉 now + delay ≥ deadline 的节点，把有限并发位留给真正能按时完成的任务，"
  "同时避免无效计费。需要注意的是，custom 的按时完成率高并不等于“对所有任务都更快”，"
  "它会在过载时放弃部分注定超时的任务，这些任务仍然计入全部请求（R 的分母），只是不再浪费节点资源。")

H2("4.3 节点数对平均服务时延与成功率的影响（图 5）")

picture(os.path.join(FIGS, "exp2_node_count.png"), 6.1)
caption("图 5  节点数对成功任务平均服务时延（左）与按时完成率（右）的影响")

P("节点数从 10 增到 20 时，平均服务时延从约 9.6–10.7 秒降到 5.1–5.8 秒，按时完成率从约 89% 升到 100%，"
  "说明在请求量固定时增加节点能同时改善时延和成功率。20 个节点之后，成功率已接近 100%，继续增加节点主要降低时延："
  "到 60 节点时 custom 的平均时延为 3.67 秒，least_load 为 5.27 秒，random 为 5.92 秒，收益逐渐递减。"
  "在 10 节点的紧张场景里，custom 的成功率 92.3% 高于基线的 89.0%，但平均时延 10.74 秒反而略高——"
  "这是因为它会用较慢但便宜的节点接一部分任务；在 20 节点以后，custom 的时延（5.08 秒）已低于 least_load（5.28 秒）。"
  "这组数据也回答了“时延下降是否因为拒绝了更多难任务”：20 节点后各策略成功率都接近 100%，时延下降来自容量增加，"
  "而不是靠拒绝任务换来的；而在 10 节点场景，custom 的成功率更高且时延略升，说明它更偏向“把任务做完”，"
  "并非通过少做任务来压低时延。")

H2("4.4 故障节点比例对完成率的影响（图 6）")

picture(os.path.join(FIGS, "exp3_failures.png"), 5.9)
caption("图 6  故障节点比例对按时完成率的影响（20 节点、300 请求、到达率 4、故障时刻 10 秒）")

P("故障比例为 0–20% 时四种策略的完成率都保持在 99.7%–100%；40% 故障时基线降到 96.3%–97.0%，custom 仍为 100%；"
  "60% 故障时基线为 92.7%–93.0%，custom 为 99.7%；80% 故障（16 个节点离线、只剩 4 个节点）时，"
  "random、round_robin、least_load 分别降到 63.0%、62.3%、63.7%，custom 为 70.3%。"
  "故障时刻固定在 10 秒，离线节点清单见 exp3_offline_nodes.json，每个比例下离线节点按编号顺序选取，覆盖多个技能组。"
  "从趋势看，custom 的优势在故障比例很高时更明显："
  "节点突然离线后，运行中的任务回到等待队列，custom 会立即用剩余节点改派，并优先保证紧迫任务完成；"
  "而当某个技能的全部节点都离线时，任何策略都无法完成该技能的任务，这部分任务只能排队至超时，"
  "因此 80% 故障时所有策略都出现明显下降，只是 custom 通过更合理的剩余容量分配多挽回了约 7 个百分点。")

H2("4.5 四种策略的单位成功任务成本（图 7）")

picture(os.path.join(FIGS, "exp4_cost.png"), 5.6)
caption("图 7  同一业务输入（H8 混合业务、40 节点、600 请求、种子 42）下的单位成功任务成本")

P("在完全相同的 H8 业务输入下，random、round_robin、least_load 的按时完成率分别为 93.5%、90.7%、93.5%，"
  "单位成功成本分别为 5.932、5.945、5.487；custom 的按时完成率为 98.5%，单位成功成本为 4.765，"
  "是四种策略中最低的。random 与 least_load 都完成了 561 个任务，least_load 比 random 每个成功任务便宜约 0.45 单位，"
  "与课程讲义中 H8 的示例数据（561 个任务、least_load 便宜约 0.45）一致，说明本地实验口径与课程评测一致。"
  "custom 的优势来自三点：一是对高失败风险的任务不再盲目派发，减少了“付费但不算成功”的派发；"
  "二是更偏向性价比较高的节点；三是通过公平项把负载分散到更多节点，降低了排队与超时。"
  "需要注意的是，成本最低并不等于总花费最低——custom 的总费用 2816 是四种策略中最低的，"
  "而成功数最多（591 个）；这在存在失败与重试时更能体现策略价值。")

H2("4.6 结果汇总与可信度")

caption("表 4  四组对照实验的关键实测数据（2 个种子平均，编号与图 4–图 7 对应）")
table(["实验", "变量取值", "关键实测", "结论"],
      [["到达率（图 4）", "1 → 90 请求/秒",
        "90 请求/秒：基线 87.3–87.7%，custom 99.7%",
        "过载时 EDF + 截止期可行性过滤显著提高按时完成率"],
       ["节点数（图 5）", "10 → 60 个",
        "10 节点时延约 9.6–10.7 秒、成功率 89.0–92.3%；60 节点时延 3.67–5.92 秒、成功率 100%",
        "增加节点同时降低时延与提高成功率，收益递减；custom 时延最低"],
       ["故障比例（图 6）", "0 → 80%",
        "80% 故障：基线 62.3–63.7%，custom 70.3%；60% 故障：custom 99.7%",
        "故障比例越高，改派与调度策略的差别越大"],
       ["单位成功成本（图 7）", "H8，40 节点/600 请求",
        "random 5.932、round_robin 5.945、least_load 5.487、custom 4.765；完成率 93.5/90.7/93.5/98.5%",
        "custom 在完成率更高的同时单位成本更低"]],
      widths=[2.6, 3.0, 6.6, 5.6])

P("所有原始数据（CSV）、脚本（experiment.py、counterexample.py）、参数（params.json）与图均保存在 results/，"
  "种子固定，重复执行可得到相同的数值；H8 结果与课程讲义示例的 561 个成功任务、0.45 成本差完全吻合；"
  "另外在本地 8 类基础场景（每组 10 个种子 0–9）上，custom 的平均 P 为 0.807，"
  "三种基线平均为 0.734，其中 H5、H7、H8 单组领先超过 0.10。")

# ============================================================
H1("五、AI 协作与独立验证")

P("项目允许使用 AI 工具辅助需求理解、设计、测试、编码和调试，但要求保留 AI_LOG.md，并能解释每个模块的原理与代码。"
  "本项目的 AI 使用遵循“先写验收条件，再让 AI 给方案，逐条验证后决定采纳或拒绝”的方式，详细记录见 docs/AI_LOG.md。"
  "表 5 摘录了几次影响较大的协作与修正。")

caption("表 5  AI 协作记录摘要（完整版见 docs/AI_LOG.md）")
table(["问题", "AI 建议", "采纳 / 拒绝及理由", "验证证据"],
      [["如何建模事件与状态", "任务分为 waiting/running/终态，step() 只依据当前事件决策", "采纳；符合“按当前事件在线决策”的要求", "公开用例 30/30"],
       ["到期任务检查", "用最小堆按（deadline, 序号）保存到期任务，step 开头统一 expire；done 只接受当前执行者", "采纳；避免每个事件 O(任务数) 扫描，且保证同刻先到期再完成", "公开用例 25、30；G2 仿真约 0.2 秒"],
       ["公平项如何度量", "初版用瞬时 (busy+1)/capacity", "拒绝：低容量节点长期闲置、J≈0.5；改为累计 usage/capacity_time 的利用率偏差", "G1 的 J 由约 0.71 升至 0.8+，P 提高约 0.02"],
       ["custom 是否使用 EDF", "等待队列按 deadline 升序，只调度前驱已完成的任务", "采纳：G5 的 P 从 0.628 升到 0.691；G4 仅从 0.287 降到 0.280", "results/experiment.py 的 8 组 × 3 种子对比"],
       ["权重如何确定", "在 8 组场景、3 个种子上做坐标搜索，最终取延迟 2.0、成本 0.6、负载 0.5、速度 0.5、公平 16.0", "采纳；平均 P 从 0.749 提升到 0.773", "调参脚本与结果（见 AI_LOG）"],
       ["是否只报告有利场景", "补充低负载反例与 H4 热点分析", "采纳；如实记录 custom 在低负载下 P 低于 round_robin 的场景", "results/counterexample.py、表 3"],
       ["如何证明测试不是“写死的”", "先写 6 个测试，在未实现时运行得到 6 个失败，再实现功能使它们通过", "采纳；失败与通过日志都保留", "results/test_fail_before.txt、results/evidence/unit_tests_after.txt"]],
      widths=[3.0, 5.2, 5.8, 3.6])

P("独立验证方面，除公开用例 30/30 和自拟测试 6/6 外，我还做了三类交叉检查："
  "（1）把 H8 的随机/最小负载结果与讲义示例逐项对照，成功数 561、成本差 0.45 均一致；"
  "（2）对四个实验点重复运行，种子固定时结果完全一致；"
  "（3）检查协议边界：重复请求返回 []、取消先返回 cancelled 再 start、离线后旧回执被忽略、截止时刻先过期再完成，"
  "这些都能在公开用例、自拟测试和操作台 demo 中观察到。"
  "AI 没有接触任何隐藏评测文件（评测端只运行 student.py，隐藏场景与种子在教师端），"
  "本报告中的所有结果都来自本地可复现实验。")

# ============================================================
H1("六、结论与不足")

P("本项目实现了一台面向 AI Agents 的应用层任务交换机：它把电话交换中的寻址、接续、控制与计费映射为"
  "能力发现、并发位占用、任务状态迁移与派发计费，支持注册、能力查询、排队、前驱依赖与并行汇合、取消、超时、"
  "节点离线改路、旧回执丢弃与重复请求忽略等完整行为。公开用例 30/30 通过，自拟测试 6/6 通过（保留先失败后通过的记录）；"
  "在本地 8 类基础场景上，custom 策略的平均 P 为 0.807，优于三种基线的 0.734；H8 混合业务上完成率 98.5%、"
  "单位成功成本 4.765，均优于基线，且与课程讲义示例数据一致。")

P("不足主要有三点：第一，操作台是终端界面，拓扑与路径以文本和事件日志呈现，没有图形化拓扑；"
  "第二，custom 的公平性度量在低负载时区分度不足，存在 P 低于 round_robin 的反例，公平项需要进一步归一化；"
  "第三，隐藏评测的场景分布与本地基础场景不同，本地的调参结果不一定在所有隐藏场景上保持同样优势，"
  "这也是下一步要针对“快而贵/慢而便宜、分批离线恢复、紧截止期”等分布继续验证的方向。")

# ---------------- 参考文献 ----------------
H1("参考文献")
for ref in [
    "[1] 课程组. AgentSwitch 期末项目任务书（PRD）[Z]. 深圳大学, 2026.",
    "[2] 课程组. AgentSwitch 事件与动作协议（PROTOCOL.md）[Z]. 深圳大学, 2026.",
    "[3] 课程组. AgentSwitch 评测规则（SCORING.md）[Z]. 深圳大学, 2026.",
    "[4] 课程组. 现代交换原理期末项目 AgentSwitch 学生操作与评分细则（PPT）[Z]. 深圳大学, 2026.",
]:
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.2
    r = p.add_run(ref)
    set_font(r, "宋体", 9.5)

# ---------------- 附录 ----------------
H1("附录：交付文件清单")
caption("表 6  仓库与提交材料清单")
table(["文件 / 目录", "内容"],
      [["student.py", "交换机核心：状态机、队列、资源、五种策略；评测只提取此文件"],
       ["frontend/console.py、frontend/README.md", "终端操作台及启动方式（python frontend/console.py，--demo 演示故障改路）"],
       ["student_tests/test_switch.py、README.md", "6 个自拟测试与 TDD 记录"],
       ["docs/SPEC.md、PLAN.md、AI_LOG.md、ACCEPTANCE.md", "规格、计划、AI 协作记录、验收记录（含命令、证据路径、提交编号）"],
       ["results/experiment.py、data/、figures/", "四组对照实验脚本、原始 CSV/参数 JSON、图 4–图 7"],
       ["results/counterexample.py、data/counterexample.csv", "custom 的低负载反例（表 3）"],
       ["report/REPORT.docx、make_diagrams.py、diagrams/", "本报告，以及架构图、成功/故障时序图的生成脚本与图片"],
       ["PR", PR_URL + "（标题：现代交换期末-姚智烁-2024280127，目标 jwentong/final_project:main）"]],
      widths=[6.0, 11.8])

P("以上材料均已推送到 PR 的 my-switch 分支；公开仓库不包含手写签名或签名扫描件，签名页按课程通知另行提交。"
  "报告纸质版按 A4 双面打印，在课程规定时间提交。")

doc.save(REPORT)
print("saved", REPORT, os.path.getsize(REPORT))
