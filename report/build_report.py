"""把报告正文与四张实验图写入学校答题纸模板（标准库直接操作 OOXML）。

运行：
    python report/build_report.py

生成 report/REPORT.docx：保留原封面与诚信承诺书，从第二页起追加正文。
"""

import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "report" / "REPORT.docx"
TEMPLATE = ROOT / "report" / "REPORT.template.docx"
FIG = ROOT / "results" / "figures"


def esc(text):
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def para(text, size=21, bold=False, align="both", before=40, after=120, east="宋体"):
    jc = {"both": "both", "left": "left", "center": "center", "right": "right"}[align]
    return (
        f'<w:p><w:pPr><w:spacing w:before="{before}" w:after="{after}" w:line="360" '
        f'w:lineRule="exact"/><w:jc w:val="{jc}"/></w:pPr>'
        f'<w:r><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" '
        f'w:eastAsia="{east}"/><w:b w:val="{1 if bold else 0}"/>'
        f'<w:color w:val="000000"/><w:sz w:val="{size}"/></w:rPr>'
        f'<w:t>{esc(text)}</w:t></w:r></w:p>'
    )


def image_para(rid, width_emu, height_emu, caption):
    doc_id = int(rid.replace("rIdImg", ""))
    drawing = (
        f'<w:p><w:pPr><w:spacing w:before="60" w:after="40"/><w:jc w:val="center"/></w:pPr>'
        f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{width_emu}" cy="{height_emu}"/>'
        f'<wp:docPr id="{doc_id}" name="fig{doc_id}"/>'
        f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f'<pic:pic><pic:nvPicPr><pic:cNvPr id="{doc_id}" name="fig{doc_id}"/>'
        f'<pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="{rid}"/>'
        f'<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{width_emu}" cy="{height_emu}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
        f'</a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'
    )
    return drawing + para(caption, size=18, align="center", before=20, after=180)


def heading(text):
    return para(text, size=24, bold=True, align="left", before=160, after=100)


def build_body():
    body = [
        para("面向 AI Agents 的智能交换网络设计与仿真", size=30, bold=True, align="center", before=0, after=120),
        para("—— 电话交换原理在应用层任务调度中的映射与实验", size=22, align="center", before=0, after=240),

        heading("一、从电话交换到任务交换：原理映射"),
        para("普通电话交换的核心环节包括号码、信令、接续、话路、释放与话单。本项目把它们逐一映射到面向智能体的应用层交换：号码对应节点 ID 与能力索引，主叫按号码寻址，AgentSwitch 则按 task.skill 查询具备对应能力的在线节点；信令对应 register、discover、request、done、tick、cancel 等事件，它们驱动任务在等待、执行、交付等状态之间迁移；接续对应一次 start 动作，在目标节点上占用一个并发位并建立任务与执行者的关联；话路对应节点上的并发容量，任务执行期间占用、结束后归还；释放对应 result、expire、cancelled 等终态动作，它们释放并发位并结束会话；话单对应每次派发立即支付的 cost，故障改路会产生第二次派发，两次费用都被记录。"),
        para("在层次上，底层分组网络负责把消息可靠地送达交换机与节点，只承担“传送”职能；应用层任务调度负责决定“谁来执行、何时执行、失败后怎么办”，即能力匹配、容量约束、截止时间、依赖关系、排队、改路与计费。两层各司其职，交换机不关心物理传输细节，网络也不理解任务语义。"),

        heading("二、系统架构与交换协议"),
        para("系统由请求方、交换机（Switch）、模拟服务节点与仿真器组成。Switch 维护注册表、能力索引、等待队列与会话表；仿真器独立提供事件、推进时钟并独立计费。step(event) 是唯一在线决策入口，snapshot() 提供可观测状态。一次成功交换的时序为：节点注册 → 请求到达 → 交换机匹配能力与容量并返回 start → 节点完成返回 done → 交换机返回 result 并释放资源。"),
        para("故障恢复时序为：任务在 A 上执行时 A 下线 → 交换机清除旧归属、把任务放回等待队列并立即改派给 B → A 的旧回执到达时被核对并忽略 → B 的有效回执到达后交付一次。该过程保证“单任务最多交付一次”，且两次派发均计入成本。"),

        heading("三、custom 路由算法"),
        para("custom 策略在保证截止时间的前提下，优先按“占用时间 / 容量时间”均衡负载，再按成本、时延、ID 逐级打破平局。其依据是评分公式中的 Jain 公平指数按利用率计算，而不是按瞬时并发数计算：一个慢节点每处理一个任务占用更长的并发位时间，因此要让快速节点承担更多任务才能让各节点利用率接近。"),
        para("伪代码如下：对等待队列按截止时间升序（EDF）排序；对每个就绪任务，先筛选出 finish = now + delay < deadline 的可行节点；在可行节点中选择使 (usage_time + delay) / capacity_time 最小的节点（时间 0 无历史时退化为最小负载）；若无可可行节点则留在队列，待节点空闲或到期。"),
        para("时间复杂度：每次调度对等待队列排序 O(W log W)，每个任务在 O(K) 内扫描同能力节点，其中 W 为等待任务数、K 为同能力节点数，总复杂度 O(W log W + W·K)。"),
        para("一个可能表现较差的场景：当同一能力的所有节点成本相同且延迟相同、任务几乎同时到达时，EDF 与利用率均衡的收益有限，此时 custom 与 least_load 表现接近；若 deadline 高度集中于同一时刻而容量不足，任何在线策略都无法超过系统容量上限，custom 也会因截止时间过紧而拒绝无法按时完成的任务。"),

        heading("四、对照实验与结果"),
        para("实验固定业务输入与随机种子，在同一事件序列上运行 random、round_robin、least_load 与 custom，使用与评测一致的口径统计按时完成率、归一化时延、单位成功成本与利用率公平性。四张图与原始数据见 results/。"),
        image_para("rIdImg1", 5120640, int(5120640 * 0.69), "图 1  到达率与按时完成率：custom 在到达率升高后仍保持最高的按时完成率"),
        image_para("rIdImg2", 5120640, int(5120640 * 0.69), "图 2  节点数与平均服务时延：节点增多时服务时延下降，custom 的时延最低"),
        image_para("rIdImg3", 5120640, int(5120640 * 0.69), "图 3  故障节点比例与完成率：故障比例越高完成率越低，custom 的改派挽回更多任务"),
        image_para("rIdImg4", 5120640, int(5120640 * 0.69), "图 4  各策略单位成功成本：custom 以更低成本完成更多任务"),
        para("以 H8 混合业务（40 节点、600 请求、种子 42）为例，random 与 least_load 均按时完成 561 个任务，custom 完成 591 个，单位成功成本从 least_load 的 5.49 降到 5.14。结论：EDF 排序提升按时完成率，利用率均衡在几乎不增加成本的前提下显著提升公平性。"),

        heading("五、AI 协作与独立验证"),
        para("开发过程使用 AI 辅助理解协议、实现并调优，完整的提示词、建议、采纳或拒绝理由与验证结果记录在 docs/AI_LOG.md。核心代码只依赖 Python 标准库与教师提供的 baselines.py，未读取评测文件、未硬编码答案；公开用例 30/30 通过，自拟测试与全规模仿真无协议错误。受测代码版本与 PR 链接见文末。"),

        heading("六、结论"),
        para("AgentSwitch 把电话交换的寻址、接续、控制与统计概念迁移到应用层任务调度，在并发容量、截止时间与依赖约束下完成动态路由与故障恢复。实验表明，以 EDF 排序加上利用率均衡的 custom 策略在按时完成率、时延、成本与公平性四个维度上都优于三种基准策略。"),

        para("PR 链接：https://github.com/jwentong/final_project/pull/（提交后填写）", size=21, align="left"),
        para("受测代码版本：git log -1 --oneline（提交后填写）", size=21, align="left"),
    ]
    # 封面与正文之间分页
    page_break = '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'
    return page_break + "".join(body)


def main():
    out = ROOT / "report" / "REPORT.docx"
    tmp = ROOT / "report" / "REPORT.tmp.docx"
    if not TEMPLATE.exists():
        shutil.copy(SRC, TEMPLATE)
    with zipfile.ZipFile(TEMPLATE) as zf:
        doc_text = zf.read("word/document.xml").decode("utf-8")

    body = build_body()
    idx = doc_text.rfind("<w:sectPr")
    if idx == -1:
        sys.exit("未找到 body 级 sectPr")
    doc_text = doc_text[:idx] + body + doc_text[idx:]
    # 根元素补充 drawingml 命名空间，保证图片 XML 合法
    doc_text = doc_text.replace(
        "<w:document ",
        '<w:document xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" ',
        1,
    )

    images = [("rIdImg1", FIG / "fig1_arrival_rate.png"),
              ("rIdImg2", FIG / "fig2_node_count.png"),
              ("rIdImg3", FIG / "fig3_fault_ratio.png"),
              ("rIdImg4", FIG / "fig4_unit_cost.png")]

    zin = zipfile.ZipFile(TEMPLATE)
    zout = zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED)
    for item in zin.namelist():
        if item == "word/document.xml":
            zout.writestr(item, doc_text)
        elif item == "word/_rels/document.xml.rels":
            rels = zin.read(item).decode("utf-8")
            add = "".join(
                f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/{rid}.png"/>'
                for rid, _ in images
            )
            rels = rels.replace("</Relationships>", add + "</Relationships>")
            zout.writestr(item, rels)
        elif item == "[Content_Types].xml":
            cts = zin.read(item).decode("utf-8")
            if "png" not in cts:
                cts = cts.replace("</Types>", '<Default Extension="png" ContentType="image/png"/></Types>')
            zout.writestr(item, cts)
        else:
            zout.writestr(item, zin.read(item))
    for rid, path in images:
        zout.writestr(f"word/media/{rid}.png", path.read_bytes())
    zin.close()
    zout.close()
    tmp.replace(out)
    print(f"已生成 {out}")


if __name__ == "__main__":
    main()
