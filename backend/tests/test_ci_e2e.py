"""M3-C5: CI runs the Playwright e2e suite through `make e2e`."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]


def test_ci_workflow_runs_make_e2e_M3_C5() -> None:
    workflow = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text())
    commands = [
        step.get("run", "") for job in workflow["jobs"].values() for step in job.get("steps", [])
    ]
    assert any(re.search(r"\bmake\b.*\be2e\b", command) for command in commands)


def test_make_e2e_runs_both_projects_M3_C2() -> None:
    makefile = (REPO / "Makefile").read_text()
    target = makefile[makefile.index("\ne2e:") :].split("\n\n")[0]
    assert "--project=mock" in target
    assert "--project=live" in target
