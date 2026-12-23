"""M6: the consultancy config schemas, loader, fail-fast checks, CLI and public endpoint."""

from __future__ import annotations

import ast
import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from conftest import DEMO_CONFIG, FIXTURE_CONFIGS, REPO_ROOT
from fastapi.testclient import TestClient
from pydantic import ValidationError

from consultancy import check, loader, schema

BACKEND = REPO_ROOT / "backend"


def _load(name: str) -> loader.ConsultancyConfig:
    return loader.load_config(FIXTURE_CONFIGS / name)


# ── M6-C1: one model per file ─────────────────────────────────────────────────


def test_demo_config_loads_into_the_five_models_M6_C1(config: loader.ConsultancyConfig) -> None:
    assert isinstance(config.company, schema.Company)
    assert all(isinstance(c, schema.CaseStudy) for c in config.case_studies)
    assert isinstance(config.signals, schema.Signals)
    assert isinstance(config.scoring, schema.Scoring)
    assert isinstance(config.compliance, schema.Compliance)


def test_company_required_fields_have_no_defaults_M6_C1() -> None:
    for field in ("name", "sender", "region"):
        assert schema.Company.model_fields[field].is_required(), field
    for field in ("name", "email", "postal_address"):
        assert schema.Sender.model_fields[field].is_required(), field
    assert schema.Matching().top_n == 3


def test_unknown_keys_are_rejected_M6_C1() -> None:
    with pytest.raises(ValidationError):
        schema.Matching.model_validate({"top_n": 3, "topn": 4})


def test_region_must_be_iso_alpha2_M6_C1() -> None:
    base = {
        "name": "X",
        "sender": {"name": "A", "email": "a@x.example", "postal_address": "1 Road"},
    }
    schema.Company.model_validate({**base, "region": "CA"})
    with pytest.raises(ValidationError):
        schema.Company.model_validate({**base, "region": "Canada"})


# ── M6-C2: compliance rules ───────────────────────────────────────────────────

VALID_RULES: list[dict[str, Any]] = [
    {"id": "r1", "type": "require_sender_identity"},
    {"id": "r2", "type": "require_unsubscribe_link"},
    {"id": "r3", "type": "require_footer_text", "params": {"text": "Vancouver, BC"}},
    {"id": "r4", "type": "suppression"},
    {"id": "r5", "type": "daily_send_cap", "params": {"max_per_day": 1}},
    {"id": "r6", "type": "forbidden_phrases", "params": {"phrases": ["RE:"]}},
    {"id": "r7", "type": "require_verified_email", "params": {"allow": ["valid", "accept_all"]}},
]


def _compliance(rules: list[dict]) -> schema.Compliance:
    return schema.Compliance.model_validate(
        {"regions": {"US": {"law": "CAN-SPAM", "rules": rules}}, "footer_template": "x"}
    )


@pytest.mark.parametrize("rule", VALID_RULES, ids=lambda r: r["type"])
def test_valid_rule_of_each_type_M6_C2(rule: dict) -> None:
    parsed = _compliance([rule]).regions["US"].rules[0]
    assert parsed.type == rule["type"]


@pytest.mark.parametrize(
    "rule",
    [
        {"id": "a", "type": "require_footer_text", "params": {"text": ""}},
        {"id": "b", "type": "daily_send_cap", "params": {"max_per_day": 0}},
        {"id": "c", "type": "forbidden_phrases", "params": {"phrases": []}},
        {"id": "d", "type": "suppression", "params": {"extra": 1}},
        {"id": "e", "type": "daily_send_cap", "params": {"max_per_day": 5, "per": "hour"}},
        {"id": "f", "type": "not_a_rule"},
        # M20-C4: "unknown" and "invalid" can never be allowed, and the list can't be empty.
        {"id": "g", "type": "require_verified_email", "params": {"allow": ["unknown"]}},
        {"id": "h", "type": "require_verified_email", "params": {"allow": ["invalid"]}},
        {"id": "i", "type": "require_verified_email", "params": {"allow": []}},
    ],
)
def test_invalid_rule_params_are_rejected_M6_C2(rule: dict) -> None:
    with pytest.raises(ValidationError):
        _compliance([rule])


def test_rule_ids_are_unique_across_the_file_M6_C2() -> None:
    with pytest.raises(ValidationError, match="duplicate"):
        schema.Compliance.model_validate(
            {
                "regions": {
                    "US": {"law": "a", "rules": [{"id": "x", "type": "suppression"}]},
                    "CA": {"law": "b", "rules": [{"id": "x", "type": "suppression"}]},
                },
                "footer_template": "x",
            }
        )


# ── M6-C3: loader ─────────────────────────────────────────────────────────────


def test_get_config_caches_M6_C3() -> None:
    loader.reset_cache()
    assert loader.get_config() is loader.get_config()


def test_absolute_path_is_used_as_is_M6_C3(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CONSULTANCY_CONFIG", str(DEMO_CONFIG))
    assert loader.config_path() == DEMO_CONFIG


@pytest.mark.parametrize("cwd", [BACKEND, Path("/tmp")])
def test_relative_path_resolves_against_repo_root_M6_C3(cwd: Path) -> None:
    code = "from consultancy.loader import get_config; print(get_config().company.name)"
    env = {**os.environ, "CONSULTANCY_CONFIG": "config.demo", "PYTHONPATH": str(BACKEND)}
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=cwd, env=env, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "Harborline Analytics"


def test_unset_variable_raises_naming_it_M6_C3(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CONSULTANCY_CONFIG")
    loader.reset_cache()
    try:
        with pytest.raises(loader.ConfigError, match="CONSULTANCY_CONFIG"):
            loader.get_config()
    finally:
        loader.reset_cache()


def test_app_refuses_to_start_without_config_M6_C3(monkeypatch: pytest.MonkeyPatch) -> None:
    from main import app

    monkeypatch.delenv("CONSULTANCY_CONFIG")
    loader.reset_cache()
    try:
        with pytest.raises(loader.ConfigError, match="CONSULTANCY_CONFIG"):
            with TestClient(app):
                pass
    finally:
        loader.reset_cache()


def test_only_the_loader_reads_config_files_M6_C3() -> None:
    names = set(loader.FILES) | {"CONSULTANCY_CONFIG"}
    offenders = []
    for path in BACKEND.rglob("*.py"):
        rel = path.relative_to(BACKEND)
        if rel.parts[0] in {".venv", "tests", "alembic"} or rel == Path("consultancy/loader.py"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        # Docstrings may describe the config; code may not name its files.
        docstrings = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id == "yaml"
                and node.attr in {"safe_load", "load", "full_load", "unsafe_load"}
            ):
                offenders.append(f"{rel}: yaml.{node.attr}")
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in docstrings
            ):
                if any(name in node.value for name in names):
                    offenders.append(f"{rel}: mentions {node.value!r}")
    assert offenders == []


# ── M6-C4: every broken config fails with file and field ──────────────────────

BROKEN = {
    "broken_missing_file": "scoring.yaml: file is missing",
    "broken_missing_field": "company.yaml: name: Field required",
    "broken_wrong_type": "signals.yaml: relevance.min_description_matches:",
    "broken_duplicate_category": "signals.yaml: categories.key: duplicate values: CONTRACT_BACKLOG",
    "broken_fallback_not_category": "signals.yaml: fallback_category: 'NOT_A_CATEGORY'",
    "broken_unknown_signal_match": "case_studies.json: [0].signal_match: 'MISSING_SIGNAL'",
    "broken_active_pack": "scoring.yaml: active_pack: 'no_such_pack'",
    "broken_color_token": "signals.yaml: categories[0].color: 'neon-green'",
    "broken_rubric_variable": "scoring.yaml: packs[0].dimensions[1].rubric: uses secret_env",
    "broken_footer_variable": "compliance.yaml: footer_template: uses lead",
    "broken_daily_cap_params": "compliance.yaml: regions.US.rules[3].params.max_per_day",
    "broken_empty_phrases": "compliance.yaml: regions.US.rules[3].params.phrases",
    "broken_duplicate_rule_id": "compliance.yaml: regions.*.rules.id: duplicate values",
    "broken_membership_region": "compliance.yaml: region_membership.DE: 'EU' is not a defined",
    "broken_company_region": "company.yaml: region: 'BR' resolves to no region",
}


def test_every_broken_fixture_is_covered_M6_C4() -> None:
    on_disk = {p.name for p in FIXTURE_CONFIGS.glob("broken_*") if p.is_dir()}
    assert on_disk == set(BROKEN)


@pytest.mark.parametrize(("name", "expected"), BROKEN.items(), ids=list(BROKEN))
def test_broken_config_raises_readable_error_M6_C4(name: str, expected: str) -> None:
    with pytest.raises(loader.ConfigError) as raised:
        _load(name)
    assert expected in str(raised.value)


def test_startup_fails_on_a_broken_config_M6_C4(config_override) -> None:  # type: ignore[no-untyped-def]
    from main import app

    with pytest.raises(loader.ConfigError, match="fallback_category"):
        config_override("broken_fallback_not_category")
    with pytest.raises(loader.ConfigError, match="fallback_category"):
        with TestClient(app):
            pass


# ── M6-C5: weights are normalised with a warning ──────────────────────────────


def test_weights_are_normalised_with_a_warning_M6_C5(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    folder = tmp_path / "cfg"
    import shutil

    shutil.copytree(FIXTURE_CONFIGS / "acme_legal_ops", folder)
    scoring = folder / "scoring.yaml"
    scoring.write_text(scoring.read_text().replace("weight: 0.5,", "weight: 3,", 1))

    with caplog.at_level(logging.WARNING, logger="consultancy.loader"):
        config = loader.load_config(folder)

    weights = [d.weight for d in config.scoring.active().dimensions]
    assert weights == pytest.approx([3 / 3.5, 0.5 / 3.5])
    assert sum(weights) == pytest.approx(1.0)
    assert "pack 'legal_ops'" in caplog.text and "normalising" in caplog.text


def test_weights_within_tolerance_are_left_alone_M6_C5(
    config: loader.ConsultancyConfig, caplog: pytest.LogCaptureFixture
) -> None:
    assert [d.weight for d in config.scoring.active().dimensions] == [0.25, 0.2, 0.2, 0.2, 0.15]


# ── M6-C6: make config-check ──────────────────────────────────────────────────


def test_config_check_passes_for_demo_M6_C6(capsys: pytest.CaptureFixture[str]) -> None:
    assert check.main(["config.demo"]) == 0
    assert "Config OK" in capsys.readouterr().out


@pytest.mark.parametrize(("name", "expected"), BROKEN.items(), ids=list(BROKEN))
def test_config_check_fails_for_broken_M6_C6(
    name: str, expected: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert check.main([str(FIXTURE_CONFIGS / name)]) == 1
    assert expected in capsys.readouterr().err


def test_make_config_check_target_M6_C6() -> None:
    makefile = (REPO_ROOT / "Makefile").read_text()
    assert "config-check:" in makefile
    assert "python -m consultancy.check" in makefile.replace("$(PYTHON)", "python")


# ── M6-C7: the Harborline demo is complete ────────────────────────────────────


def test_demo_config_is_complete_M6_C7(config: loader.ConsultancyConfig) -> None:
    assert config.company.name == "Harborline Analytics"
    assert config.company.region == "CA"
    assert config.company.banned_strings
    assert len(config.signals.categories) >= 4
    assert len(config.case_studies) >= 4
    assert all(c.url.startswith("https://harborline.example/") for c in config.case_studies)

    packs = {p.id: p for p in config.scoring.packs}
    assert len(packs) == 2
    assert config.scoring.active_pack == "operations_maturity"
    assert len(packs["operations_maturity"].dimensions) >= 5
    assert "vendor_data_platform" in packs

    compliance = config.compliance
    assert {"CA", "US", "EU"} <= set(compliance.regions)
    assert compliance.regions["CA"].law == "CASL"
    assert compliance.regions["US"].law == "CAN-SPAM"
    assert compliance.regions["EU"].law == "GDPR"
    for country in ("DE", "FR", "IE", "NL", "ES", "IT"):
        assert compliance.region_for(country) == "EU"
    providers = compliance.allowed_providers
    assert {"anthropic", "openai"} <= set(providers.llm)
    assert {"apollo", "hunter"} <= set(providers.enrichment)
    assert "langfuse" in providers.observability


def test_demo_uses_every_rule_type_M6_C7(config: loader.ConsultancyConfig) -> None:
    types = {r.type for region in config.compliance.regions.values() for r in region.rules}
    assert types == {r["type"] for r in VALID_RULES}


# ── M6-C8: a second niche ─────────────────────────────────────────────────────


def test_acme_legal_ops_is_valid_and_us_only_M6_C8() -> None:
    config = _load("acme_legal_ops")
    assert config.company.region == "US"
    assert set(config.compliance.regions) == {"US"}
    assert config.company.name != "Harborline Analytics"


# ── M6-C9: test fixtures ──────────────────────────────────────────────────────


def test_tests_use_the_demo_config_M6_C9() -> None:
    assert os.environ["CONSULTANCY_CONFIG"] == str(DEMO_CONFIG)
    assert Path(os.environ["CONSULTANCY_CONFIG"]).is_absolute()


def test_config_override_swaps_and_restores_M6_C9(config_override) -> None:  # type: ignore[no-untyped-def]
    assert loader.get_config().company.name == "Harborline Analytics"
    assert config_override("acme_legal_ops").company.name == "Acme Legal Ops"
    assert loader.get_config().company.name == "Acme Legal Ops"


def test_override_was_restored_M6_C9() -> None:
    """Runs after the test above: the demo config is back."""
    assert loader.get_config().company.name == "Harborline Analytics"


# ── M6-C10: GET /config/public ────────────────────────────────────────────────


def test_public_config_has_exactly_the_documented_keys_M6_C10(client: TestClient) -> None:
    body = client.get("/config/public").json()
    # M34 adds the brand (display only: name, logo, accent token and its colour).
    assert set(body) == {"brand", "company", "signals", "fallback_signal", "scoring", "sources"}
    assert set(body["brand"]) == {"app_name", "logo_url", "accent", "accent_hex"}
    assert set(body["company"]) == {"name", "tagline", "website", "sender_name", "sender_email"}
    assert all(set(s) == {"key", "label", "color"} for s in body["signals"])
    # M11 adds the pack name and scale so the lead page can draw score bars.
    assert set(body["scoring"]) == {"pack_id", "name", "scale", "label", "dimensions", "tiers"}
    assert body["scoring"]["scale"] == {"min": 1, "max": 5}
    assert all(set(d) == {"key", "label"} for d in body["scoring"]["dimensions"])
    assert all(set(t) == {"min_total", "label"} for t in body["scoring"]["tiers"])
    assert all(set(s) == {"key", "label", "configured"} for s in body["sources"])
    assert body["company"]["name"] == "Harborline Analytics"
    assert body["company"]["sender_email"] == "outreach@harborline.example"
    assert body["fallback_signal"] == "GENERAL_OPERATIONS"
    assert body["scoring"]["pack_id"] == "operations_maturity"


def test_public_config_leaks_nothing_sensitive_M6_C10(
    client: TestClient, config: loader.ConsultancyConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ADZUNA_APP_ID", "adzuna-id-secret-value")
    monkeypatch.setenv("ADZUNA_APP_KEY", "adzuna-key-secret-value")
    body = client.get("/config/public").json()
    text = json.dumps(body)

    for term in config.company.banned_strings:
        assert term not in text
    for dimension in config.scoring.active().dimensions:
        assert dimension.rubric not in text
    for region in config.compliance.regions.values():
        assert region.law not in text
        for rule in region.rules:
            assert rule.id not in text
    for secret in ("adzuna-id-secret-value", "adzuna-key-secret-value", os.environ["API_TOKEN"]):
        assert secret not in text
    assert config.company.sender.postal_address not in text
    assert {s["key"]: s["configured"] for s in body["sources"]}["adzuna"] is True


def test_public_config_sources_report_missing_keys_M6_C10(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in (
        "ADZUNA_APP_ID",
        "ADZUNA_APP_KEY",
        "THEIRSTACK_KEY",
        "SERPAPI_KEY",
        "RAPIDAPI_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    sources = client.get("/config/public").json()["sources"]
    assert [s["key"] for s in sources] == ["adzuna", "theirstack", "serpapi", "jsearch"]
    assert not any(s["configured"] for s in sources)


def test_public_config_follows_the_active_config_M6_C10(
    client: TestClient,
    config_override,  # type: ignore[no-untyped-def]
) -> None:
    config_override("acme_legal_ops")
    assert client.get("/config/public").json()["company"]["name"] == "Acme Legal Ops"
