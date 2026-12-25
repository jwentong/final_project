"""回归证据：验证自拟测试能捕获已知缺陷，并在正式代码上通过。

运行（在项目根目录）：
    python student_tests/regress.py

对每个"变体"，把 student.py 复制到临时目录并注入一处缺陷（或直接使用课程仓库的初始
骨架版本），然后在该目录中运行指定的测试。期望：变体失败（退出码非 0），正式代码通过。
变体对应的缺陷都是开发过程中真实出现过的问题，这里用可复现的方式重新注入。
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, "student_tests", "run_tests.py")
SKELETON_COMMIT = "7bb6e88"          # 课程仓库初始提交，student.py 尚未实现

VARIANTS = [
    ("初始骨架版本（课程仓库 " + SKELETON_COMMIT + "）",
     "git",
     ["ProtocolTests.test_stale_receipt_after_reroute_is_ignored_and_delivery_is_single"]),
    ("缺陷 A：done 事件不核对当前执行者（旧回执被当作有效回执）",
     ("        if task is None or task.state != RUNNING or task.node != agent:",
      "        if task is None or task.state != RUNNING:"),
     ["ProtocolTests.test_stale_receipt_after_reroute_is_ignored_and_delivery_is_single"]),
    ("缺陷 B：利用率只统计已累积占用，看不到同一时刻刚派发的任务",
     ("            xs[i] = (n.busy_time + pending) / denom if denom > 0 else 0.0",
      "            xs[i] = n.busy_time / denom if denom > 0 else 0.0"),
     ["StrategyTests.test_custom_splits_simultaneous_tasks_over_identical_nodes"]),
]


def run_tests(folder, names):
    cmd = [sys.executable, "-m", "unittest"] + ["run_tests." + n for n in names]
    return subprocess.run(cmd, cwd=folder, capture_output=True, text=True, encoding="utf-8")


def prepare(folder, source):
    for name in ("baselines.py", "public_cases.py", "simulator.py"):
        shutil.copy(os.path.join(ROOT, name), folder)
    shutil.copy(TESTS, folder)
    with open(os.path.join(folder, "student.py"), "w", encoding="utf-8") as f:
        f.write(source)


def main():
    with open(os.path.join(ROOT, "student.py"), encoding="utf-8") as f:
        official = f.read()
    ok = True
    for label, mutation, tests in VARIANTS:
        with tempfile.TemporaryDirectory() as tmp:
            if mutation == "git":
                source = subprocess.run(["git", "show", f"{SKELETON_COMMIT}:student.py"],
                                        cwd=ROOT, capture_output=True, text=True,
                                        encoding="utf-8", check=True).stdout
            else:
                old, new = mutation
                assert old in official, "变体定位失败：" + old
                source = official.replace(old, new)
            prepare(tmp, source)
            r = run_tests(tmp, tests)
            failed = r.returncode != 0
            ok &= failed
            print(f"[{'预期失败' if failed else '未失败!'}] {label}")
            print("    " + r.stderr.strip().splitlines()[-1])
    with tempfile.TemporaryDirectory() as tmp:
        prepare(tmp, official)
        r = run_tests(tmp, [n for _, _, ts in VARIANTS for n in ts])
        passed = r.returncode == 0
        ok &= passed
        print(f"[{'正式代码通过' if passed else '正式代码失败!'}] 以上测试在当前 student.py 上")
        print("    " + r.stderr.strip().splitlines()[-1])
    print("回归证据完整" if ok else "回归证据不完整")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
