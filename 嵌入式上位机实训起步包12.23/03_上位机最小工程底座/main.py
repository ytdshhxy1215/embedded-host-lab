"""ICU-404 · 课程双仿真器。动画只改变本地画面，B 通道只接受手动命令。"""
import json
from uuid import uuid4
import numpy as np
import pyqtgraph as pg
from history import show_history
from robot_control import RobotControl
from sound_fx import SoundFX
import sys
import time
from collections import deque
from pathlib import Path

from PyQt6 import QtCore as C, QtGui as G, QtWidgets as W
from PyQt6.QtCore import Qt

from db_manager import DatabaseManager
try:
    from fall import FallView
except ImportError:
    FallView = None
from monitor import Monitor
from streams import Streams
from ui_prototype import (
    MainWindow as Prototype, Trace, label, btn, write, GREEN, CYAN, GOLD, NUM, SUB,
)

DB_PATH = Path(__file__).resolve().parent / "embedded_data.db"
TOPICS = ("medical", "robot")


class LiveTrace(Trace):
    """100 个真实上行样本。仿真器没有脉搏波，因此第二行展示实际血氧趋势。"""
    def __init__(self, channel):
        super().__init__(channel)
        self.plot = pg.PlotWidget(background="#040a10")
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.setMenuEnabled(False)
        self.plot.hideButtons()
        self.plot.hideAxis("bottom")
        self.plot.showGrid(x=True, y=True, alpha=.22)
        self.plot.getAxis("left").setWidth(36)
        self.plot.getAxis("left").setTextPen(SUB)
        self.plot.setYRange(*((-.4,1.2),(87,100),(36,38.5))[channel],padding=0)
        # 每个通道只建一条曲线，后续刷新复用同一个对象。
        self.curve = self.plot.plot(pen=pg.mkPen((GREEN,CYAN,GOLD)[channel],width=1.7))
        self.layout_plot = W.QVBoxLayout(self)
        self.layout_plot.addWidget(self.plot)
        self.plot.hide()
        self.last_point = None
        self.series = ()
        self.online = False

    def resizeEvent(self, event):
        self.layout_plot.setContentsMargins(10, 29, max(232,min(350,int(self.width()*.26)))+18, 21)
        super().resizeEvent(event)

    def redraw(self, samples, online):
        self.series = samples
        self.online = online
        # 以最近样本的接收时间判断是否需要重绘，避免定时器重复绘制同一批数据。
        mark = samples[-1][0] if samples and online else None
        if mark == self.last_point:
            return
        self.last_point = mark
        self.plot.setVisible(bool(online))
        if samples and online:
            key = ("ecg","spo2","temp")[self.channel]
            # 最新点在横轴 0 秒，较早的点为负数。调频后仍按真实接收间隔画横轴。
            x = np.array([t-mark for t,_ in samples])
            y = np.array([f[key] for _,f in samples],dtype=float)
            ids = [f["seq"] for _,f in samples]
            # 只有序号相邻的两个点才连线。漏掉中间帧时留出断口，避免画出虚假的连续变化。
            connected = np.r_[np.diff(ids)==1,False].astype(np.int32)
            self.curve.setData(x,y,connect=connected)
            self.plot.setXRange(min(-.01,x[0]),0,padding=0)
        else:
            self.curve.setData([],[])
        self.update()

    def paintEvent(self, event):
        p = G.QPainter(self)
        w,h,i = self.width(),self.height(),self.channel
        right = w - max(232,min(350,int(w*.26)))
        x0,x1,y0,y1 = 16,right-18,33,h-22
        key = ("ecg","spo2","temp")[i]
        tag = ("ECG   II     心电","SpO₂     血氧趋势","TEMP     体温趋势")[i]
        tint = (GREEN,CYAN,GOLD)[i]
        data = self.series[-1][1] if self.online and self.series else None
        danger = data and ((i == 0 and data["hr"] > 115) or (i == 1 and data["spo2"] < 93))
        if danger:
            tint = "#ff777e"
            p.fillRect(right,0,w-right,h,G.QColor("#3b151e"))
        p.fillRect(right,0,1,h,G.QColor("#21404c"))
        write(p,x0,21,tag,15,tint,bold=True)
        write(p,right+16,21,("HR    心率","SpO₂    血氧饱和度","TEMP    体温")[i],14,tint,bold=True)
        write(p,w-48,21,("bpm","%","°C")[i],15,tint,NUM)
        if not data:
            write(p,x0,h*.62,"等待监护仪数据…",15,SUB)
            write(p,right+74,h*.7,"—",40,SUB)
            return
        span = self.series[-1][0] - self.series[0][0]
        write(p,x1-158,21,f"{len(self.series)} 点   /   {span:.1f} s",13,SUB)
        write(p,x0,h-5,f"−{span:.1f} s",12,SUB,NUM)
        write(p,x1-38,h-5,"现在",12,SUB)
        value = str(data[("hr","spo2","temp")[i]])
        font = G.QFont(NUM)
        font.setPixelSize(min(int((h-22)*.86),128,int((w-right-72)/(len(value)*.61))))
        font.setBold(True)
        p.setFont(font)
        p.setPen(G.QColor(tint))
        p.drawText(C.QRectF(right+8,23,w-right-(66 if i<2 else 16),h-25),
                   Qt.AlignmentFlag.AlignCenter,value)
        if i<2:
            write(p,w-56,h*.49,("上限","下限")[i],12,SUB)
            write(p,w-56,h*.49+22,("115","93")[i],18,tint,NUM,True)


class MainWindow(Prototype):
    # 父类负责搭建静态布局，创建三条监护通道时通过这个类属性换成实时曲线。
    trace_class = LiveTrace

    def __init__(self):
        self.frames = {}
        self.states = ["disconnected","disconnected"]
        # 保留最近 100 个 (接收时刻, A 帧) 对。满后自动挤掉最旧样本，50 Hz 下约覆盖两秒。
        self.series = deque(maxlen=100)
        self.detector = Monitor()
        self.started = self.candidate = None
        self.estop_pending = self.homing = False
        self.last_repaint = 0
        self.scene_id = None
        self.rejected_angles = set()
        self.exiting = False
        super().__init__()
        self.connected = [False,False]
        self.samples.clear()
        self.current = [0,0,0]
        for _,value in self.targets:
            value.setValue(0)
        self.mode.setText("本机双路仿真")
        self.setWindowTitle("ICU-404    /    重症监护室    ·    双路仿真")
        self.robot_note.setText("编辑目标后点应用，反馈来自 9002 端口。")
        self.alarm.hide()
        self.timeline.hide()
        self.play = btn("播放演出",lambda:self.begin_manual())
        self.play.setObjectName("primary")
        self.skip = btn("预览下落",lambda:self.begin_manual(9.0))
        self.stage_tools.insertWidget(self.stage_tools.count()-1,self.play)
        self.stage_tools.insertWidget(self.stage_tools.count()-1,self.skip)
        self.instruction.setText("点击仪表或机械臂进入详情")
        self.caption.setText("等待两路仿真器…")
        self.db = DatabaseManager(str(DB_PATH))
        self.streams = Streams(self)
        self.fx = SoundFX(self)
        if not self.fx.available:
            self.mute.setText("仅视觉提示")
            self.mute.setEnabled(False)
        # 先让控制器订阅反馈，再让窗口读取控制器的锁定和归零状态。
        self.control = RobotControl(self.streams)
        self.control.notice.connect(self.command_notice)
        self.streams.command_result.connect(self.command_result)
        self.db.error.connect(self.storage_error)
        for i,(_,angle) in enumerate(self.targets):
            angle.valueChanged.connect(lambda _,i=i:self.rejected_angles.discard(i))
            angle.editingFinished.connect(lambda i=i:self.check_angle(i))
        # 有效帧到达就更新数据和判定器。定时器另行负责过期检查、演出推进和重绘。
        self.streams.packet.connect(self.on_packet)
        self.streams.status.connect(self.on_status)
        self.streams.fault.connect(self.on_fault)
        self.timer = C.QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16 if sys.platform == "win32" else 32)
        for topic in TOPICS:
            self.streams.start(topic)
        self.refresh()

    def create_outdoor(self):
        try:
            if FallView is None:
                raise OSError("缺少 fall.py 或图形依赖")
            self.art_ready = True
            return FallView()
        except (OSError, ValueError, RuntimeError) as exc:
            self.art_ready = False
            self.art_error = str(exc)
            return W.QWidget()

    def invalid_angle(self, index, limit):
        self.rejected_angles.add(index)
        super().invalid_angle(index, limit)

    def check_angle(self,index):
        if index in self.rejected_angles:
            self.robot_note.setText(f"J{index+1} 超出允许范围，重新编辑目标后再应用。")

    def storage_error(self, message):
        self.record("存储", message)
        self.mode.setText("存储异常")
        self.mode.setToolTip(message)

    def command_result(self,sid,cid,state,ns,detail):
        if not self.exiting:
            topic = next((k for k,v in self.db.sessions.items() if v==sid),None)
            self.db.event("command_"+state,topic=topic,session_id=sid,mono_ns=ns,
                          payload={"command_id":cid,"detail":detail})

    def command_notice(self, message):
        self.robot_note.setText(message.rsplit(" ",1)[0] if len(message.split()[-1])==32 else message)
        self.robot_note.setToolTip(message)
        self.record("控制",message[:30])
        self.db.event("robot_feedback","robot",payload={"message":message})

    def navigate(self, index):
        if self.started is not None and index != 2:
            self.cancel_arm()
        super().navigate(index)

    def record(self, topic, message):
        self.samples.insert(0,(time.strftime("%H:%M:%S"),topic,message))
        del self.samples[100:]
        self.latest.setText("   ·   ".join(self.samples[0]))
        self.latest.setToolTip(message)
        if self.started is None:
            self.caption.setText(message)
            self.caption.setToolTip(message)

    def on_fault(self, topic, message):
        self.record(topic, message)

    def on_status(self, topic, state, reason):
        i = TOPICS.index(topic)
        self.states[i] = state
        if state == "connecting":
            self.db.start_session(topic,session_id=self.streams.session_id(topic))
        self.db.event("link_"+state,topic,payload={"message":reason})
        if topic == "medical" and state == "connecting":
            self.rate.setValue(10)
        # 任一路离线都取消演出。A 路还要丢弃旧曲线和计时起点，断线不能算作恢复正常。
        if state != "streaming":
            self.connected[i] = False
            self.frames.pop(topic,None)
            self.cancel_arm(reason=topic+"_"+state)
            if i == 0:
                self.series.clear()
                for kind in self.detector.interrupt():
                    self.db.event(kind,topic)
            else:
                self.homing = self.estop_pending = False
        if state in ("disconnected","error"):
            self.db.end_session(topic, reason)
        self.record(topic, ("监护仪" if not i else "机械臂") + "  ·  " + reason)
        self.refresh()

    def on_packet(self, topic, data):
        i = TOPICS.index(topic)
        first = not self.connected[i]
        self.frames[topic] = data
        self.connected[i] = True
        seq = data["seq"]
        # 使用网络线程记下的接收时刻，避免把界面排队等待的时间算进异常持续时长。
        stamp = self.streams.last_received(topic)
        if i == 0:
            # A 路让病房小屏和监护详情共用同一帧，避免调到 50 Hz 时两处显示不同读数。
            self.series.append((stamp,data))
            self.ward.vitals = (data["hr"],data["spo2"],data["temp"])
            self.ward.ecg_points = [row["ecg"] for _,row in self.series]
            summary = f"心率 {data['hr']} bpm    血氧 {data['spo2']}%    体温 {data['temp']}℃"
            # 每个有效 A 帧都参加判断。报警起止独立记入事件表，无需等到第十帧。
            for event in self.detector.feed(data,stamp):
                if not event.startswith("trigger_"):
                    self.db.event(event,topic,seq,payload=data,mono_ns=round(stamp*1e9))
                if event == "alarm_open":
                    self.record("报警",summary)
                    if not self.mute.isChecked():
                        self.fx.play("alarm")
                elif event == "alarm_close":
                    self.record("监护","已恢复正常范围")
                elif event.startswith("trigger_"):
                    # 延后一批确认，允许同批停止、取消或手动命令撤销候选。
                    self.candidate = (time.monotonic()+.010,event,self.snapshot())
        else:
            # B 路显示设备回报的关节角和夹爪。只在首帧初始化目标，后续反馈保留用户正在编辑的值。
            self.current = [data[k] for k in ("j1","j2","j3")]
            self.closed = bool(data["gripper"])
            if data["estop"] and not self.locked:
                self.cancel_arm(reason="estop_feedback")
            self.locked = self.control.locked
            self.homing = self.control.homing
            self.estop_pending = self.locked and self.control.pending and not self.homing
            if first:
                self.grip.setCurrentIndex(int(self.closed))
                for value,(_,angle) in zip(self.current,self.targets):
                    angle.setValue(round(value))
            self.reset.setEnabled(self.control.stopped and not self.control.pending)
            if self.can_play() and self.started is None:
                self.enable.setEnabled(self.detector.armed or self.detector.normal_for >= 1)
            summary = f"关节 {self.current}°    夹爪 {int(self.closed)}    急停 {data['estop']}"
        # 两路分别按原始序号抽样。比如第 10、20 帧入库，第 21 帧仍更新界面和报警。
        if seq % 10 == 0:
            self.db.insert_record(topic,seq,summary,json.dumps(data,ensure_ascii=False),
                                  mono_ns=round(stamp*1e9))
        if first:
            self.refresh()

    def toggle_link(self,index):
        topic = TOPICS[index]
        if self.states[index] in ("streaming","connecting"):
            self.streams.stop(topic)
        else:
            self.streams.start(topic)

    def apply_rate(self):
        hz = self.rate.value()
        if self.streams.send("medical",{"cmd":"set_rate","hz":hz}):
            self.record("监护",f"调频请求已入队  ·  {hz} Hz")

    def change_mute(self, muted):
        self.fx.set_muted(muted)
        self.mute.setText("已静音" if muted else "静音")

    def apply_pose(self):
        if self.rejected_angles:
            self.check_angle(min(self.rejected_angles))
            return
        if self.locked or self.started is not None or self.control.pending:
            return
        # 手动应用目标时撤销联动候选，避免控制过程中突然切到漫画。
        self.cancel_arm(reason="manual_command")
        cmd = dict(cmd="move_joints",gripper=self.grip.currentIndex())
        cmd.update({f"j{i+1}":angle.value() for i,(_,angle) in enumerate(self.targets)})
        ok = self.control.send(cmd)
        self.refresh()
        self.robot_note.setText("目标已入队，请核对左侧反馈。" if ok else "未发送，请检查连接。")
        self.record("控制",self.robot_note.text())

    def estop(self):
        # 按下急停先中止本地演出并锁住编辑，再申请发送。只有收到 B 的急停反馈才算设备确认。
        self.cancel_arm(reason="estop")
        self.locked = True
        self.homing = False
        self.estop_pending = self.control.send({"cmd":"estop"})
        self.record("急停","已请求急停，等待反馈" if self.estop_pending else "本地已停止，设备未确认")
        self.refresh()

    def reset_robot(self):
        # 复位时把输入框的目标设为零。控制器仍要等到夹爪张开、关节归零才解除锁定。
        if self.frames.get("robot",{}).get("estop") and not self.homing:
            self.homing = self.control.send({"cmd":"reset"})
            if self.homing:
                self.grip.setCurrentIndex(0)
                for _,angle in self.targets:
                    angle.setValue(0)
                self.record("控制","等待机械臂归零")
                self.refresh()

    # 以下场景逻辑只读取反馈，不向任何端口发送命令。
    def toggle_arm(self, enabled):
        if enabled and self.can_play() and self.detector.arm():
            self.db.event("armed","medical",payload=self.detector.evidence())
            self.record("演出","联动已启用，等待 3 秒连续异常或 60 秒内 3 次异常")
        else:
            self.cancel_arm()
        self.refresh()

    def can_play(self):
        return (all(self.connected) and self.art_ready and not self.control.pending
                and not self.locked and not self.exiting)

    def begin_manual(self, offset=0.0):
        if self.can_play():
            self.start_show(float(offset),"手动预览")

    def snapshot(self):
        # 复制触发时的阈值、计时和双路样本。稍后即使读数恢复，历史页仍能解释为什么开演。
        info = self.detector.evidence()
        now = time.monotonic()
        for topic in TOPICS:
            t = self.streams.last_received(topic)
            info[topic+"_rx_ns"] = round(t*1e9)
            info[topic] = dict(self.frames.get(topic,{}),session_id=self.db.sessions.get(topic),
                               age_ms=round((now-t)*1000,2))
        return info

    def start_show(self,offset,reason):
        data = self.candidate[2] if self.candidate else self.snapshot()
        data["reasons"] = [self.candidate[1].removeprefix("trigger_") if self.candidate else "manual"]
        data["offset"] = offset
        # 每场分配一个编号，历史查询能据此配对开始与完播或中止记录。
        self.scene_id = uuid4().hex
        self.db.event("scene_start","medical",data["medical"].get("seq"),self.scene_id,data)
        self.candidate = None
        self.detector.disarm()
        self.enable.setChecked(False)
        self.navigate(2)
        self.record("演出",reason)
        # 预览下落时偏移为 9 秒。之后按时钟计算进度，绘制变慢也不会逐帧累积延迟。
        self.started = time.monotonic()-offset
        self.sound_position = offset-.01
        self.refresh()
        self.draw_scene(time.monotonic())

    def cancel_arm(self, checked=False, *, reason="cancel"):
        if self.detector.armed or self.candidate:
            self.db.event("disarmed",payload={"reason":reason})
        self.candidate = None
        self.detector.disarm()
        self.enable.setChecked(False)
        if self.started is not None:
            self.db.event("scene_finish" if reason=="finish" else "scene_abort",
                          scene_id=self.scene_id,payload={"reason":reason,
                          "elapsed":time.monotonic()-self.started})
            self.fx.stop()
            self.started = self.scene_id = None
            self.story.setCurrentIndex(0)
            self.ward.seconds = None
            self.ward.update()
            if reason!="finish":
                self.record("演出","演出已停止，已返回病房")

    def draw_scene(self,now):
        t = now-self.started
        if t >= 18:
            self.cancel_arm(reason="finish")
            self.record("演出","演出完成  ·  已返回病房")
            return
        for when,name in ((3,"motor"),(9,"wind"),(16.5,"pad")):
            if self.sound_position < when <= t:
                self.fx.play(name)
        self.sound_position = t
        # 前九秒在病房绘制。切到外景时将总时间减去九秒，让外景从自己的零秒开始。
        if t < 9:
            self.story.setCurrentIndex(0)
            self.ward.seconds = t
            self.ward.update()
        else:
            self.story.setCurrentIndex(1)
            self.outdoor.set_time(t-9)
        message = ("正在评估住院必要性…" if t<3 else "正在办理自动出院…" if t<7
                   else "出院手续办理成功！" if t<9 else "您对本次医疗服务满意吗？" if t<15
                   else "自动出院接收处  ·  安全着陆")
        self.caption.setText(f"漫画模拟    {int(t):02d} / 18 s     {message}")

    def tick(self):
        now = time.monotonic()
        # 先查命令超时和两路数据年龄，再检查候选。断线会通过 on_status 清除尚未开演的请求。
        self.control.poll(now)
        for topic,age in zip(TOPICS,(2.5,1.0)):
            if topic in self.frames and now-self.streams.last_received(topic)>age:
                self.streams.stop(topic)
                self.record("通信","数据过期，请重新连接")
        # 候选到期后再核准一次。这里没有向机械臂发送目标的操作。
        if self.candidate and now >= self.candidate[0]:
            if self.can_play():
                self.start_show(0.,"持续异常" if self.candidate[1]=="trigger_duration" else "累计异常")
            else:
                self.cancel_arm()
        if self.started is not None:
            self.draw_scene(max(now,self.started))
        if self.connected[1]:
            angles = tuple(self.current) if self.locked else self.control.angles(now)
            self.arm.actual = angles or tuple(self.current)
            if self.started is None:
                self.ward.feedback = self.arm.actual
                self.ward.gripped = self.closed
            if self.arm.isVisible():
                self.arm.update()
        # 限制常规仪表刷新频率。每帧报警判定与上面的动画刷新仍各自执行。
        if now-self.last_repaint > .045:
            self.last_repaint = now
            self.refresh()

    def refresh(self):
        if not hasattr(self,"streams"):
            return
        a,b = self.connected
        playing = self.started is not None
        self.clock.setText(time.strftime("%H:%M:%S"))
        for i,(name,status,switch) in enumerate(self.links):
            state = self.states[i]
            switch.setText({"connecting":"取消","stopping":"等待","streaming":"断开"}.get(state,"连接"))
            switch.setEnabled(state != "stopping")
            status.setText(("●  " if self.connected[i] else "○  ")+name)
            tint = "#72dfbd" if self.connected[i] else SUB
            css = f"color:{tint};font-weight:bold"
            if status.styleSheet()!=css:
                status.setStyleSheet(css)
        for control in (self.set_rate,self.rate):
            control.setEnabled(a)
        m = self.frames.get("medical",{})
        if not a:
            self.ward.vitals = None
            self.ward.ecg_points = []
        self.ward.update()
        for widget in self.channels:
            widget.redraw(self.series,a)
        alerts = []
        if self.locked:
            alerts.append("归零中" if self.homing else "急停待确认" if self.estop_pending else
                          "急停锁定" if b else "本地已停")
        if not a:
            alerts.append("监护离线")
        elif self.detector.alarm:
            if m["hr"]>115:
                alerts.append("心率高")
            if m["spo2"]<93:
                alerts.append("血氧低")
        if not b:
            alerts.append("B 离线")
        self.banner.setText("  /  ".join(alerts) or "●  无报警")
        css = "font-weight:bold;color:"+("#ff7e84" if alerts else "#69e6b1")
        if self.banner.styleSheet()!=css:
            self.banner.setStyleSheet(css)
        robot = self.frames.get("robot",{})
        editable = b and not self.locked and not playing and not self.control.pending
        self.state.setText("○  无数据" if not b else "●  归零中" if self.homing else
                           "●  锁定" if self.locked else "●  已连接")
        for i,(slider,angle) in enumerate(self.targets):
            self.actual[i].setText(f"{self.current[i]:.2f}°" if b else "—")
            slider.setEnabled(editable)
            angle.setEnabled(editable)
        self.arm.setEnabled(b)
        if not b:
            self.ward.feedback = (0,0,0)
            self.ward.gripped = False
        self.arm.closed,self.arm.locked = self.closed,self.locked
        self.arm.update()
        self.apply.setEnabled(editable)
        self.grip.setEnabled(editable)
        self.grip_feedback.setText(("夹爪闭合" if self.closed else "夹爪张开") if b else "反馈中断")
        for field,axis in zip(self.imu,("imu_pitch","imu_roll")):
            field.setText(f"{robot[axis]:+.2f}°" if b else "—")
        for i,(bar,label_) in enumerate(self.bars):
            reading = robot["force_sensors"][i] if b else 0
            bar.setRange(0,500)
            bar.setValue(min(500,round(100*reading)))
            label_.setText(f"{reading:.2f} N" if b else "—")
        self.stop.setEnabled(not self.locked or self.homing)
        self.stop.setText(" 紧急停止   E-STOP" if self.stop.isEnabled() else " 急停锁定")
        self.reset.setEnabled(bool(robot.get("estop")) and not self.control.pending)
        self.play.setEnabled(self.can_play() and not playing)
        self.skip.setEnabled(self.play.isEnabled())
        armed = self.detector.armed
        self.enable.setEnabled(self.play.isEnabled() and (armed or self.detector.normal_for>=1))
        self.enable.setText("关闭联动" if armed else "启用联动")
        self.cancel.setEnabled(playing or armed or bool(self.candidate))
        self.instruction.setText("漫画模拟  ·  点击取消返回病房" if playing else "点击仪表或机械臂进入详情")
        if not self.art_ready:
            self.instruction.setText("演出资源不可用："+self.art_error[:22])
        self.arm_state.setText("演出中" if playing else "联动已启用" if armed else "联动未启用")
        self.episodes.setText(f"{self.detector.count} / 3")
        self.duration.setText(f"{self.detector.duration:.1f} / 3.0 s")

    def show_raw(self):
        dialog = W.QDialog(self)
        dialog.setWindowTitle("双路原始报文  ·  最新有效帧")
        dialog.resize(720,400)
        layout = W.QVBoxLayout(dialog)
        outputs = []
        for name in ("A  监护仪","B  机械臂"):
            layout.addWidget(label(name,15,CYAN,True))
            out = W.QPlainTextEdit()
            out.setReadOnly(True)
            layout.addWidget(out)
            outputs.append(out)
        def update():
            for key,out in zip(TOPICS,outputs):
                out.setPlainText(json.dumps(self.frames[key],ensure_ascii=False) if key in self.frames else "暂无数据")
        timer = C.QTimer(dialog)
        timer.timeout.connect(update)
        timer.start(200)
        update()
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.show()

    def show_history(self):
        return show_history(self,self.db)

    def closeEvent(self,event):
        # 关闭时先停止新任务、记录演出终态，再停通信并排空数据库队列。
        # 若通信线程仍在退出，暂缓销毁窗口，由定时器稍后重试。
        self.exiting = True
        self.timer.stop()
        self.cancel_arm(reason="window_close")
        self.fx.close()
        if self.streams.shutdown():
            missed = self.db.close()
            if missed:
                W.QMessageBox.warning(self,"保存不完整",f"有 {missed} 条记录未能写入，请检查磁盘与数据库。")
            event.accept()
        else:
            event.ignore()
            C.QTimer.singleShot(200,self.close)


if __name__ == "__main__":
    app = W.QApplication(sys.argv)
    app.setStyle("Fusion")
    win = MainWindow()
    win.show()
    sys.exit(app.exec())
