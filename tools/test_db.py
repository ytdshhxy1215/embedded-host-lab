"""SQLite 与历史 UI 隔离测试。仅构造已通过上游筛选的采样与事件。"""
import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtTest import QTest

sys.path.insert(0, str(next(Path(__file__).resolve().parents[1].glob("嵌*/03_*"))))
from db_manager import DatabaseManager
from history import show_history


class TestDB(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = str(Path(tmp.name) / "test.db")

    def start(self):
        self.db = DatabaseManager(self.path)
        self.addCleanup(self.db.close)
        return self.db

    def sql(self, query):
        with closing(sqlite3.connect(self.path)) as conn:
            return conn.execute(query).fetchall()

    def wait(self, predicate):
        for _ in range(200):
            QTest.qWait(10)
            if predicate():
                return
        self.fail("等待异步结果超时")

    def test_context_events(self):
        db = self.start()
        a = db.start_session("medical")
        b = db.start_session("robot")
        db.event("alarm_enter", "medical", 3, payload={"value": 130})
        self.assertEqual(db.fetch_recent(), [])
        db.event("alarm_exit", "medical", 9)
        for scene, end in [("one", "scene_finish"), ("two", "scene_abort")]:
            db.event("scene_start", "medical", 3, scene, {"a": a, "b": b, "threshold": 120})
            db.event(end, "robot", 8, scene, {"reason": end})
        for seq in range(10, 101, 10):
            for topic in db.sessions:
                if (topic, seq) != ("medical", 50):
                    db.insert_record(topic, seq, "", "{}", mono_ns=2**48)
        db.end_session("medical", "断开")
        self.assertNotEqual(db.start_session("medical"), a)
        self.assertEqual(db.close(), 0)
        self.assertEqual(self.sql("PRAGMA foreign_key_check"), [])
        self.assertEqual(self.sql("""SELECT topic,count(*) FROM telemetry_records t
          JOIN sample_context c ON t.id=c.record_id WHERE mono_ns=281474976710656
          GROUP BY topic ORDER BY topic"""), [("medical", 9), ("robot", 10)])
        self.assertEqual(self.sql("SELECT count(*) FROM sessions WHERE ended_utc IS NULL"), [(0,)])
        self.assertEqual(self.sql("SELECT count(*) FROM events"), [(6,)])
        self.assertEqual(self.sql("""SELECT scene_id FROM events WHERE scene_id IS NOT NULL
          GROUP BY scene_id HAVING SUM(kind='scene_start')<>1
          OR SUM(kind IN ('scene_finish','scene_abort'))<>1"""), [])
        self.assertRegex(self.sql("SELECT utc FROM events")[0][0], r"T\d\d:\d\d:\d\d\.\d{3}Z$")

    def test_history(self):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.executescript("""CREATE TABLE telemetry_records(id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,topic TEXT NOT NULL,seq INTEGER,summary TEXT,raw_json TEXT);
                INSERT INTO telemetry_records VALUES(1,'old','medical',0,'旧','旧原文');""")
        db = self.start()
        for topic in ("medical", "robot"):
            db.start_session(topic)
            for seq in range(10, 101, 10):
                db.insert_record(topic, seq, "样本", f"{topic}-{seq}")
        self.assertEqual(db.close(), 0)
        db = self.start()
        window = QWidget()
        self.addCleanup(window.close)
        dlg = show_history(window, db)
        self.wait(lambda: "robot-100" in dlg.raw.toPlainText())
        self.assertEqual(dlg.table.rowCount(), 10)
        dlg.source.setCurrentIndex(1)
        dlg.source.setCurrentIndex(2)
        dlg.source.setCurrentIndex(1)
        self.wait(lambda: "medical-100" in dlg.raw.toPlainText())
        dlg.more.click()
        self.wait(lambda: "旧原文" in dlg.raw.toPlainText())
        self.assertIn("未知", dlg.raw.toPlainText())
        self.assertEqual(dlg.rows, [(1, "old", "medical", 0, "旧", None, None)])

    def test_empty_and_session_recovery(self):
        db = self.start()
        window = QWidget()
        self.addCleanup(window.close)
        dlg = show_history(window, db)
        self.wait(lambda: dlg.status.text() == "暂无记录")
        errors = []
        db.error.connect(errors.append)
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("BEGIN IMMEDIATE")
            sid = db.start_session("robot")
            self.wait(lambda: errors)
        db.insert_record("robot", 10, "", "{}")
        self.assertEqual(db.close(), 0)
        self.assertEqual(self.sql("SELECT session_id FROM sample_context"), [(sid,)])

    def test_recovery(self):
        db = self.start()
        db.start_session("medical")
        self.assertEqual(db.fetch_recent(), [])
        errors = []
        db.error.connect(errors.append)
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("BEGIN IMMEDIATE")
            db.insert_record("medical", 10, "", "{}")
            self.wait(lambda: errors)
            self.assertIn("未保存", errors[0])
        for seq in (20, 30):
            db.insert_record("medical", seq, "", "{}")
        self.assertEqual([r[3] for r in db.fetch_recent(10)], [30, 20])
        self.assertEqual(db.close(), 1)


if __name__ == "__main__":
    unittest.main()
