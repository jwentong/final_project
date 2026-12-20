"""用学校模板生成 report/REPORT.docx 正文（不修改封面两页）。

运行：python report/fill_report.py
依赖：python-docx（仅用于生成报告，不影响 student.py 只用标准库的约束）。
"""
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
DOCX = ROOT / "report" / "REPORT.docx"
FIG = ROOT / "results" / "figures"


# ---------------- 基础样式工具 ----------------
def set_run_font(run, size=10.5, bold=False, name_cn="宋体", name_en="Times New Roman",
                 color=None):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.name = name_en
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name_cn)
    if color is not None:
        run.font.color.rgb = RGBColor(*color)


def body(doc, text, size=10.5, bold=False, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
         indent=True, first_line=True, space_after=4, line=1.5):
    p = doc.add_paragraph()
    p.alignment = align
    pf = p.paragraph_format
    pf.line_spacing = line
    pf.space_after = Pt(space_after)
    pf.space_before = Pt(0)
    if indent:
        pf.left_indent = Cm(0)
    if first_line:
        pf.first_line_indent = Pt(size * 2)
    r = p.add_run(text)
    set_run_font(r, size=size, bold=bold)
    return p


def heading(doc, text, level=1):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(10 if level == 1 else 6)
    pf.space_after = Pt(4)
    pf.line_spacing = 1.3
    pf.keep_with_next = True
    size = 14 if level == 1 else 12
    r = p.add_run(text)
    set_run_font(r, size=size, bold=True, name_cn="黑体", name_en="Times New Roman")
    return p


def caption(doc, text, size=9):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.space_before = Pt(2)
    pf.space_after = Pt(8)
    pf.line_spacing = 1.0
    r = p.add_run(text)
    set_run_font(r, size=size, bold=False, name_cn="宋体")
    return p


def figure(doc, path, width_cm=14.5, cap=None):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.space_before = Pt(4)
    pf.space_after = Pt(2)
    pf.keep_with_next = True
    run = p.add_run()
    run.add_picture(str(path), width=Cm(width_cm))
    if cap:
        caption(doc, cap)


def shade(cell, hexcolor="DCE6F1"):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hexcolor)
    tcPr.append(shd)


def table(doc, headers, rows, widths=None, font_size=9.5, header_fill="DCE6F1"):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = t.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h)
        set_run_font(r, size=font_size, bold=True, name_cn="黑体")
        shade(hdr[i], header_fill)
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i > 0 else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(str(val))
            set_run_font(r, size=font_size)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    # 表后留一点空
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.0
    return t


def bullet(doc, text, size=10.5):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.left_indent = Cm(0.74)
    pf.first_line_indent = Cm(-0.37)
    pf.line_spacing = 1.4
    pf.space_after = Pt(2)
    r = p.add_run("• " + text)
    set_run_font(r, size=size)
    return p


def code_block(doc, lines, size=8.5):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pf = p.paragraph_format
    pf.left_indent = Cm(0.5)
    pf.line_spacing = 1.0
    pf.space_before = Pt(2)
    pf.space_after = Pt(6)
    for i, line in enumerate(lines):
        if i:
            p.add_run().add_break()
        r = p.add_run(line)
        set_run_font(r, size=size, name_cn="宋体", name_en="Consolas")
    return p


def add_body(doc):
    # 正文另起一页
    pb = doc.add_paragraph()
    pb.add_run().add_break(WD_BREAK.PAGE)

    # ================= 摘要 =================
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(10)
    r = p.add_run("面向 AI Agents 的智能交换网络设计与仿真——AgentSwitch")
    set_run_font(r, size=16, bold=True, name_cn="黑体")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(12)
    r = p.add_run("摘要")
    set_run_font(r, size=11, bold=True, name_cn="黑体")

    body(doc,
         "本文把传统电话交换的“号码—信令—接续—话路—释放—话单”映射到面向 AI Agents 的任务交换网络，"
         "设计并实现了一台应用层交换机 AgentSwitch。交换机接收只描述能力需求（skill）与截止时间的任务，"
         "维护注册表与能力索引，按能力或节点 ID 发现服务节点，在有限并发容量下完成排队、前驱依赖、"
         "故障改路、取消与超时处理，并以 static、random、round_robin、least_load 与自定义 custom 五种策略选择执行节点。"
         "底层分组网络只负责可靠传送事件与动作；应用层交换机负责决定由谁执行、何时执行以及失败后怎么办。"
         "公开协议测试 30/30 通过；8 类仿真场景均无协议错误；自拟 7 项测试保留了两个版本先失败后通过的真实记录。"
         "在到达率、节点数、故障比例与单位成功成本四组对照实验中，custom 策略在 10 请求/秒时按时完成率 48.0%，"
         "高于基线策略的 31.8%–32.5%，单位成功成本 3.22，低于基线的 4.73–4.79；同时实验也暴露了 custom "
         "在低负载下公平性偏低的反例。")
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.line_spacing = 1.4
    r = p.add_run("关键词：")
    set_run_font(r, size=10.5, bold=True, name_cn="黑体")
    r = p.add_run("现代交换；任务交换；信令；路由选择；排队调度；离散事件仿真")
    set_run_font(r, size=10.5)

    # ================= 1 原理比较 =================
    heading(doc, "1 原理比较：从电话交换到任务交换")
    body(doc,
         "电话通信中，主叫只知道被叫号码；交换机通过号码分析确定出局路由，用信令建立与释放连接，"
         "在通话期间占用话路资源，并按话单计费。AgentSwitch 面对的场景与之同构：请求方只知道自己需要某种能力"
         "（例如 math），并不知道哪个节点能够执行、当前是否繁忙、费用多少。因此可以把交换机实现为一台应用层"
         "的任务交换设备，其概念对应见表 1。")
    caption(doc, "表 1 电话交换概念与 AgentSwitch 的对应关系")
    table(doc,
          ["电话交换概念", "AgentSwitch 中的体现"],
          [
              ["号码", "节点 ID（请求中的 target 字段）或能力名 skill"],
              ["号码分析 / 选路", "按 skill 过滤在线、能力匹配且空闲的节点，再由调度策略选出一个节点"],
              ["信令", "事件流：register、offline、discover、request、done、cancel、tick"],
              ["接续", "request 触发 start 动作，占用目标节点的一个并发位"],
              ["话路", "活动会话表 active[task_id] = node_id，表示一条正在执行的“话路”"],
              ["释放", "result、expire、cancelled、reject 或故障改路时归还并发位"],
              ["话单与计费", "每次 start 立即按节点 cost 计费，改路重试的费用也计入"],
          ],
          widths=[3.5, 12.0], font_size=9.5)

    body(doc,
         "下面用 PRD 的故障路径演示一次交换：A、B 都支持 math，各有一个并发位；T1 在第 1 秒到达，"
         "截止时间为第 10 秒。正常路径中 T1 派给 A，第 5 秒收到 A 的回执并交付一次；故障路径中 A 在第 3 秒下线，"
         "交换机立即把 T1 改派给 B 并返回 [\"start\",\"T1\",\"B\"]；第 5 秒 A 的旧回执到达时被忽略（返回空列表）；"
         "第 7 秒收到 B 的回执才返回 [\"result\",\"T1\"]。两条路径共有的状态变化为：等待 → 占用 A → （A 下线，回退）→ 占用 B → 交付并释放，"
         "如图 1 所示。")

    # 时序图（用表格模拟）
    caption(doc, "图 1 一次成功交换与一次故障改路时序（第 1–7 秒）")
    table(doc,
          ["仿真时刻", "正常路径", "故障路径"],
          [
              ["第 1 秒", "T1 到达，request → [start, T1, A]", "T1 到达，request → [start, T1, A]"],
              ["第 3 秒", "A 继续执行", "A 下线（offline）→ [start, T1, B]，T1 占用位从 A 转到 B"],
              ["第 5 秒", "收到 A 回执 done → [result, T1]，释放 A", "A 的旧回执到达 → []（被忽略，仍由 B 执行）"],
              ["第 7 秒", "无活动任务（active 为空）", "收到 B 回执 done → [result, T1]，释放 B 并唯一交付"],
          ],
          widths=[2.2, 6.6, 6.7], font_size=9)

    body(doc,
         "底层分组传输与应用层调度承担不同职责。底层分组网络的任务是把事件消息与动作消息可靠送达（在本项目中体现为"
         "worker.py 与 channel.py 通过标准输入输出交换 JSON 行），它不关心任务由谁执行、是否超时；"
         "应用层交换机（student.py 中的 Switch）维护注册表、能力索引、等待队列、活动会话与已完成集合，"
         "在收到当前事件时依据能力、容量、截止时间和历史负载在线做出派发、拒绝、改路或释放决策。"
         "仿真器（simulator.py）独立推进时钟、校验每条动作是否合法并独立计费，使交换机无法绕过调度直接伪造结果。")

    # ================= 2 架构与协议 =================
    heading(doc, "2 架构与协议")
    body(doc,
         "系统分为四层：评测端事件源（仿真器或操作台）→ 协议通道（worker.py 逐行 JSON）→ 交换机核心（student.py 的 Switch）"
         "→ 本地模拟节点。交换机对外只暴露两个接口：step(event) 处理一个事件并返回动作列表（无动作返回空列表），"
         "snapshot() 返回 {\"online\": 升序在线节点,\"waiting\": 入队顺序等待任务,\"active\": {任务:执行节点}}。"
         "全部核心代码只依赖 Python 3.12 标准库与 baselines.choose。")
    body(doc,
         "事件与状态转换规则如下：register 新增或更新节点（能力、容量、时延、费用），更新时保留已有占用 busy，"
         "随后尝试调度等待任务；offline 移除节点并把其正在执行的任务按入队次序放回等待队列、立即改路；"
         "discover 返回在线且能力匹配的节点 ID 升序列表（包含忙节点），可带 target 过滤；"
         "request 对重复任务 ID 直接返回空列表，无能力匹配节点立即 reject，否则进入等待队列并尝试派发；"
         "done 仅在接受当前执行节点且任务仍活跃时返回 result，随后调度等待任务；"
         "cancel 对尚未结束的任务返回 cancelled、释放占用，并继续调度；"
         "tick 检查所有到期任务返回 expire 并释放占用，再做静默清理与调度。")
    body(doc,
         "资源约束方面：每个节点有并发容量 capacity 与当前占用 busy，busy<capacity 才可派发；每次 start 立即计费 cost，"
         "完成时刻为“当前时间 + delay”，必须在 deadline 之前交付；等待队列先到先服务，前驱未全部成功的任务被跳过而不阻塞其后的可执行任务；"
         "终态动作（result/cancelled/expire）先返回，再调度已就绪的等待任务；同一时刻按 tick（到期）、done（完成）、其他输入的次序处理。"
         "这些规则保证每条动作都可通过协议校验。")
    body(doc,
         "操作台位于 frontend/，用 Python 标准库 http.server 实现，直接驱动同一个 Switch 实例：每个按钮（注册/下线节点、发起请求、取消、发现、"
         "推进时钟、切换策略、重置）都把事件交给 Switch.step()，界面上的节点占用率、等待队列、活动话路、任务路径与事件日志全部来自 snapshot() "
         "和真实的 step() 动作。拓扑图用 SVG 画出在线节点、占用比例内环以及活动任务到执行节点的连线。"
         "启动命令为 python frontend/server.py，浏览器访问 http://127.0.0.1:8000；已验证：static 下 T1 派给 A，下线 A 后立即改派 B 并在 trace 中留下两次派发记录。")

    # ================= 3 算法设计 =================
    heading(doc, "3 算法设计与自定义策略")
    body(doc,
         "基准策略由 baselines.choose 提供：static 取可用节点中 ID 最小者；least_load 按 busy/capacity 最小、再按 ID 选择；"
         "round_robin 用从 0 开始的游标在候选表中轮转，每次成功派发后游标加一；random 使用固定种子 42 的随机数发生器。"
         "自定义 custom 策略的排序依据是可感知代价的三个分量：归一化预计时延、单位并发成本与加入后的负载比例。"
         "伪代码如下：")
    code_block(doc, [
        "function CUSTOM(candidates, task, now):",
        "  best ← none; bestKey ← none",
        "  for node in candidates:",
        "    finish ← now + node.delay",
        "    if finish ≥ task.deadline: continue        // 必不可能按时完成，跳过",
        "    lat ← (finish − task.submitted) / max(1, task.deadline − task.submitted)",
        "    cost ← node.cost / 4                         // 以 4 为参考成本归一化",
        "    load ← (node.busy + 1) / max(1, node.capacity)  // 加入后的负载比例",
        "    key ← lat + cost + load                     // 权重均为 1",
        "    if key < bestKey: best ← node; bestKey ← key",
        "  return best                                   // 同 key 时取 ID 靠前者",
    ], size=8.5)
    body(doc,
         "时间复杂度：设等待队列长度为 Q，单个事件派发时对队列做一次扫描，每个就绪任务在能力索引给出的候选集（规模为 C）中按 O(C) "
         "选路，因此单事件最坏 O(Q·C)；register/offline 维护能力索引为 O(能力数)。在 100 节点、2000 请求的规模下运行时间远小于 4 秒限制。"
         "custom 的权重通过隐藏评分指标 P 的网格搜索选取：在 3 组种子 × 8 类场景上，权重 (2.0,0.5,0.5) 的平均 P 为 0.7642，"
         "均匀权重 (1.0,1.0,1.0) 为 0.7585，最终取均匀权重以保持可解释性并避免对特定场景过拟合。")
    body(doc,
         "custom 可能表现较差的场景：① 所有候选节点的费用与容量接近、时延方差很小时，加权和退化为近似轮询，相比 least_load 没有优势；"
         "② 任务允许时长非常紧（deadline − now 接近最小 delay）时，过滤掉 finish≥deadline 的节点后可能只剩昂贵节点，成本反而上升；"
         "③ 低负载且节点费用差异较大时，custom 总把任务送往最便宜的节点，该节点成为热点，Jain 公平性下降（实验 1 中 0.5 请求/秒时为 0.62，"
         "低于 least_load 的 0.73）。")

    # ================= 4 对照实验 =================
    heading(doc, "4 对照实验")
    body(doc,
         "实验脚本位于 results/run_experiments.py，调用 simulator.simulate 并通过进程内真实 Switch 驱动，每个实验点固定业务输入与随机种子 42，"
         "分别运行 random、round_robin、least_load、custom 四种策略，原始数据保存在 results/data/*.csv。"
         "实验 1 固定 20 个窄域节点（5 种能力各 4 个，时延 8–18 秒，容量 1–2），把请求到达时间按比例缩放、截止时间随之平移，保持每个任务的允许时长不变。")

    figure(doc, FIG / "fig1_arrival_rate.png", 14.0,
           "图 2 到达率与按时完成率（20 节点，400 请求，seed=42）")
    body(doc,
         "图 2 显示：到达率 0.5 请求/秒时四策略完成率都接近 100%；随着到达率升至 10 请求/秒，random、round_robin、least_load 分别降至 32.2%、31.8%、32.5%，"
         "而 custom 仍保持 48.0%。原因是基线策略不感知节点时延与费用，高负载下会把任务派往慢节点导致排队时间超过允许时长；"
         "custom 优先选择时延短、单位并发成本低的节点，在同样的截止时间下能完成更多任务。趋势上四条曲线都随负载上升而下降，这是排队论中的饱和现象。")

    figure(doc, FIG / "fig2_nodes_latency.png", 14.0,
           "图 3 节点数量与平均服务时延（左轴：成功任务 交付时刻−到达时刻 均值；右轴：random 成功率）")
    body(doc,
         "图 3 中，节点数从 4 增至 20 时，成功任务的平均服务时延从 26.15 秒降到约 8.6 秒，同时右轴成功率从 28.3% 升到 98.7%。"
         "仅看时延下降容易得出“增加节点可降低时延”的结论，但必须同时检查成功率：节点少时有大量任务被拒绝或超时未计入成功集合，"
         "成功任务往往是排队时间较短的样本；成功率同步上升说明时延下降来自容量增加而非样本筛选。另外 custom 在节点较少时成功率更高"
         "（4 节点：31.7% 对 28.3%），但成功任务的平均等待反而略高（27.42 秒 对 26.15 秒），说明它换取了更多成功任务。")

    figure(doc, FIG / "fig3_fault_ratio.png", 14.0,
           "图 4 故障节点比例与完成率（20 节点，300 请求，故障时刻在 1–80 秒随机，不恢复，seed=42）")
    body(doc,
         "图 4 中，故障比例从 0% 增至 60% 时完成率基本维持在 93%–96%，因为每种能力有 4 个冗余节点，被中断的任务会退回队列并由其余节点接管；"
         "80% 时完成率降至约 88%–90%，90% 时降至 82%–84% 且策略间差距缩小，custom 全程略高约 1–3 个百分点。"
         "需要说明的是，实验 3 的故障节点不恢复，与 simulator.scenario(6) 的“离线后 20 秒恢复”不同，因此下降更明显。")

    figure(doc, FIG / "fig4_cost_per_success.png", 14.0,
           "图 5 各策略单位成功任务成本（到达率实验聚合；无成功任务时无可用数据）")
    figure(doc, FIG / "fig4b_cost_nodes.png", 14.0,
           "图 6 各策略单位成功任务成本（节点数实验聚合；无成功任务时无可用数据）")
    body(doc,
         "图 5 与图 6 显示 custom 的单位成功任务成本平均为 3.22（到达率实验）与 5.04（节点数实验），"
         "明显低于 random（4.79 / 5.51）、round_robin（4.77 / 5.51）与 least_load（4.73 / 5.51）。"
         "原因是基线策略的选路不感知费用：random 与 round_robin 近似按节点数平均分摊，least_load 只看占用比例，"
         "而 custom 会把任务优先分配给 cost/capacity 低的节点。反例是当所有候选都昂贵且时延接近时，"
         "custom 的成本优势会消失；高负载下它集中使用便宜节点，也拉低了公平性。若某实验点没有任何成功任务，"
         "脚本把 cost 置空并在图中标注“无可用数据”，不参与均值与折线计算。")

    # ================= 5 测试与验证 =================
    heading(doc, "5 测试、验收与 AI 协作")
    body(doc,
         "公开测试 python run_public_tests.py 逐事件校验动作与快照，当前实现 30/30 通过（50.00/50）。"
         "自拟测试位于 student_tests/test_switch.py，共 7 项，覆盖故障改路、取消顺序、旧回执忽略、同刻到期优先、前驱并行汇合、"
         "重复注册与重复请求、满载排队与释放调度、发现/轮询/随机种子。真实记录了先失败后通过的过程：")
    caption(doc, "表 2 自拟测试先失败后通过记录")
    table(doc,
          ["版本", "提交", "自拟测试", "公开测试", "证据"],
          [
              ["v1 初版（仅注册/发现/转发/基础排队/超时）", "203f60a", "2/7", "23/30", "student_tests/logs/fail_before_v1.txt"],
              ["v2 修复故障改路、前驱依赖、取消与完成后调度", "6b9b9a1", "7/7", "30/30", "student_tests/logs/pass_after_v2.txt"],
          ],
          widths=[6.2, 1.9, 1.6, 1.6, 4.2], font_size=9)
    body(doc,
         "v1 失败的 5 项对应真实缺陷：offline 把任务从 active 删除后未放回队列改路；request 派发未检查前驱是否成功；"
         "done/cancel 后未继续调度等待队列；round_robin 游标未在成功派发后递增。v2 修复后全部通过，且公开测试从 23/30 升至 30/30。"
         "另外对 8 类场景分别运行 demo.py --group 1..8，四种策略均无协议异常，custom 的隐藏评分指标 P 在每组均高于三种基线。"
         "配置版本：Python 3.12，提交编号以 report/REPORT.docx 生成时的 my-switch 分支 HEAD 为准，完整 AI 协作记录见 docs/AI_LOG.md。")
    body(doc,
         "AI 协作方面：使用 Claude Code 辅助阅读 PRD/PROTOCOL、按“先写 SPEC/PLAN → 实现 → 测试 → 实验 → 报告”的流程推进。"
         "AI 提出的方案包括：用能力索引加等待队列的单文件状态机、custom 三项加权选路、操作台用标准库 http.server 直接驱动同一 Switch、"
         "实验脚本固定种子并用 CSV 保存原始数据。其中自定义权重的网格搜索结论被采纳为“均匀权重 + 可解释说明”，"
         "而对“为省时先只做 static”的建议予以拒绝，因为隐藏评分使用 custom。每条建议的验证结果与提交编号记录在 docs/AI_LOG.md。")

    # ================= 参考文献 =================
    heading(doc, "参考文献")
    refs = [
        "课程任务书：AgentSwitch 期末项目任务书（PRD），现代交换原理课程，2026。",
        "课程协议：PROTOCOL.md 与 SCORING.md，EXP_05---Modern_Switching_Final_Experiment 仓库。",
        "课程评测程序：simulator.py、baselines.py、worker.py、public_cases.py，教师提供原版。",
        "Banks J, Carson J, Nelson B L, Nicol D M. Discrete-Event System Simulation. Prentice Hall.",
        "Python 3.12 标准库文档：http.server、json、random（访问日期 2026-12-20）。",
    ]
    for i, ref in enumerate(refs, 1):
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing = 1.3
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.left_indent = Cm(0.74)
        p.paragraph_format.first_line_indent = Cm(-0.74)
        r = p.add_run(f"[{i}] {ref}")
        set_run_font(r, size=9.5)


def main():
    doc = Document(str(DOCX))
    # 防止重复追加
    texts = [p.text for p in doc.paragraphs]
    if any("关键词：" in t for t in texts):
        print("REPORT.docx 已包含正文，跳过生成。")
        return
    add_body(doc)
    doc.save(str(DOCX))
    print("已写入 report/REPORT.docx，段落数：", len(doc.paragraphs), "表格数：", len(doc.tables))


if __name__ == "__main__":
    main()
