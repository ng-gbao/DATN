"""Bracket each work window in host UTC; never interpolate a reset counter."""
import json
from collections import defaultdict
from analyze import lines, obj


def reduce_window(e):
    windows=obj(e/"cost.json")["activity"]
    roles={x["pid"]:x["name"] for x in obj(e/"deployed.json")["containers"]}
    result=[]
    for side,f in (("pi","pi-samples"),("ubuntu","vm-accounting")):
        samples=[x["accounting"] if side=="pi" else x for x in lines(e/(f+".jsonl"))]
        for window,end in [('offer',windows["offer_end_ns"]),('work',windows["completion_ns"])]:
            start=windows["offer_start_ns"]
            inside=[x for x in samples if start<=x["utc_ns"] and x["end_ns"]<=end]
            outside=[x for x in samples if x["end_ns"]<=start]
            tail=[x for x in samples if x["utc_ns"]>=end]
            if len(inside)<2 or not outside or not tail:
                result.append(dict(host=side,window=window,scope="missing",issue="unbracketed"))
                continue
            points=[outside[-1],*inside,tail[0]]
            identity={(x["boot"],x["hz"],x["online"],x["cores"]) for x in points}
            assert len(identity)==1
            hz=points[0]["hz"]
            cores=points[0]["cores"]
            assert hz>0 and cores>0
            groups=defaultdict(list)
            for x in points:
                groups["host","all",None].append((x,x["cpu"]))
                seen=set()
                for p in x["processes"]:
                    if p.get("error"):
                        continue
                    label=p["name"] if side=="pi" else roles.get(p["pid"])
                    if not label:
                        continue
                    groups["pid",label,(p["pid"],p["start"])].append((x,p))
                    if p["path"] not in seen:
                        seen.add(p["path"])
                        assert p["path"]!="/"
                        groups["cgroup","isolated_unit" if side=="pi" else label,p["path"]].append((x,p))
            for (scope,label,identity),series in groups.items():
                row=dict(host=side,scope=scope,role=label,window=window,cores=cores,hz=hz)
                if len(series)!=len(points):
                    result.append(dict(row,issue="membership changed or sample missing"))
                    continue
                a,b=points[1],points[-2]
                elapsed=(b["monotonic_ns"]-a["monotonic_ns"])/1e9
                gaps=[(y["monotonic_ns"]-x["monotonic_ns"])/1e9 for x,y in zip(points,points[1:])]
                row.update(seconds=elapsed,left_ms=(a["utc_ns"]-start)/1e6,
                           right_ms=(end-b["end_ns"])/1e6,max_gap_s=max(gaps),
                           outer_left_ms=(start-points[0]["end_ns"])/1e6,
                           outer_right_ms=(points[-1]["utc_ns"]-end)/1e6)
                if min(gaps)<=0 or max(gaps)>2.5:
                    result.append(dict(row,issue="clock or sampling gap"))
                    continue
                def delta(key,scale):
                    values=[d[key] for _,d in series]
                    if not all(x<=y for x,y in zip(values,values[1:])):
                        raise ValueError("counter regressed: "+key)
                    return (values[-2]-values[1])/scale
                try:
                    if scope=="host":
                        for field in ('user','nice','system','idle','iowait','irq','softirq','steal'):
                            row[field+"_s"]=delta(field,hz)
                        used=sum(row[k+"_s"] for k in ('user','nice','system','irq','softirq'))
                    elif scope=="pid":
                        row.update(pid=identity[0],start_ticks=identity[1],
                                   user_s=delta("user",hz),system_s=delta("system",hz))
                        used=row['user_s']+row['system_s']
                    else:
                        row.update(user_s=delta("user_us",1e6),system_s=delta("system_us",1e6),
                                   memory_high_sample_B=max(d['memory'] for _,d in series[1:-1]))
                        used=delta("usage",1e6)
                except ValueError as exc:
                    result.append(dict(row,issue=str(exc)))
                    continue
                row.update(cpu_s=used,percent_core=100*used/elapsed,
                           percent_machine=100*used/elapsed/cores,issue="")
                result.append(row)
    (e/"scope.json").write_text(json.dumps(result,indent=2))
    return result
