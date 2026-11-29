#!/usr/bin/env python3
"""Force Photos to download missing iCloud originals at high priority.

Background iCloud downloads are "discretionary" and get throttled/paused by macOS (dasd).
Exporting unmodified originals via AppleScript is a user-initiated request, so Photos downloads
the original immediately and keeps it in the library ("Download Originals to this Mac").
This script exports missing originals in batches to a temp folder and deletes the copies.
Usage: python3 force_download.py [--test N] [--worker k --of K]

强制“照片”下载缺失的 iCloud 原件。

原理：iCloud 后台下载属于系统的“可延后任务”，会被限流、暂停。
而在“照片”里“导出未修改的原件”属于用户发起的请求，会立刻以高优先级下载原件，
下载下来的原件会留在图库里（因为图库设置的是“下载原件到这台 Mac”）。
本脚本按批次让“照片”导出缺失的原件到一个临时文件夹，导出完就删掉副本，
图库里的原件会保留。

用法:  python3 force_download.py            # 一直跑到全部下完，Ctrl-C 停止
       python3 force_download.py --worker 2 --of 3   # 三路并行中的第 2 路
       python3 force_download.py --test 3   # 只试 3 个
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import zlib

from photoslib import find_library

HERE = os.path.dirname(os.path.abspath(__file__))

# 多路并行：--worker k --of K。按 UUID 哈希把缺失原件分成 K 份，第 k 路只下自己那份，互不重复。
# 小照片阶段瓶颈是单路串行的往返延迟（同时只有约 2 个请求），多开几路能成倍提速。
def _arg(name, default):
    return int(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


WORKER, NWORKERS = _arg("--worker", 1), _arg("--of", 1)
SUFFIX = "" if WORKER == 1 else f"_{WORKER}"
STATE = os.path.join(HERE, f"force_download_state{SUFFIX}.json")
BATCH_MAX_ITEMS = 25
BATCH_MAX_BYTES = 3 * 1024**3       # 每批最多 3 GB
BATCH_TIMEOUT = 1800                # 每批最多等 30 分钟


LIB = find_library()
if not LIB:
    sys.exit("找不到图库 / Photos library not found. Set PHOTOS_LIBRARY=/path/to/xxx.photoslibrary")
TMP = os.path.join(os.path.dirname(LIB), "_photos_force_dl_tmp" + SUFFIX)  # 放在图库旁边（同一块盘）/ next to the library

SQL = """
SELECT a.ZUUID, r.ZRESOURCETYPE, COALESCE(r.ZDATALENGTH, 0)
FROM ZINTERNALRESOURCE r JOIN ZASSET a ON a.Z_PK = r.ZASSET
WHERE r.ZTRASHEDSTATE = 0 AND a.ZTRASHEDSTATE = 0
  AND r.ZDATASTORESUBTYPE = 1 AND r.ZRESOURCETYPE IN (0, 1)
  AND r.ZLOCALAVAILABILITY <> 1
ORDER BY a.ZDATECREATED DESC
"""


def missing():
    uri = "file:" + urllib.parse.quote(os.path.join(LIB, "database", "Photos.sqlite")) + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=30)
    try:
        rows = con.execute(SQL).fetchall()
        return [r for r in rows if zlib.crc32(r[0].encode()) % NWORKERS == WORKER - 1]
    finally:
        con.close()


def load_state():
    try:
        with open(STATE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"failed": {}, "done": 0, "bytes": 0}


def save_state(s):
    with open(STATE + ".tmp", "w") as f:
        json.dump(s, f)
    os.replace(STATE + ".tmp", STATE)


def export(uuids):
    ids = ", ".join('"%s/L0/001"' % u for u in uuids)
    script = f'''
with timeout of {BATCH_TIMEOUT} seconds
  tell application "Photos"
    set mlist to {{}}
    repeat with i in {{{ids}}}
      try
        set end of mlist to media item id (i as text)
      end try
    end repeat
    if (count of mlist) > 0 then export mlist to POSIX file "{TMP}" with using originals
    return count of mlist
  end tell
end timeout
'''
    p = subprocess.run(["osascript", "-e", script], capture_output=True, text=True,
                       timeout=BATCH_TIMEOUT + 60)
    return p.returncode, (p.stdout + p.stderr).strip()


def clean_tmp():
    shutil.rmtree(TMP, ignore_errors=True)
    os.makedirs(TMP, exist_ok=True)


def fmt(b):
    return f"{b / 1024**3:.2f} GB"


def main():
    limit = _arg("--test", None)
    st = load_state()
    print("图库:", LIB, f"（第 {WORKER}/{NWORKERS} 路）")
    print("临时导出文件夹（每批导出完自动清空）:", TMP)
    while True:
        rows = [r for r in missing() if r[0] not in st["failed"]]
        if not rows:
            print("没有缺失的原件了，全部下载完成。")
            return
        left_b = sum(r[2] for r in rows)
        print(f"\n{time.strftime('%H:%M:%S')} 还缺 {len(rows)} 个原件，约 {fmt(left_b)}")
        batch, size = [], 0
        for u, _t, b in rows:
            if batch and (len(batch) >= BATCH_MAX_ITEMS or size + b > BATCH_MAX_BYTES):
                break
            if u not in batch:
                batch.append(u)
                size += b
        if limit:
            batch = batch[:limit]
            size = sum(b for u, _t, b in rows if u in batch)
        clean_tmp()
        t0 = time.time()
        try:
            rc, out = export(batch)
        except subprocess.TimeoutExpired:
            rc, out = -1, "超时"
        dt = time.time() - t0
        got = sum(os.path.getsize(os.path.join(dp, f)) for dp, _d, fs in os.walk(TMP) for f in fs)
        clean_tmp()
        if rc == 0:
            st["done"] += len(batch)
            st["bytes"] += got
            print(f"  本批 {len(batch)} 个 / {fmt(got)}，用时 {dt:.0f}s，"
                  f"速度 {got / max(dt, 1) / 1024**2:.1f} MB/s；累计 {st['done']} 个 {fmt(st['bytes'])}")
        else:
            print(f"  本批失败（{out[:200]}），先跳过这 {len(batch)} 个，以后再试")
            for u in batch:
                st["failed"][u] = time.time()
        # 失败的过 6 小时再重试
        st["failed"] = {u: t for u, t in st["failed"].items() if time.time() - t < 6 * 3600}
        save_state(st)
        if limit:
            return


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n已停止。")
        clean_tmp()
