"""Guards concise requirement statuses and their one-to-one evidence ledgers."""

from __future__ import annotations

import ast
from pathlib import Path
import re


_ROOT = Path(__file__).resolve().parents[2]
_PHYSICAL_STATUSES = (
    "Yes",
    "Partial",
    "Pending fixture",
    "Skipped",
    "Not required",
)
_PHYSICAL_ANCHOR = r"phys-\d{3}[a-z]?"


def _table_rows(path: Path, header: str) -> list[list[str]]:
    """Returns cells from the first Markdown table following an exact header."""

    lines = path.read_text(encoding="utf-8").splitlines()
    start = lines.index(header) + 2
    rows: list[list[str]] = []
    for line in lines[start:]:
        if not line.startswith("|"):
            break
        rows.append([cell.strip() for cell in line.strip("|").split("|")])
    return rows


def test_requirement_automation_status_is_concise_and_has_evidence() -> None:
    """Every status is scannable and retains one matching evidence entry."""

    requirements = _table_rows(
        _ROOT / "docs" / "requirements.md",
        "| Area | Implementation | Automated verification | "
        "Target integration and physical evidence |",
    )
    evidence = _table_rows(
        _ROOT / "docs" / "automated-verification-evidence.md",
        "| Requirement area | Automated evidence |",
    )

    assert requirements
    assert all(len(row) == 4 for row in requirements)
    assert all(
        row[2] in {"Yes", "No"} or row[2].startswith("Partial:")
        for row in requirements
    )
    assert [row[0] for row in requirements] == [row[0] for row in evidence]
    assert all(len(row) == 2 and row[1] for row in evidence)


def test_requirement_physical_status_is_concise_linked_and_has_evidence() -> None:
    """Every physical status links directly to one matching evidence row."""

    requirements = _table_rows(
        _ROOT / "docs" / "requirements.md",
        "| Area | Implementation | Automated verification | "
        "Target integration and physical evidence |",
    )
    evidence = _table_rows(
        _ROOT / "docs" / "physical-verification-evidence.md",
        "| Requirement area | Status | "
        "Detailed target integration and physical evidence |",
    )

    assert len(requirements) == len(evidence)
    seen_anchors: set[str] = set()
    for requirement, detail in zip(requirements, evidence):
        status_match = re.fullmatch(
            rf"\[({'|'.join(_PHYSICAL_STATUSES)})\]"
            rf"\(physical-verification-evidence\.md#({_PHYSICAL_ANCHOR})\)",
            requirement[3],
        )
        assert status_match
        anchor = status_match.group(2)
        assert anchor not in seen_anchors
        seen_anchors.add(anchor)
        assert detail[0] == f'<a id="{anchor}"></a>{requirement[0]}'
        assert detail[1] == status_match.group(1)
        assert detail[2]
        if detail[1] == "Not required":
            assert requirement[2] == "Yes"
            assert detail[2].strip().lower() != "not required"
            assert len(detail[2].strip()) >= 40

    counts = {
        status: sum(detail[1] == status for detail in evidence)
        for status in _PHYSICAL_STATUSES
    }
    requirements_text = (_ROOT / "docs" / "requirements.md").read_text(
        encoding="utf-8"
    )
    summary = re.search(
        r"current matrix contains (\d+) `Yes`,\n"
        r"(\d+) `Partial`, (\d+) `Pending fixture`, (\d+) `Skipped`, and "
        r"(\d+) `Not required` rows",
        requirements_text,
    )
    assert summary
    assert tuple(map(int, summary.groups())) == tuple(counts.values())


def test_physical_backlog_classifies_every_unresolved_row_once() -> None:
    """The physical backlog neither loses nor duplicates unresolved rows."""

    evidence = _table_rows(
        _ROOT / "docs" / "physical-verification-evidence.md",
        "| Requirement area | Status | "
        "Detailed target integration and physical evidence |",
    )
    unresolved_anchors = {
        re.match(rf'<a id="({_PHYSICAL_ANCHOR})"></a>', row[0]).group(1)
        for row in evidence
        if row[1] in {"Partial", "Pending fixture"}
    }
    backlog = (_ROOT / "docs" / "physical-verification-backlog.md").read_text(
        encoding="utf-8"
    )
    backlog_anchors = re.findall(
        rf"\(physical-verification-evidence\.md#({_PHYSICAL_ANCHOR})\)", backlog
    )

    assert len(backlog_anchors) == len(set(backlog_anchors))
    assert set(backlog_anchors) == unresolved_anchors


def test_physical_skip_ledger_classifies_every_skipped_row_once() -> None:
    """Every intentionally skipped physical boundary has one explicit reason."""

    evidence = _table_rows(
        _ROOT / "docs" / "physical-verification-evidence.md",
        "| Requirement area | Status | "
        "Detailed target integration and physical evidence |",
    )
    skipped_anchors = {
        re.match(rf'<a id="({_PHYSICAL_ANCHOR})"></a>', row[0]).group(1)
        for row in evidence
        if row[1] == "Skipped"
    }
    ledger = (_ROOT / "docs" / "physical-verification-skips.md").read_text(
        encoding="utf-8"
    )
    ledger_anchors = re.findall(
        rf"\(physical-verification-evidence\.md#({_PHYSICAL_ANCHOR})\)", ledger
    )

    assert len(ledger_anchors) == len(set(ledger_anchors))
    assert set(ledger_anchors) == skipped_anchors
    entries = re.findall(
        rf"^- \[[^\]]+\]"
        rf"\(physical-verification-evidence\.md#({_PHYSICAL_ANCHOR})\)"
        rf" — (.+)$",
        ledger,
        flags=re.MULTILINE,
    )
    assert {anchor for anchor, _ in entries} == skipped_anchors
    assert all(len(reason.strip()) >= 40 for _, reason in entries)


def test_hardware_tests_are_normative_or_explicitly_investigative() -> None:
    """HIL acceptance cases must name the specification contract they test."""

    traceability = (_ROOT / "docs" / "test-traceability.md").read_text(
        encoding="utf-8"
    )
    for path in sorted((_ROOT / "tests" / "hardware").glob("test_*.py")):
        assert path.name in traceability
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if not node.name.startswith("test_"):
                continue
            markers: set[str] = set()
            for decorator in node.decorator_list:
                marker = decorator.func if isinstance(decorator, ast.Call) else decorator
                if (
                    isinstance(marker, ast.Attribute)
                    and isinstance(marker.value, ast.Attribute)
                    and isinstance(marker.value.value, ast.Name)
                    and marker.value.value.id == "pytest"
                    and marker.value.attr == "mark"
                ):
                    markers.add(marker.attr)
            assert "hardware" in markers
            assert ("requirement" in markers) != ("investigative" in markers), (
                f"{path.relative_to(_ROOT)}::{node.name} must declare a "
                "requirement marker or be exclusively investigative"
            )
