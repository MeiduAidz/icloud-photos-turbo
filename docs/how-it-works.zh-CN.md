# 原理与诊断手册

[English](how-it-works.md) | 简体中文

## 1. 后台下载为什么被限速

iCloud 照片的后台下载由 `cloudphotod` 发起，交给 `dasd` 当成"可延后任务"调度
（`com.apple.cloudphotod.sync.discretionary`，Maintenance 类，有预算）。
预算用完或运行时间到了，就会因为 `RuntimeLimitation` 被挂起，冷却 300 秒；`nsurlsessiond` 的下载任务同样是 discretionary 的。

验证方法：
```bash
/usr/bin/log show --last 30m --predicate 'process == "dasd" AND eventMessage CONTAINS "cloudphotod"' | tail -100
```
如果看到 `discretionary`、`Budgeted`、`RuntimeLimitation`、`cool-off`，说明就是这个原因。

解决办法：不依赖后台同步，改用导出原件的方式：
```applescript
export {media item id "UUID/L0/001", ...} to POSIX file "/tmp/x" with using originals
```
导出属于用户发起的请求，「照片」会以高优先级下载。注意 media item id 的格式是 `UUID/L0/001`。

## 2. 查还缺多少原件（只读）

```sql
-- sqlite3 "file:<图库>/database/Photos.sqlite?mode=ro"
SELECT COUNT(*), SUM(COALESCE(r.ZDATALENGTH,0))/1e9 AS GB
FROM ZINTERNALRESOURCE r JOIN ZASSET a ON a.Z_PK = r.ZASSET
WHERE r.ZTRASHEDSTATE = 0 AND a.ZTRASHEDSTATE = 0
  AND r.ZDATASTORESUBTYPE = 1          -- 原件
  AND r.ZRESOURCETYPE IN (0, 1)        -- 0 照片, 1 视频
  AND r.ZLOCALAVAILABILITY <> 1;       -- 1 = 已在本地
```

## 3. 判断瓶颈在哪

先用 `scripts/req_concurrency.py` 分析 `cloudd`/`nsurlsessiond` 的日志：

| 现象 | 结论 | 处理 |
|---|---|---|
| 请求时间占比约 100%，平均并发约 2，单请求 1–2 秒 | 单路串行，被延迟卡住 | 增加路数（`WORKERS`） |
| 有大段空闲 | 「照片」/AppleScript 卡住，或者被系统限流 | 看 `force_download.log`，必要时重启「照片」 |
| 每张照片都要 5 秒以上，而 TCP 很快 | TLS 握手慢，节点有问题 | `tls_probe.sh`，然后 `hosts_fix.sh` |

接口节点测试：
```bash
curl -o /dev/null -s -w "tcp=%{time_connect} tls=%{time_appconnect}\n" https://gateway.icloud.com.cn/
```
- TCP 快、TLS 慢：节点本身有问题，换 IP。
- TCP 也慢：线路问题，换 IP 帮助不大。

换 DNS 通常没用，因为各家 DNS 解析出来的都是同一组节点。

查看实际用的是哪个接口域名（非中国区账号会不同）：
```bash
/usr/bin/log show --last 10m --predicate 'process == "cloudd"' | grep -o 'p[0-9]*-content[^ ]*' | sort -u
```

## 4. 实测数据（好几 TB 的图库，中国区账号，海外网络）

| 阶段 | 速度 |
|---|---|
| 只靠后台同步 | 10–20 GB/天 |
| 强制导出（单路），节点慢（握手 7 秒） | 25 张一批 420–500 秒 |
| 强制导出 + 固定快节点（握手 0.5 秒） | 约 20 GB/小时；视频批次 6–15 MB/s |
| 进入小照片阶段，单路 | 约 1,100 个文件/小时，6 GB/小时 |
| 3 路并行 | 约 2,800 个文件/小时，35 GB/小时；24 小时 634 GB |

## 5. 常见坑

- zsh 里的 `log` 是内建命令，系统日志要用 `/usr/bin/log show`。
- `/Volumes/Macintosh HD` 是指向系统根目录的链接，在 shell 里通配 `/Volumes/*/*/...` 可能扫进 `/net` 卡死。
- AppleScript 里 `its` 是保留字，变量别用它。
- 同一时间只能运行一个 `watchdog.py`，两个同时跑会互相重启下载进程。
- 有些环境下，从非交互进程调用 osascript 控制「照片」会卡住；在"终端"里运行就正常。
