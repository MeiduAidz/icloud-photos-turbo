#!/bin/bash
# Health check: processes, recent throughput, pause marker, hosts pin, API TLS handshake times.
# 一键体检：下载进度、各进程、暂停标记、hosts 修复、接口握手。巡检时先跑这个。
# 用法 / Usage: bash status.sh [脚本目录 / scripts dir]   默认为本脚本所在目录
W="${1:-$(cd "$(dirname "$0")" && pwd)}"
HOSTS_LIST="${HOSTS_LIST:-p220-content.icloud.com.cn gateway.icloud.com.cn}"
echo "== 进程 =="
for p in "Photos.app/Contents/MacOS/Photos" watchdog.py force_download.py cloudphotod monitor.py; do
  if pgrep -f "$p" >/dev/null; then echo "  运行中  $p"; else echo "  没运行  $p"; fi
done
echo "== 下载日志（最后 6 行）=="
tail -n 6 "$W/force_download.log" 2>/dev/null | sed 's/^/  /'
echo "== 守护进程 =="
tail -n 3 "$W/watchdog.log" 2>/dev/null | sed 's/^/  /'
cat "$W/watchdog_status.json" 2>/dev/null; echo
echo "== 监控统计（文件数, GB）=="
curl -s -m 5 http://localhost:8765/api/status | python3 -c '
import json,sys
d=json.load(sys.stdin); w=d.get("fs",{}).get("windows",{})
for k,v in w.items(): print("  最近 %s 秒:" % k, v)
print("  db:", d.get("db"))' 2>/dev/null || echo "  监控页没在运行"
echo "== 暂停标记 =="
# 图库路径优先从监控接口拿；不要通配 /Volumes/Macintosh HD（它指向系统根目录，会扫进 /net 等挂载点卡死）
LIB=$(curl -s -m 5 http://localhost:8765/api/status | python3 -c 'import json,sys; print(json.load(sys.stdin)["library"])' 2>/dev/null)
if [ -z "$LIB" ]; then
  LIB=$(cd "$W" && python3 -c 'from photoslib import find_library; print(find_library() or "")')
fi
echo "  图库: ${LIB:-没找到（外置硬盘可能没接上）}"
if [ -n "$LIB" ] && [ -e "$LIB/resources/cpl/cloudsync.noindex/pauseICloudPhotos" ]; then echo "  有暂停标记！同步被暂停"; else echo "  无（正常）"; fi
echo "== hosts 修复 =="
grep "icloud-photos-fix" /etc/hosts || echo "  未开启"
echo "== 接口握手（> 2s 就是慢节点）=="
for h in $HOSTS_LIST; do
  curl -o /dev/null -s -m 15 -w "  $h ip=%{remote_ip} tcp=%{time_connect} tls=%{time_appconnect}\n" "https://$h/"
done
