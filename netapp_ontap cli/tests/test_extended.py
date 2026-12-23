"""신규 영역(A-G) 및 lab 시스템 테스트.   실행: python -m unittest -v"""
import json
import unittest

from ontap_sim import faults, labs, perf
from ontap_sim.commands import upgrade as upgrade_cmd
from ontap_sim.commands.nas import ad_ok, evaluate
from ontap_sim.core import redact
from ontap_sim.health import derive, subsystems
from ontap_sim.state import State
from tests.test_shell import make_shell, run


# ---------------------------------------------------------------- 상태 일관성 검사
def check_invariants(st):
    """서로 모순되는 상태가 없는지 검사. 위반 목록을 반환."""
    d, bad = st.data, []
    aggrs = {a["name"] for a in d["aggregates"]}
    vols = {(v["vserver"], v["name"]) for v in d["volumes"]}
    ports = {(p["node"], p["port"]) for p in d["ports"]}
    if len(d["disks"]) != 78:
        bad.append("disk count")
    for v in d["volumes"]:
        if v["aggr"] not in aggrs:
            bad.append(f"volume {v['name']} aggr")
        if v["used_gb"] > v["total_gb"] and v["total_gb"] > 0:
            bad.append(f"volume {v['name']} used>total")
    for dk in d["disks"]:
        if dk["container_type"] == "aggregate" and dk["container_name"] not in aggrs:
            bad.append(f"disk {dk['name']} aggregate")
        if dk["container_type"] == "unassigned" and dk["owner"] != "-":
            bad.append(f"disk {dk['name']} owner")
    for r in d["snapmirror"]["relationships"]:
        if tuple(r["src"].split(":")) not in vols or tuple(r["dst"].split(":")) not in vols:
            bad.append(f"snapmirror {r['dst']} volume missing")
        if r["healthy"] and not r["common_snapshot"]:
            bad.append(f"snapmirror {r['dst']} healthy without common snapshot")
        if r["common_snapshot"] and not any(s["name"] == r["common_snapshot"] for s in d["snapshots"]):
            bad.append(f"snapmirror {r['dst']} common snapshot not found")
    for s in d["snapshots"]:
        if (s["vserver"], s["volume"]) not in vols:
            bad.append(f"snapshot {s['name']} volume")
    for l in d["lifs"]:
        if (l["current_node"], l["current_port"]) not in ports or (l["home_node"], l["home_port"]) not in ports:
            bad.append(f"lif {l['lif']} port")
    for sh_ in d["nas"]["shares"]:
        if (sh_["svm"], sh_["volume"]) not in vols:
            bad.append(f"share {sh_['name']} volume")
    for k, v in d["perf"]["volumes"].items():
        if v["qos"] and v["qos"] not in {p["name"] for p in d["perf"]["qos_policies"]}:
            bad.append(f"perf {k} qos policy")
    # 헬스: 저장된 알림/서브시스템이 현재 상태에서 다시 계산한 결과와 같아야 함
    specs = derive(d)
    stored = sorted((a["node"], a["id"], a["resource"]) for a in d["alerts"] if a["id"] in __import__("ontap_sim.health", fromlist=["x"]).MANAGED_IDS)
    fresh = sorted((s["node"], s["id"], s["resource"]) for s in specs)
    if stored != fresh:
        bad.append(f"alerts out of sync: {set(stored) ^ set(fresh)}")
    for k, v in subsystems(d, specs).items():
        if d["subsystems"][k] != v:
            bad.append(f"subsystem {k}")
    for n in d["cluster"]["nodes"]:
        if d["failover"][n]["partner"] not in d["cluster"]["nodes"]:
            bad.append("failover partner")
    return bad


# ---------------------------------------------------------------- 실습별 풀이 (테스트 전용)
def solve(sh, n):
    st = sh.state
    r = lambda *c: run(sh, *c)
    SP = ("system service-processor network modify -node FAS8300-01 -address-family IPv4 -dhcp none "
          "-ip-address 1.1.1.20 -netmask 255.255.255.0 -gateway 1.1.1.1")
    ACCESS = "sim nas test-access -protocol smb -client-ip 192.0.2.101 -user lab_user1 -share ADMINNAS"
    r("set -confirmations off")
    if n == 0:
        r("system health subsystem show", "system health alert show", "storage failover show", "cluster ha show",
          "storage aggregate show", "storage disk show -container-type spare|unassigned|broken",
          "network interface show", "df -g", "event log show -severity alert|error")
    elif n == 1:
        r("storage disk assign -disk 1.2.1 -owner FAS8300-02")
    elif n == 2:
        r(SP)
    elif n == 3:
        r("storage disk fail -disk 1.0.5")
    elif n == 4:
        r("volume size -vserver NAS -volume CATANAS -new-size +500g")
    elif n == 5:
        r("network interface revert -vserver NAS -lif N2_cloud")
    elif n == 6:
        r("storage failover takeover -ofnode FAS8300-02", "storage failover giveback -ofnode FAS8300-02")
    elif n == 7:
        r("event log show -severity alert")
    elif n == 8:
        r("set diag", "debug sim port-down -node FAS8300-01 -port a0a", "debug sim port-up -node FAS8300-01 -port a0a",
          "set admin", "network interface revert -vserver NAS -lif NAS01")
    elif n == 9:
        r("volume snapshot delete -vserver NAS -volume DANAS -snapshot daily.*")
    elif n == 10:
        r("cluster ha modify -configured false", "cluster ha modify -configured true")
    elif n == 11:
        r("system node show", "system health subsystem show", "system health alert show", "storage failover show",
          "storage aggregate show", "network interface show")
    elif n == 12:
        r("snapmirror show", "snapmirror policy show", "volume snapshot policy show",
          "snapmirror update -destination-path NAS_DR:ADMINNAS_dst")
    elif n == 13:
        r("snapmirror update -destination-path NAS_DR:ADMINNAS_dst",
          "volume size -vserver NAS_DR -volume ADMINNAS_dst -new-size +100g",
          "snapmirror update -destination-path NAS_DR:ADMINNAS_dst")
    elif n == 14:
        r("snapmirror update -destination-path NAS_DR:CALLWAS_dst", "sim snapshot retention -volume CALLWAS",
          "snapmirror resync -destination-path NAS_DR:CALLWAS_dst")
    elif n == 15:
        r(ACCESS, "network interface modify -vserver NAS -lif * -status-admin up")
    elif n == 16:
        r("vserver export-policy rule modify -vserver NAS -policyname lab_nfs -ruleindex 1 -clientmatch 192.0.2.0/24",
          "vserver cifs share access-control create -vserver NAS -share ADMINNAS -user-or-group LAB\\NAS-Users -permission Change")
    elif n == 17:
        r(ACCESS, "vserver services name-service dns modify -vserver NAS -name-servers 192.0.2.53")
    elif n == 18:
        r("sim perf analyze REC", "qos policy-group create -policy-group pg_fax -vserver NAS -max-throughput 6000iops",
          "volume modify -vserver NAS -volume FAXTRANSNAS -qos-policy-group pg_fax")
    elif n == 19:
        r("qos policy-group modify -policy-group pg_cloud -max-throughput 6000iops")
    elif n == 20:
        r("security login unlock -username svc_monitor", "sim security run-as lab_ops",
          "volume size -vserver NAS -volume CATANAS -new-size +10g", "sim security run-as admin",
          "security login modify -user-or-group-name lab_ops -role backup-ops")
    elif n == 21:
        r("security certificate create -vserver NAS -common-name NAS-CIFS.lab.example.local -type server -expire-days 365")
        new = [c for c in st.data["security"]["certs"] if not c["active"]][0]["serial"]
        r(f"security ssl modify -vserver NAS -common-name NAS-CIFS.lab.example.local -serial {new}",
          "vserver services name-service dns modify -vserver NAS -name-servers 192.0.2.53")
    elif n == 22:
        r("system node environment sensors show -node FAS8300-01", "sim sp sensors -node FAS8300-01",
          "sim hw field-action -node FAS8300-01 -component PSU2 -action replace",
          "sim hw field-action -node FAS8300-01 -component FAN2 -action replace")
    elif n == 23:
        r("sim hw field-action -node FAS8300-02 -component NVMEM -action replace",
          "sim hw field-action -node FAS8300-01 -component DIMM-B1 -action replace")
    elif n == 24:
        r("sim hw field-action -node FAS8300-02 -component IOM-B -shelf 1.1 -action reseat",
          "sim hw field-action -node FAS8300-01 -component SFP -port a0b -action replace",
          "network interface revert -vserver NAS -lif N1_cloud", SP)
    elif n == 25:
        r("cluster image update -version 9.99.1P1", SP,
          "volume size -vserver NAS_DR -volume ADMINNAS_dst -new-size +100g",
          "snapmirror update -destination-path NAS_DR:ADMINNAS_dst",
          "cluster image validate -version 9.99.1P1",
          "sim change approve -ticket CHG-1001 -reason test -compat-checked true",
          "cluster image update -version 9.99.1P1")
    elif n == 26:
        r("cluster image validate -version 9.99.1P1",
          "sim change approve -ticket CHG-2002 -reason test -compat-checked true",
          "cluster image update -version 9.99.1P1", "sim upgrade verify", "sim upgrade rollback-guide",
          "network interface revert -vserver NAS -lif NAS01",
          "snapmirror update -destination-path NAS_DR:ADMINNAS_dst")
    elif n == 27:
        r("system license add -license-code DUMMY-SnapMirror-0001",
          "system node autosupport modify -node * -mail-hosts mail.example.local",
          "system node autosupport invoke -node * -type test")
    elif n == 28:
        bad = [b for b in st.data["backups"] if b["integrity"] != "ok"][0]["name"]
        r("system configuration backup create -node FAS8300-01 -backup-name FAS8300.manual.lab.7z -backup-type cluster",
          f"system configuration backup delete -node FAS8300-01 -backup {bad}",
          "sim backup restore-checklist FAS8300.manual.lab.7z")


class AllLabsTest(unittest.TestCase):
    def test_every_lab_is_solvable_and_consistent(self):
        sh = make_shell()
        self.addCleanup(sh._tmp.cleanup)
        self.assertEqual(sorted(labs.LABS), list(range(29)))
        for n in sorted(labs.LABS):
            with self.subTest(lab=n):
                run(sh, f"lab start {n}")
                self.assertEqual(check_invariants(sh.state), [], f"lab {n} start state inconsistent")
                before = [ok for _, ok, _ in labs.LABS[n].check(sh.state)]
                if n not in (0, 7, 11):          # 조회 전용 실습은 시작 직후에도 일부 기준이 이미 충족될 수 있음
                    self.assertFalse(all(before), f"lab {n} already complete right after start")
                solve(sh, n)
                out = run(sh, "lab check")
                self.assertIn(f"LAB {n} COMPLETE", out, out)
                self.assertEqual(check_invariants(sh.state), [], f"lab {n} end state inconsistent")


class LabFrameworkTest(unittest.TestCase):
    def setUp(self):
        self.sh = make_shell()
        self.addCleanup(self.sh._tmp.cleanup)

    def test_lab_start_resets_previous_work(self):
        run(self.sh, "lab start 1", "storage disk assign -disk 1.2.1 -owner FAS8300-02")
        self.assertEqual(self.sh.state.disk("1.2.1")["container_type"], "spare")
        run(self.sh, "lab start 2")
        self.assertEqual(self.sh.state.disk("1.2.1")["container_type"], "unassigned")

    def test_state_persists_within_same_lab(self):
        run(self.sh, "lab start 13", "volume size -vserver NAS_DR -volume ADMINNAS_dst -new-size +100g")
        out = run(self.sh, "lab check")                 # start 를 다시 하지 않으면 유지
        self.assertIn("PASS", out)
        self.assertGreater([v for v in self.sh.state.data["volumes"] if v["name"] == "ADMINNAS_dst"][0]["total_gb"], 500)

    def test_lab_start_resets_session_privilege_and_role(self):
        run(self.sh, "sim security run-as lab_ops")
        self.sh.priv = "diagnostic"
        run(self.sh, "lab start 1")
        self.assertEqual((self.sh.role, self.sh.priv, self.sh.user), ("admin", "admin", "admin"))

    def test_invalid_lab_and_no_active_lab(self):
        self.assertIn("does not exist", run(self.sh, "lab start 99"))
        self.assertIn("no active lab", run(self.sh, "lab steps"))
        run(self.sh, "lab start 12")
        self.assertIn("1.", run(self.sh, "lab steps"))
        self.assertIn("힌트 1/", run(self.sh, "lab hint"))
        self.assertIn("정상 기준", run(self.sh, "lab info"))

    def test_lab_state_saved_to_json(self):
        run(self.sh, "lab start 15")
        st2 = State(self.sh.state.path)
        st2.load()
        self.assertEqual(st2.data["lab"]["id"], 15)
        self.assertTrue(all(l["admin"] == "down" for l in st2.data["lifs"] if l["vserver"] == "NAS"))

    def test_reset_restores_initial_state(self):
        run(self.sh, "lab start 22")
        self.assertTrue(self.sh.state.data["alerts"])
        self.sh.state.load(reset=True)
        self.assertEqual({a["id"] for a in self.sh.state.data["alerts"]}, {"SPLinkDownAlert"})
        self.assertIsNone(self.sh.state.data["lab"])
        self.assertEqual(check_invariants(self.sh.state), [])


class InitialStateTest(unittest.TestCase):
    def test_initial_new_areas_are_healthy_and_old_answers_unchanged(self):
        sh = make_shell()
        self.addCleanup(sh._tmp.cleanup)
        st = sh.state
        self.assertEqual({a["id"] for a in st.data["alerts"]}, {"SPLinkDownAlert"})          # 기존 정답 유지
        self.assertTrue(all(r["healthy"] for r in st.data["snapmirror"]["relationships"]))
        self.assertTrue(lab_ok := all(l.get("admin", "up") == "up" for l in st.data["lifs"]))
        self.assertTrue(evaluate(st, "smb", "192.0.2.101", "lab_user1", "ADMINNAS", None, None, True)[1])
        self.assertTrue(evaluate(st, "nfs", "192.0.2.101", None, None, "ADMINNAS", None, True)[1])
        self.assertTrue(perf.compute(st.data) and all(x["lat_ms"] < 10 for x in perf.compute(st.data)["vols"].values()))
        self.assertEqual(check_invariants(st), [])

    def test_all_faults_keep_state_consistent(self):
        for name in faults.FAULTS:
            with self.subTest(fault=name):
                sh = make_shell()
                self.addCleanup(sh._tmp.cleanup)
                faults.inject(sh.state, name)
                self.assertEqual(check_invariants(sh.state), [])


class DataProtectionTest(unittest.TestCase):
    def setUp(self):
        self.sh = make_shell()
        self.addCleanup(self.sh._tmp.cleanup)

    def test_show_and_filters_and_errors(self):
        out = run(self.sh, "snapmirror show")
        self.assertIn("NAS_DR:ADMINNAS_dst", out)
        self.assertIn("3 entries were displayed.", out)
        self.assertIn("There are no entries", run(self.sh, "snapmirror show -healthy false"))
        self.assertIn("not found", run(self.sh, "snapmirror update -destination-path NAS_DR:nope"))
        self.assertIn("invalid argument", run(self.sh, "snapmirror show -bogus x"))
        self.assertIn('is invalid for type <true | false>', run(self.sh, "snapmirror show -healthy maybe"))

    def test_dest_full_failure_and_recovery_consistency(self):
        faults.inject(self.sh.state, "snapmirror-dest-full")
        out = run(self.sh, "snapmirror show -instance -destination-path NAS_DR:ADMINNAS_dst")
        self.assertIn("out of space", out)
        self.assertIn("sim.snapmirror.transfer.failed", run(self.sh, "event log show -event *snapmirror*"))
        self.assertIn("FAILED", run(self.sh, "snapmirror update -destination-path NAS_DR:ADMINNAS_dst"))
        self.assertIn("Not enough free space", run(self.sh, "volume size -vserver NAS_DR -volume ADMINNAS_dst -new-size +9999t"))
        run(self.sh, "volume size -vserver NAS_DR -volume ADMINNAS_dst -new-size +100g")
        self.assertIn("SUCCESS", run(self.sh, "snapmirror update -destination-path NAS_DR:ADMINNAS_dst"))
        self.assertIn("sim.snapmirror.transfer.completed", run(self.sh, "event log show -event *snapmirror*"))
        self.assertTrue(all(r["healthy"] for r in self.sh.state.data["snapmirror"]["relationships"]))

    def test_resync_needed_and_confirmation(self):
        faults.inject(self.sh.state, "snapmirror-lost-base")
        self.assertIn("No common snapshot", run(self.sh, "snapmirror update -destination-path NAS_DR:CALLWAS_dst"))
        run(self.sh, "snapmirror resync -destination-path NAS_DR:CALLWAS_dst", answers=["n"])      # 취소
        self.assertFalse([r for r in self.sh.state.data["snapmirror"]["relationships"] if r["src"].endswith("CALLWAS")][0]["healthy"])
        out = run(self.sh, "snapmirror resync -destination-path NAS_DR:CALLWAS_dst", answers=["y"])
        self.assertIn("resync 완료", out)
        self.assertIn("healthy", "healthy" if self.sh.state.data["snapmirror"]["relationships"][1]["healthy"] else "")

    def test_snapmirror_owned_snapshot_cannot_be_deleted(self):
        out = run(self.sh, "volume snapshot delete -vserver NAS -volume ADMINNAS -snapshot snapmirror.*", answers=["y"])
        self.assertIn("in use by SnapMirror", out)
        self.assertIn("snapmirror", run(self.sh, "volume snapshot show -volume ADMINNAS"))

    def test_license_expiry_blocks_snapmirror_update(self):
        faults.inject(self.sh.state, "snapmirror-license")
        self.assertIn("license", run(self.sh, "snapmirror update -destination-path NAS_DR:ADMINNAS_dst"))
        run(self.sh, "system license add -license-code DUMMY-SnapMirror-0001")
        self.assertIn("SUCCESS", run(self.sh, "snapmirror update -destination-path NAS_DR:ADMINNAS_dst"))

    def test_retention_analysis(self):
        out = run(self.sh, "sim snapshot retention -volume ADMINNAS")
        self.assertIn("CANDIDATE", out)
        self.assertIn("PROTECTED", out)
        self.assertIn("분석 전용", out)

    def test_volume_modify_validation(self):
        self.assertIn("does not exist", run(self.sh, "volume modify -vserver NAS -volume ADMINNAS -snapshot-policy nope"))
        self.assertIn("missing parameter", run(self.sh, "volume modify -vserver NAS -volume ADMINNAS"))
        run(self.sh, "volume modify -vserver NAS -volume ADMINNAS -snapshot-policy default-1weekly")
        self.assertIn("default-1weekly", run(self.sh, "sim snapshot retention -volume ADMINNAS"))


class NasTest(unittest.TestCase):
    def setUp(self):
        self.sh = make_shell()
        self.addCleanup(self.sh._tmp.cleanup)
        self.st = self.sh.state
        self.smb = lambda **kw: evaluate(self.st, "smb", "192.0.2.101", kw.get("user", "lab_user1"), "ADMINNAS", None, None, kw.get("write", False))

    def test_result_is_derived_from_state_not_fixed(self):
        faults.inject(self.st, "nas-lif-down")
        out = run(self.sh, "sim nas test-access -protocol smb -client-ip 192.0.2.101 -user lab_user1 -share ADMINNAS")
        self.assertIn("[FAIL] 데이터 LIF", out)
        self.assertIn("ACCESS DENIED", out)
        self.assertIn("sim.nas.access.denied", run(self.sh, "event log show -event *sim.nas.access*"))

    def test_lif_port_down_with_migration_still_reachable_but_all_down_is_not(self):
        run(self.sh, "set diag", "debug sim port-down -node FAS8300-01 -port a0a", answers=["y"])
        self.assertTrue(self.smb()[1])                                                   # NAS01 이 파트너로 이동 -> 접근 가능
        for l in self.st.data["lifs"]:
            if l["vserver"] == "NAS":
                l["admin"] = "down"
        self.assertFalse(self.smb()[1])

    def test_export_policy_and_acl_diagnosis_and_fix(self):
        faults.inject(self.st, "nas-export-deny")
        faults.inject(self.st, "nas-share-acl")
        out = run(self.sh, "sim nas test-access -protocol nfs -client-ip 192.0.2.101 -volume ADMINNAS")
        self.assertIn("matches no rule", out)
        self.assertIn("denied", run(self.sh, "vserver export-policy check-access -vserver NAS -client-ip 192.0.2.101 -volume ADMINNAS -access-type read"))
        self.assertIn("effective=No_access", run(self.sh, "sim nas test-access -protocol smb -client-ip 192.0.2.101 -user lab_user1 -share ADMINNAS -write"))
        run(self.sh, "vserver export-policy rule modify -vserver NAS -policyname lab_nfs -ruleindex 1 -clientmatch 192.0.2.0/24")
        run(self.sh, "vserver cifs share access-control create -vserver NAS -share ADMINNAS -user-or-group LAB\\NAS-Users -permission Change")
        self.assertTrue(evaluate(self.st, "nfs", "192.0.2.101", None, None, "ADMINNAS", None, True)[1])
        self.assertTrue(self.smb(write=True)[1])
        self.assertFalse(self.smb(user="lab_user2", write=True)[1])                      # Read 그룹은 쓰기 불가
        self.assertFalse(self.smb(user="lab_guest")[1])

    def test_ad_failure_affects_cifs_and_external_auth_together(self):
        faults.inject(self.st, "ad-unreachable")
        self.assertIn("UNREACHABLE", run(self.sh, "vserver cifs show"))
        self.assertIn("unreachable", run(self.sh, "vserver cifs domain discovered-servers show"))
        self.assertIn("UNREACHABLE", run(self.sh, "sim security ext-auth show"))
        self.assertIn("external auth unreachable", run(self.sh, "sim security run-as LAB\\storage-admins"))
        self.assertFalse(self.smb()[1])
        run(self.sh, "vserver services name-service dns modify -vserver NAS -name-servers 192.0.2.53")
        self.assertTrue(ad_ok(self.st))
        self.assertTrue(self.smb()[1])
        self.assertIn("connected", run(self.sh, "sim security ext-auth show"))

    def test_input_validation(self):
        self.assertIn("not a valid IP", run(self.sh, "vserver services name-service dns modify -vserver NAS -name-servers nothost"))
        self.assertIn("not found", run(self.sh, "vserver export-policy rule modify -vserver NAS -policyname nope -ruleindex 1 -clientmatch 1.1.1.1"))
        self.assertIn("clientmatch", run(self.sh, "vserver export-policy rule modify -vserver NAS -policyname lab_nfs -ruleindex 1 -clientmatch not-an-ip"))
        self.assertIn("missing parameter", run(self.sh, "sim nas test-access -protocol smb -client-ip 192.0.2.101"))
        self.assertIn("invalid value", run(self.sh, "sim nas test-access -protocol nfs -client-ip x -volume ADMINNAS"))

    def test_license_missing_blocks_nas(self):
        for l in self.st.data["licenses"]:
            if l["package"] == "CIFS":
                l["expiration"] = "2000-01-01"
        self.assertFalse(self.smb()[1])
        self.assertIn("CIFS license", run(self.sh, "sim nas test-access -protocol smb -client-ip 192.0.2.101 -user lab_user1 -share ADMINNAS"))


class PerformanceTest(unittest.TestCase):
    def setUp(self):
        self.sh = make_shell()
        self.addCleanup(self.sh._tmp.cleanup)

    def test_noisy_neighbor_flags_same_aggregate_only(self):
        faults.inject(self.sh.state, "perf-latency-spike")
        cur = perf.compute(self.sh.state.data)
        self.assertGreater(cur["nodes"]["FAS8300-02"]["cpu"], 80)
        self.assertLess(cur["nodes"]["FAS8300-01"]["cpu"], 50)
        self.assertGreaterEqual(cur["vols"]["REC"]["lat_ms"], 10)
        self.assertLess(cur["vols"]["ADMINNAS"]["lat_ms"], 10)                           # 다른 aggr/노드는 영향 없음
        self.assertIn("sim.perf.latency.high", run(self.sh, "event log show -event *sim.perf*"))

    def test_iops_latency_relationship_and_sample_label(self):
        base = perf.compute(self.sh.state.data)["vols"]["REC"]["lat_ms"]
        faults.inject(self.sh.state, "perf-latency-spike")
        self.assertGreater(perf.compute(self.sh.state.data)["vols"]["REC"]["lat_ms"], base * 3)
        for cmd in ("sim perf summary", "qos statistics volume performance show", "sim perf analyze REC"):
            self.assertIn("SAMPLE DATA", run(self.sh, cmd))

    def test_qos_throttle_distinguished_from_node_saturation(self):
        faults.inject(self.sh.state, "perf-qos-throttle")
        out = run(self.sh, "sim perf analyze cloud")
        self.assertIn("QoS 상한에 의한 제한", out)
        self.assertNotIn("노드(CPU) 포화 후보", out)
        self.assertNotIn("Aggregate(디스크) 포화 후보", out)
        self.assertIn("추가 점검 항목", out)
        self.assertNotIn("원인은 확실", out)
        faults.inject(self.sh.state, "perf-latency-spike")
        out2 = run(self.sh, "sim perf analyze REC")
        self.assertIn("노드(CPU) 포화 후보", out2)
        self.assertNotIn("QoS 상한에 의한 제한", out2)

    def test_before_after_comparison_via_history(self):
        faults.inject(self.sh.state, "perf-qos-throttle")
        bad = self.sh.state.data["perf"]["volumes"]["cloud"]["history"][-1]["lat_ms"]
        run(self.sh, "qos policy-group modify -policy-group pg_cloud -max-throughput 6000iops")
        good = self.sh.state.data["perf"]["volumes"]["cloud"]["history"][-1]["lat_ms"]
        self.assertLess(good, bad)
        self.assertIn("sim.perf.latency.normalized", run(self.sh, "event log show -event *sim.perf*"))
        self.assertIn("sim.qos.policy.modified", run(self.sh, "event log show -event *sim.qos*"))

    def test_qos_validation(self):
        self.assertIn("does not exist", run(self.sh, "qos policy-group modify -policy-group nope -max-throughput 100iops"))
        self.assertIn("invalid value", run(self.sh, "qos policy-group modify -policy-group pg_cloud -max-throughput 100mb/s"))
        self.assertIn("already exists", run(self.sh, "qos policy-group create -policy-group pg_cloud -vserver NAS"))
        self.assertIn("does not exist", run(self.sh, "volume modify -vserver NAS -volume cloud -qos-policy-group nope"))
        self.assertIn("not part of", run(self.sh, "sim perf history DANAS"))


class SecurityTest(unittest.TestCase):
    def setUp(self):
        self.sh = make_shell()
        self.addCleanup(self.sh._tmp.cleanup)

    def test_rbac_readonly_denied_and_audited(self):
        run(self.sh, "sim security run-as lab_ops")
        self.assertIn("insufficient privileges", run(self.sh, "volume size -vserver NAS -volume CATANAS -new-size +10g"))
        self.assertIn("insufficient privileges", run(self.sh, "snapmirror update -destination-path NAS_DR:ADMINNAS_dst"))
        self.assertIn("aggr1", run(self.sh, "storage aggregate show"))                   # show 는 허용
        self.assertEqual(self.sh.state.data["cluster"]["nodes"][0], "FAS8300-01")
        run(self.sh, "sim security run-as admin")
        out = run(self.sh, "sim security audit show -user lab_ops -result denied")
        self.assertIn("volume size", out)

    def test_role_scope_before_after_change(self):
        run(self.sh, "sim security run-as lab_ops")
        self.assertIn("insufficient privileges", run(self.sh, "snapmirror update -destination-path NAS_DR:ADMINNAS_dst"))
        run(self.sh, "sim security run-as admin", "security login modify -user-or-group-name lab_ops -role backup-ops")
        run(self.sh, "sim security run-as lab_ops")
        self.assertIn("SUCCESS", run(self.sh, "snapmirror update -destination-path NAS_DR:ADMINNAS_dst"))
        self.assertIn("insufficient privileges", run(self.sh, "volume size -vserver NAS -volume CATANAS -new-size +10g"))
        self.assertIn("sim.security.role.changed", run(self.sh, "event log show -event *role*"))

    def test_netops_scope(self):
        run(self.sh, "sim security run-as lab_net")
        self.assertNotIn("insufficient", run(self.sh, "network interface revert -vserver NAS -lif N2_cloud"))
        self.assertIn("insufficient privileges", run(self.sh, "storage disk assign -disk 1.2.1 -owner FAS8300-02"))

    def test_admin_role_guards(self):
        self.assertIn("must keep the admin role", run(self.sh, "security login modify -user-or-group-name admin -role readonly"))
        run(self.sh, "security login modify -user-or-group-name lab_ops -role admin", answers=["n"])
        self.assertEqual([u for u in self.sh.state.data["security"]["users"] if u["name"] == "lab_ops"][0]["role"], "readonly")
        self.assertIn("does not exist", run(self.sh, "security login modify -user-or-group-name lab_ops -role nope"))
        self.assertIn("not found", run(self.sh, "sim security run-as nobody"))

    def test_login_failure_events_and_lock(self):
        faults.inject(self.sh.state, "login-brute-force")
        out = run(self.sh, "sim security failed-logins")
        self.assertIn("198.51.100.77", out)
        self.assertIn("svc_monitor", out)
        self.assertIn("true", run(self.sh, "security login show -locked true"))
        self.assertIn("is locked", run(self.sh, "sim security run-as svc_monitor"))
        run(self.sh, "security login unlock -username svc_monitor")
        self.assertIn("There are no entries", run(self.sh, "security login show -locked true"))
        self.assertIn("not locked", run(self.sh, "security login unlock -username svc_monitor"))

    def test_certificate_expiry_alert_and_renewal(self):
        faults.inject(self.sh.state, "cert-expiring")
        self.assertIn("CertificateExpiringAlert", run(self.sh, "system health alert show"))
        run(self.sh, "security certificate create -vserver NAS -common-name NAS-CIFS.lab.example.local -type server -expire-days 365")
        self.assertIn("CertificateExpiringAlert", run(self.sh, "system health alert show"))   # 생성만으로는 해소되지 않음
        new = [c for c in self.sh.state.data["security"]["certs"] if not c["active"]][0]["serial"]
        run(self.sh, f"security ssl modify -vserver NAS -common-name NAS-CIFS.lab.example.local -serial {new}")
        self.assertNotIn("CertificateExpiringAlert", run(self.sh, "system health alert show"))
        self.assertIn("not found", run(self.sh, "security ssl modify -vserver NAS -common-name x -serial 00"))

    def test_expired_certificate_cannot_be_activated_and_active_delete_confirms(self):
        c = self.sh.state.data["security"]["certs"][1]
        c["expires"] = "2020-01-01"
        run(self.sh, "debug sim noop")      # 존재하지 않는 명령은 무시됨
        self.sh.state.sync_health()
        self.assertIn("CertificateExpiredAlert", run(self.sh, "system health alert show"))
        self.assertIn("already expired", run(self.sh, f"security ssl modify -vserver NAS -common-name {c['cn']} -serial {c['serial']}"))
        run(self.sh, f"security certificate delete -vserver NAS -common-name {c['cn']} -serial {c['serial']}", answers=["n"])
        self.assertIn(c, self.sh.state.data["security"]["certs"])

    def test_no_secrets_stored(self):
        blob = json.dumps(self.sh.state.data).lower()
        for word in ("password\":", "passwd", "token", "secret", "private key", "begin certificate"):
            self.assertNotIn(word, blob)


class HardwareTest(unittest.TestCase):
    def setUp(self):
        self.sh = make_shell()
        self.addCleanup(self.sh._tmp.cleanup)

    def test_psu_fail_raises_and_replace_clears_with_events(self):
        faults.inject(self.sh.state, "hw-psu-fail")
        self.assertEqual(self.sh.state.data["subsystems"]["Environment"], "degraded")
        self.assertIn("PowerSupplyFailAlert", run(self.sh, "system health alert show"))
        self.assertIn("FAILED", run(self.sh, "system node environment sensors show -node FAS8300-01 -type discrete"))
        self.assertIn("sim.hw.psu.failed", run(self.sh, "sim sp events -node FAS8300-01"))
        run(self.sh, "sim hw field-action -node FAS8300-01 -component PSU2 -action replace")
        self.assertEqual(self.sh.state.data["subsystems"]["Environment"], "ok")
        self.assertNotIn("PowerSupplyFailAlert", run(self.sh, "system health alert show"))
        self.assertIn("sim.hw.fieldaction.completed", run(self.sh, "event log show -event *fieldaction*"))

    def test_fan_failure_raises_temperature_and_wrong_action_has_no_effect(self):
        faults.inject(self.sh.state, "hw-fan-fail")
        alerts = run(self.sh, "system health alert show")
        self.assertIn("FanFailAlert", alerts)
        self.assertIn("TemperatureHighAlert", alerts)
        out = run(self.sh, "sim hw field-action -node FAS8300-01 -component FAN2 -action reseat")
        self.assertIn("변하지 않았습니다", out)
        self.assertIn("FanFailAlert", run(self.sh, "system health alert show"))
        run(self.sh, "sim hw field-action -node FAS8300-01 -component FAN2 -action replace")
        self.assertEqual({"SPLinkDownAlert"}, {a["id"] for a in self.sh.state.data["alerts"]})
        self.assertIn("CPU Temp", run(self.sh, "system node environment sensors show -node FAS8300-01 -type thermal"))

    def test_memory_and_nvmem(self):
        faults.inject(self.sh.state, "hw-nvmem-low")
        faults.inject(self.sh.state, "hw-dimm-ecc")
        self.assertEqual(self.sh.state.data["subsystems"]["Memory"], "degraded")
        self.assertIn("LOW", run(self.sh, "system node environment sensors show -type nvmem"))
        self.assertIn("1240", run(self.sh, "sim hw dimm"))
        run(self.sh, "sim hw field-action -node FAS8300-02 -component NVMEM -action replace")
        self.assertEqual(self.sh.state.data["subsystems"]["Memory"], "degraded")             # DIMM 이 남아 있음
        run(self.sh, "sim hw field-action -node FAS8300-01 -component DIMM-B1 -action replace")
        self.assertEqual(self.sh.state.data["subsystems"]["Memory"], "ok")

    def test_iom_single_path(self):
        faults.inject(self.sh.state, "hw-iom-offline")
        self.assertIn("SINGLE-PATH", run(self.sh, "storage shelf show"))
        self.assertEqual(self.sh.state.data["subsystems"]["SAS-connect"], "degraded")
        run(self.sh, "sim hw field-action -node FAS8300-02 -component IOM-B -shelf 1.1 -action reseat")
        self.assertNotIn("SINGLE-PATH", run(self.sh, "storage shelf show"))
        self.assertEqual(self.sh.state.data["subsystems"]["SAS-connect"], "ok")

    def test_sfp_failure_moves_lifs_and_requires_revert(self):
        faults.inject(self.sh.state, "hw-sfp-fail")
        self.assertIn("rx-loss", run(self.sh, "sim hw sfp -node FAS8300-01"))
        self.assertIn("rx-loss", run(self.sh, "system health alert show"))
        self.assertIn("false", run(self.sh, "network interface show -lif N1_cloud"))
        run(self.sh, "sim hw field-action -node FAS8300-01 -component SFP -port a0b -action replace")
        self.assertNotIn("PortLinkDownAlert", run(self.sh, "system health alert show"))
        self.assertIn("false", run(self.sh, "network interface show -lif N1_cloud"))         # 자동 복귀 없음
        run(self.sh, "network interface revert -vserver NAS -lif N1_cloud")
        self.assertNotIn("false", run(self.sh, "network interface show -lif N1_cloud"))

    def test_field_action_validation_and_sim_only_marking(self):
        self.assertIn("already healthy", run(self.sh, "sim hw field-action -node FAS8300-01 -component PSU1 -action replace"))
        self.assertIn("Unknown component", run(self.sh, "sim hw field-action -node FAS8300-01 -component XYZ -action replace"))
        self.assertIn("for IOM use", run(self.sh, "sim hw field-action -node FAS8300-01 -component IOM-A -action reseat"))
        faults.inject(self.sh.state, "hw-psu-fail")
        self.assertIn("실제 ONTAP CLI 로는 수행할 수 없습니다", run(self.sh, "sim hw field-action -node FAS8300-01 -component PSU2 -action replace"))
        self.assertIn("SP 에 SSH 로 접속", run(self.sh, "sim sp sensors -node FAS8300-01"))
        top = run(self.sh, "?")
        self.assertIn("SIMULATOR-ONLY", top)                       # sim / lab 디렉터리가 최상위 도움말에 표시
        self.assertIn("[SIM-ONLY]", run(self.sh, "sim nas ?"))


class UpgradeTest(unittest.TestCase):
    V = "9.99.1P1"

    def setUp(self):
        self.sh = make_shell()
        self.addCleanup(self.sh._tmp.cleanup)
        self.st = self.sh.state

    def test_initial_blocked_by_major_alert_and_update_refused(self):
        out = run(self.sh, f"cluster image validate -version {self.V}")
        self.assertIn("FAILED", out)
        self.assertIn("작업 중단", out)
        self.assertIn("수동 검증", out)
        self.assertIn("BLOCKED", run(self.sh, f"cluster image update -version {self.V}"))
        self.assertEqual(self.st.data["upgrade"]["state"], "idle")
        self.assertIn("sim.upgrade.blocked", run(self.sh, "event log show -event *upgrade*"))

    def test_compatibility_is_never_judged(self):
        out = run(self.sh, f"cluster image validate -version {self.V}")
        self.assertEqual(out.count("미검증"), 3)
        self.assertIn("미검증", run(self.sh, "sim upgrade compat"))
        self.assertIn("판정하지 않습니다", run(self.sh, "sim upgrade compat"))

    def test_each_blocking_condition_blocks(self):
        run(self.sh, "set -confirmations off")
        labs.prepare_upgrade_ready(self.st)
        self.assertFalse(upgrade_cmd.blocking_failures(upgrade_cmd.run_prechecks(self.st)))
        for fault_name, key in (("snapmirror-dest-full", "SnapMirror"), ):
            faults.inject(self.st, fault_name)
            fails = upgrade_cmd.blocking_failures(upgrade_cmd.run_prechecks(self.st))
            self.assertTrue(any("SnapMirror" in f[1] for f in fails))
        self.sh2 = make_shell()
        self.addCleanup(self.sh2._tmp.cleanup)
        labs.prepare_upgrade_ready(self.sh2.state)
        run(self.sh2, "cluster ha modify -configured false", answers=["y"])
        self.assertTrue(any("HA" in f[1] for f in upgrade_cmd.blocking_failures(upgrade_cmd.run_prechecks(self.sh2.state))))
        self.sh3 = make_shell()
        self.addCleanup(self.sh3._tmp.cleanup)
        labs.prepare_upgrade_ready(self.sh3.state)
        run(self.sh3, "storage failover takeover -ofnode FAS8300-02", answers=["y"])
        self.assertTrue(upgrade_cmd.blocking_failures(upgrade_cmd.run_prechecks(self.sh3.state)))

    def test_approval_requires_validation_and_compat_confirmation(self):
        labs.prepare_upgrade_ready(self.st)
        self.assertIn("run \"cluster image validate\"", run(self.sh, "sim change approve -ticket C1 -reason r -compat-checked true"))
        run(self.sh, f"cluster image validate -version {self.V}")
        self.assertIn("미검증", run(self.sh, "sim change approve -ticket C1 -reason r"))
        self.assertIsNone(self.st.data["change"])
        self.assertIn("승인 기록", run(self.sh, "sim change approve -ticket C1 -reason r -compat-checked true"))
        self.assertEqual(self.st.data["change"]["ticket"], "C1")
        run(self.sh, "sim change revoke")
        self.assertIsNone(self.st.data["change"])

    def test_update_needs_validate_and_approval_and_confirmation(self):
        labs.prepare_upgrade_ready(self.st)
        self.assertIn("validate", run(self.sh, f"cluster image update -version {self.V}"))
        run(self.sh, f"cluster image validate -version {self.V}")
        self.assertIn("no approved change", run(self.sh, f"cluster image update -version {self.V}"))
        run(self.sh, "sim change approve -ticket C1 -reason r -compat-checked true")
        run(self.sh, f"cluster image update -version {self.V}", answers=["n"])
        self.assertEqual(self.st.data["upgrade"]["state"], "idle")
        self.assertIn("estimate", run(self.sh, f"cluster image update -version {self.V} -estimate-only true"))
        self.assertIn("not in the package repository", run(self.sh, "cluster image update -version 1.2.3"))
        out = run(self.sh, f"cluster image update -version {self.V}", answers=["y"])
        self.assertIn("실제 소프트웨어 설치/재부팅 없음", out)
        self.assertIn("(MOCK)", run(self.sh, "cluster image show"))
        self.assertIn("(MOCK)", run(self.sh, "version"))
        self.assertIn("already complete", run(self.sh, f"cluster image update -version {self.V}", answers=["y"]))

    def test_post_failure_detected_and_guide_is_text_only(self):
        faults.inject(self.st, "upgrade-post-failure")
        labs.prepare_upgrade_ready(self.st)
        run(self.sh, f"cluster image validate -version {self.V}",
            "sim change approve -ticket C2 -reason r -compat-checked true")
        run(self.sh, f"cluster image update -version {self.V}", answers=["y"])
        out = run(self.sh, "sim upgrade verify")
        self.assertIn("FAIL", out)
        self.assertIn("rollback-guide", out)
        before = json.dumps(self.st.data["upgrade"], sort_keys=True)
        guide = run(self.sh, "sim upgrade rollback-guide")
        self.assertIn("에스컬레이션", guide)
        self.assertIn("수행하지 않음", guide)
        self.assertEqual(before, json.dumps(self.st.data["upgrade"], sort_keys=True))     # 가이드는 상태를 바꾸지 않음
        self.assertIn("no (mock) update", run(make_shell_with(self), "sim upgrade verify"))


def make_shell_with(case):
    sh = make_shell()
    case.addCleanup(sh._tmp.cleanup)
    return sh


class LicenseAsupBackupTest(unittest.TestCase):
    def setUp(self):
        self.sh = make_shell()
        self.addCleanup(self.sh._tmp.cleanup)
        self.st = self.sh.state

    def test_license_show_and_dummy_only(self):
        self.assertIn("SnapMirror", run(self.sh, "system license show"))
        self.assertIn("더미", run(self.sh, "system license show"))
        out = run(self.sh, "system license add -license-code ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        self.assertIn("NEVER enter real license keys", out)
        self.assertNotIn("ABCDEFGHIJKLMNOPQRSTUVWXYZ", out)
        faults.inject(self.st, "license-expired")
        self.assertIn("expired", run(self.sh, "system license show-status"))
        run(self.sh, "system license add -license-code DUMMY-SnapMirror-0001")
        self.assertNotIn("expired", run(self.sh, "system license show-status"))
        self.assertIn("sim.license.added", run(self.sh, "event log show -event *license*"))

    def test_license_code_is_redacted_everywhere(self):
        self.assertEqual(redact("system license add -license-code ABCD1234"), "system license add -license-code ***REDACTED***")
        self.assertEqual(redact("system license add -license-code DUMMY-X-0001"), "system license add -license-code DUMMY-X-0001")
        run(self.sh, "system license add -license-code SECRETKEY999")
        self.assertNotIn("SECRETKEY999", json.dumps(self.st.data))
        self.assertNotIn("SECRETKEY999", " ".join(self.sh.history))

    def test_asup_failure_analysis_and_recovery(self):
        faults.inject(self.st, "asup-transport-fail")
        self.assertIn("FAILING", run(self.sh, "system node autosupport show"))
        self.assertIn("transmission-failed", run(self.sh, "system node autosupport history show"))
        self.assertIn("실패", run(self.sh, "system node autosupport invoke -node * -type test"))
        self.assertIn("sim.asup.send.failed", run(self.sh, "event log show -event *asup*"))
        run(self.sh, "system node autosupport modify -node * -mail-hosts mail.example.local")
        out = run(self.sh, "system node autosupport invoke -node * -type test")
        self.assertIn("모의 전송 성공", out)
        self.assertIn("아무 곳에도 전송되지 않았습니다", out)
        self.assertIn("OK", run(self.sh, "system node autosupport show"))
        self.assertIn("missing parameter", run(self.sh, "system node autosupport modify -node *"))

    def test_asup_disabled_fails(self):
        run(self.sh, "system node autosupport modify -node * -state disable")
        self.assertIn("실패", run(self.sh, "system node autosupport invoke -node * -type test"))

    def test_backup_listing_audit_verify_and_mock_create(self):
        self.assertIn("더미 메타데이터", run(self.sh, "system configuration backup show"))
        self.assertNotIn("FAIL", run(self.sh, "sim backup audit"))
        faults.inject(self.st, "backup-stale")
        self.assertIn("FAIL", run(self.sh, "sim backup audit"))
        faults.inject(self.st, "backup-corrupt")
        name = [b["name"] for b in self.st.data["backups"] if b["integrity"] != "ok"][0]
        self.assertIn("FAIL", run(self.sh, f"sim backup verify {name}"))
        self.assertIn("not found", run(self.sh, "sim backup verify nope.7z"))
        out = run(self.sh, "system configuration backup create -node FAS8300-01 -backup-name x.manual.7z -backup-type cluster")
        self.assertIn("실제 구성 백업 파일은 생성되지 않았습니다", out)
        self.assertNotIn("생성되었습니다", out)
        self.assertTrue([b for b in self.st.data["backups"] if b["name"] == "x.manual.7z"][0]["sim"])
        self.assertIn("already exists", run(self.sh, "system configuration backup create -node FAS8300-01 -backup-name x.manual.7z -backup-type cluster"))
        self.assertIn("invalid value", run(self.sh, "system configuration backup create -node FAS8300-01 -backup-name bad -backup-type cluster"))

    def test_restore_checklist_never_restores_and_flags_manual(self):
        faults.inject(self.st, "backup-corrupt")
        name = [b["name"] for b in self.st.data["backups"] if b["integrity"] != "ok"][0]
        before = json.dumps(self.st.data["disks"], sort_keys=True)
        out = run(self.sh, f"sim backup restore-checklist {name}")
        self.assertIn("FAIL", out)
        self.assertIn("MANUAL", out)
        self.assertIn("수행하지 않습니다", out)
        self.assertEqual(before, json.dumps(self.st.data["disks"], sort_keys=True))
        run(self.sh, "set -confirmations off", f"system configuration backup delete -node FAS8300-01 -backup {name}")
        self.assertNotIn(name, json.dumps(self.st.data["backups"]))


class CommonBehaviourTest(unittest.TestCase):
    def setUp(self):
        self.sh = make_shell()
        self.addCleanup(self.sh._tmp.cleanup)

    def test_help_marks_kinds(self):
        self.assertIn("[SIM-ONLY]", run(self.sh, "lab ?"))
        self.assertIn("[approx]", run(self.sh, "vserver cifs ?"))
        self.assertNotIn("[SIM-ONLY]", run(self.sh, "snapmirror ?"))
        self.assertIn("simulator-only", run(self.sh, "lab start ?"))
        self.assertIn("approximated", run(self.sh, "vserver cifs show ?"))

    def test_unknown_options_and_commands_error(self):
        for cmd in ("snapmirror bogus", "security login show -zzz 1", "qos policy-group show -vs", "lab bogus", "sim nas bogus"):
            self.assertIn("Error:", run(self.sh, cmd), cmd)

    def test_abbreviations_work_for_new_commands(self):
        self.assertEqual(run(self.sh, "snapmirror show"), run(self.sh, "snapm sh"))
        self.assertIn("1 entry", run(self.sh, "sec cert sh -serial 5A1B2C3D"))

    def test_mutating_commands_persist_and_log_events(self):
        run(self.sh, "qos policy-group modify -policy-group pg_cloud -max-throughput 7000iops")
        st2 = State(self.sh.state.path)
        st2.load()
        self.assertEqual([p for p in st2.data["perf"]["qos_policies"] if p["name"] == "pg_cloud"][0]["max_iops"], 7000)
        self.assertTrue([e for e in st2.data["events"] if e["name"] == "sim.qos.policy.modified"])

    def test_dangerous_commands_ask_for_confirmation(self):
        run(self.sh, "storage failover takeover -ofnode FAS8300-02", answers=["n"])
        self.assertEqual(self.sh.state.data["failover"]["FAS8300-01"]["state"], "Connected to FAS8300-02")
        run(self.sh, "system configuration backup delete -node FAS8300-01 -backup " + self.sh.state.data["backups"][-1]["name"], answers=["n"])
        self.assertEqual(len(self.sh.state.data["backups"]), 7)
        run(self.sh, "network interface modify -vserver Cluster -lif * -status-admin down", answers=["n"])
        self.assertTrue(all(l["admin"] == "up" for l in self.sh.state.data["lifs"]))

    def test_old_state_file_migrates_to_new_data(self):
        path = self.sh.state.path
        data = json.loads(path.read_text(encoding="utf-8"))
        for k in ("snapmirror", "nas", "perf", "security", "hw", "upgrade", "licenses", "autosupport", "backups", "audit", "change", "lab", "snap_policies"):
            data.pop(k)
        data["volumes"] = [v for v in data["volumes"] if v["vserver"] != "NAS_DR"]
        data["vservers"] = [v for v in data["vservers"] if v["name"] != "NAS_DR"]
        data["snapshots"] = [s for s in data["snapshots"] if not s.get("ext")]
        path.write_text(json.dumps(data), encoding="utf-8")
        st2 = State(path)
        st2.load()
        self.assertEqual(len(st2.data["snapmirror"]["relationships"]), 3)
        self.assertTrue(any(v["name"] == "ADMINNAS_dst" for v in st2.data["volumes"]))
        self.assertEqual(check_invariants(st2), [])


if __name__ == "__main__":
    unittest.main()
