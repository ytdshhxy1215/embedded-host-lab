"""ICU-404 教学仿真。只判定 A 帧，演出许可由外层协调器核准。"""

from collections import deque


# 外部传入秒，内部统一用整数纳秒比较。以下阈值只用于本课程的模拟数据。
NS = 1_000_000_000
RECOVERY_NS = NS
HOLD_NS = 3 * NS
WINDOW_NS = 60 * NS
COUNT_LIMIT = 3
HR_LIMIT = 115
SPO2_LIMIT = 93


class Monitor:
    """每个 A 通道一个实例。持续时间只推进到最近的有效样本。"""

    def __init__(self):
        # 队列只保存本轮各个独立异常段的起点。连续收到几十帧异常，仍可能只占一项。
        self._starts: deque[int] = deque()
        self._seq: int | None = None
        self._now = 0
        self._bad_since: int | None = None
        self._normal_since: int | None = None
        # alarm 表示本帧超限，opened 表示这段报警尚未结束，armed 表示允许自动演出。
        # 例如恢复正常半秒，读数已正常，但这段报警还没结束。
        self.alarm = False
        self.opened = False
        self.armed = False

    @property
    def count(self) -> int:
        return len(self._starts)

    @property
    def duration(self) -> float:
        return 0.0 if self._bad_since is None else (self._now - self._bad_since) / NS

    @property
    def normal_for(self) -> float:
        return 0.0 if self._normal_since is None else (self._now - self._normal_since) / NS

    def evidence(self):
        return dict(duration_ms=self.duration*1000, episode_count=self.count,
                    bad_since_ns=self._bad_since, episode_starts_ns=list(self._starts),
                    medical_rx_ns=self._now, rule=dict(hr_gt=HR_LIMIT,spo2_lt=SPO2_LIMIT,
                    duration_ms=HOLD_NS//1000000, recovery_ms=RECOVERY_NS//1000000,
                    count=COUNT_LIMIT, window_ms=WINDOW_NS//1000000,
                    stale_a_ms=2500, stale_b_ms=1000))

    def arm(self) -> bool:
        """外层另查新鲜度、急停和演出状态。重复启用不能清空本轮。"""
        if self.armed or self._normal_since is None or self._now - self._normal_since < RECOVERY_NS:
            return False
        self._starts.clear()
        self.armed = True
        return True

    def disarm(self) -> None:
        """冻结本轮次数，独立的 A 报警仍随帧更新。"""
        self.armed = False

    def interrupt(self) -> list[str]:
        """A 断开或过期。不得将失去数据误记为恢复。"""
        events = ["alarm_interrupted"] if self.opened else []
        self.disarm()
        self._seq = None
        self._bad_since = self._normal_since = None
        self.opened = self.alarm = False
        return events

    def feed(self, frame: dict, now: float) -> list[str]:
        """输入已校验的 medical 帧及接收单调秒。触发事件仅为当批候选。"""
        seq = frame["seq"]
        # 使用本机接收时刻。切换采样频率会改变三秒内的帧数，却不会改变三秒这个条件。
        t = round(now * NS)
        events = []
        if self._seq is not None:
            if seq <= self._seq or t < self._now:
                return []
            # 中间缺帧，无法证明异常一直持续。重新计时，但不凭空增加一次报警。
            if seq != self._seq + 1:
                self._bad_since = self._normal_since = None
                events.append("seq_gap")
        self._seq, self._now = seq, t
        if self.armed:
            # 只保留 (当前时刻 − 60 秒, 当前时刻] 内的起点。恰满 60 秒的旧记录移出。
            while self._starts and self._starts[0] <= t - WINDOW_NS:
                self._starts.popleft()

        # 两个条件用“或”合并，心率和血氧同时越界也只进入一次报警分支。
        self.alarm = frame["hr"] > HR_LIMIT or frame["spo2"] < SPO2_LIMIT
        # 正常一帧就打断连续异常计时。只有正常保持满一秒，才允许下一段异常重新计次。
        if not self.alarm:
            self._bad_since = None
            if self._normal_since is None:
                self._normal_since = t
            if self.opened and t - self._normal_since >= RECOVERY_NS:
                self.opened = False
                events.append("alarm_close")
            return events

        self._normal_since = None
        if self._bad_since is None:
            self._bad_since = t
        # 同一段只在首次越界时发出 alarm_open。未启用联动时也报警，但不累计演出次数。
        if not self.opened:
            self.opened = True
            events.append("alarm_open")
            if self.armed:
                self._starts.append(t)
        if self.armed:
            # 持续三秒或窗口内累计三段，满足其一即撤销本轮许可，避免下一帧重复触发。
            # 这里只返回原因，最终能否开演由主窗口检查双路连接、待处理命令和急停状态。
            if t - self._bad_since >= HOLD_NS:
                self.disarm()
                events.append("trigger_duration")
            elif self.count >= COUNT_LIMIT:
                self.disarm()
                events.append("trigger_count")
        return events
