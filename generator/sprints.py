"""Reference table: sprints.

Sprints 6-12, 14 days each, Sprint 12 ending 2026-08-09 (the reference
"today" is 2026-08-10, the day after Sprint 12 closes).
"""
from __future__ import annotations

from datetime import date, timedelta

FIRST_SPRINT = 6
LAST_SPRINT = 12
SPRINT_LENGTH_DAYS = 14
SPRINT_12_END = date(2026, 8, 9)


def generate(_rng) -> list[dict]:
    sprints: list[dict] = []
    end = SPRINT_12_END
    rows_desc = []
    for number in range(LAST_SPRINT, FIRST_SPRINT - 1, -1):
        start = end - timedelta(days=SPRINT_LENGTH_DAYS - 1)
        rows_desc.append(
            {
                "sprint_number": number,
                "name": f"Sprint {number}",
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
            }
        )
        end = start - timedelta(days=1)
    sprints = list(reversed(rows_desc))
    return sprints


def sprint_date_range(sprint_row: dict) -> tuple[date, date]:
    return (
        date.fromisoformat(sprint_row["start_date"]),
        date.fromisoformat(sprint_row["end_date"]),
    )
