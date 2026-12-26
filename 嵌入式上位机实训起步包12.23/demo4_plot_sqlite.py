import math
import random
import sqlite3
import sys
from collections import deque
from datetime import datetime
from pathlib import Path

import pyqtgraph as pg
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

# 数据库固定建在当前脚本同一目录下，避免运行目录不同找不到文件
DB_PATH = Path(__file__).resolve().parent / "demo_sensor.db"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("阶段 4：实时曲线、阈值报警与 SQLite 入库")
        self.resize(740, 500)

        # 1. 初始化 SQLite 数据库（不存在会自动创建 demo_sensor.db 和表）
        self.conn = sqlite3.connect(str(DB_PATH))
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sensor_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                hr INTEGER NOT NULL,
                is_alarm INTEGER NOT NULL
            )
            """
        )
        self.conn.commit()

        # 2. 滚动缓存（最多保留最近 100 个点）与降频计数器
        self.hr_buffer = deque(maxlen=100)
        self.tick_count = 0
        self.saved_count = 0
        self.threshold = 100

        # 3. 界面布局
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        # 顶部实时心率与报警文字
        self.alarm_label = QLabel("等待启动... 当前报警阈值：100 bpm")
        self.alarm_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.alarm_label.setStyleSheet("font-size: 16px; font-weight: bold; padding: 6px;")
        layout.addWidget(self.alarm_label)

        # pyqtgraph 实时曲线画板 + 红色阈值虚线
        self.plot_widget = pg.PlotWidget(title="实时心率滚动曲线（最近 100 点）")
        self.plot_widget.setBackground("w")
        self.plot_widget.showGrid(x=True, y=True, alpha=0.3)
        self.plot_widget.setYRange(50, 140)
        self.plot_widget.setLabel("left", "心率 (bpm)")
        self.curve = self.plot_widget.plot(pen=pg.mkPen("#1a73e8", width=2))
        self.threshold_line = pg.InfiniteLine(
            pos=self.threshold,
            angle=0,
            pen=pg.mkPen("#d93025", width=1.5, style=Qt.PenStyle.DashLine),
        )
        self.plot_widget.addItem(self.threshold_line)
        layout.addWidget(self.plot_widget, stretch=1)

        # 实时心率进度条
        self.hr_bar = QProgressBar()
        self.hr_bar.setRange(50, 140)
        self.hr_bar.setValue(75)
        self.hr_bar.setFormat("%v bpm")
        layout.addWidget(self.hr_bar)

        # 阈值滑块联动行
        slider_row = QHBoxLayout()
        slider_row.addWidget(QLabel("报警阈值调节："))
        self.threshold_slider = QSlider(Qt.Orientation.Horizontal)
        self.threshold_slider.setRange(70, 130)
        self.threshold_slider.setValue(self.threshold)
        self.threshold_val_lbl = QLabel(f"{self.threshold} bpm")
        slider_row.addWidget(self.threshold_slider, stretch=1)
        slider_row.addWidget(self.threshold_val_lbl)
        layout.addLayout(slider_row)

        # 底部控制按钮
        btn_row = QHBoxLayout()
        self.btn_start = QPushButton("启动采集")
        self.btn_stop = QPushButton("停止")
        self.btn_query = QPushButton("回查最近 5 条记录")
        self.btn_stop.setEnabled(False)
        btn_row.addWidget(self.btn_start)
        btn_row.addWidget(self.btn_stop)
        btn_row.addStretch()
        btn_row.addWidget(self.btn_query)
        layout.addLayout(btn_row)

        # 4. 定时器：每 150ms 生成一个模拟心率点（正弦波动 + 少量噪声）
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.on_tick)

        # 5. 信号连接
        self.threshold_slider.valueChanged.connect(self.on_threshold_changed)
        self.btn_start.clicked.connect(self.start_stream)
        self.btn_stop.clicked.connect(self.stop_stream)
        self.btn_query.clicked.connect(self.query_recent)
        self.statusBar().showMessage(f"数据库路径：{DB_PATH}")

    def start_stream(self):
        self.timer.start(150)
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)

    def stop_stream(self):
        self.timer.stop()
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)

    def on_threshold_changed(self, value: int):
        self.threshold = value
        self.threshold_val_lbl.setText(f"{value} bpm")
        # 同步移动曲线图上的红色阈值虚线
        self.threshold_line.setPos(value)

    def on_tick(self):
        self.tick_count += 1
        # 生成 68 ~ 122 bpm 之间起伏的心率模拟值
        hr = int(95 + 24 * math.sin(self.tick_count * 0.18) + random.randint(-3, 3))
        hr = max(50, min(140, hr))

        # 1. 更新曲线（deque 自动挤掉超过 100 的老数据）
        self.hr_buffer.append(hr)
        self.curve.setData(list(self.hr_buffer))

        # 2. 联动进度条与红字报警
        self.hr_bar.setValue(hr)
        is_alarm = 1 if hr > self.threshold else 0
        if is_alarm:
            self.alarm_label.setText(f"⚠ 超阈报警！心率 {hr} bpm > 阈值 {self.threshold} bpm")
            self.alarm_label.setStyleSheet(
                "color: #d93025; font-size: 16px; font-weight: bold; padding: 6px;"
            )
            self.hr_bar.setStyleSheet("QProgressBar::chunk { background-color: #d93025; }")
        else:
            self.alarm_label.setText(f"正常监测：心率 {hr} bpm（阈值 {self.threshold} bpm）")
            self.alarm_label.setStyleSheet(
                "color: #137333; font-size: 16px; font-weight: bold; padding: 6px;"
            )
            self.hr_bar.setStyleSheet("QProgressBar::chunk { background-color: #1a73e8; }")

        # 3. 降频写入 SQLite：每 10 帧（约 1.5 秒）入库 1 条
        if self.tick_count % 10 == 0:
            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self.conn.execute(
                "INSERT INTO sensor_log (ts, hr, is_alarm) VALUES (?, ?, ?)",
                (ts, hr, is_alarm),
            )
            self.conn.commit()
            self.saved_count += 1
            self.statusBar().showMessage(f"本次已降频入库 {self.saved_count} 条 | {DB_PATH.name}")

    def query_recent(self):
        rows = self.conn.execute(
            "SELECT id, ts, hr, is_alarm FROM sensor_log ORDER BY id DESC LIMIT 5"
        ).fetchall()
        if not rows:
            QMessageBox.information(self, "数据库查询结果", "暂无记录，请先启动采集等待至少 1.5 秒。")
            return
        lines = [
            f"#{rid} | {ts} | HR={hr} bpm | {'报警' if alarm else '正常'}"
            for rid, ts, hr, alarm in rows
        ]
        QMessageBox.information(self, "最近 5 条入库记录", "\n".join(lines))

    def closeEvent(self, event):
        self.timer.stop()
        self.conn.close()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    # PyQt6 红线：主事件循环必须是 app.exec()
    sys.exit(app.exec())