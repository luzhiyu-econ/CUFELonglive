#!/bin/bash
#
# 校园网自动登录 - 一键安装脚本
# 支持 macOS (launchd) 和 Linux (systemd)
#

set -e

# 颜色
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON_SCRIPT="$SCRIPT_DIR/autologin.py"
CONFIG_FILE="$SCRIPT_DIR/config.py"
CONFIG_EXAMPLE="$SCRIPT_DIR/config.example.py"

echo -e "${BLUE}"
echo "========================================"
echo "  校园网自动登录 - 安装向导"
echo "========================================"
echo -e "${NC}"

# 检测操作系统
OS="$(uname -s)"
echo -e "检测到操作系统: ${GREEN}$OS${NC}"

# 检查 Python
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}错误: 未找到 python3，请先安装 Python 3${NC}"
    exit 1
fi

PYTHON_VERSION=$(python3 --version 2>&1)
echo -e "Python 版本: ${GREEN}$PYTHON_VERSION${NC}"

# 检查 pip 和 requests
echo ""
echo -e "${BLUE}[1/4] 检查依赖...${NC}"

if ! python3 -c "import requests" 2>/dev/null; then
    echo "正在安装 requests 库..."
    pip3 install requests --quiet
    echo -e "${GREEN}✓ requests 已安装${NC}"
else
    echo -e "${GREEN}✓ requests 已存在${NC}"
fi

# 检查/创建配置文件
echo ""
echo -e "${BLUE}[2/4] 配置账号...${NC}"

if [ ! -f "$CONFIG_FILE" ]; then
    echo "未找到配置文件，正在创建..."
    cp "$CONFIG_EXAMPLE" "$CONFIG_FILE"
    
    echo ""
    echo -e "${YELLOW}请输入你的校园网账号和密码:${NC}"
    read -p "学号: " USERNAME
    read -s -p "密码: " PASSWORD
    echo ""
    
    # 替换配置文件中的占位符
    if [[ "$OS" == "Darwin" ]]; then
        sed -i '' "s/USERNAME = \"你的学号\"/USERNAME = \"$USERNAME\"/" "$CONFIG_FILE"
        sed -i '' "s/PASSWORD = \"你的密码\"/PASSWORD = \"$PASSWORD\"/" "$CONFIG_FILE"
    else
        sed -i "s/USERNAME = \"你的学号\"/USERNAME = \"$USERNAME\"/" "$CONFIG_FILE"
        sed -i "s/PASSWORD = \"你的密码\"/PASSWORD = \"$PASSWORD\"/" "$CONFIG_FILE"
    fi
    
    echo -e "${GREEN}✓ 配置文件已创建${NC}"
else
    echo -e "${GREEN}✓ 配置文件已存在${NC}"
fi

# 测试登录
echo ""
echo -e "${BLUE}[3/4] 测试登录...${NC}"

if python3 "$PYTHON_SCRIPT" login --no-file-log; then
    echo -e "${GREEN}✓ 登录测试成功${NC}"
else
    echo -e "${YELLOW}⚠ 登录测试失败，请检查配置后重试${NC}"
    echo "  配置文件: $CONFIG_FILE"
fi

# 安装系统服务
echo ""
echo -e "${BLUE}[4/4] 安装系统服务...${NC}"

if [[ "$OS" == "Darwin" ]]; then
    # macOS - launchd
    PLIST_NAME="com.campus.autologin.plist"
    PLIST_DST="$HOME/Library/LaunchAgents/$PLIST_NAME"
    
    # 如果服务已存在，先停止
    if launchctl list 2>/dev/null | grep -q "com.campus.autologin"; then
        echo "检测到服务已存在，正在更新..."
        launchctl unload "$PLIST_DST" 2>/dev/null || true
    fi
    
    # 创建 LaunchAgents 目录
    mkdir -p "$HOME/Library/LaunchAgents"
    
    # 生成 plist 文件
    cat > "$PLIST_DST" << EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.campus.autologin</string>
    <key>ProgramArguments</key>
    <array>
        <string>$(which python3)</string>
        <string>$PYTHON_SCRIPT</string>
        <string>monitor</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <dict>
        <key>SuccessfulExit</key>
        <false/>
        <key>NetworkState</key>
        <true/>
    </dict>
    <key>ThrottleInterval</key>
    <integer>5</integer>
    <key>WorkingDirectory</key>
    <string>$SCRIPT_DIR</string>
    <key>StandardOutPath</key>
    <string>$HOME/Library/Logs/campus_autologin_stdout.log</string>
    <key>StandardErrorPath</key>
    <string>$HOME/Library/Logs/campus_autologin_stderr.log</string>
    <key>LowPriorityIO</key>
    <true/>
    <key>ProcessType</key>
    <string>Background</string>
</dict>
</plist>
EOF
    
    # 加载服务
    launchctl load "$PLIST_DST"
    
    echo -e "${GREEN}✓ macOS 服务已安装${NC}"
    
    SERVICE_CMD_START="launchctl load ~/Library/LaunchAgents/$PLIST_NAME"
    SERVICE_CMD_STOP="launchctl unload ~/Library/LaunchAgents/$PLIST_NAME"
    SERVICE_CMD_STATUS="launchctl list | grep campus"
    LOG_PATH="$HOME/Library/Logs/campus_autologin.log"

elif [[ "$OS" == "Linux" ]]; then
    # Linux - systemd (用户级服务)
    SERVICE_NAME="campus-autologin"
    SERVICE_DIR="$HOME/.config/systemd/user"
    SERVICE_FILE="$SERVICE_DIR/$SERVICE_NAME.service"
    
    # 创建 systemd 用户目录
    mkdir -p "$SERVICE_DIR"
    
    # 生成 service 文件
    cat > "$SERVICE_FILE" << EOF
[Unit]
Description=Campus Network Auto Login
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=$(which python3) $PYTHON_SCRIPT monitor
WorkingDirectory=$SCRIPT_DIR
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
EOF
    
    # 重载 systemd
    systemctl --user daemon-reload
    
    # 启用并启动服务
    systemctl --user enable "$SERVICE_NAME"
    systemctl --user start "$SERVICE_NAME"
    
    # 允许用户服务在未登录时运行
    loginctl enable-linger "$USER" 2>/dev/null || true
    
    echo -e "${GREEN}✓ Linux 服务已安装${NC}"
    
    SERVICE_CMD_START="systemctl --user start $SERVICE_NAME"
    SERVICE_CMD_STOP="systemctl --user stop $SERVICE_NAME"
    SERVICE_CMD_STATUS="systemctl --user status $SERVICE_NAME"
    LOG_PATH="$HOME/.local/log/campus_autologin.log"
else
    echo -e "${YELLOW}⚠ 不支持的操作系统，跳过服务安装${NC}"
    echo "  你可以手动运行: python3 $PYTHON_SCRIPT monitor"
    exit 0
fi

# 完成
echo ""
echo -e "${GREEN}========================================"
echo "  ✅ 安装完成！"
echo "========================================${NC}"
echo ""
echo "常用命令:"
echo "  查看状态:  $SERVICE_CMD_STATUS"
echo "  停止服务:  $SERVICE_CMD_STOP"
echo "  启动服务:  $SERVICE_CMD_START"
echo "  查看日志:  tail -f $LOG_PATH"
echo ""
echo "配置文件:    $CONFIG_FILE"
echo "卸载脚本:    $SCRIPT_DIR/uninstall.sh"

