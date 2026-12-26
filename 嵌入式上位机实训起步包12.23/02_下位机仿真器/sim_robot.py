#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
选题 B 下位机仿真器：多传感器/机器人遥操作控制器 (TCP 服务端)
默认监听地址: 127.0.0.1:9002
功能说明:
1. 按 10 Hz 向上位机回传机器人关节角度 (j1, j2, j3)、夹爪状态 (gripper)、IMU姿态及三路触觉传感器力值。
2. 接收上位机下发的遥操作控制指令，模拟电机平滑运动到目标角度，或响应急停指令:
   - 运动指令: {"cmd": "move_joints", "j1": 30.0, "j2": -20.0, "j3": 45.0, "gripper": 1}
   - 急停指令: {"cmd": "estop"}
   - 复位指令: {"cmd": "reset"}
"""

import json
import math
import random
import socket
import threading
import time
import sys

HOST = "127.0.0.1"
PORT = 9002


def calc_checksum(payload_dict: dict) -> int:
    """简单字节累加校验和"""
    raw = json.dumps(payload_dict, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return sum(raw) % 256


def handle_client(conn: socket.socket, addr):
    print(f"[机器人控制器] 上位机已连接: {addr}", flush=True)
    state = {
        "running": True,
        "estop": False,
        "cur_joints": [0.0, 0.0, 0.0],
        "target_joints": [0.0, 0.0, 0.0],
        "gripper": 0,  # 0: 张开, 1: 闭合
    }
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
                    print(f"[收到遥操作指令] {line}", flush=True)
                    try:
                        cmd_obj = json.loads(line)
                        cmd = cmd_obj.get("cmd")
                        if cmd == "estop":
                            state["estop"] = True
                            state["target_joints"] = list(state["cur_joints"])
                            print("[警告] 触发急停 (E-STOP)！电机已锁定。", flush=True)
                        elif cmd == "reset":
                            state["estop"] = False
                            state["target_joints"] = [0.0, 0.0, 0.0]
                            state["gripper"] = 0
                            print("[状态] 急停解除，机械臂正在归零。", flush=True)
                        elif cmd == "move_joints" and not state["estop"]:
                            t1 = float(cmd_obj.get("j1", state["target_joints"][0]))
                            t2 = float(cmd_obj.get("j2", state["target_joints"][1]))
                            t3 = float(cmd_obj.get("j3", state["target_joints"][2]))
                            state["target_joints"] = [
                                max(-180.0, min(180.0, t1)),
                                max(-90.0, min(90.0, t2)),
                                max(-135.0, min(135.0, t3)),
                            ]
                            if "gripper" in cmd_obj:
                                state["gripper"] = int(cmd_obj["gripper"])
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

            # 若未急停，当前关节角度按一阶惯性平滑逼近目标角度
            if not state["estop"]:
                for i in range(3):
                    diff = state["target_joints"][i] - state["cur_joints"][i]
                    state["cur_joints"][i] = round(state["cur_joints"][i] + diff * 0.25, 2)

            # 模拟三路触觉/力传感器读数（夹爪闭合时接触力显著增大）
            base_force = 4.2 if state["gripper"] == 1 else 0.15
            forces = [round(max(0.0, base_force + random.uniform(-0.12, 0.18)), 2) for _ in range(3)]

            core_data = {
                "type": "robot",
                "seq": seq,
                "ts": round(now, 3),
                "estop": state["estop"],
                "j1": state["cur_joints"][0],
                "j2": state["cur_joints"][1],
                "j3": state["cur_joints"][2],
                "gripper": state["gripper"],
                "imu_pitch": round(2.5 * math.sin(elapsed * 0.8) + random.uniform(-0.2, 0.2), 2),
                "imu_roll": round(1.8 * math.cos(elapsed * 0.6) + random.uniform(-0.2, 0.2), 2),
                "force_sensors": forces,
            }
            core_data["checksum"] = calc_checksum(core_data)

            packet = json.dumps(core_data, ensure_ascii=False) + "\n"
            conn.sendall(packet.encode("utf-8"))
            time.sleep(0.1)  # 10 Hz 遥测频率
    except (BrokenPipeError, ConnectionResetError, OSError):
        pass
    finally:
        state["running"] = False
        conn.close()
        print(f"[机器人控制器] 上位机已断开: {addr}", flush=True)


def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform != "win32":
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen(5)
    print("=" * 55, flush=True)
    print("选题B下位机仿真器（多传感器/机器人控制器）已启动", flush=True)
    print(f" 监听地址: {HOST}:{PORT}  |  按 Ctrl+C 停止", flush=True)
    print("=" * 55, flush=True)
    try:
        while True:
            conn, addr = server.accept()
            threading.Thread(target=handle_client, args=(conn, addr), daemon=True).start()
    except KeyboardInterrupt:
        print("\n[机器人控制器] 仿真器已退出。", flush=True)
    finally:
        server.close()


if __name__ == "__main__":
    main()
