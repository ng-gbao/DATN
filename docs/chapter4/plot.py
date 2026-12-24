"""Hình 4.3–4.9, chạy bằng Python 3 và Matplotlib từ bản DATN đã công bố."""
from pathlib import Path
import csv
import hashlib
import json
import os
import subprocess
from statistics import mean, median

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter

here = Path(__file__).resolve().parent
root = here.parents[1]
out = here / "figures"
out.mkdir(exist_ok=True)
revision = "results-2026-12-21"
commit = "ca13aa4c5d845de1ce73e26046217b27594d9c73"
evidence = Path(os.getenv("DATN_EVIDENCE", root.parent / "DATN-evidence"))
if subprocess.run(["git", "rev-parse", "--verify", "--quiet", revision], cwd=root,
                  stdout=subprocess.DEVNULL).returncode:
    revision = commit
assert subprocess.check_output(["git", "rev-parse", revision], cwd=root, text=True).strip() == commit


def read(path):
    return subprocess.check_output(["git", "show", f"{revision}:results/{path}"],
                                   cwd=root, text=True)


def rows(path):
    return list(csv.DictReader(read(path).splitlines()))


font = Path(os.environ.get("TNR_FONT", Path.home()/".local/share/fonts/times.ttf"))
if font.exists():
    font_manager.fontManager.addfont(font)
font_manager.findfont("Times New Roman", fallback_to_default=False)
mpl.rcParams.update({"font.family": "Times New Roman", "font.size": 11,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#949DA6", "axes.linewidth": .6,
                     "axes.labelpad": 6, "axes.axisbelow": True, "text.color": "#202933",
                     "xtick.color": "#202933", "ytick.color": "#202933",
                     "legend.frameon": False, "svg.hashsalt": "DATN4"})
colors = ["#9099A5", "#356BA5", "#32917B"]


def panel(count=1, height=3.15, **args):
    fig, axes = plt.subplots(1, count, figsize=(5.8, height), layout="constrained", **args)
    for ax in fig.axes:
        ax.grid(axis="y", color="#E4E7EA", lw=.65)
        ax.tick_params(length=3, width=.6)
    return fig, axes


def save(fig, number):
    for ext in ("png", "svg"):
        fig.savefig(out / f"fig_4_{number}.{ext}", dpi=300, metadata={"Date": None})
    plt.close(fig)


def traffic():
    data = rows("m11/paired-comparison.csv")
    fig, ax = panel()
    ticks, labels = [], []
    for j, scenario in enumerate(["clean", "mixed", "noisy"]):
        pairs = [r for r in data if r["scenario"] == scenario and
                 r["metric"] == "ip_offer_bytes" and r["paired"] == "True"]
        assert len(pairs) == [3, 3, 2][j]
        for i, r in enumerate(pairs):
            x = j*4+i
            ticks.append(x)
            labels.append(r["rep"])
            for k in range(2):
                ax.bar(x+(k-.5)*.38, int(r[f"m{k}"]), .37, color=colors[k],
                       label=f"M{k}" if x == 0 else None)
        reduction = -median(float(r["m1_relative_pct"]) for r in pairs)
        ax.text(j*4+(len(pairs)-1)/2, 508000, f"{scenario.title()}  −{reduction:.2f}%".replace(".", ","),
                ha="center", fontsize=10)
    ax.set(xticks=ticks, xticklabels=labels, ylabel="Lưu lượng IPv4 hai chiều (byte)",
           xlabel="Lần lặp trong từng bộ dữ liệu", ylim=(0, 555000))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: f"{y:,.0f}".replace(",", " ")))
    ax.legend(ncol=2, loc="lower center", bbox_to_anchor=(.5, 1))
    save(fig, 3)


def latency():
    data = rows("m11/latency-results.csv")
    fig, axes = panel(2, sharey=True, width_ratios=[4, 2], height=3.55)
    for ax, rates, title in zip(axes, [["0p1", "1", "3", "5"], ["8", "12"]],
                                ["SSH trực tiếp", "Wi-Fi tắt tiết kiệm điện"]):
        for i, rate in enumerate(rates):
            for k in range(2):
                r, = [r for r in data if r["id"] == f"sweep-{rate}-1-m{k}" and
                      r["stage"] == "controlled_publish_to_influx" and r["verified"] == "True"]
                assert int(r["ambiguous_source_joins"]) == 0
                x = i+(k-.5)*.32
                a,b = float(r["p50"])/1000, float(r["p95"])/1000
                ax.plot([x,x], [a,b], color=colors[k], lw=1.5)
                for y,m in [(a,"o"),(b,"^")]:
                    ax.plot(x,y,m,color=colors[k],ms=6,mec="white",mew=.45)
        ax.set(yscale="log", ylim=(.075,120), xlim=(-.5,len(rates)-.5),
               xticks=range(len(rates)), xticklabels=[v.replace("p",",") for v in rates])
        ax.set_title(title,fontsize=10)
    axes[0].set_yticks([.1, .2, .5, 1, 2, 5, 10, 20, 50, 100],
                       ["0,1","0,2","0,5","1","2","5","10","20","50","100"])
    axes[0].set_ylabel("Độ trễ đến InfluxDB (s, thang log)")
    fig.supxlabel("Tải đầu vào của một thiết bị (bản tin/s)",fontsize=11)
    axes[0].legend(handles=[Line2D([],[],marker=m,ls="",color=colors[k],label=f"M{k} {p}")
                            for k in range(2) for m,p in [("o","p50"),("^","p95")]],
                   loc="lower left",bbox_to_anchor=(0,1.09),ncol=4,handletextpad=.1,columnspacing=1)
    save(fig, 4)


def recovery():
    manifest = {p.removeprefix("./"): h for h,p in
                (line.split("  ",1) for line in (evidence/"TRANSFER.sha256").read_text().splitlines()
                 if "outage-1-m" in line and line.endswith("pi-samples.jsonl"))}
    fig, axes = plt.subplots(2,1,figsize=(5.8,3.85),sharex=True,sharey=True,layout="constrained")
    for k,ax in enumerate(axes):
        r, = [r for r in rows("m11/reliability-results.csv") if r["id"] == f"outage-1-m{k}"]
        folder = "Gateway/.local/reports/m11-finalization-20261217T180004Z/"+r["evidence_path"]
        path = folder+"/pi-samples.jsonl"
        assert hashlib.sha256((evidence/path).read_bytes()).hexdigest() == manifest[path]
        phases = {p["event"]:p["utc_ns"] for p in map(json.loads,(evidence/folder/"phases.jsonl").read_text().splitlines())}
        start = int(r["outage_start_ns"])
        assert phases["outage_start"] == start and phases["outage_end"] == int(r["outage_end_ns"])
        samples = [json.loads(l) for l in (evidence/path).read_text().splitlines() if '"outbox"' in l]
        x = [(s["utc_ns"]-start)/1e9 for s in samples]
        y = [s["experiment"]["outbox"]["pending"] for s in samples]
        assert max(y)==int(r["outbox_peak"]) and y[-1]==0
        ax.grid(axis="y",color="#E4E7EA",lw=.65)
        ax.scatter(x,y,s=7,color=colors[k],linewidths=0)
        ax.set(ylim=(-4,82),yticks=[0,20,40,60],xlim=(-15,170),xticks=range(0,166,15))
        ax.text(-13,50,f"M{k}",color=colors[k])
        for event,label in zip(["outage_start","outage_end","drain_start"],["Ngắt","Nối lại","Dừng phát"]):
            t=(phases[event]-start)/1e9
            ax.axvline(t,color="#677584",ls="--",lw=.8,ymax=.83)
            ax.text(t,69,label,ha="center",fontsize=10)
        ax.text(x[y.index(max(y))]+4,max(y),str(max(y)),va="center")
    fig.supylabel("Số bản tin chờ gửi",fontsize=11)
    axes[1].set_xlabel("Thời gian từ lúc ngắt kết nối (s)")
    save(fig,5)


def resources():
    runs = json.loads(read("m12/results.json"))["runs"]
    means = {r["metric"]:r for r in rows("m12/M12_target_means.csv")}
    fig, axes = panel(2, height=2.95)
    for ax, metric, unit, scale in zip(axes, ["pi_cpu_seconds","pi_cgroup_peak_bytes"],
                                       ["Thời gian CPU (s)", "Bộ nhớ đỉnh cgroup (MiB)"], [1,2**20]):
        for k in [1,2]:
            pair = [v["metrics"] for n,v in runs.items() if f"-m{k}-target-" in n]
            values = [m["cpu_seconds"]["pi"] if scale==1 else m[metric] for m in pair]
            assert len(pair)==2 and all(m["window_seconds"]==60 and m["offer_rate"]==10 for m in pair)
            assert abs(mean(values)-float(means[metric][f"M{k}"]))<1e-7
            y = mean(values)/scale
            ax.bar(k,y,.56,color=colors[k])
            ax.text(k,y*1.03,f"{y:.2f}".replace(".",","),ha="center")
        ax.set(xticks=[1,2],xticklabels=["M1","M2"],ylabel=unit,xlim=(.4,2.6),ylim=(0,12 if scale==1 else 32))
    save(fig,6)


def target_runs():
    runs = json.loads(read("m12/results.json"))["runs"]
    names = ["03-m1-target-a", "04-m2-target-a", "06-m1-target-b", "05-m2-target-b"]
    for name in names:
        run = runs[name]
        m = run["metrics"]
        assert run["m11_verification"]["verified"] and run["independent_verification"]["status"] == "PASS"
        assert m["window_seconds"] == 60 and m["offer_rate"] == 10
        assert m["accepted"] == m["all_offer_persisted"] == 600
    return [(n, runs[n]["metrics"]) for n in names]


def vn(x, digits=2):
    return f"{x:.{digits}f}".replace(".", ",")


def stages(runs):
    reference = {r["metric"]: r for r in rows("m12/M12_target_means.csv")}
    fig, axes = panel(2, height=3.35)
    metrics = [("queue", "Hàng đợi\nđầu vào", "ingress"),
               ("uplink_puback", "Chờ PUBACK", "ack"),
               ("commit", "Outbox đến\nlần gửi đầu", "commit_to_first_send"),
               ("controlled_publish_to_influx", "Phát đến\nInfluxDB", None)]
    for i, (key, label, ref) in enumerate(metrics):
        ax = axes[i//2]
        divisor = 1 if i < 2 else 1000
        for k in range(2):
            pair = [m["commit_to_send_all_offer"] if key == "commit" else m["latency"][key]
                    for _,m in runs[k::2]]
            p50, p95 = [mean(r[q] for r in pair) for q in ("p50", "p95")]
            if ref:
                assert abs(p95-float(reference[ref+"_p95_ms"][f"M{k+1}"])) < 1e-6
            x = i%2 + (k-.5)*.4
            ax.bar(x, p95/divisor, .38, color=colors[k+1], label=f"M{k+1} · p95" if i==0 else None)
            ax.plot(x, p50/divisor, "o", ms=5, color="#202933", mec="white", mew=.6,
                    label="p50" if i==k==0 else None, clip_on=False)
            ax.annotate(vn(p95/divisor, 1 if i<2 else 2), (x,p95/divisor),
                        xytext=(0,4), textcoords="offset points", ha="center", fontsize=10)
        ax.set_xticks([0,1], [metrics[i//2*2][1], metrics[i//2*2+1][1]])
        ax.set(xlim=(-.52,1.52), ylim=(0,215 if i<2 else 15),
               ylabel="Độ trễ (ms)" if i<2 else "Độ trễ (s)")
    fig.legend(*axes[0].get_legend_handles_labels(), ncol=3, loc="outside upper center", columnspacing=1)
    save(fig,7)


def backlog(runs):
    folder = evidence/"Gateway/.local/reports/m12-resume-20261221"
    hashes = {p:h for h,p in (s.split("  ",1) for s in (folder/"SHA256SUMS").read_text().splitlines())}
    fig, ax = panel(height=3.25)
    for k,(name,m) in enumerate(runs[:2]):
        def events(file):
            key = f"evidence/{name}/{file}.jsonl"
            raw = (folder/key).read_bytes()
            assert hashlib.sha256(raw).hexdigest()==hashes[key]
            return map(json.loads, raw.splitlines())
        schedule = next(events("publisher"))
        start = schedule["scheduled_monotonic_ns"] + schedule["warm_s"]*10**9
        phases = {p["event"]:p["monotonic_ns"] for p in events("phases")}
        assert (phases["drain_settled"]-phases["drain_start"])/1e9 == m["drain_s"]
        samples = [((v["monotonic_ns"]-start)/1e9,v["experiment"]["outbox"]["pending"])
                   for v in events("pi-samples") if v["monotonic_ns"]>=start and "outbox" in v["experiment"]]
        window = [v for t,v in samples if t<60]
        assert (window[0],window[-1])==(m["offer_pending_first"],m["offer_pending_last"])
        assert max(v for t,v in samples)==m["outbox_peak"]
        zero = next(t for t,v in samples if t>=60 and v==0)
        assert all(v==0 for t,v in samples if t>=zero)
        print(name,len(samples),zero)
        ax.plot(*zip(*samples),color=colors[k+1],marker="o",ms=2.7,lw=1.2,label=f"M{k+1}")
        ax.scatter(zero,0,s=38,color=colors[k+1],zorder=4)
        ax.annotate(vn(zero)+" s",(zero,0),xytext=(zero+3,23 if k else 58),
                    ha="center",color=colors[k+1],arrowprops=dict(arrowstyle="->",color=colors[k+1]))
    ax.axvline(60,ls="--",lw=.9,color="#606B75")
    ax.text(59,127,"Dừng phát",ha="right")
    ax.set(xlim=(0,81),ylim=(-4,137),xticks=range(0,81,10),yticks=range(0,121,20),
           xlabel="Thời gian từ khi bắt đầu phát tải (s)", ylabel="Số bản tin chờ trong Outbox")
    ax.legend(ncol=2,loc="upper left")
    save(fig,8)


def decisions():
    import ast
    from collections import Counter
    ledger = {r["planned_id"] for r in rows("m11/run-attempt-ledger.csv")
              if r["selected"]==r["verified"]=="True" and r["result"]=="COMPLETED"}
    quality = {r["id"]:r for r in rows("m11/data-quality-results.csv")}
    data = rows("m11/throughput-results.csv")
    groups = ["Clean","Mixed","Noisy"]
    keys = ["ACCEPTED","INVALID_JSON","SCHEMA_INVALID","DEVICE_ID_MISMATCH","REPLAY_DETECTED"]
    labels = ["Chấp nhận","JSON lỗi","Sai lược đồ","Sai ID thiết bị","Phát lại"]
    fig,ax = panel(height=3.35)
    for i,group in enumerate(groups):
        # Hai lần lặp Noisy đầu cùng điều kiện quản trị với Clean và Mixed.
        counts = []
        for rep in range(1, 3 if i==2 else 4):
            run = f"{group.lower()}-{rep}-m1"
            r, = [v for v in data if v["id"]==run]
            assert run in ledger and r["management_cohort"]=="historical-direct-ssh"
            c = Counter(ast.literal_eval(r["decisions"]))
            assert not set(c)-set(keys) and sum(c.values())==int(r["offered"])==360
            assert c["ACCEPTED"]==int(quality[run]["valid_accepted"])==int(r["influx_unique"])
            assert int(r["ingress_drops"])==int(quality[run]["invalid_accepted"])==0
            counts.append(c)
        assert all(c==counts[0] for c in counts)
        bottom = 0
        for j,key in enumerate(keys):
            n = counts[0][key]
            ax.bar(i,n,.57,bottom=bottom,color=[colors[1],colors[0],"#D4AE68","#B97659","#776990"][j],
                   label=labels[j] if not i else None)
            if n:
                ax.text(i,bottom+n/2,str(n),ha="center",va="center",
                        color="white" if j in (0,4) else "#172430",fontsize=10)
            bottom += n
    ax.set(xticks=range(3),xticklabels=["Clean","Mixed","Noisy"],ylim=(0,365),
           yticks=range(0,361,60),ylabel="Số bản tin mỗi lượt")
    ax.legend(ncol=3,loc="lower center",bbox_to_anchor=(.5,1),columnspacing=1,handlelength=1.3)
    save(fig,9)


if __name__ == "__main__":
    traffic()
    latency()
    recovery()
    resources()
    runs = target_runs()
    stages(runs)
    backlog(runs)
    decisions()
