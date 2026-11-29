#!/usr/bin/env python3
"""Live web dashboard (http://localhost:8765) for iCloud Photos original downloads:
speed, files/GB per time window, remaining count. Read-only, Python standard library only.

iCloud 照片下载监控：本地网页实时显示原件下载状态、速度和剩余进度。

用法:
    python3 monitor.py                # 自动寻找外置硬盘上的图库
    python3 monitor.py "/path/to/Photos Library.photoslibrary"
然后用浏览器打开 http://localhost:8765

只读：不修改图库里的任何东西。只用 Python 标准库。
"""
import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", 8765))
FS_INTERVAL = 20        # 扫描 originals 文件夹的间隔（秒）
NET_INTERVAL = 5        # 采样网络流量的间隔（秒）
DB_INTERVAL = 300       # 查询数据库的间隔（秒）；查询会短暂占用数据库，别设太短
NET_PROCS = ("nsurlsessiond", "cloudd", "cloudphotod", "Photos")
VIDEO_EXT = {"mov", "mp4", "m4v", "avi", "3gp", "mkv"}
HERE = os.path.dirname(os.path.abspath(__file__))


def find_library():
    if len(sys.argv) > 1:
        return sys.argv[1]
    from photoslib import find_library as _find
    lib = _find()
    if not lib:
        sys.exit("找不到图库 / Photos library not found: python3 monitor.py \"/path/to/Photos Library.photoslibrary\"")
    return lib


LIB = find_library()
lock = threading.Lock()
state = {
    "library": LIB,
    "started": time.time(),
    "fs": None,          # 文件夹扫描结果
    "db": None,          # 数据库统计
    "db_error": None,
    "net": [],           # [(t, bytes_per_sec)]
    "procs": {},
}


# ---------- originals 文件夹：增量扫描 ----------
dir_cache = {}   # 子文件夹 -> (mtime, [(file_mtime, size, is_video)])


def scan_fs():
    root = os.path.join(LIB, "originals")
    try:
        subdirs = [e.path for e in os.scandir(root) if e.is_dir()]
    except OSError:
        return None
    for d in subdirs:
        try:
            m = os.stat(d).st_mtime
        except OSError:
            continue
        if d in dir_cache and dir_cache[d][0] == m:
            continue
        files = []
        try:
            for e in os.scandir(d):
                if e.is_file(follow_symlinks=False):
                    st = e.stat(follow_symlinks=False)
                    ext = e.name.rsplit(".", 1)[-1].lower()
                    files.append((st.st_mtime, st.st_size, ext in VIDEO_EXT))
        except OSError:
            continue
        dir_cache[d] = (m, files)

    now = time.time()
    total_n = total_b = 0
    last_new = 0
    hourly = {}       # 每小时写入字节（最近 72 小时）
    win = {600: [0, 0], 3600: [0, 0], 6 * 3600: [0, 0], 24 * 3600: [0, 0]}
    for _, files in dir_cache.values():
        for mt, sz, _v in files:
            total_n += 1
            total_b += sz
            if mt > last_new:
                last_new = mt
            age = now - mt
            if age < 72 * 3600:
                h = int(mt // 3600 * 3600)
                hourly[h] = hourly.get(h, 0) + sz
            for w, acc in win.items():
                if age < w:
                    acc[0] += 1
                    acc[1] += sz
    return {
        "t": now,
        "files": total_n,
        "bytes": total_b,
        "last_new": last_new,
        "windows": {str(k): {"files": v[0], "bytes": v[1]} for k, v in win.items()},
        "hourly": sorted(hourly.items()),
    }


# ---------- 数据库：剩余原件 ----------
DB_SQL = """
SELECT ZRESOURCETYPE, ZLOCALAVAILABILITY, COUNT(*), SUM(ZDATALENGTH)
FROM ZINTERNALRESOURCE
WHERE ZTRASHEDSTATE = 0 AND ZDATASTORESUBTYPE = 1 AND ZRESOURCETYPE IN (0, 1)
GROUP BY 1, 2
"""


def query_db():
    path = os.path.join(LIB, "database", "Photos.sqlite")
    uri = "file:" + urllib.parse.quote(path) + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=10)
    try:
        rows = con.execute(DB_SQL).fetchall()
    finally:
        con.close()   # 立即释放，避免长时间占着数据库
    out = {"photo": {"local": [0, 0], "missing": [0, 0]},
           "video": {"local": [0, 0], "missing": [0, 0]}, "t": time.time()}
    for rtype, avail, n, size in rows:
        kind = "photo" if rtype == 0 else "video"
        key = "local" if avail == 1 else "missing"
        out[kind][key][0] += n
        out[kind][key][1] += size or 0
    return out


# ---------- 网络：nettop 累计字节差分 ----------
def read_net():
    try:
        txt = subprocess.run(["nettop", "-P", "-L", "1", "-J", "bytes_in", "-n"],
                             capture_output=True, text=True, timeout=15).stdout
    except Exception:
        return None
    vals = {}
    for line in txt.splitlines():
        parts = line.split(",")
        if len(parts) < 2 or "." not in parts[0]:
            continue
        name = parts[0].rsplit(".", 1)[0]
        if name in NET_PROCS:
            try:
                vals[parts[0]] = int(parts[1])
            except ValueError:
                pass
    return vals


def read_procs():
    try:
        txt = subprocess.run(["ps", "-Ao", "pcpu=,comm="], capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return {}
    out = {}
    for line in txt.splitlines():
        line = line.strip()
        if not line:
            continue
        cpu, _, comm = line.partition(" ")
        base = os.path.basename(comm.strip())
        if base in ("Photos", "cloudphotod", "photolibraryd", "nsurlsessiond"):
            try:
                out[base] = round(out.get(base, 0) + float(cpu), 1)
            except ValueError:
                pass
    return out


def loop(fn, interval):
    def run():
        while True:
            try:
                fn()
            except Exception as e:  # 不让单次失败停掉线程
                print("错误:", fn.__name__, e, file=sys.stderr)
            time.sleep(interval)
    threading.Thread(target=run, daemon=True).start()


def fs_job():
    r = scan_fs()
    if r:
        with lock:
            state["fs"] = r


def db_job():
    try:
        r = query_db()
        with lock:
            state["db"], state["db_error"] = r, None
    except Exception as e:
        with lock:
            state["db_error"] = str(e)


_prev_net = {}


def net_job():
    global _prev_net
    vals = read_net()
    now = time.time()
    if vals is None:
        return
    if _prev_net:
        dt = now - _prev_net["_t"]
        delta = 0
        for k, v in vals.items():
            p = _prev_net.get(k)
            if p is not None and v >= p:
                delta += v - p
        with lock:
            state["net"].append((now, delta / dt if dt > 0 else 0))
            state["net"] = [x for x in state["net"] if now - x[0] < 3600]
            state["procs"] = read_procs()
    _prev_net = dict(vals)
    _prev_net["_t"] = now


# ---------- HTTP ----------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, ctype):
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/api/status"):
            with lock:
                snap = dict(state)
                snap["now"] = time.time()
                snap["db_interval"] = DB_INTERVAL
            self._send(json.dumps(snap), "application/json")
        elif self.path in ("/", "/index.html"):
            with open(os.path.join(HERE, "index.html"), encoding="utf-8") as f:
                self._send(f.read(), "text/html; charset=utf-8")
        else:
            self.send_error(404)


if __name__ == "__main__":
    print("图库:", LIB)
    print("首次扫描 originals 可能要几十秒……")
    loop(net_job, NET_INTERVAL)
    loop(db_job, DB_INTERVAL)
    loop(fs_job, FS_INTERVAL)
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"打开 http://localhost:{PORT}  （Ctrl-C 退出）")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
