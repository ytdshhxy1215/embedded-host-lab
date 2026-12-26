FROM python:3.14-slim-trixie AS runtime
# Use Debian's Python and matching Qt packages throughout the desktop.
ENV PATH=/usr/bin:/bin:/usr/sbin:/sbin:/usr/local/bin PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYQTGRAPH_QT_LIB=PyQt6
RUN apt-get -o Acquire::Retries=4 update && \
    apt-get -o Acquire::Retries=4 install -y --no-install-recommends \
    python3-pyqt6 python3-pyqtgraph fonts-wqy-zenhei xvfb xauth x11vnc \
    fluxbox novnc websockify && \
    rm -rf /var/lib/apt/lists/* && \
    useradd -m -u 10001 lab && install -d -o lab -g lab /data && \
    ln -sf vnc.html /usr/share/novnc/index.html

WORKDIR /lab
RUN echo '{"autoconnect":"true","resize":"scale"}' > /usr/share/novnc/defaults.json && \
    install -d -m 1777 /tmp/.X11-unix
COPY 嵌入式上位机实训起步包12.23/ ./嵌入式上位机实训起步包12.23/
COPY tools/smoke.py tools/
COPY docker/start.sh docker/
RUN ln -s /data/embedded_data.db 嵌入式上位机实训起步包12.23/03_上位机最小工程底座/embedded_data.db
USER lab
CMD ["/bin/bash", "docker/start.sh"]
