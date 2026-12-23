# 트러블슈팅 가이드 (증상 → 진단 → 조치 → 금지 → 에스컬레이션)

## 0. 기본 원칙

1. **읽기 → 원인 파악 → 변경 → 검증** 순서. 변경 명령은 `show` 로 현재 상태를 먼저 기록한 뒤 실행.
2. 변경 명령은 **약어 대신 풀네임**으로 입력 (오타/약어 충돌 방지).
3. 원인이 불분명하면 변경하지 말고 `event log show -severity alert|error` 와 `system health alert show` 부터.
4. 되돌릴 수 없는 작업(스냅샷 삭제, 디스크 fail, HA 해제, takeover)은 **담당자 확인 → 승인 → 실행** 순서.
5. 모든 작업은 `history` 와 `logs/` 의 세션 로그로 남긴다.

## 1. 증상별 가이드

### 1-1. `SPLinkDownAlert` / Service-Processor degraded / `sp.dhcp.failure`
| 단계 | 내용 |
|---|---|
| 진단 | `system health alert show`, `system service-processor network show`, `event log show -event *sp.*` |
| 흔한 원인 | Wrench 포트 케이블 단선, 스위치 포트 문제, SP IP 미설정(DHCP 실패) |
| 조치 | 케이블/스위치 포트 점검 → `system service-processor network modify -node N -address-family IPv4 -dhcp none -ip-address .. -netmask .. -gateway ..` → 알림 해소 확인 |
| 금지 | 원인 확인 없이 노드 재부팅 |
| 에스컬레이션 | 케이블/설정이 정상인데 알림이 지속되면 지원센터 |

### 1-2. 미할당 디스크 / `diskown.AutoAssign.MultipleOwners` / `unowned.disk.reminder`
| 단계 | 내용 |
|---|---|
| 진단 | `storage disk show -container-type unassigned`, `event log show -event *0d.02.1*` (이벤트에서는 디스크가 `0d.02.1` 형식) |
| 원인 | 새 디스크 장착 후 소유자 미지정, 같은 루프에 소유자가 다른 디스크가 섞임 |
| 조치 | `storage disk assign -disk X -owner 노드` → `storage disk show` 로 spare 확인 |
| 금지 | 소유자 있는 디스크를 `-force` 로 다른 노드에 재할당 (원인/영향 확인 전) |

### 1-3. 디스크 장애 / RAID `degraded` / `broken`
| 단계 | 내용 |
|---|---|
| 진단 | `storage aggregate show` (RAID Status), `storage disk show -broken`, `storage disk show -container-type spare`, `event log show -event *raid*` |
| 판단 | spare 가 있으면 자동 재구성 → `raid_dp, normal` 복귀 확인. spare 가 없으면 `degraded` 유지 = **긴급** |
| 조치 | 교체 디스크 확보(지원센터 RMA) → 장착 후 `unassigned` 로 인식되면 `storage disk assign` → 재구성 확인 |
| 금지 | degraded 상태에서 추가 디스크를 임의로 fail / 정상 디스크 오인 교체 |
| 에스컬레이션 | broken 디스크 발생 시 시리얼/이벤트/`aggregate show` 를 첨부해 파트 교체 요청 |

### 1-4. Aggregate 사용률 높음 (aggr0 95%, aggr2 90% 등)
| 단계 | 내용 |
|---|---|
| 진단 | `storage aggregate show`, `volume show -aggregate X`, `df -g` |
| 원인 | 볼륨 증가, 스냅샷 누적, 루트 aggr 에 불필요한 데이터 |
| 조치 | 불필요 데이터/스냅샷 정리(담당자 확인) → `storage aggregate add-disks -aggregate X -diskcount N` (같은 노드 spare 필요) |
| 주의 | **95% 이상은 상급자/운영팀에 즉시 보고.** 루트 aggr 가 꽉 차면 노드 장애로 이어질 수 있음 |

### 1-5. 볼륨 가득 참 (CATANAS 96% 등)
| 단계 | 내용 |
|---|---|
| 진단 | `volume show -volume X`, `df -g`, `volume snapshot show -volume X` |
| 조치 1 | 스냅샷 영역 문제면 오래된 스냅샷 정리: `volume snapshot delete ...` (삭제 전 백업/DR 의존성 확인) |
| 조치 2 | 활성 영역이 문제면 `volume size -vserver V -volume X -new-size +500g` (aggr 여유 필요) |
| 오류 해석 | `smaller than used space` = 사용량보다 작게 축소 불가 / `Not enough free space in aggregate` = aggr 여유 부족 → 먼저 aggr 확장 |

### 1-6. LIF `Is Home = false` 또는 `up/down`
| 단계 | 내용 |
|---|---|
| 진단 | `network interface show`, `network port show`, `storage failover show`, `event log show -event *vifmgr*` |
| 원인 구분 | ① 포트 링크 다운 → 1-7 ② takeover 상태(`In takeover`) → giveback 이후 복귀 ③ 과거에 이동한 채 방치 |
| 조치 | **원인 해결 후** `network interface revert -vserver V -lif L` |
| 금지 | 홈 포트가 down 인 채로 revert 시도(시뮬레이터도 거부함) |

### 1-7. 포트 링크 다운 (`netif.linkDown`, `PortLinkDownAlert`)
| 단계 | 내용 |
|---|---|
| 진단 | `network port show`, `system health alert show`, `event log show -event *netif*`, `network interface show` |
| 영향 (시뮬레이터 기준) | 데이터 포트: LIF 가 파트너 노드로 이동(서비스는 유지, Is Home false). **클러스터 포트: LIF 가 이동하지 않고 `up/down`**, Switch-Health degraded. 실제 장비의 failover 동작은 설정(failover policy/group)에 따라 다를 수 있음 |
| 조치 | 케이블/SFP/스위치 포트 점검 → 링크 복구 확인(`network port show`) → `network interface revert` |

### 1-8. HA `Possible = false` / `HA not configured`
| 단계 | 내용 |
|---|---|
| 진단 | `storage failover show`, `cluster ha show`, `system node show`, `event log show -event *cf.*` |
| 원인 | HA 설정 해제/누락, 인터커넥트 문제, 파트너 노드 다운 |
| 조치 | 설정 누락이면 `cluster ha modify -configured true` → `storage failover show` 에서 Possible `true` 확인 |
| 금지 | 원인 파악 전 HA 해제/takeover. 지원센터 지시 없이 `cluster ha modify -configured false` |

### 1-9. takeover 후 giveback 이 안 됨 / 노드 Health `false`
| 단계 | 내용 |
|---|---|
| 진단 | `storage failover show` (State Description), `system node show`, `network interface show` |
| 조치 | 점검 작업이 끝났는지 확인 → `storage failover giveback -ofnode N` → LIF 홈 복귀 확인 |
| 금지 | giveback 전에 aggregate/volume 을 수동으로 online 시도 |

### 1-10. 로그인 실패 반복 (`security.invalid.login`)
| 단계 | 내용 |
|---|---|
| 진단 | `event log show -severity alert -event *invalid.login*` — 시각, 사용자명, 접속 방식(console/ssh) 확인 |
| 조치 | 본인 오타인지, 외부 시도인지 구분 → 반복/외부면 보안 담당자에게 보고, 계정/비밀번호 정책 점검 |

## 2. 지원센터(에스컬레이션) 전에 모을 것

```
system node show                                # 모델, 시리얼, 업타임
version                                         # 버전
system health alert show                        # 알림 전문
system health subsystem show
event log show -severity alert|error            # 발생 시각 전후
storage aggregate show / storage disk show -broken / network port show   # 해당 증상 관련
history                                         # 지금까지 내가 입력한 명령
```

- 발생 시각, 최초 인지 시각, 이미 수행한 조치, 영향 범위(어떤 볼륨/서비스)를 함께 기록
- 실제 장비는 AutoSupport / Active IQ 로 지원센터에 정보가 자동 전송되는 경우가 많으므로, 케이스 번호와 연결해 보강

### 1-11. SnapMirror 전송 실패 / Healthy false / Lag 증가  (Lab 12-14, 27)

| 단계 | 내용 |
|---|---|
| 진단 | `snapmirror show`, `snapmirror show -instance -destination-path <dst>` (Unhealthy Reason, Last Transfer Error), `event log show -event *snapmirror*`, `volume show -vserver <DR SVM> -volume <dst>`, `system license show-status` |
| 원인 구분 | ① 대상 공간 부족 -> 대상 볼륨/aggr 여유 확인 ② 공통 스냅샷 없음 -> resync 필요 ③ SnapMirror 라이선스 만료 -> 기능 사용 불가 |
| 조치 | ① `volume size` 로 대상 확장(aggr 여유 확인) 후 `snapmirror update` ② `snapmirror resync` (**확인창, 대상 데이터 손실 가능**) ③ 라이선스 갱신(시뮬레이터는 DUMMY- 코드만) |
| 금지 | 원인 확인 없는 update 반복, SnapMirror 소유 스냅샷 삭제(시뮬레이터도 거부), resync 영향 확인 없이 실행, DR 전환/break 를 "복구"로 오인 |
| 에스컬레이션 | resync 후에도 실패, 대상에 소스에 없는 중요한 데이터가 있음, DR 서비스 중인 관계 |

### 1-12. SMB/NFS 접근 실패  (Lab 15-17)

| 단계 | 내용 |
|---|---|
| 진단 | `sim nas test-access ...` 의 **첫 FAIL 항목**이 원인 계층: SVM -> LIF -> 라이선스 -> CIFS 서버/AD -> 공유/볼륨 -> ACL / NFS: 서버 -> 볼륨 -> Export Policy -> 규칙 매칭 -> 접근 권한 |
| LIF 계층 | `network interface show -vserver NAS` (admin/oper), `network port show` -> 관리상 down 이면 `network interface modify -status-admin up`, 포트 문제면 Lab 8/24 |
| Export 계층 | `vserver export-policy rule show -policyname <p>`, `vserver export-policy check-access ...` -> `rule modify -clientmatch` |
| ACL 계층 | `vserver cifs share access-control show -share <s>` -> 필요한 그룹에 최소 권한 부여 |
| 금지 | 과도한 허용(0.0.0.0/0, Everyone Full_Control), 원인 계층 확인 없이 SVM/LIF 재설정 |
| 에스컬레이션 | 모든 계층이 정상인데 클라이언트만 실패(네트워크/클라이언트 측), NTFS/UNIX 권한 이슈(시뮬레이터 범위 밖) |

### 1-13. AD(도메인) 연결 실패  (Lab 17, 21)

| 단계 | 내용 |
|---|---|
| 진단 | `vserver cifs show` (AD Status), `vserver services name-service dns show`, `vserver cifs domain discovered-servers show`, `sim security ext-auth show` |
| 원인 | DNS 서버 설정이 DC 를 가리키지 않음/응답 없음. 같은 원인이 SMB 와 도메인 계정 로그인에 동시에 영향 |
| 조치 | 올바른 DNS/DC 로 `vserver services name-service dns modify` 후 `sim nas test-access`, `sim security run-as <도메인 계정>` 재확인 |
| 금지 | 변경 전 현재 DNS 값 기록 없이 수정, 원인 확인 없이 CIFS 서버 재생성(실제 장비에서 컴퓨터 계정 문제 유발) |
| 에스컬레이션 | DNS 는 정상인데 실패(시간 동기화, Kerberos, 방화벽, 컴퓨터 계정) -> AD 관리자/지원센터 |

### 1-14. 성능 저하 / 지연시간 증가  (Lab 18-19)  ※ 수치는 SAMPLE DATA

| 단계 | 내용 |
|---|---|
| 진단 | `sim perf summary`(노드 CPU/aggr/볼륨), `sim perf analyze <vol>`(관찰 사실 + 병목 후보 + 추가 점검 항목), `qos policy-group show`, `qos statistics volume latency show`, `sim perf history <vol>` |
| 구분 | THROTTLED/QoS 대기 -> QoS 제한 후보 / 노드 CPU 높음 -> 노드 포화 후보 / aggr 사용률 높음 -> 디스크 포화 후보. **후보일 뿐 원인 확정이 아님** |
| 조치 | QoS 상한이 원인 후보면 상한 조정(`qos policy-group modify`), 폭주 워크로드가 후보면 영향 검토 후 QoS 로 제한 |
| 금지 | 근거 없이 원인 단정, 영향 검토 없는 QoS 무제한 해제/강한 제한, 피크 시간대 변경 |
| 에스컬레이션 | 노드/aggr 포화가 지속되는데 폭주 워크로드가 없음, 실제 통계(statistics)로 확인 필요(시뮬레이터 범위 밖) |

### 1-15. 계정 잠김 / 로그인 실패 반복 / 권한 부족  (Lab 20)

| 단계 | 내용 |
|---|---|
| 진단 | `security login show` (Locked), `sim security failed-logins`(사용자/클라이언트별 횟수), `sim security audit show -result denied`, `security login role show` |
| 구분 | 외부 IP 의 반복 시도 -> 보안 이슈 / 내부 오타 -> 잠금 해제 / `insufficient privileges` -> 역할 범위 문제 |
| 조치 | 보안 담당 확인 후 `security login unlock -username <u>`, 필요한 최소 권한으로만 `security login modify -role` |
| 금지 | 권한 부족을 admin 역할 부여로 해결, 외부 시도 확인 전 잠금 해제 |
| 에스컬레이션 | 외부 IP 반복 시도/성공 로그인 의심 -> 보안팀 즉시 |

### 1-16. 인증서 만료 경고  (Lab 21)

| 단계 | 내용 |
|---|---|
| 진단 | `security certificate show`(만료일, 남은 일수, Active), `system health alert show` |
| 조치 | 새 인증서 생성 -> **활성화(`security ssl modify`)** -> 동작 확인 -> 이전 인증서 삭제 |
| 금지 | 활성 인증서 삭제, 새 인증서 검증 전 교체, 클라이언트 신뢰 저장소 확인 없이 교체 |
| 에스컬레이션 | CA 서명 인증서가 필요한 경우(조직 PKI 절차) |
| 한계 | 시뮬레이터는 실제 인증서/키를 만들지 않음 |

### 1-17. 하드웨어 경보 (PSU/팬/온도/NVMEM/DIMM/쉘프/SFP)  (Lab 22-24)

| 단계 | 내용 |
|---|---|
| ONTAP CLI | `system health subsystem show`, `system health alert show`, `system node environment sensors show`, `storage shelf show`, `network port show` |
| SP/BMC(모사) | `sim sp sensors -node N`, `sim sp events -node N` -- 실제로는 SP 에 접속해 확인 |
| 구분 | 전원 이중화 저하(PSU) / 냉각(팬, 온도) / 메모리(NVMEM, DIMM ECC) / 경로 이중화(IOM single-path) / 링크(SFP, 케이블) |
| 조치 | **물리 조치는 현장/지원센터 절차**. 시뮬레이터에서는 `sim hw field-action` 으로 현장 작업 결과를 기록해 경보 해소를 학습 |
| 금지 | NVMEM 경보 중 재부팅, single-path 상태에서 남은 경로 작업, 전원 이중화 저하 중 추가 전원 작업, 온도 경고 중 부하 증가, CLI 로 부품 문제가 해결된다고 가정 |
| 에스컬레이션 | PSU/팬/NVMEM/DIMM/IOM 교체 필요, 온도 경고 지속 -> 지원센터 RMA (시리얼/센서/이벤트 첨부) |
| 한계 | 실제 FAS8300 센서/FRU 명령은 모델·버전별로 다름 (일반 학습 모델) |

### 1-18. 업그레이드 사전 점검 실패 / 사후 검증 실패  (Lab 25-26)

| 단계 | 내용 |
|---|---|
| 사전 점검 | `cluster image validate -version <v>` -> blocking FAILED 항목을 먼저 해결 (Major 알림, HA, RAID, SnapMirror, takeover 상태) |
| 호환성 | **미검증으로 표시됨.** NetApp Hardware Universe / Upgrade Advisor / IMT / 업그레이드 경로 문서로 확인한 사람이 승인 기록에 `-compat-checked true` |
| 중단 조건 | blocking 실패 1건이라도 있으면 작업 중단. 호환성 미확인이면 승인 금지 |
| 사후 | `sim upgrade verify` 로 신규 알림, LIF 홈, SnapMirror, HA 비교 -> 복구 가능한 항목은 개별 조치, 원인 불명이면 에스컬레이션 |
| 금지 | 사전 점검 무시, 원인 불명 상태에서 임의 revert, 시뮬레이터 결과를 호환성 근거로 사용 |
| 에스컬레이션 | `sim upgrade rollback-guide` 의 첨부 자료(`system node show`, `cluster image show`, 알림/이벤트, 작업 기록) 준비 후 지원센터 |

### 1-19. 라이선스 만료 / AutoSupport 전송 실패  (Lab 27)

| 단계 | 내용 |
|---|---|
| 진단 | `system license show-status`, `system node autosupport show`, `system node autosupport history show`, `event log show -event *asup*` |
| 영향 | 라이선스 만료 -> 해당 기능(SnapMirror 등) 동작 실패. AutoSupport 실패 -> 지원센터 자동 수집 누락 |
| 조치 | 정식 절차로 라이선스 갱신(시뮬레이터는 `DUMMY-` 만). AutoSupport 는 mail-hosts/transport/활성화 상태 점검 후 `invoke` 로 테스트 |
| 금지 | **실제 라이선스 키를 시뮬레이터/티켓/채팅에 입력·공유**, 실패 원인 확인 없이 AutoSupport 비활성화 |
| 에스컬레이션 | 설정이 정상인데 전송 실패(방화벽/프록시/네트워크) |

### 1-20. 구성 백업 누락 / 오래됨 / 손상  (Lab 28)

| 단계 | 내용 |
|---|---|
| 진단 | `system configuration backup show`, `sim backup audit`, `sim backup verify <이름>` |
| 조치 | 새 백업 생성(시뮬레이터는 **모의 메타데이터만**) -> 무결성 확인 -> 손상 백업 정리 -> `sim backup restore-checklist` |
| 금지 | 유일한 백업인 채로 손상 백업 삭제, 복원 절차서 확인 없이 복원 |
| 에스컬레이션 | 복원이 필요한 상황(지원센터 지침 필수) |
| 한계 | 시뮬레이터는 복원을 수행하지 않음 |

## 3. 이 시뮬레이터가 다루지 않는 것 / 단순화한 것

| 영역 | 설명 |
|---|---|
| 실제 하드웨어 교체 | 시뮬레이터는 `sim hw field-action` 으로 **현장 작업 결과를 기록**할 뿐, 교체 절차 자체를 구현하지 않음 |
| 실제 업그레이드/패치 | 모의 상태 전환만. 호환성 판정 안 함(미검증). 점검 항목/임계값은 학습용 |
| 실제 복제/DR | 모의 전송. break/failover/DR 전환 미구현, 복제 데이터 없음 |
| 실제 NAS 연동 | AD/DNS/SMB/NFS 연결 없음. NTFS/UNIX 권한, Kerberos, 이름 매핑, qtree 정책 미구현 |
| 실제 성능 측정 | 더미 샘플. `statistics` 명령군 미구현. 자동 튜닝 없음 |
| 실제 인증/인증서 | 비밀번호/토큰 미저장, 실제 인증서 미생성, 외부 인증 연동 없음(모의 상태) |
| AutoSupport/라이선스/백업 | 전송·발급·실제 백업 파일 생성 없음 (모의 메타데이터) |
| SAN(iSCSI/FC), MetroCluster, S3, 암호화(NVE/NSE), SnapLock, FabricPool 등 | 미구현 |
| 실제 출력 차이 | 로그에 없던 명령의 출력/오류 문구는 근사 (`docs/COMMAND_MAP.md` 의 approx/sim 구분 참고) |
