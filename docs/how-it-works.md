# How it works & diagnosis guide

English | [简体中文](how-it-works.zh-CN.md)

## 1. Why background downloads are throttled

`cloudphotod` hands iCloud Photos downloads to `dasd` as a *discretionary* task
(`com.apple.cloudphotod.sync.discretionary`, Maintenance class, budgeted).
When the budget or runtime runs out, the task is suspended for `RuntimeLimitation` with a 300 s cool-off. `nsurlsessiond` transfers are discretionary too.

Check it:
```bash
/usr/bin/log show --last 30m --predicate 'process == "dasd" AND eventMessage CONTAINS "cloudphotod"' | tail -100
```
If you see `discretionary`, `Budgeted`, `RuntimeLimitation` or `cool-off`, this is your problem.

Fix: skip background sync and export originals instead:
```applescript
export {media item id "UUID/L0/001", ...} to POSIX file "/tmp/x" with using originals
```
An export is user-initiated, so Photos downloads at high priority. The media item id format is `UUID/L0/001`.

## 2. How many originals are missing (read-only)

```sql
-- sqlite3 "file:<library>/database/Photos.sqlite?mode=ro"
SELECT COUNT(*), SUM(COALESCE(r.ZDATALENGTH,0))/1e9 AS GB
FROM ZINTERNALRESOURCE r JOIN ZASSET a ON a.Z_PK = r.ZASSET
WHERE r.ZTRASHEDSTATE = 0 AND a.ZTRASHEDSTATE = 0
  AND r.ZDATASTORESUBTYPE = 1          -- original
  AND r.ZRESOURCETYPE IN (0, 1)        -- 0 photo, 1 video
  AND r.ZLOCALAVAILABILITY <> 1;       -- 1 = already local
```

## 3. Find the bottleneck

Run `scripts/req_concurrency.py` on a `cloudd`/`nsurlsessiond` log sample:

| Symptom | Meaning | Action |
|---|---|---|
| ~100% busy, ~2 requests in flight, 1–2 s per request | Serial queue, latency-bound | Add workers (`WORKERS`) |
| Long idle gaps | Photos/AppleScript stuck, or throttling | Check `force_download.log`, restart Photos |
| More than 5 s per photo while TCP connect is fast | Slow TLS handshake on the API node | `tls_probe.sh`, then `hosts_fix.sh` |

Test an API node:
```bash
curl -o /dev/null -s -w "tcp=%{time_connect} tls=%{time_appconnect}\n" https://gateway.icloud.com.cn/
```
- Fast TCP with slow TLS means the node itself is the problem, so switch IPs.
- Slow TCP as well means the route is the problem, and switching IPs won't help much.

Changing DNS usually doesn't help, because every resolver returns the same node set.

Find the API hostname your account actually uses (non-China accounts differ):
```bash
/usr/bin/log show --last 10m --predicate 'process == "cloudd"' | grep -o 'p[0-9]*-content[^ ]*' | sort -u
```

## 4. Measured numbers (multi-terabyte library, China-region account, overseas network)

| Stage | Speed |
|---|---|
| Background sync only | 10–20 GB/day |
| Forced export (1 worker), slow node (7 s handshake) | 420–500 s per 25 photos |
| Forced export + pinned fast node (0.5 s handshake) | ~20 GB/h; 6–15 MB/s on videos |
| Small-photo phase, 1 worker | ~1,100 files/h, 6 GB/h |
| 3 parallel workers | ~2,800 files/h, 35 GB/h; 634 GB in 24 h |

## 5. Gotchas

- In zsh, `log` is a builtin, so call `/usr/bin/log show`.
- `/Volumes/Macintosh HD` links to `/`. Shell globs like `/Volumes/*/*/...` can wander into `/net` and hang.
- `its` is a reserved word in AppleScript, so don't use it as a variable name.
- Run only one `watchdog.py` at a time. Two instances will keep restarting each other's workers.
- In some setups, osascript driving Photos hangs when launched from a non-interactive process; run it from Terminal.
