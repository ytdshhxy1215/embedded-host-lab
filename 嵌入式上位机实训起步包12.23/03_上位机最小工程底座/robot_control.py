"""B 面板手动指令与同会话反馈匹配。"""
from collections import deque
from PyQt6.QtCore import QObject, pyqtSignal

_AXES = ("j1", "j2", "j3")


class RobotControl(QObject):
    notice = pyqtSignal(str)

    def __init__(self, streams):
        super().__init__(streams)
        self.streams = streams
        self.history = deque(maxlen=32)
        self._clear()
        streams.status.connect(self._status)
        streams.command_result.connect(self._result)
        streams.packet.connect(self._packet)

    def _clear(self):
        self.history.clear()
        self.locked = self.stopped = False
        self.cid = self.cmd = self.sent = None

    @property
    def pending(self):
        return self.cid is not None

    @property
    def homing(self):
        return self.pending and self.cmd["cmd"] == "reset"

    def _status(self, topic, state, reason):
        if topic == "robot" and state != "streaming":
            self._clear()

    def send(self, cmd):
        kind = cmd.get("cmd")
        if kind != "estop" and (self.pending or
                (self.locked if kind == "move_joints" else not self.stopped)):
            return False
        cid = self.streams.submit("robot", cmd)
        if not cid:
            return False
        self.sid = self.streams.session_id("robot")
        self.cid, self.cmd, self.sent = cid, cmd.copy(), None
        self.released = False
        self.warned = set()
        if kind == "estop":
            self.locked = True
        self.notice.emit(f"{kind} 已排队 {cid}")
        return True

    def _result(self, sid, cid, outcome, ns, detail):
        if cid != self.cid or sid != self.sid:
            return
        if outcome == "sent":
            self.sent = ns / 1e9
            self.notice.emit(f"{detail} 已写入，等待反馈 {cid}")
        else:
            self.cid = None
            self.notice.emit(f"指令未写入 {outcome} {detail}")

    def poll(self, now):
        if not self.pending or self.sent is None:
            return
        kind = self.cmd["cmd"]
        if kind == "estop":
            label, limit = "急停", 1
        elif kind == "reset" and not self.released:
            label, limit = "解除急停", 1
        else:
            label, limit = ("归零" if self.homing else "目标到位"), 4
        if now >= self.sent + limit and label not in self.warned:
            self.warned.add(label)
            self.notice.emit(f"{label}未确认（{limit} 秒），继续等待反馈")

    def _packet(self, topic, data):
        if topic != "robot":
            return
        stamp = self.streams.last_received(topic)
        pose = tuple(data[k] for k in _AXES)
        self.history.append((stamp, pose))
        self.stopped = data["estop"]
        if self.stopped:
            self.locked = True
        if (not self.pending or self.sent is None or stamp <= self.sent
                or self.streams.session_id(topic) != self.sid):
            return
        kind = self.cmd["cmd"]
        if kind == "estop":
            if not self.stopped:
                return
            message = "设备已急停"
        elif self.stopped:
            if self.homing:
                return
            message = "设备急停，目标已中止"
        else:
            self.released = True
            if (data["gripper"] != self.cmd.get("gripper", 0) or
                    any(abs(data[k] - self.cmd.get(k, 0)) > .1 for k in _AXES)):
                return
            message = "已解除急停并归零" if self.homing else "目标已到位"
            self.locked = False
        self.cid = None
        self.notice.emit(message)

    def angles(self, now):
        if not self.history:
            return None
        target = now - .1
        t, pose = self.history[0]
        if target <= t:
            return pose
        for end, nxt in list(self.history)[1:]:
            if end > target:
                ratio = (target - t) / (end - t)
                return tuple(a + (b - a) * ratio for a, b in zip(pose, nxt))
            t, pose = end, nxt
        return pose
