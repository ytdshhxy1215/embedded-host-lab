"""Run the two bundled local simulators and the desktop together."""
from contextlib import ExitStack
from pathlib import Path
import subprocess
import sys
import time

KIT = Path(__file__).resolve().parent / "嵌入式上位机实训起步包12.23"


def stop_process(process):
    if process.poll() is None:
        process.terminate()
    process.wait(timeout=5)


def run():
    with ExitStack() as cleanup:
        sims = []
        for name in ("medical", "robot"):
            script = KIT / "02_下位机仿真器" / f"sim_{name}.py"
            process = subprocess.Popen([sys.executable, "-B", str(script)])
            cleanup.callback(stop_process, process)
            sims.append(process)
        time.sleep(.65)
        if any(p.poll() is not None for p in sims):
            raise SystemExit("无法启动仿真器，请检查本机 9001、9002 是否已占用。")
        app = KIT / "03_上位机最小工程底座" / "main.py"
        window = subprocess.Popen([sys.executable, "-B", str(app)])
        cleanup.callback(stop_process, window)
        return window.wait()


if __name__ == "__main__":
    sys.exit(run())
