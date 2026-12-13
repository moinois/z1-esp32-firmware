#!/usr/bin/env python3
"""Checks HIL JSON reports for failed tests before summarizing other states."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence


def check_report(path: Path) -> bool:
    """Prints failures first and returns whether the report contains any."""

    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError(f"HIL report must contain a JSON list: {path}")
    failures = [row for row in rows if row.get("status") == "FAIL"]
    print(f"{path}: FAIL={len(failures)}")
    for row in failures:
        print(f"  {row.get('test', '<unknown test>')}")
    counts = {
        status: sum(row.get("status") == status for row in rows)
        for status in ("PASS", "SKIP", "FAIL")
    }
    print(f"  secondary_counts={counts}")
    return bool(failures)


def main(arguments: Sequence[str] | None = None) -> int:
    """Checks every selected report and fails if any test failed."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path)
    options = parser.parse_args(arguments)
    results = [check_report(path) for path in options.reports]
    return int(any(results))


if __name__ == "__main__":
    raise SystemExit(main())
