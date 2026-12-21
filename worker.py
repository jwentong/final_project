import json
import sys
from student import Switch

for line in sys.stdin:
    event = json.loads(line)
    if event["type"] == "reset":
        switch = Switch()
        result = []
    elif event["type"] == "snapshot":
        result = switch.snapshot()
    else:
        result = switch.step(event)
    print(json.dumps(result, allow_nan=False), flush=True)
