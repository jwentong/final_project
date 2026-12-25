"""两个独立会话，正常和故障路径的共同输入均为 1 秒到达、10 秒截止。"""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from student import Switch


def replay(fail):
    sw = Switch()
    events = [dict(type="register", time=0, agent=dict(id=n,skills=["math"],
              capacity=1,delay=4,cost=c)) for n,c in [("A",2),("B",4)]]
    events += [dict(type="discover", time=0, skill="math",target=None),
               dict(type="request",time=1,task=dict(id="T1",skill="math",target=None,
                                                     deadline=10,deps=[]))]
    if fail:
        events.append(dict(type="offline",time=3,id="A"))
    events.append(dict(type="done",time=5,id="T1",agent="A"))
    if fail:
        events.append(dict(type="done",time=7,id="T1",agent="B"))
    history = []
    for e in events:
        actions=sw.step(dict(e,mode="custom"))
        history.append(dict(event=e,actions=actions,snapshot=sw.snapshot()))
    assert history[3]["actions"] == [["start","T1","A"]]
    if fail:
        assert history[4]["actions"] == [["start","T1","B"]]
        assert history[5]["actions"] == [] and history[5]["snapshot"]["active"]=={"T1":"B"}
    assert history[-1]["actions"]==[["result","T1"]] and not sw.live
    return history


if __name__=="__main__":
    paths={"normal":replay(False),"recovery":replay(True)}
    Path(__file__).with_name("paths.json").write_text(json.dumps(paths,indent=2), encoding="utf8")
