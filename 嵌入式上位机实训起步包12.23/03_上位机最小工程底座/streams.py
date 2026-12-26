"""ICU-404 本机双路通信。调频走 Streams.send，机械臂面板通过 RobotControl 调用 Streams.submit。"""

import codecs
import json
import math
import socket
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from uuid import uuid4

from PyQt6.QtCore import QObject, QThread, Qt, pyqtSignal, pyqtSlot

from tcp_worker import verify_checksum


# 每路都绑定自己的协议和端口。超时按最后一帧有效数据计算，单位为秒。
_PORT = {"medical": 9001, "robot": 9002}
_TIMEOUT = {"medical": 2.5, "robot": 1.0}
_AXES = {"j1": 180, "j2": 90, "j3": 135}
_MAX_LINE = 65536


def _number(x):
    return type(x) in (float, int) and math.isfinite(x)


def _pose(data):
    return (type(data.get("gripper")) is int and data["gripper"] in (0, 1)
            and all(_number(data.get(k)) and abs(data[k]) <= lim for k, lim in _AXES.items()))


def _valid_command(topic, cmd):
    if type(cmd) is not dict:
        return False
    if topic == "medical":
        return (cmd.keys() == {"cmd", "hz"} and cmd["cmd"] == "set_rate"
                and type(cmd["hz"]) is int and 1 <= cmd["hz"] <= 50)
    if cmd.get("cmd") in ("estop", "reset"):
        return len(cmd) == 1
    return (cmd.keys() == {"cmd", "gripper", *_AXES}
            and cmd["cmd"] == "move_joints" and _pose(cmd))


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("重复字段")
    return result


def _parse(line, topic):
    # 换行划定了报文边界。这里才把完整字节串转成字典，同时拒绝同名字段。
    data = json.loads(line.decode("utf-8"), object_pairs_hook=_unique)
    if isinstance(data, dict) and "checksum" not in data:
        raise ValueError("缺少校验")
    if (not isinstance(data, dict) or type(data.get("checksum")) is not int
            or not verify_checksum(data)):
        raise ValueError("校验失败")
    # 即使校验和正确，仍要核对来源及字段。例如 B 的触觉力必须恰好有三项。
    if data.get("type") != topic:
        raise ValueError("数据来源不符")
    valid = (type(data.get("seq")) is int and 0 < data["seq"] < 2**63
             and _number(data.get("ts")))
    if topic == "medical":
        valid = (valid and type(data.get("hr")) is int and type(data.get("spo2")) is int
                 and 0 <= data["spo2"] <= 100 and _number(data.get("temp"))
                 and _number(data.get("ecg")))
    else:
        forces = data.get("force_sensors")
        valid = (valid and _pose(data) and type(data.get("estop")) is bool
                 and _number(data.get("imu_pitch")) and _number(data.get("imu_roll"))
                 and isinstance(forces, list) and len(forces) == 3
                 and all(_number(f) and f >= 0 for f in forces))
    if not valid:
        missing = ({"hr","spo2","temp","ecg"} if topic == "medical" else
                   {*_AXES,"gripper","estop","imu_pitch","imu_roll","force_sensors"}) - data.keys()
        if missing:
            raise ValueError(f"缺少字段 {sorted(missing)}")
        raise ValueError("字段异常（检查类型、范围和数组长度）")
    return data


# 每次连接都有独立的取消标志和命令队列。重连后旧指令不会跟到新连接。
@dataclass(eq=False)
class _Session:
    topic: str
    session_id: str = field(default_factory=lambda: uuid4().hex)
    cancel: threading.Event = field(default_factory=threading.Event)
    lock: threading.Lock = field(default_factory=threading.Lock)
    _cmd_queue: deque = field(default_factory=lambda: deque(maxlen=1))
    last: float = 0.0
    finished: bool = False
    # 急停请求起立即上锁；收到锁定反馈才能请求复位。
    gate: str = "open"

    def fresh(self):
        return (not self.finished and not self.cancel.is_set() and self.last > 0
                and time.monotonic() - self.last <= _TIMEOUT[self.topic])

    def allowed(self, command):
        if command == "reset":
            return self.gate == "locked"
        return command != "move_joints" or self.gate == "open"

    def feedback(self, data, stamp, clear):
        with self.lock:
            self.last = stamp
            if self.topic != "robot":
                return
            if data["estop"]:
                if self.gate not in ("homing", "pending"):
                    self.gate = "locked"
                if self._cmd_queue and self._cmd_queue[0][1]["cmd"] == "move_joints":
                    clear(self)
            elif (self.gate == "homing" and not data["gripper"]
                  and all(abs(data[k]) <= 0.1 for k in _AXES)):
                self.gate = "open"


class _Worker(QObject):
    frame = pyqtSignal(object, object, float)
    ended = pyqtSignal(object, str)
    warning = pyqtSignal(object, str)

    result = pyqtSignal(str, str, str, object, str)

    def _clear(self, session, outcome="cleared"):
        while session._cmd_queue:
            cid, cmd = session._cmd_queue.popleft()
            self.result.emit(session.session_id, cid, outcome, time.monotonic_ns(), cmd["cmd"])

    @pyqtSlot(object)
    def stop(self, session):
        session.cancel.set()
        with session.lock:
            self._clear(session)

    @pyqtSlot(object, object, object)
    def enqueue(self, session, cmd, result):
        with session.lock:
            if not session.fresh() or not session.allowed(cmd["cmd"]):
                return
            # 只有一个待发位置。急停可以取代尚未发送的运动，后来的普通指令不能覆盖急停。
            emergency = cmd["cmd"] == "estop"
            if emergency:
                session.gate = "pending"
            elif session._cmd_queue and session._cmd_queue[0][1]["cmd"] == "estop":
                return
            self._clear(session, "cleared" if emergency else "replaced")
            cid = uuid4().hex
            session._cmd_queue.append((cid, cmd.copy()))
            result.append(cid)

    def _write(self, sock, session):
        with session.lock:
            if not session._cmd_queue:
                return
            cid, cmd = session._cmd_queue[0]
            kind = cmd["cmd"]
            if not session.fresh() or not session.allowed(kind):
                self._clear(session)
                return
            session._cmd_queue.popleft()
            if kind == "reset":
                session.gate = "homing"
        try:
            payload = (json.dumps(cmd, ensure_ascii=False) + "\n").encode("utf-8")
            if session.cancel.is_set():
                self.result.emit(session.session_id, cid, "cleared", time.monotonic_ns(), kind)
                return
            # 网络线程完成写入后才记下发送时刻。此时只知道字节已写出，到位要看后续反馈。
            sock.sendall(payload)
            sent = time.monotonic_ns()
        except OSError as exc:
            self.result.emit(session.session_id, cid, "failed", time.monotonic_ns(), str(exc))
            raise
        if kind == "estop":
            with session.lock:
                session.gate = "waiting"
        self.result.emit(session.session_id, cid, "sent", sent, kind)

    @pyqtSlot(object)
    def run(self, session):
        reason = ""
        try:
            if session.cancel.is_set():
                return
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(2.0)
                sock.connect(("127.0.0.1", _PORT[session.topic]))
                sock.settimeout(0.1)
                self._receive(sock, session)
        except (OSError, ValueError) as exc:
            reason = f"通信中断：{exc}"
        finally:
            with session.lock:
                session.finished = True
                self._clear(session)
            self.ended.emit(session, reason)

    def _receive(self, sock, session):
        topic = session.topic
        buffer = bytearray()
        decoder = codecs.getincrementaldecoder("utf-8")()
        seq = 0
        warned = {}
        mismatches = 0
        last = time.monotonic()
        while not session.cancel.is_set():
            if time.monotonic() - last > _TIMEOUT[topic]:
                raise ValueError("数据过期，请重新连接")
            self._write(sock, session)
            try:
                # TCP 每次返回一段字节，2048 是本次最多读取的字节数，和单帧长度无关。
                chunk = sock.recv(2048)
            except socket.timeout:
                continue
            stamp = time.monotonic()
            if not chunk:
                raise ValueError("仿真器已断开")
            if stamp - last > _TIMEOUT[topic]:
                raise ValueError("数据过期，请重新连接")
            # 完整行由 _parse 严格解码。尾段也必须即时检测非法字节，
            # 只允许块尾暂缺一个多字节字符的后续字节。
            tail = chunk.rsplit(b"\n", 1)[-1]
            if tail != chunk:
                decoder.reset()
            # 把上次剩下的半帧接到新数据前面。一次读到多行时，循环逐行取完。
            # 例如收到两行半，先交付两行，最后半行保留在 buffer 中等下次补齐。
            buffer.extend(chunk)
            while b"\n" in buffer and not session.cancel.is_set():
                cut = buffer.index(b"\n")
                if cut > _MAX_LINE:
                    raise ValueError("报文过长")
                line = buffer[:cut].strip()
                del buffer[:cut + 1]
                if not line:
                    continue
                try:
                    # 先检查完整性与字段，再比较当前连接的序号。重复、倒序帧都不能推进报警计时。
                    data = _parse(line, topic)
                    if data["seq"] <= seq:
                        raise ValueError("重复或倒序")
                except (ValueError, OverflowError, RecursionError) as exc:
                    if isinstance(exc, UnicodeDecodeError):
                        raise ValueError("UTF-8 非法字节") from exc
                    if str(exc) == "数据来源不符":
                        mismatches += 1
                        if mismatches >= 3:
                            raise ValueError("持续串台，请检查服务")
                    key = str(exc) if type(exc) is ValueError else type(exc).__name__
                    if stamp - warned.get(key, -1) >= 1:
                        self.warning.emit(session, f"已丢弃无效帧：{exc}")
                        warned[key] = stamp
                    continue
                mismatches = 0
                if seq and data["seq"] > seq + 1:
                    self.warning.emit(session, f"帧号跳变：{seq} → {data['seq']}")
                # 只有通过检查的帧才能刷新超时基准。允许序号向前跳，由曲线和判定器处理缺口。
                last, seq = stamp, data["seq"]
                session.feedback(data, stamp, self._clear)
                self.frame.emit(session, data, stamp)
            try:
                decoder.decode(tail)
            except UnicodeDecodeError as exc:
                raise ValueError("UTF-8 非法字节") from exc
            if len(buffer) > _MAX_LINE:
                raise ValueError("报文过长")


class _Channel(QObject):
    begin = pyqtSignal(object)
    cancel = pyqtSignal(object)
    submit = pyqtSignal(object, object, object)

    def __init__(self, parent):
        super().__init__(parent)
        self.current = None
        self.received_at = 0.0
        self.streaming = False
        self.net_thread = QThread(self)
        self.worker = _Worker()
        self.worker.moveToThread(self.net_thread)
        self.net_thread.finished.connect(self.worker.deleteLater)
        # 接收循环会占用工作线程。启动和回传数据走排队信号，界面更新留在主线程。
        # 断开与入队用直连，只修改受锁保护的状态，不在界面线程里收发网络数据。
        self.begin.connect(self.worker.run, Qt.ConnectionType.QueuedConnection)
        self.cancel.connect(self.worker.stop, Qt.ConnectionType.DirectConnection)
        self.submit.connect(self.worker.enqueue, Qt.ConnectionType.DirectConnection)
        self.worker.frame.connect(parent._frame, Qt.ConnectionType.QueuedConnection)
        self.worker.ended.connect(parent._ended, Qt.ConnectionType.QueuedConnection)
        self.worker.warning.connect(parent._warning, Qt.ConnectionType.QueuedConnection)
        self.worker.result.connect(parent.command_result, Qt.ConnectionType.QueuedConnection)
        self.net_thread.start()


class Streams(QObject):
    command_result = pyqtSignal(str, str, str, object, str)
    packet = pyqtSignal(str, object)
    status = pyqtSignal(str, str, str)
    fault = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._closed = False
        # A、B 各有自己的工作线程、连接和接收缓冲，一路等待数据时另一路仍可收发。
        self._channels = {topic: _Channel(self) for topic in _PORT}

    def session_id(self, topic):
        current = self._channels[topic].current
        return current.session_id if current else None

    def start(self, topic, host="127.0.0.1", port=None):
        if host != "127.0.0.1" or (port is not None and port != _PORT.get(topic)):
            return
        ch = self._channels.get(topic)
        if self._closed or not ch or ch.current:
            return
        ch.received_at = 0.0
        ch.current = _Session(topic)
        ch.streaming = False
        ch.begin.emit(ch.current)
        self.status.emit(topic, "connecting", f"正在连接 127.0.0.1:{_PORT[topic]}")

    def stop(self, topic):
        ch = self._channels.get(topic)
        if self._closed or not ch or not ch.current or ch.current.cancel.is_set():
            return
        ch.streaming = False
        ch.cancel.emit(ch.current)
        self.status.emit(topic, "stopping", "正在断开")

    def send(self, topic, cmd):
        """True 只表示进入本会话待发队列；协议没有 ACK。"""
        return bool(self.submit(topic, cmd))

    def submit(self, topic, cmd):
        ch = self._channels.get(topic)
        if self._closed or not ch or not ch.streaming:
            return False
        try:
            if not _valid_command(topic, cmd):
                return False
        except OverflowError:
            return False
        accepted = []
        ch.submit.emit(ch.current, cmd, accepted)
        return accepted[0] if accepted else False

    def last_received(self, topic) -> float:
        """主线程已交付的最近帧的单调接收时间（秒）；新连接首帧前为零。"""
        ch = self._channels.get(topic)
        return ch.received_at if ch else 0.0

    def _active(self, session):
        return (not self._closed and self._channels[session.topic].current is session
                and not session.cancel.is_set())

    @pyqtSlot(object, object, float)
    def _frame(self, session, data, stamp):
        topic = session.topic
        # 信号排队期间可能已经断开重连。交付前再次检查会话身份和数据年龄。
        if not self._active(session) or time.monotonic() - stamp > _TIMEOUT[topic]:
            return
        ch = self._channels[topic]
        if not ch.streaming:
            ch.streaming = True
            self.status.emit(topic, "streaming", "已连接，正在接收")
        if self._active(session):
            # 先保存工作线程的接收时间，再发出信号。窗口处理这帧时就能取到对应时间。
            ch.received_at = stamp
            self.packet.emit(topic, data)

    @pyqtSlot(object, str)
    def _warning(self, session, message):
        if self._active(session):
            self.fault.emit(session.topic, message)

    @pyqtSlot(object, str)
    def _ended(self, session, reason):
        topic = session.topic
        ch = self._channels[topic]
        if self._closed or ch.current is not session:
            return
        ch.current = None
        ch.streaming = False
        if reason and not session.cancel.is_set():
            self.status.emit(topic, "error", reason)
            if not ch.current and not self._closed:
                self.fault.emit(topic, reason)
        else:
            self.status.emit(topic, "disconnected", "已断开")

    def shutdown(self):
        """可重复调用。返回 False 时窗口须保持存活并稍后重试。"""
        if not self._closed:
            self._closed = True
            for ch in self._channels.values():
                if ch.current:
                    ch.cancel.emit(ch.current)
                ch.net_thread.quit()
        results = [ch.net_thread.wait(2500) for ch in self._channels.values()]
        return all(results)
