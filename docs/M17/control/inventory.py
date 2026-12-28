"""Read-only physical checks using the private M15 deployment module."""
import json
import os
import runpy
import shutil
import time
from pathlib import Path

import runner as r
from analyze import clock_uncertainty

ROOT = r.TOOLS.parent
ENDPOINTS = """hostname; ip -o -4 addr show wlan0; ip route get {server};
sudo -n /usr/sbin/iw dev wlan0 get power_save; sudo -n /usr/sbin/iw dev wlan0 link | head -1;
systemctl is-active simugw-processing mosquitto; sudo -n systemctl list-units --state=active 'datn-m10-*' --no-legend;
ss -ltn; df -B1 /tmp; df -i /tmp; grep MemAvailable /proc/meminfo;
cat /sys/class/thermal/thermal_zone0/temp
test -x /usr/sbin/mosquitto && test -x /opt/simugw/.venv/bin/python && sudo -n tcpdump -D | grep -q wlan0
"""


def check(dest):
    dest.mkdir(mode=0o700, exist_ok=False)
    host = r.output(["ip","-o","-4","addr"])
    assert r.SERVER in host and r.PI == r.SSH_HOST
    info = r.output([*r.SSH, ENDPOINTS.format(server=r.SERVER)])
    (dest/"pi.txt").write_text(info)
    assert info.splitlines()[0].strip()=="lumina"
    assert r.PI+"/" in info and "dev wlan0" in info
    assert "Power save: off" in info and "Not connected" not in info
    assert info.splitlines().count("active")>=2 and "datn-m10-" not in info
    ports = r.output(["ss","-ltn"])
    assert not any(f":{n} " in info+ports for n in (18885,18887))
    assert shutil.disk_usage(ROOT).free>=2*1024**3 and os.statvfs(ROOT).f_favail>=1000
    pi = json.loads(r.output([*r.SSH, "sudo -n cat /var/log/simugw/gateway.summary.json"]))
    server = runpy.run_path(str(r.TOOLS/"watch-production.py"))["sample"]()
    assert pi["health"]["status"]=="ready" and pi["outbox"]["pending"]==0
    assert server["healthy"] and server["consumer"]["pending"]==0
    code = """import json,os
v=os.statvfs('/tmp')
print(json.dumps(dict(available=int(open('/proc/meminfo').read().split('MemAvailable:')[1].split()[0]),
 temp=int(open('/sys/class/thermal/thermal_zone0/temp').read()),
 free=v.f_bavail*v.f_frsize,inodes=v.f_favail)))"""
    metrics=json.loads(r.output([*r.SSH,"python3 -c "+r.shlex.quote(code)]))
    assert metrics["available"]>=98304 and metrics["temp"]<70000
    assert metrics["free"]>=48*1024**2 and metrics["inodes"]>=1000
    r.save(dest/"pi-clock",[*r.SSH,"chronyc -n tracking"])
    r.save(dest/"vm-clock",["chronyc","-n","tracking"])
    uncertainty=sum(clock_uncertainty(dest/f"{host}-clock") for host in ("pi","vm"))
    assert uncertainty<250
    report=dict(utc_ns=time.time_ns(),pi=metrics,estimated_clock_bound_ms=uncertainty,
                production=server,pi_pending=pi["outbox"]["pending"],
                ubuntu_kib=int(Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0]),
                thermal=[int(x.read_text()) for x in Path("/sys/class/thermal").glob("thermal_zone*/temp")])
    (dest/"inventory.json").write_text(json.dumps(report))
    print("ready",metrics["available"],metrics["temp"],round(uncertainty,3),flush=True)
    return report
