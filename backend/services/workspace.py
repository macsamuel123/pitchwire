"""Settings saved in the dashboard (M33).

Each editable section (brand, company, targeting, scoring) is stored as a fragment of the
config file it belongs to, in ``workspace_settings``. When the config loads, the fragments are
laid over the YAML and the result is validated by the same schema as the files, so a saved
setting can never make the config invalid. Compliance is read-only here: it changes only in
``compliance.yaml``. The ``setup`` row records that the setup wizard was finished.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

import models
import tenancy
from consultancy import loader
from consultancy.loader import (
    COMPANY_FILE,
    SCORING_FILE,
    SIGNALS_FILE,
    ConfigError,
    ConsultancyConfig,
)
from consultancy.schema import Rule

logger = logging.getLogger(__name__)

SECTIONS = ("brand", "company", "targeting", "scoring")
SETUP = "setup"


class SettingsInvalid(Exception):
    """The submitted section would make the config invalid; the message says where."""


class UnknownSection(Exception):
    pass


# ── input models: the shape the dashboard sends ───────────────────────────────


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BrandIn(_In):
    app_name: str
    logo_url: str = ""
    accent: str


class SenderIn(_In):
    name: str
    email: str
    postal_address: str


class CompanyIn(_In):
    name: str
    tagline: str = ""
    website: str = ""
    region: str
    sender: SenderIn
    services: list[str] = []
    tone: str = ""
    call_to_action: str = ""


class CategoryIn(_In):
    key: str
    label: str
    color: str
    keywords: list[str] = []


class RegionIn(_In):
    country: str
    location: str


class RelevanceIn(_In):
    min_description_matches: int = 1
    require_title_and_keywords: bool = False


class NoiseGateIn(_In):
    staffing_agencies: list[str] = []
    recruiter_terms: list[str] = []


class TargetingIn(_In):
    categories: list[CategoryIn]
    fallback_category: str
    job_titles: list[str]
    keywords: list[str] = []
    technologies: list[str] = []
    regions: list[RegionIn]
    excluded_companies: list[str] = []
    competitors: list[str] = []
    relevance: RelevanceIn = RelevanceIn()
    noise_gate: NoiseGateIn = NoiseGateIn()


class DimensionIn(_In):
    key: str
    label: str
    weight: float
    rubric: str


class TierIn(_In):
    min_total: int
    label: str


class ScaleIn(_In):
    min: int
    max: int


class PackIn(_In):
    id: str
    name: str
    label: str
    scale: ScaleIn
    dimensions: list[DimensionIn]
    tiers: list[TierIn]


class ScoringIn(_In):
    active_pack: str
    packs: list[PackIn] = Field(min_length=1)


INPUTS: dict[str, type[_In]] = {
    "brand": BrandIn,
    "company": CompanyIn,
    "targeting": TargetingIn,
    "scoring": ScoringIn,
}

COMPANY_KEYS = ("name", "tagline", "website", "region", "sender", "services", "tone")


# ── fragments: a section turned into keys of its config file ──────────────────


def fragment(section: str, value: BaseModel, config: ConsultancyConfig) -> dict[str, Any]:
    """The config-file keys a section replaces, as ``{file: {key: value}}``."""
    data = value.model_dump(mode="json")
    if section == "brand":
        return {COMPANY_FILE: {"brand": data}}
    if section == "company":
        return {
            COMPANY_FILE: {
                **{k: data[k] for k in COMPANY_KEYS},
                "call_to_action": data["call_to_action"],
            }
        }
    if section == "targeting":
        search = config.signals.search.model_dump(mode="json")
        search["regions"] = data["regions"]
        # Keep the parts of noise_gate the dashboard doesn't edit (domain_patterns, llm_layer).
        noise_gate = config.signals.noise_gate.model_dump(mode="json")
        noise_gate.update(
            {
                "staffing_agencies": data["noise_gate"]["staffing_agencies"],
                "recruiter_terms": data["noise_gate"]["recruiter_terms"],
            }
        )
        keys = (
            "categories",
            "fallback_category",
            "job_titles",
            "keywords",
            "technologies",
            "excluded_companies",
            "competitors",
            "relevance",
        )
        return {
            SIGNALS_FILE: {**{k: data[k] for k in keys}, "search": search, "noise_gate": noise_gate}
        }
    if section == "scoring":
        incoming = {p["id"]: p for p in data["packs"]}
        unknown = sorted(set(incoming) - {p.id for p in config.scoring.packs})
        if unknown:
            raise SettingsInvalid(f"scoring: unknown pack {', '.join(unknown)}")
        packs = []
        for pack in config.scoring.packs:
            current = pack.model_dump(mode="json")
            if pack.id in incoming:
                edit = incoming[pack.id]
                current.update(
                    {k: edit[k] for k in ("name", "label", "scale", "dimensions", "tiers")}
                )
            packs.append(current)
        return {SCORING_FILE: {"active_pack": data["active_pack"], "packs": packs}}
    raise UnknownSection(section)


def merge(*layers: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for layer in layers:
        for name, keys in layer.items():
            out[name] = {**out.get(name, {}), **keys}
    return out


# ── storage ───────────────────────────────────────────────────────────────────


def _rows(db: Session) -> dict[str, Any]:
    return {row.section: json.loads(row.value) for row in db.query(models.WorkspaceSetting)}


def saved_overrides(db: Session) -> dict[str, dict[str, Any]]:
    rows = _rows(db)
    return merge(*(rows[s] for s in SECTIONS if s in rows))


def setup_complete(db: Session) -> bool:
    return bool(_rows(db).get(SETUP, {}).get("complete"))


def setup_row_complete(db: Session, workspace_id: int) -> bool:
    """Whether ``workspace_id`` finished setup, from any workspace's context (the scheduler)."""
    with tenancy.use(workspace_id):
        return setup_complete(db)


def _upsert(db: Session, section: str, value: Any) -> None:
    now = datetime.now(timezone.utc)
    row = db.get(models.WorkspaceSetting, (tenancy.current(), section))
    if row is None:
        db.add(models.WorkspaceSetting(section=section, value=json.dumps(value), updated_at=now))
    else:
        row.value = json.dumps(value)
        row.updated_at = now
    db.commit()


def apply_saved(db: Session) -> None:
    """Load the saved sections into the config loader (at startup). A database without the
    table yet (not migrated) has nothing saved. Saved settings that no longer fit the config
    files raise ConfigError naming the section, so the problem is never hidden."""
    try:
        rows = _rows(db)
    except (OperationalError, ProgrammingError):
        db.rollback()
        logger.warning("workspace_settings is missing; run the migrations to save settings")
        return
    overrides: dict[str, dict[str, Any]] = {}
    for section in SECTIONS:
        if section not in rows:
            continue
        overrides = merge(overrides, rows[section])
        try:
            loader.load_config(loader.config_path(), overrides)
        except ConfigError as exc:
            raise ConfigError(
                f"Saved settings ({section}) no longer fit the config files: {exc}. "
                f"Reset them with: python -m cli.settings reset {section}"
            ) from None
    loader.set_overrides(overrides)


def overrides_for(workspace_id: int) -> dict[str, dict[str, Any]]:
    """The config loader's provider (M40): a workspace's saved settings, read on first use."""
    import db as app_db

    with tenancy.use(workspace_id), app_db.SessionLocal() as session:
        try:
            return saved_overrides(session)
        except (OperationalError, ProgrammingError):
            session.rollback()
            return {}


def save(db: Session, section: str, raw: dict[str, Any]) -> ConsultancyConfig:
    """Validate a section against the full config, store it and reload. Raises
    SettingsInvalid (nothing is stored) or UnknownSection."""
    if section not in INPUTS:
        raise UnknownSection(section)
    from pydantic import ValidationError

    try:
        value = INPUTS[section].model_validate(raw)
    except ValidationError as exc:
        raise SettingsInvalid(_pydantic_message(section, exc)) from None
    config = loader.get_config()
    piece = fragment(section, value, config)
    rows = _rows(db)
    others = [rows[s] for s in SECTIONS if s in rows and s != section]
    overrides = merge(*others, piece)
    try:
        loader.load_config(loader.config_path(), overrides)
    except ConfigError as exc:
        raise SettingsInvalid(str(exc)) from None
    _upsert(db, section, piece)
    loader.set_overrides(overrides)
    return loader.get_config()


def reset(db: Session, section: str) -> None:
    """Forget a saved section; the config file's own values apply again."""
    row = db.get(models.WorkspaceSetting, (tenancy.current(), section))
    if row is not None:
        db.delete(row)
        db.commit()
    loader.set_overrides(saved_overrides(db))


def complete_setup(db: Session) -> None:
    _upsert(db, SETUP, {"complete": True})


def _pydantic_message(section: str, exc: Any) -> str:
    parts = []
    for error in exc.errors():
        where = ".".join(str(p) for p in error["loc"])
        parts.append(f"{section}.{where}: {error['msg']}")
    return "; ".join(parts)


# ── the view the dashboard reads ──────────────────────────────────────────────


def _rule_summary(rule: Rule) -> str:
    params = rule.params.model_dump()
    summaries = {
        "require_sender_identity": "Sender name and postal address in every email",
        "require_unsubscribe_link": "A working unsubscribe link in every email",
        "require_footer_text": f"The footer includes: {params.get('text', '')}",
        "suppression": "Never email an address that unsubscribed",
        "daily_send_cap": f"At most {params.get('max_per_day')} emails a day",
        "forbidden_phrases": "Blocks the phrases: " + ", ".join(params.get("phrases", [])),
        "require_verified_email": "Only verified addresses ("
        + ", ".join(params.get("allow", []))
        + ")",
    }
    return summaries.get(rule.type, rule.type)


def view(config: ConsultancyConfig, complete: bool) -> dict[str, Any]:
    company = config.company
    signals = config.signals
    return {
        "setup_complete": complete,
        "brand": company.brand.model_dump(mode="json"),
        "company": {
            **{k: getattr(company, k) for k in ("name", "tagline", "website", "region", "tone")},
            "call_to_action": company.call_to_action,
            "services": list(company.services),
            "sender": company.sender.model_dump(mode="json"),
        },
        "targeting": {
            "categories": [c.model_dump(mode="json") for c in signals.categories],
            "fallback_category": signals.fallback_category,
            "job_titles": list(signals.job_titles),
            "keywords": list(signals.keywords),
            "technologies": list(signals.technologies),
            "regions": [r.model_dump(mode="json") for r in signals.search.regions],
            "excluded_companies": list(signals.excluded_companies),
            "competitors": list(signals.competitors),
            "relevance": {
                "min_description_matches": signals.relevance.min_description_matches,
                "require_title_and_keywords": signals.relevance.require_title_and_keywords,
            },
            "noise_gate": {
                "staffing_agencies": list(signals.noise_gate.staffing_agencies),
                "recruiter_terms": list(signals.noise_gate.recruiter_terms),
            },
        },
        "scoring": {
            "active_pack": config.scoring.active_pack,
            "packs": [
                {
                    "id": p.id,
                    "name": p.name,
                    "label": p.label,
                    "scale": p.scale.model_dump(),
                    "dimensions": [
                        {
                            "key": d.key,
                            "label": d.label,
                            "weight": round(d.weight, 4),
                            "rubric": d.rubric,
                        }
                        for d in p.dimensions
                    ],
                    "tiers": [t.model_dump() for t in p.tiers],
                }
                for p in config.scoring.packs
            ],
        },
        "compliance": {
            "sender_region": config.compliance.region_for(company.region) or company.region,
            "regions": [
                {
                    "key": key,
                    "law": region.law,
                    "rules": [
                        {"id": r.id, "type": r.type, "summary": _rule_summary(r)}
                        for r in region.rules
                    ],
                }
                for key, region in config.compliance.regions.items()
            ],
            "footer_template": config.compliance.footer_template,
        },
    }
