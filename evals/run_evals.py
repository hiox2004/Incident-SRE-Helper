"""Run every fixture incident several times and print pass rates with 95% intervals.

Run from the repo root:  python evals/run_evals.py
"""

from pathlib import Path

import yaml
from scoring import score_run, wilson_interval

from sre_copilot import events
from sre_copilot.graph import build_graph
from sre_copilot.provider import fake_model_for

CASES_DIR = Path("fixtures/incidents")
REPEATS = 3


def run_once(incident_id: str) -> dict:
    """Run the full Phase 1 flow once, with the fake model and no human confirmation."""
    events.reset(incident_id)
    graph = build_graph(fake_model_for(incident_id), confirm=lambda cause: True)
    return graph.invoke({"incident_id": incident_id})["report"]


def evaluate(cases: list[Path]) -> list[tuple[str, int]]:
    """For each case, count how many of the repeated runs pass."""
    rows = []
    for case in cases:
        expected = yaml.safe_load((case / "expected.yaml").read_text(encoding="utf-8"))
        passes = sum(score_run(expected, run_once(case.name)) for _ in range(REPEATS))
        rows.append((case.name, passes))
    return rows


def print_section(title: str, rows: list[tuple[str, int]]) -> None:
    """Print one table: each case, its pass count, and the pooled interval for the section."""
    print(title)
    total_passes = sum(passes for _, passes in rows)
    total_runs = len(rows) * REPEATS
    for name, passes in rows:
        print(f"  {name:<10} {passes}/{REPEATS} passed")
    low, high = wilson_interval(total_passes, total_runs)
    rate = total_passes / total_runs if total_runs else 0.0
    print(f"  overall    {rate:.0%}  (95% interval {low:.0%} to {high:.0%}, {total_runs} runs)\n")


def main() -> None:
    cases = sorted(path for path in CASES_DIR.iterdir() if path.is_dir())
    tuning, holdout = [], []
    for case in cases:
        expected = yaml.safe_load((case / "expected.yaml").read_text(encoding="utf-8"))
        (holdout if expected.get("holdout") else tuning).append(case)
    print_section("Tuning cases", evaluate(tuning))
    print_section("Holdout cases (never tuned on)", evaluate(holdout))


if __name__ == "__main__":
    main()
