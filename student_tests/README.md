# 自拟测试与回放
从根目录运行：
```
python -m unittest discover -s student_tests -v
python student_tests/replay.py
python run_public_tests.py
```
before.txt 为 e8a0481 空接口阶段的输出，after.txt 和 public.txt 为 1d49b12 实现后的输出，trace.txt 为 4b36d8f 的定向请求、故障改派与反例回放。详情见 docs/ACCEPTANCE.md。