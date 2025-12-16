"""
校园网自动登录配置文件模板

使用方法：
1. 复制此文件为 config.py
   cp config.example.py config.py

2. 修改下面的配置项

3. 运行程序
   python3 autologin.py monitor
"""

# ================= 必填配置 =================

# 你的校园网账号（学号）
USERNAME = "你的学号"

# 你的校园网密码
PASSWORD = "你的密码"

# ================= 服务器配置 =================
# 通常不需要修改，除非你的学校配置不同

# Dr.COM 认证服务器 IP
DRCOM_HOST = "10.13.13.2"

# Dr.COM 认证服务器端口
DRCOM_PORT = 801

# ================= 高级配置（可选）=================

# 网络检测间隔（秒）- 多久检测一次网络状态
CHECK_INTERVAL = 15

# 心跳间隔（秒）- 定期发送登录请求保活，防止会话过期
HEARTBEAT_INTERVAL = 300

# 最大重试次数
MAX_RETRY = 10

# 初始重试间隔（秒）
RETRY_INTERVAL_BASE = 3

# 最大重试间隔（秒）
RETRY_INTERVAL_MAX = 60

# HTTP 请求超时（秒）
REQUEST_TIMEOUT = 5

# 连通性检测超时（秒）
CONNECTIVITY_CHECK_TIMEOUT = 3

# ================= 外网检测点 =================
# 用于检测是否能访问外网，格式: (URL, 期望的HTTP状态码)
# 任一成功即视为在线

CONNECTIVITY_CHECK_URLS = [
    ("http://connect.rom.miui.com/generate_204", 204),     # 小米
    ("http://www.gstatic.com/generate_204", 204),          # Google
    ("http://captive.apple.com/hotspot-detect.html", 200), # Apple
    ("http://www.msftconnecttest.com/connecttest.txt", 200), # Microsoft
    ("http://www.baidu.com", 200),                         # 百度
]

