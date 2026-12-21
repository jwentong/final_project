"""Append a reproducible Chinese report to the supplied DOCX template."""

import argparse
import csv
import os
import re
import tempfile
from pathlib import Path
from statistics import mean
from zipfile import ZIP_DEFLATED, ZipFile
from xml.sax.saxutils import escape


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPORT_PATH = PROJECT_ROOT / "report" / "REPORT.docx"
METRICS_PATH = PROJECT_ROOT / "results" / "generated" / "metrics.csv"
DIAGRAMS_PATH = PROJECT_ROOT / "report" / "figures"
BOOKMARK_NAME = "AgentSwitchGeneratedReport"


def load_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def summarize(rows, chart, field, policy=None):
    selected = [
        row
        for row in rows
        if row["chart"] == chart
        and (policy is None or row["policy"] == policy)
        and row[field] not in ("", None)
    ]
    if not selected:
        return None
    return mean(float(row[field]) for row in selected)


def format_metric(value, pattern, unavailable="无可用数据"):
    return unavailable if value is None else pattern.format(value)


def svg_box(x, y, width, height, lines, fill="#eef4fb"):
    parts = [
        '<rect x="{}" y="{}" width="{}" height="{}" rx="8" fill="{}" stroke="#36536f" stroke-width="2"/>'.format(
            x, y, width, height, fill
        )
    ]
    line_height = 22
    first_y = y + height / 2 - (len(lines) - 1) * line_height / 2 + 5
    for index, line in enumerate(lines):
        parts.append(
            '<text x="{}" y="{}" text-anchor="middle" font-size="16">{}</text>'.format(
                x + width / 2, first_y + index * line_height, escape(line)
            )
        )
    return "".join(parts)


def svg_arrow(x1, y1, x2, y2, label, color="#36536f", dashed=False):
    dash = ' stroke-dasharray="7 5"' if dashed else ""
    midpoint_x = (x1 + x2) / 2
    midpoint_y = (y1 + y2) / 2 - 8
    return (
        '<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="{}" stroke-width="2" '
        'marker-end="url(#arrow)"{} />'
        '<text x="{}" y="{}" text-anchor="middle" font-size="13" fill="{}">{}</text>'.format(
            x1,
            y1,
            x2,
            y2,
            color,
            dash,
            midpoint_x,
            midpoint_y,
            color,
            escape(label),
        )
    )


def svg_frame(width, height, content):
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<svg xmlns="http://www.w3.org/2000/svg" width="{}" height="{}" viewBox="0 0 {} {}">'
        '<rect width="100%" height="100%" fill="white"/>'
        '<defs><marker id="arrow" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto">'
        '<path d="M0,0 L10,4 L0,8 z" fill="#36536f"/></marker></defs>'
        '<style>text{{font-family:"Microsoft YaHei",sans-serif;fill:#222}}</style>{}</svg>'
    ).format(width, height, width, height, content)


def generate_report_diagrams(directory):
    directory.mkdir(parents=True, exist_ok=True)

    architecture = [
        svg_box(35, 90, 190, 90, ["simulator.py", "协议校验与指标"], "#eaf2fa"),
        svg_box(300, 90, 165, 90, ["Channel", "JSONL 子进程接口"]),
        svg_box(545, 90, 165, 90, ["worker.py", "事件/动作适配"]),
        svg_box(350, 285, 290, 105, ["student.Switch", "节点表、任务队列、路由状态"], "#eaf5ee"),
        svg_box(35, 385, 205, 90, ["baselines.py", "基准候选选择"], "#fbf3e5"),
        svg_box(725, 385, 180, 90, ["Agent 节点池", "技能 / 容量 / 时延"]),
        svg_box(330, 515, 330, 70, ["frontend/console.py", "直接驱动同一 Switch API"], "#f4eef8"),
        svg_arrow(225, 125, 300, 125, "事件"),
        svg_arrow(300, 155, 225, 155, "响应"),
        svg_arrow(465, 125, 545, 125, "JSONL"),
        svg_arrow(625, 180, 585, 285, "step(event)"),
        svg_arrow(545, 175, 430, 285, "动作"),
        svg_arrow(350, 325, 240, 420, "choose()"),
        svg_arrow(640, 325, 725, 420, "start / done"),
        svg_arrow(495, 515, 495, 390, "step / snapshot"),
    ]
    (directory / "architecture.svg").write_text(
        svg_frame(940, 620, "".join(architecture)), encoding="utf-8"
    )

    def lifelines(actors, bottom):
        xs = actors
        content = []
        for x, name in xs:
            content.append(
                '<text x="{}" y="35" text-anchor="middle" font-size="15" font-weight="bold">{}</text>'
                '<line x1="{}" y1="50" x2="{}" y2="{}" stroke="#999" stroke-dasharray="5 5"/>'.format(
                    x, escape(name), x, x, bottom
                )
            )
        return content

    success = lifelines(
        [(100, "请求方"), (330, "Switch"), (570, "Agent A"), (800, "等待队列")],
        455,
    )
    success.extend(
        [
            svg_arrow(100, 105, 330, 105, "request(T1, math)"),
            svg_arrow(330, 175, 570, 175, "start(T1)"),
            svg_arrow(570, 245, 330, 245, "done(T1, A)"),
            svg_arrow(330, 315, 100, 315, "result(T1)"),
            svg_arrow(330, 385, 800, 385, "唤醒依赖已满足任务"),
        ]
    )
    (directory / "success_sequence.svg").write_text(
        svg_frame(900, 490, "".join(success)), encoding="utf-8"
    )

    recovery = lifelines(
        [
            (100, "Agent A"),
            (300, "Switch"),
            (500, "等待队列"),
            (700, "Agent B"),
            (900, "请求方"),
        ],
        525,
    )
    recovery.extend(
        [
            svg_arrow(100, 100, 300, 100, "offline(A)"),
            svg_arrow(300, 175, 500, 175, "释放容量并重排 T1"),
            svg_arrow(300, 250, 700, 250, "start(T1, B)"),
            svg_arrow(100, 325, 300, 325, "旧 done(T1, A)：忽略", "#b13d3d", True),
            svg_arrow(700, 400, 300, 400, "done(T1, B)"),
            svg_arrow(300, 475, 900, 475, "result(T1)"),
        ]
    )
    (directory / "fault_recovery_sequence.svg").write_text(
        svg_frame(1000, 560, "".join(recovery)), encoding="utf-8"
    )


def build_paragraph(text, style=None, bookmark_start=None, bookmark_end=None):
    if style == "Code":
        properties = '<w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>'
        lines = text.splitlines()
        runs = []
        for index, line in enumerate(lines):
            runs.append(
                '<w:r><w:rPr><w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/>'
                '<w:sz w:val="16"/></w:rPr><w:t xml:space="preserve">{}</w:t></w:r>'.format(
                    escape(line)
                )
            )
            if index < len(lines) - 1:
                runs.append("<w:r><w:br/></w:r>")
        return "<w:p>{}{}</w:p>".format(properties, "".join(runs))

    properties = (
        '<w:pPr><w:pStyle w:val="{}"/></w:pPr>'.format(style) if style else ""
    )
    start = (
        '<w:bookmarkStart w:id="{}" w:name="{}"/>'.format(
            bookmark_start[0], bookmark_start[1]
        )
        if bookmark_start
        else ""
    )
    end = (
        '<w:bookmarkEnd w:id="{}"/>'.format(bookmark_end)
        if bookmark_end is not None
        else ""
    )
    text_run = ""
    if text:
        text_run = (
            '<w:r><w:t xml:space="preserve">{}</w:t></w:r>'.format(
                escape(text)
            )
        )
    return "<w:p>{}{}{}{}{}</w:p>".format(
        properties, start, text_run, end, ""
    )


def build_figure_paragraph(relationship_id, filename, drawing_id):
    extent_x, extent_y = 5486400, 3429000
    return (
        "<w:p><w:r><w:drawing>"
        '<wp:inline distT="0" distB="0" distL="0" distR="0" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" '
        'xmlns:asvg="http://schemas.microsoft.com/office/drawing/2016/SVG/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<wp:extent cx="{}" cy="{}"/>'
        '<wp:docPr id="{}" name="{}"/>'
        '<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>'
        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:pic><pic:nvPicPr><pic:cNvPr id="{}" name="{}"/>'
        '<pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip><a:extLst>'
        '<a:ext uri="{{96DAC541-7B7A-43D3-8B79-37D633B846F1}}">'
        '<asvg:svgBlip r:embed="{}"/></a:ext></a:extLst></a:blip>'
        '<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        '<pic:spPr><a:xfrm><a:off x="0" y="0"/>'
        '<a:ext cx="{}" cy="{}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
        '</pic:pic></a:graphicData></a:graphic></wp:inline>'
        '</w:drawing></w:r></w:p>'
    ).format(
        extent_x,
        extent_y,
        drawing_id,
        escape(filename),
        drawing_id,
        escape(filename),
        relationship_id,
        extent_x,
        extent_y,
    )


def report_paragraphs(rows):
    policy_text = []
    for policy in ("random", "round_robin", "least_load", "custom"):
        rate = summarize(rows, "policy_cost", "completion_rate", policy)
        latency = summarize(rows, "policy_cost", "normalized_latency", policy)
        cost = summarize(rows, "policy_cost", "unit_success_cost", policy)
        fairness = summarize(rows, "policy_cost", "fairness", policy)
        policy_text.append(
            "{}：完成率 {}，归一化时延 {}，单位成功成本 {}，Jain 公平性 {}".format(
                policy,
                format_metric(rate, "{:.2%}"),
                format_metric(latency, "{:.4f}"),
                format_metric(cost, "{:.3f}"),
                format_metric(fairness, "{:.3f}"),
            )
        )

    rate_summary = []
    for x in (0.5, 1.0, 2.0, 4.0):
        selected = [
            row
            for row in rows
            if row["chart"] == "arrival_rate" and float(row["x"]) == x
        ]
        rate_summary.append(
            "{:g} 倍：{:.2%}".format(
                x, mean(float(row["completion_rate"]) for row in selected)
            )
        )

    failure_summary = []
    for x in (0.0, 10.0, 20.0, 25.0):
        selected = [
            row
            for row in rows
            if row["chart"] == "failure_rate" and float(row["x"]) == x
        ]
        failure_summary.append(
            "{:g}%：{:.2%}".format(
                x, mean(float(row["completion_rate"]) for row in selected)
            )
        )

    custom_latencies = []
    for x in (5, 10, 20, 30):
        selected = [
            row
            for row in rows
            if row["chart"] == "node_count_latency"
            and float(row["x"]) == x
            and row["policy"] == "custom"
            and row["average_service_latency_seconds"] not in ("", None)
        ]
        value = (
            mean(float(row["average_service_latency_seconds"]) for row in selected)
            if selected
            else None
        )
        custom_latencies.append(
            "{} 节点：{}".format(
                x, "无成功样本" if value is None else "{:.3f} 秒".format(value)
            )
        )

    return [
        ("Title", "AgentSwitch：有限并发下的任务路由、排队与故障恢复"),
        ("Heading1", "摘要"),
        (
            None,
            "本项目实现一台面向本地模拟 AI Agent 的应用层交换机。系统按身份或技能选择服务节点，在有限并发容量下排队，并处理依赖、回执、超时、取消及节点故障。实现通过公开测试 30/30（50/50）；另外运行种子 42 的四种策略实验，记录原始指标与四张图。实验结果是本地可复现实验，不等同于教师隐藏种子的正式评分。",
        ),
        ("Heading1", "1. 需求与交换模型"),
        (
            None,
            "传统电话交换中的号码在本系统对应 Agent ID 或技能标签；呼叫建立对应 request 与路由；信令对应 register、discover、done、offline、tick 等控制事件；话路对应被占用的并发执行位；释放对应完成、超时、取消或故障时归还容量；话单对应仿真器独立记录的完成率、时延、成本和利用率。",
        ),
        (
            None,
            "底层分组网络负责端到端的数据传输、寻址与链路可靠性；本项目的应用层交换机不替代网络协议，而是在已交付的任务事件上完成能力发现、选路、并发控制、任务关联和失败改路。Agent 只在本地仿真，不代表真实远程服务。",
        ),
        ("Heading1", "2. 架构与协议"),
        (
            None,
            "核心由 Switch、worker、Channel 与离散事件仿真器组成。Switch.step(event) 将一个事件转换为动作列表；snapshot() 返回在线节点、按入队顺序排列的等待任务和任务到 Agent 的活动归属。worker 负责 JSONL 请求/响应，Channel 管理本地子进程，simulator 独立校验动作并计量成功、开销和资源时间。",
        ),
        ("Heading2", "2.1 架构图"),
        ("Caption", "图 2-1 AgentSwitch 模块与控制流"),
        ("Image", "architecture.svg"),
        (
            None,
            "图 2-1：simulator 通过隔离的 JSONL worker 驱动交换机，操作台在本地直接创建相同 Switch 接口；选路基准由教师 baselines.py 提供。",
        ),
        (
            None,
            "任务状态由 waiting 进入 active，并最多进入一次 completed、expired、cancelled 或 rejected 终态。重复任务 ID 不再派发；只有所有前驱成功后才可启动。节点下线会清除其运行归属并按原顺序放回等待队列，之后尝试改路；原节点回执不能完成已改派任务。tick 到期和取消会释放占用，再唤醒其他可运行任务。",
        ),
        (
            None,
            "容量约束为每个节点的活动任务数小于其 capacity。新请求若无在线匹配路由则拒绝；若有路由但暂时无空闲位则排队。调度按入队顺序扫描，跳过前驱未完成或当前不能执行的任务，以避免单个目标阻塞其他独立工作。",
        ),
        ("Heading2", "2.2 成功交换时序图"),
        ("Caption", "图 2-2 请求、服务执行和成功回执"),
        ("Image", "success_sequence.svg"),
        (
            None,
            "图 2-2：请求建立执行归属并占用并发位；匹配的 done 回执交付 result、释放容量，再尝试唤醒等待任务。仿真器以 deadline 前完成作为成功。",
        ),
        ("Heading2", "2.3 故障恢复时序图"),
        ("Caption", "图 2-3 节点下线、任务改派和旧回执处理"),
        ("Image", "fault_recovery_sequence.svg"),
        (
            None,
            "图 2-3：节点故障使其活动任务回到原等待顺序并改派；旧执行归属失效，旧节点回执不能完成新执行。",
        ),
        ("Heading1", "3. 路由策略与复杂度"),
        (
            None,
            "static 选择候选中 ID 最小的节点；random 使用固定随机种子；round_robin 使用成功派发游标；least_load 依据 busy/capacity 升序并以 ID 破同分。custom 的候选评分为 0.35×负载比例 + 0.40×相对服务时延 + 0.25×相对成本，分数相同按 ID 选择。候选先过滤技能、目标与空闲容量。",
        ),
        (
            None,
            "实现没有维护额外索引。一次事件的最坏调度成本约为 O(Q×N log N)，其中 Q 是等待任务数、N 是在线节点数；对每个等待任务重新扫描匹配节点并进行候选排序。状态空间为 O(Q+N+A)，A 为执行中任务数。小型课程仿真便于审计；若扩大规模，可在保持行为一致的前提下加入能力索引和增量优先队列。",
        ),
        ("Heading2", "3.1 调度伪代码"),
        (
            "Code",
            "for task in waiting_order:",
        ),
        ("Code", "    if now >= task.deadline: continue"),
        ("Code", "    if not all(task.deps are completed): continue"),
        (
            "Code",
            "    candidates = online nodes matching skill/target",
        ),
        ("Code", "                 and with a free capacity slot"),
        ("Code", "    if not candidates: continue"),
        ("Code", "    node = select(policy, candidates)"),
        ("Code", "    reserve(node); mark_active(task, node)"),
        ("Code", "    emit [start, task.id, node.id]"),
        (
            None,
            "先终止到期任务，再按 FIFO 顺序检查就绪性和节点容量；基准策略或 custom 仅在过滤后的候选集合中选择节点。前驱未完成或候选为空时跳过该任务，不阻塞其他独立任务。",
        ),
        (
            None,
            "表现较差的场景：custom 使用固定的负载/时延/成本权重，没有把单个任务的剩余 deadline slack 纳入评分。极紧 deadline 下，它可能为了较低成本选择较慢服务者而错过时限；热点技能也可能集中到快且便宜的节点。seed=42 的 H1–H8 平均 Jain 公平性中 custom 为 0.694，低于 random 的 0.815，显示了该权衡。可改进为把剩余宽限时间加入评分，并对技能池做负载约束。",
        ),
        ("Heading1", "4. 实验设计与可复现性"),
        (
            None,
            "results/run_experiments.py 以 seed=42 通过 Channel 运行真实 Switch 和教师 simulator。random、round_robin、least_load、custom 在每个实验点复用同一事件序列，共 80 组策略测量。到达率实验使用 H4 事件序列（400 请求），到达倍率为 0.5、1、2、4，并保持每个任务的 deadline 宽限；节点规模实验使用 H1 的 200 请求和 5、10、20、30 个节点；故障实验使用 H5 的 500 请求，离线节点比例为 0%、10%、20%、25%，离线 20 秒后恢复；成本实验使用 H1–H8 默认请求数 100、2000、400、400、500、300、400、600。脚本用标准库输出 CSV、运行参数 JSON 和 SVG，不依赖外部绘图库。",
        ),
        (
            None,
            "附图与坐标单位：图 4-1 results/generated/arrival_rate.svg，x=到达率倍率、y=按时完成率（%）；图 4-2 node_count_latency.svg，x=节点数（个）、y=成功任务平均服务时延（秒）；图 4-3 failure_rate.svg，x=离线节点比例（%）、y=按时完成率（%）；图 4-4 policy_cost.svg，x=H1–H8 场景、y=单位成功成本（成本单位/成功任务）。原始数据与参数分别在 metrics.csv 和 metadata.json。",
        ),
        ("Heading2", "4.1 到达率"),
        (
            None,
            "四种策略的平均按时完成率在 0.5、1、2、4 倍基准到达率下分别为 {}。随负载增加，完成率下降；同一到达率下四种策略结果接近，说明此场景主要受热点技能资源和截止时间约束，而非策略随机性单独决定。".format(
                "、".join(rate_summary)
            ),
        ),
        ("Caption", "图 4-1 到达率倍率与按时完成率"),
        ("Image", "arrival_rate.svg"),
        ("Heading2", "4.2 节点规模与服务时延"),
        (
            None,
            "custom 策略的成功任务平均服务时延为 {}。5 个节点时每种技能只有少量服务者，扩容到 10–20 个节点明显降低排队与执行时延；由 20 增至 30 个节点后改善趋缓。该结果对应固定请求序列和 seed=42，不应外推为所有工作负载的普遍规律。".format(
                "、".join(custom_latencies)
            ),
        ),
        ("Caption", "图 4-2 节点数量与成功任务平均服务时延"),
        ("Image", "node_count_latency.svg"),
        ("Heading2", "4.3 节点故障"),
        (
            None,
            "四种策略的平均按时完成率在离线节点比例 0%、10%、20%、25% 下分别为 {}。提高离线比例会减少可用并发与技能覆盖，完成率随之下降；故障在同一序列中配对比较，并为离线节点安排恢复事件。".format(
                "、".join(failure_summary)
            ),
        ),
        ("Caption", "图 4-3 离线节点比例与按时完成率"),
        ("Image", "failure_rate.svg"),
        ("Heading2", "4.4 策略成本"),
        (
            None,
            "H1–H8 seed=42 的策略均值如下：{}。custom 在该样本中完成率和时延较好、单位成功成本较低，但 Jain 公平性均值较低，体现偏向快且便宜节点可能造成负载集中。random、轮询与 least_load 的相对名次随场景而变；成本应与完成率和时延共同解释，而不能单独作为优劣结论。".format(
                "；".join(policy_text)
            ),
        ),
        ("Caption", "图 4-4 H1–H8 各策略单位成功成本"),
        ("Image", "policy_cost.svg"),
        ("Heading1", "5. 测试与边界"),
        (
            None,
            "公开协议用例 30/30 通过，折算完成度 50/50；5 个自拟标准库测试覆盖完成后唤醒、故障改路与旧回执、取消释放、截止时间释放，以及同节点恢复重试时的旧完成事件。默认 H1–H8 实验通过教师仿真器校验，输出见 metrics.csv。操作台通过真实 Switch 驱动状态，并以事件队列模拟完成回执和时限。",
        ),
        (
            None,
            "已知限制：实验报告基于单一种子，且节点规模、故障比例实验是明确构造的参数扫描；需要多种子置信区间才能支持更强的一般性结论。终端操作台为本地演示工具，不是多进程网络服务，也没有持久化或权限控制。隐藏评测分数只能由课程评测给出。",
        ),
        ("Heading1", "6. AI 协作与诚信说明"),
        (
            None,
            "AI 协作用于按协议实现状态机、定位公开用例差异、构建终端界面与实验脚本、整理文档。建议维护活动归属、队列和依赖被采纳；首轮对有效回执时间的过度限制和对短 deadline 任务的预过滤被公开用例否定后修正（28/30 到 30/30）。随后 H4 完整仿真发现到期等待任务仍可能启动，增加 deadline 检查后 80 组实验完成。图表和 Word 内容采用标准库 CSV/SVG/OOXML，不安装新依赖，以满足评分环境的复现限制。命令、失败原因与验证证据记录于 docs/ACCEPTANCE.md，采纳理由记录于 docs/AI_LOG.md。提交前，学生应自行理解代码与实验、核验数据、填写封面个人信息并完成诚信声明；公开副本保留空白身份与签名字段。",
        ),
        ("Heading1", "复现命令"),
        (None, "python run_public_tests.py"),
        (None, "python -m unittest discover -s student_tests -v"),
        (None, "python results/run_experiments.py --seed 42"),
        (None, "python frontend/console.py --mode custom"),
    ]


def append_report(path, rows, figures_dir, diagrams_dir):
    with ZipFile(path, "r") as source:
        members = [(info, source.read(info.filename)) for info in source.infolist()]
    documents = {info.filename: data for info, data in members}
    xml = documents["word/document.xml"].decode("utf-8")
    rels_path = "word/_rels/document.xml.rels"
    rels_xml = documents[rels_path].decode("utf-8")
    generated_rel_pattern = (
        r'<Relationship\b(?=[^>]*Target="media/agentswitch_[^"]+\.svg")[^>]*/>'
    )
    rels_xml = re.sub(generated_rel_pattern, "", rels_xml)
    next_relationship_id = max(
        (int(value) for value in re.findall(r'\bId="rId(\d+)"', rels_xml)),
        default=0,
    ) + 1
    image_relationships = {}
    image_relationships_xml = []
    image_sources = {
        "architecture.svg": diagrams_dir / "architecture.svg",
        "success_sequence.svg": diagrams_dir / "success_sequence.svg",
        "fault_recovery_sequence.svg": diagrams_dir / "fault_recovery_sequence.svg",
        "arrival_rate.svg": figures_dir / "arrival_rate.svg",
        "node_count_latency.svg": figures_dir / "node_count_latency.svg",
        "failure_rate.svg": figures_dir / "failure_rate.svg",
        "policy_cost.svg": figures_dir / "policy_cost.svg",
    }
    for filename, image_path in image_sources.items():
        if not image_path.is_file():
            raise FileNotFoundError("报告图表不存在: {}".format(image_path))
        relationship_id = "rId{}".format(next_relationship_id)
        next_relationship_id += 1
        image_relationships[filename] = relationship_id
        target = "media/agentswitch_{}".format(filename)
        image_relationships_xml.append(
            '<Relationship Id="{}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="{}"/>'.format(
                relationship_id, target
            )
        )
        documents["word/{}".format(target)] = image_path.read_bytes()
    rels_xml = rels_xml.replace(
        "</Relationships>",
        "{}{}".format("".join(image_relationships_xml), "</Relationships>"),
    )
    documents[rels_path] = rels_xml.encode("utf-8")

    content_types_path = "[Content_Types].xml"
    content_types = documents[content_types_path].decode("utf-8")
    if 'Extension="svg"' not in content_types:
        content_types = content_types.replace(
            "</Types>",
            '<Default Extension="svg" ContentType="image/svg+xml"/></Types>',
        )
    documents[content_types_path] = content_types.encode("utf-8")

    marker = re.search(
        r'<w:bookmarkStart\b(?=[^>]*w:name="{}")[^>]*w:id="(\d+)"[^>]*/?>'.format(
            BOOKMARK_NAME
        ),
        xml,
    )
    section_start = xml.rfind("<w:sectPr")
    if section_start < 0:
        section_start = xml.rfind("</w:body>")
    if marker:
        paragraph_start = xml.rfind("<w:p", 0, marker.start())
        prefix = xml[:paragraph_start]
        suffix = xml[section_start:]
        bookmark_id = marker.group(1)
    else:
        prefix = xml[:section_start]
        suffix = xml[section_start:]
        existing_ids = [
            int(value)
            for value in re.findall(
                r'<w:bookmarkStart\b[^>]*w:id="(\d+)"', xml
            )
        ]
        bookmark_id = str(max(existing_ids, default=0) + 1)

    page_break = (
        '<w:p><w:bookmarkStart w:id="{}" w:name="{}"/>'
        '<w:r><w:br w:type="page"/></w:r></w:p>'.format(
            bookmark_id, BOOKMARK_NAME
        )
    )
    body = [page_break]
    paragraphs = report_paragraphs(rows)
    existing_drawing_ids = [
        int(value)
        for value in re.findall(r'<wp:docPr\b[^>]*\bid="(\d+)"', xml)
    ]
    next_drawing_id = max(existing_drawing_ids, default=0) + 1
    for index, (style, text) in enumerate(paragraphs):
        if style == "Image":
            body.append(
                build_figure_paragraph(
                    image_relationships[text], text, next_drawing_id
                )
            )
            next_drawing_id += 1
            continue
        if style == "Caption":
            style = None
        end = bookmark_id if index == len(paragraphs) - 1 else None
        body.append(build_paragraph(text, style=style, bookmark_end=end))
    documents["word/document.xml"] = (prefix + "".join(body) + suffix).encode("utf-8")

    handle, temporary_name = tempfile.mkstemp(
        prefix=".REPORT-", suffix=".tmp", dir=str(path.parent)
    )
    os.close(handle)
    temporary_path = Path(temporary_name)
    try:
        with ZipFile(temporary_path, "w", ZIP_DEFLATED) as destination:
            written = set()
            for info, _ in members:
                destination.writestr(info, documents[info.filename])
                written.add(info.filename)
            for name, content in documents.items():
                if name not in written:
                    destination.writestr(name, content, compress_type=ZIP_DEFLATED)
        os.replace(temporary_path, path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metrics", type=Path, default=METRICS_PATH)
    parser.add_argument("--report", type=Path, default=REPORT_PATH)
    args = parser.parse_args()
    if not args.metrics.is_file():
        parser.error("未找到实验指标，请先运行 results/run_experiments.py")
    rows = load_rows(args.metrics)
    generate_report_diagrams(DIAGRAMS_PATH)
    append_report(args.report, rows, args.metrics.parent, DIAGRAMS_PATH)
    print("已将 {} 条实验测量的报告写入 {}".format(len(rows), args.report))


if __name__ == "__main__":
    main()
