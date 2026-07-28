
set -uo pipefail
cd "$(dirname "$0")/.."
mkdir -p /tmp/rca_scenario_logs

if [[ -z "${VIRTUAL_ENV:-}" ]]; then
  if [[ -f ".venv/bin/activate" ]]; then
    source .venv/bin/activate
  else
    echo "[run_local_demo] .venv가 없습니다 — 먼저 'uv sync' 를 실행하세요" >&2
    exit 1
  fi
fi

GRACE_AFTER_BUNDLE_SEC=60
POST_WAIT_BUFFER_SEC=240

# 이전 실행을 Ctrl+C 등으로 중간에 멈췄을 때 안 죽고 남은 tail -f 뷰어가 있으면
# 정리한다 — 안 그러면 재실행할 때마다 뷰어가 하나씩 쌓여서 같은 로그 줄이
# 여러 번 찍히는 것처럼 보인다 (실제로 이벤트가 중복 발생하는 게 아님).
pkill -f "tail -f -n \+1 /tmp/rca_scenario_logs/" 2>/dev/null || true

pid=""
tail_pid=""
cleanup_all() {
  trap - EXIT INT TERM
  [[ -n "$tail_pid" ]] && kill "$tail_pid" 2>/dev/null || true
  [[ -n "$pid" ]] && kill -TERM "$pid" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup_all EXIT INT TERM

# 시나리오 1개를 재생 + 수집. 재귀 호출 대신 함수로 둬서, 바깥 루프가 이 함수를
# 백그라운드 서브셸로 띄우고 PID 로 직접 감시·종료할 수 있게 한다.
run_one_scenario() {
  local scenario="$1"
  local duration="${2:-}"
  local replay_pid="" collect_pid=""

  cleanup() {
    # 이 트랩이 한 번이라도 돌면 즉시 해제한다 — 안 그러면 함수가 정상 반환된 뒤
    # (local 스코프가 사라진 뒤) EXIT 트랩이 한 번 더 발동해 collect_pid/replay_pid
    # 참조에서 set -u 로 인해 "unbound variable" 로 죽으면서 아래 kill 이 실행되지
    # 않고 rca-collect 가 안 죽은 채 다음 시나리오로 넘어갈 수 있다.
    trap - EXIT INT TERM
    [[ -n "$collect_pid" ]] && kill -TERM "$collect_pid" 2>/dev/null || true
    [[ -n "$replay_pid" ]] && kill -TERM "$replay_pid" 2>/dev/null || true
    wait 2>/dev/null || true
  }
  trap cleanup EXIT INT TERM

  if [[ -n "$duration" ]]; then
    echo "[run_local_demo] 리플레이어 시작: $scenario ${duration}초"
    python -m demo.replayer "$scenario" --reset --duration "$duration" &
  else
    echo "[run_local_demo] 리플레이어 시작: $scenario (끝까지)"
    python -m demo.replayer "$scenario" --reset &
  fi
  replay_pid=$!

  sleep 2

  echo "[run_local_demo] rca-collect 시작"
  rca-collect &
  collect_pid=$!

  wait "$replay_pid"
  echo "[run_local_demo] 리플레이어 종료됨 — rca-collect 는 계속 돕니다."
  wait "$collect_pid"

  # 정상 종료 경로 — 트랩이 local 스코프 밖에서 재발동하지 않도록 여기서도 해제.
  trap - EXIT INT TERM
}

for s in code_media code_text code_user; do
  LOG="/tmp/rca_scenario_logs/${s}.log"
  : > "$LOG"
  echo "===== [$s] 시작 $(date '+%H:%M:%S') ====="
  ( run_one_scenario "$s" ) > "$LOG" 2>&1 &
  pid=$!

  # 감지/제어 로직은 그대로 전체 $LOG 를 grep 하고, 터미널에는 트리거/번들 줄만
  # 실시간으로 흘려준다 (파싱 실패 warning 등 잡음 제외). --line-buffered 없으면
  # grep 이 출력을 버퍼링해서 끝에 한번에 몰아서 찍는다.
  tail -f -n +1 "$LOG" | grep --line-buffered -E "트리거 발화|번들 전송" &
  tail_pid=$!

  bundle_seen=0
  grace_deadline=0
  while kill -0 "$pid" 2>/dev/null; do
    if [ "$bundle_seen" -eq 0 ] && grep -q "번들 전송 완료" "$LOG" 2>/dev/null; then
      bundle_seen=1
      grace_deadline=$(( $(date +%s) + GRACE_AFTER_BUNDLE_SEC ))
      echo "[$s] 첫 번들 전송 감지 — ${GRACE_AFTER_BUNDLE_SEC}초 더 지켜보고 다음으로 넘어감"
    fi

    if [ "$bundle_seen" -eq 1 ] && [ "$(date +%s)" -ge "$grace_deadline" ]; then
      echo "[$s] grace 종료 — 나머지 재생 구간 스킵"
      break
    fi

    if grep -q "리플레이어 종료됨" "$LOG" 2>/dev/null; then
      if [ "$bundle_seen" -eq 0 ]; then
        echo "[$s] 트리거 없이 재생 종료 — 안전망 대기 ${POST_WAIT_BUFFER_SEC}초"
        sleep "$POST_WAIT_BUFFER_SEC"
      fi
      break
    fi

    sleep 5
  done

  if kill -0 "$pid" 2>/dev/null; then
    kill -INT "$pid" 2>/dev/null || true
    sleep 3
    kill -TERM "$pid" 2>/dev/null || true
  fi
  wait "$pid" 2>/dev/null || true
  kill "$tail_pid" 2>/dev/null || true
  wait "$tail_pid" 2>/dev/null || true

  echo "===== [$s] 종료 $(date '+%H:%M:%S') ====="
done
echo "ALL_DONE"
