"""基于学校答题纸模板 report/REPORT_TEMPLATE.docx 填写完整期末项目报告。

运行：python report/build_report.py
正文数据全部来自 results/raw_data.json 与实测记录，不手写编造数值。
版式约定：
  - 签名页（答题纸封面 + 诚信承诺书）完全沿用模板固定格式，仅填学号姓名，签名留空；
  - 签名页独立为第 1 节，后接一个空白页为第 2 节，两节均不显示页码；
  - 报告正文为第 3 节，页码从 1 重新编号，页脚沿用模板的居中「第 X 页  共 Y 页」格式，
    其中 Y 为报告正文节页数（SECTIONPAGES 域），与「报告部分从第 1 页起」一致。
"""
import json
from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "report" / "REPORT.docx"
FIG = ROOT / "report" / "figures"
RES = ROOT / "results"
RAW = json.loads((RES / "raw_data.json").read_text(encoding="utf-8"))


def set_font(run, name="宋体", size=10.5, bold=False, color=None):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), name)


def para(doc, text, size=10.5, bold=False, name="宋体",
         align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=6, indent=True):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.line_spacing = 1.3
    p.paragraph_format.space_after = Pt(space_after)
    if indent and align in (None, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.JUSTIFY):
        p.paragraph_format.first_line_indent = Pt(size * 2)
    set_font(p.add_run(text), name, size, bold)
    return p


def heading(doc, text, level=1):
    sizes = {1: 15, 2: 12.5, 3: 11}
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(12 if level == 1 else 8)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    set_font(p.add_run(text), "黑体", sizes[level], True, (20, 40, 80))
    return p


def code_block(doc, text):
    lines = text.strip("\n").splitlines()
    for idx, line in enumerate(lines):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.left_indent = Cm(0.5)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.15
        if idx < len(lines) - 1:
            p.paragraph_format.keep_with_next = True
        pPr = p._p.get_or_add_pPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:fill"), "F3F4F6")
        pPr.append(shd)
        set_font(p.add_run(line if line else " "), "Consolas", 9, False, (40, 40, 40))


def table(doc, headers, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    t._tbl.tblPr.append(layout)
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        c.text = ""
        c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(2)
        set_font(p.add_run(str(h)), "黑体", 9, True)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            c = cells[i]
            c.text = ""
            c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(2)
            set_font(p.add_run(str(v)), "宋体", 9)
    if widths:
        for r in t.rows:
            for i, w in enumerate(widths):
                r.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def figure(doc, path, caption, width=14.2):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(path), width=Cm(width))
    cp = para(doc, caption, size=9.5, align=WD_ALIGN_PARAGRAPH.CENTER,
              space_after=10, indent=False)
    for r in cp.runs:
        r.font.color.rgb = RGBColor(80, 80, 80)


def fmt(v, digits=1, suffix=""):
    if v is None:
        return "无可用数据"
    return f"{v:.{digits}f}{suffix}"


def section_props(base, start=None):
    """生成分节属性：新页开始，不显示页码；start 不为空时重启页码。"""
    s = deepcopy(base)
    for tag in ("w:headerReference", "w:footerReference", "w:type", "w:pgNumType"):
        for e in s.findall(qn(tag)):
            s.remove(e)
    t = OxmlElement("w:type")
    t.set(qn("w:val"), "nextPage")
    s.insert(0, t)
    if start is not None:
        pn = OxmlElement("w:pgNumType")
        pn.set(qn("w:start"), str(start))
        cols = s.find(qn("w:cols"))
        if cols is not None:
            s.insert(list(s).index(cols), pn)
        else:
            s.append(pn)
    return s


def build():
    doc = Document(ROOT / "report" / "REPORT_TEMPLATE.docx")
    base_sect = doc.element.body.find(qn("w:sectPr"))

    # 模板固定部分：只填写答题纸封面身份信息；签名与日期保持空白
    t = doc.tables[0]
    t.rows[1].cells[1].text = "2024280203"
    t.rows[1].cells[6].text = "关乐宜"

    # 第 1 节：签名页独立成节，无页码
    sig_p = doc.paragraphs[11]._p  # 模板「学生签名：____  日期：____」段落
    sig_p.get_or_add_pPr().append(section_props(base_sect))

    # 第 2 节：空白页（仅一个空段落），无页码
    blank_p = OxmlElement("w:p")
    blank_pPr = OxmlElement("w:pPr")
    blank_pPr.append(section_props(base_sect))
    blank_p.append(blank_pPr)
    body = doc.element.body
    body.insert(list(body).index(base_sect), blank_p)

    # 第 3 节（文档末尾 sectPr）：页码从 1 重启，保留模板居中页脚样式
    for e in base_sect.findall(qn("w:pgNumType")):
        base_sect.remove(e)
    pn = OxmlElement("w:pgNumType")
    pn.set(qn("w:start"), "1")
    cols = base_sect.find(qn("w:cols"))
    if cols is not None:
        base_sect.insert(list(base_sect).index(cols), pn)
    else:
        base_sect.append(pn)
    # 总页数按报告正文节统计，避免「第 1 页 共 11 页」的口径错位
    for rel in doc.part.rels.values():
        if "footer" in rel.reltype:
            fp = rel.target_part
            el = getattr(fp, "element", None)
            if el is not None:
                for instr in el.iter(qn("w:instrText")):
                    if instr.text and "NUMPAGES" in instr.text:
                        instr.text = instr.text.replace("NUMPAGES", "SECTIONPAGES")

    # 报告正文（主标题、副标题均居中）
    para(doc, "面向 AI Agents 的智能交换网络设计与仿真——AgentSwitch",
         size=18, bold=True, name="黑体", align=WD_ALIGN_PARAGRAPH.CENTER,
         space_after=4, indent=False)
    para(doc, "关乐宜　学号 2024280203　现代交换原理期末项目",
         size=10.5, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=14, indent=False)

    # 一、原理比较
    heading(doc, "一、项目概述与交换原理比较")
    para(doc, "数字程控电话交换的核心任务是按被叫号码在多条话路中建立一条物理连接，通话结束后释放资源并形成话单。"
              "AgentSwitch 把这一机制迁移到应用层：平台把数学、检索、代码、分析等任务派发给具备相应能力、"
              "尚有并发余量且能在截止期前完成的模拟 Agent 节点。两者的对象从「话路」变为「并发位」，"
              "从「号码分析」变为「能力匹配与选路」，但控制面与资源面分离、建立—保持—释放的状态机思想完全一致。")
    table(doc, ["电话交换要素", "AgentSwitch 对应机制", "实现位置"], [
        ["号码与号码表", "节点 ID 与能力索引（skills / discover）", "Switch.nodes、_discover"],
        ["信令（拨号、振铃）", "事件—动作协议（register/request/done/offline/cancel/tick/discover）", "Switch.step"],
        ["号码分析与路由", "指定派发、静态排序、随机、轮询、最小负载、custom", "Switch._choose、baselines.choose"],
        ["接续与话路占用", "start 动作占用节点一个并发位（busy < capacity）", "Switch._schedule"],
        ["拆线与释放", "result / expire / cancelled 释放并发位并唤醒队列", "Switch._done / _tick / _cancel"],
        ["话单与计费", "仿真器独立统计每次派发费用、成功率、时延与公平性", "simulator.simulate"],
    ], [3.6, 8.2, 4.0])
    para(doc, "分层分工：底层分组传输（TCP/IP、进程隔离、每响应 4 秒与 64 KiB 限制）只保证事件 JSON 与动作列表"
              "可靠、限时地送达；应用层任务调度（能力匹配、并发容量、前驱依赖、截止期与成本优化）完全由 Switch "
              "依据当前事件在线决策。评测端只提取 student.py，使用原版 worker.py、baselines.py 与 simulator.py，"
              "因此学生端不得读取评测文件、预填结果或伪造记录。")
    figure(doc, FIG / "architecture.png", "图 1　AgentSwitch 系统架构与电话交换原理对照")

    # 二、系统设计与协议
    heading(doc, "二、系统设计与协议实现")
    heading(doc, "2.1 状态机与只读快照", 2)
    para(doc, "Switch 维护注册表 nodes、任务表 tasks、等待队列 waiting、活动映射 running、已完成集合 completed "
              "与终态集合 terminal。step(event) 按事件类型分派：register 建立或更新节点属性；offline 删除节点并将"
              "原执行中任务放回 waiting 队首后立即重调度；discover 返回具备指定能力、ID 升序的节点列表；request "
              "对重复 ID 直接返回空动作，无可用节点时返回 reject；done 先核对 running.get(id) == agent，"
              "不匹配视为旧回执返回空动作，匹配则释放并发位并返回 result；cancel 返回 cancelled 并释放资源；"
              "tick 在时钟达到 deadline 时返回 expire；所有终态动作之后统一调用 _schedule 唤醒就绪任务。")
    para(doc, "snapshot() 是纯只读快照，仅返回 online（升序）、waiting（入队顺序）、active（任务到执行节点的映射），"
              "不推进时钟、不改资源池、不写任何记录。前端操作台与公开用例共用同一快照结构。")
    table(doc, ["不变式", "保障方式"], [
        ["重复 request 不重复派发", "tasks 记录已提交 ID，重复请求返回 []"],
        ["唯一交付与旧回执过滤", "done 核对 running[id] == agent；terminal 阻止二次终态"],
        ["资源不超限", "调度前检查 busy < capacity，终态动作释放并发位"],
        ["依赖满足才启动", "所有 deps 均属于 completed 才进入候选"],
        ["deadline 严格约束", "now >= deadline 时禁止 start，tick 触发 expire"],
        ["终态动作格式固定", "仅 [op, tid]，不携带额外参数"],
        ["快照只读且字段固定", "仅 online / waiting / active，无副作用"],
        ["调试输出不写 stdout", "student.py 不使用 print，stdout 仅承载动作 JSON"],
    ], [6.0, 9.8])
    heading(doc, "2.2 成功交换与故障恢复时序", 2)
    figure(doc, FIG / "success_sequence.png", "图 2　一次成功交换时序图（注册 → 请求 → 派发 → 回执 → 快照）")
    figure(doc, FIG / "failure_sequence.png", "图 3　节点故障恢复时序图（下线 → 回队列 → 改路 → 唯一交付 → 旧回执忽略）")
    para(doc, "操作台 frontend/server.py 使用同一个真实 Switch 实例：把 start 动作转换为 now + delay 时刻的 done 事件，"
              "把 request 的 deadline 转换为 tick 事件，页面展示拓扑、节点负载、等待队列、动态转发路径与任务结果，"
              "启动方式为 python frontend/server.py。")

    # 三、custom 算法
    heading(doc, "三、自主选路算法 custom")
    para(doc, "隐藏评测性能指标为 P = 0.40R + 0.25(1−L) + R·[0.20·min(1,4/C) + 0.15J]，其中 R 为按时完成率、"
              "L 为归一化时延、C 为单位成功成本、J 为同能力节点利用率的 Jain 指数。由此可知："
              "（1）快而贵的节点能同时降低 L 与排队时长；（2）成本项在 C ≤ 4 时已封顶，继续压低费用收益递减；"
              "（3）过度集中到少数快节点会显著拉低 J。因此 custom 采用「可行性筛选 + 时延裕度与负载加权」的在线评分。")
    code_block(doc, """
for each ready task T in waiting (FCFS, deps all completed):
    C = {agent a in online | T.skill in a.skills, T.target in (None,a.id),
         busy(a) < a.capacity}
    F = {a in C | now + a.delay < T.deadline}      # 排除必超时节点
    P = F if F else C
    slack = max(1, T.deadline - now)
    pick = min(P, key = a => (
        0.8 * a.delay / slack + 1.5 * busy(a) / a.capacity,
        a.cost / a.capacity, a.id))
    start(T, pick.id); busy(pick) += 1
""")
    para(doc, "调度依据：0.8·delay/slack 衡量任务剩余时间内的预计完成比例，1.5·busy/capacity 衡量瞬时容量利用率，"
              "系数经 H1–H8 类场景网格搜索确定；成本作为平手时的次级排序键，避免同等条件下选贵节点。"
              "复杂度：单次候选评分 O(K)，K 为在线节点数；排序取最小 O(K)；一次事件内最多连续唤醒 N 个任务，"
              "故最坏 O(N·K)，在 100 节点、2000 请求规模下仍远低于 4 秒响应限制。")
    para(doc, "调优效果：在教师 scenario(1..8)、种子 42 上，字典序初版平均组得分 3.0955，H2/H6 因公平性指数偏低"
              "落后基准 0.009/0.015；加权版提升到 3.1701，8 类全部不低于三种基准均值，最差差值 0.000。"
              "独立种子 17 上平均组得分 3.1111，7/8 类领先、1 类仅差 0.001，说明权重并非对单一种子过拟合。")
    para(doc, "表现较差的场景：当到达率升至 10 请求/秒（远超 8 节点总服务能力）时，四种策略的按时完成率均跌至 "
              "21.7%，任何在线选路都无法突破物理容量上限；此外图 5 中 10 节点处完成率由 8 节点的 95.8% 回落到 "
              "71.7%，原因是技能池随节点数由 2 类变为 3 类、节点能力构成突变，暴露了随机拓扑对异构任务的敏感性。")

    # 四、实验与结果
    heading(doc, "四、实验设计与结果分析")
    para(doc, "实验固定种子 42，调用教师 simulator.simulate，按同一事件序列对比 random、round_robin、least_load "
              "与 custom。节点能力取自 s0..s(n//3−1)，容量 1–2、时延 2–8 秒、单次派发费用 1–8 费用单位，"
              "任务允许时长 8 秒；请求到达时间按指数分布并用 arrival_scale 缩放，缩放时允许时长保持不变。"
              "完整参数与逐点指标见 results/raw_data.json，脚本为 results/experiment.py。")

    a = RAW["experiments"]["arrival_rate"]
    figure(doc, RES / "fig1_arrival_rate.png", "图 4　到达率与按时完成率（8 节点、120 请求、允许时长 8 秒）")
    table(doc, ["缩放", "到达率(请求/秒)", "random", "round_robin", "least_load", "custom"], [
        [r["scale"], fmt(r["arrival_rate_per_sec"], 2)]
        + [fmt(r[m]["rate"] * 100, 1, "%") for m in RAW["modes"]] for r in a
    ], [2.0, 3.4, 2.6, 2.8, 2.6, 2.4])
    para(doc, "趋势：到达率从 0.24 增至 2.40 请求/秒时，custom 保持 94.2%–100% 的最高完成率，random 与 "
              "round_robin 分别低约 5–15 个百分点；超过 4.80 请求/秒后系统进入过载，四策略均快速下降，"
              "在 10.00 请求/秒时同降至 21.7%。反例：极高到达率下 custom 相对优势消失，因为超时主要由总容量不足决定。")

    b = RAW["experiments"]["node_count"]
    figure(doc, RES / "fig2_node_count.png", "图 5　节点数量与平均服务时延（120 请求、到达强度 1 请求/秒）")
    table(doc, ["节点数", "custom 时延(秒)", "custom 完成率", "least_load 时延(秒)", "random 时延(秒)"], [
        [r["nodes"], fmt(r["custom"]["avg_delivery_delay"], 2), fmt(r["custom"]["rate"] * 100, 1, "%"),
         fmt(r["least_load"]["avg_delivery_delay"], 2), fmt(r["random"]["avg_delivery_delay"], 2)] for r in b
    ], [2.2, 3.4, 3.2, 3.6, 3.4])
    para(doc, "平均服务时延由事件记录计算，定义为成功任务的交付时刻减到达时刻。节点数从 2 增至 20 时，"
              "custom 时延由 5.67 秒降至 3.34 秒，完成率由 27.5% 升至 100%，在 14 与 20 节点时分别领先 "
              "least_load 12.5 与 10.0 个百分点。反例见 10 节点处：技能类别数从 2 跳到 3 导致能力分布变化，"
              "完成率短暂回落至 71.7%，说明单纯增加节点数不保证单调改善，能力覆盖同样关键。")

    c = RAW["experiments"]["offline_ratio"]
    figure(doc, RES / "fig3_offline_ratio.png", "图 6　故障比例与按时完成率（12 节点、150 个相同业务请求）")
    table(doc, ["离线比例", "离线节点数", "random", "round_robin", "least_load", "custom"], [
        [f"{int(r['offline_ratio']*100)}%", r["offline_nodes"]]
        + [fmt(r[m]["rate"] * 100, 1, "%") for m in RAW["modes"]] for r in c
    ], [2.2, 2.4, 2.6, 2.8, 2.6, 2.4])
    para(doc, "在 0%–50% 离线区间，custom 始终高于其余三策略，0% 时 86.7% 对 82.7%–84.7%，"
              "40% 时 43.3% 对 38.0%–41.3%。原因是下线时受影响任务回队列立即改路、且不把任务留在失效节点上空等；"
              "60% 离线时仅剩 5 个节点，四策略同降至 30% 左右，容量成为主要瓶颈。")

    e = RAW["experiments"]["unit_cost"]
    figure(doc, RES / "fig4_unit_cost.png", "图 7　各策略单位成功任务成本（常规 / 突发 / 高负载故障）")
    table(doc, ["场景", "random", "round_robin", "least_load", "custom"], [
        [r["scene"]] + [fmt(r[m]["cost"], 2) for m in RAW["modes"]] for r in e
    ], [3.0, 3.2, 3.4, 3.2, 3.0])
    para(doc, "常规场景下 custom 单位成功成本 3.17，低于 least_load 的 3.37 与 random 的 4.17，"
              "同时完成率均为 100%；突发场景因大量超时使分母变小，四策略均升至 6.35–6.65；"
              "高负载故障场景 custom 与 least_load 同为 5.38，为四者最低。若某场景无成功任务，"
              "脚本按任务书要求标记「无可用数据」，不作除零处理。")

    # 五、测试与验收
    heading(doc, "五、测试与验收")
    para(doc, "教师仓库自动评测：PR #37（标题「现代交换期末-关乐宜-2024280203」）创建后，"
              "submission.yml 触发隔离评测，机器人评论「公开评测 a025b8f6 · 通过 30/30，基础功能 50.00/50」。"
              "自拟测试：student_tests/run_tests.py 共 4 项，覆盖下线改路、并行汇合、超时与取消、custom 负载均衡；"
              "前两项保留真实的「先失败后通过」断言记录（student_tests/fail_then_pass.log）："
              "初版 BrokenOffline 在下线时不回队列，实测期望 [['start','T1','B']] 而得到 []；"
              "初版 BrokenDone 在回执后不调度等待队列，实测期望 [['result','T2'],['start','T3','A']] "
              "而得到 [['result','T2']]；按不变式修复后四项全部通过。")
    table(doc, ["交付项", "路径", "验收结果"], [
        ["交换核心", "student.py", "30/30 公开用例，基础功能 50.00/50"],
        ["规格与计划", "docs/SPEC.md、docs/PLAN.md", "协议、状态、不变式、时序图与开发计划"],
        ["验收与协作记录", "docs/ACCEPTANCE.md、docs/AI_LOG.md", "逐项命令与证据、AI 协作过程"],
        ["操作台", "frontend/server.py、index.html、README.md", "HTTP 接口与页面实测通过"],
        ["自拟测试", "student_tests/run_tests.py、fail_then_pass.log", "4 项通过，2 项先失败后通过"],
        ["实验与图表", "results/experiment.py、raw_data.json、fig1–fig4", "种子 42 可复现"],
        ["报告", "report/REPORT.docx、make_figures.py、figures/", "学校答题纸模板，含 3 张示意图"],
    ], [3.2, 6.4, 6.2])

    # 六、AI 协作
    heading(doc, "六、AI 协作记录与参考资料")
    para(doc, "本项目使用 AI 辅助完成需求核对、协议逐条比对、状态机实现、策略权重搜索、实验脚本与报告排版。"
              "AI 输出均经本地实跑验证：所有协议字段名与动作顺序对照仓库 PROTOCOL.md、public_cases.py、"
              "simulator.py 核实；策略权重由本地网格搜索得出并在两个独立种子上复验；四组实验数据由脚本"
              "直接调用教师仿真器生成并写入 raw_data.json；公开评测结论以教师仓库 PR #37 机器人评论为准。"
              "逐轮协作细节见 docs/AI_LOG.md，所有图表与代码均由本次实现生成，未引用外部第三方图表。")
    para(doc, "参考资料：课程仓库 jwentong/final_project 的 PRD.md、PROTOCOL.md、SCORING.md、README.md、"
              "simulator.py、baselines.py、public_cases.py、channel.py、worker.py（访问日期 2026-12-27）；"
              "《现代交换原理》课程实验四 PRD（电话交换原理对照）。")

    doc.save(REPORT)
    print("报告已写入:", REPORT, "段落数:", len(doc.paragraphs),
          "表格数:", len(doc.tables), "分节数:", len(doc.sections))


if __name__ == "__main__":
    build()
