# 유지보수 실습 시나리오

## 0-A. 가이드 실습(Lab)으로 시작하기

`python main.py` 로 로그인한 뒤:

```
lab list            # 실습 목록 (0-28)
lab start 13        # 클러스터를 먼저 초기화하고, 실습 13 의 장애를 주입
lab steps           # 단계 확인
lab hint            # 힌트 (한 번에 하나)
lab check           # 현재 상태/실행한 명령을 근거로 판정
lab info            # 정상 기준, 위험/중단 조건
lab status          # 활성 실습
```

- **`lab start N` 은 항상 초기화부터 합니다.** 이전 실습에서 바꾼 내용은 사라집니다.
- 같은 실습을 이어서 진행(과정 반복)하는 동안에는 상태가 **유지**됩니다. 처음부터 다시 하려면 `lab start N` 을 다시 실행하세요.
- 번호: **0-11 = 아래 기존 시나리오 0-11**, **12-28 = 신규 영역(A-G)**. 기존처럼 `python main.py --reset` 후 직접 진행해도 됩니다.
- `lab check` 는 `system health`/`snapmirror show` 같은 상태와, 실습 시작 이후 실행한 명령(약어로 입력해도 인식)을 근거로 판정합니다.
- 장애는 시뮬레이터가 주입하며, 주입 목록은 `set diag` 후 `debug sim faults`, 직접 주입은 `debug sim inject -fault <이름>` 입니다.

| Lab | 영역 | 주제 |
|---|---|---|
| 0-11 | 기존 | 일일 점검, 디스크, SP, 용량, LIF, HA, 로그, 포트, 스냅샷 (아래 0-11 참고) |
| 12 | A 데이터 보호 | SnapMirror 정상 상태 조회와 전송 |
| 13 | A 데이터 보호 | 대상 볼륨 공간 부족으로 전송 실패 -> 복구 |
| 14 | A 데이터 보호 | 공통 스냅샷 손실 -> resync, 보존 정책 분석 |
| 15 | B NAS | LIF 다운으로 접근 실패 진단 |
| 16 | B NAS | Export Policy / SMB ACL 오류 진단 |
| 17 | B NAS | AD 연결 실패 분석 |
| 18 | C 성능 | 지연 급증과 병목 후보 구분 |
| 19 | C 성능 | QoS 제한에 의한 성능 저하 |
| 20 | D 보안 | 계정/역할/권한 부족/감사 로그/로그인 실패 |
| 21 | D 보안 | 인증서 만료와 외부 인증 장애 |
| 22 | E 하드웨어 | PSU 장애 + 팬 고장/온도 상승 |
| 23 | E 하드웨어 | NVMEM 배터리 / DIMM ECC 경보 |
| 24 | E 하드웨어 | 쉘프 IOM + SFP 링크 다운 + SP 관리망 |
| 25 | F 업그레이드 | 사전 점검 실패 -> 차단 -> 조치 -> 승인 -> 모의 실행 -> 검증 |
| 26 | F 업그레이드 | 사후 검증 실패 -> 롤백/에스컬레이션 판단 |
| 27 | G 라이선스/ASUP | 라이선스 만료와 AutoSupport 전송 실패 |
| 28 | G 백업 | 백업 누락/오래됨 탐지, 복구 전 체크리스트 |

> 모든 신규 영역은 **모의 처리**입니다. 실제 복제, AD/DNS/SMB/NFS 연결, 하드웨어 제어, ONTAP 업그레이드, NetApp 전송, 라이선스 발급, 설정 복원은 일어나지 않습니다.
> `sim ...`, `lab ...`, `debug sim ...` 은 **시뮬레이터 전용**이며 실제 ONTAP 에 없습니다 (`docs/COMMAND_MAP.md`).

---

시작 전: `python main.py --reset` (초기 상태). 확인창이 귀찮으면 `set -confirmations off`.
각 시나리오 끝에서 `set diag` → `debug sim reset` 으로 되돌릴 수 있습니다.

| 번호 | 주제 | 핵심 |
|---|---|---|
| 0 | 일일 점검 | 이상 징후 6개 찾기 |
| 1 | 미할당 디스크 → spare | assign |
| 2 | SP 알림 해소 | service-processor network modify |
| 3 | 디스크 장애 → 스페어 → 교체 | degraded 와 복구 |
| 4 | 용량 부족 대응 | volume size / add-disks (+ 추가연습 A/B) |
| 5 | LIF 홈 이탈 복구 | revert |
| 6 | HA 테이크오버 / 기브백 | 노드 점검 작업 흐름 |
| 7 | 이벤트 로그 분석 / 로그인 보안 | event log show |
| 8 | 포트 링크 장애 → LIF 이동 → 복구 | port-down, alert, revert |
| 9 | 스냅샷 정리로 용량 확보 | volume snapshot delete |
| 10 | HA 설정 누락 복구 | cluster ha modify |
| 11 | 작업 전/후 점검 루틴 | 변경 전후 비교 |

---

## 0. 먼저 스스로 찾아보기 (일일 점검)

아래 순서로 점검하고 **이상 징후 6개**를 찾아보세요. (정답은 맨 아래)

```
system health subsystem show
system health alert show
storage failover show
cluster ha show
storage aggregate show
storage disk show -container-type spare|unassigned|broken
network interface show
df -g
event log show -severity alert|error
```

### 각 명령어의 목적 / 정상 / 비정상

**① `system health subsystem show` — 하드웨어·서브시스템 건강 상태**
- 목적: 컨트롤러, SAS 연결, 환경(팬/온도), 메모리, 서비스 프로세서(SP) 등 주요 서브시스템 상태 확인
- 정상: 모든 항목이 `ok`
- 비정상(`degraded` 등): 특정 부품에 문제. 예) `Service-Processor` 가 degraded 라면 디스크 고장이 아니라 원격 관리 포트(Wrench) 케이블 연결 불량이나 네트워크 설정(DHCP 실패 등) 문제

**② `system health alert show` — 활성 경보와 원인**
- 목적: 현재 발생한 경보의 상세 원인과 조치 가이드(Corrective Actions) 확인
- 정상: 출력되는 경보 없음
- 비정상: 알람 ID(예: `SPLinkDownAlert`)와 함께 원인, 잠재적 영향, 번호별 조치 가이드가 표시됨 → 가이드에 따라 케이블 재연결, 네트워크 설정 등으로 해결

**③ `storage failover show` — 노드 간 HA Failover 상태**
- 목적: 두 컨트롤러의 HA 통신이 정상이고, 파트너 장애 시 테이크오버가 가능한지 확인
- 정상: `Possible = true`, State Description 이 `Connected to FAS8300-02`(파트너 노드)
- 비정상(`false` 또는 연결 끊김): 인터커넥트 케이블 단절, 노드 다운, HA 설정 오류. 이 상태에서는 한쪽 노드가 죽어도 자동 Failover 가 되지 않아 서비스 중단 위험(HA 보호 상실)

**④ `cluster ha show` — 클러스터 HA 구성 여부**
- 목적: 클러스터 고가용성 기능 자체가 활성화되어 있는지 확인
- 정상: `High Availability Configured: true`
- 비정상(`false`): 디스크 교체 문제가 아니라 **HA 설정 자체 누락/해제** 상태. 노드 간 Failover 가 동작하지 않으므로 `cluster ha modify -configured true` 로 재설정 (→ 시나리오 10)

**⑤ `storage aggregate show` — 어그리게이트 용량/RAID 상태**
- 목적: 루트(aggr0) 및 데이터 aggr 의 전체/여유 용량, Used%, RAID 정상 여부 확인
- 정상: State `online`, RAID Status `raid_dp, normal`, 사용률 안정(예: 80% 미만)
- 비정상 / 주의:
  - Used% **95% 이상**: 루트나 데이터 볼륨이 꽉 차 시스템 정지(Panic)나 쓰기 거부 장애가 날 수 있음 → **반드시 상급자/운영팀에 보고**하고 볼륨 삭제·증설 조치
  - RAID Status `degraded`: 디스크 1개 고장으로 리빌드 중이거나 보호 수준이 낮아진 상태

**⑥ `storage disk show -container-type spare|unassigned|broken` — 스페어/미할당/고장 디스크**
- `unassigned`: 새로 장착했거나 아직 어떤 노드 소유도 아닌 상태 → `storage disk assign` 으로 노드에 할당
- `spare`: 노드에 소속되어 장애 시 자동 투입될 예비 디스크 (양쪽 노드 수량이 균형인지 확인)
- `broken`: 완전히 고장 난 디스크 (물리 교체 대상)

**⑦ `network interface show` — LIF 상태**
- 목적: 클러스터/노드관리/NAS·SAN 서비스용 LIF 가 정상이고 홈 포트에 있는지 확인
- 정상: Status `up/up`, 중요한 데이터 LIF 의 `Is Home = true`
- 비정상(`Is Home = false`, `up/down`, `down/down`): 포트 장애, 케이블 문제, 또는 LIF 가 파트너 노드로 이동(Migrate)한 상태 → 원인 해결 후 `network interface revert` 로 홈 복귀

**⑧ `df -g` — 볼륨 용량(GB)**
- 정상: 볼륨별 사용률에 여유가 있음
- 비정상: 특정 볼륨이 100% 에 도달하면 I/O 에러 → `volume size` 로 증설 (또는 스냅샷 정리, 시나리오 9)

**⑨ `event log show -severity alert|error` — 주요 오류/경보 로그**
- 정상: 최근 시점에 새 에러/알람 없음
- 비정상: `sp.dhcp.failure`(SP IP 할당 실패), `diskown.AutoAssign.MultipleOwners`(디스크 소유권 충돌), `hm.alert.raised`(SPLinkDownAlert) 등 장애 흔적과 시각 → 원인 분석의 핵심 단서

---

## 1. 미할당 디스크를 spare 로 (로그 재현)

**상황**: `1.2.1` 디스크가 unassigned. 이벤트에 `diskown.AutoAssign.MultipleOwners` 가 반복됨.

```
storage disk show -container-type unassigned
event log show -event *1.2.1*                      # 결과 없음! (로그에서도 그랬음)
event log show -event *0d.02.1*                    # 이벤트에서는 디스크가 0d.02.1 로 표기됨
storage disk assign -disk 1.2.1 -owner FAS8300-02
storage disk show -container-type spare
event log show -event *diskown.changingOwner*
```

확인: `1.2.1` 이 spare / `FAS8300-02` 로 바뀌고, `changingOwner` 이벤트가 기록됨.
시도해 볼 실수: 소유자가 있는 `1.0.2` 를 다른 노드에 assign → 거부됨 (`-force` 필요), aggr 소속 디스크(`1.0.1`) → 불가.

---

## 2. SP(Service Processor) 알림 해소

**상황**: `SPLinkDownAlert`, `Service-Processor degraded`, `sp.dhcp.failure` 가 5분마다 발생.

```
system health alert show                    # Corrective Actions 읽기
system service-processor network show       # FAS8300-01 IP 가 "-"
system service-processor network modify -node FAS8300-01 -address-family IPv4 -dhcp none -ip-address 1.1.1.20 -netmask 255.255.255.0 -gateway 1.1.1.1
system health alert show                    # 사라짐
system health subsystem show                # Service-Processor ok
```

(터미널에서는 한 줄로 입력하세요.) 실제 장비에서는 먼저 **Wrench 포트 케이블/스위치 포트**를 물리 점검합니다.

---

## 3. 디스크 장애 → 스페어 → 교체

### 3-A. 스페어가 있는 경우 (정상 시나리오)

```
storage disk fail -disk 1.0.5          # aggr1 멤버
storage aggregate show -aggregate aggr1   # raid_dp, normal (spare 로 자동 재구성)
storage disk show -container-type broken
storage disk show -container-type spare   # 스페어 1개 줄어듦
event log show -event *raid*
```

### 3-B. 스페어가 없는 경우 (위험 시나리오)

node02 기준. 임시방편으로 스페어를 모두 소진시킨 뒤, 새 디스크가 아직 교체되지 않은 상황을 만듭니다.

```
storage disk fail -disk 1.2.21         # node02 의 스페어를 모두 소진
storage disk fail -disk 1.2.22
storage disk fail -disk 1.2.23
storage disk fail -disk 1.1.15         # aggr2 멤버 -> degraded !
storage aggregate show -aggregate aggr2
```

복구 (교체 디스크가 꽂혀서 인식된 상황을 `removeowner` 로 표현):

```
storage disk removeowner -disk 1.1.15          # broken -> unassigned (새 디스크)
storage disk assign -disk 1.1.15 -owner FAS8300-02   # spare -> 자동 재구성
storage aggregate show -aggregate aggr2        # raid_dp, normal
```

---

## 4. 용량 부족 대응

**상황**: `aggr0_*` 95%, `aggr2` 90%, 볼륨 `CATANAS` 96%.

```
storage aggregate show
volume show -aggregate aggr1
volume size -vserver NAS -volume CATANAS -new-size +500g    # 볼륨 확장 (aggr1 여유 5.68TB)
volume show -volume CATANAS
storage aggregate add-disks -aggregate aggr1 -diskcount 2   # spare 로 aggr 확장
storage aggregate show -node FAS8300-01
```

### 추가연습 A. 볼륨 용량 부족 상황 만들기 및 해결

```
set diag
debug sim fill-volume -volume DEVCI -percent 98
set admin
volume show -volume DEVCI                                   # 98% 확인
volume size -vserver NAS -volume DEVCI -new-size +200g      # 해결
volume show -volume DEVCI
```

`DEVCI` 대신 `volume show` 에 보이는 다른 볼륨으로 바꿔도 됩니다.

### 추가연습 B. 일부러 실패시키기 (시스템이 막아 주는 안전장치 확인)

```
volume size -vserver NAS -volume CATANAS -new-size 100g     # 실패 1
volume size -vserver NAS -volume CATANAS -new-size +60t     # 실패 2
```

- 실패 1: 이미 들어있는 데이터(약 5.6TB)보다 작게 줄일 수 없다는 오류 → 데이터 보호
- 실패 2: aggr 의 남은 공간보다 크게 키울 수 없다는 용량 초과 오류

---

## 5. LIF 홈 이탈 복구

**상황**: `N2_cloud` 가 Is Home = false (홈은 FAS8300-02, 현재 FAS8300-01). 초기 상태에 이미 들어 있는 문제입니다.

```
network interface show -vserver NAS
network interface revert -vserver NAS -lif N2_cloud
network interface show -vserver NAS
```

> ⚠️ 참고: 스페어 디스크(1.2.21~23)를 고장내는 것은 LIF 이동과 **무관**합니다. LIF 가 홈을 떠나는 실제 원인은 **포트 링크 다운**(시나리오 8) 또는 **takeover**(시나리오 6)입니다.

---

## 6. HA 테이크오버 / 기브백 (점검 작업 흐름)

노드2 에서 부품 교체 등 작업이 있어서 노드1 로 업무를 넘겼다가, 작업 후 다시 돌려주는 흐름입니다.

```
storage failover show
storage failover takeover -ofnode FAS8300-02     # 02 점검을 위해 01 이 인수
storage failover show                            # In takeover / Waiting for giveback
network interface show                           # NAS02 등이 FAS8300-01 로 이동 (Is Home false)
storage failover giveback -ofnode FAS8300-02
network interface show                           # 모두 홈 복귀 (N2_cloud 는 원래 상태 유지)
```

---

## 7. 이벤트 로그 분석 / 로그인 보안

```
event log show -severity alert
event log show -node FAS8300-02 -severity error|alert
event log show -event *disk*
```

로그인 화면에서 비밀번호를 일부러 틀린 뒤 `event log show -severity alert` →
`security.invalid.login` 이벤트가 쌓이는 것을 확인하세요 (로그의 `Root123!!` 시도와 같은 상황).

`set diag` 후 `event log show` 를 다시 실행하면 DEBUG 이벤트(`raid.disk.timeout.recovery...`)까지 보입니다.

---

## 8. 포트 링크 장애 → LIF 이동 → 복구 (신규)

**상황**: 데이터 포트 케이블이 빠짐. 알림, 이벤트, LIF 이동을 한 번에 경험합니다.

```
set diag
debug sim port-down -node FAS8300-01 -port a0a   # 케이블 분리 재현
set admin
network port show -node FAS8300-01               # a0a Link = down
network interface show -vserver NAS              # NAS01 이 FAS8300-02 로 이동 (Is Home false)
system health alert show                         # PortLinkDownAlert
event log show -event *netif*                    # netif.linkDown
```

복구 순서 (**링크 복구 → 확인 → revert**):

```
set diag
debug sim port-up -node FAS8300-01 -port a0a     # 케이블 재연결
set admin
network port show -node FAS8300-01
network interface revert -vserver NAS -lif NAS01
network interface show -vserver NAS              # Is Home true
system health alert show                         # 알림 사라짐
```

도전: 링크가 죽어 있는 동안 `network interface revert` 를 해 보세요 → 홈 포트가 down 이라 거부됩니다.
클러스터 포트(`e0c`)를 내리면 클러스터 LIF 는 이동하지 않고 `up/down` 이 되며 `Switch-Health` 가 degraded 로 바뀝니다.

---

## 9. 스냅샷 정리로 용량 확보 (신규)

**상황**: `DANAS` 볼륨의 스냅샷 영역 사용률 68%.

```
volume snapshot show -volume DANAS
df -g                                            # DANAS/.snapshot 사용량 확인
volume snapshot delete -vserver NAS -volume DANAS -snapshot daily.*
volume snapshot show -volume DANAS               # 사라짐
df -g
```

스냅샷은 백업/DR 복제본이 의존할 수 있으므로 **삭제 전 반드시 담당자 확인**이 필요합니다(되돌릴 수 없음).
와일드카드(`daily.*`)는 한 번에 여러 개가 지워지므로, 먼저 `show` 로 대상을 확인하세요.

---

## 10. HA 설정 누락 복구 (신규)

**상황**: `cluster ha show` 가 `false` 이고 `storage failover show` 의 Possible 이 `false` (HA not configured).

```
cluster ha modify -configured false              # 문제 상황 만들기 (확인창 y)
cluster ha show                                  # false
storage failover show                            # HA not configured
cluster ha modify -configured true               # 복구
cluster ha show                                  # true
storage failover show                            # Connected to ... / Possible true
```

HA 가 꺼진 동안은 한쪽 노드가 죽어도 자동 테이크오버가 되지 않습니다. 실제 장비에서 HA 설정을 만지기 전에는 반드시 지원센터/절차서를 확인하세요.

---

## 11. 작업 전/후 점검 루틴 (신규)

변경 작업(디스크 assign, 볼륨 확장, takeover 등) 전과 후에 같은 명령을 실행해 결과를 비교하는 습관을 만듭니다.

```
system node show
system health subsystem show
system health alert show
storage failover show
storage aggregate show
storage disk show -container-type spare|unassigned|broken
network interface show
event log show -severity alert|error
```

작업 후에는 `history` 로 입력한 명령을 모두 확인하고, 세션 로그(`logs/`)를 작업 기록으로 보관하세요.

---

## 정답: 초기 상태의 이상 징후

1. `1.2.1` 디스크 **unassigned** (자동 할당 실패 이벤트)
2. **SP 알림** `SPLinkDownAlert` (FAS8300-01), Service-Processor degraded, DHCP 실패 반복
3. LIF **N2_cloud Is Home = false**
4. **aggr0_FAS8300_01/02 95%**, aggr2 90%, aggr1 86%
5. **CATANAS 96%** (사용 5703GB / 5900GB), DANAS 스냅샷 68%
6. `security.invalid.login` — 로그인 실패 기록

---

# 신규 영역 실습 (Lab 12-28)

각 실습 표의 항목: 초기 상황 / 장애 징후 / 진단 명령 / 예상 출력과 정상 기준 / 조치 명령 / 위험·중단 조건 / 복구 확인 / 실제 ONTAP 과의 차이 / 운영 장비에서 별도 확인할 사항.
(명령의 `[SIM-ONLY]` 여부는 `docs/COMMAND_MAP.md` 참조)

## A. 데이터 보호 / SnapMirror

> 복제 상태와 전송은 **모의 처리**입니다. 실제 데이터 복제나 DR 전환(break/failover)은 구현하지 않았습니다.
> 실제 명령 확인 결과: `snapmirror show`, `snapmirror resync` 는 NetApp CLI 문서에서 확인. `snapmirror update`, `snapmirror policy show`, `volume snapshot policy show` 는 approx(개별 확인 못 함). `sim snapshot retention` 은 시뮬레이터 전용.

### Lab 12. SnapMirror 정상 상태 조회와 전송  (`lab start 12`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | NAS -> NAS_DR 3개 관계(ADMINNAS, CALLWAS, APP_BAK1) 모두 healthy. 정책 MirrorAllSnapshots / MirrorAndVault, 스케줄 hourly / daily |
| 장애 징후 | 없음 (정상 기준 학습). 스케줄 대비 Lag 가 큰 관계가 있는지 읽는 연습 |
| 진단 명령 | `snapmirror show` / `snapmirror show -instance -destination-path NAS_DR:ADMINNAS_dst` / `snapmirror policy show` / `volume snapshot policy show` / `volume snapshot show -volume ADMINNAS` |
| 예상 출력 / 정상 기준 | Mirror State Snapmirrored, Status Idle, Healthy true, Lag 가 스케줄 주기 이내, 소스에 `snapmirror.*` 공통 스냅샷(Owners=snapmirror) 존재 |
| 조치 명령 | `snapmirror update -destination-path NAS_DR:ADMINNAS_dst` |
| 위험·중단 조건 | 조회 위주. update 는 모의 전송. DR 전환/break 는 제공하지 않음 |
| 복구 확인 | `snapmirror show` 에서 ADMINNAS Lag 가 0 근처, `-instance` 의 Last Transfer Result success, 이벤트 `sim.snapmirror.transfer.completed` |
| 실제 ONTAP 과의 차이 | 실제 출력 열/상태 문자열, 전송 큐·진행률, intercluster 네트워크 요소 없음. update 는 즉시 완료로 단순화 |
| 운영 장비 확인 | 정책 보존 규칙, 스케줄, cluster/SVM peering, 대상 DP 볼륨, SnapMirror 라이선스, 버전별 옵션 |

### Lab 13. 대상 볼륨 공간 부족으로 전송 실패 -> 복구  (`lab start 13`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | ADMINNAS 복제가 마지막 성공 7시간 전. 대상 `NAS_DR:ADMINNAS_dst` 여유 2GB, 필요 24GB |
| 장애 징후 | Healthy false, Unhealthy Reason `Destination volume out of space ...`, Lag 증가, 이벤트 `sim.snapmirror.transfer.failed` |
| 진단 명령 | `snapmirror show` / `snapmirror show -instance -destination-path NAS_DR:ADMINNAS_dst` / `event log show -event *snapmirror*` / `volume show -vserver NAS_DR -volume ADMINNAS_dst` |
| 예상 출력 / 정상 기준 | 대상 Available 이 필요량(Pending Changes) 미만. 정상 기준: Healthy true, 대상에 여유 확보 |
| 조치 명령 | `snapmirror update ...` (실패 확인) -> `volume size -vserver NAS_DR -volume ADMINNAS_dst -new-size +100g` -> `snapmirror update -destination-path NAS_DR:ADMINNAS_dst` |
| 위험·중단 조건 | 원인 확인 전 update 반복 금지. 대상 확장은 aggr2 여유(90% 사용) 확인 필수. 여유 부족 시 확장 거부됨 |
| 복구 확인 | `snapmirror show` Healthy true / Lag 감소, `lab check` PASS, 이벤트 `sim.snapmirror.transfer.completed` |
| 실제 ONTAP 과의 차이 | 실제는 전송 중 공간 계산, 스냅샷 보존/중복제거 영향, 재시도 스케줄이 있음. 여기서는 pending GB 와 여유 GB 단순 비교 |
| 운영 장비 확인 | 대상 볼륨 autosize/space guarantee, aggregate 여유, 증가 원인(소스 변경량), 대상 스냅샷 보존량 |

### Lab 14. 공통 스냅샷 손실 -> resync, 보존 정책 분석  (`lab start 14`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | CALLWAS 소스에서 SnapMirror 공통 스냅샷이 삭제됨. update 가 실패 |
| 장애 징후 | Healthy false, `No common snapshot between source and destination; resync required`, Lag 30시간 이상 |
| 진단 명령 | `snapmirror show -instance -destination-path NAS_DR:CALLWAS_dst` / `snapmirror update -destination-path NAS_DR:CALLWAS_dst` / `volume snapshot show -volume CALLWAS` / `sim snapshot retention -volume CALLWAS` / `sim security audit show -command *snapshot*` |
| 예상 출력 / 정상 기준 | 소스 스냅샷 목록에 Owners=snapmirror 항목이 없음. 정상 기준: resync 후 새 공통 스냅샷 생성, Healthy true |
| 조치 명령 | `snapmirror resync -destination-path NAS_DR:CALLWAS_dst` (확인창 y) |
| 위험·중단 조건 | **resync 는 대상에서 공통 스냅샷 이후 데이터를 잃을 수 있음 (공식 문서 경고)** -> 확인창, 대상 데이터 영향 확인. SnapMirror 소유 스냅샷 삭제는 거부됨 (`volume snapshot delete ... -snapshot snapmirror.*`) |
| 복구 확인 | `snapmirror show` Healthy true, `volume snapshot show -volume CALLWAS` 에 Owners=snapmirror, `lab check` |
| 실제 ONTAP 과의 차이 | 실제 resync 는 baseline 비교/변경분 전송으로 시간이 걸리고, 정책/스냅샷 상태에 따라 동작이 다름 |
| 운영 장비 확인 | 누가/왜 스냅샷을 삭제했는지(감사 로그), 대상에 소스에 없는 데이터가 있는지, DR 목적 사용 중이면 지원센터/절차서 확인 |

> 보존 정책 분석: `sim snapshot retention -volume ADMINNAS` 는 정책(default: hourly 6, daily 2, weekly 2) 대비 CANDIDATE(초과) / KEEP / PROTECTED(SnapMirror 사용 중) / REVIEW(정책 외)를 분류합니다. **분석 전용이며 삭제는 하지 않습니다.**

## B. NAS 서비스 (CIFS/SMB, NFS)

> AD/DNS/SMB/NFS 클라이언트에 실제 연결하지 않습니다. 사용자/그룹은 가상 데이터(`sim nas users`)이며, 접속 결과는 **SVM -> LIF -> 라이선스 -> 서버/AD -> 공유/볼륨 -> ACL/Export 규칙** 순서로 상태를 검사해 판정합니다.
> 실제 명령 확인: `vserver export-policy check-access` 는 문서 확인. `vserver cifs ...`, `vserver export-policy rule ...`, `vserver services name-service dns ...`, `network interface modify` 는 approx. `sim nas test-access` 는 시뮬레이터 전용.

### Lab 15. LIF 다운으로 접근 실패 진단  (`lab start 15`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | 클라이언트 192.0.2.101(lab_user1) 이 ADMINNAS 공유에 접속 불가. NAS SVM 의 모든 데이터 LIF 가 관리상 down |
| 장애 징후 | `sim nas test-access ...` 가 `[FAIL] 데이터 LIF`, `network interface show -vserver NAS` 에 `down/up` 표시, 이벤트 `sim.nas.lif.admin.down` |
| 진단 명령 | `sim nas test-access -protocol smb -client-ip 192.0.2.101 -user lab_user1 -share ADMINNAS` / `network interface show -vserver NAS` / `network port show` / `event log show -event *sim.nas*` |
| 예상 출력 / 정상 기준 | 첫 FAIL 이 LIF 계층이면 SVM/볼륨/AD/ACL 은 의심 대상이 아님. 정상 기준: 모든 NAS LIF up/up, ACCESS GRANTED |
| 조치 명령 | `network interface modify -vserver NAS -lif * -status-admin up` |
| 위험·중단 조건 | LIF down 은 서비스 중단. 포트 링크 문제(oper down)와 관리상 down(admin down)을 구분 (포트 문제는 Lab 8/24) |
| 복구 확인 | 같은 test-access 재실행 -> ACCESS GRANTED, 변경 이벤트 `sim.network.lif.admin.changed` |
| 실제 ONTAP 과의 차이 | 실제는 failover group/policy, 클라이언트 DNS 캐시, 세션 재연결 영향이 있음 |
| 운영 장비 확인 | LIF 가 왜 down 되었는지(변경 이력), failover 정책, 클라이언트가 접속하는 주소/이름 |

### Lab 16. Export Policy / SMB ACL 오류 진단  (`lab start 16`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | NFS 클라이언트 192.0.2.101 이 `ADMINNAS` 접근 불가 (규칙 clientmatch 가 203.0.113.0/24 로 바뀜). SMB lab_user1 은 쓰기 거부 (LAB\NAS-Users ACL 제거됨) |
| 장애 징후 | NFS: `[FAIL] Export 규칙 매칭 ... matches no rule` / SMB: `[FAIL] 공유 ACL: effective=No_access` |
| 진단 명령 | `sim nas test-access -protocol nfs -client-ip 192.0.2.101 -volume ADMINNAS` / `vserver export-policy rule show -policyname lab_nfs` / `vserver export-policy check-access -vserver NAS -client-ip 192.0.2.101 -volume ADMINNAS -authentication-method sys -protocol nfs3 -access-type read` / `vserver cifs share access-control show -share ADMINNAS` |
| 예상 출력 / 정상 기준 | check-access 의 Access `denied`. 정상 기준: NFS/SMB(쓰기) 모두 ACCESS GRANTED |
| 조치 명령 | `vserver export-policy rule modify -vserver NAS -policyname lab_nfs -ruleindex 1 -clientmatch 192.0.2.0/24` / `vserver cifs share access-control create -vserver NAS -share ADMINNAS -user-or-group LAB\NAS-Users -permission Change` |
| 위험·중단 조건 | 문제 해결을 이유로 clientmatch 를 `0.0.0.0/0` 같이 과도하게 넓히지 않기. ACL 은 최소 권한 |
| 복구 확인 | test-access 재실행, `event log show -event *sim.nas*` 에서 `sim.nas.export.rule.modified`, `sim.nas.share.acl.modified` (변경 전후 비교). 읽기 전용 그룹(lab_user2) 쓰기는 계속 거부되어야 정상 |
| 실제 ONTAP 과의 차이 | 실제는 rule 순서/superuser/프로토콜/인증 방식(krb5 등), NTFS/UNIX 권한, 이름 매핑, qtree 정책이 있음. check-access 출력도 다름 |
| 운영 장비 확인 | 해당 볼륨/qtree 의 실제 export policy, 파일 시스템(NTFS/UNIX) 권한, 클라이언트 NAT/실제 소스 IP |

### Lab 17. AD 연결 실패 분석  (`lab start 17`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | 모든 SMB 접속이 실패하고 도메인 계정 로그인도 실패 |
| 장애 징후 | `vserver cifs show` AD Status UNREACHABLE, `sim nas test-access` 의 `[FAIL] AD 도메인 연결`, `sim security ext-auth show` UNREACHABLE, 이벤트 `sim.nas.ad.unreachable` |
| 진단 명령 | `vserver cifs show` / `vserver services name-service dns show` / `vserver cifs domain discovered-servers show` / `sim security ext-auth show` |
| 예상 출력 / 정상 기준 | DNS 서버가 192.0.2.99(응답 없음). 정상 기준: DC/DNS 192.0.2.53 도달 가능, AD Status connected |
| 조치 명령 | `vserver services name-service dns modify -vserver NAS -name-servers 192.0.2.53` |
| 위험·중단 조건 | DNS 변경은 다른 서비스에 영향. 변경 전 현재 값을 기록, 오타 방지(IP 형식 검증됨) |
| 복구 확인 | `vserver cifs show` connected, `sim nas test-access` 성공, `sim security run-as LAB\storage-admins` 성공 (같은 원인이 외부 인증에도 영향) |
| 실제 ONTAP 과의 차이 | 실제는 Kerberos/시간 동기화/컴퓨터 계정/사이트 설정/방화벽 등 원인이 훨씬 다양. 여기서는 DNS->DC 도달성만 모사 |
| 운영 장비 확인 | DC 상태, 시간 동기화, 방화벽/포트, 컴퓨터 계정 상태 -- AD 관리자와 함께 확인 |

## C. 성능 분석 / QoS

> **모든 수치는 SAMPLE DATA (실측 아님)** 이며 출력에 표시됩니다. 실제 성능 측정이나 자동 튜닝을 하지 않습니다.
> 실제 명령 확인: `qos policy-group create/modify/show`, `qos statistics volume performance/latency show` 는 문서 확인. `volume modify -qos-policy-group` 은 문서에서 확인된 옵션(다른 옵션은 approx). `sim perf ...` 는 시뮬레이터 전용. `statistics` 명령군은 **미구현**.

### Lab 18. 지연시간 급증과 병목 후보 구분  (`lab start 18`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | aggr2 에서 FAXTRANSNAS 가 26,000 IOPS 를 요구해 같은 노드/aggregate 의 다른 볼륨 지연이 증가 |
| 장애 징후 | `sim perf summary` 에서 FAS8300-02 CPU HIGH, aggr2 사용률 HIGH, REC/cloud 등 지연 10ms 이상, 이벤트 `sim.perf.latency.high` |
| 진단 명령 | `sim perf summary` / `sim perf analyze REC` / `sim perf history FAXTRANSNAS -last 6` / `qos statistics volume performance show` |
| 예상 출력 / 정상 기준 | analyze 는 **관찰 사실**과 **병목 후보(노드 CPU/aggregate)** 를 구분해 보여주고 원인을 단정하지 않음 + 추가 점검 항목 제시. 정상 기준: 피해 볼륨 지연 10ms 미만 |
| 조치 명령 | `qos policy-group create -policy-group pg_fax -vserver NAS -max-throughput 6000iops` -> `volume modify -vserver NAS -volume FAXTRANSNAS -qos-policy-group pg_fax` |
| 위험·중단 조건 | 운영에서 QoS 상한은 정상 업무를 막을 수 있음 -> 영향 검토. 제한 대상 볼륨 자체는 QoS 대기로 느려지는 것이 정상 |
| 복구 확인 | `sim perf summary` 재실행, `sim perf history REC` 의 마지막 행(조치 후)과 이전 행 비교, 이벤트 `sim.perf.latency.normalized` |
| 실제 ONTAP 과의 차이 | 지연 계산은 단순 모델(CPU/aggr 사용률/QoS 대기). 실제는 디스크 유형, 캐시, 블록 크기, 네트워크, 클라이언트 요인이 있음 |
| 운영 장비 확인 | 실제 통계/QoS 지표, 동시간대 변경·배치 작업, 클라이언트/네트워크 지연 -- 근거 수집 후 판단 |

### Lab 19. QoS 제한에 의한 성능 저하  (`lab start 19`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | cloud 볼륨이 느림. pg_cloud 상한이 800 IOPS 로 낮아짐 (요구 3,200) |
| 장애 징후 | `sim perf analyze cloud` 에 THROTTLED, QoS 대기 약 9ms, 노드 CPU/aggr 은 여유 |
| 진단 명령 | `sim perf summary` / `sim perf analyze cloud` / `qos policy-group show` / `qos statistics volume latency show -volume cloud` |
| 예상 출력 / 정상 기준 | QoS Max Wait 가 지연의 대부분. 병목 후보에 노드/aggr 포화는 없음. 정상 기준: THROTTLED 없음, 지연 10ms 미만 |
| 조치 명령 | `qos policy-group modify -policy-group pg_cloud -max-throughput 6000iops` |
| 위험·중단 조건 | 상한을 INF 로 해제하기 전 다른 워크로드 영향 검토. 상한 변경 이력(이벤트 `sim.qos.policy.modified`) 확인 |
| 복구 확인 | `sim perf history cloud -last 4` 로 조치 전/후 지연 비교, `lab check` |
| 실제 ONTAP 과의 차이 | 실제 QoS 는 min/max, adaptive, shared/non-shared, 워크로드 단위 등 구성이 다양. 여기서는 공유 max IOPS 만 |
| 운영 장비 확인 | 누가/왜 상한을 바꿨는지, 정책이 적용된 모든 워크로드, 업무 피크 시간 |

## D. 보안 및 계정 관리

> 비밀번호/토큰/실제 인증 정보는 저장하지 않습니다. `sim security run-as` 는 비밀번호 없이 **역할만 전환하는 학습용 기능**이며 기존 로그인(admin/qwer1234)은 변경하지 않습니다.
> 실제 명령 확인: `security login show`, `security certificate show` 는 문서 확인. 역할 조회/변경/unlock, 인증서 create/ssl modify/delete 는 approx. 감사 로그 조회와 외부 인증 상태는 **시뮬레이터 전용**(실제 조회 방식 미확인).

### Lab 20. 계정/역할/권한 부족/감사 로그/로그인 실패  (`lab start 20`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | 외부 IP 198.51.100.77 에서 svc_monitor 로 로그인 실패 8회 -> 계정 잠김 |
| 장애 징후 | `security login show` Locked true, 이벤트 `security.invalid.login` 반복, `sim.security.account.locked` |
| 진단 명령 | `security login show` / `security login role show` / `sim security failed-logins` / `sim security run-as lab_ops` 후 `volume size ...` (거부) / `sim security run-as admin` / `sim security audit show -result denied` |
| 예상 출력 / 정상 기준 | readonly 역할은 show 계열만 허용 -> `insufficient privileges`. 감사 로그에 denied 기록. 정상 기준: 잠긴 계정 없음, 역할은 업무 최소 권한 |
| 조치 명령 | `security login unlock -username svc_monitor` / 권한 변경: `security login modify -user-or-group-name lab_ops -role backup-ops` |
| 위험·중단 조건 | 역할을 `admin` 으로 올리면 확인창 (전체 권한). 외부 IP 시도라면 **먼저 보안 담당자에게 보고** 후 잠금 해제 |
| 복구 확인 | `security login show -locked true` 결과 없음, lab_ops 로 `snapmirror update` 허용/`volume size` 는 계속 거부 (변경 전후 비교), 이벤트 `sim.security.role.changed` |
| 실제 ONTAP 과의 차이 | 실제 RBAC 은 `security login role` 의 명령/디렉터리 규칙, SVM 범위, 오류 문구가 다름. 거부 메시지는 시뮬레이터 문구 |
| 운영 장비 확인 | 실제 계정 정책(잠금/비밀번호), 감사 로그 설정, 접속 소스 IP 의 정당성, 역할 정의 |

### Lab 21. 인증서 만료 경고와 외부 인증 장애  (`lab start 21`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | NAS-CIFS 서버 인증서가 12일 뒤 만료, AD 연결 장애로 도메인 계정 로그인 실패 |
| 장애 징후 | `CertificateExpiringAlert`(Minor), `security certificate show` 에 `12d left`, `sim security ext-auth show` UNREACHABLE |
| 진단 명령 | `security certificate show` / `system health alert show` / `sim security ext-auth show` / `sim security run-as LAB\storage-admins` (실패) |
| 예상 출력 / 정상 기준 | 새 인증서는 **생성만으로 활성화되지 않음**. 정상 기준: 만료 경고 없음, AD connected |
| 조치 명령 | `security certificate create -vserver NAS -common-name NAS-CIFS.lab.example.local -type server -expire-days 365` -> `security ssl modify -vserver NAS -common-name NAS-CIFS.lab.example.local -serial <새 serial>` / `vserver services name-service dns modify -vserver NAS -name-servers 192.0.2.53` |
| 위험·중단 조건 | 활성 인증서 삭제는 확인창 (TLS 클라이언트 장애). 새 인증서 검증 후에만 구 인증서 삭제 |
| 복구 확인 | `system health alert show` 에 인증서 알림 없음, `sim security run-as LAB\storage-admins` 성공 |
| 실제 ONTAP 과의 차이 | **실제 인증서/키를 만들지 않습니다.** 실제는 CSR/CA 서명/체인/설치 절차와 사용처(서버, 클라이언트 CA) 지정이 필요 |
| 운영 장비 확인 | 인증서 사용처, CA/체인, 만료 알림 기준, 클라이언트 신뢰 저장소 |

## E. 하드웨어 및 환경 경보 (일반적인 학습용 모델)

> 실제 하드웨어를 제어하지 않으며 **물리 교체를 CLI 로 해결하는 것처럼 구현하지 않았습니다.** `sim hw field-action` 은 현장 엔지니어의 물리 작업 결과를 기록하는 시뮬레이터 전용 명령입니다.
> ONTAP CLI 에서 보는 것: `system node environment sensors show`(문서 확인), `storage shelf show`(문서 확인), `network port show`, `system health ...`.
> SP/BMC 에서 확인하는 것(모사): `sim sp sensors`, `sim sp events`. DIMM/SFP 조회는 `sim hw dimm`, `sim hw sfp`(실제 명령 미확인, 시뮬레이터 전용).
> FAS8300 의 실제 센서 이름/지원 명령은 모델·버전별로 다르므로 일반 경보 모델로 구현했고 이를 출력에도 표시합니다.

### Lab 22. PSU 장애 + 팬 고장/온도 상승  (`lab start 22`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | FAS8300-01: PSU2 failed, FAN2 failed(0 RPM), CPU 온도 88C (경고 기준 85C) |
| 장애 징후 | `PowerSupplyFailAlert`, `FanFailAlert`, `TemperatureHighAlert`, Environment degraded, 이벤트 `sim.hw.psu.failed` / `sim.hw.fan.failed` / `sim.hw.temp.high` |
| 진단 명령 | `system health subsystem show` / `system health alert show` / `system node environment sensors show -node FAS8300-01` / `sim sp sensors -node FAS8300-01` / `sim sp events -node FAS8300-01` |
| 예상 출력 / 정상 기준 | 센서 State FAILED/WARNING-HIGH. 정상 기준: Environment ok, 환경 알림 없음 |
| 조치 명령 | (현장 작업 기록) `sim hw field-action -node FAS8300-01 -component PSU2 -action replace` / `... -component FAN2 -action reseat` (효과 없음) / `... -component FAN2 -action replace` |
| 위험·중단 조건 | 전원 이중화 저하 중 추가 전원 작업 금지, 온도 경고 중 부하 증가 금지. 부품 교체는 지원센터 절차에 따라 |
| 복구 확인 | `system health alert show` 에 환경 알림 없음(SP 알림만 남음), 센서 State normal, CPU Temp 정상화, 이벤트 `sim.hw.fieldaction.completed` |
| 실제 ONTAP 과의 차이 | 실제 FRU 상태/센서 목록/온도 변화는 장비별. 온도 정상화는 즉시 반영하는 단순 모델 |
| 운영 장비 확인 | 실제 PSU/팬 FRU 상태, 전원 회로/PDU, 랙 온도·공기 흐름, 지원센터 RMA 절차 |

### Lab 23. NVMEM 배터리 / DIMM ECC 경보  (`lab start 23`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | FAS8300-02 NVMEM 배터리 18%(low), FAS8300-01 DIMM-B1 정정 가능 ECC 오류 1,240건 |
| 장애 징후 | `NVMEMBatteryLowAlert`, `DIMMECCAlert`, Memory degraded |
| 진단 명령 | `system health alert show` / `system node environment sensors show -type nvmem` / `sim hw dimm` / `event log show -event *sim.hw*` |
| 예상 출력 / 정상 기준 | 정상 기준: Memory ok, 경보 없음 |
| 조치 명령 | (현장 작업 기록) `sim hw field-action -node FAS8300-02 -component NVMEM -action replace` / `... -node FAS8300-01 -component DIMM-B1 -action replace` |
| 위험·중단 조건 | **NVMEM 경보 중 노드 재부팅 금지**, DIMM 오류 급증 시 지원센터 에스컬레이션. CLI 로 해결되지 않음 |
| 복구 확인 | 하나만 조치하면 Memory 는 여전히 degraded, 둘 다 조치해야 ok |
| 실제 ONTAP 과의 차이 | DIMM 조회 명령/NVMEM 센서 이름은 미확인(학습 모델). 실제는 EMS 이벤트와 지원센터 진단이 필요 |
| 운영 장비 확인 | 실제 센서/이벤트, 배터리 충전 상태와 takeover 영향, 지원센터 케이스 |

### Lab 24. 쉘프 IOM 오프라인 + SFP 링크 다운 + SP 관리망  (`lab start 24`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | 쉘프 1.1 IOM B 오프라인(single-path), FAS8300-01 a0b SFP 수신 신호 소실로 포트 down(LIF 이동), FAS8300-01 SP 네트워크 알림(초기 상태부터) |
| 장애 징후 | `ShelfModuleOfflineAlert`, SAS-connect degraded, `PortLinkDownAlert`(SFP rx-loss), N1_cloud Is Home false, `SPLinkDownAlert` |
| 진단 명령 | `storage shelf show` / `system health alert show` / `network port show -node FAS8300-01` / `sim hw sfp -node FAS8300-01` / `network interface show -vserver NAS` / `sim sp events -node FAS8300-01` / `system service-processor network show` |
| 예상 출력 / 정상 기준 | Paths 가 SINGLE-PATH 이면 남은 경로가 끊기면 디스크 접근 불가. 정상 기준: multi-path, 포트 up, LIF 홈, SP 알림 없음 |
| 조치 명령 | `sim hw field-action -node FAS8300-02 -component IOM-B -shelf 1.1 -action reseat` / `sim hw field-action -node FAS8300-01 -component SFP -port a0b -action replace` / `network interface revert -vserver NAS -lif N1_cloud` / `system service-processor network modify ...` (Lab 2) |
| 위험·중단 조건 | single-path 상태에서 **남은 경로의 케이블/모듈 작업 금지**. SFP 교체 후 LIF 는 자동 복귀하지 않으므로 revert 필요 |
| 복구 확인 | `storage shelf show` multi-path, `network port show` up, `network interface show` Is Home true, 알림 해소 |
| 실제 ONTAP 과의 차이 | 실제는 SAS 경로(`storage disk show -path` 등)·ACP·케이블 토폴로지가 있고 이 모델은 IOM 2개만 표현. SP 알림은 실제로 CLI 만으로 풀 수 없음(Lab 2 참고) |
| 운영 장비 확인 | 실제 쉘프/IOM 상태, SAS 케이블링, 광모듈 규격/수신 전력, SP 케이블/스위치 포트 |

## F. ONTAP 업그레이드 / 패치 사전 점검

> **실제 업그레이드, 재부팅, 패치 설치를 수행하지 않습니다.** `cluster image update` 는 모의 상태 전환만 합니다.
> **버전 호환성은 판정하지 않고 `미검증` 으로 표시합니다.** 목표 버전 `9.99.1P1 (DUMMY-TARGET)` 은 학습용 더미입니다.
> 공식 문서는 `cluster image validate` 의 자동 검증 이후에도 **수동 검증이 필요**하다고 안내합니다 -- 출력에도 같은 안내를 표시합니다.
> 점검 항목/임계값은 **학습용 모델**이며 실제 `cluster image validate` 결과와 다릅니다. 실제 지원 여부와 절차는 NetApp 공식 문서/버전별 가이드/Upgrade Advisor 로 확인하세요.

### Lab 25. 사전 점검 실패 -> 차단 -> 조치 -> 승인 -> 모의 실행 -> 검증  (`lab start 25`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | SP 알림(Major)과 SnapMirror 비정상(ADMINNAS)이 동시에 존재. 호환성 3개 항목은 모두 미검증 |
| 장애 징후 | `cluster image validate` 에서 blocking FAILED (활성 Major 알림, SnapMirror 건강). `cluster image update` 는 BLOCKED |
| 진단 명령 | `cluster image show` / `cluster image package show-repository` / `sim upgrade compat` / `cluster image validate -version 9.99.1P1` |
| 예상 출력 / 정상 기준 | blocking 실패 시 "업그레이드 작업 중단". 정상 기준: blocking 0건 (경고는 수동 확인), verify 전부 PASS |
| 조치 명령 | 실패한 update 시도(차단 확인) -> SP 설정(Lab 2), SnapMirror 대상 확장+update(Lab 13) -> validate 재실행 -> `sim change approve -ticket CHG-1001 -reason test` (**compat 미검증으로 거부**) -> `... -compat-checked true` -> `cluster image update -version 9.99.1P1 -estimate-only true` -> `cluster image update -version 9.99.1P1` (확인창) -> `sim upgrade verify` |
| 위험·중단 조건 | blocking 실패 시 작업 중단. **호환성은 NetApp 문서/Upgrade Advisor/IMT 로 확인한 뒤에만 `-compat-checked true`**. 모의 실행임을 잊지 말 것 |
| 복구 확인 | `sim upgrade verify` 전부 PASS (신규 알림 없음, LIF 홈, SnapMirror healthy), `cluster image show` 에 `(MOCK)` |
| 실제 ONTAP 과의 차이 | 실제는 패키지 다운로드/검증, 롤링 takeover·giveback·재부팅, 진행률, 수동 검증 체크리스트(공식 문서)가 있음. 변경 승인(`sim change`)은 조직 절차이며 ONTAP 기능이 아님 |
| 운영 장비 확인 | 업그레이드 경로/호환성(Hardware Universe, IMT), 사전 점검 전체 항목, 백업, 유지보수 시간, 롤백 계획, 지원센터 |

### Lab 26. 사후 검증 실패 -> 롤백/에스컬레이션 판단  (`lab start 26`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | 사전 점검은 통과(경고만). 모의 업그레이드 직후 NAS01 이 홈을 이탈하고 ADMINNAS SnapMirror 가 비정상이 되도록 설정됨 |
| 장애 징후 | `sim upgrade verify` 에서 LIF 홈, SnapMirror healthy 항목 FAIL, 이벤트 `sim.upgrade.postcheck.failed` |
| 진단 명령 | `cluster image validate -version 9.99.1P1` -> `sim change approve -ticket CHG-2002 -reason test -compat-checked true` -> `cluster image update -version 9.99.1P1` -> `sim upgrade verify` -> `sim upgrade rollback-guide` |
| 예상 출력 / 정상 기준 | 가이드는 복구 가능한 항목과 원인 불명 항목을 분리하고 에스컬레이션 기준을 안내(텍스트만, 실행 없음). 정상 기준: verify 전부 PASS 또는 에스컬레이션 근거 정리 |
| 조치 명령 | `network interface revert -vserver NAS -lif NAS01` / `snapmirror update -destination-path NAS_DR:ADMINNAS_dst` (실패 시 Lab 14 의 resync) / `sim upgrade verify` |
| 위험·중단 조건 | **원인 불명 상태에서 임의 되돌리기(revert) 금지.** 서비스 영향 지속 시 지원센터 에스컬레이션. 실제 revert 가능 여부/절차는 버전별 공식 문서 |
| 복구 확인 | `sim upgrade verify` 재실행 PASS, `lab check` |
| 실제 ONTAP 과의 차이 | 실제 사후 문제는 훨씬 다양(서비스/클라이언트/프로토콜). 롤백은 시뮬레이터가 수행하지 않고 판단 가이드만 제공 |
| 운영 장비 확인 | 작업 전 스냅샷(pre-snapshot) 대비 비교, 클라이언트/애플리케이션 확인, 지원센터 접수 자료(`system node show`, `cluster image show`, 알림/이벤트, 작업 기록) |

## G. 라이선스, AutoSupport, 설정 백업

> 실제 NetApp 으로 정보를 전송하지 않고, 실제 라이선스를 발급/활성화하지 않으며, 설정 복원은 수행하지 않습니다.
> **실제 라이선스 키를 입력하지 마세요.** `system license add` 는 `DUMMY-<패키지>-NNNN` 형식만 허용하고 코드는 저장하지 않으며, 로그/이력/감사 로그에서는 `***REDACTED***` 로 마스킹됩니다.
> 조사 중 정정: AutoSupport 명령은 `system node autosupport ...` 입니다. 백업 항목은 모두 **학습용 더미 메타데이터**이며, `backup create` 도 실제 백업 파일을 만들지 않고 그 사실을 출력합니다.

### Lab 27. 라이선스 만료와 AutoSupport 전송 실패  (`lab start 27`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | SnapMirror 라이선스 만료, AutoSupport 메일 서버(mail-old.example.local) 설정 오류로 전송 실패 |
| 장애 징후 | `system license show-status` SnapMirror expired, `snapmirror update` 실패(라이선스), `system node autosupport history show` 의 transmission-failed, 이벤트 `sim.license.expired`, `sim.asup.send.failed` |
| 진단 명령 | `system license show` / `system license show-status` / `snapmirror update -destination-path NAS_DR:ADMINNAS_dst` / `system node autosupport show` / `system node autosupport history show` |
| 예상 출력 / 정상 기준 | 라이선스 만료는 기능(SnapMirror) 사용 불가로 이어짐. 정상 기준: licensed, AutoSupport Delivery OK |
| 조치 명령 | `system license add -license-code DUMMY-SnapMirror-0001` / `system node autosupport invoke -node * -type test` (실패) -> `system node autosupport modify -node * -mail-hosts mail.example.local` -> invoke 재실행 |
| 위험·중단 조건 | 실제 라이선스 키 입력 금지. 라이선스 만료 상태에서 보호 작업이 멈춘 것을 인지(복제 지연) |
| 복구 확인 | `snapmirror update` 성공, history 최신 항목 sent-successful, 출력에 "아무 곳에도 전송되지 않았습니다" 표시 |
| 실제 ONTAP 과의 차이 | 실제 라이선스는 정식 키/기간/노드 종속, AutoSupport 는 실제 전송/지원센터 수신/이력 구조가 있음 |
| 운영 장비 확인 | 라이선스 만료일/갱신 절차(영업/지원), AutoSupport 전송 방식(HTTPS/SMTP)/프록시/방화벽 |

### Lab 28. 백업 누락/오래됨 탐지와 복구 전 체크리스트  (`lab start 28`)

| 항목 | 내용 |
|---|---|
| 초기 상황 | 최근 구성 백업이 9일 전이고, 가장 최근 cluster 백업의 무결성 검사가 실패(모의) |
| 장애 징후 | `sim backup audit` FAIL(24h/72h 기준 초과, 무결성) |
| 진단 명령 | `system configuration backup show` / `sim backup audit` / `sim backup verify <백업 이름>` |
| 예상 출력 / 정상 기준 | 정상 기준: audit 전부 PASS, 복구 전 체크리스트에 FAIL 없음 (복원 절차서 확인은 항상 MANUAL) |
| 조치 명령 | `system configuration backup create -node FAS8300-01 -backup-name FAS8300.manual.lab.7z -backup-type cluster` (모의 메타데이터만 생성) / `system configuration backup delete -node FAS8300-01 -backup <손상 백업 이름>` / `sim backup restore-checklist FAS8300.manual.lab.7z` |
| 위험·중단 조건 | 손상 백업을 **유일한 백업인 채로 삭제 금지**. 복원은 시뮬레이터에서도 수행하지 않음 (체크리스트 전용) |
| 복구 확인 | `sim backup audit` 전부 PASS, 체크리스트에 FAIL 없음 |
| 실제 ONTAP 과의 차이 | 실제 백업은 파일 생성/업로드/보관 위치/스케줄이 있고 복원은 지원 절차를 따름. 기준 시간(24h/72h)은 학습용 |
| 운영 장비 확인 | 백업 스케줄, 외부 저장소 업로드, 보관 기간, 복원 절차서와 지원센터 |
