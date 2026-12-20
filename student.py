"""只依赖 Python 3.12 标准库。每个场景创建一个独立的 Switch。"""


class Switch:
    def step(self, event):
        """处理当前事件，返回动作列表。字段与动作见 PROTOCOL.md。"""
        # 在这里维护注册表、队列和会话，处理完成、故障、取消与时限。
        return None

    def snapshot(self):
        """返回当前交换机状态，供操作台观察。"""
        return None

# Classroom workflow smoke test
