"""M17: the README, the configuration guide, and the deploy files."""

from __future__ import annotations

import re
import typing
from pathlib import Path

from pydantic import BaseModel

from consultancy import schema

ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
GUIDE = (ROOT / "docs" / "CONFIGURING.md").read_text(encoding="utf-8")


# ── M17-C1: README ────────────────────────────────────────────────────────────


def test_every_image_in_the_readme_exists_M17_C1() -> None:
    images = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", README)
    assert images, "the README shows screenshots"
    missing = [p for p in images if not (ROOT / p).is_file()]
    assert missing == []
    assert all(p.startswith("frontend/e2e/__screenshots__/") for p in images)


def test_every_local_link_in_the_readme_exists_M17_C1() -> None:
    links = re.findall(r"(?<!!)\[[^\]]*\]\(([^)#]+)\)", README)
    local = [link for link in links if not link.startswith(("http://", "https://"))]
    assert [link for link in local if not (ROOT / link).exists()] == []


def test_the_readme_covers_the_quickstart_and_setup_M17_C1() -> None:
    assert "```mermaid" in README
    for needed in (
        "docker compose up -d db",
        "make install",
        "make migrate seed dev",
        "config.demo",
        "API_TOKEN",
        "BACKEND_URL",
        ".env.example",
        "docs/CONFIGURING.md",
    ):
        assert needed in README, needed
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    targets = set(re.findall(r"^([a-z][a-z0-9-]*):", makefile, re.M))
    documented = set(re.findall(r"`make ([a-z0-9-]+)`", README))
    assert documented <= targets, documented - targets
    assert {"install", "dev", "migrate", "seed", "test", "lint", "e2e"} <= documented


# ── M17-C2: the configuration guide ───────────────────────────────────────────


def _models() -> list[type[BaseModel]]:
    found = []
    for value in vars(schema).values():
        if isinstance(value, type) and issubclass(value, BaseModel):
            if value.__module__ == schema.__name__ and value.model_fields:
                found.append(value)
    return found


def test_every_config_field_is_documented_M17_C2() -> None:
    # CaseStudies.items is the JSON list itself, not a field anyone writes.
    fields = {name for model in _models() for name in model.model_fields} - {"items"}
    missing = sorted(f for f in fields if f"`{f}`" not in GUIDE)
    assert missing == [], f"docs/CONFIGURING.md doesn't mention: {missing}"


def test_every_compliance_rule_type_is_documented_M17_C2() -> None:
    rule_types: set[str] = set()
    for model in _models():
        annotation = model.model_fields.get("type")
        if annotation is not None and typing.get_origin(annotation.annotation) is typing.Literal:
            rule_types.update(typing.get_args(annotation.annotation))
    assert {"require_verified_email", "suppression", "forbidden_phrases"} <= rule_types
    missing = sorted(t for t in rule_types if f"`{t}`" not in GUIDE)
    assert missing == []


def test_every_research_tool_is_documented_M17_C2() -> None:
    tools = typing.get_args(schema.ResearchTool)
    assert [t for t in tools if f"`{t}`" not in GUIDE] == []


# ── M17-C4: deploy files ──────────────────────────────────────────────────────


def test_the_dockerfile_bakes_in_a_config_and_points_at_it_M17_C4() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"^COPY config\.demo/ config\.demo/$", dockerfile, re.M)
    assert re.search(r"^ARG CONFIG_DIR=config\.demo$", dockerfile, re.M)
    assert re.search(r"^COPY \$\{CONFIG_DIR\}/ /app/active-config/$", dockerfile, re.M)
    env = re.search(r"^ENV CONSULTANCY_CONFIG=(\S+)$", dockerfile, re.M)
    assert env and env.group(1).startswith("/"), "an absolute path"


def test_only_fly_and_vercel_deploy_configs_remain_M17_C4() -> None:
    assert not (ROOT / "backend" / "Procfile").exists()
    assert not (ROOT / "backend" / "railway.json").exists()
    assert (ROOT / "fly.toml").is_file() and (ROOT / "vercel.json").is_file()


def test_secrets_and_local_state_stay_out_of_the_image_M17_C4() -> None:
    ignored = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    for pattern in ("**/.env", "**/.venv", ".banned-strings", "backend/*.db", ".git"):
        assert pattern in ignored, pattern


def test_real_configs_stay_out_of_git_M17_C4() -> None:
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "/config.*/" in gitignore and "!/config.demo/" in gitignore


def test_fly_keeps_one_machine_up_for_the_scheduler_M17_C4() -> None:
    fly = (ROOT / "fly.toml").read_text(encoding="utf-8")
    assert re.search(r"^\s*min_machines_running = 1$", fly, re.M)
