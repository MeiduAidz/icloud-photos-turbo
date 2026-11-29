#!/bin/bash
# 双击停止全部：守护进程、各路下载、监控页。/ Double-click to stop the watchdog, all workers and the dashboard.
pkill -f "watchdog.py"; pkill -f "force_download.py"; pkill -f "osascript.*Photos"; pkill -f "monitor.py"
echo "已停止 / Stopped."
