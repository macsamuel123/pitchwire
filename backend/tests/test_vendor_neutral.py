"""M13-C3 / INV-2: code, prompts and the demo config name no vendor stack.

Terms come from ``vendor_terms.txt``. Scanned: backend Python (except tests and Alembic
versions), ``backend/prompts/``, ``frontend/app``, ``frontend/components`` and ``frontend/lib``
(except unit tests), and every ``config.demo/`` file except ``scoring.yaml`` (decision 6).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from conftest import REPO_ROOT
from test_banned_strings import Hit, scan

TERMS_FILE = Path(__file__).with_name("vendor_terms.txt")


def vendor_terms() -> list[str]:
    lines = TERMS_FILE.read_text(encoding="utf-8").splitlines()
    return [t.strip() for t in lines if t.strip() and not t.startswith("#")]


def scanned_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO_ROOT, check=True, capture_output=True
    ).stdout.decode()
    files = []
    for name in (p for p in out.split("\0") if p):
        if name.startswith("backend/") and name.endswith(".py"):
            if name.startswith(("backend/tests/", "backend/alembic/versions/")):
                continue
            files.append(name)
        elif name.startswith("backend/prompts/"):
            files.append(name)
        elif name.startswith(("frontend/app/", "frontend/components/", "frontend/lib/")):
            if ".test." not in name:
                files.append(name)
        elif name.startswith("config.demo/") and name != "config.demo/scoring.yaml":
            files.append(name)
    return files


def test_vendor_terms_list_is_not_empty_M13_C3() -> None:
    assert len(vendor_terms()) >= 10


def test_scanned_set_covers_every_area_M13_C3() -> None:
    files = scanned_files()
    for prefix in (
        "backend/services/",
        "backend/routers/",
        "backend/prompts/",
        "frontend/app/",
        "frontend/components/",
        "frontend/lib/",
        "config.demo/",
    ):
        assert any(f.startswith(prefix) for f in files), prefix
    assert "config.demo/scoring.yaml" not in files


def test_code_prompts_and_demo_config_are_vendor_neutral_M13_C3() -> None:
    hits: list[Hit] = scan(vendor_terms(), files=scanned_files())
    assert not hits, "\n".join(f"{h.path}:{h.line}: {h.term}" for h in hits)
