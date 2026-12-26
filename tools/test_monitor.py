"""运行 python -B tools/test_monitor.py -v，无需 Qt、网络或真实时钟。"""

from pathlib import Path
import sys
import unittest

BASE = Path(__file__).resolve().parents[1] / "嵌入式上位机实训起步包12.23"
sys.path.insert(0, str(BASE / "03_上位机最小工程底座"))
from monitor import Monitor


class MonitorTest(unittest.TestCase):
    def setUp(self):
        self.m = Monitor()
        self.seq = 0

    def send(self, t, hr=116, spo2=98):
        self.seq += 1
        frame = dict(type="medical", seq=self.seq, hr=hr, spo2=spo2,
                     temp=38.3, ecg=0.1, ts=t + (-1) ** self.seq * 3600)
        return self.m.feed(frame, t)

    def normal(self, t):
        return self.send(t, 115, 93)

    def enable(self):
        self.normal(0)
        self.normal(1)
        self.assertTrue(self.m.arm())

    def test_initial_normal_and_unarmed_alarm(self):
        self.assertFalse(self.m.arm())
        for t in range(6):
            self.assertEqual(self.normal(t), [])
        self.assertEqual(self.send(6, 116, 92), ["alarm_open"])
        for t in range(7, 11):
            self.assertEqual(self.send(t), [])
        self.assertEqual(self.m.count, 0)
        self.assertEqual(self.normal(11), [])
        self.assertFalse(self.m.alarm)
        self.assertTrue(self.m.opened)
        self.assertEqual(self.normal(12), ["alarm_close"])
        self.assertEqual(self.normal(13), [])
        self.assertTrue(self.m.arm())

    def test_duration_switch_metric_and_ignore_remote_clock(self):
        self.enable()
        self.assertEqual(self.send(2), ["alarm_open"])
        self.assertEqual(self.send(3, 115, 92), [])
        self.assertEqual(self.send(4.999), [])
        self.assertEqual(self.m.duration, 2.999)
        self.assertEqual(self.send(5), ["trigger_duration"])
        self.assertFalse(self.m.armed)
        for t in range(6, 33):
            self.assertEqual(self.send(t), [])
        self.assertFalse(self.m.arm())
        self.assertEqual(self.m.count, 1)

    def test_short_normal_breaks_duration_only(self):
        self.enable()
        self.send(2)
        self.normal(4)
        self.assertEqual(self.m.duration, 0)
        self.assertEqual(self.send(4.999), [])
        self.assertEqual(self.m.normal_for, 0)
        self.assertEqual(self.send(6), [])
        self.assertEqual(self.send(7.998), [])
        self.assertEqual(self.send(7.999), ["trigger_duration"])
        self.assertEqual(self.m.count, 1)

    def short_episode(self, t):
        self.assertEqual(self.send(t), ["alarm_open"])
        self.assertEqual(self.normal(t + 0.5), [])
        self.assertEqual(self.normal(t + 1.5), ["alarm_close"])

    def test_count_then_manual_rearm(self):
        self.enable()
        self.short_episode(2)
        self.assertFalse(self.m.arm())
        self.assertEqual(self.m.count, 1)
        self.short_episode(3.6)
        self.assertEqual(self.send(5.2), ["alarm_open", "trigger_count"])
        self.assertEqual(self.m.duration, 0)
        self.assertFalse(self.m.armed)
        self.normal(6)
        self.assertEqual(self.normal(6.999), [])
        self.assertFalse(self.m.arm())
        self.assertEqual(self.m.count, 3)
        self.assertEqual(self.normal(7), ["alarm_close"])
        self.assertTrue(self.m.arm())
        self.assertEqual(self.m.count, 0)

    def test_window_open_left(self):
        for t, expected in [(61.999, 3), (62, 2)]:
            with self.subTest(t=t):
                self.m = Monitor()
                self.enable()
                self.short_episode(2)
                for s in range(4, 32):
                    self.normal(s)
                self.short_episode(32)
                for s in range(34, 62):
                    self.normal(s)
                result = self.send(t)
                self.assertEqual(self.m.count, expected)
                self.assertEqual("trigger_count" in result, expected == 3)

    def test_duplicate_reordered_and_skipped_frames(self):
        self.enable()
        self.send(2)
        self.send(4)
        for seq in (self.seq, self.seq - 1):
            self.assertEqual(self.m.feed(dict(seq=seq, hr=70, spo2=98), 4.8), [])
        self.assertEqual(self.m.duration, 2)
        self.seq += 1
        self.assertEqual(self.send(5), ["seq_gap"])
        self.assertEqual(self.m.duration, 0)
        self.assertEqual(self.m.count, 1)
        self.assertEqual(self.send(7), [])
        self.assertEqual(self.send(8), ["trigger_duration"])
        self.normal(9)
        self.seq += 1
        self.assertEqual(self.normal(10), ["seq_gap"])
        self.assertFalse(self.m.arm())
        self.assertEqual(self.normal(11), ["alarm_close"])

    def test_a_interruption_new_session(self):
        self.enable()
        self.send(2)
        self.assertEqual(self.m.interrupt(), ["alarm_interrupted"])
        self.assertEqual(self.m.interrupt(), [])
        self.assertFalse(self.m.opened or self.m.armed or self.m.alarm)
        self.assertEqual(self.m.count, 1)
        self.seq = 0
        self.assertEqual(self.normal(10), [])
        self.assertFalse(self.m.arm())
        self.normal(11)
        self.assertTrue(self.m.arm())
        self.assertEqual(self.m.count, 0)

    def test_disarm_preserves_independent_alarm(self):
        self.enable()
        self.send(2)
        self.send(4.9)
        self.m.disarm()
        self.assertEqual(self.send(5.1), [])
        self.assertEqual(self.m.duration, 3.1)
        self.assertTrue(self.m.opened)
        self.normal(6)
        self.assertEqual(self.normal(7), ["alarm_close"])
        for s in range(8, 65):
            self.normal(s)
        self.assertEqual(self.m.count, 1)
        self.assertFalse(self.m.armed)

    def test_only_next_sample_can_trigger(self):
        self.enable()
        self.send(2)
        self.send(4)
        self.assertEqual(self.send(4.9), [])
        self.assertEqual(self.m.duration, 2.9)
        self.assertEqual(self.send(5.1), ["trigger_duration"])


if __name__ == "__main__":
    unittest.main()
