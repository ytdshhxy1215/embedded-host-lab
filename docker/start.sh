#!/bin/bash
set -eu
kit=/lab/嵌入式上位机实训起步包12.23
sims="$kit/02_下位机仿真器"
host="$kit/03_上位机最小工程底座"
export DISPLAY=:99
export XDG_RUNTIME_DIR=/tmp/runtime-lab
mkdir -p -m 700 "$XDG_RUNTIME_DIR" "$HOME/.fluxbox"
touch "$HOME/.fluxbox/init"

cleanup() {
    trap - EXIT
    jobs -pr | xargs -r kill 2>/dev/null || true
    wait || true
}
trap cleanup EXIT
trap 'exit 0' TERM INT

Xvfb "$DISPLAY" -screen 0 1280x800x24 -nolisten tcp -noreset &
for i in {1..100}; do
    if [ -S /tmp/.X11-unix/X99 ]; then break; fi
    sleep 0.05
done
fluxbox -log /tmp/fluxbox.log &
python3 "$sims/sim_medical.py" &
python3 "$sims/sim_robot.py" &
x11vnc -display "$DISPLAY" -localhost -rfbport 5900 -forever -shared -nopw -quiet -noxdamage &
websockify --web=/usr/share/novnc 6080 127.0.0.1:5900 &
python3 "$host/main.py" &
wait -n
