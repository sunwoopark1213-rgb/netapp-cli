# 명령 지도: 실제 ONTAP 명령 vs 시뮬레이터 전용 명령

> 이 파일은 `python -m ontap_sim.gen_docs` 로 자동 생성됩니다 (직접 수정하지 마세요).

## 분류 기준

| 종류 | 의미 | 운영 장비에 적용 시 |
|---|---|---|
| **ontap** | 이름과 주요 옵션을 업로드한 로그 또는 NetApp 공식 CLI 문서에서 확인한 **실제 명령** | 출력 형식/오류 문구는 시뮬레이터 근사입니다. 해당 ONTAP 버전 문서로 옵션 확인 |
| **approx** | 실제 ONTAP 에 있는 명령으로 알려져 있으나 **이번 조사에서 개별 확인하지 못했거나**, 옵션/동작을 학습용으로 단순화한 명령 | 이름·옵션·출력이 다를 수 있음. 반드시 버전별 문서(`man`, docs.netapp.com) 확인 |
| **sim** | **시뮬레이터 전용**. 실제 ONTAP 에 존재하지 않음 | 운영 장비에서 사용할 수 없음 |

도움말(`?`)에서는 approx 는 `[approx]`, sim 은 `[SIM-ONLY]` 로 표시됩니다.

## 조사로 확인한 근거

- 확인한 공식 문서: NetApp ONTAP CLI reference (`https://docs.netapp.com/us-en/ontap-cli-<버전>/<명령을 - 로 이은 이름>.html`)
  - `snapmirror show`, `snapmirror resync`, `vserver export-policy check-access`, `security login show`,
    `security certificate show`, `storage shelf show`, `system node environment sensors show`, `cluster image validate`
  - QoS: `qos policy-group create/modify/show`, `qos statistics volume performance/latency show`, `volume modify -qos-policy-group`
  - 업그레이드: `cluster image validate/update/show/show-update-progress` (공식 문서는 자동 검증 이후 **수동 검증이 별도로 필요**하다고 안내)
- 조사 중 정정된 사항: AutoSupport 명령은 `system autosupport ...` 가 아니라 **`system node autosupport ...`** 입니다.
- **확인하지 못한 항목 (approx 로 표시)**: 관리 감사 로그 조회 명령(`security audit` 계열의 조회 방식), DIMM/ECC 조회 명령,
  `system chassis/controller fru` 계열, `statistics` 명령군, `vserver cifs ...` / `vserver export-policy rule ...` 세부 옵션,
  `security login role/modify/unlock`, `system license show-status`, `system node autosupport show/modify`, `system configuration backup show/delete`.
  이 항목들은 시뮬레이터 전용(sim)이거나 approx 로만 제공하며, 실제 장비에서는 해당 버전 문서로 확인하세요.
- 이벤트 이름: `sim.` 으로 시작하는 이벤트는 **학습용 이름**입니다 (실제 EMS 이벤트 카탈로그와 무관). `netif.linkDown`, `sp.dhcp.failure`,
  `hm.alert.raised`, `security.invalid.login`, `diskown.*`, `raid.*` 등 기존 이벤트 이름은 업로드 로그 기준입니다.


## ontap: 실제 ONTAP 명령 (확인됨)  (32개)

| 명령 | 권한 | 옵션 (*=필수) | 상태 변경 | 확인 근거 |
| --- | --- | --- | --- | --- |
| `cluster ha show` | admin | - |  | uploaded log |
| `cluster image update` | admin | -version*, -estimate-only | yes | ONTAP upgrade docs (automated upgrade task) |
| `cluster image validate` | admin | -version*, -show-validation-details | yes | ONTAP CLI ref (cluster-image-validate) |
| `df` | admin | -k, -m, -g, -h |  | uploaded log |
| `event log show` | admin | -node, -severity, -event |  | uploaded log |
| `exit` | admin | - |  | 기본 셸 명령 |
| `help` | admin | - |  | 기본 셸 명령 |
| `history` | admin | - |  | 기본 셸 명령 |
| `logout` | admin | - |  | 기본 셸 명령 |
| `network interface show` | admin | -vserver, -lif |  | uploaded log |
| `qos policy-group create` | admin | -policy-group*, -vserver*, -max-throughput, -is-shared | yes | ONTAP CLI ref (qos commands) |
| `qos policy-group modify` | admin | -policy-group*, -max-throughput* | yes | ONTAP CLI ref (qos commands) |
| `qos policy-group show` | admin | -policy-group, -vserver |  | ONTAP CLI ref (qos commands) |
| `qos statistics volume latency show` | admin | -volume |  | ONTAP CLI ref (qos statistics commands) |
| `qos statistics volume performance show` | admin | -vserver, -volume |  | ONTAP CLI ref (qos statistics commands) |
| `rows` | admin | -rows |  | 기본 셸 명령 |
| `security certificate show` | admin | -vserver, -common-name, -serial, -type, -ca |  | ONTAP CLI ref (security-certificate-show) |
| `security login show` | admin | -user-or-group-name, -application, -authentication-method, -role, -locked |  | ONTAP CLI ref (security-login-show) |
| `set` | admin | -privilege, -confirmations |  | uploaded log |
| `snapmirror resync` | admin | -destination-path* | yes | ONTAP CLI ref (snapmirror-resync) |
| `snapmirror show` | admin | -destination-path, -source-path, -policy, -healthy, -instance |  | ONTAP CLI ref (snapmirror-show) |
| `storage aggregate show` | admin | -aggregate, -node |  | uploaded log |
| `storage disk assign` | admin | -disk*, -owner*, -force | yes | uploaded log |
| `storage disk show` | admin | -disk, -container-type, -container-name, -owner, -broken |  | uploaded log |
| `storage failover show` | admin | - |  | uploaded log |
| `storage shelf show` | admin | -shelf, -node |  | ONTAP CLI ref (storage-shelf-show) |
| `system health alert show` | admin | - |  | uploaded log |
| `system health subsystem show` | admin | - |  | uploaded log |
| `system node environment sensors show` | admin | -node, -type, -name |  | ONTAP CLI ref (system-node-environment-sensors-show) |
| `top` | admin | - |  | 기본 셸 명령 |
| `up` | admin | - |  | 기본 셸 명령 |
| `vserver export-policy check-access` | admin | -vserver*, -client-ip*, -volume*, -authentication-method, -protocol, -access-type |  | ONTAP CLI ref (vserver-export-policy-check-access) |

## approx: 실제 명령이나 근사/미확인  (54개)

| 명령 | 권한 | 옵션 (*=필수) | 상태 변경 | 확인 근거 |
| --- | --- | --- | --- | --- |
| `cluster ha modify` | admin | -configured* | yes |  |
| `cluster image package show-repository` | admin | - |  |  |
| `cluster image show` | admin | - |  |  |
| `cluster image show-update-progress` | admin | - |  |  |
| `cluster show` | admin | - |  |  |
| `network interface modify` | admin | -vserver*, -lif*, -status-admin* | yes |  |
| `network interface revert` | admin | -vserver*, -lif* | yes |  |
| `network port show` | admin | -node, -port |  |  |
| `security certificate create` | admin | -vserver*, -common-name*, -type, -expire-days | yes |  |
| `security certificate delete` | admin | -vserver*, -common-name*, -serial* | yes |  |
| `security login modify` | admin | -user-or-group-name*, -application, -authentication-method, -role* | yes |  |
| `security login role show` | admin | -role |  |  |
| `security login unlock` | admin | -username* | yes |  |
| `security ssl modify` | admin | -vserver*, -common-name*, -serial* | yes |  |
| `snapmirror policy show` | admin | -policy |  |  |
| `snapmirror update` | admin | -destination-path* | yes |  |
| `storage aggregate add-disks` | admin | -aggregate*, -diskcount* | yes |  |
| `storage disk fail` | admin | -disk*, -immediate | yes |  |
| `storage disk removeowner` | admin | -disk*, -force | yes |  |
| `storage failover giveback` | admin | -ofnode* | yes |  |
| `storage failover takeover` | admin | -ofnode* | yes |  |
| `system configuration backup create` | admin | -node*, -backup-name*, -backup-type* | yes |  |
| `system configuration backup delete` | admin | -node*, -backup* | yes |  |
| `system configuration backup show` | admin | -node, -backup-type |  |  |
| `system license add` | admin | -license-code* | yes |  |
| `system license show` | admin | -package, -type |  |  |
| `system license show-status` | admin | - |  |  |
| `system node autosupport history show` | admin | -node, -last |  |  |
| `system node autosupport invoke` | admin | -node*, -type, -message | yes |  |
| `system node autosupport modify` | admin | -node, -state, -mail-hosts, -transport | yes |  |
| `system node autosupport show` | admin | - |  |  |
| `system node show` | admin | - |  |  |
| `system service-processor network modify` | admin | -node*, -address-family, -enable, -dhcp, -ip-address, -netmask, -gateway | yes |  |
| `system service-processor network show` | admin | - |  |  |
| `version` | admin | - |  |  |
| `volume modify` | admin | -vserver*, -volume*, -snapshot-policy, -policy, -qos-policy-group | yes |  |
| `volume show` | admin | -vserver, -volume, -aggregate |  |  |
| `volume size` | admin | -vserver*, -volume*, -new-size | yes |  |
| `volume snapshot delete` | admin | -vserver*, -volume*, -snapshot* | yes |  |
| `volume snapshot policy show` | admin | -policy |  |  |
| `volume snapshot show` | admin | -vserver, -volume |  |  |
| `vserver cifs domain discovered-servers show` | admin | -vserver |  |  |
| `vserver cifs share access-control create` | admin | -vserver*, -share*, -user-or-group*, -permission* | yes |  |
| `vserver cifs share access-control delete` | admin | -vserver*, -share*, -user-or-group* | yes |  |
| `vserver cifs share access-control show` | admin | -vserver, -share |  |  |
| `vserver cifs share show` | admin | -vserver, -share-name |  |  |
| `vserver cifs show` | admin | -vserver |  |  |
| `vserver export-policy rule modify` | admin | -vserver*, -policyname*, -ruleindex*, -clientmatch, -rorule, -rwrule, -superuser | yes |  |
| `vserver export-policy rule show` | admin | -vserver, -policyname |  |  |
| `vserver export-policy show` | admin | -vserver |  |  |
| `vserver nfs show` | admin | -vserver |  |  |
| `vserver services name-service dns modify` | admin | -vserver*, -domains, -name-servers | yes |  |
| `vserver services name-service dns show` | admin | -vserver |  |  |
| `vserver show` | admin | -vserver |  |  |

## sim: 시뮬레이터 전용  (37개)

| 명령 | 권한 | 옵션 (*=필수) | 상태 변경 | 확인 근거 |
| --- | --- | --- | --- | --- |
| `debug sim faults` | diagnostic | - |  |  |
| `debug sim fill-volume` | diagnostic | -volume*, -percent* | yes |  |
| `debug sim inject` | diagnostic | -fault* | yes |  |
| `debug sim port-down` | diagnostic | -node*, -port* | yes |  |
| `debug sim port-up` | diagnostic | -node*, -port* | yes |  |
| `debug sim reset` | diagnostic | - | yes |  |
| `lab check` | admin | - | yes |  |
| `lab hint` | admin | - | yes |  |
| `lab info` | admin | - |  |  |
| `lab list` | admin | - |  |  |
| `lab start` | admin | -number* | yes |  |
| `lab status` | admin | - |  |  |
| `lab steps` | admin | - |  |  |
| `sim backup audit` | admin | - |  |  |
| `sim backup restore-checklist` | admin | -name* |  |  |
| `sim backup verify` | admin | -name* |  |  |
| `sim change approve` | admin | -ticket*, -reason*, -compat-checked | yes |  |
| `sim change revoke` | admin | - | yes |  |
| `sim change show` | admin | - |  |  |
| `sim hw dimm` | admin | -node |  |  |
| `sim hw field-action` | admin | -node*, -component*, -action*, -shelf, -port | yes |  |
| `sim hw sfp` | admin | -node |  |  |
| `sim nas test-access` | admin | -protocol*, -client-ip*, -user, -share, -volume, -server-ip, -write |  |  |
| `sim nas users` | admin | - |  |  |
| `sim perf analyze` | admin | -volume* |  |  |
| `sim perf history` | admin | -volume*, -last |  |  |
| `sim perf summary` | admin | - |  |  |
| `sim security audit show` | admin | -user, -result, -command, -last |  |  |
| `sim security ext-auth show` | admin | - |  |  |
| `sim security failed-logins` | admin | - |  |  |
| `sim security run-as` | admin | -user* |  |  |
| `sim snapshot retention` | admin | -vserver, -volume* |  |  |
| `sim sp events` | admin | -node* |  |  |
| `sim sp sensors` | admin | -node* |  |  |
| `sim upgrade compat` | admin | - |  |  |
| `sim upgrade rollback-guide` | admin | - |  |  |
| `sim upgrade verify` | admin | - |  |  |
