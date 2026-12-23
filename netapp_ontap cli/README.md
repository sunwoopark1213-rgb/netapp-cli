# ontap-sim — NetApp ONTAP CLI 유지보수 실습 시뮬레이터

업로드한 MobaXterm 로그(FAS8300, 2노드 클러스터)를 기반으로 만든 **연습용 가짜 장비**입니다.
실제 장비를 건드리지 않고 점검 · 디스크 할당 · 장애 대응 · 용량 증설을 반복 연습할 수 있습니다.

- 로그인: `admin` / `qwer1234`
- Python 3.9+ , **외부 패키지 없음**
- 변경 사항은 `data/cluster_state.json` 에 저장 → 껐다 켜도 이어서 실습
- 모든 세션은 `logs/session_날짜_시간.log` 에 MobaXterm 로그처럼 기록

## 1. 실행

```bash
cd ontap-sim
python main.py              # 이어서 실습
python main.py --reset      # 로그 시점의 초기 상태로 되돌리고 시작
python -m unittest -v       # 자체 테스트 (83개)
```

**Windows PowerShell 에서 압축 풀고 실행** (`&&`, `unzip` 은 PowerShell 5 에서 안 됩니다. 한 줄씩 실행)

```powershell
Expand-Archive -Path .\ontap-sim.zip -DestinationPath . -Force
cd .\ontap-sim
python main.py
```

> `main.py` 가 보이는 폴더에서 실행해야 합니다(`dir` 로 확인). `python` 이 안 되면 `py main.py`.
> 한글이 깨지면 `chcp 65001` 을 한 번 실행하세요.
> 로그인 화면에서 **Ctrl+C** 로 프로그램 종료. 셸에서 `exit` 하면 실제 시리얼 콘솔처럼 `login:` 으로 돌아갑니다.

### VS Code
1. `파일 > 폴더 열기` 로 `ontap-sim` 폴더 열기 → Python 확장 설치 권장 팝업 수락
2. `F5` → **ontap-sim 실행** (통합 터미널에서 열림. 비밀번호 입력/페이저가 터미널을 필요로 하므로 꼭 이 방식으로)
3. 초기화가 필요하면 **ontap-sim 초기화(--reset) 후 실행**
4. 테스트는 왼쪽 플라스크 아이콘(Testing) 에서 실행

## 2. 디렉터리 구조

```
ontap-sim/
├─ main.py                  # 실행 진입점 (python main.py)
├─ requirements.txt         # 비어 있음 (표준 라이브러리만 사용)
├─ README.md
├─ .vscode/                 # F5 실행 설정, 테스트 설정
├─ data/cluster_state.json  # 실습 상태 저장 파일 (자동 생성)
├─ logs/                    # 세션 로그 (자동 생성, license-code 값은 마스킹)
├─ docs/
│   ├─ COMMANDS.md          # 명령어 정리 (+ 신규 영역 A-G)
│   ├─ COMMAND_MAP.md       # 실제 ONTAP / approx / 시뮬레이터 전용 명령 지도 (자동 생성)
│   ├─ PRACTICE.md          # 실습 시나리오 0-11 + 신규 Lab 12-28 (lab start N)
│   └─ TROUBLESHOOTING.md   # 증상 -> 진단 -> 조치 -> 금지 -> 에스컬레이션
├─ ontap_sim/
│   ├─ cli.py               # 로그인 -> 셸 -> 재로그인 루프
│   ├─ auth.py              # 로그인 (admin/qwer1234, PBKDF2 해시)
│   ├─ shell.py             # 프롬프트, 약어 매칭, ? 도움말, 페이저, 모의 RBAC, 감사 로그
│   ├─ core.py              # Opt/Command 타입, @command 등록기, 표 출력 헬퍼
│   ├─ state.py             # JSON 저장/로드, 이전 상태 파일 마이그레이션, 헬스 재계산
│   ├─ seed.py / seed_ext.py# 초기 데이터 (기존 + 신규 영역 A-G 더미 데이터)
│   ├─ health.py            # 상태 -> 알림/서브시스템 계산 (조치 후 경보 해소가 일관되게 반영됨)
│   ├─ perf.py              # 성능 모의 계산 (SAMPLE DATA)
│   ├─ faults.py            # 장애 주입 카탈로그 22종
│   ├─ labs.py              # 가이드 실습 29개 (장애 주입 + 판정)
│   ├─ gen_docs.py          # COMMAND_MAP.md 생성기
│   └─ commands/            # 명령어 (파일 = 영역)
│       ├─ storage.py cluster.py network.py system.py event.py volume.py session.py debug.py   (기존)
│       ├─ dataprotect.py   #   A  snapmirror, snapshot policy, volume modify, 보존 분석
│       ├─ nas.py           #   B  cifs/nfs/export policy/dns/접속 판정
│       ├─ performance.py   #   C  qos, qos statistics, sim perf
│       ├─ security.py      #   D  계정/역할/인증서/감사/외부 인증
│       ├─ hardware.py      #   E  센서, 쉘프, SP 뷰, 현장 작업 기록
│       ├─ upgrade.py       #   F  cluster image (모의), 변경 승인, 사후 검증
│       ├─ licensing.py     #   G  라이선스, AutoSupport, 구성 백업
│       └─ lab.py           #   lab list/start/steps/hint/check
└─ tests/                   # test_shell.py (기존 24개), test_extended.py (신규 59개)
```

## 3. ONTAP 스러운 동작

| 기능 | 예 |
|---|---|
| 약어 (유일하게 구분되는 앞글자) | `st d s` = `storage disk show` |
| 옵션 약어 | `-container-t spare` |
| `?` 도움말 | `storage disk ?` , `st d show ?` |
| 디렉터리 모드 | `storage disk` → 프롬프트 `FAS8300::storage disk>` → `show` → `top` |
| 값 여러 개 | `-container-type spare\|unassigned` |
| 와일드카드 | `-disk 1.2.*` , `-event *raid*` |
| 페이저 | 스페이스=다음 페이지, 엔터=한 줄, q=종료 / `rows 0` 이면 끔 |
| 권한 | `set diag` → 프롬프트 `FAS8300::*>` (DEBUG 이벤트, `debug sim` 명령 표시) |
| 확인창 | 위험한 명령은 `Do you want to continue? {y\|n}:` / `set -confirmations off` 로 끔 |

## 4. 새 명령어 추가하기 (직접 코딩 연습)

`ontap_sim/commands/` 아래에 `@command` 데코레이터로 함수를 만들면 끝입니다.
예: `storage disk show -broken` 같은 요약 명령, `system node show`, `snapshot show` 등을 직접 추가해 보세요.

```python
# ontap_sim/commands/storage.py 에 추가
from ..core import command, Opt

@command("storage disk count", help="Count disks by container type", options=[
    Opt("owner", "Owner", "<nodename>"),
])
def disk_count(sh, o):
    counts = {}
    for d in sh.state.data["disks"]:
        if "owner" in o and d["owner"] != o["owner"]:
            continue
        counts[d["container_type"]] = counts.get(d["container_type"], 0) + 1
    for k, v in sorted(counts.items()):
        sh.write(f"{k:<12} {v}")
```

- 새 파일을 만들었다면 `commands/__init__.py` 의 import 목록에 이름을 추가
- 상태를 바꾸는 명령은 `@command(..., mutating=True)` → 실행 후 자동 저장
- 오류는 `raise CliError("command failed: ...")` → `Error: command failed: ...` 로 출력
- 표 출력은 `sh.emit(rows, header=[...], footer=...)` → 페이저가 자동 적용
- 위험 작업은 `if not sh.confirm("Warning: ..."): return`
- 이벤트 남기기: `sh.state.add_event(node, "NOTICE", "이벤트.이름", "메시지")`

## 4-A. 가이드 실습: `lab start N`

```
lab list            # 0-28
lab start 13        # 클러스터를 초기화한 뒤 실습 13 의 장애를 주입 (이전 실습 내용은 사라짐)
lab steps / lab hint / lab info
lab check           # 상태와 실행한 명령으로 판정 -> LAB 13 COMPLETE
```

- 같은 실습을 이어서 하는 동안(과정 반복)에는 상태가 유지되고, `lab start` 를 다시 실행하면 처음부터 다시 시작합니다.
- `python main.py --reset` 은 전체 초기화, `debug sim reset` 도 동일(`set diag` 필요).
- 장애 주입 목록: `set diag` -> `debug sim faults`

## 4-B. 신규 기능 (A-G)

| 영역 | 구현한 것 (모의) | 하지 않는 것 |
|---|---|---|
| A 데이터 보호 | SnapMirror 관계 3개(NAS -> NAS_DR), 정책, 전송 성공/실패(공간 부족, 공통 스냅샷 손실, 라이선스), resync, 스냅샷 정책·보존 분석 | 실제 복제, DR 전환(break/failover) |
| B NAS | SMB 공유/ACL, NFS Export Policy/규칙, DNS/AD 도달성, **SVM/LIF/라이선스/볼륨/정책 상태 기반 접속 판정** | 실제 AD/DNS/SMB/NFS 연결, NTFS/UNIX 권한, Kerberos |
| C 성능 | 노드 CPU/메모리, aggr/볼륨 IOPS·처리량·지연(**SAMPLE DATA**), QoS 상한, 24시간 샘플, 병목 후보 분석 | 실측, 자동 튜닝, `statistics` 명령군 |
| D 보안 | 계정/역할 조회·변경, 모의 RBAC, 감사 로그, 로그인 실패 집계, 인증서 만료 경고·교체, 외부 인증 상태 | 실제 인증서/키, 비밀번호·토큰 저장, 외부 인증 연동 |
| E 하드웨어 | PSU/팬/온도/NVMEM/DIMM/쉘프 IOM/SFP 경보 모델, ONTAP CLI 뷰와 SP 뷰 분리, 현장 작업 기록 | 하드웨어 제어, 부품 교체를 CLI 로 해결 |
| F 업그레이드 | 버전 조회, 사전 점검 13항목, 점검 실패 시 작업 차단, 승인 기록, 모의 실행, 사후 검증, 롤백/에스컬레이션 가이드 | 실제 업그레이드/재부팅/패치, **호환성 판정(미검증으로 표시)** |
| G 라이선스/ASUP/백업 | 라이선스 상태(DUMMY 코드만), AutoSupport 모의 이력, 백업 메타데이터·점검·검증·복구 전 체크리스트 | 실제 전송/발급, 실제 백업 파일, 설정 복원 |

**실제 ONTAP 명령과 시뮬레이터 전용 명령의 구분**: `docs/COMMAND_MAP.md` 참고 (ontap 32 / approx 54 / sim 37). `?` 도움말에서 approx 는 `[approx]`, 시뮬레이터 전용은 `[SIM-ONLY]` 로 표시됩니다. `sim ...`, `lab ...`, `debug sim ...` 은 실제 ONTAP 에 없습니다.

**상태 일관성**: 장애/조치는 (1) 관련 리소스 상태 (2) 이벤트 로그 (3) 헬스 알림/서브시스템을 함께 갱신합니다 (`health.py`). 테스트가 29개 실습과 22개 장애 주입 전후의 모순(고아 참조, 알림-서브시스템 불일치 등)을 검사합니다.

## 5. 이것만으로 유지보수가 충분한가?  (갱신)

**아니요. 기본기 연습용입니다.**

| 연습 가능 (모의) | 여전히 별도 학습 필요 |
|---|---|
| 일일 점검, 알림/이벤트 해석 | **실제 하드웨어 교체 절차** (PSU, DIMM, NVMEM, 쉘프 모듈, 케이블) -- 시뮬레이터는 "현장 작업 기록"만 |
| 디스크/RAID/용량/스냅샷 | **실제 업그레이드 수행과 호환성 판정** (Hardware Universe, IMT, Upgrade Advisor) |
| LIF·포트 장애, HA, SP 알림 | 실제 SnapMirror 설계/DR 전환/복구 훈련 |
| SnapMirror 실패 분석, 보존 정책 | NTFS/UNIX 권한, Kerberos, qtree/이름 매핑 등 실제 NAS 문제 |
| SMB/NFS 접속 진단 (LIF/AD/ACL/Export) | 실제 성능 통계와 클라이언트/네트워크 측 진단 |
| 성능 병목 후보 구분, QoS | 실제 인증서/CA/PKI, 조직 계정 정책 |
| 계정/권한/감사/인증서/외부 인증 | SAN, MetroCluster, 암호화, SnapLock, FabricPool 등 |
| 라이선스/AutoSupport/백업 점검 | 지원센터 케이스 운영, 실제 복원 |

자세한 내용은 `docs/TROUBLESHOOTING.md` 3장을 보세요.

## 6. 한계 (꼭 읽어 주세요)

- 학습용 **시뮬레이터**입니다. 출력 형식과 오류 문구는 업로드한 로그를 기준으로 맞췄지만,
  로그에 없던 명령(`disk fail`, `takeover`, `volume size`, `sp network modify` 등)의 문구와 동작은
  실제 ONTAP 과 다를 수 있습니다. **실제 장비에서는 반드시 `man` / NetApp 문서 / 지원 센터를 확인하세요.**
- 실제 ONTAP 에서는 SP 케이블 단선 알림을 CLI 로 풀 수 없습니다(물리 점검 필요). 시뮬레이터는 연습을 위해
  IP 를 설정하면 해소되도록 만들어 두었습니다.
- RAID 재구성은 즉시 끝나는 것으로 단순화했습니다.
- 신규 영역(A-G)의 모든 수치/상태는 **더미**입니다. 성능은 `SAMPLE DATA`, 백업은 학습용 메타데이터, 목표 업그레이드 버전은 `DUMMY-TARGET` 입니다.
- 이벤트 이름 중 `sim.` 으로 시작하는 것은 **학습용 이름**입니다 (실제 EMS 이벤트 카탈로그와 무관).
- 업그레이드 사전 점검 항목/임계값, 백업 기준 시간(24h/72h), 성능 지연 모델은 **학습용 모델**이며 실제 `cluster image validate` 결과나 운영 기준이 아닙니다.
- 호환성(버전/하드웨어/연동 장비)은 판정하지 않습니다 (`미검증`). 변경 승인(`sim change`)은 조직 절차를 흉내 낸 기록일 뿐입니다.
- 이번 조사에서 개별 문서로 확인하지 못한 명령은 `approx` 또는 시뮬레이터 전용으로 분류했습니다 (감사 로그 조회, DIMM 조회, 역할 관련 명령 등). 목록은 `docs/COMMAND_MAP.md`.
- `sim security run-as` 는 비밀번호 없이 역할만 바꾸는 학습 기능입니다. 실제 비밀번호/토큰/라이선스 키는 어디에도 입력하지 마세요 (license-code 는 로그에서 마스킹되지만 입력 자체를 피하세요).
- 사용하지 않는 영역(SAN, MetroCluster, 암호화, SnapLock, FabricPool, S3 등)은 구현하지 않았습니다.
