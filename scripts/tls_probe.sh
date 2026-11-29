#!/bin/bash
# Probe TCP/TLS handshake time of iCloud API hosts on every candidate IP to find slow vs fast nodes.
# Usage: bash tls_probe.sh [host ...]   (handshake > 2s = slow node)
# 测 iCloud 接口域名在各个节点上的 TCP 连接 / TLS 握手耗时，找出慢节点和快节点。
# 用法: bash tls_probe.sh                         # 默认测中国区两个接口域名
#       bash tls_probe.sh p57-content.icloud.com  # 指定域名（可多个）
# 判断: 握手 > 2s 就是慢节点（本次实测慢节点 7s，快节点 0.5s）。
# 输出每行: 域名 IP TCP连接秒 TLS握手秒 网络名 [当前系统解析到的]
HOSTS="${*:-p220-content.icloud.com.cn gateway.icloud.com.cn}"
RESOLVERS="8.8.8.8 1.1.1.1 114.114.114.114 223.5.5.5 119.29.29.29 180.76.76.76 208.67.222.222"
# 以往测过的快节点，一起测（可能失效，以实测为准）
KNOWN_GOOD="111.13.126.108 111.13.126.112 112.65.66.10"
for H in $HOSTS; do
  cur=$(dscacheutil -q host -a name "$H" 2>/dev/null | awk '/ip_address/{print $2; exit}')
  ips=$( (for r in $RESOLVERS; do dig +short +time=3 A "$H" @"$r"; done; for i in $KNOWN_GOOD; do echo "$i"; done; echo "$cur") \
        | grep -E '^[0-9]+(\.[0-9]+){3}$' | sort -u)
  for ip in $ips; do
    t=$(curl -o /dev/null -s -m 15 --resolve "$H:443:$ip" -w "%{time_connect} %{time_appconnect}" "https://$H/")
    case "$t" in *" 0.000000"|"") t="${t:-0 0} 握手失败" ;; esac
    net=$(whois "$ip" 2>/dev/null | grep -im1 netname | awk '{print $2}')
    mark=""; [ "$ip" = "$cur" ] && mark="<- 当前解析"
    echo "$H $ip $t $net $mark"
  done | sort -k4 -n
  echo
done
