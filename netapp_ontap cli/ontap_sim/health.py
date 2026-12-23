"""상태(SP, 포트, 하드웨어, 인증서)로부터 헬스 알림과 서브시스템 상태를 계산.

State.sync_health() 가 호출합니다. 장애 조치 후 이 함수가 알림/서브시스템을 다시 계산하므로
'조치 -> 경보 해소' 가 항상 일관되게 반영됩니다.
"""
from __future__ import annotations

from datetime import datetime

ISO = "%Y-%m-%d %H:%M:%S"
MANAGED_IDS = {"SPLinkDownAlert", "PortLinkDownAlert", "PowerSupplyFailAlert", "FanFailAlert",
               "TemperatureHighAlert", "NVMEMBatteryLowAlert", "DIMMECCAlert", "ShelfModuleOfflineAlert",
               "CertificateExpiringAlert", "CertificateExpiredAlert"}


def _spec(node, id_, monitor, resource, severity, cause, effect, actions):
    return {"node": node, "id": id_, "monitor": monitor, "resource": resource, "severity": severity,
            "cause": cause, "effect": effect, "actions": actions}


def cert_days_left(cert, now=None):
    exp = datetime.strptime(cert["expires"], "%Y-%m-%d")
    return (exp - (now or datetime.now())).days


def derive(d, now=None):
    now = now or datetime.now()
    specs = []
    # ---- Service Processor (기존 동작 유지)
    for node, sp in d["sp"].items():
        if sp["ip"] == "-":
            specs.append(_spec(
                node, "SPLinkDownAlert", "controller", "SP Config", "Major",
                f"Service Processor in node {node} has no network connectivity. The cable between the "
                "Wrench port on the controller and the ethernet switch is disconnected.",
                "You might not be able to use the Service Processor to remotely access, monitor, and "
                "troubleshoot your storage system.",
                ["Check the connection between the Wrench port and the ethernet switch.",
                 "If the cable is properly connected, ensure that the Service Processor's ethernet "
                 "interface is configured properly by executing the command "
                 "\"system service-processor network show\".",
                 "Check for network cable related issues.",
                 "Contact the technical support if the alert persists."]))
    # ---- 포트 링크 (기존 동작 유지)
    for p in d.get("ports", []):
        if p["link"] == "down":
            extra = ""
            if p.get("sfp", {}).get("state") not in (None, "ok"):
                extra = f" SFP state: {p['sfp']['state']} (rx {p['sfp'].get('rx_dbm')} dBm)."
            specs.append(_spec(
                p["node"], "PortLinkDownAlert", "node-connectivity", p["port"], "Major",
                f"Network port {p['port']} ({p['role']}) on node {p['node']} has no link.{extra}",
                "Clients or cluster peers using this port lose connectivity. Data LIFs may have "
                "migrated to the partner node; cluster LIFs stay down.",
                ["Check the cable, SFP/transceiver and the switch port connected to this port.",
                 "Run \"network port show\" to confirm the link state.",
                 "Run \"network interface show\" and look for Is Home = false or up/down LIFs.",
                 "After the link is restored, run \"network interface revert\" for migrated LIFs."]))
    hw = d.get("hw")
    if hw:
        for x in hw["psu"]:
            if x["state"] != "ok":
                specs.append(_spec(x["node"], "PowerSupplyFailAlert", "environment", x["id"], "Major",
                                   f"Power supply {x['id']} on node {x['node']} is {x['state']}. Power redundancy is degraded.",
                                   "The node runs on a single power supply; another failure causes an outage.",
                                   ["Check power cable and PDU/circuit for the failed supply.",
                                    "Run \"system node environment sensors show -node <node>\".",
                                    "Open a support case for FRU replacement if the supply stays failed."]))
        for x in hw["fans"]:
            if x["state"] != "ok":
                specs.append(_spec(x["node"], "FanFailAlert", "environment", x["id"], "Major",
                                   f"Fan {x['id']} on node {x['node']} is {x['state']}.",
                                   "Cooling is reduced; temperatures may rise and trigger a shutdown if unresolved.",
                                   ["Check fan sensors and temperatures with \"system node environment sensors show\".",
                                    "Check airflow, blanking panels and ambient temperature.",
                                    "Open a support case for FRU replacement."]))
        for x in hw["temps"]:
            if x["c"] >= x["warn"]:
                specs.append(_spec(x["node"], "TemperatureHighAlert", "environment", x["sensor"], "Major",
                                   f"{x['sensor']} temperature on node {x['node']} is {x['c']}C (warning threshold {x['warn']}C).",
                                   "Sustained high temperature can cause a protective shutdown.",
                                   ["Check fan state and ambient/rack temperature.",
                                    "Reduce load if possible and escalate to support/facilities."]))
        for x in hw["nvmem"]:
            if x["state"] != "ok":
                specs.append(_spec(x["node"], "NVMEMBatteryLowAlert", "environment", "NVMEM battery", "Major",
                                   f"NVMEM battery on node {x['node']} is {x['state']} ({x['battery_pct']}%).",
                                   "A low NVMEM battery can delay or block takeover/boot; data in NVMEM may be at risk.",
                                   ["Check battery sensors with \"system node environment sensors show -type nvmem\".",
                                    "Do not reboot the node; open a support case for battery/NVMEM replacement."]))
        for x in hw["dimms"]:
            if x["state"] != "ok":
                specs.append(_spec(x["node"], "DIMMECCAlert", "environment", x["slot"], "Major",
                                   f"{x['slot']} on node {x['node']} reports {x['ecc_corrected']} corrected / "
                                   f"{x['ecc_uncorrected']} uncorrected ECC errors.",
                                   "Repeated ECC errors may lead to a node panic.",
                                   ["Collect the memory error counters and event history.",
                                    "Open a support case for DIMM replacement (learning model; not an ONTAP CLI repair)."]))
        for x in hw["shelves"]:
            for iom in ("iom_a", "iom_b"):
                if x[iom] != "ok":
                    node = d["cluster"]["nodes"][0] if iom == "iom_a" else d["cluster"]["nodes"][1]
                    specs.append(_spec(node, "ShelfModuleOfflineAlert", "node-connectivity",
                                       f"shelf {x['id']} {iom.upper().replace('_', ' ')}", "Major",
                                       f"Shelf {x['id']} module {iom.upper().replace('_', ' ')} is {x[iom]}. Disk paths are single-path.",
                                       "Loss of the remaining path would make disks in this shelf unavailable.",
                                       ["Run \"storage shelf show\" to confirm module and port state.",
                                        "Check the SAS cables and the IOM module seating (field action).",
                                        "Open a support case if the module stays offline."]))
    for c in d.get("security", {}).get("certs", []):
        left = cert_days_left(c, now)
        if c["active"] and left < 0:
            specs.append(_spec("-", "CertificateExpiredAlert", "security", c["cn"], "Major",
                               f"Active {c['type']} certificate {c['cn']} (serial {c['serial']}) expired on {c['expires']}.",
                               "Clients using this certificate may fail TLS validation.",
                               ["Create/install a new certificate and make it active.",
                                "Delete the expired certificate after the new one is verified."]))
        elif c["active"] and left <= 30:
            specs.append(_spec("-", "CertificateExpiringAlert", "security", c["cn"], "Minor",
                               f"Active {c['type']} certificate {c['cn']} (serial {c['serial']}) expires in {left} days ({c['expires']}).",
                               "After expiry, clients may fail TLS validation.",
                               ["Plan certificate renewal before the expiration date.",
                                "Run \"security certificate show\" to review expiration dates."]))
    return specs


def subsystems(d, specs):
    ids = {}
    for s in specs:
        ids.setdefault(s["id"], []).append(s)
    has = lambda *names: any(n in ids for n in names)
    cluster_port_down = any(p["link"] == "down" and p["role"] == "cluster" for p in d.get("ports", []))
    return {
        "Service-Processor": "degraded" if has("SPLinkDownAlert") else "ok",
        "Switch-Health": "degraded" if cluster_port_down else "ok",
        "Environment": "degraded" if has("PowerSupplyFailAlert", "FanFailAlert", "TemperatureHighAlert") else "ok",
        "Memory": "degraded" if has("NVMEMBatteryLowAlert", "DIMMECCAlert") else "ok",
        "SAS-connect": "degraded" if has("ShelfModuleOfflineAlert") else "ok",
    }


def build_alert(spec, when):
    a = dict(spec)
    a.update(time=when.strftime(ISO), suppress=False, ack=False)
    return a
