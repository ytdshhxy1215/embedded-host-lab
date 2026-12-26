#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SQLite 嵌入式本地数据库封装模块
用于在上位机本地保存采集到的传感器遥测数据或报警日志
"""

import sqlite3
from contextlib import closing
from datetime import datetime


class DatabaseManager:
    def __init__(self, db_path: str = "embedded_data.db"):
        self.db_path = db_path
        self.init_db()

    def init_db(self):
        """初始化数据表（若不存在则自动创建）"""
        with closing(sqlite3.connect(self.db_path, timeout=0.1)) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS telemetry_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    seq INTEGER,
                    summary TEXT,
                    raw_json TEXT
                )
                """
            )
            conn.commit()

    def insert_record(self, topic: str, seq: int, summary: str, raw_json: str):
        """插入一条采集记录"""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        with closing(sqlite3.connect(self.db_path, timeout=0.1)) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO telemetry_records (created_at, topic, seq, summary, raw_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (now_str, topic, seq, summary, raw_json),
            )
            conn.commit()

    def fetch_recent(self, limit: int = 30) -> list[tuple]:
        """查询最近 N 条历史记录"""
        with closing(sqlite3.connect(self.db_path, timeout=0.1)) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, created_at, topic, seq, summary
                FROM telemetry_records
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            )
            return cursor.fetchall()
