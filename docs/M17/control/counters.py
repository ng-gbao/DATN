"""Linux accounting extension for the isolated M15 sampler (read-only)."""
import os
import time
from pathlib import Path

PROC = Path("/proc")


def snapshot(pids):
    begin = time.time_ns()
    names = ("user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal",
             "guest", "guest_nice")
    values = map(int, (PROC / "stat").read_text().splitlines()[0].split()[1:])
    result = dict(utc_ns=begin, monotonic_ns=time.monotonic_ns(),
                  cpu=dict(zip(names, values, strict=True)), processes=[],
                  hz=os.sysconf("SC_CLK_TCK"),
                  boot=(PROC / "sys/kernel/random/boot_id").read_text().strip(),
                  online=Path("/sys/devices/system/cpu/online").read_text().strip(),
                  cores=os.sysconf("SC_NPROCESSORS_ONLN"))
    for pid in pids:
        root = PROC / str(pid)
        try:
            stat = (root / "stat").read_text().rsplit(")", 1)[1].split()
            path = next(x[3:] for x in (root / "cgroup").read_text().splitlines()
                        if x.startswith("0::"))
            cg = Path("/sys/fs/cgroup") / path.lstrip("/")
            data = dict(line.split() for line in (cg / "cpu.stat").read_text().splitlines())
            row = dict(pid=int(pid), name=(root / "comm").read_text().strip(), path=path,
                       start=int(stat[19]), user=int(stat[11]), system=int(stat[12]),
                       usage=int(data["usage_usec"]), user_us=int(data["user_usec"]),
                       system_us=int(data["system_usec"]),
                       memory=int((cg / "memory.current").read_text()),
                       peak=int((cg / "memory.peak").read_text()))
            assert int((root / "stat").read_text().rsplit(")",1)[1].split()[19]) == row["start"]
            result["processes"].append(row)
        except (OSError, ValueError, KeyError, StopIteration, IndexError):
            result["processes"].append(dict(pid=int(pid), error="counter unavailable"))
    result["end_ns"] = time.time_ns()
    return result
