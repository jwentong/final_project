"""生成期末项目报告 report/REPORT.docx（在学校答题纸模板上撰写正文）。

运行（在项目根目录，需要 python-docx 与 matplotlib；交换机本身只依赖标准库）：
    python report/build_report.py

- 模板取自课程仓库初始提交的 report/REPORT.docx，保留答题纸封面与学术诚信承诺书（签名留空）。
- 实验指标、图表说明与总分基于 results/data/ 的原始数据，参数、测试和示例对应本版实现。
- 架构图与时序图由本脚本用 matplotlib 绘制，保存到 report/figures/。
"""
import csv
import json
import os
import subprocess
from io import BytesIO
from statistics import mean

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402
from docx import Document  # noqa: E402
from docx.enum.table import WD_TABLE_ALIGNMENT  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: E402
from docx.oxml import OxmlElement  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Cm, Pt, RGBColor  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "figures")
DATA = os.path.join(ROOT, "results", "data")
TEMPLATE_COMMIT = "7bb6e88"


plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
NAME, SID = "范睿恒", "2024271068"


# ----------------------------------------------------------------------------- 图
INK, TEAL, RUST = "#193550", "#006D68", "#B04220"


def block(ax, x, y, w, h, label, color, fill, size=12):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.01,rounding_size=0.07",
                                edgecolor=color, facecolor=fill, linewidth=1.1))
    ax.text(x+w/2, y+h/2, label, color=color, ha="center", va="center", fontsize=size, weight="bold")


def link(ax, x, end, y, label, color, dashed=False):
    ax.add_patch(FancyArrowPatch((x, y), (end, y), arrowstyle="-|>", mutation_scale=14,
                                 linewidth=1.5, color=color, linestyle="--" if dashed else "-"))
    ax.text((x+end)/2, y+0.09, label, ha="center", va="bottom", color=color, fontsize=11,
            bbox=dict(facecolor="white", edgecolor="none", pad=0.12))


def architecture(path):
    fig, ax = plt.subplots(figsize=(10, 4.0), dpi=300)
    ax.set(xlim=(0, 10), ylim=(0, 4))
    ax.axis("off")
    block(ax, 0.1, 1.12, 1.54, 2.65, "请求方\n\n操作台", INK, "#EDF3F8", 13)
    block(ax, 2.95, 1.12, 4.0, 2.65, "", TEAL, "#E5F5F2")
    ax.text(4.95, 3.39, "AgentSwitch", ha="center", va="center", color=TEAL, weight="bold", fontsize=16)
    for i, label in enumerate(["状态    能力索引、等待队列、会话表", "协议    校验回执、超时与故障改派", "调度    筛选节点、评分、占用并发位"]):
        block(ax, 3.1, 2.56-i*0.64, 3.7, 0.51, label, INK, "white", 11.5)
    for i, label in enumerate(["A   math   2 秒", "B   math   5 秒", "C   code   3 秒"]):
        block(ax, 8.26, 3.02-i*0.95, 1.64, 0.75, label, INK, "#EDF3F8")
    for x, end, text, reply in [(1.64, 2.95, "请求", "结果"), (6.95, 8.26, "start", "done")]:
        link(ax, x, end, 3.03, text, TEAL)
        link(ax, end, x, 1.70, reply, INK)
    block(ax, 0.1, 0.05, 9.8, 0.56, "仿真器     推进事件时钟      /      校验动作      /      独立计费并计算 R、L、C、J", INK, "#EDF3F8")
    for x, y1, y2, label in [(3.6, 0.61, 1.12, "事件"), (6.3, 1.12, 0.61, "动作")]:
        ax.annotate("", (x, y2), (x, y1), arrowprops=dict(arrowstyle="-|>", color=TEAL, lw=1.4))
        ax.text(x+0.12, 0.86, label, va="center", color=TEAL, fontsize=11)
    fig.subplots_adjust(0, 0, 1, 1)
    fig.savefig(path)
    plt.close(fig)


def sequence(path, failure):
    lanes = ["请求方", "交换机", "节点 A"] + (["节点 B"] if failure else [])
    steps = [(0, 0, 1, "请求 T1，截止 15 秒", INK), (0, 1, 2, "派发 T1，计费 6", INK)]
    if failure:
        steps.extend([(1, 2, 1, "A 下线", RUST), (1, 1, 3, "改派 T1，计费 2", TEAL),
                      (2, 2, 1, "丢弃 A 的旧回执", RUST), (6, 3, 1, "接受 B 的回执，释放 B", TEAL)])
    else:
        steps.append((2, 2, 1, "接受回执，释放 A", TEAL))
    steps.append((6 if failure else 2, 1, 0, "交付 T1", TEAL))
    fig, ax = plt.subplots(figsize=(9, 4.35 if failure else 3.05), dpi=300)
    ax.set(xlim=(0, 9), ylim=(0, len(steps)+1.4))
    ax.axis("off")
    pos = [1.55+i*6.55/(len(lanes)-1) for i in range(len(lanes))]
    for x, label in zip(pos, lanes):
        block(ax, x-0.8, len(steps)+0.53, 1.6, 0.76, label, TEAL if label=="交换机" else INK, "#EFF6F7", 12)
        ax.plot([x,x],[0.1,len(steps)+0.5], color="#92A6B5", lw=1, ls="--", zorder=0)
    for i,(sec,a,b,text,color) in enumerate(steps):
        y=len(steps)-i-0.7
        ax.text(0.65, y+0.08, f"{sec} 秒", color="#526577", ha="right", va="center", fontsize=11)
        link(ax, pos[a], pos[b], y, text, color, "旧回执" in text)
    fig.subplots_adjust(0,0,1,1)
    fig.savefig(path)
    plt.close(fig)


def make_figures():
    os.makedirs(FIG, exist_ok=True)
    architecture(os.path.join(FIG, "architecture.png"))
    sequence(os.path.join(FIG, "sequence_success.png"), False)
    sequence(os.path.join(FIG, "sequence_failure.png"), True)


# ----------------------------------------------------------------------------- 数据
def read_csv(name):
    with open(os.path.join(DATA, name), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def average(rows, field, **conditions):
    return mean(float(r[field]) for r in rows
                if r[field] != "" and all(str(r[k]) == str(v) for k, v in conditions.items()))


MODES = ("static", "random", "round_robin", "least_load", "custom")
GROUPS = range(1, 9)
DEFAULT = (42, *range(1, 10))
EXTRA = range(101, 111)


def load_results():
    """以同一批数据生成摘要、正文和表格，核对评测与对照实验是否为同一版。"""
    with open(os.path.join(DATA, "evaluate_10seeds.json"), encoding="utf-8") as f:
        rows = json.load(f)
    keys = {(r["group"], r["seed"], r["mode"]) for r in rows}
    expected = {(g, s, m) for g in GROUPS for s in DEFAULT for m in MODES}
    if keys != expected or len(rows) != len(expected):
        raise ValueError("请先重跑 5 种策略、8 类场景、10 个默认种子的评测")
    grouped = {g: {m: average(rows, "score", group=g, mode=m) for m in MODES} for g in GROUPS}
    totals = {m: sum(grouped[g][m] for g in GROUPS) for m in MODES}
    reference = {r["mode"]: r for r in rows if r["group"] == 8 and r["seed"] == 42}
    pairs = read_csv("comparison.csv")
    versions = ("original", "optimized")
    index = {(int(r["group"]), int(r["seed"]), r["version"]): r for r in pairs}
    wanted = {(g, s, v) for g in GROUPS for s in (*DEFAULT, *EXTRA) for v in versions}
    if set(index) != wanted or len(pairs) != len(wanted):
        raise ValueError("缺少新旧版本的同种子对照记录，或存在重复行")
    for r in rows:
        if r["mode"] != "custom":
            continue
        new = index[r["group"], r["seed"], "optimized"]
        if abs(float(new["score"]) - r["score"]) > 1e-6:
            raise ValueError("两次评测的 custom 得分不一致，请重新生成数据")
    return grouped, totals, reference, pairs


def paired(rows, seeds, group=None):
    sample = [r for r in rows if int(r["seed"]) in seeds and (group is None or int(r["group"]) == group)]
    values = {}
    for version in ("original", "optimized"):
        subset = [r for r in sample if r["version"] == version]
        values[version] = {k: mean(float(r[k]) for r in subset) for k in ("rate", "latency", "cost", "fairness")}
        values[version]["score"] = sum(float(r["score"]) for r in subset) / len(seeds)
        values[version]["secs"] = sum(float(r["secs"]) for r in subset)
    return values["original"], values["optimized"]


def set_font(run, size=10.5, bold=None, name="宋体", ascii_name="Times New Roman", color=None):
    run.font.size = Pt(size)
    run.font.name = ascii_name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if bold is not None:
        run.font.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def para(doc, text, size=10.5, bold=False, align=None, space_after=6, indent=True, name="宋体", color=None):
    p = doc.add_paragraph()
    if align:
        p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = Pt(18)
    p.paragraph_format.widow_control = True
    if indent:
        p.paragraph_format.first_line_indent = Cm(0.74)
    set_font(p.add_run(text), size=size, bold=bold, name=name, color=color)
    return p


def heading(doc, text, level, page=False):
    p = doc.add_paragraph(style="Heading %d" % level)
    p.paragraph_format.page_break_before = page
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.keep_together = True
    p.paragraph_format.space_before = Pt(0 if page else (9 if level == 1 else 6))
    p.paragraph_format.space_after = Pt(4)
    set_font(p.add_run(text), size=15 if level == 1 else 12, bold=True, name="黑体", ascii_name="Arial",
             color="000000")
    return p


def bullets(doc, items, size=10.5):
    for it in items:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.left_indent = Cm(0.9)
        p.paragraph_format.line_spacing = Pt(18)
        set_font(p.add_run("• " + it), size=size)


def code(doc, lines):
    for line in lines:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = Pt(15)
        p.paragraph_format.left_indent = Cm(0.6)
        set_font(p.add_run(line if line else " "), size=9, name="宋体", ascii_name="Consolas")



def table(doc, header, rows, widths, size=9.5, caption=None):
    if caption:
        p = para(doc, caption, size=9.5, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, space_after=3, bold=True)
        p.paragraph_format.keep_with_next = True
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for col, width in zip(t.columns, widths):
        col.width = Cm(width)
    for i, (row, values) in enumerate(zip(t.rows, [header, *rows])):
        trpr = row._tr.get_or_add_trPr()
        trpr.append(OxmlElement("w:cantSplit"))
        if i == 0:
            trpr.append(OxmlElement("w:tblHeader"))
        for j, (cell, value) in enumerate(zip(row.cells, values)):
            cell.width = Cm(widths[j])
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 or len(str(value)) > 12 else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = Pt(14)
            if i == 0:
                p.paragraph_format.keep_with_next = True
                shade = OxmlElement("w:shd")
                shade.set(qn("w:fill"), "EDF2F7")
                cell._tc.get_or_add_tcPr().append(shade)
            set_font(p.add_run(str(value)), size=size, bold=(i == 0 or values[0] == "合计"))
    return t


def figure(doc, path, caption, width=13):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_after = Pt(1)
    p.add_run().add_picture(path, width=Cm(width))
    para(doc, caption, size=9.5, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, space_after=4)


def iteration_summary(doc, pairs):
    records = read_csv("iterations.csv")
    stages = ("original", "first", "optimized")
    index = {(int(r["group"]), int(r["seed"]), r["variant"]): r for r in records}
    expected = {(g, s, v) for g in GROUPS for s in (*DEFAULT, *EXTRA) for v in stages}
    if set(index) != expected or len(records) != len(expected):
        raise ValueError("三版对照数据不完整或重复")
    for row in pairs:
        other = index[int(row["group"]), int(row["seed"]), row["version"]]
        if abs(float(row["score"]) - float(other["score"])) > 1e-8:
            raise ValueError("两轮实验的同版得分不一致")

    def total(stage, seeds, field, groups=GROUPS):
        return sum(float(index[g, s, stage][field]) for g in groups for s in seeds)

    heading(doc, "3.7  两轮优化的得分与耗时变化", 2, page=True)
    para(doc, "三版程序在相同的 160 组输入上交替运行。"
              "每组轮换运行顺序，共执行 480 次仿真。表 3-2 和表 3-3 来自这次单独计时，"
              "与表 3-1 的原版和最终版得分逐组一致。因机器负载会变化，耗时只在同一轮内比较。")
    rows = []
    for name, v in zip(("原版", "第一次优化", "第二次优化"), stages):
        row = [name]
        for seeds in (DEFAULT, EXTRA):
            row.extend([f"{total(v, seeds, 'score') / len(seeds):.3f}", f"{total(v, seeds, 'secs'):.2f}"])
        rows.append(row)
    table(doc, ["版本", "默认组得分", "耗时 / 秒", "复测组得分", "耗时 / 秒"], rows,
          widths=[3.4, 3.2, 3.0, 3.2, 3.0], caption="表 3-2  三个版本的同输入比较（每批 80 组，满分 30 分）")
    for label, before, after, explanation in [
        ("第一次优化", "original", "first", "先判断哪些能力有新空位或新请求，再为同一能力的任务共享候选节点和评分。"
         "根任务和分支优先使用快速节点，以缩短汇合等待。"),
        ("第二次优化", "first", "optimized", "按能力分别保存等待队列，按节点记录运行任务。"
         "当独立任务争用最后一个空位时，按每个并发位的预计释放时刻估算剩余服务次数，减少重复评分。")]:
        gain = (total(after, DEFAULT, "score") - total(before, DEFAULT, "score")) / len(DEFAULT)
        saving = 1 - total(after, DEFAULT, "secs") / total(before, DEFAULT, "secs")
        para(doc, f"{label}在默认组上增加了 {gain:.3f} 分，仿真耗时减少 {saving:.1%}。{explanation}")
    rows = []
    for g, title, field, fmt in [(4, "H4 热点耗时 / 秒", "secs", ".3f"),
                                 (5, "H5 高负载耗时 / 秒", "secs", ".3f"),
                                 (7, "H7 并行汇合按时率", "rate", ".3%"),
                                 (2, "H2 单位成功成本", "cost", ".3f"),
                                 (2, "H2 公平指数", "fairness", ".3f")]:
        divisor = 1 if field == "secs" else len(DEFAULT)
        rows.append([title] + [format(total(v, DEFAULT, field, [g]) / divisor, fmt) for v in stages])
    table(doc, ["指标", "原版", "第一次优化", "第二次优化"], rows,
          widths=[5.5, 3.1, 3.6, 3.6], caption="表 3-3  默认组分场景结果（耗时为十组之和，其余为均值）")
    para(doc, f"第一轮贡献了大部分得分增量。第二轮的主要收益集中在高负载场景。H5 的十组累计仿真耗时从 {total('first',DEFAULT,'secs',[5]):.3f} 秒降至 {total('optimized',DEFAULT,'secs',[5]):.3f} 秒。表中的耗时衡量程序运行效率，任务交付时延由仿真时钟单独记录。")
    heading(doc, "3.8  相同交付量下的派发费用比较", 2)
    para(doc, f"在默认拓扑下同时提交 8 个限时 4 秒的 math 请求，两种策略均按时交付 1 个。静态策略先向 A、B 和 D 的四个并发位派发任务，第 2 秒再向 A 派发一次，总费用为 6 + 2 + 5 + 5 + 6 = 24。A 的第二次执行与 D 的首次执行恰好在截止时刻完成，B 需 5 秒。custom 只向 A 派发一次，费用为 6，节省 75%。")
    para(doc, "三版逐组记录见 results/data/iterations.csv。第一次优化为开发中间版本，表中保留其历史实测数据。",
         size=9.5, indent=False)


def build():
    scores, totals, ref, pairs = load_results()
    best = max(MODES[:-1], key=totals.get)
    total = totals["custom"]
    old, new = paired(pairs, DEFAULT)
    ext_old, ext_new = paired(pairs, EXTRA)
    h2, h4, h7, h8 = [paired(pairs, DEFAULT, g) for g in (2, 4, 7, 8)]
    e1, e2, e3, e4 = [read_csv(f"exp{i}.csv") for i in range(1, 5)]
    costs = {m: average(e4, "cost", mode=m) for m in MODES[1:]}
    saving = 1 - costs["custom"] / costs["least_load"]
    with open(os.path.join(DATA, "params.json"), encoding="utf-8") as f:
        params = json.load(f)
    make_figures()
    template = subprocess.run(["git", "show", f"{TEMPLATE_COMMIT}:report/REPORT.docx"], cwd=ROOT,
                              capture_output=True, check=True).stdout
    doc = Document(BytesIO(template))
    cover = doc.tables[0].rows[1].cells
    for cell, text in ((cover[1], SID), (cover[6], NAME), (cover[10], "通信工程 2024 级")):
        cell.paragraphs[0].add_run(text)
        for r in cell.paragraphs[0].runs:
            set_font(r, size=9 if text == SID else 10.5)
    cover[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

    title = para(doc, "面向 AI Agents 的智能交换网络设计与仿真——AgentSwitch", size=16, bold=True,
                 align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, name="黑体", space_after=4)
    title.paragraph_format.page_break_before = True
    para(doc, f"姓名 {NAME}    学号 {SID}    专业年级 通信工程 2024 级    课程 现代交换原理",
         size=10.5, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, space_after=6)

    heading(doc, "摘要", 1)
    para(doc, f"AgentSwitch 按能力组织等待队列，复用同一轮调度的节点评分，并根据并发位释放时间调整过载队列的派发顺序。在课程公开生成器的 8 类场景、80 组默认输入下，两轮优化将累计仿真耗时从 {old['secs']:.2f} 秒降至 {new['secs']:.2f} 秒，减少 {1-new['secs']/old['secs']:.1%}。自主策略 custom 的模拟得分从 {old['score']:.2f} 提高到 {total:.2f} 分，满分 30 分。")
    para(doc, f"协作场景中，调度器优先缩短根任务和分支的执行时间。H7 并行汇合的按时完成率从 {h7[0]['rate']:.3%} 提升至 {h7[1]['rate']:.3%}。在 H2 大规模场景中，单位成功成本下降，节点负载分布也更集中。")
    para(doc, "关键词　应用层交换、能力寻址、截止时间、Jain 公平指数、离散事件仿真", indent=False)

    heading(doc, "1  从电话交换到任务交换", 1)
    heading(doc, "1.1  寻址、接续和计费", 2)
    para(doc, f"电话交换机按被叫号码选择路由，接通后占用话路。AgentSwitch 按节点编号或服务能力寻址，再根据可用并发位、前驱状态与截止时间决定派发顺序。")
    table(doc, ["环节", "数字程控电话交换", "AgentSwitch 的处理"], [
        ["寻址", "按被叫号码查找路由", "可用 target 指定节点，也可按 skill 查询在线节点。发现结果包含忙节点。"],
        ["信令与接续", "呼叫建立、振铃、应答", "request 提交需求，交换机检查前驱与容量，通过 start 确定执行者。"],
        ["资源占用", "通话期间占用话路或时隙", "每次派发占用一个并发位。若匹配节点均忙，请求进入等待队列。"],
        ["释放", "挂机或超时后拆线", "完成、到期或取消时释放并发位。节点下线时，中断的任务重新排队。"],
        ["话单与计费", "记录通话时长并计费", "每次 start 都产生派发费。改派后第一次执行的费用仍计入总成本。"],
        ["统计", "接通率、通话时长、呼损", "统计按时完成率、归一化时延、单位成功成本和同能力节点的公平性。"],
    ], widths=[2.4, 4.8, 8.6], caption="表 1-1  电话交换与任务交换的对应关系")
    heading(doc, "1.2  分组传输与应用层调度", 2)
    para(doc, f"分组网络按地址逐跳转发数据。应用层交换机按任务编号跟踪执行状态，故障后可将同一任务改派给其他节点。实验通过标准输入输出传递 JSON 消息，统计前驱等待、排队和执行时延，链路拥塞和重传在模型范围之外。")

    heading(doc, "2  系统架构与协议", 1, page=True)
    heading(doc, "2.1  交换机与仿真器的分工", 2)
    para(doc, "操作台与评测进程都通过 Switch.step 送入当前事件。协议层维护节点、等待任务和活动会话，"
              "四种基准策略与 custom 共用这些状态。仿真器维护另一份执行记录，逐条核验动作并计算费用。"
              "交换机依据已接收的事件和当前状态在线选路。")
    figure(doc, os.path.join(FIG, "architecture.png"), "图 2-1  AgentSwitch 的状态、控制消息与仿真边界", width=15.5)
    heading(doc, "2.2  任务状态与动作次序", 2)
    para(doc, "请求可处于等待、运行、完成、到期、拒绝或取消六种状态。调度前，交换机先处理到期，再处理"
              "当前业务事件，最后用可用的并发位派发就绪任务。例如，取消正在执行的任务后，可以在同一响应内"
              "先返回 cancelled，再返回另一个任务的 start。discover 只查询注册表。")
    table(doc, ["边界条件", "处理方式"], [
        ["发现与重复注册", "按编号升序返回匹配的在线节点。重复注册更新参数并保留原有占用，避免重复分配。"],
        ["无匹配或满载", "到达时无匹配节点则拒绝。节点均忙时排队，待释放后再试。指定目标时不改派给其他节点。"],
        ["依赖与并行", "前驱全部成功后才能启动后继。任一前驱失败，已在等待的后继被级联拒绝。"],
        ["重复请求与取消", "忽略已登记的任务编号。取消活跃任务时释放资源，后继用 reject 结束。"],
        ["到期与完成同刻", "到期优先。若预期完成时间恰好等于截止时间，custom 不派发该任务。"],
        ["故障改路", "下线节点上的任务回到队尾并尝试改派。当前运行节点与回执来源不符时忽略旧回执。"],
    ], widths=[3.7, 12.1], caption="表 2-1  交换协议的边界条件")

    heading(doc, "2.3  一次成功交换", 2, page=True)
    para(doc, "设 T1 请求 math 能力，截止时刻为第 15 秒。节点 A 的时延为 2 秒，每次收费 6。"
              "选择 A 后，活动会话表记录 T1 的归属。第 2 秒收到有效回执，交换机删除归属、释放并发位并交付一次。"
              "若同一回执再次到达，任务已处于完成状态，交换机不会再次交付。")
    figure(doc, os.path.join(FIG, "sequence_success.png"), "图 2-2  T1 正常完成，耗时 2 秒，派发费用为 6", width=13.5)
    heading(doc, "2.4  故障恢复与旧回执", 2)
    para(doc, "保持首次派发不变，让 A 在第 1 秒下线。节点 B 也具备 math 能力，时延为 5 秒，每次收费 2。"
              "T1 重新入队后立即改派给 B，任务编号和截止时间保持不变。活动会话表将执行节点更新为 B。"
              "第 2 秒，交换机丢弃 A 的旧回执，B 继续占用并发位。")
    figure(doc, os.path.join(FIG, "sequence_failure.png"), "图 2-3  故障改派后只接受 B 的有效回执", width=15)
    para(doc, f"第 6 秒，B 完成任务。两次派发共花费 8，归一化时延为 6 / 15 = 0.40。课程仿真器在转发前过滤失效的完成事件。自拟测试直接向 step 送入旧回执，验证交换机保留 B 的会话并且只交付一次。")

    heading(doc, "3  自主调度算法 custom", 1, page=True)
    heading(doc, "3.1  目标和约束", 2)
    para(doc, "按时完成率 R 是截止前交付的任务比例。归一化时延 L 对每个成功任务计算耗时与允许时长之比，"
              "其余任务记为 1，再对全部请求取均值。单位成功成本 C 包括中断和重试的费用。"
              "每个有业务的能力组用节点利用率 x 计算 Jain 指数 (Σx)² / (n Σx²)，取各组均值为 J。")
    para(doc, "P = 0.40R + 0.25(1 − L) + R × [0.20 min(1, 4/C) + 0.15J]",
         bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, size=11)
    para(doc, "策略用启发式估算一次派发对上述指标的影响。只有前驱全部完成，节点在线、匹配能力和目标、"
              "有空位，且当前时刻加执行时延严格小于截止时刻时，任务和节点才进入候选集合。")
    heading(doc, "3.2  选路依据", 2)
    bullets(doc, [
        "紧迫度。对等待中的后继，用其有效截止时间减去最快执行时延，向前传递至多六层。取传回值和本任务"
        "截止时间的较小者为 D。令 r = exp(−max(0, D − t) / 15)，t 为当前时刻。若节点只能赶上本任务的"
        "截止时间，却赶不上 D，则只保留一半紧迫度收益。",
        "时延。设 N 为已收到的唯一请求数，T 为任务允许时长。按能力、空位和目标筛选后，只有一个节点时，时延系数取"
        " 0.50(1 − r)，使紧迫请求优先获得刚释放的空位。多个候选节点时取 0.25(1 + 5r)，让紧迫请求偏向快节点。",
        "协作。观察到依赖后，依据前驱数量推断任务角色，无前驱按根任务处理，单前驱按分支处理。两类任务每秒分别"
        "增加 0.20/N 和 0.03/N 的时延代价。根任务的延迟会传给两条分支，慢分支又会推迟汇合。",
        "公平。用累计占用时间加上未完成执行的剩余占用估计派发前后的利用率，得到组内公平指数变化 ΔJ。"
        "能力组数为 G 时取权重 w = min(0.20, 1.6/G)，避免单组变化在大规模场景中过度影响成本。",
        "成本。以 10 次成功和相应的平均节点费用作为初值，估计派发前后 min(1, 4/C) 的变化 ΔB。"
        "当两次估计的 C 均低于 4 时，继续压低费用不再获得额外收益。",
    ])
    heading(doc, "3.3  一次调度的伪代码", 2)
    code(doc, [
        "找出本次事件影响的能力组，缓存有空位的节点。无可用节点则返回。",
        "若尚无依赖且仅有一个可用并发位，按第 3.4 节的规则派发后返回。",
        "循环，直到没有可行组合",
        "    对每个可行的（任务，节点）组合，令 d 为执行时延，a 为时延系数",
        "        时延代价 ← a × d / (T × N) + 协作附加代价",
        "        收益 ← 0.40 × r × 紧迫度保留比例 / N + 0.15 × w × ΔJ + 0.30 × ΔB",
        "        按（时延代价 − 收益，入队序号，任务编号，节点编号）升序比较",
        "    选取最小项并派发，更新占用，刷新该节点涉及的能力组视图",
    ])

    heading(doc, "3.4  减少重复计算与处理热点积压", 2, page=True)
    para(doc, "当所有匹配节点已满载且没有并发位释放时，单纯推进时钟不会产生新的可行组合。"
              "本版按能力组织等待任务，只在入队、前驱完成、节点注册或资源释放等事件后查找受影响的候选。"
              "同一次选路中，选择某个节点产生的费用和投影利用率变化与任务编号无关，可以复用。"
              "若节点同时支持多种能力，派发后要更新所有相关组，防止超订。")
    para(doc, "若尚未出现依赖且本次仅有一个空位，节点的费用和公平收益对所有候选相同，直接按最早截止时间优先"
              "（EDF）选路。若可行请求至少 8 个且都未指定节点，则先估算剩余容量。设最晚截止为 E，每个并发位"
              "从当前时刻或预计释放时刻 u 起算，时延为 d 时最多可完成 max(0, ⌈(E − u) / d⌉ − 1) 个任务。"
              "例如从第 1 秒起算，时延 3 秒，截止为第 10 秒，只能计入第 4、7 秒的两次完成。")
    para(doc, "若上述次数之和小于需求，本轮保留相应数量的较晚截止任务及边界同刻任务，再在其中按 EDF 选择。"
              "其余请求留待下次重估。这一规则优先降低归一化时延。若下一次释放已晚于某个请求的最迟启动时刻，该请求将失去交付机会。")
    heading(doc, "3.5  复杂度与适用范围", 2)
    para(doc, "令 W 为本轮涉及的等待任务数，K 为单组候选节点数上限，S 为派发数。在课程固定深度和分支数的"
              "依赖图下，已有候选与节点视图时，比较成本为 O((S + 1)WK)。热点筛选排序另需 O(W log W)。"
              "按组建视图另需排序节点并遍历其活动任务。时钟推进仍要遍历在线节点，到达最早截止下界时才扫描"
              "全部存活任务。空间开销随节点、任务和依赖边的数量线性增长。")
    heading(doc, "3.6  与优化前版本的同输入比较", 2)
    para(doc, "比较原提交 cd2af9d 与本版。默认种子为 42 和 1 至 9，复测种子为 101 至 110。每个种子都运行 H1 至 H8。"
              "总分是八类组均分之和，耗时为进程内调用 simulate 的累计实测秒数，含仿真器开销，不含场景生成。")
    table(doc, ["样本", "原版得分", "本版得分", "原版耗时 / 秒", "本版耗时 / 秒", "加速倍数"],
          [[label, f"{a['score']:.3f}", f"{b['score']:.3f}", f"{a['secs']:.2f}",
            f"{b['secs']:.2f}", f"{a['secs']/b['secs']:.2f}"]
           for label, a, b in (("默认 80 组", old, new), ("复测 80 组", ext_old, ext_new))],
          widths=[2.8, 2.3, 2.3, 3.0, 3.0, 2.3], caption="表 3-1  两批种子下的总分与运行耗时")
    para(doc, f"默认种子下，H4 热点场景的归一化时延从 {h4[0]['latency']:.3f} 降至 {h4[1]['latency']:.3f}。"
              f"H7 并行汇合的按时完成率从 {h7[0]['rate']:.3%} 升至 {h7[1]['rate']:.3%}，"
              f"H8 混合场景从 {h8[0]['rate']:.2%} 升至 {h8[1]['rate']:.2%}。"
              "H4 的按时完成率保持在 45.275%，改善来自已完成请求的归一化时延下降。")
    para(doc, f"H2 的单位成功成本从 {h2[0]['cost']:.2f} 变为 {h2[1]['cost']:.2f}，"
              f"公平指数也从 {h2[0]['fairness']:.3f} 变为 {h2[1]['fairness']:.3f}。"
              "降低单组公平性权重后，调度器对低费用节点的偏好增强，负载分布更集中。")

    iteration_summary(doc, pairs)
    heading(doc, "4  对照实验", 1, page=True)
    heading(doc, "4.1  实验设置", 2)
    para(doc, f"实验使用 Python {params['python']} 和课程仿真器。每个配置采用种子 42 至 46，"
              "四种策略接收同一组输入。图中每个点为五个种子的算术平均，成本图另对八类场景等权平均。"
              "前三组实验固定每条序列 200 个请求，分别改变到达时刻、节点数和离线比例。")
    heading(doc, "4.2  到达率与按时完成率", 2)
    figure(doc, os.path.join(ROOT, "results", "figures", "fig1_arrival_rate_vs_on_time.png"),
           "图 4-1  同步缩放到达时刻并平移截止时刻，保持各任务允许时长不变", width=14.3)
    slow, fast = [average(e1, "arrival_rate", scale=x, mode="custom") for x in (8, 16)]
    r8, r16 = [average(e1, "rate", scale=x, mode="custom") for x in (8, 16)]
    base16 = [average(e1, "rate", scale=16, mode=m) for m in MODES[1:-1]]
    para(doc, f"平均到达率由 {slow:.2f} 增至 {fast:.2f} 请求/秒时，custom 的按时完成率由 {r8:.1%} 变为 {r16:.1%}。"
              f"最高到达率下，三种基准策略为 {min(base16):.1%} 至 {max(base16):.1%}。"
              "节点全部忙时，提前排除必然超时的派发能给仍可完成的请求留出并发位。")
    heading(doc, "4.3  节点数量与平均服务时延", 2)
    figure(doc, os.path.join(ROOT, "results", "figures", "fig2_nodes_vs_latency.png"),
           "图 4-2  成功任务的平均服务时延与按时完成率", width=14.3)
    few = average(e2, "rate", nodes=2, mode="custom")
    t2, t20 = [average(e2, "raw_latency", nodes=k, mode="custom") for k in (2, 20)]
    least20 = average(e2, "raw_latency", nodes=20, mode="least_load")
    para(doc, f"2 个节点只覆盖 5 种能力中的 2 种，custom 的按时完成率仅 {few:.1%}。成功样本平均耗时 {t2:.2f} 秒，"
              "缺失能力的请求没有进入时延统计。20 个节点时，"
              f"custom 的平均时延为 {t20:.2f} 秒，least_load 为 {least20:.2f} 秒。"
              "两种策略的成功率均为 100%。此时 least_load 的平均交付时延更低。")

    heading(doc, "4.4  故障节点比例与按时完成率", 2, page=True)
    figure(doc, os.path.join(ROOT, "results", "figures", "fig3_failure_ratio_vs_completion.png"),
           "图 4-3  在第 30 秒让指定节点下线，此后不再恢复", width=14.6)
    rates = [average(e3, "rate", failed=k, mode="custom") for k in params["fault_counts"]]
    para(doc, f"初始有 10 个节点，每种能力由 2 个节点提供。无故障时 custom 的按时完成率为 {rates[0]:.1%}。"
              f"按编号依次选择前 2 或前 4 个节点下线时，仍有替代节点，完成率分别为 {rates[1]:.1%} 和 {rates[2]:.1%}。"
              f"下线 6 或 8 个节点时，完成率降至 {rates[3]:.1%} 和 {rates[4]:.1%}。")
    para(doc, "例如 A0 和 A5 同时下线，能力 s0 就失去了全部执行节点。换路只能利用现有的冗余容量。"
              "实验按节点编号固定下线顺序，结果同时反映离线比例与剩余能力覆盖范围。")
    heading(doc, "4.5  策略与单位成功成本", 2)
    figure(doc, os.path.join(ROOT, "results", "figures", "fig4_cost_per_success.png"),
           "图 4-4  各策略每组先算总费用与成功数之比，再对 40 组取均值", width=14.6)
    para(doc, f"random、round_robin、least_load 的平均单位成功成本分别为 {costs['random']:.2f}、"
              f"{costs['round_robin']:.2f}、{costs['least_load']:.2f}。custom 为 {costs['custom']:.2f}，"
              f"比 least_load 低 {saving:.1%}。跳过必然超时的派发能节约费用，成本项也鼓励在多个可行节点间选用低价节点。"
              f"同批 40 组中，custom 和 least_load 的平均按时完成率分别为 {average(e4, 'rate', mode='custom'):.2%} 和 {average(e4, 'rate', mode='least_load'):.2%}。")

    heading(doc, "4.6  课堂参考场景复现", 2, page=True)
    rows = [[m, f"{ref[m]['rate']:.2%}", f"{ref[m]['latency']:.3f}", f"{ref[m]['cost']:.2f}",
             f"{ref[m]['fairness']:.3f}", f"{ref[m]['P']:.3f}"] for m in MODES[1:]]
    table(doc, ["策略", "按时完成率", "L", "C", "J", "P"], rows, widths=[3.3, 3.1, 2.3, 2.3, 2.3, 2.3],
          caption="表 4-1  H8 场景在种子 42 下的指标（40 节点，600 个请求）")
    para(doc, "前三种策略的按时完成率和单位成功成本按课堂精度取整后，与参考数据一致。"
              "这一核对覆盖了突发到达、依赖和故障改路。节点时延和费用随种子变化，"
              "因此总体比较使用多组输入。")
    heading(doc, "4.7  八类场景的总体结果", 2)
    labels = ["常规", "大规模", "突发", "热点", "异构高负载", "离线恢复", "并行汇合", "混合"]
    rows = [[f"H{g} {labels[g-1]}"] + [f"{scores[g][m]:.3f}" for m in MODES] for g in GROUPS]
    rows.append(["合计"] + [f"{totals[m]:.2f}" for m in MODES])
    table(doc, ["场景", *MODES], rows, widths=[3.4, 2.1, 2.1, 2.9, 2.7, 2.4],
          caption="表 4-2  公开生成器默认规模，每类 10 个种子均分，单组满分 3.75 分")
    wins = sum(scores[g]["custom"] > max(scores[g][m] for m in MODES[:-1]) for g in GROUPS)
    para(doc, "每组合法且至少有一个成功任务时得分为 1.5 + 2.25P，其他情况记零。先对每类的 10 组取均值，"
              f"再用未舍入值相加。custom 在 {wins} 类场景中均分最高，总分为 {total:.2f} 分。"
              f"在全部场景采用同一种基准策略时，{best} 最高，为 {totals[best]:.2f} 分，差距为 {total-totals[best]:.2f} 分。")
    para(doc, f"H4 的平均按时完成率为 {h4[1]['rate']:.3%}。生成器将约八成请求直接分配给同一能力组，其他能力组的空闲节点缺少相应技能。热点组的并发容量与技能覆盖范围共同限制吞吐量。")
    heading(doc, "5  测试与验证", 1)
    para(doc, "公开测试通过 30 项，基础功能折算为 50 分。30 项自拟测试覆盖取消释放、故障改派、旧回执、"
              "目标节点恢复、重复注册、到期优先、依赖级联和八类场景的合法性。新增检查包括同一节点多种能力的唤醒、"
              "跨能力汇合、分批到期时的队列顺序、零费用节点、最后一个空位的目标约束与到期重估。")
    para(doc, "回归脚本在临时目录测试初始骨架和两个缺陷版本。若不核对回执来源，A 的旧回执会提前结束 B 的任务。"
              "若忽略同一时刻新增的占用，两个本可分散的任务会集中到一个节点。对应测试在缺陷版本上失败，在本版上通过。")

    heading(doc, "6  AI 协作与独立验证", 1, page=True)
    para(doc, "项目先提交协议规格与实施计划。初版使用 WorkBuddy 辅助实现和调试，本次使用 Codex 分析耗时、"
              "调整选路、补充测试、运行对照实验、修订报告并重绘图表。具体记录见 docs/AI_LOG.md。")
    table(doc, ["问题", "采用或放弃的方案", "验证依据"], [
        ["改派后的旧回执", "采用任务状态和执行节点双重检查。", "直接向交换机送入旧回执，检查当前归属与唯一交付。"],
        ["等待快节点", "初版试验中，主动等待快节点使 H5 得分从 3.084 降至 3.066。", "保留可行节点过滤，在已有空位之间比较。"],
        ["重复扫描", "按能力定位等待任务，共享同轮节点的成本与公平收益。", "多能力节点测试检查释放与唤醒。表 3-1 在相同输入下比较总耗时。"],
        ["过载与协作", "按可用并发位估算剩余服务次数。对无前驱任务增加时延权重。", "对照 H4 的时延与 H7、H8 的完成率，并检查 H2 公平性的变化。"],
        ["成绩汇总", "取消手填总分，摘要和表格共用未舍入的分组均值。", "逐组核对两份数据的任务得分。缺失、重复或版本不一致时停止生成。"],
    ], widths=[3, 6.3, 6.4], caption="表 6-1  AI 建议、取舍与复查依据")
    para(doc, f"课程仿真器独立维护任务归属、容量和费用。公开用例逐步核对动作与快照，跨种子实验比较各策略的完成率、时延、成本与公平性。")
    heading(doc, "7  结论", 1)
    para(doc, f"按能力检索任务并复用节点评分，使默认 80 组仿真的总耗时减少 {1-new['secs']/old['secs']:.1%}。两轮优化在默认组和复测组分别提高 {total-old['score']:.3f} 分和 {ext_new['score']-ext_old['score']:.3f} 分。协作场景受益于根任务和分支提前完成，热点场景的剩余瓶颈集中在同能力节点的并发容量。")
    heading(doc, "附录  复现方法与资料来源", 1)
    para(doc, "在项目根目录运行以下命令。交换机只依赖 Python 标准库和 baselines.py。"
              "绘图需要 matplotlib，生成报告还需要 python-docx、中文字体和仓库历史。", indent=False)
    code(doc, [
        "python run_public_tests.py",
        "python student_tests/run_tests.py",
        "python student_tests/regress.py",
        "python results/evaluate.py --json results/data/evaluate_10seeds.json",
        "python results/compare_versions.py",
        "python results/run_experiments.py",
        "python results/plot_figures.py",
        "python report/build_report.py",
        "python frontend/console.py",
    ])
    para(doc, "资料来自课程仓库 jwentong/final_project 的 PRD.md、PROTOCOL.md、SCORING.md、"
              "simulator.py 和 public_cases.py，以及课堂讲义《AgentSwitch 学生操作与评分细则》。"
              "本地原始数据见 results/data，测试说明见 student_tests/README.md。", indent=False)
    out = os.path.join(HERE, "REPORT.docx")
    doc.save(out)
    print("已生成", out)
    return out


if __name__ == "__main__":
    build()
