<div align="center">

# iCloud Photos Turbo · iCloud 照片原件下载加速器

**Mac「照片」开了"下载原件到这台 Mac"，却一直下不完、很慢、卡在某个数不动？这个工具就是解决这个问题的。**

**🌏 特别适合在海外使用云上贵州（中国区）iCloud、想把照片视频完整备份到本地硬盘或 NAS 的朋友。**

[English](README.md) | 简体中文

![macOS](https://img.shields.io/badge/macOS-照片%20App-black?logo=apple)
![Python](https://img.shields.io/badge/Python-3.8%2B-blue?logo=python&logoColor=white)
![零依赖](https://img.shields.io/badge/依赖-无-brightgreen)
![License: MIT](https://img.shields.io/badge/License-MIT-yellow)

</div>

<p align="center"><img src="docs/images/dashboard.png" width="860" alt="实时监控页"><br><sub>自带的实时监控页（截图为演示数据）</sub></p>

> 你是不是也遇到过这些情况：
> - 好几 TB 的 iCloud 照片要下载到外置硬盘，一天只能下十几 GB；
> - "正在下载 12,345 项"好几天不动；
> - Mac 开一整夜，进度几乎没变；
> - 中国区（云上贵州）账号人在海外，下载慢得离谱。

这个项目来自一次真实的排障：一个**好几 TB 的照片图库**放在外置硬盘上，原来一天只能下 10–20 GB，还经常停。
处理之后提到了**每小时约 35 GB，24 小时下载 634 GB**，守护进程自动盯着，一直跑到最后一个文件。

| 同一台 Mac、同一个图库的实测 | 处理前 | 处理后 |
|---|---|---|
| 每天下载量 | 10–20 GB | **约 634 GB** |
| 25 张小照片一批 | 420–500 秒 | **60–80 秒** |
| 视频批次速度 | 约 0.5 MB/s | **6–15 MB/s** |
| 卡住时 | 一停几小时，要手动折腾 | 20 分钟内自动恢复 |

---

## 🌏 海外 + 云上贵州账号？这个工具就是为你做的

中国区（云上贵州运营）的 iCloud 数据存放在国内。人在海外时，下载原件会同时遇到三个问题：

- **延迟高**：海外到国内服务器一个来回要 200 毫秒以上，而每个文件都要来回请求好几次。
- **节点慢**：系统默认分到的部分接口节点，每次加密握手要约 7 秒。
- **后台限速**：苹果本身就给后台同步限速。

三个叠在一起，就会出现"开一整夜也下不了多少"。

本项目就是在**海外（北美）用云上贵州账号实测**做出来的：

| 项目 | 速度 |
|---|---|
| 每小时 | 约 **35 GB** |
| 视频 | 最高 **15 MB/s** |
| 24 小时 | **600 GB 以上** |

全程**不需要代理或 VPN**，只需测出快节点（`tls_probe.sh`），用一条命令临时固定，下完再一键还原。

想把云上贵州里的照片视频**完整备份到海外的硬盘或 NAS**，以后不再受账号和网络限制，可以先用本工具把原件全部下载到本地，再用 osxphotos 导出到 NAS（见下文"下载完成以后"）。

## 适合谁用

- ✅ Mac 的「照片」打开了 **iCloud 照片**，并选择了**下载原件到这台 Mac**。
- ✅ 下载进度很慢、自己暂停，或者长时间卡住不动。
- ✅ 图库很大（可能在**外置硬盘**上），想把**所有原件都下载到本地**。常见原因有：做备份、导入 NAS、准备离开 iCloud。
- ✅ **人在海外，用的是中国区（云上贵州）账号**，想把照片视频备份到本地。这是本工具最擅长的场景。
- ❌ 以下情况不适用：上传慢、使用"优化 Mac 储存空间"、Windows 版 iCloud。

## 为什么会这么慢

一般是三个原因叠在一起：

1. **系统给后台下载限速。**
   - iCloud 照片同步在 macOS 里算"可延后的后台任务"，由 `dasd` 按预算调度。
   - 它会经常因为 RuntimeLimitation 被挂起，冷却 300 秒后才继续。
   - 把「照片」开着也没多大用。
2. **隐藏的"暂停同步"标记。**
   - 图库里的 `resources/cpl/cloudsync.noindex/pauseICloudPhotos` 文件一旦存在，同步就会完全暂停。
   - 低电量模式、在「照片」里点过"暂停"、某些清理工具，都可能留下这个文件。
3. **瓶颈是延迟，不是带宽。**
   - 每个原件在开始传数据之前，都要先和服务器来回请求好几次。
   - 默认只有一条队列，同一时间只有约 2 个请求在跑，所以小照片很多时，宽带再快也快不起来。
   - 另外，中国区的部分接口节点 **TLS 握手每次要约 7 秒**，而好的节点只要 0.5 秒。

## 怎么解决的

| 问题 | 解决办法 |
|---|---|
| 后台限速 | `force_download.py` 用 AppleScript 让「照片」"导出未修改的原件"。导出算**用户主动发起**的高优先级请求，「照片」会立刻下载原件，**原件保留在图库里**。导出的副本放在临时文件夹，导完马上删掉。[osxphotos](https://github.com/RhetTbull/osxphotos) 用的也是这个机制。 |
| 单队列、延迟高 | **3 路并行**下载，缺失的原件按 UUID 哈希分配，各路互不重复。小照片阶段实测速度约提升 3 倍。 |
| 暂停标记、「照片」被关掉、卡住 | `watchdog.py` 每分钟检查一次：发现暂停标记就移走，「照片」被关了就重新打开，下载进程挂了就重启。超过 20 分钟没有新原件进来，就逐级恢复：重启下载 → 重启「照片」→ 重启 `cloudphotod`。 |
| 接口节点慢（中国区） | `tls_probe.sh` 测出每个候选 IP 的握手速度，`hosts_fix.sh` 把接口域名临时固定到最快的节点，用一条命令就能还原。 |
| "到底有没有在下？" | `monitor.py` 提供本地实时监控页 `http://localhost:8765`，显示速度、各时间段下载的文件数和 GB、剩余数量。 |

对「照片」数据库**只读不写**，从不直接改动图库，图库只由「照片」自己写入。

## 快速开始

**需要准备：**
- macOS，「照片」已登录 iCloud，并设置为**下载原件到这台 Mac**。
- Python 3。用 Xcode 命令行工具自带的就可以；如果没有 `python3`，先运行 `xcode-select --install`。

1. **下载本项目**：点绿色 **Code** 按钮 → *Download ZIP*，解压到任意位置。也可以运行：
   ```bash
   git clone https://github.com/yongmaoqi1988/icloud-photos-turbo.git
   ```
2. **双击 `start.command`**。第一次打开时系统可能会拦截，右键 → *打开* → *打开* 即可。
3. **允许系统提示**：
   - 弹出 *"终端想要控制照片"* 时点**好**。
   - 如果看到 `Operation not permitted`，到「系统设置 → 隐私与安全性 → 完全磁盘访问权限」里给"终端"打开。
4. **看监控页**：浏览器会自动打开 `http://localhost:8765`。下载期间保持 Mac 不睡眠（脚本已用 `caffeinate` 防睡眠）、插着电源、硬盘别拔。
5. **停止**：双击 `stop.command` 全部停止。下次再双击 `start.command`，会从上次的进度继续。

<details>
<summary>命令行用法</summary>

```bash
cd scripts
python3 force_download.py --test 3      # 先试 3 个
python3 -u watchdog.py                  # 全部跑起来（默认 3 路，可改 watchdog.py 里的 WORKERS）
python3 monitor.py                      # 监控页，端口 8765
bash status.sh                          # 一键体检
PHOTOS_LIBRARY="/Volumes/硬盘/Photos Library.photoslibrary" python3 -u watchdog.py   # 手动指定图库
```
图库会自动查找：先找外置硬盘，再找 `~/Pictures`。找到多个时，用数据库最大的那个。
</details>

## 还是慢？查一下接口节点（主要针对中国区账号）

```bash
bash scripts/tls_probe.sh
```

脚本会用多个公共 DNS 查出 `p220-content.icloud.com.cn` 和 `gateway.icloud.com.cn` 的所有 IP，逐个测试握手时间。

如果你当前连的 IP 握手**超过 2 秒**，而别的 IP 不到 1 秒，就把快的固定下来：

```bash
sudo bash scripts/hosts_fix.sh on 111.13.126.108 111.13.126.112   # 填你自己测出来的快 IP
sudo bash scripts/hosts_fix.sh off                                 # 下载完一定要还原
```

- 写入前会先逐个验证 IP，并备份 `/etc/hosts`。
- 只改动带 `# icloud-photos-fix` 标记的行。
- 非中国区账号的接口域名不一样，用 `sudo HOSTS_LIST="..." bash scripts/hosts_fix.sh on ...` 指定。

> ⚠️ 固定 IP 只是临时办法。苹果更换节点后还留着这个设置，可能导致 iCloud 连不上。下载完记得还原。

## 进阶诊断

```bash
/usr/bin/log show --last 3m --style compact --predicate '(process == "cloudd" OR process == "nsurlsessiond")' > cl.txt
python3 scripts/req_concurrency.py cl.txt
```

- **请求时间占比接近 100%，平均并发约 2**：说明被延迟卡住了，加路数即可。
- **有大段空闲**：瓶颈在别处，比如「照片」本身、系统限流或暂停标记。

详细原理、查询语句和日志命令见 [docs/how-it-works.zh-CN.md](docs/how-it-works.zh-CN.md)。

## 下载完成以后

1. 所有 `force_download*.log` 都出现**全部下载完成**，监控页显示缺失数为 0。
2. 如果用过 hosts 修复，运行 `sudo bash scripts/hosts_fix.sh off` 还原。
3. 双击 `stop.command`。
4. 可选：用 [osxphotos](https://github.com/RhetTbull/osxphotos)（免费开源）把照片按普通文件导出到 NAS，例如：
   `osxphotos export /Volumes/NAS/Photos --directory "{created.year}/{created.mm}" --sidecar xmp --update`

## 安全说明

- 「照片」数据库以**只读**方式打开（`mode=ro`），不会删除 `originals/` 里的任何文件。
- 临时导出文件夹（图库旁边的 `_photos_force_dl_tmp*`）每批导完就清空。
- 处理期间不要改成"优化 Mac 储存空间"。**不要为了腾空间在「照片」里删照片**：删除会同步到 iCloud，云端也会跟着删掉。

## 配合 Claude Code 使用（可选）

`claude-skill/icloud-photos-download/` 是给 [Claude Code](https://claude.com/claude-code) 用的现成 skill，里面是完整的"诊断 → 修复 → 监控"流程。

安装方法：
```bash
cp -r claude-skill/icloud-photos-download ~/.claude/skills/
```

装好以后，对 Claude 说一句"我的 iCloud 照片下不完"，它就会按流程处理。

## 常见问题

**我在海外，用的是云上贵州账号，适合吗？**
最适合。这正是本工具实测的场景：海外网络 + 中国区账号，速度从一天十几 GB 提到每小时约 35 GB，不需要代理。

**会重复下载已经有的照片吗？**
不会。只处理数据库里标记为"不在本地"的原件。

**导出的副本会占满硬盘吗？**
不会。每路每批最多 25 个文件或 3 GB，导完立即删除。

**下载期间还能用电脑吗？**
可以。「照片」在后台运行。尽量别手动退出「照片」，退了守护进程也会重新打开。

**路数越多越快吗？**
有上限。3 路的提升很明显；如果带宽还没跑满，可以试 4–5 路，看监控页的变化来决定。

**和苹果官方有关系吗？**
没有。只用了公开的 AppleScript 和 macOS 自带工具，风险请自行判断。

## 致谢

"导出即下载"的思路受 [osxphotos](https://github.com/RhetTbull/osxphotos) 启发。整套流程是和 Claude Code 一起摸索、实测出来的。

如果它帮你救回了照片库，点个 ⭐，让更多有同样困扰的人能找到它。
