"""Exercise the supplied windows and TCP simulators without touching user data."""
from contextlib import contextmanager
import gc
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PYTHONUTF8"] = "1"
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox

KIT = Path(__file__).resolve().parents[1] / "嵌入式上位机实训起步包12.23"


def wait_for(condition, reason, timeout=6):
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise TimeoutError(reason)
        QTest.qWait(30)


def check_environment():
    def inspect():
        QTest.qWait(100)
        labels = [w for w in QApplication.topLevelWidgets() if w.isVisible()]
        assert any("环境就绪" in w.text() for w in labels)
        print(labels[0].text())
        QApplication.closeAllWindows()
        return 0

    with patch.object(QApplication, "exec", staticmethod(inspect)):
        runpy.run_path(str(KIT / "test_env.py"), run_name="__main__")


def check_demos():
    import demo1_skeleton
    import demo2_controls_qss
    import demo3_thread_json
    import demo4_plot_sqlite

    w = demo1_skeleton.MainWindow()
    w.show()
    w.btn_start.click()
    assert "运行中" in w.info_label.text()
    w.btn_stop.click()
    assert "已停止" in w.info_label.text()
    w.close()
    print("Demo 1 OK")

    w = demo2_controls_qss.MainWindow()
    w.show()
    w.topic_combo.setCurrentIndex(1)
    w.slider.setValue(42)
    assert "9002" in w.port_label.text() and w.slider_value_label.text() == "42"
    w.close()
    print("Demo 2 OK")

    w = demo3_thread_json.MainWindow()
    w.show()
    try:
        w.btn_start.click()
        wait_for(lambda: "HR=106" in w.parsed_log.toPlainText(), "fragmented JSON")
        w.btn_stop.click()
    finally:
        w.close()
    print("Demo 3 OK")

    w = demo4_plot_sqlite.MainWindow()
    w.show()
    try:
        w.btn_start.click()
        wait_for(lambda: w.saved_count > 0, "plot database")
        w.btn_stop.click()
        assert len(w.hr_buffer) >= 10
        with patch.object(QMessageBox, "information") as popup:
            w.btn_query.click()
            assert "HR=" in popup.call_args.args[2]
    finally:
        w.close()
    print("Demo 4 OK")


@contextmanager
def simulator(topic):
    script = KIT / "02_下位机仿真器" / f"sim_{topic}.py"
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen([sys.executable, str(script)], stdout=log)
        try:
            wait_for(lambda: log.tell() or proc.poll() is not None, topic)
            if proc.poll() is not None:
                raise RuntimeError(f"Cannot start {topic}. Check ports 9001/9002.")
            yield
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=5)
        log.seek(0)
        output = log.read().decode("utf-8")
        print(output.strip())
        assert ("15 Hz" if topic == "medical" else "E-STOP") in output


def check_host():
    from main import MainWindow

    w = MainWindow()
    w.show()
    try:
        for index, topic in enumerate(("medical", "robot")):
            with simulator(topic):
                w.topic_combo.setCurrentIndex(index)
                w.btn_connect.click()
                wait_for(lambda: w.is_connected, "connect")
                w.btn_test_cmd.click()
                wait_for(lambda: any(r[2] == topic and r[3] == 10 for r in w.db.fetch_recent()),
                         "frame 10")
                if index:
                    assert "0.0°, 0.0°, 0.0°" not in w.lbl_kpi.text()
                    w.btn_estop.click()
                    wait_for(lambda: "急停锁定" in w.lbl_kpi.text(), "estop")
                w.btn_query_db.click()
                assert f"课题={topic} | 帧号=10" in w.log_text.toPlainText()
                w.btn_connect.click()
                wait_for(lambda: not w.is_connected, "disconnect")
    finally:
        w.close()
    assert not w.net_thread.isRunning()
    print("A + B / TCP / SQLite / shutdown OK")


if __name__ == "__main__":
    if "--env" in sys.argv:
        check_environment()
    subprocess.run([sys.executable, __file__, "--env"], check=True, timeout=30)
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        for src in KIT.glob("demo*.py"):
            shutil.copy(src, tmp)
        for src in (KIT / "03_上位机最小工程底座").glob("*.py"):
            shutil.copy(src, tmp)
        sys.path.insert(0, folder)
        app = QApplication(sys.argv)
        check_demos()
        check_host()
        # The starter's sqlite3 contexts commit but leave finalization to GC.
        gc.collect()
