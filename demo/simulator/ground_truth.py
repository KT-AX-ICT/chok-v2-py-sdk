"""Simulator 실행 구간을 RCA 결과와 대조하기 위한 정답 타임라인."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

KST = timezone(timedelta(hours=9), name="KST")


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def iso8601_utc(value: datetime) -> str:
    return _aware(value).astimezone(UTC).isoformat().replace("+00:00", "Z")


def iso8601_kst(value: datetime) -> str:
    return _aware(value).astimezone(KST).isoformat()


class GroundTruthLog:
    """관측 데이터와 분리된 JSONL sidecar.

    report의 ``detectedAt``(= bundle ``triggerTime``)을 phase 구간과 대조한다.
    phase가 완료되기 전에 중단되면 ``phase_completed``가 없으므로 불완전 실행도 구분된다.
    """

    def __init__(self, source_root: Path, run_id: str | None = None) -> None:
        self.path = source_root / ".simulator" / "ground-truth.jsonl"
        self.run_id = run_id or uuid4().hex

    def append(self, event: str, **fields: object) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"event": event, "runId": self.run_id, **fields}
        with self.path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
            stream.write("\n")

    def simulator_started(self, at: datetime, scenarios: tuple[str, ...]) -> None:
        self.append(
            "simulator_started",
            atUtc=iso8601_utc(at),
            atKst=iso8601_kst(at),
            scenarios=list(scenarios),
        )

    def phase_started(
        self,
        *,
        phase_id: str,
        cycle: int,
        scenario_index: int,
        phase: str,
        scenario: str,
        start: datetime,
        planned_end: datetime,
    ) -> None:
        self.append(
            "phase_started",
            phaseId=phase_id,
            cycle=cycle,
            scenarioIndex=scenario_index,
            phase=phase,
            scenario=scenario,
            startUtc=iso8601_utc(start),
            startKst=iso8601_kst(start),
            plannedEndUtc=iso8601_utc(planned_end),
            plannedEndKst=iso8601_kst(planned_end),
        )

    def phase_completed(
        self,
        *,
        phase_id: str,
        cycle: int,
        scenario_index: int,
        phase: str,
        scenario: str,
        end: datetime,
    ) -> None:
        self.append(
            "phase_completed",
            phaseId=phase_id,
            cycle=cycle,
            scenarioIndex=scenario_index,
            phase=phase,
            scenario=scenario,
            endUtc=iso8601_utc(end),
            endKst=iso8601_kst(end),
        )

    def simulator_stopped(
        self,
        *,
        at: datetime,
        status: str,
        completed_cycles: int,
    ) -> None:
        self.append(
            "simulator_stopped",
            atUtc=iso8601_utc(at),
            atKst=iso8601_kst(at),
            status=status,
            completedCycles=completed_cycles,
        )
