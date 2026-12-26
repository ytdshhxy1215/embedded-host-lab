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
        # locked 是本地操作限制，stopped 来自设备急停位。按下急停到收到反馈之间两者可能不同。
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
        # 普通命令要等前一条结束。急停允许抢占运动和复位，避免被等待中的命令挡住。
        if kind != "estop" and (self.pending or
                (self.locked if kind == "move_joints" else not self.stopped)):
            return False
        cid = self.streams.submit("robot", cmd)
        if not cid:
            return False
        # sid 区分连接，cid 区分本地命令。二者用于匹配发送结果，仿真器不会回传命令编号。
        self.sid = self.streams.session_id("robot")
        self.cid, self.cmd, self.sent = cid, cmd.copy(), None
        self.released = False
        self.warned = set()
        if kind == "estop":
            self.locked = True
        self.notice.emit(f"{kind} 已排队 {cid}")
        return True

    def _result(self, sid, cid, outcome, ns, detail):
        # 旧命令的结果可能晚于急停到达，不能让它清掉当前急停的等待状态。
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
        # 从写出时刻起算。超时只提示一次并继续等反馈，不自动重发或解锁。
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
        # 只用同一次连接且在写入后采集的反馈确认命令。旧帧即使晚到也无法证明新目标已执行。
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
            # 复位命令没有目标字段，因此默认要求夹爪为 0、三轴均在零位 ±0.1° 内。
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
        # 图形回看 100 毫秒，在相邻两帧间插值。超出历史范围时沿用端点，不预测下一帧。
        # 窗口的角度数字仍直接使用最新反馈，插值结果只参与绘图。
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
