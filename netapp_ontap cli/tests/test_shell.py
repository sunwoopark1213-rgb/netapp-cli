"""실행:  python -m unittest -v        (VS Code 테스트 탐색기에서도 실행 가능)"""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ontap_sim import auth
from ontap_sim.shell import Shell
from ontap_sim.state import State


def make_shell():
    tmp = tempfile.TemporaryDirectory()
    st = State(Path(tmp.name) / "state.json")
    st.load(reset=True)
    sh = Shell(st, rows=0)
    sh._tmp = tmp           # 임시 폴더가 지워지지 않게 붙들어 둠
    return sh


def run(sh, *lines, answers=()):
    """명령 여러 줄을 실행하고 출력 문자열을 돌려줌. answers 는 y/n 프롬프트 응답."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), mock.patch("builtins.input", side_effect=list(answers)):
        for line in lines:
            sh.execute(line)
    return buf.getvalue()


class LoginTest(unittest.TestCase):
    def test_credentials(self):
        self.assertTrue(auth.verify("admin", "qwer1234"))
        self.assertFalse(auth.verify("admin", "Root123!!"))
        self.assertFalse(auth.verify("root", "qwer1234"))

    def test_failed_login_logs_event(self):
        sh = make_shell()
        self.addCleanup(sh._tmp.cleanup)
        answers = iter(["admin", "admin"])
        pws = iter(["bad", "qwer1234"])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            user = auth.login(sh.state, sh.logger, input_fn=lambda _: next(answers),
                              getpass_fn=lambda _: next(pws))
        self.assertEqual(user, "admin")
        self.assertIn("Login incorrect", out.getvalue())
        self.assertTrue(any(e["name"] == "security.invalid.login" for e in sh.state.data["events"]))


class ParsingTest(unittest.TestCase):
    def setUp(self):
        self.sh = make_shell()
        self.addCleanup(self.sh._tmp.cleanup)

    def test_abbreviation(self):
        full = run(self.sh, "storage disk show -container-type spare")
        short = run(self.sh, "st d s -container-t spare")
        self.assertEqual(full, short)
        self.assertIn("7 entries were displayed.", full)

    def test_errors_match_log(self):
        out = run(self.sh, "storage disk show -container-type brt", "event log show -en x",
                  "foo")
        self.assertIn('Error: the value "brt" is invalid for type <aggregate | broken', out)
        self.assertIn('Error: invalid argument "-en"', out)
        self.assertIn('Error: "foo" is not a recognized command', out)

    def test_ambiguous_option(self):
        self.assertIn("ambiguous argument", run(self.sh, "storage disk show -container-"))

    def test_directory_mode(self):
        run(self.sh, "storage disk")
        self.assertEqual(self.sh.prompt(), "FAS8300::storage disk> ")
        self.assertIn("1 entry was displayed.", run(self.sh, "show -disk 1.2.1"))
        run(self.sh, "top")
        self.assertEqual(self.sh.prompt(), "FAS8300::> ")

    def test_question_mark(self):
        out = run(self.sh, "storage disk ?")
        self.assertIn("assign", out)
        self.assertIn("removeowner", out)

    def test_privilege(self):
        self.assertIn("not a recognized command", run(self.sh, "debug sim reset"))
        out = run(self.sh, "set diag", answers=["y"])
        self.assertIn("diagnostic commands are for use by NetApp personnel only", out)
        self.assertEqual(self.sh.prompt(), "FAS8300::*> ")
        run(self.sh, "set admin")
        self.assertEqual(self.sh.prompt(), "FAS8300::> ")


class ScenarioTest(unittest.TestCase):
    def setUp(self):
        self.sh = make_shell()
        self.addCleanup(self.sh._tmp.cleanup)

    def test_assign_unassigned_disk(self):        # 로그에 나온 작업
        self.assertIn("unassigned", run(self.sh, "storage disk show -container-type unassigned"))
        run(self.sh, "storage disk assign -disk 1.2.1 -owner FAS8300-02")
        out = run(self.sh, "storage disk show -disk 1.2.1")
        self.assertIn("spare", out)
        self.assertIn("FAS8300-02", out)
        self.assertIn("There are no entries", run(self.sh, "storage disk show -container-type unassigned"))
        self.assertIn("diskown.changingOwner",
                      run(self.sh, "event log show -event *diskown.changingOwner*"))

    def test_assign_guards(self):
        out = run(self.sh, "storage disk assign -disk 1.0.2 -owner FAS8300-02",
                  "storage disk assign -disk 1.0.1 -owner FAS8300-02",
                  "storage disk assign -disk 9.9.9 -owner FAS8300-02",
                  "storage disk assign -disk 1.2.1 -owner nope")
        self.assertIn("already owned by FAS8300-01", out)
        self.assertIn("is in use by aggregate aggr1", out)
        self.assertIn('Disk "9.9.9" not found', out)
        self.assertIn("not a valid node name", out)

    def test_disk_failure_uses_spare(self):
        out = run(self.sh, "storage disk fail -disk 1.0.5", answers=["y"])
        self.assertIn("reconstructing", out)
        self.assertIn("1.0.5", run(self.sh, "storage disk show -container-type broken"))
        self.assertIn("raid_dp, normal", run(self.sh, "storage aggregate show aggr1"))

    def test_degraded_until_replacement_assigned(self):
        # node02 의 spare 를 모두 소진시킨 상태를 만든다
        for d in self.sh.state.data["disks"]:
            if d["container_type"] == "spare" and d["owner"] == "FAS8300-02":
                d["container_type"] = "broken"
        out = run(self.sh, "storage disk fail -disk 1.1.15", answers=["y"])
        self.assertIn("DEGRADED", out)
        self.assertIn("degraded", run(self.sh, "storage aggregate show aggr2"))
        # 교체 디스크가 들어왔다고 가정 -> removeowner -> assign -> 자동 재구성
        run(self.sh, "storage disk removeowner -disk 1.1.15")
        out = run(self.sh, "storage disk assign -disk 1.1.15 -owner FAS8300-02")
        self.assertIn("reconstructing", out)
        self.assertIn("raid_dp, normal", run(self.sh, "storage aggregate show aggr2"))

    def test_add_disks(self):
        before = self.sh.state.aggr("aggr1")["size_gb"]
        out = run(self.sh, "storage aggregate add-disks -aggregate aggr1 -diskcount 2", answers=["y"])
        self.assertGreater(self.sh.state.aggr("aggr1")["size_gb"], before)
        run(self.sh, "storage aggregate add-disks -aggregate aggr1 -diskcount 9", answers=["y"])
        self.assertIn("Only 2 spare", run(self.sh, "storage aggregate add-disks -aggregate aggr1 -diskcount 9"))

    def test_sp_alert_resolves(self):
        self.assertIn("SPLinkDownAlert", run(self.sh, "system health alert show"))
        self.assertIn("degraded", run(self.sh, "system health subsystem show"))
        run(self.sh, "system service-processor network modify -node FAS8300-01 "
                     "-address-family IPv4 -enable true -ip-address 1.1.1.20 "
                     "-netmask 255.255.255.0 -gateway 1.1.1.1")
        self.assertIn("There are no entries", run(self.sh, "system health alert show"))
        self.assertNotIn("degraded", run(self.sh, "system health subsystem show"))

    def test_failover_and_lif_revert(self):
        out = run(self.sh, "storage failover takeover -ofnode FAS8300-02", answers=["y"])
        self.assertIn("In takeover", run(self.sh, "storage failover show"))
        self.assertIn("false", run(self.sh, "network interface show -lif NAS02"))   # 파트너로 이동
        run(self.sh, "storage failover giveback -ofnode FAS8300-02")
        self.assertIn("Connected to FAS8300-01", run(self.sh, "storage failover show"))
        self.assertIn("false", run(self.sh, "network interface show -lif N2_cloud"))
        run(self.sh, "network interface revert -vserver NAS -lif N2_cloud")
        self.assertNotIn("false", run(self.sh, "network interface show -lif N2_cloud"))
        self.assertNotIn("false", run(self.sh, "network interface show -lif NAS02"))

    def test_volume_resize(self):
        self.assertIn("96%", run(self.sh, "volume show -volume CATANAS"))
        out = run(self.sh, "volume size -vserver NAS -volume CATANAS -new-size +500g")
        self.assertIn("size set to 6400g", out)
        self.assertIn("89%", run(self.sh, "volume show -volume CATANAS"))
        self.assertIn("smaller than used", run(self.sh, "volume size -vserver NAS -volume CATANAS -new-size 100g"))
        self.assertIn("Not enough free space",
                      run(self.sh, "volume size -vserver NAS -volume CALLWAS -new-size +60t"))

    def test_event_debug_hidden_until_diag(self):
        admin = run(self.sh, "event log show")
        self.assertNotIn("DEBUG", admin)
        run(self.sh, "set diag", answers=["y"])
        self.assertIn("DEBUG", run(self.sh, "event log show"))

    def test_state_persists_and_resets(self):
        run(self.sh, "storage disk assign -disk 1.2.1 -owner FAS8300-02")
        st2 = State(self.sh.state.path)
        st2.load()
        self.assertEqual(st2.disk("1.2.1")["container_type"], "spare")
        run(self.sh, "set diag", "debug sim reset", answers=["y", "y"])
        self.assertEqual(self.sh.state.disk("1.2.1")["container_type"], "unassigned")


class TroubleshootingTest(unittest.TestCase):
    def setUp(self):
        self.sh = make_shell()
        self.addCleanup(self.sh._tmp.cleanup)
        run(self.sh, "set diag", answers=["y"])

    def test_port_down_migrates_lif_and_alerts(self):
        out = run(self.sh, "debug sim port-down -node FAS8300-01 -port a0a")
        self.assertIn("DOWN", out)
        self.assertIn("down", run(self.sh, "network port show -node FAS8300-01 -port a0a"))
        lif = run(self.sh, "network interface show -lif NAS01")
        self.assertIn("FAS8300-02", lif)              # 파트너로 이동
        self.assertIn("false", lif)                   # Is Home = false
        self.assertIn("PortLinkDownAlert", run(self.sh, "system health alert show"))
        self.assertIn("netif.linkDown", run(self.sh, "event log show -event *linkDown*"))

    def test_cluster_port_down_and_recovery(self):
        run(self.sh, "debug sim port-down -node FAS8300-02 -port e0c")
        self.assertIn("up/down", run(self.sh, "network interface show -lif FAS8300-02_clus1"))
        self.assertIn("degraded", run(self.sh, "system health subsystem show"))
        # 링크가 죽어 있는 동안에는 revert 불가
        run(self.sh, "debug sim port-down -node FAS8300-01 -port a0b")
        self.assertIn("is down", run(self.sh, "network interface revert -vserver NAS -lif N1_cloud"))
        run(self.sh, "debug sim port-up -node FAS8300-01 -port a0b")
        run(self.sh, "network interface revert -vserver NAS -lif N1_cloud")
        self.assertNotIn("Resource: a0b", run(self.sh, "system health alert show"))
        self.assertIn("Resource: e0c", run(self.sh, "system health alert show"))
        run(self.sh, "debug sim port-up -node FAS8300-02 -port e0c")
        self.assertIn("up/up", run(self.sh, "network interface show -lif FAS8300-02_clus1"))
        self.assertNotIn("PortLinkDownAlert", run(self.sh, "system health alert show"))

    def test_snapshot_cleanup(self):
        out = run(self.sh, "volume snapshot show -volume DANAS")
        self.assertIn("daily.", out)
        run(self.sh, "volume snapshot delete -vserver NAS -volume DANAS -snapshot daily.*", answers=["y"])
        self.assertIn("There are no entries", run(self.sh, "volume snapshot show -volume DANAS"))
        vol = [v for v in self.sh.state.data["volumes"] if v["name"] == "DANAS"][0]
        self.assertEqual(vol["snap_used_gb"], 0)
        self.assertIn("not found", run(self.sh, "volume snapshot delete -vserver NAS -volume DANAS -snapshot x"))

    def test_ha_modify_roundtrip(self):
        run(self.sh, "cluster ha modify -configured false", answers=["y"])
        self.assertIn("false", run(self.sh, "cluster ha show"))
        self.assertIn("HA not configured", run(self.sh, "storage failover show"))
        run(self.sh, "cluster ha modify -configured true")
        self.assertIn("true", run(self.sh, "cluster ha show"))
        self.assertIn("Connected to FAS8300-02", run(self.sh, "storage failover show"))
        self.assertIn("already", run(self.sh, "cluster ha modify -configured true"))

    def test_node_vserver_and_broken_flag(self):
        self.assertIn("721812000101", run(self.sh, "system node show"))
        self.assertIn("NAS_root", run(self.sh, "vserver show"))
        run(self.sh, "storage disk fail -disk 1.0.5", answers=["y"])
        out = run(self.sh, "storage disk show -broken")
        self.assertIn("1.0.5", out)
        self.assertIn("1 entry was displayed.", out)

    def test_old_state_file_gets_new_keys(self):
        import json
        path = self.sh.state.path
        data = json.loads(path.read_text(encoding="utf-8"))
        for k in ("ports", "snapshots", "node_info", "vservers"):
            data.pop(k)
        path.write_text(json.dumps(data), encoding="utf-8")
        st2 = State(path)
        st2.load()
        self.assertEqual(len(st2.data["ports"]), 8)


if __name__ == "__main__":
    unittest.main()
