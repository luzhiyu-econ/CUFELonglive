#!/usr/bin/env python3
"""
CUFE Campus WiFi Auto-Login
中央财经大学校园网自动登录程序

GitHub: https://github.com/yourname/cufe-wifi-autologin

特性：
- 多重网络检测机制
- 激进的重连策略
- 支持 macOS launchd / Linux systemd
"""

import requests
import time
import socket
import os
import re
import json
import logging
import signal
import sys
import platform
from typing import Optional, Dict, Any
from logging.handlers import RotatingFileHandler
from pathlib import Path

# ================= 加载配置 =================

# 获取脚本所在目录
SCRIPT_DIR = Path(__file__).parent.resolve()

# 尝试加载配置文件
try:
    from config import *
except ImportError:
    # 如果没有 config.py，尝试从环境变量加载
    USERNAME = os.environ.get("CAMPUS_USERNAME", "")
    PASSWORD = os.environ.get("CAMPUS_PASSWORD", "")
    DRCOM_HOST = os.environ.get("CAMPUS_HOST", "10.13.13.2")
    DRCOM_PORT = int(os.environ.get("CAMPUS_PORT", "801"))
    
    # 默认配置
    CHECK_INTERVAL = 15
    HEARTBEAT_INTERVAL = 300
    MAX_RETRY = 10
    RETRY_INTERVAL_BASE = 3
    RETRY_INTERVAL_MAX = 60
    REQUEST_TIMEOUT = 5
    CONNECTIVITY_CHECK_TIMEOUT = 3
    CONNECTIVITY_CHECK_URLS = [
        ("http://connect.rom.miui.com/generate_204", 204),
        ("http://www.gstatic.com/generate_204", 204),
        ("http://captive.apple.com/hotspot-detect.html", 200),
        ("http://www.msftconnecttest.com/connecttest.txt", 200),
        ("http://www.baidu.com", 200),
    ]

# 验证必要配置
if not USERNAME or not PASSWORD:
    print("错误: 未配置账号密码！")
    print("")
    print("请选择以下方式之一配置：")
    print("  1. 复制 config.example.py 为 config.py 并填写账号密码")
    print("  2. 设置环境变量 CAMPUS_USERNAME 和 CAMPUS_PASSWORD")
    print("")
    print("示例:")
    print("  cp config.example.py config.py")
    print("  # 编辑 config.py 填写账号密码")
    print("  python3 autologin.py login")
    sys.exit(1)

# API 端点
LOGIN_URL = f"http://{DRCOM_HOST}:{DRCOM_PORT}/eportal/portal/login"
LOGOUT_URL = f"http://{DRCOM_HOST}:{DRCOM_PORT}/eportal/portal/logout"

# 日志文件路径（跨平台）
if platform.system() == "Darwin":  # macOS
    LOG_DIR = Path.home() / "Library" / "Logs"
elif platform.system() == "Linux":
    LOG_DIR = Path("/var/log") if os.access("/var/log", os.W_OK) else Path.home() / ".local" / "log"
else:
    LOG_DIR = SCRIPT_DIR

LOG_FILE = LOG_DIR / "campus_autologin.log"
LOG_MAX_SIZE = 5 * 1024 * 1024  # 5MB
LOG_BACKUP_COUNT = 3

# ================= 日志配置 =================

def setup_logging(verbose: bool = False, log_to_file: bool = True):
    """配置日志系统"""
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.handlers.clear()
    
    formatter = logging.Formatter(
        '%(asctime)s [%(levelname)s] %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # 控制台输出
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.DEBUG if verbose else logging.INFO)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    # 文件输出
    if log_to_file:
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                str(LOG_FILE),
                maxBytes=LOG_MAX_SIZE,
                backupCount=LOG_BACKUP_COUNT
            )
            file_handler.setLevel(logging.DEBUG)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        except Exception as e:
            logger.warning(f"无法创建日志文件: {e}")
    
    return logger

logger = logging.getLogger(__name__)

# ================= 全局状态 =================
last_heartbeat_time = 0
consecutive_failures = 0
running = True

def signal_handler(signum, frame):
    global running
    logger.info(f"收到信号 {signum}，正在退出...")
    running = False

signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

# ================= 核心功能 =================

def get_local_ip() -> str:
    """自动获取本机用于连接校园网的内网 IP"""
    # 方法1: UDP 探测
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(2)
        s.connect((DRCOM_HOST, DRCOM_PORT))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith('127.'):
            return ip
    except Exception:
        pass
    
    # 方法2: 默认网关
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(2)
        s.connect(('8.8.8.8', 53))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith('127.'):
            return ip
    except Exception:
        pass
    
    # 方法3: macOS 特定
    if platform.system() == "Darwin":
        try:
            import subprocess
            result = subprocess.run(
                ['ipconfig', 'getifaddr', 'en0'],
                capture_output=True, text=True, timeout=5
            )
            ip = result.stdout.strip()
            if ip and not ip.startswith('127.'):
                return ip
        except Exception:
            pass
    
    return ''


def parse_jsonp_response(text: str) -> Optional[Dict[str, Any]]:
    """解析 Dr.COM 返回的 JSONP 格式响应"""
    if not text:
        return None
    match = re.search(r'\w+\((.*)\)', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            return None
    return None


def check_single_url(url: str, expected_code: int) -> bool:
    """检测单个 URL 的连通性"""
    try:
        response = requests.get(
            url,
            timeout=CONNECTIVITY_CHECK_TIMEOUT,
            allow_redirects=False
        )
        return response.status_code == expected_code
    except:
        return False


def check_internet_connectivity() -> bool:
    """检测是否能访问外网"""
    for url, expected_code in CONNECTIVITY_CHECK_URLS:
        if check_single_url(url, expected_code):
            return True
    return False


def check_portal_reachable() -> bool:
    """检测认证服务器是否可达"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(3)
        result = s.connect_ex((DRCOM_HOST, DRCOM_PORT))
        s.close()
        return result == 0
    except:
        return False


def do_login_request(current_ip: str) -> Dict[str, Any]:
    """发送登录请求"""
    params = {
        'callback': 'dr1003',
        'login_method': '1',
        'user_account': USERNAME,
        'user_password': PASSWORD,
        'wlan_user_ip': current_ip,
        'wlan_user_ipv6': '',
        'wlan_user_mac': '000000000000',
        'wlan_ac_ip': '',
        'wlan_ac_name': '',
        'jsVersion': '4.2.1',
        'terminal_type': '3',
        'lang': 'en',
        'v': str(int(time.time() * 1000) % 100000)
    }

    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
        "Referer": f"http://{DRCOM_HOST}/",
        "Accept": "*/*",
        "Connection": "close",
    }

    try:
        response = requests.get(
            LOGIN_URL,
            params=params,
            headers=headers,
            timeout=REQUEST_TIMEOUT
        )
        
        if response.status_code == 200:
            content = response.text
            data = parse_jsonp_response(content)
            
            if data:
                result = data.get('result')
                msg = data.get('msg', '')
                
                if result == 1:
                    return {'success': True, 'message': msg or '登录成功', 'data': data}
                elif result == 0:
                    lower_msg = msg.lower()
                    if any(x in lower_msg for x in ['already', 'online', '已在线', '已经在线']):
                        return {'success': True, 'message': '已在线', 'data': data}
                    else:
                        return {'success': False, 'message': msg or '登录失败', 'data': data}
                else:
                    return {'success': False, 'message': f'未知结果: {result}', 'data': data}
            else:
                if 'success' in content.lower():
                    return {'success': True, 'message': '登录成功', 'data': None}
                return {'success': False, 'message': '无法解析响应', 'data': None}
        else:
            return {'success': False, 'message': f'HTTP {response.status_code}', 'data': None}
            
    except requests.exceptions.Timeout:
        return {'success': False, 'message': '请求超时', 'data': None}
    except requests.exceptions.ConnectionError as e:
        return {'success': False, 'message': f'连接失败', 'data': None}
    except Exception as e:
        return {'success': False, 'message': f'异常: {e}', 'data': None}


def login() -> bool:
    """执行登录操作"""
    current_ip = get_local_ip()
    if not current_ip:
        logger.error("无法获取本机 IP")
        return False
    
    logger.info(f"本机 IP: {current_ip}，正在登录...")
    result = do_login_request(current_ip)
    
    if result['success']:
        logger.info(f"✅ {result['message']}")
        return True
    else:
        logger.warning(f"⚠️ {result['message']}")
        return False


def login_with_retry(max_retry: int = None) -> bool:
    """带指数退避的重试登录"""
    global consecutive_failures
    max_retry = max_retry or MAX_RETRY
    
    for attempt in range(1, max_retry + 1):
        logger.info(f"第 {attempt}/{max_retry} 次登录尝试...")
        
        if login():
            consecutive_failures = 0
            return True
        
        if attempt < max_retry:
            wait_time = min(RETRY_INTERVAL_BASE * (2 ** (attempt - 1)), RETRY_INTERVAL_MAX)
            logger.info(f"等待 {wait_time} 秒后重试...")
            
            for _ in range(int(wait_time)):
                if not running:
                    return False
                time.sleep(1)
    
    consecutive_failures += 1
    logger.error(f"❌ 达到最大重试次数，连续失败: {consecutive_failures}")
    return False


def aggressive_reconnect():
    """激进重连模式"""
    logger.warning("启动激进重连模式...")
    
    strategies = [
        ("标准登录", lambda: login()),
        ("等待后重试", lambda: (time.sleep(10), login())[1]),
        ("先检测 Portal", lambda: check_portal_reachable() and login()),
    ]
    
    for name, strategy in strategies:
        logger.info(f"尝试策略: {name}")
        try:
            if strategy():
                logger.info(f"✅ 策略 '{name}' 成功")
                return True
        except Exception as e:
            logger.debug(f"策略 '{name}' 异常: {e}")
        
        if not running:
            return False
        time.sleep(5)
    
    return False


def logout() -> bool:
    """执行登出操作"""
    current_ip = get_local_ip()
    
    params = {
        'callback': 'dr1004',
        'wlan_user_ip': current_ip,
        'wlan_user_ipv6': '',
        'wlan_user_mac': '000000000000',
        'jsVersion': '4.2.1',
    }

    try:
        response = requests.get(LOGOUT_URL, params=params, timeout=REQUEST_TIMEOUT)
        if response.status_code == 200:
            logger.info("✅ 登出成功")
            return True
        return False
    except Exception as e:
        logger.error(f"登出异常: {e}")
        return False


def perform_heartbeat():
    """心跳保活"""
    global last_heartbeat_time
    
    current_time = time.time()
    if current_time - last_heartbeat_time < HEARTBEAT_INTERVAL:
        return
    
    logger.debug("发送心跳登录...")
    if login():
        last_heartbeat_time = current_time


def monitor_and_reconnect():
    """持续监控网络状态，断线时自动重连"""
    global running, last_heartbeat_time, consecutive_failures
    
    logger.info("=" * 60)
    logger.info("Dr.COM 校园网自动登录守护程序 - 高可用版本")
    logger.info("=" * 60)
    logger.info(f"用户: {USERNAME}")
    logger.info(f"服务器: {DRCOM_HOST}:{DRCOM_PORT}")
    logger.info(f"检测间隔: {CHECK_INTERVAL}s | 心跳间隔: {HEARTBEAT_INTERVAL}s")
    logger.info(f"日志文件: {LOG_FILE}")
    logger.info("=" * 60)

    # 启动时立即登录
    logger.info("启动时执行初始登录...")
    if login_with_retry():
        last_heartbeat_time = time.time()
    else:
        logger.warning("初始登录失败，进入监控循环继续尝试...")

    check_count = 0
    
    while running:
        try:
            for _ in range(CHECK_INTERVAL):
                if not running:
                    break
                time.sleep(1)
            
            if not running:
                break
            
            check_count += 1
            internet_ok = check_internet_connectivity()
            
            if internet_ok:
                if check_count % 20 == 0:
                    logger.info(f"✅ 网络正常 (已检测 {check_count} 次)")
                else:
                    logger.debug("网络正常")
                
                consecutive_failures = 0
                perform_heartbeat()
                continue
            
            logger.warning("⚠️ 检测到外网不通，正在诊断...")
            
            portal_ok = check_portal_reachable()
            logger.info(f"  - Portal 可达: {'是' if portal_ok else '否'}")
            
            if not portal_ok:
                logger.error("认证服务器不可达，可能是物理网络问题")
                logger.info(f"等待 {CHECK_INTERVAL} 秒后重试...")
                continue
            
            logger.info("尝试重新登录...")
            
            if login_with_retry():
                logger.info("✅ 重连成功！")
                last_heartbeat_time = time.time()
                
                time.sleep(2)
                if check_internet_connectivity():
                    logger.info("✅ 外网连通性已恢复")
                else:
                    logger.warning("登录成功但外网仍不通，可能是上游问题")
            else:
                logger.warning("普通重连失败，尝试激进策略...")
                if aggressive_reconnect():
                    logger.info("✅ 激进重连成功！")
                    last_heartbeat_time = time.time()
                else:
                    logger.error(f"❌ 所有重连策略失败 (连续失败: {consecutive_failures})")
                    
                    if consecutive_failures > 5:
                        extra_wait = min(consecutive_failures * 10, 300)
                        logger.info(f"连续失败过多，额外等待 {extra_wait} 秒...")
                        for _ in range(extra_wait):
                            if not running:
                                break
                            time.sleep(1)
                        
        except Exception as e:
            logger.error(f"监控循环异常: {e}")
            time.sleep(5)
    
    logger.info("监控程序已停止")


def print_status():
    """打印当前状态"""
    logger.info("=" * 40)
    logger.info("当前网络状态诊断")
    logger.info("=" * 40)
    
    ip = get_local_ip()
    logger.info(f"本机 IP: {ip or '未获取到'}")
    
    portal = check_portal_reachable()
    logger.info(f"Portal 可达: {'✅ 是' if portal else '❌ 否'}")
    
    internet = check_internet_connectivity()
    logger.info(f"外网连通: {'✅ 正常' if internet else '❌ 不通'}")
    
    if internet:
        logger.info("认证状态: ✅ 已认证（外网可访问）")
    elif portal:
        logger.info("认证状态: ❌ 未认证（需要登录）")
    else:
        logger.info("认证状态: ⚠️ 未知（网络不可达）")
    
    logger.info("=" * 40)
    logger.info("外网检测点详情:")
    for url, expected in CONNECTIVITY_CHECK_URLS:
        ok = check_single_url(url, expected)
        logger.info(f"  {'✅' if ok else '❌'} {url}")


# ================= 主程序入口 =================

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Dr.COM 校园网自动登录工具 - 高可用版本",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  %(prog)s login           # 单次登录
  %(prog)s status          # 查看状态
  %(prog)s monitor         # 持续监控（推荐）
  %(prog)s monitor -v      # 详细日志模式

配置方式:
  1. 复制 config.example.py 为 config.py 并填写账号密码
  2. 或设置环境变量 CAMPUS_USERNAME 和 CAMPUS_PASSWORD
        """
    )
    parser.add_argument(
        'action',
        nargs='?',
        default='login',
        choices=['login', 'logout', 'status', 'monitor'],
        help='执行动作: login(登录), logout(登出), status(状态), monitor(监控)'
    )
    parser.add_argument('-v', '--verbose', action='store_true', help='详细日志')
    parser.add_argument('--no-file-log', action='store_true', help='不写日志文件')
    
    args = parser.parse_args()
    setup_logging(verbose=args.verbose, log_to_file=not args.no_file_log)
    
    if args.action == 'login':
        sys.exit(0 if login_with_retry() else 1)
    elif args.action == 'logout':
        sys.exit(0 if logout() else 1)
    elif args.action == 'status':
        print_status()
    elif args.action == 'monitor':
        monitor_and_reconnect()

