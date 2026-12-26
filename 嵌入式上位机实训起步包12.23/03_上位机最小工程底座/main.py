"""ICU-404 · 课程双仿真器。动画只改变本地画面，B 通道只接受手动命令。"""
import json
import sqlite3
import sys
import time
from collections import deque
from pathlib import Path

from PyQt6 import QtCore as C, QtGui as G, QtWidgets as W
from PyQt6.QtCore import Qt

from db_manager import DatabaseManager
from fall import FallView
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
        self.series = ()
        self.online = False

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
        for x in range(x1,x0,-16):
            p.fillRect(x,y0,1,y1-y0,G.QColor("#17303b" if (x1-x)%80==0 else "#0c1d28"))
        for y in range(y1,y0,-16):
            p.fillRect(x0,y,x1-x0,1,G.QColor("#132631"))
        lo,hi = ((-.4,1.2),(87,100),(36,38.5))[i]
        for ypos,v in ((y0+9,hi),(y1,lo)):
            write(p,x0,ypos,str(v),11,SUB,NUM)
        path = G.QPainterPath()
        prev = None
        p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        for stamp,packet in self.series:
            x = x1-(x1-x0-30)*(self.series[-1][0]-stamp)/max(span,.001)
            y = y1-(y1-y0)*max(0,min(1,(packet[key]-lo)/(hi-lo)))
            if prev is None or packet["seq"] != prev+1:
                path.moveTo(x,y)
            else:
                path.lineTo(x,y)
            prev = packet["seq"]
        p.setPen(G.QPen(G.QColor(tint),1.9))
        p.drawPath(path)
        p.setBrush(G.QColor(tint))
        p.drawEllipse(C.QPointF(x,y),2.5,2.5)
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
    trace_class = LiveTrace

    def __init__(self):
        self.frames = {}
        self.states = ["disconnected","disconnected"]
        self.series = deque(maxlen=100)
        self.detector = Monitor()
        self.started = self.candidate = None
        self.estop_pending = self.homing = False
        self.last_repaint = 0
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
        self.streams.packet.connect(self.on_packet)
        self.streams.status.connect(self.on_status)
        self.streams.fault.connect(self.on_fault)
        self.timer = C.QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)
        for topic in TOPICS:
            self.streams.start(topic)
        self.refresh()

    def create_outdoor(self):
        return FallView()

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
        if topic == "medical" and state == "connecting":
            self.rate.setValue(10)
        if state != "streaming":
            self.connected[i] = False
            self.frames.pop(topic,None)
            self.cancel_arm()
            if i == 0:
                self.series.clear()
                self.detector.interrupt()
            else:
                self.homing = self.estop_pending = False
        self.record(topic, ("监护仪" if not i else "机械臂") + "  ·  " + reason)
        self.refresh()

    def on_packet(self, topic, data):
        i = TOPICS.index(topic)
        first = not self.connected[i]
        self.frames[topic] = data
        self.connected[i] = True
        seq = data["seq"]
        stamp = self.streams.last_received(topic)
        if i == 0:
            self.series.append((stamp,data))
            self.ward.vitals = (data["hr"],data["spo2"],data["temp"])
            self.ward.ecg_points = [row["ecg"] for _,row in self.series]
            summary = f"心率 {data['hr']} bpm    血氧 {data['spo2']}%    体温 {data['temp']}℃"
            for event in self.detector.feed(data,stamp):
                if event == "alarm_open":
                    self.record("报警",summary)
                    if not self.mute.isChecked():
                        W.QApplication.beep()
                elif event == "alarm_close":
                    self.record("监护","已恢复正常范围")
                elif event.startswith("trigger_"):
                    # 延后一批确认，允许同批停止、取消或手动命令撤销候选。
                    self.candidate = (time.monotonic()+.010,event)
        else:
            self.current = [data[k] for k in ("j1","j2","j3")]
            self.closed = bool(data["gripper"])
            if data["estop"]:
                if not self.locked:
                    self.cancel_arm()
                self.locked = True
                self.estop_pending = False
            elif first:
                self.locked = False
                self.grip.setCurrentIndex(int(self.closed))
                for value,(_,angle) in zip(self.current,self.targets):
                    angle.setValue(round(value))
            elif self.homing and not self.closed and max(map(abs,self.current)) <= .1:
                self.homing = self.locked = False
                self.record("控制","复位已确认")
            summary = f"关节 {self.current}°    夹爪 {int(self.closed)}    急停 {data['estop']}"
        if seq % 10 == 0:
            try:
                self.db.insert_record(topic,seq,summary,json.dumps(data,ensure_ascii=False))
            except sqlite3.Error as exc:
                self.record("存储",f"本次未写入：{exc}")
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
        self.mute.setText("已静音" if muted else "静音")

    def apply_pose(self):
        if self.locked or self.started is not None:
            return
        self.cancel_arm()
        cmd = dict(cmd="move_joints",gripper=self.grip.currentIndex())
        cmd.update({f"j{i+1}":angle.value() for i,(_,angle) in enumerate(self.targets)})
        ok = self.streams.send("robot",cmd)
        self.robot_note.setText("目标已入队，请核对左侧反馈。" if ok else "未发送，请检查连接。")
        self.record("控制",self.robot_note.text())

    def estop(self):
        self.cancel_arm()
        self.locked = True
        self.homing = False
        self.estop_pending = self.streams.send("robot",{"cmd":"estop"})
        self.record("急停","已请求急停，等待反馈" if self.estop_pending else "本地已停止，设备未确认")
        self.refresh()

    def reset_robot(self):
        if self.frames.get("robot",{}).get("estop") and not self.homing:
            self.homing = self.streams.send("robot",{"cmd":"reset"})
            if self.homing:
                self.grip.setCurrentIndex(0)
                for _,angle in self.targets:
                    angle.setValue(0)
                self.record("控制","等待机械臂归零")
                self.refresh()

    # 以下场景逻辑只读取反馈，不向任何端口发送命令。
    def toggle_arm(self, enabled):
        if enabled and self.can_play() and self.detector.arm():
            self.record("演出","联动已启用，等待 3 秒连续异常或 60 秒内 3 次异常")
        else:
            self.cancel_arm()
        self.refresh()

    def can_play(self):
        return all(self.connected) and not self.locked and not self.exiting

    def begin_manual(self, offset=0.0):
        if self.can_play():
            self.start_show(float(offset),"手动预览")

    def start_show(self,offset,reason):
        self.candidate = None
        self.detector.disarm()
        self.enable.setChecked(False)
        self.navigate(2)
        self.record("演出",reason)
        self.started = time.monotonic()-offset
        self.refresh()
        self.draw_scene(time.monotonic())

    def cancel_arm(self):
        self.candidate = None
        self.detector.disarm()
        self.enable.setChecked(False)
        if self.started is not None:
            self.started = None
            self.story.setCurrentIndex(0)
            self.ward.seconds = None
            self.ward.update()
            self.record("演出","演出已停止，已返回病房")

    def draw_scene(self,now):
        t = now-self.started
        if t >= 18:
            self.cancel_arm()
            self.record("演出","演出完成  ·  已返回病房")
            return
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
        for topic,age in zip(TOPICS,(2.5,1.0)):
            if topic in self.frames and now-self.streams.last_received(topic)>age:
                self.streams.stop(topic)
                self.record("通信","数据过期，请重新连接")
        if self.candidate and now >= self.candidate[0]:
            if self.can_play():
                self.start_show(0.,"持续异常" if self.candidate[1]=="trigger_duration" else "累计异常")
            else:
                self.cancel_arm()
        if self.started is not None:
            self.draw_scene(max(now,self.started))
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
            widget.online = a
            widget.series = self.series
            widget.update()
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
        editable = b and not self.locked and not playing
        self.state.setText("○  无数据" if not b else "●  归零中" if self.homing else
                           "●  锁定" if self.locked else "●  已连接")
        for i,(slider,angle) in enumerate(self.targets):
            self.actual[i].setText(f"{self.current[i]:.2f}°" if b else "—")
            slider.setEnabled(editable)
            angle.setEnabled(editable)
        self.arm.setEnabled(b)
        self.arm.actual = tuple(self.current)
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
        self.reset.setEnabled(bool(robot.get("estop")) and not self.homing)
        self.play.setEnabled(self.can_play() and not playing)
        self.skip.setEnabled(self.play.isEnabled())
        armed = self.detector.armed
        self.enable.setEnabled(self.play.isEnabled() and (armed or self.detector.normal_for>=1))
        self.enable.setText("关闭联动" if armed else "启用联动")
        self.cancel.setEnabled(playing or armed or bool(self.candidate))
        self.instruction.setText("漫画模拟  ·  点击取消返回病房" if playing else "点击仪表或机械臂进入详情")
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
        dialog = W.QDialog(self)
        dialog.setWindowTitle("历史查询  ·  本机 SQLite")
        dialog.resize(850,460)
        layout = W.QVBoxLayout(dialog)
        tabs = W.QTabWidget()
        layout.addWidget(tabs)
        try:
            rows = self.db.fetch_recent(10)
        except sqlite3.Error as exc:
            self.record("存储",str(exc))
            rows = []
        for title,headers,records in [
                ("最近 10 条采样",["时间","来源","帧号","摘要"],[r[1:] for r in rows]),
                ("本次运行事件",["时间","来源","消息"],self.samples)]:
            table = W.QTableWidget(len(records),len(headers))
            table.setHorizontalHeaderLabels(headers)
            table.setEditTriggers(W.QAbstractItemView.EditTrigger.NoEditTriggers)
            table.verticalHeader().hide()
            table.setShowGrid(False)
            for i,values in enumerate(records):
                for j,value in enumerate(values):
                    table.setItem(i,j,W.QTableWidgetItem(str(value)))
            table.resizeColumnsToContents()
            table.horizontalHeader().setStretchLastSection(True)
            tabs.addTab(table,title if records else title+"（空）")
        layout.addWidget(btn("关闭",dialog.close))
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.show()

    def closeEvent(self,event):
        self.exiting = True
        self.timer.stop()
        self.cancel_arm()
        if self.streams.shutdown():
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
