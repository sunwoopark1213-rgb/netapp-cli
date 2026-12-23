# NetApp ONTAP CLI 실습 시뮬레이터

**Python 3.9+ · 표준 라이브러리 · FAS8300 2노드**　·　[상세 설명서](netapp_ontap%20cli/README.md)　·　[실습 폴더](netapp_ontap%20cli/)

가상 스토리지의 일일 점검을 맡아 **경고가 발생한 위치와 서비스에 미치는 영향**을 조사합니다. 디스크 할당부터 HA 복구, 용량 증설까지 같은 환경에서 반복할 수 있습니다.

## 빠른 시작

Windows에서 저장소를 내려받고 최상위 폴더에서 PowerShell을 엽니다. Python이 설치되어 있다면 아래 명령을 한 줄씩 실행하세요.

```powershell
cd "netapp_ontap cli"
python main.py
```

[실습용 로그인 정보](netapp_ontap%20cli/README.md)를 사용합니다. 셸에서 `exit`를 입력하면 로그인 화면으로 돌아가며, 그 화면에서 **Ctrl+C**를 누르면 종료됩니다.

## 첫 실습 · 일일 점검에서 이상 징후 6개 찾기

> [!WARNING]
> `lab start N`과 `python main.py --reset`은 가상 클러스터를 초기화합니다. 이전 상태를 이어가려면 일반 실행 후 `lab status`부터 확인하세요.

처음 시작할 때는 로그인 후 아래 명령을 입력합니다.

```text
lab list
lab start 0
lab steps
```

먼저 세 가지 출력을 비교해 보세요. 이상이 보이면 **대상 노드, 관찰한 값, 다음에 확인할 항목**을 기록합니다.

| 시뮬레이터 명령 | 확인할 내용 |
| --- | --- |
| `system health alert show` | 경고가 발생한 구성 요소 |
| `storage failover show` | 노드별 HA 파트너와 인계 가능 여부 |
| `storage aggregate show` | Aggregate의 상태와 용량 |

[일일 점검 전체 순서](netapp_ontap%20cli/docs/PRACTICE.md)를 따라 디스크와 네트워크까지 조사한 뒤 `lab check`로 확인합니다. 막히면 `lab hint`, 정상 기준과 작업 중단 조건은 `lab info`를 사용하세요.

## 실습 기록과 복습

| 찾는 내용 | 위치 |
| --- | --- |
| 재실행 시 불러오는 상태 | `data/cluster_state.json` |
| 입력과 출력을 다시 볼 세션 기록 | `logs/` |
| 지원 명령과 사용법 | [명령어 목록](netapp_ontap%20cli/docs/COMMANDS.md) · [명령어 맵](netapp_ontap%20cli/docs/COMMAND_MAP.md) |
| 예상과 다른 결과가 나올 때 | [문제 해결](netapp_ontap%20cli/docs/TROUBLESHOOTING.md) |

위 명령은 가상 장비에서 연습하는 용도입니다. 운영 스토리지에서는 장비 버전과 작업 절차를 별도로 확인하세요.

---

**실습 시리즈**　 [Nutanix CLI](https://github.com/sunwoopark1213-rgb/nutanix-cli) · **ONTAP CLI** · [PHP2Shell](https://github.com/sunwoopark1213-rgb/PHP2shell-cli) · [인프라 현장 작업](https://github.com/sunwoopark1213-rgb/infra-NOP-cli)
