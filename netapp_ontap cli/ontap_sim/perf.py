"""성능 모의 계산. 모든 값은 더미(SAMPLE DATA)이며 실측이 아닙니다.

볼륨별 요구 IOPS(demand) 와 QoS 상한으로부터 실제 IOPS, 노드 CPU, aggregate 사용률, 지연시간을
결정적으로 계산합니다. 같은 상태 -> 같은 결과이므로 조치 전/후 비교가 가능합니다.
"""
from __future__ import annotations

from datetime import datetime

ISO = "%Y-%m-%d %H:%M:%S"


def qos_limit(d, policy):
    for p in d["perf"]["qos_policies"]:
        if p["name"] == policy:
            return p["max_iops"]
    return None


def compute(d):
    """현재 상태에서 볼륨/aggr/노드 성능값을 계산해 dict 로 반환."""
    P = d["perf"]
    nodes = {n: {"iops": 0, "cpu": 0.0, "mem": P["nodes"][n]["mem_pct"]} for n in d["cluster"]["nodes"]}
    aggrs = {a: {"iops": 0, "util": 0.0} for a in P["aggr_capacity_iops"]}
    vols = {}
    for name, v in P["volumes"].items():
        limit = qos_limit(d, v["qos"]) if v["qos"] else None
        iops = min(v["demand_iops"], limit) if limit else v["demand_iops"]
        vols[name] = {"iops": iops, "demand": v["demand_iops"], "limit": limit,
                      "throttled": bool(limit and v["demand_iops"] > limit),
                      "mbps": round(iops * v["io_kb"] / 1024, 1), "aggr": v["aggr"], "node": v["node"]}
        nodes[v["node"]]["iops"] += iops
        aggrs[v["aggr"]]["iops"] += iops
    for n, x in nodes.items():
        x["cpu"] = min(99.0, P["nodes"][n]["cpu_base"] + x["iops"] / 450.0)
    for a, x in aggrs.items():
        x["util"] = min(99.0, 100.0 * x["iops"] / P["aggr_capacity_iops"][a])
    for name, x in vols.items():
        v = P["volumes"][name]
        cpu, util = nodes[x["node"]]["cpu"], aggrs[x["aggr"]]["util"]
        lat = v["base_lat_ms"] * (1 + max(0.0, cpu - 60) / 20.0) * (1 + max(0.0, util - 70) / 25.0)
        wait = min(40.0, (x["demand"] / x["limit"] - 1) * 3.0) if x["throttled"] else 0.0
        x["lat_ms"] = round(lat + wait, 2)
        x["qos_wait_ms"] = round(wait, 2)
        x["rd_mbps"] = round(x["mbps"] * v["read_pct"] / 100, 1)
        x["wr_mbps"] = round(x["mbps"] - x["rd_mbps"], 1)
    return {"vols": vols, "nodes": nodes, "aggrs": aggrs}


def record(st):
    """현재 계산값을 '지금' 시점 샘플로 기록하고, 임계값 초과/정상화를 이벤트로 남김."""
    d = st.data
    cur = compute(d)
    now = datetime.now().strftime(ISO)
    for name, x in cur["vols"].items():
        h = d["perf"]["volumes"][name]["history"]
        h.append({"time": now, "iops": x["iops"], "mbps": x["mbps"], "lat_ms": x["lat_ms"]})
        del h[:-48]
    warn = d["perf"]["thresholds"]["lat_warn_ms"]
    flagged = sorted(n for n, x in cur["vols"].items() if x["lat_ms"] >= warn)
    old = set(d["perf"]["flagged"])
    node = d["cluster"]["nodes"][0]
    for n in flagged:
        if n not in old:
            x = cur["vols"][n]
            st.add_event(x["node"], "ERROR", "sim.perf.latency.high",
                         f"[SAMPLE DATA] Volume NAS:{n} average latency {x['lat_ms']} ms exceeds {warn} ms "
                         f"(iops {x['iops']}, node CPU {cur['nodes'][x['node']]['cpu']:.0f}%).")
    for n in sorted(old - set(flagged)):
        st.add_event(node, "INFORMATIONAL", "sim.perf.latency.normalized",
                     f"[SAMPLE DATA] Volume NAS:{n} latency returned below {warn} ms.")
    d["perf"]["flagged"] = flagged
    return cur
