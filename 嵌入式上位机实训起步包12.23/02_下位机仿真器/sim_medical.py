#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
选题 A 下位机仿真器：便携式多参数生理信号采集终端 (TCP 服务端)
默认监听地址: 127.0.0.1:9001
"""

import json
import math
import random
import socket
import sys
import threading
import time


HOST = "127.0.0.1"
PORT = 9001


def calc_checksum(payload_dict: dict) -> int:
    """简单字节累加校验和（供学生端验证数据完整性）"""
    raw = json.dumps(payload_dict, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return sum(raw) % 256


def generate_ecg_sample(t: float) -> float:
    """合成近似心电波形 (P-QRS-T 复合波数学模型)"""
    phase = (t * 1.2) % 1.0  # 约 72 bpm 基础节律
    p_wave = 0.15 * math.exp(-((phase - 0.16) ** 2) / 0.0015)
    q_wave = -0.12 * math.exp(-((phase - 0.28) ** 2) / 0.0004)
    r_wave = 1.05 * math.exp(-((phase - 0.30) ** 2) / 0.0005)
    s_wave = -0.25 * math.exp(-((phase - 0.32) ** 2) / 0.0005)
    t_wave = 0.30 * math.exp(-((phase - 0.52) ** 2) / 0.0035)
    noise = random.uniform(-0.02, 0.02)
    return round(p_wave + q_wave + r_wave + s_wave + t_wave + noise, 4)


def handle_client(conn: socket.socket, addr):
    print(f"[生理采集终端] 上位机已连接: {addr}", flush=True)
    state = {"hz": 10, "running": True}
    seq = 0
    start_time = time.time()

    def recv_loop():
        buffer = ""
        while state["running"]:
            try:
                data = conn.recv(1024)
                if not data:
                    break
                buffer += data.decode("utf-8", errors="ignore")
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    print(f"[收到上位机指令] {line}", flush=True)
                    try:
                        cmd_obj = json.loads(line)
                        if cmd_obj.get("cmd") == "set_rate":
                            hz = int(cmd_obj.get("hz", 10))
                            state["hz"] = max(1, min(50, hz))
                            print(f"[参数更新] 采样率已调整为 {state['hz']} Hz", flush=True)
                    except Exception as e:
                        print(f"[指令解析失败] {e}", flush=True)
            except OSError:
                break
        state["running"] = False

    threading.Thread(target=recv_loop, daemon=True).start()

    try:
        while state["running"]:
            now = time.time()
            elapsed = now - start_time
            seq += 1

            # 每 20 秒内有 4 秒触发异常体征，便于验收报警模块
            cycle = elapsed % 20
            if 14 <= cycle <= 18:
                hr = random.randint(118, 132)
                spo2 = random.randint(89, 92)
                temp = round(random.uniform(37.6, 38.3), 1)
            else:
                hr = random.randint(68, 86)
                spo2 = random.randint(96, 99)
                temp = round(random.uniform(36.4, 37.0), 1)

            core_data = {
                "type": "medical",
                "seq": seq,
                "ts": round(now, 3),
                "ecg": generate_ecg_sample(elapsed),
                "hr": hr,
                "spo2": spo2,
                "temp": temp,
            }
            core_data["checksum"] = calc_checksum(core_data)

            packet = json.dumps(core_data, ensure_ascii=False) + "\n"
            conn.sendall(packet.encode("utf-8"))
            time.sleep(1.0 / state["hz"])
    except (BrokenPipeError, ConnectionResetError, OSError):
        pass
    finally:
        state["running"] = False
        conn.close()
        print(f"[生理采集终端] 上位机已断开: {addr}", flush=True)


def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # 仅在非 Windows 系统启用 SO_REUSEADDR，防止 Windows 上多个进程静默双绑 9001
    if sys.platform != "win32":
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen(5)
    print("=" * 55, flush=True)
    print(" 选题A下位机仿真器（生理信号采集终端）已启动", flush=True)
    print(f" 监听地址: {HOST}:{PORT}  |  按 Ctrl+C 停止", flush=True)
    print("=" * 55, flush=True)
    try:
        while True:
            conn, addr = server.accept()
            threading.Thread(target=handle_client, args=(conn, addr), daemon=True).start()
    except KeyboardInterrupt:
        print("\n[生理采集终端] 仿真器已退出。", flush=True)
    finally:
        server.close()


if __name__ == "__main__":
    main()