from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from demo.replayer.scenarios import Source
from demo.replayer.scheduler import load
from demo.simulator.catalog import Dataset
from demo.simulator.engine import INCIDENT_DURATION_SEC, INCIDENT_ORDER, InfiniteSimulator

T0 = datetime(2025, 1, 1, tzinfo=UTC)
NOW = datetime(2026, 7, 24, 12, 0, tzinfo=UTC)


class FakeClock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


def dataset(tmp_path: Path, name: str, *, cyclic: bool = False) -> Dataset:
    path = tmp_path / name / "system_cpu_usage.csv"
    path.parent.mkdir()
    path.write_text(
        "timestamp,value,metric,instance\n"
        "2025-01-01 00:00:00,10,cpu,node:9100\n",
        encoding="utf-8",
    )
    loaded = load([Source("metric", path.name, path, "csv", ts_column="timestamp")])
    end = T0 + timedelta(seconds=600) if cyclic else None
    return Dataset(name, name, loaded, T0, end)


def test_one_cycle_runs_normal_before_each_incident_in_fixed_order(tmp_path: Path):
    clock = FakeClock()
    messages: list[str] = []
    simulator = InfiniteSimulator(
        source_root=tmp_path / "out",
        baseline=dataset(tmp_path, "normal", cyclic=True),
        incidents={
            name: dataset(tmp_path, name)
            for name in INCIDENT_ORDER
        },
        baseline_sec=2,
        cycles=1,
        clock=clock,
        sleep=clock.sleep,
        announce=messages.append,
    )

    simulator.run()

    assert messages[0].startswith(
        f"[simulator] 시작 at_kst=2026-07-24T21:00:00+09:00 "
        f"scenarios={','.join(INCIDENT_ORDER)} ground_truth="
    )
    assert messages[-1].startswith("[simulator] 종료 status=completed completed_cycles=1")
    for index, name in enumerate(INCIDENT_ORDER, start=1):
        assert any(
            f"[simulator] baseline 시작 cycle=1 next={name}" in message
            for message in messages
        )
        assert any(
            f"[simulator] baseline 종료 cycle=1 next={name}" in message
            for message in messages
        )
        assert any(
            f"[simulator] scenario 시작 cycle=1 index={index} name={name}" in message
            for message in messages
        )
        assert any(
            f"[simulator] scenario 종료 cycle=1 index={index} name={name}" in message
            for message in messages
        )
    assert clock.now == NOW + timedelta(
        seconds=len(INCIDENT_ORDER) * (2 + INCIDENT_DURATION_SEC)
    )

    truth_path = tmp_path / "out" / ".simulator" / "ground-truth.jsonl"
    events = [
        json.loads(line)
        for line in truth_path.read_text(encoding="utf-8").splitlines()
    ]
    assert events[0]["event"] == "simulator_started"
    assert events[0]["scenarios"] == list(INCIDENT_ORDER)
    assert events[-1] == {
        "event": "simulator_stopped",
        "runId": events[0]["runId"],
        "atUtc": clock.now.isoformat().replace("+00:00", "Z"),
        "atKst": clock.now.astimezone(
            timezone(timedelta(hours=9))
        ).isoformat(),
        "status": "completed",
        "completedCycles": 1,
    }
    incident_starts = [
        event
        for event in events
        if event["event"] == "phase_started" and event["phase"] == "incident"
    ]
    assert [event["scenario"] for event in incident_starts] == list(INCIDENT_ORDER)
    assert all(
        event["plannedEndUtc"] > event["startUtc"]
        for event in incident_starts
    )
