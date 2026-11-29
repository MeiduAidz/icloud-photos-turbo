---
name: icloud-photos-download
description: 解决 Mac「照片」从 iCloud 下载原件（"下载原件到这台 Mac"）太慢、卡住、停在某个量不动、几天才下几十 GB 的问题，并把下载一路盯到完成。适用于：iCloud 照片同步停滞或很慢、图库在外置硬盘上要把几百 GB 到几 TB 原件全部拉到本地、中国区（云上贵州）iCloud 账号在海外下载慢、想强制或加速照片下载、需要监控照片下载进度或做定时巡检。只要用户提到照片/iCloud 图库同步慢、下不完、卡住、暂停、要加速或要监控，即使没说"原件"，也用这个 skill。
---

# iCloud 照片原件下载：诊断、加速、守护

这是一次真实排障沉淀下来的流程。当时的情况：中国区账号、人在海外、多 TB 图库在外置硬盘，
后台同步一天只下 10–20 GB。用下面的方法提到了约 20 GB/小时（视频批次能到 15 MB/s）。

## 为什么慢（先理解，再动手）

慢通常是下面三层叠在一起，要逐层排除：

1. **后台下载被系统限流。** cloudphotod 的后台下载是 dasd 的"可延后任务"
   （`com.apple.cloudphotod.sync.discretionary`，Maintenance 类，有预算）。它会因为 RuntimeLimitation
   被挂起，冷却 300 秒；nsurlsessiond 的任务也是 discretionary。所以"照片"开着也下得很慢、时停时走。
   把"照片"放到前台只能缓解一点。
2. **暂停标记。** 图库里的 `resources/cpl/cloudsync.noindex/pauseICloudPhotos` 存在时，同步直接暂停。
   低电量、"照片"里点过暂停、某些清理工具都可能留下它。
3. **接口节点很慢。** 这是最隐蔽的一层。中国区接口域名（`p220-content.icloud.com.cn`、`gateway.icloud.com.cn`）
   被所有 DNS 解析到 112.19.142.x（CMNET），那里 TCP 连接只要 0.27 秒，TLS 握手却要约 7 秒。
   每个文件都要先请求接口，所以小文件基本全耗在握手上。111.13.126.x（北京移动）只要 0.5 秒。
   真正传数据的域名（`*.icloud-content.com.cn`、腾讯云 COS 加速域名）不慢，不用动。

## 标准流程

脚本在 GitHub 仓库 yongmaoqi1988/icloud-photos-turbo 的 `scripts/` 目录（先 clone，下面用 `<本仓库>` 指代它）。双击仓库根目录的 `start.command` 可一键启动守护进程和监控页。
脚本会自动在 `/Volumes/*/` 下找最大的 `.photoslibrary`。

### 第 1 步：体检（每次都先做）

```bash
bash <本仓库>/scripts/status.sh
```

逐项看：

- **外置硬盘是否挂载。**
- **"照片"是否运行。**
- **暂停标记是否存在。**
- **最近 10 分钟、1 小时的下载量。**
- **接口握手时间。**

如果监控页没在跑，在 terminal 面板里启动 `python3 monitor.py`（localhost:8765）。

### 第 2 步：解除阻塞（用户权限内就能做）

- **暂停标记存在：** 把它移到 `backup/pauseICloudPhotos.<时间>`，不要删，便于回溯。
- **"照片"没开：** 运行 `open -g -a Photos`。
- **确认图库设置是"下载原件到这台 Mac"。** 不要改成"优化 Mac 储存空间"，那样会删本地原件。

### 第 3 步：强制高优先级下载（核心加速手段）

`force_download.py` 的原理是让"照片"用 AppleScript 导出未修改的原件：

```
export mlist to POSIX file "<临时目录>" with using originals
```

导出属于用户发起的请求，会立刻高优先级下载原件。原件留在图库里，临时副本导出完就删。
它按拍摄时间从新到旧，每批 25 个或最多 3 GB，失败的过 6 小时重试。OSXPhotos 用的也是这个机制。

**一定在 terminal 面板（`run_in_terminal`）里跑 osascript 相关的东西。** 从 Bash 工具里调用时，
`media item id` 查询会卡死（实测 120 秒超时）。

启动方式：在 terminal 面板运行 `python3 -u watchdog.py`。守护进程会自动拉起 `force_download.py`
（用 caffeinate 防止休眠），并每分钟检查：

- **暂停标记**：出现就移走。
- **"照片"**：没开就打开。
- **下载脚本**：挂了就重启。
- **停滞**：originals 超过 20 分钟没有新文件，就逐级恢复：
  1. 重启脚本。
  2. 再重启"照片"。
  3. 再 `killall cloudphotod`。

  每级之间冷却 15 分钟。

先跑 `python3 force_download.py --test 3` 确认能导出，再交给守护进程。

**多路并行（默认 3 路）。** 守护进程按 `watchdog.py` 里的 `WORKERS` 同时拉起几路
`force_download.py --worker k --of K`。各路按 UUID 哈希分份，互不重复，分别有自己的日志、状态和临时目录。
所有日志都出现"全部下载完成"才算下完。

为什么要并行：到了小照片阶段，单路导出同时只有约 2 个请求在跑，每个请求 1–2 秒，网络一直有活但吃不满带宽，
瓶颈是往返延迟。2026-11-28 实测，单路每小时约 1100 个文件、6 GB；3 路约 2800 个文件、35 GB，
6 小时累计从 88 GB 提到 231 GB。"照片"能同时处理多路导出，各路互不拖慢。

判断方法：

```bash
/usr/bin/log show --last 3m --style compact --predicate '(process == "cloudd" OR process == "nsurlsessiond")' > cl.txt
python3 scripts/req_concurrency.py cl.txt
```

- **请求时间占比接近 100%，平均并发约 2：** 加路数。
- **有大段空闲：** 问题不在并发，看第 4 步和 dasd 日志。

要改路数，就改 `WORKERS` 再重启守护进程，它启动时会先清掉旧的下载进程。
重启前先运行 `pgrep -fl watchdog.py`，**同一时间只能有一个守护进程**。定时巡检和手动操作都可能拉起它，两个同时跑会互相重启。

### 第 4 步：如果批次还是慢，查接口节点

判断标准：一批 25 张纯照片用时超过约 120 秒，或单张平均超过 5 秒，就怀疑节点。

```bash
bash <本仓库>/scripts/tls_probe.sh
```

如果当前解析的 IP 握手超过 2 秒，而别的 IP 握手不到 1 秒，就固定到快节点：

```bash
sudo bash <本仓库>/scripts/hosts_fix.sh on 111.13.126.108 111.13.126.112
```

注意几点：

- **IP 填探测出的快节点。** 默认值是 2026-11 测到的，可能会变。
- **脚本会先验证握手再写入**，只改带 `# icloud-photos-fix` 标记的行，并备份到 `/etc/hosts.bak-icloudfix`。
- **非中国区账号**的接口域名不同（如 `pXX-content.icloud.com`），用 `HOSTS_LIST=...` 覆盖。
  先用 `/usr/bin/log show --last 10m --predicate 'process == "cloudd"' | grep -o 'p[0-9]*-content[^ ]*' | sort -u`
  看实际用的是哪个。

sudo 需要密码，Claude 不能代输。做法是用 `run_in_terminal` 把命令打进一个 terminal 标签页，
然后让用户在那里输入密码。很多用户不会自己开终端跑命令，所以直接替他们打好命令。

改完后验证：重新跑 `status.sh`，看握手是否降到 1 秒以内，再看下一两批的用时。

### 第 5 步：持续监控

- **守护进程**：在 terminal 标签页里常驻。
- **定时巡检**：建一个 Claude 定时任务（如 `7 */2 * * *`），每 2 小时跑一次 `status.sh`。
  - **正常**：最近 1 小时 ≥ 2 GB 或 ≥ 100 个文件。
  - **停滞**：20 分钟没有新文件。
  - **出现异常**：按第 2–4 步排查，只在用户权限内修复，然后用 3–5 行中文汇报。
  - 定时任务只在 Claude 桌面应用开着时运行，提醒用户别关应用、别拔硬盘、别让 Mac 睡眠。
- **桌面快捷方式**：可以做 `.command` 文件让用户双击查看。

### 第 6 步：收尾

`force_download.log` 出现"全部下载完成"后，按顺序收尾：

1. **还原 hosts**：`sudo bash hosts_fix.sh off`，同样替用户打好命令，用户输密码。
   这一步不能漏，固定 IP 长期留着，节点一变 iCloud 就会连不上。
2. **停掉守护进程和定时任务。**
3. **删除临时导出目录** `<卷>/_photos_force_dl_tmp`，确认是空的再删。
4. **用监控页或 SQL 确认缺失数为 0。**

## 安全红线

- **数据库只读。** 只用 `?mode=ro` 打开 `Photos.sqlite`，绝不修改或删除 `Photos.sqlite` / `-wal`。
- **不改成"优化 Mac 储存空间"，不删 originals 里的任何文件。**
- **不代输密码。** sudo 一律由用户自己输。
- **hosts 修改是临时的。** 开启时就告诉用户下完要还原，并在项目记忆里记下来。

## 常见坑

- **`log` 被 zsh 占用。** 在 zsh 里 `log` 是内建命令，要写 `/usr/bin/log show`。
- **zsh 不分词。** `$(...)` 得到的 IP 列表在 zsh 里不会自动分词，多 IP 循环写成 bash 脚本文件再跑。
- **`its` 是保留字。** AppleScript 里 `its` 是保留字，变量名别用它。
- **media item id 格式**是 `"UUID/L0/001"`。
- **不能前台 sleep。** 等待用 `run_in_background` 加 until 循环。
- **别在 shell 里通配 `/Volumes/*/*/...`。** `/Volumes/Macintosh HD` 是指向系统根目录的链接，会扫进 `/net` 等自动挂载点卡死。图库路径从监控接口 `/api/status` 的 `library` 字段拿。

## 参考

- `<本仓库>/docs/how-it-works.zh-CN.md`：查缺失原件的 SQL、cloudphotod/dasd 日志命令、当时的实测数据。卡在诊断上时读它。
- `scripts/`：
  - `status.sh`：体检
  - `tls_probe.sh`：节点探测
  - `hosts_fix.sh`：固定节点 / 还原
  - `force_download.py`：强制下载
  - `watchdog.py`：守护
  - `monitor.py` + `index.html`：实时监控页，端口 8765
