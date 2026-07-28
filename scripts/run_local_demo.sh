
set -uo pipefail
cd "$(dirname "$0")/.."
mkdir -p /tmp/rca_scenario_logs

GRACE_AFTER_BUNDLE_SEC=60
POST_WAIT_BUFFER_SEC=240

# 시나리오 1개를 재생 + 수집. 재귀 호출 대신 함수로 둬서, 바깥 루프가 이 함수를
# 백그라운드 서브셸로 띄우고 PID 로 직접 감시·종료할 수 있게 한다.
run_one_scenario() {
  local scenario="$1"
  local duration="${2:-}"
  local replay_pid="" collect_pid=""

  cleanup() {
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
}

for s in code_media code_text code_user; do
  LOG="/tmp/rca_scenario_logs/${s}.log"
  echo "===== [$s] 시작 $(date '+%H:%M:%S') ====="
  ( run_one_scenario "$s" ) > "$LOG" 2>&1 &
  pid=$!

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

  echo "===== [$s] 종료 $(date '+%H:%M:%S') ====="
  echo "--- [$s] 트리거/전송 요약 ---"
  grep -E "트리거 발화|번들 전송" "$LOG" || echo "(트리거/전송 로그 없음)"
done
echo "ALL_DONE"
