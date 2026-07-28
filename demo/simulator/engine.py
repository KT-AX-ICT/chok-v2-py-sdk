"""normal → 등록된 장애 시나리오를 무한 순환하는 simulator 오케스트레이터."""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from demo.replayer.writer import Writer

from .catalog import INCIDENT_PREFIXES, Dataset
from .filters import keep_baseline_record
from .ground_truth import GroundTruthLog, iso8601_kst
from .playback import CyclicPlayback, Playback

INCIDENT_ORDER = tuple(INCIDENT_PREFIXES)
# 실측 첫 발화(cpu 126/139s, kill 111s, code nginx 150s·trace 270s)와
# 가장 늦은 첫 report post 끝(code 330s)을 모두 포함한다.
INCIDENT_DURATION_SEC = 330.0


class InfiniteSimulator:
    def __init__(
        self,
        *,
        source_root: Path,
        baseline: Dataset,
        incidents: dict[str, Dataset],
        baseline_sec: float = 60.0,
        cycles: int | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        sleep: Callable[[float], None] = time.sleep,
        announce: Callable[[str], None] = print,
        ground_truth: GroundTruthLog | None = None,
    ) -> None:
        if baseline_sec <= 0:
            raise ValueError("baseline_sec은 0보다 커야 한다")
        if cycles is not None and cycles <= 0:
            raise ValueError("cycles는 0보다 커야 한다")
        missing = [name for name in INCIDENT_ORDER if name not in incidents]
        if missing:
            raise ValueError(f"incident 데이터 누락: {missing}")

        self.source_root = source_root
        self.baseline = baseline
        self.incidents = incidents
        self.baseline_sec = baseline_sec
        self.cycles = cycles
        self.clock = clock
        self.sleep = sleep
        self.announce = announce
        self.ground_truth = ground_truth or GroundTruthLog(source_root)

    def run(self) -> None:
        baseline_player = CyclicPlayback(
            self.baseline,
            clock=self.clock,
            sleep=self.sleep,
            record_filter=keep_baseline_record,
        )
        target = self.clock()
        completed_cycles = 0
        status = "completed"
        self.ground_truth.simulator_started(target, INCIDENT_ORDER)
        self.announce(
            f"[simulator] 시작 at_kst={iso8601_kst(target)} "
            f"scenarios={','.join(INCIDENT_ORDER)} "
            f"ground_truth={self.ground_truth.path}"
        )

        try:
            with Writer(self.source_root) as writer:
                while self.cycles is None or completed_cycles < self.cycles:
                    cycle = completed_cycles + 1
                    for scenario_index, name in enumerate(INCIDENT_ORDER, start=1):
                        target = max(target, self.clock())
                        baseline_end = target + timedelta(seconds=self.baseline_sec)
                        baseline_phase_id = (
                            f"c{cycle:03d}-s{scenario_index:03d}-baseline"
                        )
                        self.ground_truth.phase_started(
                            phase_id=baseline_phase_id,
                            cycle=cycle,
                            scenario_index=scenario_index,
                            phase="baseline",
                            scenario="normal",
                            start=target,
                            planned_end=baseline_end,
                        )
                        self.announce(
                            f"[simulator] baseline 시작 cycle={cycle} "
                            f"next={name} start_kst={iso8601_kst(target)} "
                            f"end_kst={iso8601_kst(baseline_end)}"
                        )
                        target = baseline_player.play(
                            writer,
                            target,
                            self.baseline_sec,
                        )
                        self.ground_truth.phase_completed(
                            phase_id=baseline_phase_id,
                            cycle=cycle,
                            scenario_index=scenario_index,
                            phase="baseline",
                            scenario="normal",
                            end=target,
                        )
                        self.announce(
                            f"[simulator] baseline 종료 cycle={cycle} "
                            f"next={name} end_kst={iso8601_kst(target)}"
                        )

                        target = max(target, self.clock())
                        incident_end = target + timedelta(seconds=INCIDENT_DURATION_SEC)
                        incident_phase_id = (
                            f"c{cycle:03d}-s{scenario_index:03d}-incident"
                        )
                        self.ground_truth.phase_started(
                            phase_id=incident_phase_id,
                            cycle=cycle,
                            scenario_index=scenario_index,
                            phase="incident",
                            scenario=name,
                            start=target,
                            planned_end=incident_end,
                        )
                        self.announce(
                            f"[simulator] scenario 시작 cycle={cycle} "
                            f"index={scenario_index} name={name} "
                            f"start_kst={iso8601_kst(target)} "
                            f"end_kst={iso8601_kst(incident_end)}"
                        )
                        incident_player = Playback(
                            self.incidents[name],
                            clock=self.clock,
                            sleep=self.sleep,
                        )
                        target = incident_player.play_window(
                            writer,
                            target,
                            INCIDENT_DURATION_SEC,
                        )
                        self.ground_truth.phase_completed(
                            phase_id=incident_phase_id,
                            cycle=cycle,
                            scenario_index=scenario_index,
                            phase="incident",
                            scenario=name,
                            end=target,
                        )
                        self.announce(
                            f"[simulator] scenario 종료 cycle={cycle} "
                            f"index={scenario_index} name={name} "
                            f"end_kst={iso8601_kst(target)}"
                        )
                    completed_cycles += 1
        except BaseException as exc:
            status = "interrupted" if isinstance(exc, KeyboardInterrupt) else "failed"
            raise
        finally:
            stopped_at = self.clock()
            self.ground_truth.simulator_stopped(
                at=stopped_at,
                status=status,
                completed_cycles=completed_cycles,
            )
            self.announce(
                f"[simulator] 종료 status={status} completed_cycles={completed_cycles} "
                f"at_kst={iso8601_kst(stopped_at)}"
            )
