<div align="center">

# iCloud Photos Turbo

**Fix slow or stuck iCloud Photos "Download Originals to this Mac", and let it finish.**

**🌏 Especially effective for China-mainland (GCBD / 云上贵州) Apple IDs used overseas: back up your whole library locally or to a NAS.**

English | [简体中文](README.zh-CN.md)

![macOS](https://img.shields.io/badge/macOS-Photos.app-black?logo=apple)
![Python](https://img.shields.io/badge/Python-3.8%2B-blue?logo=python&logoColor=white)
![No dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)
![License: MIT](https://img.shields.io/badge/License-MIT-yellow)

</div>

<p align="center"><img src="docs/images/dashboard.png" width="860" alt="Live dashboard"><br><sub>Built-in live dashboard (demo data; UI in Chinese)</sub></p>

> Your Photos library is set to **Download Originals to this Mac**, and the library holds terabytes of photos and videos.
> Photos downloads a few GB a day, stalls for hours, or stops at the same number for days.
> You leave the Mac on overnight and nothing changes.

This toolkit came out of fixing exactly that on a real **multi-terabyte library** stored on an external drive.

**Before:** 10–20 GB per day, often stalled.
**After:** around 35 GB per hour (more than 600 GB in 24 hours), with a watchdog that keeps it running until the last file arrives.

| Measured on the same Mac and library | Before | After |
|---|---|---|
| Daily throughput | 10–20 GB / day | **~634 GB / 24 h** |
| 25 small photos, one batch | 420–500 s | **60–80 s** |
| Video batches | ~0.5 MB/s | **6–15 MB/s** |
| Stalls | Hours, needs manual poking | Auto-recovered within 20 min |

---

## 🌏 Overseas with a China-region (云上贵州) iCloud account? Built for you.

China-mainland iCloud data, operated by GCBD (云上贵州), lives in China. When you download originals from abroad, three problems pile up:

- **High latency.** Each round trip takes 200+ ms, and every file needs several of them.
- **Slow nodes.** Some default API nodes take about 7 s per TLS handshake.
- **Throttling.** Apple's own background sync is throttled on top of that.

This project was built and measured **overseas (North America) with a China-region account**:

| Measure | Speed |
|---|---|
| Per hour | about **35 GB** |
| Video | up to **15 MB/s** |
| Per 24 h | **600+ GB** |

**No proxy or VPN is needed.** You probe for a fast node (`tls_probe.sh`), pin it temporarily, and revert it with one command when done.

This is the easiest way to get a **complete local or NAS backup** of a 云上贵州 library from outside China.

## Is this for you?

- ✅ Photos (macOS) with **iCloud Photos** and **Download Originals to this Mac**.
- ✅ The progress line ("Downloading 12,345 items…") barely moves, pauses by itself, or is stuck.
- ✅ A large library, possibly on an **external drive**, and you need **every original stored locally**. Typical reasons are a backup, a NAS export, or leaving iCloud.
- ✅ You live **outside China but use a China-region (GCBD / 云上贵州) Apple ID** and want a full local backup. This is the sweet spot.
- ❌ This tool does not upload. It also does not help if you use "Optimize Mac Storage", and it does not work with Windows iCloud.

## Why it's slow

Three things stack on top of each other:

1. **macOS throttles background downloads.**
   - iCloud Photos sync runs as a *discretionary* background task, scheduled by `dasd` with a budget.
   - It is regularly suspended for "RuntimeLimitation" with a 300-second cool-off.
   - Photos being open doesn't change that much.
2. **A hidden pause marker.**
   - `resources/cpl/cloudsync.noindex/pauseICloudPhotos` inside the library pauses sync completely.
   - It can be left behind by Low Power Mode, a "Pause" click, or cleanup tools.
3. **Latency, not bandwidth.**
   - Every original needs several API round trips before any data flows.
   - With one serial queue only about 2 requests are in flight, so small photos crawl even on a fast line.
   - Some China-region API nodes were also taking **~7 s per TLS handshake**. For comparison, a good node took 0.5 s.

## How it fixes it

| Problem | Fix |
|---|---|
| Background throttling | `force_download.py` asks Photos (via AppleScript) to export unmodified originals. That is a *user-initiated*, high-priority request, so Photos fetches the original immediately and **keeps it in the library**. The exported copy goes to a temp folder and is deleted right away. This is the same mechanism [osxphotos](https://github.com/RhetTbull/osxphotos) relies on. |
| Serial queue, high latency | Runs **3 workers in parallel**. Missing items are split by UUID hash, so workers never overlap. Throughput rose about 3× once the backlog was mostly small photos. |
| Pause marker, Photos quitting, stalls | `watchdog.py` checks every minute. It moves the pause marker away, reopens Photos, and restarts dead workers. If no new original arrives for 20 minutes, it escalates: restart workers → restart Photos → restart `cloudphotod`. |
| Slow API node (China region) | `tls_probe.sh` measures every candidate IP. `hosts_fix.sh` temporarily pins the API hostnames to the fastest node, and reverts with one command. |
| "Is it working?" | `monitor.py` runs a live local dashboard at `http://localhost:8765` showing speed, files and GB per window, and items remaining. |

Everything is **read-only** with respect to the Photos database. The library is never modified directly; only Photos itself writes to it.

## Quick start

**Requirements:**
- macOS with Photos signed in to iCloud and set to **Download Originals to this Mac**.
- Python 3. The one bundled with Xcode Command Line Tools is fine; run `xcode-select --install` if `python3` is missing.

1. **Download** this repo (green **Code** button → *Download ZIP*) and unzip it anywhere, or run:
   ```bash
   git clone https://github.com/yongmaoqi1988/icloud-photos-turbo.git
   ```
2. **Double-click `start.command`.** The first time, macOS may block it: right-click → *Open* → *Open*.
3. **Allow the prompts.**
   - Click **OK** when macOS asks *"Terminal wants to control Photos"*.
   - If you see `Operation not permitted`, give Terminal **Full Disk Access**: System Settings → Privacy & Security.
4. **Watch the dashboard.** It opens at `http://localhost:8765`. Keep the Mac awake and plugged in (the scripts use `caffeinate`), and keep the drive connected.
5. **Stop.** Double-click `stop.command` to stop everything. Running `start.command` again resumes where it left off.

<details>
<summary>Command-line usage</summary>

```bash
cd scripts
python3 force_download.py --test 3      # try 3 items first
python3 -u watchdog.py                  # run everything (3 workers by default; edit WORKERS in watchdog.py)
python3 monitor.py                      # dashboard on :8765
bash status.sh                          # one-shot health check
PHOTOS_LIBRARY="/Volumes/Disk/Photos Library.photoslibrary" python3 -u watchdog.py   # pick a library explicitly
```
The library is auto-detected: external volumes first, then `~/Pictures`. If several are found, the one with the largest database is used.
</details>

## Still slow? Check the API nodes (mainly China-region accounts)

```bash
bash scripts/tls_probe.sh
```

The script tests `p220-content.icloud.com.cn` and `gateway.icloud.com.cn` on every IP returned by several public DNS resolvers.

If the IP you currently resolve takes **more than 2 s** to handshake while others take under 1 s, pin the fast ones:

```bash
sudo bash scripts/hosts_fix.sh on 111.13.126.108 111.13.126.112   # use the fast IPs from YOUR probe
sudo bash scripts/hosts_fix.sh off                                 # ALWAYS revert when downloads finish
```

- The script verifies each IP before writing it, and backs up `/etc/hosts`.
- It only touches lines tagged `# icloud-photos-fix`.
- Non-China accounts use different hostnames. Override them with `sudo HOSTS_LIST="..." bash scripts/hosts_fix.sh on ...`.

> ⚠️ Pinning IPs is a temporary workaround. Leaving it in place after Apple changes its nodes can break iCloud. Revert it when you're done.

## Diagnose like a pro

```bash
/usr/bin/log show --last 3m --style compact --predicate '(process == "cloudd" OR process == "nsurlsessiond")' > cl.txt
python3 scripts/req_concurrency.py cl.txt
```

- **About 100% busy with ~2 requests in flight:** you're latency-bound, so add workers.
- **Long idle gaps:** the bottleneck is elsewhere (Photos, throttling, or the pause marker).

More detail is in [docs/how-it-works.md](docs/how-it-works.md).

## When it's done

1. `force_download*.log` all say **全部下载完成** ("all downloads complete"), and the dashboard shows 0 missing.
2. If you used it, run `sudo bash scripts/hosts_fix.sh off`.
3. Double-click `stop.command`.
4. Optional: export everything to a NAS as plain files with [osxphotos](https://github.com/RhetTbull/osxphotos), for example `osxphotos export /Volumes/NAS/Photos --directory "{created.year}/{created.mm}" --sidecar xmp --update`.

## Safety

- The Photos database is opened **read-only** (`mode=ro`). Nothing in `originals/` is ever deleted.
- The temp export folder (`_photos_force_dl_tmp*`, next to the library) is emptied after every batch.
- Don't switch to "Optimize Mac Storage" while doing this. **Never delete photos in Photos to free space**, because deletions sync to iCloud.

## Use it with Claude Code (optional)

`claude-skill/icloud-photos-download/` is a ready-made skill for [Claude Code](https://claude.com/claude-code). It contains the full diagnose → fix → monitor playbook.

To install it:
```bash
cp -r claude-skill/icloud-photos-download ~/.claude/skills/
```

After that, telling Claude "my iCloud photos won't finish downloading" is enough.

## FAQ

**I'm overseas with a 云上贵州 account. Will this help?**
That's exactly the setup it was built and tested on: from 10–20 GB/day to about 35 GB/hour, with no proxy.

**Does it re-download things I already have?**
No. It only asks for originals the database marks as not local.

**Will the exported copies fill my disk?**
No. Each batch (at most 25 items or 3 GB per worker) is deleted right after export.

**Can I use my Mac meanwhile?**
Yes. Photos stays in the background. Avoid quitting Photos manually; the watchdog will just reopen it.

**More workers = faster?**
Up to a point. Three was a solid win; try 4–5 if your line isn't saturated, and check with the dashboard.

**Is this affiliated with Apple?**
No. It uses only public AppleScript and standard macOS tools. Use it at your own risk.

## Credits

The export-to-download trick is inspired by [osxphotos](https://github.com/RhetTbull/osxphotos).
The whole workflow was built and battle-tested together with Claude Code.

If this saved your library, a ⭐ helps others find it.
