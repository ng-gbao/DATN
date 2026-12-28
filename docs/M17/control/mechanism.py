"""Monotonic, same-PID FIFO cycles in the scheduled 60 s. No latency pooling."""
import json
import statistics
from collections import Counter
from analyze import lines, obj

NS=1_000_000_000
MS=1_000_000


def quantiles(data):
    values=sorted(data)
    cuts=statistics.quantiles(values,n=100,method="inclusive") if len(values)>1 else [*values]*99
    return dict(n=len(values),minimum=values[0],p50=statistics.median(values),
                p95=cuts[94],maximum=values[-1]) if values else dict(n=0)


def cycles(e):
    cfg=obj(e/"config.json")
    trace=lines(e/"gateway-trace.jsonl")
    schedule=next(x for x in lines(e/"publisher.jsonl") if x["event"]=="schedule_start")
    start=schedule["scheduled_monotonic_ns"]+schedule["warm_s"]*NS
    end=start+schedule["offer_s"]*NS
    def inside(t):
        return start<=t<end
    attempts=[]
    active=None
    for event in trace:
        kind=event["event"]
        if kind=="forward_attempt":
            assert active is None
            active=dict(event)
            attempts.append(active)
        if kind in {"transport_observation","forward_cleanup_commit","uplink_result","publish_start"}:
            assert active and event["occurrence_id"]==active["occurrence_id"]
            active[kind]=event
            if kind=="transport_observation":
                active=None
    assert not active
    reasons=Counter()
    series={key:[] for key in ("inter_attempt","inter_publish","ack_wait","cleanup",
                               "ack_to_next","dispatch_delay","overrun","send_to_cleanup",
                               "after_cleanup","rule_residual","ack_to_wait_end")}
    eligible=streak=longest=0
    cap=NS//10
    m2=cfg["experiment_variant"]=="M2"
    counts=Counter()
    states=lines(e/"pi-samples.jsonl")
    losses=[x["monotonic_ns"] for x in states if not all(
        x.get("experiment",{}).get("health",{}).get(k,{}).get("ready") for k in ("local","server"))]
    for item in attempts:
        obs=item["transport_observation"]
        if inside(item["dispatch_ns"]):
            counts["attempt"]+=1
            counts["retry"]+=int(item["retry_index"]>0)
        if inside(obs.get("publish_ns",0)):
            counts["publish"]+=1
        if inside(item["uplink_result"]["monotonic_ns"]):
            counts["confirm"]+=int(obs["result"]=="FORWARDED_CONFIRMED")
    for a,b in zip(attempts,attempts[1:]):
        x,y=a['transport_observation'],b['transport_observation']
        if not (inside(a['dispatch_ns']) and inside(b['dispatch_ns'])):
            continue
        why=None
        if a["pid"]!=b["pid"] or a["boot_id"]!=b["boot_id"]:
            why="process_change"
        elif a["retry_index"] or b["retry_index"]:
            why="retry"
        elif not all(z.get("publish_ns") for z in (x,y)):
            why="previous_info_or_failure"
        elif not all(z.get("puback_ns") and z["result"]=="FORWARDED_CONFIRMED" for z in (x,y)):
            why="missing_ack_or_failure"
        elif not all(inside(z["publish_ns"]) for z in (x,y)):
            why="window_edge"
        elif any(a["dispatch_ns"]<=t<=y["publish_ns"] for t in losses):
            why="link_not_ready"
        elif a["forward_cleanup_commit"]["depth_after"]<1:
            why="empty"
        if why:
            reasons[why]+=1
            streak=0
            continue
        first=x["publish_ns"]
        following=y["publish_ns"]
        ack=x["puback_ns"]
        end_confirm=a["uplink_result"]["monotonic_ns"]
        cleanup=a["forward_cleanup_commit"]["monotonic_ns"]
        due=x["next_due_ns"]
        assert first<=ack<=end_confirm<=a["forward_cleanup_commit"]["cleanup_ns"]<=cleanup<=following
        assert b["prior_due_ns"]==due
        assert a["depth"]-1==a["forward_cleanup_commit"]["depth_after"]
        if m2:
            base=a["publish_start"]["attempt_start_monotonic_ns"]
            assert 0<=first-base<5*MS and abs(due-base-cap)<=1
        else:
            assert end_confirm<=due-cap<=a["forward_cleanup_commit"]["cleanup_ns"]
        assert b["dispatch_ns"]>=due-1
        metrics=dict(inter_attempt=b["dispatch_ns"]-a["dispatch_ns"],inter_publish=following-first,
                     ack_wait=ack-first,cleanup=cleanup-a["forward_cleanup_commit"]["cleanup_ns"],ack_to_next=following-ack,
                     dispatch_delay=b["dispatch_ns"]-max(due,cleanup),overrun=following-due,
                     send_to_cleanup=cleanup-first,after_cleanup=following-cleanup,
                     rule_residual=due-cap-(first if m2 else end_confirm),ack_to_wait_end=end_confirm-ack)
        for key,value in metrics.items():
            series[key].append(value/MS)
        eligible+=1
        streak+=1
        longest=max(streak,longest)
    result=dict(eligible=eligible,longest=longest,excluded=dict(reasons),
                events_per_second={k:v/60 for k,v in counts.items()},
                metrics_ms={k:quantiles(v) for k,v in series.items()})
    (e/"cycles.json").write_text(json.dumps(result,indent=2))
    return result
