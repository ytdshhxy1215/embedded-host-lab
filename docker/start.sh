#!/bin/bash
set -eu
kit=/lab/嵌入式上位机实训起步包12.23
sims="$kit/02_下位机仿真器"
host="$kit/03_上位机最小工程底座"
export XDG_RUNTIME_DIR=/tmp/runtime-lab
mkdir -p -m 700 "$XDG_RUNTIME_DIR" "$HOME/.fluxbox"
cp /etc/X11/fluxbox/init "$HOME/.fluxbox/init"
echo 'session.screen0.windowPlacement: CenterPlacement' >> "$HOME/.fluxbox/init"
echo '*font: WenQuanYi Zen Hei-10' > "$HOME/.fluxbox/overlay"

cleanup() {
    trap - EXIT
    jobs -pr | xargs -r kill 2>/dev/null || true
    wait || true
}
trap cleanup EXIT
trap 'exit 0' TERM INT

# Xvfb writes the chosen display number only once it is ready for clients.
display_file="$XDG_RUNTIME_DIR/display"
unset DISPLAY
Xvfb -displayfd 3 -screen 0 1280x800x24 -nolisten tcp -noreset 3>"$display_file" &
xpid=$!
for i in {1..100}; do
    if ! kill -0 "$xpid" 2>/dev/null; then
        echo "Xvfb stopped during startup" >&2
        exit 1
    fi
    if [[ -s "$display_file" ]] && read -r number < "$display_file"; then
        export DISPLAY=":$number"
        break
    fi
    sleep 0.05
done
: "${DISPLAY:?Xvfb did not become ready in 5 seconds}"
fluxbox >/tmp/fluxbox.log 2>&1 &
python3 "$sims/sim_medical.py" &
python3 "$sims/sim_robot.py" &
x11vnc -display "$DISPLAY" -localhost -rfbport 5900 -forever -shared -nopw -nosel -quiet -noxdamage &
websockify --web=/usr/share/novnc 0.0.0.0:6080 127.0.0.1:5900 &
python3 "$host/main.py" &
wait -n
