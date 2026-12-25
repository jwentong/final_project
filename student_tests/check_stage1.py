from student import Switch


def main():
    switch = Switch()

    # 发送事件
    def send(event_type, time, **kwargs):
        event = {
            "type": event_type,
            "time": time,
            "mode": "static",
            **kwargs
        }

        return switch.step(event)

    print("========== 第一阶段验收 ==========")

    # 1. 注册节点 B 和 A
    for agent_id in ["B", "A"]:
        agent = {
            "id": agent_id,
            "skills": ["math"],
            "capacity": 1,
            "delay": 2,
            "cost": 3
        }

        result = send("register", 0, agent=agent)

        print(f"注册节点 {agent_id}：{result}")

        assert result == []

    # 2. 查询 math 服务
    found = send(
        "discover",
        0,
        skill="math",
        target=None
    )

    print(f"查询 math 服务：{found}")

    assert found == [["found", ["A", "B"]]]

    # 3. 指定节点 B 执行任务 T1
    task = {
        "id": "T1",
        "skill": "math",
        "deadline": 10,
        "deps": [],
        "target": "B"
    }

    start = send("request", 1, task=task)

    print(f"任务派发：{start}")

    assert start == [["start", "T1", "B"]]

    # 4. 保存任务完成前的快照
    before = switch.snapshot()

    print("\n========== 第一次快照 ==========")
    print(f"在线节点：{before['online']}")
    print(f"等待队列：{before['waiting']}")
    print(f"活动任务：{before['active']}")

    assert before == {
        "online": ["A", "B"],
        "waiting": [],
        "active": {"T1": "B"}
    }

    # 5. 接收有效完成回执
    result = send(
        "done",
        3,
        id="T1",
        agent="B"
    )

    print("\n========== 回执验证 ==========")
    print(f"首次回执：{result}")

    assert result == [["result", "T1"]]

    # 6. 重复发送完成回执
    repeat = send(
        "done",
        4,
        id="T1",
        agent="B"
    )

    print(f"重复回执：{repeat}")

    assert repeat == []

    # 7. 保存任务完成后的快照
    after = switch.snapshot()

    print("\n========== 第二次快照 ==========")
    print(f"在线节点：{after['online']}")
    print(f"等待队列：{after['waiting']}")
    print(f"活动任务：{after['active']}")

    assert after == {
        "online": ["A", "B"],
        "waiting": [],
        "active": {}
    }

    # 检查历史快照是否保持不变
    assert before["active"] == {"T1": "B"}

    print("\n========== 验收结果 ==========")
    print("节点注册：PASS")
    print("服务发现：PASS")
    print("指定节点派发：PASS")
    print("结果唯一交付：PASS")
    print("资源释放：PASS")
    print("状态快照：PASS")
    print("第一阶段验收全部通过！")


if __name__ == "__main__":
    main()