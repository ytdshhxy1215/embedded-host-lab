"""使用两台原版仿真器在临时库中生成实训截图。先释放 9001、9002。"""
import os
import sqlite3
import sys
import tempfile
import time
from contextlib import closing, ExitStack
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from lab_console import Console

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(next(ROOT.glob("嵌*/03_*"))))
import main


def wait(fn, seconds=5):
    deadline=time.monotonic()+seconds
    while not fn():
        assert time.monotonic() < deadline, fn
        QTest.qWait(20)


def capture(dst):
    app=QApplication([])
    app.setStyle("Fusion")
    dst.mkdir(parents=True,exist_ok=True)

    def save(widget,name):
        app.processEvents()
        pix=widget.grab()
        assert pix.save(str(dst/(name+".png")))

    def show(widget):
        widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        widget.show()

    with tempfile.TemporaryDirectory() as folder, ExitStack() as clean:
        main.DB_PATH=Path(folder)/"report.db"
        console=Console()
        clean.callback(console.close)
        console.resize(860,550)
        show(console)
        wait(lambda:all("监听地址" in out.toPlainText() for out in console.outputs))
        w=main.MainWindow()
        clean.callback(w.close)
        w.resize(1280,800)
        show(w)
        w.mute.click()
        wait(lambda:all(w.connected))
        w.navigate(0)
        w.rate.setValue(50)
        w.set_rate.click()
        wait(lambda:len(w.series)==100)
        QTest.qWait(100)
        save(w,"01-normal")
        print("A",w.ward.vitals,w.series[-1][1]["seq"])
        w.navigate(1)
        for (_,key),deg in zip(w.targets,[35,-20,45]):
            key.setValue(deg)
        w.grip.setCurrentIndex(1)
        w.apply.click()
        wait(lambda:w.closed and not w.control.pending)
        print("B",w.current,w.closed)
        save(w,"robot")
        w.stop.click()
        wait(w.reset.isEnabled)
        w.reset.click()
        wait(lambda:not w.locked)
        print("reset",w.current)
        w.navigate(2)
        wait(w.enable.isEnabled)
        w.enable.click()
        assert w.detector.armed
        save(console,"03-console")
        (dst/"console.txt").write_text("\n".join(x.toPlainText() for x in console.outputs), encoding="utf8")
        w.navigate(0)
        wait(lambda:w.detector.alarm,24)
        QTest.qWait(450)
        save(w,"02-alarm")
        print("alarm",w.ward.vitals)
        wait(lambda:w.started is not None)
        start=w.started
        for t,name in [(.3,"ward"),(5.8,"lift"),(8.3,"window"),(12,"fall"),(17.2,"pad")]:
            wait(lambda:time.monotonic()-start>=t,8)
            assert w.started is not None
            save(w,name)
        wait(lambda:w.started is None)
        print("scene seconds",time.monotonic()-start)
        w.show_history()
        dlg=w._history_dialog
        dlg.resize(1030,520)
        wait(lambda:dlg.table.rowCount()==10 and "checksum" in dlg.raw.toPlainText())
        save(dlg,"04-history")
        dlg.source.setCurrentIndex(4)
        wait(lambda:dlg.table.rowCount()>=2)
        dlg.table.setCurrentCell(1,0)
        wait(lambda:"episode_count" in dlg.raw.toPlainText())
        save(dlg,"events")
        dlg.close()
        w.skip.click()
        wait(lambda:w.started is not None)
        QTest.qWait(200)
        t=time.monotonic()
        w.close()
        assert not w.isVisible()
        print("N-05 close during show",time.monotonic()-t)
        with closing(sqlite3.connect(main.DB_PATH)) as db:
            actions=db.execute("select kind from events where scene_id is not null order by rowid").fetchall()
            assert [a[0] for a in actions]==["scene_start","scene_finish","scene_start","scene_abort"]
            print(actions,db.execute("select count(*) from telemetry_records").fetchone())
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
            assert not db.execute("select * from sessions where ended_utc is null").fetchall()
        print("OK")


if __name__=="__main__":
    capture(ROOT/"QA-local"/"shots")
