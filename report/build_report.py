"""Build the course report from the original supplied school cover.
Requires python-docx and matplotlib only for rebuilding the report.
"""
from pathlib import Path
import hashlib
import json
import statistics
import sys
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.style import WD_STYLE_TYPE
from docx.shared import Inches,Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parents[1]
RESULTS=ROOT/'results'
DATA=json.loads((RESULTS/'experiments.json').read_text())
VALID=json.loads((RESULTS/'validation.json').read_text())
VERSION=json.loads((RESULTS/'code_version.json').read_text())
RUNTIME=json.loads((RESULTS/'runtime_verification.json').read_text())
TUNING=json.loads((RESULTS/'custom_tuning.json').read_text())
DOC=Document(ROOT/'report/TEMPLATE.docx')


def font(run,size=11,bold=False,cjk='宋体'):
    run.font.name='Times New Roman'
    run.font.size=Pt(size)
    run.font.bold=bold
    run.font.color.rgb=RGBColor(0,0,0)
    run._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),cjk)
    return run


def style(name,size=11,bold=False):
    s=DOC.styles.add_style(name,WD_STYLE_TYPE.PARAGRAPH) if name not in DOC.styles else DOC.styles[name]
    s.base_style=DOC.styles['Normal']
    s.font.name='Times New Roman';s.font.size=Pt(size);s.font.bold=bold;s.font.color.rgb=RGBColor(0,0,0)
    s.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'宋体')
    pf=s.paragraph_format
    pf.line_spacing=1.12;pf.space_before=Pt(0);pf.space_after=Pt(4)
    snap=OxmlElement('w:snapToGrid');snap.set(qn('w:val'),'0');s.element.get_or_add_pPr().append(snap)
    return s

style('Report Body',11)
style('Report Small',9)
style('Report Code',9)
style('Report Caption',9.5)
for name,size in [('Title',17),('Heading 1',14),('Heading 2',12)]:
    s=DOC.styles[name] if name in DOC.styles else DOC.styles.add_style(name,WD_STYLE_TYPE.PARAGRAPH,builtin=True)
    s.font.name='Times New Roman';s.font.size=Pt(size);s.font.bold=True
    if name.startswith('Heading'):
        outline=OxmlElement('w:outlineLvl');outline.set(qn('w:val'),str(int(name[-1])-1));s.element.get_or_add_pPr().append(outline)
    s.font.color.rgb=RGBColor(0,0,0)
    s.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'黑体')
    s.paragraph_format.space_before=Pt(10 if name!='Title' else 0)
    s.paragraph_format.space_after=Pt(7)
    s.paragraph_format.keep_with_next=True
    for border in s.element.xpath('./w:pPr/w:pBdr'):
        border.getparent().remove(border)


def para(text='',small=False,bold=False):
    p=DOC.add_paragraph(style='Report Small' if small else 'Report Body')
    font(p.add_run(text),9 if small else 11,bold)
    return p


def heading(text,level=1):
    p=DOC.add_paragraph(text,style=f'Heading {level}')
    return p


def newpage(text):
    DOC.add_page_break();heading(text)


def table(headers,rows,widths=None):
    t=DOC.add_table(rows=1,cols=len(headers))
    t.autofit=False
    if widths:
        for col,w in zip(t.columns,widths): col.width=Inches(w)
    for i,text in enumerate(headers):
        c=t.rows[0].cells[i];p=c.paragraphs[0]
        font(p.add_run(str(text)),9.5,True)
        shading=OxmlElement('w:shd');shading.set(qn('w:fill'),'EDEFF2');c._tc.get_or_add_tcPr().append(shading)
    repeat=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for data in rows:
        cells=t.add_row().cells
        for c,text in zip(cells,data):
            p=c.paragraphs[0];p.style=DOC.styles['Report Body'];p.paragraph_format.space_after=Pt(2.5);p.paragraph_format.space_before=Pt(2.5)
            p.paragraph_format.line_spacing=1.1
            font(p.add_run(str(text)),9.5)
            c.vertical_alignment=0
    borders=OxmlElement('w:tblBorders')
    for edge in ['top','left','bottom','right','insideH','insideV']:
        b=OxmlElement('w:'+edge);b.set(qn('w:val'),'single');b.set(qn('w:sz'),'4');b.set(qn('w:color'),'D9D9D9');borders.append(b)
    t._tbl.tblPr.append(borders)
    for row in t.rows:
        props=row._tr.get_or_add_trPr();no=OxmlElement('w:cantSplit');props.append(no)
        if widths:
            for c,w in zip(row.cells,widths):c.width=Inches(w)
    return t


def code(text):
    p=DOC.add_paragraph(style='Report Code')
    p.paragraph_format.line_spacing=1.05
    for i,line in enumerate(text.splitlines()):
        r=p.add_run(('\n' if i else '')+line);font(r,9);r.font.name='Consolas'
    return p


def picture(filename,caption,width=6.1):
    p=DOC.add_paragraph(style='Report Body');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(RESULTS/'figures'/filename),width=Inches(width))
    cp=DOC.add_paragraph(caption,style='Report Caption');cp.alignment=WD_ALIGN_PARAGRAPH.CENTER


def row(family,x,mode):
    return next(r for r in DATA['summary'] if r['experiment']==family and r['x']==x and r['strategy']==mode)


def pct(value):return f'{100*value:.2f}%'
def num(value):return '无可用数据' if value is None else f'{value:.2f}'
def mean(rows,key):return statistics.mean(r[key] for r in rows)


def link(p,label,url):
    from docx.opc.constants import RELATIONSHIP_TYPE
    rel=p.part.relate_to(url,RELATIONSHIP_TYPE.HYPERLINK,is_external=True)
    el=OxmlElement('w:hyperlink');el.set(qn('r:id'),rel)
    r=OxmlElement('w:r');props=OxmlElement('w:rPr')
    col=OxmlElement('w:color');col.set(qn('w:val'),'245EDB');props.append(col)
    size=OxmlElement('w:sz');size.set(qn('w:val'),'18');props.append(size);r.append(props)
    text=OxmlElement('w:t');text.text=label;r.append(text);el.append(r);p._p.append(el)


# Fill only the blank student fields; preserve all template paragraphs and declarations.
for index,text in [(1,'2024221047'),(6,'王真珍'),(10,'24级通信工程')]:
    cell=DOC.tables[0].rows[1].cells[index]
    font(cell.paragraphs[0].add_run(text),9 if index==1 else 11)
    cell.paragraphs[0].alignment=WD_ALIGN_PARAGRAPH.CENTER

section=DOC.add_section(WD_SECTION.NEW_PAGE)
section.top_margin=Inches(.72);section.bottom_margin=Inches(.7)
section.left_margin=Inches(.9);section.right_margin=Inches(.9)
for grid in section._sectPr.findall(qn('w:docGrid')):
    grid.set(qn('w:type'),'default')
section.header.is_linked_to_previous=False;section.footer.is_linked_to_previous=False
hp=section.header.paragraphs[0];hp.text='现代交换原理 2026—2027 学年第一学期'
for r in hp.runs:font(r,8.5)
fp=section.footer.paragraphs[0];fp.alignment=WD_ALIGN_PARAGRAPH.CENTER
font(fp.add_run('AgentSwitch   王真珍 2024221047   第 '),8.5)
for instruction,tail in [('PAGE',' 页 / 共 '),('NUMPAGES',' 页')]:
    field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),instruction);fp._p.append(field)
    font(fp.add_run(tail),8.5)

DOC.add_paragraph('AgentSwitch 智能交换网络设计与仿真',style='Title')
para('王真珍  2024221047  24级通信工程',bold=True)
para('实验记录日期 2026年12月21日；Python 3.12.16；代码与结果由本次 AI 辅助开发会话在 Linux 云环境生成并验证。',small=True)
para('PR 链接：尚未创建，提交前由本人填入实际链接。',bold=True)
para('受测核心提交：'+VERSION['tested_core_commit'],small=True)
para('student.py SHA-256：'+VERSION['student_sha256'],small=True)
heading('一 实验目标与主要结果')
para('本项目实现应用层任务交换机：请求方只提供能力、截止时间和可选目标节点，交换机负责发现、排队、接续、资源占用、故障改路及唯一交付。节点由本地仿真器模拟，不调用付费模型服务。设计依据为课程 PRD、PROTOCOL 和 SCORING [1—3]。')
para('本地验证已通过教师原版公开用例 30/30 和自拟用例 14/14。冻结 custom 后，在额外三种子的八类公开生成场景中，等权平均按时完成率为 93.99%，平均性能指标 P 为 0.8241。这里不是教师隐藏评测，也不据此承诺最终隐藏分数。')
heading('电话交换与任务交换的联系',2)
table(['电话交换概念','本项目中的实现','需要解决的差别'],[
 ('号码分析与选路','target 指定 ID，skill 按能力匹配','一个能力可以对应多个节点，需比较容量与期限'),
 ('信令与接续','register / request / done 驱动状态','任务和执行尝试需关联，重复消息必须幂等'),
 ('话路占用与释放','start 占一个并发槽，终态统一释放','离线和取消都要归还资源，容量更新不能抹掉占用'),
 ('话单与计费','每次 start 独立计费','失败或重试也付费，成功成本不能只算最终一次')],[1.25,2.1,3.1])
para('系统使用存储转发式的任务接续：有路由但满载时进入等待队列；没有匹配节点的新请求立即拒绝。能力发现包含忙节点，发现服务与立即接续是两个不同步骤。')

newpage('二 系统架构与协议')
para('系统由请求方/操作台、Switch 和模拟节点组成。教师仿真器独立推进时间、检验动作、计算费用和利用率；核心交换机仅接收当前事件，不读取仿真器的未来事件堆。网页采用同一个 Switch 实例，事件日志保存原始输入、返回动作和事后快照。')
table(['模块','状态与职责','主要文件'],[
 ('在线注册与能力索引','在线节点、skills、capacity、busy、delay、cost','student.py'),
 ('任务会话与依赖','全量 ID/终态、成功集合、前驱与后继','student.py'),
 ('等待与调度','OrderedDict 等待队列，FCFS 或 custom EDF','student.py'),
 ('到期与资源账本','截止最小堆、统一释放、用量与预约槽秒','student.py'),
 ('交互操作台','事件堆、JSON API、拓扑、路径、队列和结果','frontend/server.py、index.html'),
 ('独立验证与实验','原版 worker/Channel/simulator 校验与计费','教师原文件、results 脚本')],[1.2,3.05,2.2])
heading('输入动作与可观察状态',2)
para('业务输入为 register、offline、discover、request、done、cancel、tick。返回动作包括 found、start、result、expire、reject、cancelled。一次事件可输出多个动作，但终态动作必须先于随后释放空位产生的 start。worker 将 reset 与 snapshot 转接，不由核心向标准输出打印调试信息。')
code('step(event) -> list\nsnapshot() -> {online: [节点ID升序],\n               waiting: [按实际入队顺序],\n               active: {任务ID: 当前执行节点}}')
heading('资源与依赖不变量',2)
para('等待与活动集合互斥；每个已知任务只能拥有一个当前执行节点；每个终态最多产生一次。派发必须满足在线、能力与目标匹配、有空位、前驱全部成功且 now < deadline。重复注册保留 busy，若容量降低到占用以下，则停止新派发，等待原任务逐步释放。')
para('依赖采用成功语义：失败、取消或尚未出现的前驱都不会解锁后继。两个分支可以同时执行，汇合要等两条分支全部成功。终态 ID 保留到场景结束，防止后续重复请求重新执行。')

newpage('三 边界行为与接续验收')
para('每次 step 先处理 deadline ≤ now 的全部任务，再处理当前回执或其他输入，最后调度等待任务。因此完成时刻恰好等于截止时间仍应 expire。以下动作与快照均由实际 Switch 调用保存，原始证据为 results/acceptance_traces.json。')
table(['时刻 秒','正常路径','故障路径'],[
 ('0','注册 A/B；活动为空','相同初态，A/B 均可执行 math'),
 ('1','start T1 A','start T1 A'),
 ('3','tick，无新动作','A 离线，start T1 B'),
 ('5','收到 A 回执，result T1','A 的旧回执，返回 []'),
 ('7','无活动任务','收到 B 回执，result T1；活动为空'),
 ('派发费用','6，一次派发','8=6+2，两次派发全部计费')],[.85,2.7,2.8])
heading('阶段一前后快照',2)
code('查询 math: [["found", ["A", "B"]]]\n任务前: {"online":["A","B"],"waiting":[],"active":{}}\n指定 A 后: {"online":["A","B"],"waiting":[],"active":{"T1":"A"}}\n交付后: {"online":["A","B"],"waiting":[],"active":{}}')
heading('其他边界',2)
table(['情况','实现行为'],[
 ('重复请求与重复取消','忽略已见请求 ID；终态不再产生第二次确认或派发'),
 ('全忙与阻塞前驱','有匹配则排队；跳过未就绪前驱，继续检查其他任务'),
 ('取消释放','先 cancelled，再占用该空位调度已就绪任务'),
 ('故障暂无替代','中断任务重新入队；允许等待节点恢复，期限不延长'),
 ('旧回执','只接受当前节点的回执；忽略重复、跨节点及早于本次预期完成的回执')],[1.35,5.0])
para('协议未包含 attempt_id。若同一节点恢复并重试，同 ID 的任意迟到旧回执可能与新回执无法区分；当前时间下界过滤不能完全消除此信息歧义。彻底解决需要扩展协议，不能擅自要求教师增加字段。',small=True)

newpage('四 调度算法与复杂度')
table(['策略','规则'],[
 ('static','合法可用节点中 ID 最小者'),
 ('random','每个 Switch 以 42 初始化随机生成器，从 ID 排序候选中抽取'),
 ('round_robin','游标从 0 开始，成功派发后加一，对当前候选池取模'),
 ('least_load','busy/capacity 最小，同负载按 ID'),
 ('custom','就绪任务 EDF；严格期限可行性；综合耗时、费用、历史负载及拥塞')],[1.25,5.1])
para('custom 先过滤 now + delay ≥ deadline 的节点。若当前只有慢节点空闲而快速节点仍忙，则暂不派发，允许快速节点释放后接续。它不直接拒绝这种仍可能等到快速资源的任务，也不预测未来离线。')
code('对 ready 按 (deadline, -已知直接后继数, 原请求次序) 排序\n对每个任务，过滤在线/能力/目标/容量/严格期限候选\n对可行节点求 score 最小者：\n  0.25 × delay/window\n+ 0.20 × max(0, 1 - 4/max(4,cost))\n+ 6.4  × u\n+ 0.08 × pressure × delay/min_delay\n派发并占槽；没有可行候选则保留等待')
para('window 是允许时长；pressure=min(4, 同能力已就绪数/匹配总容量)；u=(历史占用槽秒+预约剩余槽秒)/max(1,历史在线容量槽秒+容量×min_delay)。u 是历史负载代理，不是教师最终 Jain 指数。费用收益在参考值 4 以下饱和，因此成本项不会无限奖励极便宜而很慢的节点。')
para('开发种子 42/43/44 上公平权重从 0.03 至 6.4 共比较八点，八类平均 P 从 0.79032 提升到 0.80854，选定 6.4 后冻结。3.2 与 6.4 的差仅约 0.00051，说明该范围收益趋缓；参数不应被解释成跨所有业务的最优值。完整 192 次运行见 custom_tuning.json。')
heading('复杂度与反例',2)
para('设 N 为节点数，W 为等待数，K 为单任务匹配节点数上界，D 为本轮依赖检查数，X 为到期数，T 为已接收任务数。custom 单事件为 O(N+W log W+WK+D+X log T)，空间为 O(T+E+N)，E 是依赖边总数。基准候选排序还包含 O(WK log K)。')
para('反例（results/counterexample.py 已实测）：A 先指定执行十个任务后空闲，耗时 1 秒；B 历史空闲，耗时 4 秒。费用同为 4 且期限宽松时，custom 为新任务选择 B。这改善负载平衡但增加单任务时延，说明算法不保证各项指标最优。')

newpage('五 实验设计与独立种子验证')
para('所有策略运行原版 simulator.simulate，由教师代码独立检查动作并计费。开发种子为 42/43/44；冻结后的独立验证种子为 101/202/303。八类按原版默认节点数和任务数运行；以下为三种子均值，按类别等权统计。总计五策略×八类×三种子=120 次验证运行。')
headers=['类别','节点/任务','custom R','custom P','轮询 P','最小负载 P']
rows=[]
counts=[(10,100),(100,2000),(20,400),(20,400),(30,500),(20,300),(30,400),(40,600)]
labels=['常规','大规模','突发','热点','异构高负载','故障恢复','并行汇合','混合']
for g,(count,total) in enumerate(counts,1):
    b=[r for r in VALID['rows'] if r['group']==g and r['strategy']=='custom']
    rr=[r for r in VALID['rows'] if r['group']==g and r['strategy']=='round_robin']
    ll=[r for r in VALID['rows'] if r['group']==g and r['strategy']=='least_load']
    rows.append((f'H{g} {labels[g-1]}',f'{count}/{total}',pct(mean(b,'rate')),f"{mean(b,'P'):.4f}",f"{mean(rr,'P'):.4f}",f"{mean(ll,'P'):.4f}"))
table(headers,rows,[1.2,.85,1.0,1.0,1.0,1.3])
para('按八类等权平均，custom R=93.99%、L=0.2958、C=5.6327、J=0.9671、P=0.8241；random P=0.7699，round_robin P=0.7690，least_load P=0.7637，static P=0.7419。八类均无协议中断，但热点仍受能力瓶颈约束，不能宣称接近全业务满分。')
code('P = 0.40R + 0.25(1-L) + R[0.20min(1,4/C) + 0.15J]')
para('R 为按时成功率；L 为全部请求归一化时延，失败记 1；C 为全部派发费用/按时成功数；J 为同能力利用率 Jain 指数。四图中的平均服务时延是成功任务的秒数，不是 L。没有成功时 C 为无可用数据。')
heading('四图统一控制条件',2)
para('三种子每点固定 360 请求、math/code/text 三类能力。节点容量 1～3，执行耗时 2～9 秒，每次费用 1～9，允许时长 20～45 秒。请求与节点用独立随机流；每个点各策略共享相同输入哈希。点为均值，误差棒为三种子的样本标准差，只作描述，不据此声明显著性。')
para('保存 45 份完整输入、225 次运行、每次成功的实际时延、raw.csv、summary.csv 和 PNG/SVG。源代码 SHA-256 已写入 experiments.json，输入哈希可核对控制变量是否一致。')

newpage('六 到达率与按时完成率')
picture('01_arrival_rate.png','图 1 到达率与按时完成率  三种子均值及样本标准差')
para('固定 12 个节点与同一批任务，只将同一单位指数到达间隔除以目标到达率，deadline 随到达时间平移，每个任务允许时长保持不变。横轴是生成器指定的到达强度，有限样本的实际到达频率会有随机波动。')
table(['到达率 请求/秒','custom 成功率','least_load 成功率','custom 成功时延 秒'],[
 (str(x),pct(row('arrival',x,'custom')['rate']),pct(row('arrival',x,'least_load')['rate']),num(row('arrival',x,'custom')['mean_success_latency'])) for x in [1,4,8]],[1.4,1.45,1.7,1.8])
para('到达率不高于 2 时各策略都完成全部请求，说明低负载下选路差异尚未转化为失败。到达率升至 8 时，custom 为 93.52%，least_load 为 84.54%，差约 8.98 个百分点；更多任务同时竞争容量，期限排序与可行性过滤开始发挥作用。')
para('但此时 custom 成功任务平均耗时 18.50 秒，least_load 为 17.11 秒。custom 交付了更多等待较久的任务，条件平均时延反而更大。这不是完成率优势的反证，也不能把另一个策略较短的平均值直接解释成全部请求体验更好。')
para('数据：results/raw.csv 中 experiment=arrival；全部成功时延在 success_latencies/；原始输入按 arrival_到达率_种子.json 命名。',small=True)

newpage('七 节点数与平均服务时延')
picture('02_node_count.png','图 2 节点数对成功任务时延及按时完成率的影响')
para('固定请求、允许时长及到达率 2.5 请求/秒，只改变注册节点数。节点随机流与任务流分开，增加节点不会改变任何任务；原有节点的能力、容量、耗时与费用也不变。左图为成功任务实际时延，右图同时报告成功率。')
table(['节点数','custom 时延 秒','custom 成功率','least_load 时延 秒','least_load 成功率'],[
 (str(x),num(row('nodes',x,'custom')['mean_success_latency']),pct(row('nodes',x,'custom')['rate']),num(row('nodes',x,'least_load')['mean_success_latency']),pct(row('nodes',x,'least_load')['rate'])) for x in [4,8,12,32]],[.7,1.4,1.4,1.45,1.4])
para('custom 从 4 节点的 21.71 秒降至 12 节点的 5.38 秒，同时成功率从 56.48% 提升至 100%。因此这段时延下降并不是通过拒绝更多难任务得到的；容量增加同时减轻排队并恢复成功交付。')
para('从 12 增加到 32 节点后成功率保持 100%，时延仅进一步降到 4.77 秒，收益趋缓。此时排队已较少，主要剩下节点本身的服务耗时；继续增加节点不能把非零服务时间消除。4 节点下 custom 时延略长于 least_load，但多完成约 9.17 个百分点，同样存在成功样本集合差异。')
para('数据：results/raw.csv 中 experiment=nodes；两个子图共享相同横轴点。若要讨论单个任务的因果时延，需要另做共同成功任务集合上的配对分析，本报告未把本图解释为这种配对结论。',small=True)

newpage('八 故障比例与完成率')
picture('03_failure_ratio.png','图 3 固定业务下节点离线比例与按时完成率')
para('固定 20 个节点和同一批业务，到达率 3.5 请求/秒。将节点按同一随机排列取前缀，在本种子最后一个请求到达时刻的 35% 处统一离线；故障比例为 0%、25%、50%、75%，本实验不恢复。每个种子的故障时间保持相同，避免比例变化同时改变故障早晚。')
table(['离线比例','custom 成功率','least_load 成功率','custom 单位成功成本'],[
 (f'{int(x*100)}%',pct(row('failure',x,'custom')['rate']),pct(row('failure',x,'least_load')['rate']),num(row('failure',x,'custom')['cost'])) for x in [0,.25,.5,.75]],[1.1,1.7,1.8,1.75])
para('无故障与 25% 离线时各策略仍可全部完成，剩余容量能够吸收任务。75% 节点离线时，custom 完成率为 68.89%，least_load 为 63.24%；custom 单位成功成本为 5.58，已高于无故障时约 4.98，因为中断后再次派发仍需付费。能力组可能损失全部在线节点，此时新请求也可能无路由拒绝。')
table(['种子','固定故障时刻 秒','75% 故障节点数'],[
 ('42','34.197812','15/20'),('43','33.139673','15/20'),('44','35.030135','15/20')],[1.1,3.2,2.05])
para('具体故障节点名单在 inputs/failure_0.75_种子.json；其他比例使用相同排列的更短前缀。单个故障演示另见第三节：旧回执被忽略，重派费用真实累计。此曲线不等价于随机恢复实验，恢复能力已由 H6/H8 和自拟测试单独验证。',small=True)

newpage('九 策略与单位成功任务成本')
picture('04_cost_per_success.png','图 4 同一故障业务下单位成功任务成本  费用单位每成功任务')
para('本组固定 20 节点、3.5 请求/秒、25% 节点在同一时刻离线；策略是唯一变化因素。全部 start 都计费，包括中断、重派及最终未按时完成的尝试。三种子的逐次单位成本取均值；无成功时标为无可用数据。')
costrows=[]
for mode in ['static','random','round_robin','least_load','custom']:
    r=row('cost',0,mode)
    costrows.append((mode,num(r['cost']),f"{r['dispatch_cost']*3:.0f}",f"{r['successes']*3:.0f}",pct(r['rate'])))
table(['策略','单位成本均值','三次总派发费','三次成功数','成功率均值'],costrows,[1.25,1.25,1.45,1.25,1.15])
para('custom 的单位成本约 4.98，least_load 约 5.05；总费用分别为 5380 和 5451，成功数均为 1080。这里成功数相同，差异确实来自派发和节点费用，而非只完成少量便宜任务。合并费用/合并成功数与逐种子均值可能口径不同，summary.csv 另保存 pooled_unit_cost。')
para('本组成本差异较小且误差棒重叠，不宣称 custom 的成本改善具有统计显著性，也不声称它在每种负载都最省钱。独立八类验证中 custom 的优势来自完成率、归一化时延、成本和公平的综合，图 4 只呈现其中一个受控业务。')
para('数据：results/raw.csv 中 experiment=cost。费用为仿真器定义的抽象单位，不能解释为实际人民币或模型服务账单。',small=True)

newpage('十 正确性资源约束与 AI 协作')
table(['验证项目','实际证据与结果'],[
 ('教师公开测试','原版 run_public_tests.py，最终 30/30；初始 0/30 日志均保留'),
 ('自拟测试','10 项交换协议 + 4 项操作台，最终 14/14'),
 ('先失败后通过','截止同刻与容量更新等 10 项先在原版真实失败，后在实现版本通过'),
 ('受限 worker','原版 Channel/worker；单 CPU、192 MiB 地址空间上限，24 场景通过'),
 ('实际资源','VmHWM '+RUNTIME['peak_resident_memory']+'；最慢通道 '+f"{RUNTIME['maximum_channel_response_seconds']:.3f}"+' 秒；Channel 强制 64 KiB 响应限制'),
 ('操作台','同一 Switch 的快照和真实事件日志，HTTP 场景与 JS 语法检查通过')],[1.5,4.85])
para('测试日志包括 student_tests_before.txt 和 student_tests_after.txt。重点测试一：deadline=2 的任务在 t=2 收到 done，应先 expire，再把槽位交给 next。重点测试二：A 从容量 2 更新为 1 时保留原两项占用，一项完成不能立即超发，第二项释放后才启动等待任务。原始未实现文件返回 None，使两项均真实失败，而不是事后伪造截图。')
heading('真实开发顺序与 AI 分工',2)
table(['提交','本次实际操作'],[
 ('5180019','先提交 SPEC/PLAN，记录原版公开结果与基准 trace'),
 ('c2cba70','先写十项自拟测试并记录失败'),
 ('65581fd','实现交换机和操作台，公开 30/30，自拟 14/14'),
 ('c7429c4','根据开发种子选择参数，冻结最终核心')],[1.25,5.1])
para('本次代码、测试、实验脚本及报告初稿由 Codex 辅助生成并实际运行。独立验证体现为原版教师仿真器与额外种子检查，不表示学生已经亲自复现。学生本人仍需理解每个模块、在自己的 Windows 环境复验、核对报告和签署承诺书。AI_LOG.md 记录问题、建议、理由、证据与提交。')
para('环境限制：最初 Windows 工具的 uiAccess 注册故障未被本次云环境实验修复；桌面原文件未被修改。云浏览器与执行机不共享 localhost，因此完整浏览器视觉验收未完成，需本机打开操作台核对。Linux 资源验证不是教师 Docker 私有评测。',small=True)

newpage('十一 复现提交与展示准备')
heading('本机复现与提交',2)
code('python run_public_tests.py\npython -m unittest discover -s student_tests -v\npython demo.py --group 8 --size 600 --seed 42\npython results/capture_acceptance.py\npython results/compare_strategies.py --split validation\npython results/run_experiments.py\npython frontend/server.py')
para('核心与操作台只依赖标准库；重画图需要 matplotlib。Windows 可把 python 替换为 py -3.12。操作台地址为 http://127.0.0.1:8000。资源上限验证脚本 verify_runtime.py 仅适用于 Linux，Windows 不要求执行。')
para('将完整提交推送到自己的 Fork 的 my-switch 分支，向 jwentong/final_project 的 main 创建一个保持开放的 PR。标题应为“现代交换期末-王真珍-2024221047”。PR 建成后把实际链接补入正文首页，并把更新后的 Word 推送到同一分支。截止时间与课堂安排以课程通知为准。')
heading('展示设计',2)
para('建议三分钟依次说明能力寻址、演示故障改路并指出旧回执被忽略、演示两分支并行和汇合，最后用图 1 解释高完成率为什么可能伴随更长的成功任务平均时延。现场可更改容量或令节点离线，说明路径与费用变化。两分钟问答准备严格截止、资源归属、复杂度、算法反例和 AI 使用范围。')
heading('已知局限与改进方向',2)
para('当前算法是在线启发式：未知未来故障，不能保证全局最优；同节点多次尝试缺少 attempt_id；三种子样本规模有限，未作显著性检验；平均成功时延没有再对共同成功集合配对。后续可在协议允许时增加尝试编号，并用更多独立种子研究公平、成本与尾部时延的取舍。')
heading('参考材料与数据来源',2)
for number,label,url in [
 ('1','教师仓库与 PRD','https://github.com/jwentong/final_project'),
 ('2','AgentSwitch 事件与动作协议','https://github.com/jwentong/final_project/blob/main/PROTOCOL.md'),
 ('3','评测规则与性能公式','https://github.com/jwentong/final_project/blob/main/SCORING.md')]:
    p=para('['+number+'] ',small=True);link(p,label,url)
para('教师基线 7bb6e888d0072e0faebaa9e9fa257f0972ebf1b8。图表与测量数据由本次实验生成，输入及每次成功时延均随 results/ 交付。学校封面和承诺书来自仓库原始模板，未附手写签名。',small=True)
para('打印前补齐 PR 并核对课序号；A4 双面打印，签名页按课程通知另交。',small=True)

DOC.core_properties.title='AgentSwitch 智能交换网络设计与仿真'
DOC.core_properties.subject='现代交换原理期末项目实验报告'
DOC.core_properties.author='王真珍（Codex 辅助）'
DOC.core_properties.keywords='AgentSwitch, 2024221047, 现代交换原理'
DOC.save(ROOT/'report/REPORT.docx')
print('Saved report/REPORT.docx')
