#!/usr/bin/env python3
"""Watchdog: keeps K parallel force_download.py workers running, removes the iCloud pause marker,
reopens Photos if it quits, and escalates recovery if no new originals arrive for 20 minutes
(restart workers -> restart Photos -> restart cloudphotod). Set WORKERS below.

守护进程：盯着 iCloud 原件下载，停了就自动重启，卡住就逐级自动恢复。

每分钟检查一次：
  1. 暂停同步标记 pauseICloudPhotos 出现 -> 移到 backup/（恢复同步）
  2. “照片”没开 -> 在后台打开
  3. 各路 force_download.py（WORKERS 路并行）没在跑 -> 启动（第 1 路写 force_download.log，第 k 路写 force_download_k.log）
  4. 图库 originals 超过 STALL_MIN 分钟没有新文件 -> 逐级恢复：
       第 1 级：重启 force_download.py
       第 2 级：退出并重新打开“照片”，再重启脚本
       第 3 级：重启 cloudphotod（系统会自动拉起），再重启脚本
     每次处理后等 COOLDOWN_MIN 分钟再看效果；恢复正常后级别清零。
状态写到 watchdog_status.json，日志写到 watchdog.log。
"""
import json
import os
import shutil
import subprocess
import time

from photoslib import find_library

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "watchdog.log")
STATUS = os.path.join(HERE, "watchdog_status.json")
DL_LOG = os.path.join(HERE, "force_download.log")
BACKUP = os.path.join(HERE, "backup")
CHECK_SEC = 60
STALL_MIN = 20
COOLDOWN_MIN = 15
# 并行下载路数。小照片阶段单路只有约 2 个并发请求，被往返延迟卡住；多开几路成倍提速。
# 改这个数后重启守护进程即可。
WORKERS = 3


def log(msg):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def sh(*cmd, timeout=60):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None


def running(pattern):
    r = sh("pgrep", "-f", pattern)
    return bool(r and r.stdout.strip())


def newest_write(lib):
    root = os.path.join(lib, "originals")
    newest = 0
    for d in os.scandir(root):
        if d.is_dir():
            newest = max(newest, d.stat().st_mtime)
    return newest


def dl_log(k):
    return DL_LOG if k == 1 else os.path.join(HERE, f"force_download_{k}.log")


def worker_pattern(k):
    return f"force_download.py --worker {k} --of {WORKERS}"


def worker_finished(k):
    try:
        with open(dl_log(k), "rb") as f:
            f.seek(max(0, os.path.getsize(dl_log(k)) - 2000))
            return "全部下载完成" in f.read().decode("utf-8", "ignore")
    except OSError:
        return False


def downloads_finished():
    return all(worker_finished(k) for k in range(1, WORKERS + 1))


def start_downloader(k):
    with open(dl_log(k), "a") as out:
        subprocess.Popen(["caffeinate", "-i", "python3", "-u", os.path.join(HERE, "force_download.py"),
                          "--worker", str(k), "--of", str(WORKERS)],
                         cwd=HERE, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
    log(f"已启动第 {k}/{WORKERS} 路下载")


def ensure_downloaders():
    for k in range(1, WORKERS + 1):
        if not worker_finished(k) and not running(worker_pattern(k)):
            start_downloader(k)


def stop_downloader():
    sh("pkill", "-f", "force_download.py")
    sh("pkill", "-f", "osascript.*Photos")
    time.sleep(3)


def restart_photos():
    sh("osascript", "-e", 'tell application "Photos" to quit', timeout=60)
    time.sleep(10)
    if running("Photos.app/Contents/MacOS/Photos"):
        sh("pkill", "-x", "Photos")
        time.sleep(5)
    sh("open", "-g", "-a", "Photos")
    time.sleep(30)
    log("已重启“照片”")


def main():
    log(f"守护进程启动（{WORKERS} 路并行）")
    stop_downloader()  # 清掉旧的/路数不同的下载进程，下面按当前路数重新拉起
    level = 0
    last_action = 0
    while True:
        lib = find_library()
        if not lib:
            log("找不到图库，外置硬盘可能没接上，1 分钟后再看")
            time.sleep(CHECK_SEC)
            continue

        marker = os.path.join(lib, "resources/cpl/cloudsync.noindex/pauseICloudPhotos")
        if os.path.exists(marker):
            os.makedirs(BACKUP, exist_ok=True)
            shutil.move(marker, os.path.join(BACKUP, "pauseICloudPhotos." + time.strftime("%Y%m%d-%H%M%S")))
            log("发现“暂停同步”标记，已移走（恢复 iCloud 同步）")

        if not running("Photos.app/Contents/MacOS/Photos"):
            sh("open", "-g", "-a", "Photos")
            log("“照片”没在运行，已在后台打开")
            time.sleep(30)

        finished = downloads_finished()
        if not finished:
            ensure_downloaders()

        now = time.time()
        idle_min = (now - newest_write(lib)) / 60
        if finished:
            level = 0
        elif idle_min < STALL_MIN:
            if level:
                log(f"恢复正常（最近 {idle_min:.0f} 分钟内有新文件）")
            level = 0
        elif now - last_action > COOLDOWN_MIN * 60:
            level = min(level + 1, 3)
            log(f"停滞：已 {idle_min:.0f} 分钟没有新文件，执行第 {level} 级恢复")
            stop_downloader()
            if level >= 2:
                restart_photos()
            if level >= 3:
                sh("killall", "cloudphotod")
                log("已重启 cloudphotod")
                time.sleep(20)
            ensure_downloaders()
            last_action = time.time()

        with open(STATUS, "w") as f:
            json.dump({"t": now, "idle_min": round(idle_min, 1), "level": level,
                       "downloader": sum(running(worker_pattern(k)) for k in range(1, WORKERS + 1)), "workers": WORKERS, "finished": finished}, f)
        time.sleep(CHECK_SEC)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("守护进程已手动停止")
