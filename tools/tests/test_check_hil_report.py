"""Tests fail-first review of machine-readable HIL reports."""

import json
from pathlib import Path

import pytest

from tools import check_hil_report


def _write(path: Path, rows: list[dict[str, str]]) -> None:
    path.write_text(json.dumps(rows), encoding="utf-8")


def test_clean_report_returns_success_and_shows_fail_count_first(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    report = tmp_path / "clean.json"
    _write(report, [
        {"test": "test_pass", "status": "PASS"},
        {"test": "test_skip", "status": "SKIP"},
    ])

    assert check_hil_report.main([str(report)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].endswith("clean.json: FAIL=0")
    assert "'PASS': 1" in lines[1]


def test_failed_report_returns_failure_and_lists_failed_test_before_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    report = tmp_path / "failed.json"
    _write(report, [
        {"test": "test_pass", "status": "PASS"},
        {"test": "test_failure", "status": "FAIL", "detail": "trace"},
    ])

    assert check_hil_report.main([str(report)]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].endswith("failed.json: FAIL=1")
    assert lines[1].strip() == "test_failure"
    assert "secondary_counts" in lines[2]


def test_multiple_reports_fail_when_any_report_contains_failure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clean = tmp_path / "clean.json"
    failed = tmp_path / "failed.json"
    _write(clean, [{"test": "test_pass", "status": "PASS"}])
    _write(failed, [{"test": "test_failure", "status": "FAIL"}])

    assert check_hil_report.main([str(failed), str(clean)]) == 1
    output = capsys.readouterr().out
    assert str(failed) in output
    assert str(clean) in output
