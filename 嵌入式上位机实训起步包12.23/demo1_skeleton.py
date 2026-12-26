import sys
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class MainWindow(QMainWindow):
    # 1. 自定义信号（“对讲机”）：必须写在类里面、__init__ 外面！
    #    括号里的 str 表示这条信号会顺手带一段文字出去
    status_changed = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("阶段 1：PyQt6 主窗口骨架演示")
        self.resize(520, 320)

        # 2. 给 QMainWindow 铺一张“中央底板”（核心步骤）
        central = QWidget()
        self.setCentralWidget(central)

        # 3. 创建主布局：竖向排布，并挂到 central 底板上
        main_layout = QVBoxLayout(central)

        # 4. 中间的状态文字标签（PyQt6 枚举必须写全名）
        self.info_label = QLabel("当前状态：等待操作")
        self.info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # 在标签上下各塞一根“弹簧”，让文字始终保持垂直居中
        main_layout.addStretch()
        main_layout.addWidget(self.info_label)
        main_layout.addStretch()

        # 5. 底部的按钮行：横向排布，左右塞弹簧让两个按钮整体居中
        btn_layout = QHBoxLayout()
        self.btn_start = QPushButton("模拟启动")
        self.btn_stop = QPushButton("模拟停止")

        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_start)
        btn_layout.addWidget(self.btn_stop)
        btn_layout.addStretch()

        # 把横向按钮行放进竖向主布局的最下面
        main_layout.addLayout(btn_layout)

        # 6. 底部状态栏（QMainWindow 自带，直接拿来用）
        self.statusBar().showMessage("就绪")

        # 7. 连接“对讲机”：谁来接信号（以后录屏讲解重点指这里！）
        self.status_changed.connect(self.on_status_changed)

        # 点击按钮时，不直接改文字，而是发射自定义信号
        self.btn_start.clicked.connect(
            lambda: self.status_changed.emit("运行中：正在模拟接收数据")
        )
        self.btn_stop.clicked.connect(
            lambda: self.status_changed.emit("已停止：等待下次启动")
        )

    def on_status_changed(self, msg: str):
        # 收到信号后，同时更新中间文字和底部状态栏
        self.info_label.setText(f"当前状态：{msg}")
        self.statusBar().showMessage(msg)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    # PyQt6 红线：主事件循环必须是 app.exec()，不能加下划线
    sys.exit(app.exec())