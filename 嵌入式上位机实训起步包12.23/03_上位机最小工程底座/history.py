"""非阻塞遥测历史。"""
from PyQt6 import QtWidgets as W
import json
from PyQt6.QtCore import Qt


class History(W.QDialog):
    def __init__(self, window, db):
        super().__init__(window)
        self.db = db
        self.setWindowTitle("遥测历史")
        self.resize(900, 510)
        layout = W.QVBoxLayout(self)
        bar = W.QHBoxLayout()
        layout.addLayout(bar)
        self.source = W.QComboBox()
        for name, topic in [("全部来源", None), ("A 监护仪", "medical"), ("B 机械臂", "robot"),
                            ("系统与报警事件", "events"), ("演出记录", "scenes")]:
            self.source.addItem(name, topic)
        bar.addWidget(self.source)
        self.status = W.QLabel()
        bar.addWidget(self.status, 1)
        latest = W.QPushButton("最新十条")
        self.more = W.QPushButton("下一页")
        bar.addWidget(latest)
        bar.addWidget(self.more)
        self.table = W.QTableWidget(0, 5)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(W.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(W.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(W.QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 2)
        self.raw = W.QPlainTextEdit()
        self.raw.setReadOnly(True)
        layout.addWidget(self.raw, 1)
        self.source.currentIndexChanged.connect(lambda: self.load())
        latest.clicked.connect(lambda: self.load())
        self.more.clicked.connect(lambda: self.load(self.rows[-1][0]))
        self.table.currentCellChanged.connect(self.select)
        db.result.connect(self.receive)
        self.page_token = self.detail_token = None

    def load(self, before=None):
        self.more.setEnabled(False)
        self.status.setText("查询中…")
        self.events = self.source.currentData() in ("events", "scenes")
        self.table.setHorizontalHeaderLabels(["编号", "事件时间 UTC" if self.events else "本地写入时间", "来源", "序号", "事件" if self.events else "摘要"])
        self.table.setRowCount(0)
        self.raw.clear()
        self.detail_token = None
        # 每次查询生成一个独立标记。快速切换来源时，迟到的旧结果不能覆盖当前页。
        self.page_token = object()
        self.db.page(self.page_token, self.source.currentData(), before)

    def select(self, index, *_):
        if index >= 0:
            self.detail_token = object()
            self.raw.clear()
            # 列表只展示摘要，选中后才向数据库请求该条样本原文或演出快照。
            self.db.detail(self.detail_token, self.rows[index][0], self.events)

    def receive(self, token, rows, error):
        # 分页结果与选中行详情各自核对标记。只有当前请求的结果可以更新对应控件。
        if token is self.page_token:
            self.rows = rows[:10]
            self.status.setText(error or (f"本页 {len(self.rows)} 条" if rows else "暂无记录"))
            self.more.setEnabled(len(rows) > 10)
            self.table.setRowCount(len(self.rows))
            for i, row in enumerate(self.rows):
                for j, value in enumerate(row[:5]):
                    self.table.setItem(i, j, W.QTableWidgetItem(str(value)))
            self.table.resizeColumnsToContents()
            if rows:
                self.table.setCurrentCell(0, 0)
        elif token is self.detail_token:
            row = self.rows[self.table.currentRow()]
            raw = rows[0][0] if rows else None
            if self.events and rows:
                raw = f"演出 {raw or '—'}\n" + json.dumps(json.loads(rows[0][1]),ensure_ascii=False,indent=2)
            self.raw.setPlainText(error or f"会话 {row[5] or '未知'}    UTC {row[6] or '未知'}\n{raw or ''}")


def show_history(window, db):
    if getattr(window, "_history_dialog", None) is None:
        window._history_dialog = History(window, db)
    dialog = window._history_dialog
    dialog.load()
    dialog.show()
    dialog.raise_()
    return dialog
