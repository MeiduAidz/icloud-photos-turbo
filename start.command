#!/bin/bash
# 双击启动：打开监控页 + 启动守护进程（3 路并行强制下载）。
# Double-click to start: opens the live dashboard and starts the watchdog (3 parallel download workers).
cd "$(dirname "$0")/scripts" || exit 1
if pgrep -f "python3 -u watchdog.py" >/dev/null; then
  echo "已经在运行，显示下载日志（Ctrl-C 只退出查看） / Already running, tailing the log (Ctrl-C only stops viewing)"
  open http://localhost:8765
  exec tail -n 20 -f force_download.log
fi
if ! curl -s -o /dev/null http://localhost:8765/api/status; then
  nohup python3 monitor.py > monitor.out 2>&1 &
fi
( for i in $(seq 1 30); do curl -s -o /dev/null http://localhost:8765/api/status && { open http://localhost:8765; break; }; sleep 1; done ) &
echo "守护进程运行中。完全停止请双击 stop.command / Watchdog running. Double-click stop.command to stop everything."
exec python3 -u watchdog.py
