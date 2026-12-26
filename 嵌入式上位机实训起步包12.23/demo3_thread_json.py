import json
import sys
import threading
from PyQt6.QtCore import QObject, Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

# 顶部提示条的三种样式
BANNER_IDLE_STYLE = (
    "background-color: #e8eaed; color: #202124; "
    "padding: 12px; border-radius: 6px; font-size: 16px; font-weight: bold;"
)
BANNER_NORMAL_STYLE = (
    "background-color: #e6f4ea; color: #137333; "
    "padding: 12px; border-radius: 6px; font-size: 16px; font-weight: bold;"
)
BANNER_ALARM_STYLE = (
    "background-color: #d93025; color: white; "
    "padding: 12px; border-radius: 6px; font-size: 16px; font-weight: bold;"
)

# 模拟网络流里的“半包”与“粘包”碎片（每条完整 JSON 结尾带 \n）
DEMO_CHUNKS = [
    # 1. 半包：只到了前半截，没有 \n
    '{"hr": 76, "spo',
    # 2. 补齐上一条 + 一条完整包 + 下一条半包（典型“粘包 + 半包”）
    '2": 98}\n{"hr": 84, "spo2": 97}\n{"hr": 106, ',
    # 3. 补齐半包（hr=106 > 100，触发顶部变红）
    '"spo2": 96}\n',
    # 4. 粘包：两包挤在一起（连续报警，方便肉眼看清红条）
    '{"hr": 108, "spo2": 95}\n{"hr": 112, "spo2": 94}\n',
    # 5. 正常心率包（恢复绿色）
    '{"hr": 79, "spo2": 98}\n',
]


class StreamWorker(QObject):
    """后台工作对象：模拟接收网络碎片并执行 \\n 分帧拆包"""

    # 3 个信号负责把后台结果安全传回前台 UI
    raw_chunk = pyqtSignal(str)       # 原始碎片（含 \n）
    packet_parsed = pyqtSignal(dict)  # 解析成功的完整 JSON 字典
    log_message = pyqtSignal(str)     # 状态/告警提示文字
    finished = pyqtSignal()           # 结束通知

    def __init__(self):
        super().__init__()
        self._stop_event = threading.Event()
        self.buffer = ""

    def stop(self):
        # 通知循环立刻醒来并退出
        self._stop_event.set()

    def run(self):
        idx = 0
        while not self._stop_event.is_set():
            chunk = DEMO_CHUNKS[idx % len(DEMO_CHUNKS)]
            idx += 1

            # 发射原始碎片，方便在界面上直观看到半包/粘包
            self.raw_chunk.emit(chunk)

            # ===== 核心考点 1：基于 \n 的分帧拆包逻辑（录屏重点指这里）=====
            self.buffer += chunk
            while "\n" in self.buffer:
                line, self.buffer = self.buffer.split("\n", 1)
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    self.packet_parsed.emit(data)
                except json.JSONDecodeError:
                    self.log_message.emit(f"[解析失败] 脏数据已丢弃：{line}")

            if self.buffer:
                self.log_message.emit(f"[缓存等待] 收到半包，暂存：{self.buffer}")

            # 间隔 0.9 秒模拟下一批数据；如果点了停止，wait() 会瞬间返回不卡顿
            self._stop_event.wait(0.9)

        self.finished.emit()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("阶段 3：QThread 多线程与 JSON 分帧拆包演示")
        self.resize(700, 460)

        self.thread = None
        self.worker = None
        self._streaming = False

        # 中央底板与主布局
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        # 顶部状态/报警横幅（hr > 100 时变红）
        self.top_banner = QLabel("已停止：点击“启动数据流”开始演示")
        self.top_banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.top_banner.setStyleSheet(BANNER_IDLE_STYLE)
        main_layout.addWidget(self.top_banner)

        # 左右分栏：左边看原始碎片，右边看拆包后的完整 JSON
        log_row = QHBoxLayout()

        left_col = QVBoxLayout()
        left_col.addWidget(QLabel("原始收到的碎片（用 \\n 标出换行符）："))
        self.raw_log = QPlainTextEdit()
        self.raw_log.setReadOnly(True)
        self.raw_log.setMaximumBlockCount(120)
        left_col.addWidget(self.raw_log)

        right_col = QVBoxLayout()
        right_col.addWidget(QLabel("拆包解析后的完整数据（hr / spo2）："))
        self.parsed_log = QPlainTextEdit()
        self.parsed_log.setReadOnly(True)
        self.parsed_log.setMaximumBlockCount(120)
        right_col.addWidget(self.parsed_log)

        log_row.addLayout(left_col, stretch=1)
        log_row.addLayout(right_col, stretch=1)
        main_layout.addLayout(log_row, stretch=1)

        # 底部控制按钮
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.btn_start = QPushButton("启动数据流")
        self.btn_stop = QPushButton("停止")
        self.btn_clear = QPushButton("清空日志")
        self.btn_stop.setEnabled(False)
        btn_row.addWidget(self.btn_start)
        btn_row.addWidget(self.btn_stop)
        btn_row.addWidget(self.btn_clear)
        btn_row.addStretch()
        main_layout.addLayout(btn_row)

        self.btn_start.clicked.connect(self.start_stream)
        self.btn_stop.clicked.connect(self.stop_stream)
        self.btn_clear.clicked.connect(self.clear_logs)
        self.statusBar().showMessage("就绪")

    def start_stream(self):
        if self.thread is not None:
            return

        self._streaming = True
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.top_banner.setText("运行中：等待完整 JSON 数据包...")
        self.top_banner.setStyleSheet(BANNER_NORMAL_STYLE)
        self.statusBar().showMessage("后台线程运行中，试着拖动窗口感受不卡顿")

        # 1. 创建线程与工作对象，并用 moveToThread 把工作对象搬进后台线程
        self.thread = QThread()
        self.worker = StreamWorker()
        self.worker.moveToThread(self.thread)

        # ===== 核心考点 2：pyqtSignal 连接位置（录屏重点指这里）=====
        self.thread.started.connect(self.worker.run)
        self.worker.raw_chunk.connect(self.on_raw_chunk)
        self.worker.packet_parsed.connect(self.on_packet_parsed)
        self.worker.log_message.connect(self.on_log_message)
        self.worker.finished.connect(self.thread.quit)

        self.thread.start()

    def stop_stream(self):
        self._streaming = False
        if self.worker is not None:
            self.worker.stop()
        if self.thread is not None:
            self.thread.quit()
            # 阻塞等待线程彻底收尾，避免关窗报 QThread: Destroyed...
            self.thread.wait(2000)
            self.thread.deleteLater()
            self.thread = None
        if self.worker is not None:
            self.worker.deleteLater()
            self.worker = None

        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.top_banner.setText("已停止：点击“启动数据流”重新开始")
        self.top_banner.setStyleSheet(BANNER_IDLE_STYLE)
        self.statusBar().showMessage("后台线程已安全停止")

    def clear_logs(self):
        self.raw_log.clear()
        self.parsed_log.clear()

    def on_raw_chunk(self, chunk: str):
        if not self._streaming:
            return
        # 把真正的换行符显示成可见文字 \n，方便看清边界
        visible = chunk.replace("\n", "\\n")
        self.raw_log.appendPlainText(f"收到碎片: {visible}")

    def on_packet_parsed(self, data: dict):
        if not self._streaming:
            return
        hr = data.get("hr", 0)
        spo2 = data.get("spo2", 0)
        if hr > 100:
            self.top_banner.setText(f"预警！心率过高：HR = {hr} bpm | SpO2 = {spo2}%")
            self.top_banner.setStyleSheet(BANNER_ALARM_STYLE)
            self.parsed_log.appendPlainText(f"[预警] HR={hr} bpm, SpO2={spo2}%")
        else:
            self.top_banner.setText(f"正常：HR = {hr} bpm | SpO2 = {spo2}%")
            self.top_banner.setStyleSheet(BANNER_NORMAL_STYLE)
            self.parsed_log.appendPlainText(f"[正常] HR={hr} bpm, SpO2={spo2}%")

    def on_log_message(self, msg: str):
        if not self._streaming:
            return
        self.parsed_log.appendPlainText(msg)

    def closeEvent(self, event):
        # 关窗时主动停掉后台线程，防止强杀报错
        self.stop_stream()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    # PyQt6 红线：主事件循环必须是 app.exec()
    sys.exit(app.exec())