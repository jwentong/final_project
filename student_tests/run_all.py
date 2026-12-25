"""运行全部自拟测试：python student_tests/run_all.py（在项目根目录执行）"""
import importlib
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

MODULES = [
    ("test_priority_expire", "test_expire_priority"),
    ("test_join_deps", "test_join_deps"),
    ("test_agent_capacity_queue", "test_capacity_queue"),
    ("test_cancel_waiting", "test_cancel_waiting"),
    ("test_reregister_wakes_queue", "test_reregister_wakes_queue"),
]


def main():
    passed = 0
    for mod_name, fn_name in MODULES:
        print(f"[{mod_name}]")
        try:
            mod = importlib.import_module(mod_name)
            getattr(mod, fn_name)()
            passed += 1
        except AssertionError as exc:
            print(f"{mod_name}: FAIL - {exc}")
        except Exception:  # noqa: BLE001 - 单个用例失败不应中断其余用例
            print(f"{mod_name}: ERROR")
            traceback.print_exc(limit=2)
    total = len(MODULES)
    print(f"\n自拟测试 {passed}/{total} 通过")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
