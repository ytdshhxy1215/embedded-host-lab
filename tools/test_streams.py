"""仅用随机回环端口。运行 python -B tools/test_streams.py -v。"""
from pathlib import Path
import json
import os
import tempfile
import socket
import sys
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication
sys.path.insert(0, str(next(Path(__file__).resolve().parents[1].glob("*/03_*/streams.py")).parent))
import streams
from robot_control import RobotControl

from db_manager import DatabaseManager
from monitor import Monitor

app = QApplication.instance() or QApplication([])
A, B = "medical", "robot"
MOVE = dict(cmd="move_joints", j1=60, j2=0, j3=0, gripper=0)
STOP = dict(cmd="estop")
RESET = dict(cmd="reset")


def sample(topic, seq, **kwargs):
    data = dict(type=topic, seq=seq, ts=1, note="中文")
    if topic == A:
        data.update(hr=120, spo2=91, temp=36, ecg=.2)
    else:
        data.update(j1=0, j2=0, j3=0, gripper=0, estop=False,
                    imu_pitch=0, imu_roll=0, force_sensors=[0]*3)
    data.update(kwargs)
    return data


def wire(data, delta=0):
    body = json.dumps(data, sort_keys=True, ensure_ascii=False).encode()
    return body[:-1] + b', "checksum": %d}\n' % ((sum(body)+delta) % 256)


def wait(predicate, timeout=1.5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents()
        if predicate():
            return
        time.sleep(.002)
    raise AssertionError("等待条件超时")


class Links(unittest.TestCase):
    def setUp(self):
        self.server = {}
        for topic in (A, B):
            server = socket.socket()
            server.bind(("127.0.0.1", 0))
            server.settimeout(2)
            self.server[topic] = server
            self.addCleanup(server.close)
        ports = {k: v.getsockname()[1] for k, v in self.server.items()}
        self.enterContext(patch.dict(streams._PORT, ports))
        self.s = streams.Streams()
        self.addCleanup(self.s.shutdown)
        self.r = RobotControl(self.s)
        self.events, self.errors, self.results, self.notes = [], [], [], []
        self.frames = {A: [], B: []}
        self.s.status.connect(lambda *v: self.events.append(v))
        self.s.packet.connect(lambda t, d: self.frames[t].append(d["seq"]))
        self.s.fault.connect(lambda *v: self.errors.append(v))
        self.s.command_result.connect(lambda *v: self.results.append(v))
        self.r.notice.connect(self.notes.append)

    def start(self, topic):
        self.server[topic].listen()
        self.s.start(topic)
        peer, _ = self.server[topic].accept()
        peer.settimeout(.15)
        self.addCleanup(peer.close)
        return peer

    def feed(self, peer, t, seq, **kwargs):
        n = len(self.frames[t])
        peer.sendall(wire(sample(t, seq, **kwargs)))
        wait(lambda: len(self.frames[t]) > n)

    def test_N01_N02_N06(self):
        for t, other in [(A, B), (B, A)]:
            with patch.object(socket.socket, "connect") as connect:
                self.s.start(t, "192.0.2.1")
                connect.assert_not_called()
            self.s.start(t, port=streams._PORT[other])
            self.assertIsNone(self.s.session_id(t))
            p = self.start(t)
            old = self.s._channels[t].current
            self.s.start(t)
            self.assertIs(old, self.s._channels[t].current)
            row = wire(sample(t, 1))
            cut = row.index("中".encode())+1
            for part in [row[:cut], row[cut:-1]]:
                p.sendall(part)
                time.sleep(.01)
                app.processEvents()
                self.assertFalse(self.frames[t])
            p.sendall(b"\n")
            p.sendall(wire(sample(t, 2))+wire(sample(t, 3)))
            wait(lambda: len(self.frames[t]) == 3)
            self.assertEqual(self.frames[t], [1, 2, 3])
            for seq in (1, 2):
                self.s.stop(t)
                wait(lambda: not self.s.session_id(t))
                p = self.start(t)
                self.assertNotEqual(old.session_id, self.s.session_id(t))
                self.s._frame(old, sample(t, 9), time.monotonic())
                print("N-06", t, old.session_id, self.s.session_id(t), self.frames[t])
                old = self.s._channels[t].current
                if seq == 1:
                    self.frames[t].clear()
                p.sendall(b"".join(wire(sample(t, i)) for i in ([1,2,2,1,4] if seq == 1 else [1])))
                wait(lambda: len(self.frames[t]) >= seq+2)
            self.assertEqual(self.frames[t], [1,2,4,1])
            self.assertEqual(sum(k == t and "跳变" in e for k,e in self.errors), 1)

    def test_N03(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        db = DatabaseManager(str(Path(folder) / "n03.db"))
        self.addCleanup(db.close)
        for topic in (A, B):
            db.start_session(topic, port=streams._PORT[topic])
        monitor = Monitor()
        monitor.armed = True
        changes = []

        def record(topic, data):
            db.insert_record(topic, data["seq"], "", json.dumps(data))
            if topic == A:
                changes.extend(monitor.feed(data, data["ts"]))

        self.s.packet.connect(record)
        b = self.start(B)
        self.feed(b, B, 9)
        before = self.s.last_received(B)
        good = sample(B, 10)
        missing = good.copy()
        del missing["j2"]
        bad = [b"{\n", json.dumps(good).encode()+b"\n", wire(good,1),
               wire(dict(good,type=A)), wire(missing), wire(dict(good,force_sensors=[0,0]))]
        b.sendall(b"".join(bad))
        wait(lambda: len(self.errors) == 6, .6)
        self.assertEqual(self.s.last_received(B), before)
        self.assertEqual([(row[2],row[3]) for row in db.fetch_recent()], [(B,9)])
        self.feed(b, B, 10)
        self.assertEqual(self.frames[B], [9,10])
        a = self.start(A)
        for i in range(1,10):
            self.feed(a,A,i,ts=(i-1)*2.9/8)
        before = self.s.last_received(A)
        a.sendall(wire(sample(A,10,ts=3),1))
        wait(lambda: len(self.errors) == 7)
        self.assertEqual(self.s.last_received(A),before)
        self.assertEqual(self.frames[A],list(range(1,10)))
        self.assertEqual(changes, ["alarm_open"])
        self.assertEqual(monitor.duration, 2.9)
        rows = [(row[2],row[3]) for row in db.fetch_recent()]
        self.assertEqual(rows.count((B,10)),1)
        self.assertNotIn((A,10), rows)
        print("N-03", self.errors, rows, changes, monitor.duration)

    def test_N04(self):
        a = self.start(A)
        self.s.start(B)
        wait(lambda: self.errors, 3)
        self.feed(a,A,1)
        peers = {A:a,B:self.start(B)}
        self.feed(peers[B],B,1)
        for i in range(3):
            for t, other in [(A,B),(B,A)]:
                old = self.s.session_id(t)
                peers[t].close()
                wait(lambda: not self.s.session_id(t))
                self.feed(peers[other], other,2)
                peers[t] = self.start(t)
                self.assertNotEqual(old,self.s.session_id(t))
                print("N-04", t, i+1, old, self.s.session_id(t))
                self.feed(peers[t],t,1)
                with self.assertRaises(socket.timeout):
                    peers[t].recv(1)

    def test_N05(self):
        for receiving in (True,False):
            for t in (A,B):
                if receiving:
                    self.feed(self.start(t),t,1)
                else:
                    self.s.start(t)
            start = time.monotonic()
            self.assertTrue(self.s.shutdown())
            self.assertLess(time.monotonic()-start,5)
            print("N-05", "receiving" if receiving else "connecting", time.monotonic()-start)
            self.assertFalse(any(c.net_thread.isRunning() for c in self.s._channels.values()))
            if receiving:
                self.s = streams.Streams()
                self.addCleanup(self.s.shutdown)

    def test_N07(self):
        a = self.start(A)
        for i, bad in enumerate((b"x"*65537, b"\xff"),1):
            b = self.start(B)
            b.sendall(b"\n\n"+bad)
            wait(lambda: not self.s.session_id(B))
            self.assertFalse(self.frames[B])
            self.feed(a,A,i)
        self.assertIn("过长", self.errors[0][1])
        self.assertIn("UTF-8", self.errors[1][1])
        print("N-07", self.errors)

    def test_reset_preempted(self):
        original = streams._Worker._write
        gate = threading.Event()

        def paused(worker, sock, session):
            if gate.is_set():
                original(worker, sock, session)

        self.enterContext(patch.object(streams._Worker, "_write", paused))
        b = self.start(B)
        self.feed(b, B, 1, estop=True)
        self.assertTrue(self.r.send(RESET))
        self.assertTrue(self.r.homing)
        self.assertTrue(self.r.send(STOP))
        self.assertFalse(self.r.homing)
        gate.set()
        wait(lambda: self.r.sent)
        self.assertEqual(json.loads(b.recv(500)), STOP)
        self.assertEqual([v[2] for v in self.results], ["cleared", "sent"])
        self.assertTrue(self.r.locked)
        self.assertTrue(self.r.pending)
        self.feed(b, B, 2, estop=True)
        self.assertFalse(self.r.pending)

    def test_target_late_feedback_and_session(self):
        b = self.start(B)
        self.feed(b, B, 1)
        old = self.s._channels[B].current
        self.assertTrue(self.r.send(MOVE))
        wait(lambda: self.r.sent)
        self.assertEqual(json.loads(b.recv(500)), MOVE)
        self.inject(self.r.sent+4, j1=60, gripper=1)
        self.assertTrue(self.r.pending)
        self.assertIn("未确认", self.notes[-1])
        self.assertFalse(self.r.send(MOVE))
        self.inject(self.r.sent+4.1, j1=60)
        self.assertFalse(self.r.pending)
        self.s.stop(B)
        wait(lambda: not self.s.session_id(B))
        b = self.start(B)
        self.feed(b, B, 1, estop=True)
        self.assertTrue(self.r.send(RESET))
        wait(lambda: self.r.sent)
        self.s._frame(old, sample(B,2), time.monotonic())
        self.assertTrue(self.r.locked)
        self.assertTrue(self.r.homing)
        self.feed(b, B, 2)
        self.assertFalse(self.r.locked)

    def test_B07(self):
        gate = threading.Event()
        original = streams._Worker._write
        def paused(worker,sock,session):
            if gate.is_set():
                original(worker,sock,session)
        self.enterContext(patch.object(streams._Worker,"_write",paused))
        b = self.start(B)
        self.feed(b,B,1)
        self.assertTrue(self.r.send(MOVE))
        self.assertFalse(self.r.send(MOVE))
        self.assertTrue(self.r.send(STOP))
        self.assertTrue(self.r.locked)
        gate.set()
        wait(lambda: self.r.sent)
        self.assertEqual(json.loads(b.recv(500)), STOP)
        self.assertEqual([v[2] for v in self.results],["cleared","sent"])
        for i in range(20):
            time.sleep(.1)
            self.feed(b,B,i+2)
            self.r.poll(time.monotonic())
        self.assertIn("未确认",self.notes[-1])
        with self.assertRaises(socket.timeout):
            b.recv(1)
        self.feed(b,B,22,estop=True)
        self.assertFalse(self.r.pending)
        self.assertTrue(self.r.locked)
        self.assertIn("设备已急停",self.notes)
        print("B-07",self.results,self.notes)

    def inject(self, stamp, **kw):
        self.s._channels[B].received_at = stamp
        self.s.packet.emit(B,sample(B,1,**kw))
        self.r.poll(stamp)

    def test_B08(self):
        b = self.start(B)
        for group in [1,4]:
            self.feed(b,B,group,estop=True)
            self.assertTrue(self.r.send(RESET))
            wait(lambda: self.r.sent)
            self.assertEqual(json.loads(b.recv(500)),RESET)
            sent = self.r.sent
            self.s.packet.emit(A,sample(A,1,hr=75,spo2=99))
            self.inject(sent-.1)
            self.inject(sent)
            for i in range(1,group*10+1):
                self.s.packet.emit(A,sample(A,i+1,hr=75,spo2=99))
                self.inject(sent+i/10,j1=5,estop=group==1 or i<5)
                self.assertTrue(self.r.locked)
            self.assertIn("未确认",self.notes[-1])
            self.assertFalse(self.r.send(RESET))
            self.inject(sent+group+.1,gripper=1)
            self.assertTrue(self.r.locked)
            print("B-08", self.results[-1], sent-.1, sent+group, self.notes[-1])
            self.inject(sent+group+.2)
            self.assertFalse(self.r.locked)
            self.feed(b,B,group+1)
            self.assertFalse(self.r.locked)

    def test_C05_and_target(self):
        b = self.start(B)
        self.feed(b,B,1)
        self.assertTrue(self.r.send(MOVE))
        wait(lambda: self.r.sent)
        t = self.r.sent
        self.inject(t+3.9)
        self.inject(t+4,j1=60)
        print("C-05",self.r.angles(t+4.05),self.r.angles(t+5))
        self.assertAlmostEqual(self.r.angles(t+4.05)[0],30,places=3)
        self.assertEqual(self.r.angles(t+5)[0],60)
        self.assertFalse(self.r.pending)
        self.assertFalse(any("未确认" in n for n in self.notes))


if __name__ == "__main__":
    unittest.main()
