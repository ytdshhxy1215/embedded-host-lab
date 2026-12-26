#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
后台网络通信工作类 (运行在独立的 QThread 子线程中，防止网络阻塞导致界面卡死)
已修复：
1. 增加 _cmd_queue 配合 DirectConnection，解决 recv 阻塞事件循环导致
   “断开连接 / 发送指令 / 急停 / 关窗退出”失效的问题；
2. 补齐 verify_checksum，与 sim_medical.py / sim_robot.py 算法严格一致。
"""

import json
import queue
import socket
from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot


def verify_checksum(data_dict: dict) -> bool:
    """简单字节累加校验和验证（与下位机仿真器保持一致）"""
    if "checksum" not in data_dict:
        return False
    # 正式双路程序只从这个原版模块导入校验函数。去掉校验字段，再按仿真器相同的顺序编码。
    expected = data_dict.get("checksum")
    payload = {k: v for k, v in data_dict.items() if k != "checksum"}
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return (sum(raw) % 256) == expected


class TcpClientWorker(QObject):
    # 定义跨线程信号：用于安全通知主线程更新 UI
    connected_changed = pyqtSignal(bool, str)  # (是否已连接, 状态提示文本)
    packet_received = pyqtSignal(dict)         # 解析后的 JSON 数据字典
    error_occurred = pyqtSignal(str)           # 错误信息提示

    def __init__(self):
        super().__init__()
        self._sock: socket.socket | None = None
        self._running = False
        self._cmd_queue: queue.Queue[dict] = queue.Queue()

    @pyqtSlot(str, int)
    def connect_to_server(self, host: str, port: int):
        """连接下位机仿真器并持续收发数据流"""
        if self._running:
            return

        self._clear_cmd_queue()

        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._sock.settimeout(2.0)
            self._sock.connect((host, port))
            self._sock.settimeout(0.1)  # 短超时：兼顾指令发送与断开响应速度
            self._running = True
            self.connected_changed.emit(True, f"已连接至 {host}:{port}")
        except Exception as e:
            self._cleanup(emit_status=False)
            self.connected_changed.emit(False, f"连接失败: {e}")
            return

        buffer = ""
        while self._running:
            # 1. 先发送队列里的下行指令（末尾务必带 \n）
            while not self._cmd_queue.empty():
                try:
                    cmd_dict = self._cmd_queue.get_nowait()
                    msg = json.dumps(cmd_dict, ensure_ascii=False) + "\n"
                    self._sock.sendall(msg.encode("utf-8"))
                except queue.Empty:
                    break
                except OSError as e:
                    self.error_occurred.emit(f"指令发送失败: {e}")
                    self._running = False
                    break

            if not self._running:
                break

            # 2. 接收上行数据并按 \n 分帧拆包
            try:
                chunk = self._sock.recv(2048)
                if not chunk:
                    self.error_occurred.emit("下位机主动断开了连接")
                    break
                buffer += chunk.decode("utf-8", errors="ignore")
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        data_dict = json.loads(line)
                        if not verify_checksum(data_dict):
                            self.error_occurred.emit(
                                f"校验和失败，已丢弃帧: seq={data_dict.get('seq')}"
                            )
                            continue
                        self.packet_received.emit(data_dict)
                    except json.JSONDecodeError:
                        self.error_occurred.emit(f"收到非法 JSON 帧: {line[:40]}")
            except socket.timeout:
                continue
            except OSError as e:
                if self._running:
                    self.error_occurred.emit(f"网络读取异常: {e}")
                break

        self._cleanup(emit_status=True)

    @pyqtSlot(dict)
    def send_command(self, cmd_dict: dict):
        """线程安全地将指令放入队列（配合 DirectConnection 调用）"""
        if not self._running:
            self.error_occurred.emit("未连接下位机，无法发送指令")
            return
        self._cmd_queue.put(cmd_dict)

    @pyqtSlot()
    def disconnect_from_server(self):
        """主动断开连接（配合 DirectConnection 调用，立即生效）"""
        self._running = False

    def _clear_cmd_queue(self):
        while not self._cmd_queue.empty():
            try:
                self._cmd_queue.get_nowait()
            except queue.Empty:
                break

    def _cleanup(self, emit_status: bool = True):
        self._running = False
        self._clear_cmd_queue()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if emit_status:
            self.connected_changed.emit(False, "已断开连接")