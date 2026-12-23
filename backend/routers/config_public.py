"""GET /config/public: the parts of the consultancy config the UI needs (M6).

Only display fields leave the server: never banned strings, rubrics, compliance rules,
provider lists or env values.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from consultancy.loader import accent_hex, get_config
from services.sources import SOURCES

router = APIRouter(prefix="/config", tags=["config"])


class PublicCompany(BaseModel):
    name: str
    tagline: str
    website: str
    sender_name: str
    sender_email: str


class PublicSignal(BaseModel):
    key: str
    label: str
    color: str


class PublicDimension(BaseModel):
    key: str
    label: str


class PublicTier(BaseModel):
    min_total: int
    label: str


class PublicScale(BaseModel):
    min: int
    max: int


class PublicScoring(BaseModel):
    pack_id: str
    name: str
    scale: PublicScale
    label: str
    dimensions: list[PublicDimension]
    tiers: list[PublicTier]


class PublicSource(BaseModel):
    key: str
    label: str
    configured: bool


class PublicBrand(BaseModel):
    app_name: str
    logo_url: str
    accent: str
    accent_hex: str


class PublicConfig(BaseModel):
    brand: PublicBrand
    company: PublicCompany
    signals: list[PublicSignal]
    fallback_signal: str
    scoring: PublicScoring
    sources: list[PublicSource]


@router.get("/public", response_model=PublicConfig)
def public_config() -> PublicConfig:
    config = get_config()
    company = config.company
    pack = config.scoring.active()
    return PublicConfig(
        brand=PublicBrand(
            **company.brand.model_dump(), accent_hex=accent_hex(company.brand.accent)
        ),
        company=PublicCompany(
            name=company.name,
            tagline=company.tagline,
            website=company.website,
            sender_name=company.sender.name,
            sender_email=company.sender.email,
        ),
        signals=[
            PublicSignal(key=c.key, label=c.label, color=c.color) for c in config.signals.categories
        ],
        fallback_signal=config.signals.fallback_category,
        scoring=PublicScoring(
            pack_id=pack.id,
            name=pack.name,
            scale=PublicScale(min=pack.scale.min, max=pack.scale.max),
            label=pack.label,
            dimensions=[PublicDimension(key=d.key, label=d.label) for d in pack.dimensions],
            tiers=[PublicTier(min_total=t.min_total, label=t.label) for t in pack.tiers],
        ),
        sources=[
            PublicSource(key=s.key, label=s.label, configured=s.configured()) for s in SOURCES
        ],
    )
