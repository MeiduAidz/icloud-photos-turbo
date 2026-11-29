#!/bin/bash
# Pin iCloud API hostnames to fast nodes via /etc/hosts (temporary, revert when done!).
# Usage: sudo bash hosts_fix.sh on [IP ...] | sudo bash hosts_fix.sh off
# 把 iCloud 接口域名固定到握手快的节点（只在大批量下载期间用，下完必须还原）。
# 用法:  sudo bash hosts_fix.sh on [IP ...]     开启（不写 IP 用默认快节点）
#        sudo bash hosts_fix.sh off            还原
# 要改域名: sudo HOSTS_LIST="p57-content.icloud.com.cn gateway.icloud.com.cn" bash hosts_fix.sh on
# 先用 tls_probe.sh 选出握手 < 1s 的 IP 再填。写入的行都带 "# icloud-photos-fix" 标记，off 只删这些行。
set -e
TAG="# icloud-photos-fix"
HOSTS_LIST="${HOSTS_LIST:-p220-content.icloud.com.cn gateway.icloud.com.cn}"
MODE="$1"; shift || true
IPS="${*:-111.13.126.108 111.13.126.112}"
cp /etc/hosts "/etc/hosts.bak-icloudfix"
sed -i '' "/$TAG/d" /etc/hosts
if [ "$MODE" = "on" ]; then
  for ip in $IPS; do
    ok=1
    for h in $HOSTS_LIST; do
      t=$(curl -o /dev/null -s -m 10 --resolve "$h:443:$ip" -w "%{time_appconnect}" "https://$h/" || echo 0)
      echo "检查 $h @ $ip 握手 ${t}s"
      awk "BEGIN{exit !($t > 0 && $t < 2)}" || ok=0
    done
    if [ $ok = 1 ]; then echo "$ip $HOSTS_LIST $TAG" >> /etc/hosts; else echo "跳过 $ip（握手失败或太慢）"; fi
  done
  echo "已开启。"
else
  echo "已还原。"
fi
dscacheutil -flushcache; killall -HUP mDNSResponder
grep -n "$TAG" /etc/hosts || true
