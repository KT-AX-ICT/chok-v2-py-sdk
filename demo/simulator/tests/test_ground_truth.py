from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from demo.simulator.ground_truth import GroundTruthLog


def test_ground_truth_records_closed_phase_for_report_matching(tmp_path):
    start = datetime(2026, 7, 28, 10, 0, tzinfo=UTC)
    end = start + timedelta(seconds=330)
    truth = GroundTruthLog(tmp_path, run_id="run-1")

    truth.phase_started(
        phase_id="c001-s001-incident",
        cycle=1,
        scenario_index=1,
        phase="incident",
        scenario="code_text",
        start=start,
        planned_end=end,
    )
    truth.phase_completed(
        phase_id="c001-s001-incident",
        cycle=1,
        scenario_index=1,
        phase="incident",
        scenario="code_text",
        end=end,
    )

    events = [
        json.loads(line)
        for line in truth.path.read_text(encoding="utf-8").splitlines()
    ]
    assert events == [
        {
            "event": "phase_started",
            "runId": "run-1",
            "phaseId": "c001-s001-incident",
            "cycle": 1,
            "scenarioIndex": 1,
            "phase": "incident",
            "scenario": "code_text",
            "startUtc": "2026-07-28T10:00:00Z",
            "startKst": "2026-07-28T19:00:00+09:00",
            "plannedEndUtc": "2026-07-28T10:05:30Z",
            "plannedEndKst": "2026-07-28T19:05:30+09:00",
        },
        {
            "event": "phase_completed",
            "runId": "run-1",
            "phaseId": "c001-s001-incident",
            "cycle": 1,
            "scenarioIndex": 1,
            "phase": "incident",
            "scenario": "code_text",
            "endUtc": "2026-07-28T10:05:30Z",
            "endKst": "2026-07-28T19:05:30+09:00",
        },
    ]
