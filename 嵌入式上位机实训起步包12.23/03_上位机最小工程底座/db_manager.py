"""串行 SQLite 写入与历史查询。连接只在执行线程中使用。"""
import json
import sqlite3
import time
from concurrent.futures import Future
from contextlib import closing
from datetime import datetime, timezone
from queue import Queue, Empty
from threading import Thread, RLock
from uuid import uuid4

from PyQt6.QtCore import QObject, pyqtSignal

SCHEMA = """
CREATE TABLE IF NOT EXISTS telemetry_records (
 id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
 topic TEXT NOT NULL, seq INTEGER, summary TEXT, raw_json TEXT);
CREATE TABLE IF NOT EXISTS sessions (
 session_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, topic TEXT NOT NULL,
 host TEXT, port INTEGER, started_utc TEXT NOT NULL, ended_utc TEXT, end_reason TEXT);
CREATE TABLE IF NOT EXISTS sample_context (
 record_id INTEGER PRIMARY KEY REFERENCES telemetry_records(id),
 session_id TEXT REFERENCES sessions(session_id), utc TEXT NOT NULL, mono_ns INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS events (
 event_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, session_id TEXT REFERENCES sessions(session_id),
 scene_id TEXT, topic TEXT, seq INTEGER, kind TEXT NOT NULL,
 utc TEXT NOT NULL, mono_ns INTEGER NOT NULL, payload_json TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS telemetry_topic ON telemetry_records(topic,id);
CREATE INDEX IF NOT EXISTS context_session ON sample_context(session_id,record_id);
CREATE INDEX IF NOT EXISTS event_run ON events(run_id,mono_ns);
CREATE INDEX IF NOT EXISTS event_scene ON events(scene_id,mono_ns);
"""


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class DatabaseManager(QObject):
    error = pyqtSignal(str)
    result = pyqtSignal(object, object, str)

    def __init__(self, db_path="embedded_data.db"):
        super().__init__()
        self.db_path = db_path
        self.sessions = {}
        self.run_id = str(uuid4())
        self.unsaved = 0
        self._lock = RLock()
        self._queue = Queue()
        self._closed = False
        self._ready = False
        self._pending_starts = {}
        self._thread = Thread(target=self._run, daemon=True)
        self._thread.start()
        self._submit("init", ())

    def _submit(self, kind, args, reply=None):
        with self._lock:
            if self._closed:
                raise RuntimeError("数据库已关闭")
            if self._queue.qsize() >= (896 if kind in ("sample", "query") else 1024):
                self._fail(kind, reply, "数据库队列已满")
                return False
            self._queue.put((kind, args, reply))
            return True

    def start_session(self, topic, host="127.0.0.1", port=None, *, session_id=None):
        with self._lock:
            if topic in self.sessions:
                self.end_session(topic, "重新连接")
            sid = session_id or str(uuid4())
            port = port or {"medical": 9001, "robot": 9002}.get(topic)
            if self._submit("start", (sid, self.run_id, topic, host, port, utc_now())):
                self.sessions[topic] = sid
                return sid

    def end_session(self, topic, reason):
        with self._lock:
            sid = self.sessions.pop(topic, None)
            if sid:
                self._submit("end", (utc_now(), reason, sid))

    def event(self, kind, topic=None, seq=None, scene_id=None, payload=None,
              *, mono_ns=None, utc=None, session_id=None):
        eid = str(uuid4())
        body = json.dumps({} if payload is None else payload, ensure_ascii=False)
        with self._lock:
            sid = session_id or self.sessions.get(topic)
            if self._submit("event", (eid, self.run_id, sid, scene_id, topic, seq,
                                      kind, utc or utc_now(), time.monotonic_ns() if mono_ns is None else mono_ns, body)):
                return eid

    def insert_record(self, topic, seq, summary, raw_json, *, utc=None, mono_ns=None):
        with self._lock:
            return self._submit("sample", (topic, seq, summary, raw_json,
                                self.sessions.get(topic), utc or utc_now(),
                                time.monotonic_ns() if mono_ns is None else mono_ns))

    def fetch_recent(self, limit=30):
        reply = Future()
        self._submit("query", ("SELECT id,created_at,topic,seq,summary FROM telemetry_records "
                               "ORDER BY id DESC LIMIT ?", (max(0, limit),)), reply)
        return reply.result()

    def page(self, token, topic=None, before=None):
        if topic in ("events", "scenes"):
            sql = """SELECT rowid, utc, coalesce(topic,'系统'), coalesce(seq,'—'), kind,
                     session_id,utc FROM events WHERE 1"""
            args = []
            if topic == "scenes":
                sql += " AND scene_id IS NOT NULL"
            if before is not None:
                sql += " AND rowid<?"
                args.append(before)
            self._submit("query", (sql + " ORDER BY rowid DESC LIMIT 11", args), token)
            return
        sql = """SELECT t.id,t.created_at,t.topic,t.seq,t.summary,c.session_id,c.utc
                 FROM telemetry_records t LEFT JOIN sample_context c ON c.record_id=t.id WHERE 1"""
        args = []
        if topic:
            sql += " AND t.topic=?"
            args.append(topic)
        if before is not None:
            sql += " AND t.id<?"
            args.append(before)
        self._submit("query", (sql + " ORDER BY t.id DESC LIMIT 11", args), token)

    def detail(self, token, record_id, event=False):
        if event:
            self._submit("query", ("SELECT scene_id, payload_json FROM events WHERE rowid=?", (record_id,)), token)
            return
        self._submit("query", ("SELECT raw_json FROM telemetry_records WHERE id=?", (record_id,)), token)

    def close(self):
        with self._lock:
            if not self._closed:
                for topic in list(self.sessions):
                    self.end_session(topic, "退出")
                self._closed = True
                self._queue.put(None)
        self._thread.join()
        return self.unsaved

    def _fail(self, kind, reply, message):
        if kind == "query":
            if isinstance(reply, Future):
                reply.set_exception(sqlite3.OperationalError(message))
            else:
                self.result.emit(reply, [], message)
        elif kind != "init":
            with self._lock:
                self.unsaved += 1
            message = f"累计未保存 {self.unsaved} 条 · {message}"
        self.error.emit(message)

    def _run(self):
        while True:
            first = self._queue.get()
            if first is None:
                return
            batch = [first]
            deadline = time.monotonic() + .1
            while len(batch) < 32 and batch[-1][0] == "sample":
                try:
                    item = self._queue.get(timeout=max(0, deadline - time.monotonic()))
                except Empty:
                    break
                if item is None:
                    self._queue.put(None)
                    break
                batch.append(item)
            if len(batch) > 1 and batch[-1][0] != "sample":
                tail = batch.pop()
                self._execute(batch)
                self._execute([tail])
            else:
                self._execute(batch)

    def _execute(self, batch):
        for attempt in range(3):
            try:
                with closing(sqlite3.connect(self.db_path, timeout=.1)) as conn, conn:
                    conn.execute("PRAGMA foreign_keys=ON")
                    if not self._ready:
                        conn.executescript(SCHEMA)
                        self._ready = True
                    # 会话首次落库遇锁时，恢复后的第一笔写入先补齐外键。
                    recover = bool(self._pending_starts) and batch[0][0] != "query"
                    if recover:
                        conn.executemany("INSERT OR IGNORE INTO sessions VALUES(?,?,?,?,?,?,NULL,NULL)",
                                         self._pending_starts.values())
                    for kind, args, reply in batch:
                        if kind == "query":
                            rows = conn.execute(*args).fetchall()
                            if isinstance(reply, Future):
                                reply.set_result(rows)
                            else:
                                self.result.emit(reply, rows, "")
                        elif kind == "start":
                            conn.execute("INSERT INTO sessions VALUES(?,?,?,?,?,?,NULL,NULL)", args)
                        elif kind == "end":
                            conn.execute("UPDATE sessions SET ended_utc=?,end_reason=? WHERE session_id=?", args)
                        elif kind == "event":
                            conn.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?)", args)
                        elif kind == "sample":
                            now = datetime.now().isoformat(" ", timespec="milliseconds")
                            cursor = conn.execute(
                                "INSERT INTO telemetry_records(created_at,topic,seq,summary,raw_json) VALUES(?,?,?,?,?)",
                                (now, *args[:4]))
                            conn.execute("INSERT INTO sample_context VALUES(?,?,?,?)",
                                         (cursor.lastrowid, *args[4:]))
                if recover:
                    with self._lock:
                        self.unsaved -= len(self._pending_starts)
                    self._pending_starts.clear()
                return
            except (sqlite3.Error, OverflowError, ValueError, TypeError) as exc:
                if attempt < 2 and "locked" in str(exc).lower():
                    continue
                for kind, args, reply in batch:
                    if kind == "start":
                        self._pending_starts[args[0]] = args
                    elif kind == "end":
                        self._pending_starts.pop(args[-1], None)
                    self._fail(kind, reply, str(exc))
                return
