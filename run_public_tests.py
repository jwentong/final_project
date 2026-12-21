import sys
from channel import Channel
from public_cases import cases


def grade(channel):
    passed = 0
    for i,(name, events, expected, mode) in enumerate(cases(), 1):
        channel({"type":"reset"})
        ok = True
        for step,(e,wanted) in enumerate(zip(events,expected,strict=True),1):
            actual = channel(dict(e,mode=mode))
            if actual != wanted:
                ok = False
                break
        passed += ok
        print(f"{i:02} {name}  {'PASS' if ok else 'FAIL'}")
        if not ok:
            print(f"  第 {step} 步 {e['type']}，预期 {wanted}")
            if len(sys.argv) == 1:
                print("  实际",str(actual)[:300])
    print(f"通过 {passed}/30，基础功能 {passed*50/30:.2f}/50")
    return passed


if __name__ == "__main__":
    ch = Channel(*sys.argv[1:])
    try:
        grade(ch)
    finally:
        ch.close()
