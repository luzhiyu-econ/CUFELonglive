#!/bin/bash
#
# 校园网自动登录 - 卸载脚本
#

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}"
echo "========================================"
echo "  校园网自动登录 - 卸载"
echo "========================================"
echo -e "${NC}"

OS="$(uname -s)"

if [[ "$OS" == "Darwin" ]]; then
    # macOS
    PLIST_NAME="com.campus.autologin.plist"
    PLIST_PATH="$HOME/Library/LaunchAgents/$PLIST_NAME"
    
    if [ -f "$PLIST_PATH" ]; then
        echo "正在停止服务..."
        launchctl unload "$PLIST_PATH" 2>/dev/null || true
        
        echo "正在删除服务配置..."
        rm -f "$PLIST_PATH"
        
        echo -e "${GREEN}✓ macOS 服务已卸载${NC}"
    else
        echo "服务未安装"
    fi
    
    LOG_DIR="$HOME/Library/Logs"
    
elif [[ "$OS" == "Linux" ]]; then
    # Linux
    SERVICE_NAME="campus-autologin"
    SERVICE_FILE="$HOME/.config/systemd/user/$SERVICE_NAME.service"
    
    if [ -f "$SERVICE_FILE" ]; then
        echo "正在停止服务..."
        systemctl --user stop "$SERVICE_NAME" 2>/dev/null || true
        systemctl --user disable "$SERVICE_NAME" 2>/dev/null || true
        
        echo "正在删除服务配置..."
        rm -f "$SERVICE_FILE"
        systemctl --user daemon-reload
        
        echo -e "${GREEN}✓ Linux 服务已卸载${NC}"
    else
        echo "服务未安装"
    fi
    
    LOG_DIR="$HOME/.local/log"
fi

echo ""
echo "日志文件保留在: $LOG_DIR/campus_autologin*.log"
echo ""
read -p "是否删除日志文件? [y/N] " -n 1 -r
echo ""
if [[ $REPLY =~ ^[Yy]$ ]]; then
    rm -f "$LOG_DIR"/campus_autologin*.log
    echo -e "${GREEN}✓ 日志已删除${NC}"
fi

echo ""
echo -e "${GREEN}卸载完成${NC}"
echo ""
echo "注意: 配置文件 config.py 已保留，如需完全删除请手动执行:"
echo "  rm -rf $(dirname "$0")"

