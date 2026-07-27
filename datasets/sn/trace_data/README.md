# trace_data — 트레이스

시나리오별 분산 트레이스 스팬. 리플레이어가 이걸 읽어 `var/trace/<service>.jsonl` 로 재생한다.

커밋된 시나리오는 MVP(v0) 3종이다:

| 버전 | 시나리오 | 디렉터리 |
|---|---|---|
| v0 | cpu | `Perf_CPU_Contention_*` |
| v0 | kill_media | `Svc_Kill_Media_*` |
| v0 | code_media | `Code_Stop_MediaService_*` |

v1 로 리플레이어에 추가된 아래 2종은 로컬 `datasets/sn` 에는 있으나, git 커밋 여부(LFS 포함)는 별도
확정 사항이다 — 현재 미커밋:

| 버전 | 시나리오 | 디렉터리 |
|---|---|---|
| v1 | code_text | `Code_Stop_TextService_*` |
| v1 | code_user | `Code_Stop_UserService_*` |

나머지 8종은 커밋하지 않는다 (`trace_data/` 전체 35MB).

전체 구성과 받는 방법은 [../README.md](../README.md), 배치 결정은
[ADR-004](../../../docs/decisions/ADR-004-replayer-data-layout.md) 참조.
