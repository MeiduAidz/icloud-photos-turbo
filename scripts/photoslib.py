"""Locate the Photos library / 查找“照片”图库。

Order / 顺序:
  1. env PHOTOS_LIBRARY=/path/to/Photos Library.photoslibrary
  2. *.photoslibrary on external volumes (/Volumes/<disk>/ or one folder deeper)
  3. ~/Pictures/*.photoslibrary
If several are found, the one with the largest database wins. 找到多个时取数据库最大的那个。
"""
import glob
import os


def _ok(p):
    return os.path.isfile(os.path.join(p, "database", "Photos.sqlite")) and os.path.isdir(os.path.join(p, "originals"))


def find_library():
    env = os.environ.get("PHOTOS_LIBRARY")
    if env:
        return env if _ok(env) else None
    cands = []
    for v in glob.glob("/Volumes/*"):
        if os.path.islink(v):  # "/Volumes/Macintosh HD" -> "/", scanning it can hang on /net
            continue
        cands += glob.glob(os.path.join(v, "*.photoslibrary")) + glob.glob(os.path.join(v, "*", "*.photoslibrary"))
    cands += glob.glob(os.path.expanduser("~/Pictures/*.photoslibrary"))
    cands = [c for c in cands if _ok(c)]
    if not cands:
        return None
    return max(cands, key=lambda p: os.path.getsize(os.path.join(p, "database", "Photos.sqlite")))
