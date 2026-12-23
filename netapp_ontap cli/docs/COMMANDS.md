# 명령어 정리

✅ = 업로드한 MobaXterm 로그에서 실제로 사용된 명령어 / 🧪 = 실습을 위해 추가한 명령어

## 1. 점검 (읽기 전용, 안전)

| 명령어 | 용도 | 자주 쓰는 옵션 |
|---|---|---|
| ✅ `storage disk show` | 디스크 목록 / 소유자 / 컨테이너 타입 | `-container-type spare\|unassigned\|broken` , `-disk 1.2.*` , `-owner FAS8300-02` |
| ✅ `storage aggregate show` | 어그리게이트 용량(Used%), 상태, RAID 상태 | `-aggregate aggr2` , `-node FAS8300-01` |
| ✅ `df -g` | 볼륨/스냅샷 사용량 (`-h` `-m` `-k` 단위 변경) | |
| 🧪 `volume show` | 볼륨 크기 / 여유 / Used% | `-volume CATANAS` , `-aggregate aggr1` |
| ✅ `network interface show` | LIF 상태, 현재 노드, **Is Home** (false 면 홈 이탈) | `-vserver NAS` , `-lif N2_cloud` |
| ✅ `storage failover show` | HA 테이크오버 가능 여부 | |
| ✅ `cluster ha show` | HA 구성 여부 | |
| 🧪 `cluster show` | 노드 Health / Eligibility | |
| ✅ `system health alert show` | 헬스 모니터 알림 (원인 / 조치 방법 포함) | |
| ✅ `system health subsystem show` | 서브시스템별 ok / degraded | |
| 🧪 `system service-processor network show` | SP(원격관리) 네트워크 설정 | |
| ✅ `event log show` | 이벤트 로그 (최신순) | `-severity alert\|error` , `-node` , `-event *disk*` |
| 🧪 `version` | 버전 | |
| 🧪 `system node show` | 노드 Health / 업타임 / 모델 / 시리얼 (지원센터 문의 시 필요) | |
| 🧪 `network port show` | 포트 링크 상태 (up/down), MTU | `-node` , `-port a0a` |
| 🧪 `vserver show` | Vserver 목록 (admin / node / data) | |
| 🧪 `volume snapshot show` | 스냅샷 목록과 크기 | `-volume DANAS` |
| 🧪 `storage disk show -broken` | 고장 디스크만 보기 (`-container-type broken` 과 동일) | |

## 2. 변경 (영향 있음 — 확인 후 실행)

| 명령어 | 용도 | 비고 |
|---|---|---|
| ✅ `storage disk assign -disk 1.2.1 -owner FAS8300-02` | 미할당 디스크를 노드에 할당 → spare | 이미 소유자 있으면 `-force`, aggr 소속이면 불가 |
| 🧪 `storage disk removeowner -disk 1.1.15` | 소유권 제거 → unassigned | 교체한 새 디스크가 인식된 상황을 연습할 때 |
| 🧪 `storage disk fail -disk 1.0.5` | 디스크 장애 처리 | spare 가 있으면 자동 재구성, 없으면 `degraded` |
| 🧪 `storage aggregate add-disks -aggregate aggr1 -diskcount 2` | spare 로 어그리게이트 확장 | 같은 노드 spare 만 사용 |
| 🧪 `volume size -vserver NAS -volume CATANAS -new-size +500g` | 볼륨 확장/축소 | 사용량보다 작게는 불가, aggr 여유 필요 |
| 🧪 `network interface revert -vserver NAS -lif N2_cloud` | LIF 를 홈 노드/포트로 복귀 | `-lif *` 가능. 홈 포트가 down 이면 거부 |
| 🧪 `volume snapshot delete -vserver NAS -volume DANAS -snapshot daily.*` | 스냅샷 삭제 (용량 확보) | **되돌릴 수 없음**, 삭제 전 `show` 로 대상 확인 |
| 🧪 `cluster ha modify -configured true` | HA 설정 복구 (`false` 는 HA 해제, 지원센터 지시 시에만) | |
| 🧪 `storage failover takeover -ofnode FAS8300-02` | 파트너가 노드를 인수 | LIF 가 파트너로 이동. **운영에서는 점검 시에만** |
| 🧪 `storage failover giveback -ofnode FAS8300-02` | 인수한 스토리지 반환 | |
| 🧪 `system service-processor network modify -node FAS8300-01 -address-family IPv4 -enable true -ip-address 1.1.1.20 -netmask 255.255.255.0 -gateway 1.1.1.1` | SP IP 설정 → SP 알림 해소 | `-dhcp v4` 는 DHCP 실패 이벤트 재현 |

## 3. 셸 / 세션

| 명령어 | 설명 |
|---|---|
| ✅ `set diag` / `set advanced` / `set admin` | 권한 레벨 변경 (프롬프트에 `*` 표시). `set -privilege diagnostic` 과 동일 |
| `set -confirmations off` | `{y/n}` 확인창 끄기 (실습 반복용) |
| `?` | 현재 위치에서 쓸 수 있는 명령어/옵션 (`storage ?`, `st d assign ?`) |
| `top` / `up` | 디렉터리 모드에서 최상위 / 한 단계 위로 |
| `rows 0` | 페이저 끄기 (`rows 24` 로 복구) |
| `history` | 이번 세션 명령어 목록 |
| `exit` / `logout` | 로그아웃 → `login:` 화면 |
| 🧪 `debug sim reset` | (set diag 필요) 초기 상태로 되돌리기 |
| 🧪 `debug sim fill-volume -volume X -percent 98` | (set diag 필요) 볼륨을 N% 로 채워 용량 부족 상황 만들기 |
| 🧪 `debug sim port-down -node N -port a0a` | (set diag 필요) 포트 링크 장애 재현 (LIF 이동, 알림, 이벤트 발생) |
| 🧪 `debug sim port-up -node N -port a0a` | (set diag 필요) 링크 복구 (이동한 LIF 는 `revert` 해야 복귀) |

## 4. 이 시스템에서 보이는 주요 값 해석

| 항목 | 의미 |
|---|---|
| Container Type = `aggregate` | RAID 에 사용 중인 디스크 |
| `spare` | 소유자(노드)는 있고 어느 aggr 에도 안 들어간 예비 디스크 |
| `unassigned` | 소유자 없음 → **먼저 assign 해야 사용 가능** |
| `broken` | 장애 처리된 디스크 (교체 대상) |
| aggr `Used%` | 85% 이상이면 증설/정리 검토, 95%+ 는 즉시 조치 |
| `raid_dp, normal` / `degraded` | RAID 정상 / 디스크 장애로 보호 수준 저하 (즉시 조치) |
| LIF `Is Home = false` | 홈 포트가 아닌 곳에서 동작 중 → 원인 확인 후 `revert` |
| LIF `up/down` | 관리상 up, 포트 링크가 down → 케이블/스위치 점검 |
| 포트 Link `down` | 케이블/SFP/스위치 문제. `PortLinkDownAlert` 발생 |
| 이벤트 Severity | EMERGENCY > ALERT > ERROR > NOTICE > INFORMATIONAL > DEBUG |
| 노드 이름 | `FAS8300-01` (aggr0_01, aggr1) / `FAS8300-02` (aggr0_02, aggr2) |

## 5. 실무 팁 (오타/약어 주의)

- 약어는 편하지만 운영에서 **변경 명령은 풀네임으로** 치는 습관을 들이세요. 로그에도 `t storage  a disk show`, `-owner FAS8300-0` 같은 입력 꼬임이 있었습니다.
- 변경 전후로 `show` 를 한 번씩 실행해 결과를 비교하세요 (assign 전/후 `-container-type unassigned`).
- 알 수 없는 오류가 나면 `event log show -severity alert|error` 부터 확인하세요.
- `set diag` 는 지원팀 지시 없이는 쓰지 않는 것이 원칙입니다. 연습용으로만 사용하세요.


---

# 신규 영역 명령 (A-G, lab)

> 전체 명령 목록, 종류(ontap/approx/sim), 권한, 옵션은 **`docs/COMMAND_MAP.md`** (자동 생성) 를 참고하세요.
> 분류: **ontap** = 업로드 로그/공식 CLI 문서에서 확인한 실제 명령, **approx** = 실제 명령이나 미확인/단순화, **sim** = 시뮬레이터 전용.
> `?` 도움말: approx 는 `[approx]`, sim 은 `[SIM-ONLY]` 로 표시. 권한은 모두 admin 이며 `debug sim ...` 만 `set diag` 필요.
> 공통 오류 형식: `Error: invalid argument "-x"`, `Error: the value "v" is invalid for type <...>`, `Error: missing parameter(s): -x`, `Error: command failed: ...`.
> 변경 명령은 상태를 JSON 에 저장하고 이벤트를 남기며, 위험 명령은 `Do you want to continue? {y|n}:` 확인창을 표시합니다 (`set -confirmations off` 로 끔).

## lab (시뮬레이터 전용)

| 명령 | 설명 |
|---|---|
| `lab list` | 실습 목록(0-28) |
| `lab start <번호>` | **클러스터를 초기화**하고 해당 실습의 장애를 주입. 세션 권한/역할도 admin 으로 복귀 |
| `lab steps` / `lab hint` / `lab info` / `lab status` | 단계 / 힌트(순차) / 정상 기준·위험 조건 / 활성 실습 |
| `lab check` | 상태와 실행한 명령으로 판정 (PASS/FAIL, 모두 PASS 면 `LAB n COMPLETE`) |

## A. 데이터 보호

| 명령 | 종류 | 설명 / 주요 옵션 | 정상 출력 | 오류 예 |
|---|---|---|---|---|
| `snapmirror show` | ontap | `-destination-path -source-path -policy -healthy -instance` | 관계 표 (Mirror State, Status, Healthy, Lag) | 결과 없음: `There are no entries matching your query.` |
| `snapmirror update -destination-path` | approx | 모의 전송 | `Operation is queued ...` + `[SIM] 모의 전송 결과: SUCCESS` | `FAILED - Destination volume out of space` / `No common snapshot` / `license` |
| `snapmirror resync -destination-path` | ontap | 모의 재동기화 (확인창, 데이터 손실 경고) | `[SIM] 모의 resync 완료` | 대상이 소스보다 작음 |
| `snapmirror policy show` | approx | 정책과 보존 규칙 | 정책 표 | |
| `volume snapshot policy show` | approx | 스냅샷 정책(hourly/daily/weekly 보존 개수) | 정책 표 | |
| `volume snapshot show` | approx | Owners 열 추가 (snapmirror 소유 표시) | 스냅샷 표 | |
| `volume snapshot delete` | approx | SnapMirror 소유 스냅샷은 거부 | `[Job] n snapshot(s) deleted.` | `in use by SnapMirror (busy)` |
| `volume modify -snapshot-policy / -policy / -qos-policy-group` | approx | 볼륨 속성 변경 (옵션 일부만 문서 확인) | (출력 없음) | `does not exist` |
| `sim snapshot retention -volume` | sim | 정책 대비 KEEP/CANDIDATE/PROTECTED/REVIEW 분석 (**삭제 안 함**) | 분석 표 | |

## B. NAS

| 명령 | 종류 | 설명 |
|---|---|---|
| `vserver cifs show` / `vserver nfs show` | approx | CIFS 서버(+AD 상태 sim 열), NFS 상태 |
| `vserver cifs share show` / `... access-control show` | approx | SMB 공유와 ACL |
| `vserver cifs share access-control create / delete` | approx | ACL 추가·변경/삭제 (이벤트 기록) |
| `vserver export-policy show` / `rule show` / `rule modify` | approx | Export Policy 와 규칙 (`-clientmatch` 는 IP/CIDR 검증) |
| `vserver export-policy check-access` | ontap | 클라이언트 IP 의 export 규칙 판정 (규칙만 사용, 출력 근사) |
| `vserver services name-service dns show / modify` | approx | DNS 설정 (AD 연결에 영향) |
| `vserver cifs domain discovered-servers show` | approx | DC 도달성 |
| `network interface modify -status-admin` | approx | LIF 관리상 up/down (Cluster LIF down 은 확인창) |
| `sim nas test-access` | sim | **종합 판정**: SVM -> LIF -> 라이선스 -> 서버/AD -> 공유/볼륨 -> ACL / Export 규칙. 첫 실패 지점 표시, 거부 시 이벤트 기록 |
| `sim nas users` | sim | 가상 사용자/그룹/클라이언트 |

## C. 성능 / QoS (SAMPLE DATA)

| 명령 | 종류 | 설명 |
|---|---|---|
| `qos policy-group show / create / modify` | ontap | `-max-throughput 5000iops` (INF 지원, MB/s 는 미지원). 변경 시 성능 재계산, 이벤트 기록 |
| `qos statistics volume performance show` / `latency show` | ontap | 볼륨 IOPS/처리량/지연 (QoS 대기 분리), 출력 근사 |
| `sim perf summary` | sim | 노드 CPU/메모리, aggr 사용률, 볼륨 순위 |
| `sim perf history <vol> [-last n]` | sim | 시간대별 샘플 (조치 전/후 비교) |
| `sim perf analyze <vol>` | sim | 관찰 사실 + 병목 후보 + 추가 점검 항목 (**원인 단정 안 함**) |

## D. 보안 / 계정

| 명령 | 종류 | 설명 |
|---|---|---|
| `security login show` | ontap | 계정, 애플리케이션, 방식, 역할, 잠금 (`-locked true`) |
| `security login role show` / `modify` / `unlock` | approx | 역할 규칙 조회, 역할 변경(admin 부여는 확인창), 잠금 해제 |
| `security certificate show` | ontap | 만료일/남은 일수/활성 여부 |
| `security certificate create` / `security ssl modify` / `security certificate delete` | approx | 인증서 레코드 생성(실제 인증서 아님) -> 활성화 -> 삭제(활성은 확인창) |
| `sim security run-as <user>` | sim | **비밀번호 없이 역할만 전환** (모의 RBAC 적용, 잠긴 계정/AD 장애 시 거부) |
| `sim security audit show` | sim | 모의 감사 로그 (`-user -result -command -last`) |
| `sim security failed-logins` | sim | 로그인 실패 이벤트 사용자/클라이언트별 집계 |
| `sim security ext-auth show` | sim | 외부(AD) 인증 상태 |

모의 RBAC: `admin` 전체 / `readonly` show 계열 / `backup-ops` snapmirror·volume snapshot·system configuration backup 허용 / `netops` network 허용. 거부 시 `Error: insufficient privileges: role "x" cannot run "..." (simulated RBAC message)`.

## E. 하드웨어

| 명령 | 종류 | 설명 |
|---|---|---|
| `system node environment sensors show` | ontap | PSU/팬/온도/NVMEM 센서 (`-node -type -name`) -- 센서 이름은 일반 모델 |
| `storage shelf show` | ontap | 쉘프, IOM A/B, 경로(multi-path / SINGLE-PATH) |
| `sim hw dimm` / `sim hw sfp` | sim | DIMM ECC / SFP 진단 (학습 모델) |
| `sim sp sensors -node` / `sim sp events -node` | sim | SP 관점(SP 셸 항목)의 센서/이벤트 |
| `sim hw field-action` | sim | **현장 엔지니어의 물리 작업 결과 기록** (`-component PSU1/PSU2/FAN1-4/NVMEM/DIMM-xx/IOM-A/IOM-B/SFP -action reseat/replace/reconnect`). 잘못된 조치는 "상태 변화 없음" |

## F. 업그레이드 (모의)

| 명령 | 종류 | 설명 |
|---|---|---|
| `cluster image show` / `package show-repository` / `show-update-progress` | approx | 현재/목표(더미) 버전, 진행 상태 |
| `cluster image validate -version` | ontap | 학습용 사전 점검 13개 항목(blocking/warning/manual). 호환성은 **미검증** |
| `cluster image update -version [-estimate-only true]` | ontap | **모의 업데이트.** blocking 실패/검증 누락/승인 없음이면 차단, 확인창 |
| `sim change approve / show / revoke` | sim | 변경 승인 기록 (조직 절차 모사). 검증 blocking 이 있거나 `-compat-checked true` 가 없으면 거부 |
| `sim upgrade compat` / `verify` / `rollback-guide` | sim | 호환성 항목(미검증), 사후 검증(사전 스냅샷과 비교), 롤백/에스컬레이션 판단 가이드(텍스트) |

## G. 라이선스 / AutoSupport / 백업

| 명령 | 종류 | 설명 |
|---|---|---|
| `system license show` / `show-status` | approx | 라이선스와 기능 사용 가능 여부 (더미) |
| `system license add -license-code DUMMY-<패키지>-NNNN` | approx | **DUMMY- 코드만 허용, 코드 미저장, 로그/이력 마스킹** |
| `system node autosupport show / modify / history show / invoke` | approx | 모의 전송 이력 (실제 전송 없음). `invoke` 는 설정이 정상일 때만 성공 |
| `system configuration backup show / delete` | approx | 모의 백업 메타데이터 |
| `system configuration backup create` | approx | **모의 메타데이터만 생성**, "실제 백업 파일은 생성되지 않았습니다" 출력 |
| `sim backup audit / verify / restore-checklist` | sim | 누락·오래됨·무결성 탐지(24h/72h 학습 기준), 모의 무결성 검사, 복구 전 체크리스트(복원은 하지 않음, 절차서 확인은 MANUAL) |

## 시뮬레이터 전용 장애 주입 (`set diag` 필요)

`debug sim faults` (목록 22종) / `debug sim inject -fault <이름>` / `debug sim reset` / `debug sim fill-volume` / `debug sim port-down|port-up`
