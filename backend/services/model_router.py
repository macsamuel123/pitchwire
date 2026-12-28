"""Difficulty routing (M55): which model tier each call uses, and why.

Call sites still say what they would like (``fast`` for quick classification, ``default`` for
writing). The router then applies, in order:

1. a tier pinned for the feature in ``company.yaml`` ``routing.features``;
2. ``default`` for features whose output a person will send (``routing.person_facing``);
3. ``default`` for a ``fast`` call whose prompt is longer than ``routing.long_input_chars``;
4. otherwise the tier the call site asked for.

The chosen tier and its reason are stored on the call's usage row and shown on the Spend page.
Model IDs still live only in ``llm.py`` and ``pricing.py``; config names tiers, never models.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from consultancy.loader import get_config

Tier = Literal["default", "fast"]

PINNED = "feature setting"
PERSON_FACING = "writes text a person sends"
LONG_INPUT = "long input"
AS_ASKED = "feature default"
CALLER = "model set by caller"  # the eval harness compares named models (M18)


@dataclass(frozen=True)
class Route:
    tier: Tier
    reason: str


def choose(feature: str, requested: Tier, prompt_chars: int) -> Route:
    cfg = get_config().company.routing
    if feature in cfg.features:
        return Route(cfg.features[feature], PINNED)
    if feature in cfg.person_facing:
        return Route("default", PERSON_FACING)
    if requested == "fast" and prompt_chars > cfg.long_input_chars:
        return Route("default", LONG_INPUT)
    return Route(requested, AS_ASKED)
