import sys
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("阶段 2：常用控件、二次确认弹窗与 QSS 样式")
        self.resize(540, 340)

        # 1. 中央底板与竖向主布局（复用阶段 1 骨架）
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(14)

        # 2. 下拉框：切换选题，自动联动对应 TCP 端口（9001 / 9002）
        topic_row = QHBoxLayout()
        topic_row.addWidget(QLabel("选择实训场景："))
        self.topic_combo = QComboBox()
        # addItem(显示文字, 隐藏绑定的数据)
        self.topic_combo.addItem("选题 A：生理信号监测（sim_medical.py）", 9001)
        self.topic_combo.addItem("选题 B：机器人遥操作（sim_robot.py）", 9002)
        topic_row.addWidget(self.topic_combo, stretch=1)
        main_layout.addLayout(topic_row)

        self.port_label = QLabel()
        main_layout.addWidget(self.port_label)

        # 3. 滑块：实时联动数值（PyQt6 枚举必须写全名 Qt.Orientation.Horizontal）
        slider_row = QHBoxLayout()
        slider_row.addWidget(QLabel("阈值 / 参数调节："))
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setValue(50)
        slider_row.addWidget(self.slider, stretch=1)
        self.slider_value_label = QLabel("50")
        self.slider_value_label.setMinimumWidth(36)
        self.slider_value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        slider_row.addWidget(self.slider_value_label)
        main_layout.addLayout(slider_row)

        # 4. 复选框：控制点击危险按钮时是否弹窗二次确认
        self.confirm_checkbox = QCheckBox("执行危险操作前弹出二次确认")
        self.confirm_checkbox.setChecked(True)
        main_layout.addWidget(self.confirm_checkbox)

        # 塞一根弹簧把底部危险按钮推到底部区域
        main_layout.addStretch()

        # 5. 危险操作按钮：贴上身份证号 "dangerBtn"，给下面的 QSS 精准定位
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.danger_btn = QPushButton("急停 / 重置（危险操作）")
        self.danger_btn.setObjectName("dangerBtn")
        btn_row.addWidget(self.danger_btn)
        btn_row.addStretch()
        main_layout.addLayout(btn_row)

        # 6. QSS 样式表：只给 objectName 为 dangerBtn 的按钮穿红色圆角衣服
        self.setStyleSheet(
            """
            QPushButton#dangerBtn {
                background-color: #d93025;
                color: white;
                border: none;
                border-radius: 8px;
                padding: 8px 20px;
                font-weight: bold;
            }
            QPushButton#dangerBtn:hover {
                background-color: #b5241b;
            }
            QPushButton#dangerBtn:pressed {
                background-color: #8f1c15;
            }
            """
        )

        # 7. 连接信号与槽
        self.topic_combo.currentIndexChanged.connect(self.on_topic_changed)
        self.slider.valueChanged.connect(self.on_slider_changed)
        self.danger_btn.clicked.connect(self.on_danger_clicked)

        # 初始化一次显示，保证界面刚打开时文字就是对的
        self.on_topic_changed()

    def on_topic_changed(self, _index: int = 0):
        # currentData() 直接取出当前选项绑定的 9001 或 9002
        port = self.topic_combo.currentData()
        self.port_label.setText(f"当前联动 TCP 端口：{port}")
        self.statusBar().showMessage(f"已切换目标端口为 {port}")

    def on_slider_changed(self, value: int):
        self.slider_value_label.setText(str(value))
        self.statusBar().showMessage(f"当前阈值 / 控制参数：{value}")

    def on_danger_clicked(self):
        port = self.topic_combo.currentData()
        if self.confirm_checkbox.isChecked():
            # PyQt6 红线：按钮枚举必须写完整命名空间 QMessageBox.StandardButton.Yes / No
            reply = QMessageBox.question(
                self,
                "危险操作确认",
                f"确定要向端口 {port} 发送急停 / 重置指令吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                self.statusBar().showMessage("已取消操作")
                return

        self.statusBar().showMessage(f"已执行：向端口 {port} 发送急停 / 重置指令！")
        QMessageBox.information(
            self, "执行完成", f"已向端口 {port} 发送急停 / 重置指令！"
        )


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())