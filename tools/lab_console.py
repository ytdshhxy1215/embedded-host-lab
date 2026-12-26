"""Run both simulators with their unmodified stdout in a Qt console for recording."""
from pathlib import Path
import sys
from PyQt6 import QtCore as C, QtGui as G, QtWidgets as W

KIT = next(Path(__file__).resolve().parents[1].glob("嵌*/02_*"))


class Console(W.QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("下位机仿真器控制台")
        self.setStyleSheet("QWidget{background:#0d1925;color:#c5edfa;font:15px 'Microsoft YaHei UI'}"
                           "QPlainTextEdit{border:1px solid #395166;color:#e1eff4; padding:8px;"
                           "font:15px Consolas,'Microsoft YaHei UI'}")
        self.resize(680,640)
        self.processes=[]
        self.outputs=[]
        layout=W.QVBoxLayout(self)
        for i,name in enumerate(("medical","robot")):
            layout.addWidget(W.QLabel(f"  {'A   生理监测' if i==0 else 'B   机器人控制'}      sim_{name}.py"))
            out=W.QPlainTextEdit()
            out.setReadOnly(True)
            out.setMaximumBlockCount(200)
            layout.addWidget(out)
            process=C.QProcess(self)
            process.setProcessChannelMode(C.QProcess.ProcessChannelMode.MergedChannels)
            process.readyReadStandardOutput.connect(lambda p=process, o=out:self.read(p,o))
            process.start(sys.executable,["-B","-X","utf8","-u",str(KIT/f"sim_{name}.py")])
            self.outputs.append(out)
            self.processes.append(process)

    @staticmethod
    def read(process, out):
        data=bytes(process.readAllStandardOutput()).decode("utf-8",errors="replace")
        out.moveCursor(G.QTextCursor.MoveOperation.End)
        out.insertPlainText(data)
        out.ensureCursorVisible()

    def closeEvent(self,event):
        for process in self.processes:
            if process.state()!=C.QProcess.ProcessState.NotRunning:
                process.terminate()
                if not process.waitForFinished(500):
                    process.kill()
                    process.waitForFinished(1000)
        event.accept()


if __name__=="__main__":
    app=W.QApplication(sys.argv)
    console=Console()
    console.show()
    sys.exit(app.exec())
