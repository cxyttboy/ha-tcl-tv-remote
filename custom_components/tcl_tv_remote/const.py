"""常量定义."""

DOMAIN = "tcl_tv_remote"

CONF_HOST = "host"
CONF_NAME = "name"
CONF_MAC = "mac"

DEFAULT_NAME = "TCL TV"

# 协议端口
DISCOVER_PORT = 6537
CONTROL_PORT = 6553

# 超时(秒) —— 集成内复用连接、短超时, 显著快于 shell_command 每次新建进程
CONNECT_TIMEOUT = 1.0
RECV_TIMEOUT = 1.5
PING_TIMEOUT = 0.8
SCAN_INTERVAL = 30  # 电源状态轮询间隔(秒)

MSG_TYPE_IDENTITY = "159"
MSG_TYPE_KEY = "149"

AES_KEY = b"tnscreentnscreen"
AES_IV = bytes([0x12, 0x34, 0x56, 0x78, 0x90, 0xAB, 0xCD, 0xEF] * 2)

# 按键映射
KEYS = {
    "power": 20,
    "up": 11, "down": 12, "left": 13, "right": 14, "ok": 15, "enter": 15,
    "back": 16, "menu": 18, "home": 19,
    "vol_up": 21, "vol_down": 22, "mute": 23,
    "ch_up": 27, "ch_down": 28,
    "mouse_left": 39, "mouse_right": 40,
}

# 提供给遥控实体的按键列表(去掉重复别名)
COMMANDS = [
    "power", "home", "menu", "back",
    "up", "down", "left", "right", "ok",
    "vol_up", "vol_down", "mute", "ch_up", "ch_down",
]
