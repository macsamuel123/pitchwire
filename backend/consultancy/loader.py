"""Load, validate and cache the consultancy config (M6).

``get_config()`` is the only way the app reads config. The folder comes from
``CONSULTANCY_CONFIG``: an absolute path is used as is, and a relative path resolves against
the repo root (the parent of ``backend/``), never against the working directory. There is no
fallback: an unset variable, a missing file or an invalid value raises ``ConfigError`` naming
the file and the field.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

import yaml
from jinja2 import Environment, TemplateSyntaxError, meta
from pydantic import BaseModel, ValidationError

import tenancy
from consultancy.schema import (
    CaseStudies,
    CaseStudy,
    Company,
    Compliance,
    EvalLead,
    EvalSet,
    Pack,
    Scoring,
    Signals,
)

logger = logging.getLogger(__name__)

ENV_VAR = "CONSULTANCY_CONFIG"
REPO_ROOT = Path(__file__).resolve().parents[2]
COLOR_TOKENS_FILE = REPO_ROOT / "shared" / "color-tokens.json"

COMPANY_FILE = "company.yaml"
CASE_STUDIES_FILE = "case_studies.json"
EVAL_FILE = "eval/leads.jsonl"  # optional (M18)
SIGNALS_FILE = "signals.yaml"
SCORING_FILE = "scoring.yaml"
COMPLIANCE_FILE = "compliance.yaml"
FILES = (COMPANY_FILE, CASE_STUDIES_FILE, SIGNALS_FILE, SCORING_FILE, COMPLIANCE_FILE)

RUBRIC_VARIABLES = frozenset({"lead", "job", "company", "dimension"})
FOOTER_VARIABLES = frozenset({"company", "unsubscribe_url", "recipient"})
WEIGHT_TOLERANCE = 0.001


class ConfigError(Exception):
    """The consultancy config is missing or invalid. The message names the file and field."""


@dataclass(frozen=True)
class ConsultancyConfig:
    path: Path
    company: Company
    case_studies: list[CaseStudy]
    signals: Signals
    scoring: Scoring
    compliance: Compliance
    eval_leads: list[EvalLead] = field(default_factory=list)  # M18; empty without the file


M = TypeVar("M", bound=BaseModel)

# Per workspace (M40): the validated config, and the settings saved in its dashboard (keyed by
# config file) that are laid over the shared YAML. A workspace's saved settings are fetched
# once from the database through ``_provider`` (registered by services.workspace at startup).
_cached: dict[int, ConsultancyConfig] = {}
_overrides: dict[int, dict[str, dict[str, Any]]] = {}
_provider: Callable[[int], dict[str, dict[str, Any]]] | None = None


# ── public API ────────────────────────────────────────────────────────────────


def get_config() -> ConsultancyConfig:
    """The current workspace's config: the folder in CONSULTANCY_CONFIG with that workspace's
    saved settings laid over it, loaded on first use and cached."""
    workspace_id = tenancy.current()
    cached = _cached.get(workspace_id)
    if cached is not None:
        return cached
    if workspace_id not in _overrides:
        _overrides[workspace_id] = _provider(workspace_id) if _provider else {}
    config = load_config(config_path(), _overrides[workspace_id])
    _cached[workspace_id] = config
    return config


def reset_cache() -> None:
    """Re-read the config files on next use (every workspace)."""
    _cached.clear()


def forget_overrides() -> None:
    """Drop every workspace's saved-settings layer; it is fetched again on next use."""
    _overrides.clear()
    _cached.clear()


def set_provider(provider: Callable[[int], dict[str, dict[str, Any]]] | None) -> None:
    global _provider
    _provider = provider
    forget_overrides()


def set_overrides(overrides: dict[str, dict[str, Any]]) -> None:
    """Replace the current workspace's saved-settings layer (M33) and reload it on next use.
    Validate first with ``load_config(config_path(), overrides)`` so a bad layer never reaches
    the cache."""
    workspace_id = tenancy.current()
    _overrides[workspace_id] = {name: dict(value) for name, value in overrides.items()}
    _cached.pop(workspace_id, None)


def current_overrides() -> dict[str, dict[str, Any]]:
    get_config()
    return {name: dict(value) for name, value in _overrides.get(tenancy.current(), {}).items()}


def config_path() -> Path:
    raw = os.environ.get(ENV_VAR, "").strip()
    if not raw:
        raise ConfigError(
            f"{ENV_VAR} is not set: point it at a consultancy config folder "
            "(for example config.demo)"
        )
    return resolve(raw)


def resolve(raw: str | Path) -> Path:
    path = Path(raw).expanduser()
    return path if path.is_absolute() else (REPO_ROOT / path)


def load_config(
    folder: Path, overrides: dict[str, dict[str, Any]] | None = None
) -> ConsultancyConfig:
    """Read and validate all five files in ``folder``. Raises ConfigError.

    ``overrides`` maps a file name to top-level keys that replace the file's own (settings
    saved in the dashboard, M33). The merged result is validated exactly like the file.
    The compliance file never takes overrides.
    """
    if not folder.is_dir():
        raise ConfigError(f"{ENV_VAR}: {folder} is not a folder")
    overrides = overrides or {}
    if COMPLIANCE_FILE in overrides:
        raise ConfigError(f"{COMPLIANCE_FILE}: can only be changed in the file")

    company = _parse(folder, COMPANY_FILE, Company, overrides.get(COMPANY_FILE))
    case_studies = _parse(folder, CASE_STUDIES_FILE, CaseStudies).items
    signals = _parse(folder, SIGNALS_FILE, Signals, overrides.get(SIGNALS_FILE))
    scoring = _normalise_weights(_parse(folder, SCORING_FILE, Scoring, overrides.get(SCORING_FILE)))
    compliance = _parse(folder, COMPLIANCE_FILE, Compliance)

    _check_colors(signals)
    _check_brand(company)
    _check_signal_matches(case_studies, signals)
    _check_templates(scoring, compliance)
    _check_company_region(company, compliance)

    return ConsultancyConfig(
        path=folder.resolve(),
        company=company,
        case_studies=case_studies,
        signals=signals,
        scoring=scoring,
        compliance=compliance,
        eval_leads=_parse_eval(folder),
    )


# ── reading ───────────────────────────────────────────────────────────────────


def _read(folder: Path, name: str) -> Any:
    file = folder / name
    if not file.is_file():
        raise ConfigError(f"{name}: file is missing from {folder}")
    try:
        text = file.read_text(encoding="utf-8")
        data = json.loads(text) if name.endswith(".json") else yaml.safe_load(text)
    except (yaml.YAMLError, json.JSONDecodeError) as exc:
        raise ConfigError(f"{name}: could not be parsed: {exc}") from exc
    if data is None:
        raise ConfigError(f"{name}: file is empty")
    return data


def _parse(folder: Path, name: str, model: type[M], override: dict[str, Any] | None = None) -> M:
    data = _read(folder, name)
    if override:
        if not isinstance(data, dict):
            raise ConfigError(f"{name}: (root): must be a mapping")
        data = {**data, **override}
    if model is CaseStudies:
        if not isinstance(data, list):
            raise ConfigError(f"{name}: (root): must be a list of case studies")
        data = {"items": data}
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(_format(name, exc)) from None


def _parse_eval(folder: Path) -> list[EvalLead]:
    """``eval/leads.jsonl``: one JSON object per line, blank lines skipped. Optional."""
    file = folder / EVAL_FILE
    if not file.is_file():
        return []
    rows: list[Any] = []
    for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ConfigError(f"{EVAL_FILE}: line {number}: not valid JSON: {exc.msg}") from None
    try:
        return EvalSet.model_validate({"items": rows}).items
    except ValidationError as exc:
        raise ConfigError(_format(EVAL_FILE, exc)) from None


def eval_label_problems(config: ConsultancyConfig) -> list[str]:
    """Labels in the eval set that the current config can't produce (M18): a tier that isn't in
    the active pack, or a signal key that isn't a category."""
    tiers = {t.label for t in config.scoring.active().tiers}
    keys = {c.key for c in config.signals.categories} | {config.signals.fallback_category}
    problems = []
    for lead in config.eval_leads:
        if lead.expected_tier not in tiers:
            problems.append(
                f"{EVAL_FILE}: {lead.id}: expected_tier {lead.expected_tier!r} is not a tier of "
                f"the active pack ({', '.join(sorted(tiers))})"
            )
        if lead.expected_signal not in keys:
            problems.append(
                f"{EVAL_FILE}: {lead.id}: expected_signal {lead.expected_signal!r} is not a "
                f"signal category ({', '.join(sorted(keys))})"
            )
    return problems


def _format(name: str, exc: ValidationError) -> str:
    lines = []
    for error in exc.errors():
        loc = [str(part) for part in error["loc"] if part != "items"]
        # Tagged-union errors include the rule type in the path; drop it for readability.
        loc = [part for part in loc if part not in _RULE_TAGS]
        message = str(error["msg"]).removeprefix("Value error, ")
        where = _join(loc)
        lines.append(f"{name}: {where}: {message}" if where else f"{name}: {message}")
    return "\n".join(lines)


_RULE_TAGS = {
    "require_sender_identity",
    "require_unsubscribe_link",
    "require_footer_text",
    "suppression",
    "daily_send_cap",
    "forbidden_phrases",
}


def _join(loc: list[str]) -> str:
    out = ""
    for part in loc:
        out += f"[{part}]" if part.isdigit() else (f".{part}" if out else part)
    return out


# ── cross-file checks ─────────────────────────────────────────────────────────


def _normalise_weights(scoring: Scoring) -> Scoring:
    packs: list[Pack] = []
    for pack in scoring.packs:
        total = sum(d.weight for d in pack.dimensions)
        if abs(total - 1.0) > WEIGHT_TOLERANCE:
            logger.warning(
                "scoring.yaml: pack %r weights sum to %s, not 1.0; normalising them", pack.id, total
            )
            dims = [d.model_copy(update={"weight": d.weight / total}) for d in pack.dimensions]
            pack = pack.model_copy(update={"dimensions": dims})
        packs.append(pack)
    return scoring.model_copy(update={"packs": packs})


def color_tokens() -> set[str]:
    try:
        return set(json.loads(COLOR_TOKENS_FILE.read_text(encoding="utf-8"))["tokens"])
    except (OSError, KeyError, json.JSONDecodeError) as exc:
        raise ConfigError(f"{COLOR_TOKENS_FILE}: could not read colour tokens: {exc}") from exc


def accent_hex(token: str) -> str:
    """The hex colour for a brand accent token (M34); unknown tokens get the default blue."""
    try:
        table = json.loads(COLOR_TOKENS_FILE.read_text(encoding="utf-8")).get("hex", {})
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"{COLOR_TOKENS_FILE}: could not read colour tokens: {exc}") from exc
    return str(table.get(token) or table.get("blue") or "#0071E3")


def _check_colors(signals: Signals) -> None:
    allowed = color_tokens()
    for i, category in enumerate(signals.categories):
        if category.color not in allowed:
            raise ConfigError(
                f"{SIGNALS_FILE}: categories[{i}].color: {category.color!r} is not a colour token "
                f"(allowed: {', '.join(sorted(allowed))})"
            )


def _check_brand(company: Company) -> None:
    if company.brand.accent not in color_tokens():
        raise ConfigError(
            f"{COMPANY_FILE}: brand.accent: {company.brand.accent!r} is not a colour token "
            f"(allowed: {', '.join(sorted(color_tokens()))})"
        )


def _check_signal_matches(case_studies: list[CaseStudy], signals: Signals) -> None:
    keys = signals.category_keys()
    for i, study in enumerate(case_studies):
        for key in study.signal_match:
            if key not in keys:
                raise ConfigError(
                    f"{CASE_STUDIES_FILE}: [{i}].signal_match: {key!r} is not a signal category "
                    f"in {SIGNALS_FILE}"
                )


def _template_variables(text: str, where: str) -> set[str]:
    try:
        return set(meta.find_undeclared_variables(Environment().parse(text)))
    except TemplateSyntaxError as exc:
        raise ConfigError(f"{where}: invalid template: {exc.message}") from exc


def _check_templates(scoring: Scoring, compliance: Compliance) -> None:
    for p, pack in enumerate(scoring.packs):
        for d, dimension in enumerate(pack.dimensions):
            where = f"{SCORING_FILE}: packs[{p}].dimensions[{d}].rubric"
            extra = _template_variables(dimension.rubric, where) - RUBRIC_VARIABLES
            if extra:
                raise ConfigError(
                    f"{where}: uses {', '.join(sorted(extra))}; rubrics may only use "
                    f"{', '.join(sorted(RUBRIC_VARIABLES))}"
                )
    where = f"{COMPLIANCE_FILE}: footer_template"
    extra = _template_variables(compliance.footer_template, where) - FOOTER_VARIABLES
    if extra:
        raise ConfigError(
            f"{where}: uses {', '.join(sorted(extra))}; the footer may only use "
            f"{', '.join(sorted(FOOTER_VARIABLES))}"
        )


def _check_company_region(company: Company, compliance: Compliance) -> None:
    if compliance.region_for(company.region) is None:
        raise ConfigError(
            f"{COMPANY_FILE}: region: {company.region!r} resolves to no region in "
            f"{COMPLIANCE_FILE} (regions: {', '.join(compliance.regions)})"
        )
