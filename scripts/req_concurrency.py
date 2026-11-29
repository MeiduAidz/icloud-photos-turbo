#!/usr/bin/env python3
# 从 cloudd/nsurlsessiond 日志算请求并发度和空闲段，判断瓶颈是"网络空闲"还是"并发太低"。
# 用法: /usr/bin/log show --last 3m --style compact --predicate '(process == "cloudd" OR process == "nsurlsessiond")' > cl.txt
#       python3 req_concurrency.py cl.txt
# 判读: 请求占比接近 100% 且平均并发约 2 -> 被单路串行卡住，加并行路数（watchdog.py 的 WORKERS）。
#       有大段空闲 -> 卡在"照片"/AppleScript 或系统限流，看 force_download.log 和 dasd 日志。
import re,sys,datetime,collections
start={};end={};host={}
for l in open(sys.argv[1],errors="ignore"):
    m=re.match(r"(\S+ \S+) .*?(cloudd|nsurlsessiond)\[\d+.*?Task <([0-9A-F-]+)>\.<\d+> (.*)",l)
    if not m: continue
    t=datetime.datetime.strptime(m.group(1)[:23],"%Y-%m-%d %H:%M:%S.%f").timestamp(); tid=m.group(3); msg=m.group(4)
    if tid not in start: start[tid]=t
    if "finished" in msg: end[tid]=t
    h=re.search(r"https?://([a-z0-9.-]+)",msg)
    if h: host[tid]=h.group(1)
iv=[(start[k],end[k],k) for k in end if k in start]
if not iv: sys.exit("no tasks")
t0=min(a for a,b,k in iv); t1=max(b for a,b,k in iv)
busy=0;sec=int(t1-t0)+1;occ=[0]*sec
for a,b,k in iv:
    for s in range(int(a-t0),int(b-t0)+1): occ[s]+=1
print("窗口 %ds, 任务 %d, 有请求在跑的秒数占比 %.0f%%, 平均并发 %.2f"%(sec,len(iv),100*sum(1 for x in occ if x)/sec,sum(occ)/sec))
d=sorted(b-a for a,b,k in iv); print("单任务耗时 中位 %.2fs  P90 %.2fs  最大 %.2fs"%(d[len(d)//2],d[int(len(d)*.9)],d[-1]))
gaps=[];run=0
for x in occ:
    if x==0: run+=1
    elif run: gaps.append(run); run=0
print("空闲段(秒):",sorted(gaps,reverse=True)[:15])
