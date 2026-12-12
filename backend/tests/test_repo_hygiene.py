"""M1-C1, C2, C9, C10, C11: tooling, secrets and CI are set up the way the plan requires."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"

SECRET_VALUE_PATTERNS = [r"sk-", r"sk-ant-", r"sk-proj-", r"SG\.", r"apollo_"]
SECRET_NAME_SUFFIXES = ("_KEY", "_SECRET", "_PASSWORD", "_TOKEN")


def _required_keys() -> list[str]:
    text = (REPO / "CLAUDE.md").read_text()
    section = text[text.index("## Required keys") :]
    return re.findall(r"^- ([A-Z_]+) — ", section, flags=re.M)


def _env_example() -> dict[str, str]:
    values = {}
    for line in (REPO / ".env.example").read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            name, _, value = line.partition("=")
            values[name.strip()] = value.strip()
    return values


def test_makefile_has_every_target_M1_C1() -> None:
    makefile = (REPO / "Makefile").read_text()
    for target in ["install", "lint", "typecheck", "test", "build", "migrate", "dev"]:
        assert re.search(rf"^{target}:", makefile, flags=re.M), f"missing make target {target}"


def test_dev_requirements_are_pinned_M1_C2() -> None:
    pins = {}
    for line in (BACKEND / "requirements-dev.txt").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            name, _, version = line.partition("==")
            pins[name.lower()] = version
    for package in ["pytest", "pytest-asyncio", "pytest-socket", "respx", "ruff", "mypy"]:
        assert pins.get(package), f"{package} is not pinned with =="


def test_pyproject_configures_tools_M1_C2() -> None:
    config = tomllib.loads((BACKEND / "pyproject.toml").read_text())["tool"]
    assert {"ruff", "mypy", "pytest"} <= config.keys()
    pytest_config = config["pytest"]["ini_options"]
    assert "--disable-socket" in pytest_config["addopts"]
    assert any(marker.startswith("postgres:") for marker in pytest_config["markers"])


def test_single_env_example_lists_every_required_key_M1_C9() -> None:
    assert not (BACKEND / ".env.example").exists()
    values = _env_example()
    missing = [key for key in _required_keys() if key not in values]
    assert missing == [], f".env.example is missing {missing}"


def test_env_example_holds_no_secret_values_M1_C9() -> None:
    text = (REPO / ".env.example").read_text()
    for pattern in SECRET_VALUE_PATTERNS:
        assert not re.search(pattern, text), f".env.example matches {pattern}"
    for name, value in _env_example().items():
        if name.endswith(SECRET_NAME_SUFFIXES):
            assert value == "", f"{name} has a value in .env.example"


def test_gitignore_entries_M1_C10() -> None:
    entries = set((REPO / ".gitignore").read_text().splitlines())
    for entry in [
        "frontend/tsconfig.tsbuildinfo",
        ".banned-strings",
        "docs/BUILD_BRIEF.md",
        "docs/*-BRD.md",
    ]:
        assert entry in entries, f".gitignore is missing {entry}"


def test_ci_workflow_M1_C11() -> None:
    workflow = yaml.safe_load((REPO / ".github" / "workflows" / "ci.yml").read_text())
    triggers = workflow.get("on", workflow.get(True))  # YAML 1.1 reads a bare `on` as True
    assert {"push", "pull_request"} <= set(triggers)
    job = workflow["jobs"]["verify"]
    assert job["services"]["postgres"]["image"] == "pgvector/pgvector:pg16"
    env = job["env"]
    assert env["TEST_DATABASE_URL"].startswith("postgresql://")
    assert str(env["REQUIRE_POSTGRES_TESTS"]) == "1"
    assert env["BANNED_STRINGS"] == "${{ secrets.BANNED_STRINGS }}"
    runs = " ".join(step.get("run", "") for step in job["steps"])
    assert "make install lint typecheck test build" in runs
