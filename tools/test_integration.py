"""Deterministic Qt replay. No real controller or patient data."""
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest
from contextlib import closing
from unittest.mock import patch, Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(next(Path(__file__).resolve().parents[1].glob("嵌*/03_*"))))
from PyQt6 import QtWidgets as W, QtCore as C
from PyQt6.QtTest import QTest
import main
from streams import _parse

A,B=main.TOPICS
app = W.QApplication.instance() or W.QApplication([])
app.setStyle("Fusion")


class Replay(C.QObject):
    packet=C.pyqtSignal(str,object)
    status=C.pyqtSignal(str,str,str)
    fault=C.pyqtSignal(str,str)
    command_result=C.pyqtSignal(str,str,str,object,str)

    def __init__(self,parent):
        super().__init__(parent)
        self.timestamps={}
        self.commands=[]
        self.session={}
        self.counter=0

    def start(self,topic):
        self.counter+=1
        self.session[topic]=f"{topic}-{self.counter}"
        self.status.emit(topic,"connecting","test")

    def stop(self,topic):
        self.timestamps.pop(topic,None)
        self.status.emit(topic,"disconnected","断开")

    def session_id(self,topic):
        return self.session[topic]

    def last_received(self,topic):
        return self.timestamps.get(topic,0.)

    def submit(self,topic,cmd):
        self.commands.append((topic,cmd.copy()))
        return str(len(self.commands))

    def send(self,topic,cmd):
        return bool(self.submit(topic,cmd))

    def shutdown(self):
        return True

    def deliver(self,topic,stamp,seq,corrupt=False,**fields):
        frame=dict(type=topic,ts=stamp,seq=seq)
        if topic==A:
            frame.update(hr=80,spo2=98,temp=36.6,ecg=.37)
        else:
            frame.update(j1=0,j2=0,j3=0,gripper=0,imu_pitch=-1.25,imu_roll=1.5,
                         force_sensors=[.1,2.2,4.3],estop=False)
        frame.update(fields)
        frame["checksum"]=(sum(json.dumps(frame,sort_keys=True).encode())+int(corrupt))%256
        try:
            accepted=_parse(json.dumps(frame).encode(),topic)
        except ValueError:
            if corrupt:
                return
            raise
        if topic not in self.timestamps:
            self.status.emit(topic,"streaming","ok")
        self.timestamps[topic]=stamp
        self.packet.emit(topic,accepted)


class Cases(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t=100.
        self.seq={A:0,B:0}
        self.path=Path(tmp.name)/"check.db"
        clock=Mock(wraps=time)
        clock.monotonic.side_effect=lambda:self.t
        for name,value in [("time",clock),("Streams",Replay),("DB_PATH",self.path)]:
            self.enterContext(patch.object(main,name,value))
        self.w=w=main.MainWindow()
        self.addCleanup(w.close)
        w.timer.stop()
        w.change_mute(True)
        self.s=w.streams
        w.resize(1280,800)
        w.show()
        app.processEvents()

    def send(self,topic,**fields):
        self.seq[topic]+=1
        self.s.deliver(topic,self.t,self.seq[topic],**fields)

    def pulse(self,t,bad=False):
        self.t=t
        self.send(B)
        self.send(A,hr=116 if bad else 80)
        self.w.tick()

    def arm(self):
        self.pulse(100)
        self.pulse(101)
        self.w.refresh()
        self.w.enable.click()
        self.assertTrue(self.w.detector.armed)

    def rows(self,sql):
        self.w.db.fetch_recent()
        with closing(sqlite3.connect(self.path)) as conn:
            return conn.execute(sql).fetchall()

    def test_A01_R03(self):
        w=self.w
        w.navigate(0)
        curves=[x.curve for x in w.channels]
        for k in range(200):
            self.t+=.02
            self.send(A,ecg=-.21 if k==199 else .37,hr=78,spo2=97)
            w.refresh()
        self.assertEqual(w.ward.vitals,(78,97,36.6))
        self.assertFalse(w.detector.alarm)
        self.assertEqual(len(w.series),100)
        self.assertEqual([x.curve for x in w.channels],curves)
        self.assertEqual(list(curves[0].getData()[1][-2:]),[.37,-.21])
        self.assertTrue(all(len(x.plot.listDataItems())==1 for x in w.channels))
        self.assertEqual(len(w.db.fetch_recent(50)),20)

    def test_A02_D02(self):
        for hr,spo2,temp,want in [(115,93,36.6,False),(116,93,36.6,True),
                                  (115,92,36.6,True),(116,92,36.6,True),(80,97,38.3,False)]:
            self.s.stop(A)
            self.s.start(A)
            self.seq[A]=0
            self.send(A)
            self.send(A)
            for k in range(6):
                self.send(A,hr=hr,spo2=spo2,temp=temp)
            self.assertEqual(self.w.detector.alarm,want)
        self.assertFalse(self.w.db.fetch_recent())
        self.assertEqual(self.rows("select seq from events where kind='alarm_open'"),[(3,)]*3)

    def test_B02_B03(self):
        self.pulse(100)
        w=self.w
        w.navigate(1)
        w.refresh()
        for grip in [0,1,0]:
            self.send(B,gripper=grip)
            w.refresh()
            self.assertEqual([v.text() for v in w.imu],["-1.25°","+1.50°"])
            self.assertEqual([v.text() for _,v in w.bars],["0.10 N","2.20 N","4.30 N"])
            self.assertEqual(w.closed,bool(grip))
        for i,limit in enumerate((180,90,135)):
            for sign in (1,-1):
                widget=w.targets[i][1]
                widget.selectAll()
                QTest.keyClicks(widget,str(sign*(limit+1)))
                w.apply.click()
                self.assertFalse(self.s.commands)
                self.assertIn("范围",w.robot_note.text())
                widget.setValue(0)
        for sign in (1,-1):
            for (_,widget),v in zip(w.targets,[180,90,135]):
                widget.setValue(sign*v)
            w.apply_pose()
            self.assertEqual(self.s.commands[-1][1]["j2"],sign*90)
            self.s.command_result.emit(self.s.session_id(B),w.control.cid,"sent",int(self.t*1e9),"move_joints")
            self.t+=.1
            self.send(B,j1=sign*180,j2=sign*90,j3=sign*135)
            w.refresh()
        self.assertEqual(len(self.s.commands),2)

    def test_D01_and_gap(self):
        for corrupt in (False,True):
            for t in (A,B):
                self.s.stop(t)
                self.s.start(t)
                self.seq[t]=0
            for i in range(1,106):
                self.t+=.05
                self.send(A,corrupt=corrupt and i==50)
                self.send(B)
            rows=self.rows("SELECT topic,seq FROM telemetry_records t JOIN sample_context c ON t.id=c.record_id JOIN (SELECT session_id AS current_sid FROM sessions ORDER BY rowid DESC LIMIT 2) ON current_sid=c.session_id ORDER BY topic,seq")
            self.assertEqual(rows,[(t,s) for t in (A,B) for s in range(10,101,10)
                                   if not(corrupt and t==A and s==50)])

    def test_E06_E09(self):
        for topic,age in [(A,2.5),(B,1)]:
            self.s.start(topic)
            self.pulse(110)
            self.w.begin_manual()
            for delta in (0,.001):
                self.t=110+age+delta
                self.send(topic,corrupt=True,ts=3600)
                self.send(B if topic==A else A,ts=-3600)
                self.w.tick()
                self.assertEqual(self.w.started is None,delta>0)

    def test_E05_disabled_and_unavailable(self):
        for case in ("disabled", A, B, "estop"):
            for topic in (A,B):
                self.s.stop(topic)
                self.s.start(topic)
            self.arm()
            if case=="disabled":
                self.w.cancel_arm()
            elif case in (A,B):
                self.s.stop(case)
            for i in range(41):
                self.t=102+i/10
                if case!=B:
                    self.send(B,estop=case=="estop")
                if case!=A:
                    self.send(A,hr=116)
                    self.assertTrue(self.w.detector.alarm)
                self.w.tick()
                self.assertIsNone(self.w.started)
            for topic in (A,B):
                self.s.stop(topic)
                self.s.start(topic)
            for i in range(51):
                self.pulse(107+i/10,True)
                self.assertIsNone(self.w.started)
        self.assertFalse(self.s.commands)
        self.assertFalse(self.rows("select kind from events where kind='scene_start'"))

    def test_E07_C02(self):
        for action in ("disconnect_a","disconnect_b","cancel","stop","feedback"):
            self.t+=3
            self.pulse(self.t)
            self.w.begin_manual()
            self.assertIsNotNone(self.w.started)
            self.send(B,gripper=1,imu_pitch=1.5)
            self.w.refresh()
            self.w.move(20,30)
            self.w.resize(1060,700)
            app.processEvents()
            self.assertTrue(self.w.closed and self.w.stop.isEnabled() and self.w.stop.isVisible())
            self.assertEqual(self.w.imu[0].text(),"+1.50°")
            if action.startswith("disconnect"):
                self.s.stop(A if action.endswith("a") else B)
            elif action=="feedback":
                self.send(B,estop=True)
            elif action=="stop":
                self.w.estop()
            else:
                self.w.cancel_arm()
            self.assertIsNone(self.w.started)
            for topic in (A,B):
                self.s.stop(topic)
                self.s.start(topic)
                self.seq[topic]=0
            for _ in range(21):
                self.pulse(self.t+1,True)
                self.assertIsNone(self.w.started)
        self.assertEqual(self.s.commands,[(B,{"cmd":"estop"})])

    def test_E11_E13(self):
        for action in ("estop","move"):
            for reverse in (False,True):
                for topic in (A,B):
                    self.s.stop(topic)
                    self.s.start(topic)
                self.arm()
                self.pulse(102,True)
                for k in range(1,30):
                    self.pulse(102+k*.1,True)
                self.t=105
                self.send(B)
                self.w.tick()
                self.assertIsNone(self.w.started)
                self.t=105.1
                operations=[lambda:self.send(A,hr=120),self.w.estop if action=="estop" else self.w.apply_pose]
                for fn in operations[::-1] if reverse else operations:
                    fn()
                self.t+=.02
                self.w.tick()
                self.assertIsNone(self.w.started)
                self.assertIsNone(self.w.candidate)
        self.assertEqual(len(self.s.commands),4)

    def test_E08_D05(self):
        self.arm()
        for k in range(301):
            self.pulse(102+.1*k,True)
            if k==40:
                self.w.apply_pose()
                self.assertIsNotNone(self.w.started)
        self.assertFalse(self.s.commands)
        self.assertFalse(self.w.detector.arm())
        for k in range(3):
            self.pulse(133+k)
        for k in range(5):
            self.pulse(136+k,True)
        self.pulse(141)
        self.pulse(142)
        self.w.toggle_arm(True)
        for k in range(5):
            self.pulse(143+k,True)
        self.w.cancel_arm()
        rows=self.rows("SELECT scene_id,kind,payload_json FROM events WHERE scene_id IS NOT NULL ORDER BY rowid")
        self.assertEqual([r[1] for r in rows],["scene_start","scene_finish","scene_start","scene_abort"])
        for a,b in [(rows[0],rows[1]),(rows[2],rows[3])]:
            self.assertEqual(a[0],b[0])
            body=json.loads(a[2])
            self.assertEqual(body["medical_rx_ns"]-body["bad_since_ns"],3_000_000_000)
            for topic in (A,B):
                self.assertEqual(body[topic]["session_id"],self.s.session_id(topic))
        self.assertFalse(self.rows("PRAGMA foreign_key_check"))

    def test_E15_timeout_latency(self):
        for topic,ttl in ((A,2.5),(B,1)):
            self.s.start(topic)
            self.pulse(self.t+1)
            self.w.begin_manual()
            now = time.monotonic()
            self.t += ttl + .001
            self.send(B if topic==A else A)
            self.w.tick()
            app.processEvents()
            self.assertIsNone(self.w.started)
            self.assertFalse(self.w.connected[main.TOPICS.index(topic)])
            self.assertLess(time.monotonic()-now,.15)

    def test_C03_no_audio_and_cancel(self):
        import sound_fx
        with patch.object(sound_fx, "winsound", None):
            fx=sound_fx.SoundFX(self.w)
            self.assertFalse(fx.available)
            fx.play("alarm")
            fx.close()
        device=Mock()
        self.w.fx=Mock(wraps=self.w.fx)
        with patch.object(sound_fx,"winsound",device):
            self.w.fx.set_muted(True)
            device.reset_mock()
            self.w.fx.play("alarm")
            device.PlaySound.assert_not_called()
            self.pulse(101)
            self.w.begin_manual()
            self.w.draw_scene(self.w.started+3.1)
            self.w.draw_scene(self.w.started+9.1)
            self.w.draw_scene(self.w.started+16.6)
            self.assertEqual([x.args[0] for x in self.w.fx.play.call_args_list],["alarm","motor","wind","pad"])
            self.w.cancel_arm()
            self.w.fx.stop.assert_called_once()
            self.assertIsNone(self.w.started)

    def test_E13_armed_manual_and_actual_link_loss(self):
        self.arm()
        self.w.apply_pose()
        self.assertFalse(self.w.detector.armed)
        self.assertFalse(self.w.can_play())
        self.w.estop()
        self.assertTrue(self.w.locked)
        self.assertEqual(self.s.commands[-1][1], {"cmd":"estop"})

    def test_C04(self):
        self.w.close()
        with patch.object(main,"FallView",side_effect=OSError("missing exterior")):
            w=main.MainWindow()
            self.addCleanup(w.close)
            self.assertFalse(w.art_ready)
            self.assertIn("exterior",w.instruction.text())
            self.assertFalse(w.play.isEnabled())
            w.timer.stop()
            for topic in (A,B):
                w.streams.deliver(topic,self.t,1)
            w.refresh()
            w.begin_manual()
            self.assertIsNone(w.started)
            w.apply_rate()
            w.apply_pose()
            self.assertEqual([cmd["cmd"] for _,cmd in w.streams.commands],
                             ["set_rate","move_joints"])
            w.close()
        restored=main.MainWindow()
        self.addCleanup(restored.close)
        for topic in (A,B):
            restored.streams.deliver(topic,self.t,1)
        restored.begin_manual()
        self.assertIsNotNone(restored.started)


class RealClock(unittest.TestCase):
    def test_E15_silent_stream(self):
        import streams
        import socket
        from contextlib import ExitStack
        from test_streams import sample, wire, wait
        for silent,ttl in [(A,2.5),(B,1)]:
            with ExitStack() as s:
                path=Path(s.enter_context(tempfile.TemporaryDirectory()))/"timing.db"
                s.enter_context(patch.object(main,"DB_PATH",path))
                servers={k:s.enter_context(socket.socket()) for k in (A,B)}
                for server in servers.values():
                    server.bind(("127.0.0.1",0))
                    server.listen()
                    server.settimeout(2)
                s.enter_context(patch.dict(streams._PORT,{t:v.getsockname()[1] for t,v in servers.items()}))
                w=main.MainWindow()
                s.callback(w.close)
                w.change_mute(True)
                w.show()
                peers={k:s.enter_context(v.accept()[0]) for k,v in servers.items()}
                for k,peer in peers.items():
                    peer.sendall(wire(sample(k,1,hr=80,spo2=98)) if k==A else wire(sample(k,1)))
                wait(lambda:all(w.connected))
                w.begin_manual()
                self.assertIsNotNone(w.started)
                end=w.streams.last_received(silent)+ttl
                live=B if silent==A else A
                seq=1
                while w.started is not None and time.monotonic()<end+.4:
                    seq+=1
                    peers[live].sendall(wire(sample(live,seq)))
                    QTest.qWait(15)
                delay=time.monotonic()-end
                print("E-15",silent,round(delay*1000,2),"ms",w.banner.text())
                self.assertIsNone(w.started)
                self.assertIn("离线",w.banner.text())
                self.assertTrue(0<=delay<=.15)


if __name__=="__main__":
    unittest.main()
