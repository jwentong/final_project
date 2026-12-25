# 王真珍的提交与打印步骤

## 先在本机确认

本次交付是在 Linux 云环境完成的新副本，没有覆盖桌面老师的目录，也没有修复 Windows 应用本身。先保留桌面原文件，再将交付 ZIP 解压到一个新文件夹。命令都在含 student.py 的项目根目录执行。

```
python --version
python run_public_tests.py
python -m unittest discover -s student_tests -v
python demo.py --group 8 --size 600 --seed 42
python frontend/server.py
```

Python 应为 3.12；Windows 可把 python 换成 py -3.12。浏览器打开 http://127.0.0.1:8000 ，分别操作故障改路、并行汇合、容量变化，确认页面显示和交互。Ctrl+C 停止。

## 提交 GitHub

1. 登录 GitHub，在 https://github.com/jwentong/final_project 点击 Fork，创建自己账号下的仓库。
2. 本交付 ZIP 内含真实 `.git` 开发历史，分支为 my-switch。若文件管理器隐藏 .git，不要删除它；不要把该 .git 覆盖到你另一个已有仓库。
3. 在解压后的项目根目录，先把下面 djdh-je 替换为你的 GitHub 用户名，再执行：

```
git remote set-url origin https://github.com/djdh-je/final_project.git
git remote -v
git status
git push -u origin my-switch
```

核对 origin 是你自己的 Fork 后再 push。若 GitHub 要求登录，在本机按其提示完成，不要把密码或令牌发进对话。

4. 发起 PR，目标仓库 jwentong/final_project，目标分支 main，来源是自己 Fork 的 my-switch。
5. 标题严格填写：`现代交换期末-王真珍-2024221047`。正文可复制 docs/PR_DESCRIPTION.md。保持 PR 开放。
6. PR 创建后，把实际链接补到 report/REPORT.docx 正文首页的“PR 链接”处，再把这份更新后的 Word 提交到同一分支。可用自己的 Git 用户信息进行此提交。报告已标明受测核心提交 c7429c4，只有改 student.py 才需要重新跑测试并更新核心版本与哈希。
7. 核对机器人评论中的提交与成绩；工作流绿色只表示程序跑完，不等于满分。没有评论时保留本地测试输出与 git log -1 的提交编号。最终以教师截止时锁定版本为准。

如果压缩软件未保留 .git：先克隆自己的 Fork，再复制交付中的 student.py、docs、frontend、student_tests、results 和 report 目录；开发先后证据仍在结果日志中。需要完整 Git 历史时可导入同包的 development-history.bundle（具体命令见根目录 DELIVERY_README.txt）。

## 纸质报告

使用 report/REPORT.docx 补完实际 PR 链接，核对姓名、学号、专业年级、课程号/课序号和教师。仓库模板原有课序号为 03；若本人不属于 03 班应自行更正。报告含学校封面和承诺书、原理比较、架构与协议、五策略、自定义伪代码/复杂度/反例、四图和实测分析、真实测试、AI 协作及版本信息。

打印前用 Word 导出最新 PDF；不要直接打印仍缺 PR 链接的预览 PDF。A4 双面打印，检查图例、坐标单位和页码。签名和日期由本人核实后按课程要求手写，不能把签名扫描件放入公开 PR。签名页如何单独提交以课程通知为准。具体课堂日期和截止时间需要查课程通知，不能按文件中的“下周”自行推定日期。

## 争取展示加分

建议准备 3 分钟展示和 2 分钟问答。先解释按能力选路，再演示故障改路，最后演示并行汇合与容量变化。要能解释 deadline 为什么用严格小于、为什么旧回执被忽略、重试为什么收费、为什么高完成率可能伴随更长的成功任务平均时延。讲稿见 docs/DEMO_GUIDE.md。展示是否报名、时间和加分由老师决定。

## 本人的 Windows 双击入口

Fork 已确认为 https://github.com/djdh-je/final_project 。新版包包含 SETUP_AND_RUN.cmd（安全备份旧目录、安装到桌面、测试并启动）与 PUSH_TO_FORK.cmd（复验后推送到本人 Fork 的 my-switch，并打开 PR 草稿页面）。详见 WINDOWS_GUIDE.txt。脚本不会自动点击 Create pull request。Windows 实际运行与 GitHub 登录需由本人在电脑执行。
