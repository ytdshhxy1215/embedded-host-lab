import sys
import pyqtgraph as pg
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QLabel

app = QApplication(sys.argv)

lbl = QLabel(f"环境就绪！pyqtgraph {pg.__version__}")

lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

lbl.resize(360, 120)
lbl.show()

sys.exit(app.exec())