"""Prompt optimizer: generate improved scoring-prompt variants, score them on the labelled
leads, and keep the best. It builds on the eval harness (M18).

A strong model rewrites the wording of ``prompts/scoring.j2`` while keeping every Jinja tag in
place (the config fills those in). Each candidate is written to a temporary ``scoring_cand*.j2``
variant, validated to render, scored by the harness, and the temporary files are removed when
the run ends. Nothing is written into the tracked prompts on its own: the winning candidate's
source is returned for the operator to review and paste into ``scoring.j2`` by hand.

Every call goes through ``llm.complete`` inside the caller's run scope, so it is capped,
recorded and traced like any other call. The CLI (``cli.optimize``) opens ``cron:optimize``.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from jinja2 import TemplateError

import models
from consultancy.loader import ConsultancyConfig, get_config
from consultancy.schema import EvalLead
from services import eval_harness, llm, prompts, scorer

logger = logging.getLogger(__name__)

FEATURE = "optimize"
# Candidate variant names; template_for("cand0") is "scoring_cand0.j2". These temporary
# templates are written next to the real prompts and removed when the run ends.
CANDIDATE_PREFIX = "cand"
PROPOSE_MAX_TOKENS = 4000
_CANDIDATE_RE = re.compile(r"<candidate>\s*(.*?)\s*</candidate>", re.S)


class OptimizeError(ValueError):
    """The optimizer can't run: no labelled leads, no candidates, or none that render."""


@dataclass
class OptimizeResult:
    results: list[eval_harness.VariantResult]  # the default variant plus every candidate scored
    best_variant: str
    best_source: str | None  # the winning candidate's template source, or None if default won


def base_source() -> str:
    """The current scoring template's raw Jinja source."""
    path = prompts.PROMPTS_DIR / eval_harness.template_for(eval_harness.DEFAULT_VARIANT)
    return path.read_text(encoding="utf-8")


def propose(misses_text: str, count: int, model: str) -> list[str]:
    """Ask the model for ``count`` reworded templates; return the ones it wrapped in tags."""
    meta = prompts.render("optimize.j2", base_source=base_source(), misses=misses_text, count=count)
    raw = llm.complete(FEATURE, meta, max_tokens=PROPOSE_MAX_TOKENS, tier="default", model=model)
    return [match.strip() for match in _CANDIDATE_RE.findall(raw)]


def _sample_lead(config: ConsultancyConfig) -> models.Lead:
    item: EvalLead = config.eval_leads[0]
    return models.Lead(
        company_name=item.company_name,
        company_domain=item.company_domain,
        job_title=item.job_title,
        raw_jd=item.job_description,
    )


def _renders(variant: str, config: ConsultancyConfig) -> bool:
    """Whether a candidate variant template renders with real lead variables."""
    try:
        scorer.build_prompt(
            _sample_lead(config), config.scoring.active(), eval_harness.template_for(variant)
        )
        return True
    except (TemplateError, ValueError) as exc:
        logger.warning("candidate %s did not render, dropping it: %s", variant, exc)
        return False


def optimize(
    count: int = 3, models_: list[str] | None = None, limit: int | None = None
) -> OptimizeResult:
    """Score the default prompt, propose reworded candidates, score the ones that render, and
    return the best. Must run inside a run scope (``cli.optimize`` opens one)."""
    config = get_config()
    if not config.eval_leads:
        raise OptimizeError(f"{config.path}/eval/leads.jsonl has no labelled leads to score")
    score_models = models_ or [llm.model_for("fast")]
    writer_model = llm.model_for("default")

    # 1. Baseline: score the current prompt so we can show the model what it gets wrong.
    baseline = eval_harness.run(score_models, [eval_harness.DEFAULT_VARIANT], limit)
    candidates = propose(eval_harness.misses(baseline), count, writer_model)
    if not candidates:
        raise OptimizeError("the model returned no candidate prompts")

    written: list[tuple[str, str]] = []  # (variant name, source) for candidates that render
    paths = []
    try:
        for i, source in enumerate(candidates):
            variant = f"{CANDIDATE_PREFIX}{i}"
            path = prompts.PROMPTS_DIR / eval_harness.template_for(variant)
            path.write_text(source, encoding="utf-8")
            paths.append(path)
            if _renders(variant, config):
                written.append((variant, source))
            else:
                path.unlink(missing_ok=True)
        if not written:
            raise OptimizeError("no candidate rendered correctly; keeping the current prompt")

        # 2. Score the default prompt and the surviving candidates together, on one set.
        variants = [eval_harness.DEFAULT_VARIANT] + [name for name, _ in written]
        results = eval_harness.run(score_models, variants, limit)

        # 3. Best = most tier hits, breaking ties by lower cost.
        best = max(results, key=lambda r: (r.tier_hits, -r.cost_micros))
        best_source = next((src for name, src in written if name == best.prompt_variant), None)
        return OptimizeResult(results, best.prompt_variant, best_source)
    finally:
        for path in paths:
            path.unlink(missing_ok=True)
