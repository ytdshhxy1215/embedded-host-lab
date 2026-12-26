#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
《嵌入式系统开发综合实践》上位机最小可运行工程底座 (PyQt6)
已修复：
1. sig_disconnect / sig_send_cmd 改用 DirectConnection，避免被接收循环阻塞；
2. 数据库路径固定在当前脚本同目录；
3. 连接期间锁定课题/IP/端口控件，并延长 closeEvent 等待时间至 2500ms。
"""

import json
import sys
from pathlib import Path
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from db_manager import DatabaseManager
from tcp_worker import TcpClientWorker

DB_PATH = Path(__file__).resolve().parent / "embedded_data.db"


class MainWindow(QMainWindow):
    sig_connect = pyqtSignal(str, int)
    sig_disconnect = pyqtSignal()
    sig_send_cmd = pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("嵌入式上位机开发底座 - PyQt6")
        self.resize(860, 560)

        self.db = DatabaseManager(str(DB_PATH))
        self.is_connected = False

        self._init_ui()
        self._init_worker_thread()

    def _init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)

        # 1. 顶部通信连接配置区
        conn_group = QGroupBox("1. 下位机通信连接配置")
        conn_layout = QHBoxLayout(conn_group)

        self.topic_combo = QComboBox()
        self.topic_combo.addItems([
            "选题A：生理信号监测 (默认端口 9001)",
            "选题B：机器人遥操作控制 (默认端口 9002)",
        ])
        self.topic_combo.currentIndexChanged.connect(self._on_topic_changed)

        self.ip_edit = QLineEdit("127.0.0.1")
        self.ip_edit.setFixedWidth(120)

        self.port_edit = QLineEdit("9001")
        self.port_edit.setFixedWidth(70)

        self.btn_connect = QPushButton("连接下位机")
        self.btn_connect.clicked.connect(self._toggle_connection)

        self.lbl_status = QLabel("状态：未连接")
        self.lbl_status.setStyleSheet("color: #d9534f; font-weight: bold;")

        conn_layout.addWidget(QLabel("实训课题:"))
        conn_layout.addWidget(self.topic_combo)
        conn_layout.addWidget(QLabel("IP:"))
        conn_layout.addWidget(self.ip_edit)
        conn_layout.addWidget(QLabel("端口:"))
        conn_layout.addWidget(self.port_edit)
        conn_layout.addWidget(self.btn_connect)
        conn_layout.addWidget(self.lbl_status)
        conn_layout.addStretch()
        main_layout.addWidget(conn_group)

        # 2. 核心指标看板区
        kpi_group = QGroupBox("2. 核心遥测参数实时看板（TODO：可替换为 PyQtGraph 波形图与仪表盘）")
        kpi_layout = QHBoxLayout(kpi_group)
        self.lbl_kpi = QLabel("等待接收下位机数据...")
        self.lbl_kpi.setStyleSheet("font-size: 16px; padding: 12px; background: #f4f6f9; border-radius: 6px;")
        self.lbl_kpi.setAlignment(Qt.AlignmentFlag.AlignCenter)
        kpi_layout.addWidget(self.lbl_kpi)
        main_layout.addWidget(kpi_group)

        # 3. 交互控制与数据库测试区
        ctrl_group = QGroupBox("3. 指令下发与本地数据库测试")
        ctrl_layout = QHBoxLayout(ctrl_group)

        self.btn_test_cmd = QPushButton("发送测试指令 (选题A调频 / 选题B运动)")
        self.btn_test_cmd.clicked.connect(self._send_demo_command)

        self.btn_estop = QPushButton("紧急停止 / 触发测试")
        self.btn_estop.clicked.connect(lambda: self.sig_send_cmd.emit({"cmd": "estop"}))

        self.btn_query_db = QPushButton("查询最近 10 条 SQLite 记录")
        self.btn_query_db.clicked.connect(self._show_recent_db)

        ctrl_layout.addWidget(self.btn_test_cmd)
        ctrl_layout.addWidget(self.btn_estop)
        ctrl_layout.addWidget(self.btn_query_db)
        ctrl_layout.addStretch()
        main_layout.addWidget(ctrl_group)

        # 4. 原始报文与日志监视窗
        log_group = QGroupBox("4. 实时数据帧与系统运行日志")
        log_layout = QVBoxLayout(log_group)
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        log_layout.addWidget(self.log_text)
        main_layout.addWidget(log_group)

    def _init_worker_thread(self):
        """初始化后台网络线程并绑定信号槽"""
        self.net_thread = QThread(self)
        self.worker = TcpClientWorker()
        self.worker.moveToThread(self.net_thread)

        # 主线程 -> 子线程：connect 走默认队列异步启动接收循环；
        # disconnect / send_cmd 必须走 DirectConnection，否则会被 recv 循环堵死！
        self.sig_connect.connect(self.worker.connect_to_server)
        self.sig_disconnect.connect(
            self.worker.disconnect_from_server, Qt.ConnectionType.DirectConnection
        )
        self.sig_send_cmd.connect(
            self.worker.send_command, Qt.ConnectionType.DirectConnection
        )

        # 子线程 -> 主线程：安全更新 UI
        self.worker.connected_changed.connect(self._on_connected_changed)
        self.worker.packet_received.connect(self._on_packet_received)
        self.worker.error_occurred.connect(self._append_log)

        self.net_thread.start()

    def _on_topic_changed(self, index: int):
        self.port_edit.setText("9001" if index == 0 else "9002")

    def _toggle_connection(self):
        if not self.is_connected:
            host = self.ip_edit.text().strip()
            try:
                port = int(self.port_edit.text().strip())
            except ValueError:
                QMessageBox.warning(self, "参数错误", "端口号必须为整数！")
                return
            self.btn_connect.setEnabled(False)
            self.sig_connect.emit(host, port)
        else:
            self.sig_disconnect.emit()

    def _on_connected_changed(self, connected: bool, msg: str):
        self.is_connected = connected
        self.btn_connect.setEnabled(True)
        self.btn_connect.setText("断开连接" if connected else "连接下位机")
        self.topic_combo.setEnabled(not connected)
        self.ip_edit.setEnabled(not connected)
        self.port_edit.setEnabled(not connected)
        self.lbl_status.setText(f"状态：{msg}")
        color = "#28a745" if connected else "#d9534f"
        self.lbl_status.setStyleSheet(f"color: {color}; font-weight: bold;")
        self._append_log(f"[系统] {msg}")

    def _on_packet_received(self, data: dict):
        """处理子线程发来的结构化数据包（核心业务逻辑扩展入口）"""
        topic = data.get("type", "unknown")
        seq = data.get("seq", 0)

        if topic == "medical":
            hr = data.get("hr", 0)
            spo2 = data.get("spo2", 0)
            temp = data.get("temp", 0.0)
            ecg = data.get("ecg", 0.0)
            summary = f"心率: {hr} bpm | 血氧: {spo2}% | 体温: {temp}℃ | ECG: {ecg}"
            self.lbl_kpi.setText(summary)

            # TODO [学生扩展2 - 选题A]:
            # 1) 判断 hr > 115 或 spo2 < 93 时触发界面红色高亮报警与日志提示；
            # 2) 将 ecg 数值追加到 PyQtGraph 实时滚动波形曲线中。

        elif topic == "robot":
            j1, j2, j3 = data.get("j1", 0), data.get("j2", 0), data.get("j3", 0)
            forces = data.get("force_sensors", [])
            estop = "【急停锁定】" if data.get("estop") else "正常"
            summary = f"状态: {estop} | 关节角: ({j1}°, {j2}°, {j3}°) | 触觉力: {forces} N"
            self.lbl_kpi.setText(summary)

            # TODO [学生扩展2 - 选题B]:
            # 1) 添加 QSlider 滑块控件，拖动时实时下发 move_joints 目标角度指令；
            # 2) 用进度条或数字表展示三路触觉传感器压力分布。
        else:
            summary = str(data)

        if seq % 10 == 0:
            self.db.insert_record(topic, seq, summary, json.dumps(data, ensure_ascii=False))

        if self.log_text.document().blockCount() > 150:
            self.log_text.clear()
        self._append_log(f"[帧 #{seq}] {summary}")

    def _send_demo_command(self):
        if self.topic_combo.currentIndex() == 0:
            self.sig_send_cmd.emit({"cmd": "set_rate", "hz": 15})
            self._append_log("[下行指令] 请求将采样率调整为 15 Hz")
        else:
            self.sig_send_cmd.emit({"cmd": "move_joints", "j1": 35.0, "j2": -20.0, "j3": 45.0, "gripper": 1})
            self._append_log("[下行指令] 请求机械臂运动至 (35, -20, 45) 并闭合夹爪")

    def _show_recent_db(self):
        rows = self.db.fetch_recent(10)
        self._append_log("------ 最近 10 条 SQLite 数据库记录 ------")
        for r in rows:
            self._append_log(f"ID={r[0]} | 时间={r[1]} | 课题={r[2]} | 帧号={r[3]} | 摘要={r[4]}")

    def _append_log(self, text: str):
        self.log_text.append(text)

    def closeEvent(self, event):
        """安全关闭窗口：先停止后台网络线程再退出"""
        self.sig_disconnect.emit()
        self.net_thread.quit()
        self.net_thread.wait(2500)
        event.accept()


def main():
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()