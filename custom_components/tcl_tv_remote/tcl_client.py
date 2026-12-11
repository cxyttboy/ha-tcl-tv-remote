"""TCL 局域网遥控协议客户端(同步 socket, 由 HA 线程池调用).

优化点:
  - 长连接复用: 握手只在第一次/断线后进行, 后续按键直接发帧, 免去每次进程启动+握手开销。
  - 短超时: 连接/接收超时压缩到 1s 级, 避免 shell_command 的 5s 等待。
  - 电源状态: 通过 TCP 6553 端口是否可连判断(待机时端口关闭)。
"""

from __future__ import annotations

import logging
import socket
import struct
import uuid
from typing import Optional

from .const import (
    AES_IV,
    AES_KEY,
    CONNECT_TIMEOUT,
    CONTROL_PORT,
    KEYS,
    MSG_TYPE_IDENTITY,
    MSG_TYPE_KEY,
    RECV_TIMEOUT,
)

_LOGGER = logging.getLogger(__name__)

try:
    from Crypto.Cipher import AES

    HAS_CRYPTO = True
except ImportError:
    HAS_CRYPTO = False


def _pkcs7_pad(data: bytes, block_size: int = 16) -> bytes:
    pad_len = block_size - (len(data) % block_size)
    return data + bytes([pad_len] * pad_len)


def _aes_encrypt(data: bytes) -> bytes:
    if not HAS_CRYPTO:
        raise RuntimeError("电视要求 AES 加密, 但未安装 pycryptodome")
    return AES.new(AES_KEY, AES.MODE_CBC, AES_IV).encrypt(_pkcs7_pad(data))


def _aes_decrypt(data: bytes) -> bytes:
    if not HAS_CRYPTO:
        raise RuntimeError("电视响应为 AES 加密, 但未安装 pycryptodome")
    plain = AES.new(AES_KEY, AES.MODE_CBC, AES_IV).decrypt(data)
    if plain:
        pad = plain[-1]
        if 0 < pad <= 16 and plain.endswith(bytes([pad] * pad)):
            plain = plain[:-pad]
    return plain


def _build_frame(payload: bytes) -> bytes:
    return struct.pack(">I", len(payload)) + payload


def _recv_frame(sock: socket.socket) -> Optional[bytes]:
    try:
        header = b""
        while len(header) < 4:
            chunk = sock.recv(4 - len(header))
            if not chunk:
                return None
            header += chunk
        length = struct.unpack(">I", header)[0]
        if length > 1024 * 1024:
            return None
        if length == 0:
            return b""
        data = b""
        while len(data) < length:
            chunk = sock.recv(length - len(data))
            if not chunk:
                return None
            data += chunk
        return data
    except (socket.timeout, OSError):
        return None


class TclClient:
    """带长连接复用的 TCL 遥控客户端."""

    def __init__(self, host: str, name: str = "Home Assistant") -> None:
        self.host = host
        self.name = name
        self.phone_id = uuid.uuid4().hex[:16]
        self._sock: Optional[socket.socket] = None
        self._algorithm = -1
        self._connected = False

    # ---------- 电源状态探测(独立短连接) ----------
    def is_online(self, timeout: float = 0.8) -> bool:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        try:
            sock.connect((self.host, CONTROL_PORT))
            return True
        except OSError:
            return False
        finally:
            sock.close()

    # ---------- 连接/握手 ----------
    def connect(self) -> bool:
        if self._connected and self._sock is not None:
            return True
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(CONNECT_TIMEOUT)
        try:
            sock.connect((self.host, CONTROL_PORT))
        except OSError as exc:
            _LOGGER.debug("连接 %s:%s 失败: %s", self.host, CONTROL_PORT, exc)
            sock.close()
            return False
        sock.settimeout(RECV_TIMEOUT)
        self._sock = sock

        identity = f"{MSG_TYPE_IDENTITY}>>{self.name}>>1>>{self.phone_id}>>1"
        if not self._send(identity, ignore_algorithm=True):
            self.close()
            return False

        raw = _recv_frame(sock)
        if raw is not None:
            try:
                text = (self._decrypt(raw) if self._algorithm == 1 else raw).decode(
                    "utf-8", errors="replace"
                )
                fields = text.split(">>")
                if fields and fields[0] == MSG_TYPE_IDENTITY and len(fields) > 6:
                    try:
                        self._algorithm = int(fields[6])
                    except ValueError:
                        self._algorithm = -1
            except RuntimeError:
                pass

        self._connected = True
        _LOGGER.debug("已连接 %s, algorithmType=%s", self.host, self._algorithm)
        return True

    def _send(self, text: str, ignore_algorithm: bool = False) -> bool:
        if self._sock is None:
            return False
        try:
            data = text.encode("utf-8")
            if not ignore_algorithm and self._algorithm == 1:
                data = _aes_encrypt(data)
            self._sock.sendall(_build_frame(data))
            return True
        except (OSError, RuntimeError) as exc:
            _LOGGER.debug("发送失败: %s", exc)
            self._connected = False
            return False

    def _decrypt(self, raw: bytes) -> bytes:
        return _aes_decrypt(raw) if self._algorithm == 1 else raw

    # ---------- 发按键 ----------
    def send_keys(self, commands: list[str], repeat: int = 1, interval: float = 0.12) -> bool:
        """复用连接批量发送按键; 连接断开时自动重连一次."""
        if not self.connect():
            return False

        codes: list[int] = []
        for cmd in commands:
            key = cmd.strip().lower().replace("-", "_")
            if key.isdigit():
                codes.append(int(key))
            elif key in KEYS:
                codes.append(KEYS[key])
            else:
                _LOGGER.warning("未知按键: %s", cmd)
                continue

        if not codes:
            return False

        for code in codes:
            for i in range(repeat):
                if not self._send(f"{MSG_TYPE_KEY}>>{code}"):
                    # 尝试重连一次
                    self.close()
                    if not self.connect() or not self._send(f"{MSG_TYPE_KEY}>>{code}"):
                        return False
                if repeat > 1 and i < repeat - 1:
                    import time

                    time.sleep(interval)
        return True

    def close(self) -> None:
        self._connected = False
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
