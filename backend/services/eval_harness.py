"""The eval harness (M18): run the labelled leads in ``eval/leads.jsonl`` through each model and
scoring-prompt variant, and measure how often the tier and signal match the labels.

Each variant is a (model, prompt variant) pair. A prompt variant ``x`` is the template
``prompts/scoring_x.j2``; ``default`` is the scoring prompt the pipeline uses. Every call goes
through ``llm.complete`` with ``feature="eval"``, so it is capped, recorded and traced like any
other call, and must run inside one run scope (``cli.eval`` opens ``cron:eval``). Each lead's
result is posted to its Langfuse trace as two scores, ``tier_match`` and ``signal_match``.

Signals come from the keyword classifier (``signal_detector``), which no model touches, so its
accuracy is the same for every variant; it is printed per variant so one table shows both.
Nothing is stored in the leads tables: an eval lead is never a real lead.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

import models
from consultancy.loader import ConsultancyConfig, eval_label_problems, get_config
from consultancy.schema import EvalLead
from services import budget, llm, prompts, scorer, signal_detector
from services.errors import ProviderError, ProviderUnavailable

logger = logging.getLogger(__name__)

FEATURE = "eval"
DEFAULT_VARIANT = "default"


class EvalError(ValueError):
    """The eval can't start: no labelled leads, a label the config can't produce, or a prompt
    variant with no template."""


@dataclass
class LeadResult:
    lead_id: str
    expected_tier: str
    tier: str | None  # None when the reply couldn't be scored
    expected_signal: str
    signal: str
    cost_micros: int

    @property
    def tier_ok(self) -> bool:
        return self.tier == self.expected_tier

    @property
    def signal_ok(self) -> bool:
        return self.signal == self.expected_signal


@dataclass
class VariantResult:
    model: str
    prompt_variant: str
    leads: list[LeadResult] = field(default_factory=list)

    @property
    def name(self) -> str:
        return f"{self.model} / {self.prompt_variant}"

    @property
    def tier_hits(self) -> int:
        return sum(r.tier_ok for r in self.leads)

    @property
    def signal_hits(self) -> int:
        return sum(r.signal_ok for r in self.leads)

    @property
    def failed(self) -> int:
        return sum(r.tier is None for r in self.leads)

    @property
    def cost_micros(self) -> int:
        return sum(r.cost_micros for r in self.leads)

    @property
    def cost_per_lead_micros(self) -> int:
        return round(self.cost_micros / len(self.leads)) if self.leads else 0


def template_for(variant: str) -> str:
    return "scoring.j2" if variant == DEFAULT_VARIANT else f"scoring_{variant}.j2"


def eval_leads(config: ConsultancyConfig, db: Session | None = None) -> list[EvalLead]:
    """The labelled leads to evaluate: the config file plus, when a session is given, the labels
    collected in the dashboard (M65)."""
    from services import eval_labels

    leads = list(config.eval_leads)
    if db is not None:
        leads += eval_labels.as_eval_leads(db, config)
    return leads


def check(config: ConsultancyConfig, variants: list[str], db: Session | None = None) -> None:
    """Raise EvalError before any call when the eval can't run as asked."""
    if not eval_leads(config, db):
        raise EvalError(
            f"{config.path}/eval/leads.jsonl has no labelled leads, and none were saved in the "
            "dashboard"
        )
    problems = eval_label_problems(config)
    if problems:
        raise EvalError("\n".join(problems))
    available = set(prompts.templates())
    for variant in variants:
        template = template_for(variant)
        if template not in available:
            raise EvalError(
                f"prompt variant {variant!r} has no template backend/prompts/{template}"
            )


def _lead(item: EvalLead) -> models.Lead:
    """A throwaway Lead the prompt builders can read. It is never added to a session."""
    return models.Lead(
        company_name=item.company_name,
        company_domain=item.company_domain,
        job_title=item.job_title,
        raw_jd=item.job_description,
    )


def run_lead(item: EvalLead, model: str, variant: str, config: ConsultancyConfig) -> LeadResult:
    pack = config.scoring.active()
    signal = signal_detector.classify(f"{item.job_title}\n{item.job_description}", config.signals)
    prompt = scorer.build_prompt(_lead(item), pack, template_for(variant))
    tier: str | None = None
    try:
        raw = llm.complete(
            FEATURE,
            prompt,
            max_tokens=scorer.SCORING_MAX_TOKENS,
            tier="fast",
            model=model,
        )
        tier = scorer.tier_for(scorer.total_for(scorer.parse_reply(raw, pack), pack), pack)
    except ProviderUnavailable:
        raise  # no key, a refused key or no connection: every other lead would fail too (M58)
    except (scorer.ScoringError, ProviderError) as exc:
        logger.warning("Eval lead %s failed on %s/%s: %s", item.id, model, variant, exc)
    call = llm.last_call()
    cost = call.cost_micros if call and call.feature == FEATURE else 0
    result = LeadResult(item.id, item.expected_tier, tier, item.expected_signal, signal, cost)
    if call and call.feature == FEATURE:
        note = f"{item.id}: {model} / {variant}"
        llm.post_score(call, "tier_match", 1.0 if result.tier_ok else 0.0, note)
        llm.post_score(call, "signal_match", 1.0 if result.signal_ok else 0.0, note)
    return result


def run(
    models_: list[str],
    variants: list[str],
    limit: int | None = None,
    db: Session | None = None,
) -> list[VariantResult]:
    """Every lead through every (model, variant). Needs a run scope. A tripped cap
    (``budget.BudgetExceeded``), a provider that can't be used (``ProviderUnavailable``) or
    Ctrl-C (``KeyboardInterrupt``) is re-raised with the results so far on ``exc.partial``;
    the run scope marks the run ``budget_exceeded`` or ``failed``."""
    config = get_config()
    check(config, variants, db)
    all_leads = eval_leads(config, db)
    leads = all_leads[:limit] if limit else all_leads
    results: list[VariantResult] = []
    try:
        for model in models_:
            for variant in variants:
                current = VariantResult(model, variant)
                results.append(current)
                for item in leads:
                    current.leads.append(run_lead(item, model, variant, config))
    except (budget.BudgetExceeded, ProviderUnavailable, KeyboardInterrupt) as exc:
        setattr(exc, "partial", results)  # noqa: B010 -- read back by cli.eval
        raise
    return results


def report(results: list[VariantResult]) -> str:
    """One line per variant: tier accuracy, signal accuracy, failures and cost per lead."""
    lines = [
        f"{'variant':<40} {'tier':>12} {'signal':>12} {'failed':>7} {'$/lead':>10}",
    ]
    for r in results:
        n = len(r.leads)
        lines.append(
            f"{r.name:<40} {_pct(r.tier_hits, n):>12} {_pct(r.signal_hits, n):>12} "
            f"{r.failed:>7} {'$' + format(r.cost_per_lead_micros / 1_000_000, '.6f'):>10}"
        )
    return "\n".join(lines)


def misses(results: list[VariantResult]) -> str:
    """The leads each variant got wrong, so the label or the prompt can be looked at."""
    lines = []
    for r in results:
        for lead in r.leads:
            if not lead.tier_ok:
                lines.append(
                    f"  {r.name}: {lead.lead_id}: tier {lead.tier or 'unscored'} "
                    f"(expected {lead.expected_tier})"
                )
            if not lead.signal_ok:
                lines.append(
                    f"  {r.name}: {lead.lead_id}: signal {lead.signal} "
                    f"(expected {lead.expected_signal})"
                )
    return "\n".join(lines)


def _pct(hits: int, total: int) -> str:
    return f"{hits}/{total} {round(100 * hits / total) if total else 0}%"
