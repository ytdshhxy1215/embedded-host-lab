"""Run Q-01/Q-02 in a disposable directory. --quick is diagnostic only."""
import argparse
import importlib
import json
import os
from pathlib import Path
import shutil
import socket
import sys
import tempfile
import threading
from time import monotonic, process_time

from PyQt6 import QtCore as C, QtWidgets as W


def output(**data):
    print(json.dumps(data, ensure_ascii=True), flush=True)


def serve(topic):
    # Retain the bound listener until accept, avoiding any free-port race.
    sim = importlib.import_module("sim_" + topic)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    sim.HOST, sim.PORT = listener.getsockname()

    def accept():
        with listener:
            conn, addr = listener.accept()
        sim.handle_client(conn, addr)

    threading.Thread(target=accept, daemon=True).start()
    return sim.PORT


def rss_mb():
    if sys.platform == "win32":
        import ctypes as ct
        counters = (ct.c_size_t * 12)()
        kernel = ct.windll.kernel32
        kernel.GetCurrentProcess.restype = ct.c_void_p
        if ct.windll.psapi.GetProcessMemoryInfo(ct.c_void_p(kernel.GetCurrentProcess()),
                                                ct.byref(counters), ct.sizeof(counters)):
            return round(counters[8 // ct.sizeof(ct.c_size_t) + 1] / 2**20, 2)
    elif Path("/proc/self/statm").exists():
        return round(int(Path("/proc/self/statm").read_text().split()[1])
                     * os.sysconf("SC_PAGE_SIZE") / 2**20, 2)


def run(quick):
    import main
    import streams
    streams._PORT.update({topic: serve(topic) for topic in main.TOPICS})
    app = W.QApplication([])
    app.setStyle("Fusion")
    duration = 23 if quick else 600
    threshold = 57 if sys.platform == "win32" else 28.5
    shows = [4] if quick else [90, 270, 510]
    output(platform=sys.platform, qt=app.platformName(), seconds=duration,
           ports=streams._PORT, fps_min=threshold, quick=quick)
    paints, results, errors = [], [], set()

    class Window(main.MainWindow):
        def draw_scene(self, now):
            start = self.started
            super().draw_scene(now)
            if self.started is None and now - start >= 18:
                end = monotonic()
                stamps = [start, *paints, end]
                gap = max(b-a for a, b in zip(stamps, stamps[1:]))
                fps = len(paints)/(end-start)
                results.append(fps >= threshold and gap <= .2)
                output(show=len(results), frames=len(paints), seconds=end-start,
                       fps=fps, max_gap_ms=gap*1000, passed=results[-1])
                self.navigate(0)

    w = Window()

    def instrument(cls):
        paint = cls.paintEvent

        def measured(widget, event):
            paint(widget, event)
            if w.started is not None and widget is w.story.currentWidget():
                paints.append(monotonic())

        cls.paintEvent = measured

    for cls in {type(w.ward), type(w.outdoor)}:
        instrument(cls)
    w.mute.setChecked(True)
    w.change_mute(True)
    w.resize(1280, 800)
    w.navigate(0)
    w.show()
    origin = w.pos()
    packets = dict.fromkeys(main.TOPICS, 0)

    def count(topic, data):
        packets[topic] += 1

    w.streams.packet.connect(count)
    boot = monotonic()
    requested = start = last = None
    worst = peak = moves = queries = scrolls = step = next_report = 0
    finished = False

    def history():
        nonlocal queries
        def checked(dialog):
            nonlocal queries
            if dialog.table.rowCount():
                queries += 1
            dialog.close()

        w.show_history()
        for dialog in app.topLevelWidgets():
            if isinstance(dialog, W.QDialog) and dialog.isVisible() and dialog.parent() is w:
                if hasattr(dialog, "table"):
                    C.QTimer.singleShot(250 if quick else 750, lambda d=dialog: checked(d))

    def heartbeat():
        nonlocal start, requested, last, worst, peak, moves, step, next_report, finished, scrolls
        now = monotonic()
        if start is None:
            if now-boot > 12:
                output(error="startup/rate timeout", packets=packets)
                timer.stop()
                w.close()
            elif requested is None and all(w.connected):
                w.rate.setValue(50)
                w.apply_rate()
                requested = now
                packets.update(dict.fromkeys(main.TOPICS, 0))
            elif requested and now-requested >= 1 and packets["medical"]/(now-requested) > 30:
                packets.update(dict.fromkeys(main.TOPICS, 0))
                start = last = now
            return
        elapsed = now-start
        worst = max(worst, now-last)
        last = now
        peak = max(peak, len(w.series), *(len(c.series) for c in w.channels))
        if not all(w.connected):
            errors.add("offline")
        if not (w.stop.isVisible() and w.stop.isEnabled() and not w.stop.visibleRegion().isEmpty()
                and app.activeModalWidget() is None):
            errors.add("estop unavailable")
        if shows and elapsed >= shows[0]:
            shows.pop(0)
            paints.clear()
            w.play.click()
            output(play_at=elapsed)
        if moves < 10 and elapsed >= (.3 + moves*.33 if quick else 5 + moves*60):
            if step == 0:
                w.navigate(moves % 2)
            step += 1
            delta = min(step, 10-step)
            w.move(origin + C.QPoint(delta*5, delta*3))
            w.resize(1280-64*delta, 800-42*delta)
            for bar in (w.pages.currentWidget().verticalScrollBar(),
                        w.pages.currentWidget().horizontalScrollBar()):
                before = bar.value()
                bar.setValue(bar.maximum() if step % 2 else 0)
                scrolls += int(before != bar.value())
            if step == 10:
                moves += 1
                step = 0
                history()
                output(move=moves, history=queries, scrolls=scrolls, at=elapsed)
        if elapsed >= next_report or elapsed >= duration:
            next_report += 5 if quick else 30
            output(elapsed=elapsed, heartbeat_max_ms=worst*1000, peak_points=peak,
                   rss_mb=rss_mb(), cpu_seconds=process_time(), packets=packets,
                   errors=sorted(errors))
        if elapsed >= duration:
            timer.stop()
            q1 = (not errors and worst <= .5 and peak <= 100 and moves == queries == 10
                  and packets["medical"] > packets["robot"] > 0)
            q2 = len(results) == (1 if quick else 3) and all(results)
            finished = q1 and q2
            output(mode="diagnostic" if quick else "acceptance", moves=moves, history=queries, Q01=q1, Q02=q2,
                   observed_hz={k:v/elapsed for k,v in packets.items()})
            w.close()

    timer = C.QTimer()
    timer.setTimerType(C.Qt.TimerType.PreciseTimer)
    timer.timeout.connect(heartbeat)
    timer.start(20)
    code = app.exec()
    return code or int(not finished)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    package = next(Path(__file__).resolve().parents[1].glob("*12.23"))
    with tempfile.TemporaryDirectory() as tmp:
        for prefix in ("02_", "03_"):
            for source in next(package.glob(prefix+"*")).glob("*.py"):
                shutil.copyfile(source, Path(tmp)/source.name)
        sys.path.insert(0, tmp)
        sys.exit(run(args.quick))
