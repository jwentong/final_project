# 开发计划

|任务|前置条件|实现文件|验收命令|完成情况|
|---|---|---|---|---|
|注册表与能力查询|无|student.py|python run_public_tests.py（用例 1–8）|已完成|
|转发与回执关联|注册表|student.py|python run_public_tests.py（用例 9–13）|已完成|
|四种策略与自定义策略|候选过滤|student.py|python run_public_tests.py（用例 14–17）|已完成|
|容量、队列、前驱、超时、取消、故障改路|转发|student.py|python run_public_tests.py（用例 18–30）|已完成|
|操作台|交换机可用|frontend/|python demo.py --group 1|已完成|
|实验图与报告|30/30|results/、report/REPORT.docx|python demo.py --group 8 --size 600 --seed 42|已完成|
