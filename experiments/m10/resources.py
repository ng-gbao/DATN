"""A read-only resource sample. Run on the measured host."""
import json
from pathlib import Path
import sqlite3
import sys
import time


def read(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def sample_pid(pid):
    proc = Path(f"/proc/{pid}")
    stat = read(proc/"stat")
    if not stat:
        return {"pid":pid,"error":"process unavailable"}
    tokens = stat.rsplit(")",1)[1].split()
    control = read(proc/"cgroup")
    cgroup = Path("/sys/fs/cgroup")/control.split("::",1)[1].lstrip("/")
    status = read(proc/"status") or ""
    return dict(pid=pid, comm=read(proc/"comm"), user_ticks=int(tokens[11]), system_ticks=int(tokens[12]),
                rss_kib=next((int(x.split()[1]) for x in status.splitlines() if x.startswith("VmRSS:")),None),
                cgroup=str(cgroup),
                counters={key:read(cgroup/key) for key in ("cpu.stat","memory.current","memory.peak",
                                                           "memory.events","memory.pressure")})


def state(path):
    p=Path(path)
    if not p.exists():
        return None
    report={kind:q.stat().st_size if q.exists() else 0
            for kind,q in (("database_bytes",p),("wal_bytes",Path(path+"-wal")))}
    try:
        with sqlite3.connect(f"file:{p}?mode=ro",uri=True,timeout=.1) as db:
            tables={row[0] for row in db.execute("select name from sqlite_master where type='table'")}
            if "inbox" in tables:
                report["pending_rows"],report["pending_bytes"]=db.execute(
                    "select count(*),coalesce(sum(length(cast(line as blob))),0) from inbox where delivered=0").fetchone()
            if "raw_occurrence" in tables:
                report["ledger_rows"]=db.execute("select count(*) from raw_occurrence").fetchone()[0]
    except sqlite3.Error as exc:
        report["error"]=type(exc).__name__
    return report


def main():
    import os
    fs=os.statvfs(sys.argv[1])
    available=next(int(line.split()[1]) for line in read("/proc/meminfo").splitlines()
                   if line.startswith("MemAvailable:"))
    print(json.dumps(dict(utc_ns=time.time_ns(),monotonic_ns=time.monotonic_ns(),ticks_hz=os.sysconf("SC_CLK_TCK"),
                          available_kib=available, temperature_millic=read("/sys/class/thermal/thermal_zone0/temp"),
                          free_bytes=fs.f_bavail*fs.f_frsize,free_inodes=fs.f_favail,
                          pressure=read("/proc/pressure/memory"),
                          processes=[sample_pid(pid) for pid in sys.argv[3:]], state=state(sys.argv[2]))))


if __name__=="__main__":
    main()
