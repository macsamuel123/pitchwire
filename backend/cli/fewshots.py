"""``make fewshots``: export human-approved drafts as few-shot / distillation examples.

Every lead whose pitch a person approved (``APPROVED`` or ``SENT``) is a labelled
example: the context the model was given, the draft it produced, and the fact that a
human said yes. This writes those (input -> output) pairs to a JSONL file you can drop
into a cheaper or open model's prompt as few-shots, or grow into a fine-tuning set.

Usage::

    python -m cli.fewshots [--source pitch|outreach|both] [--out PATH]
                           [--limit N] [--workspace ID] [--include-rejected]

Emails and phone numbers are masked (same scrubber as the Langfuse traces), so the
file carries tone and structure, not customer PII. ``--include-rejected`` also emits
rejected drafts, tagged ``label: "rejected"``, as negative examples.

Exit codes: 0 done, 1 nothing to export (no approved drafts yet).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

import db
import models
import tenancy
from services import llm

DEFAULT_OUT = "fewshots.jsonl"
# A pitch counts as a positive example once a person has approved it; SENT is approved-and-sent.
APPROVED_LEAD = (models.LeadStatus.APPROVED, models.LeadStatus.SENT)
APPROVED_OUTREACH = (models.OutreachStatus.APPROVED, models.OutreachStatus.SENT)


def _mask(value: Any) -> Any:
    """Scrub emails/phones from strings; recurse through lists (e.g. tech_stack)."""
    if isinstance(value, str):
        return llm.mask_text(value)
    if isinstance(value, (list, tuple)):
        return [_mask(v) for v in value]
    return value


def _lead_rows(
    session: Session, *, include_rejected: bool, limit: int | None
) -> list[dict[str, Any]]:
    wanted = list(APPROVED_LEAD) + ([models.LeadStatus.REJECTED] if include_rejected else [])
    stmt = (
        select(models.Lead)
        .where(models.Lead.status.in_(wanted))
        .where(models.Lead.draft_pitch_text.isnot(None))
        .order_by(models.Lead.created_at)
    )
    rows: list[dict[str, Any]] = []
    for lead in session.scalars(stmt):
        draft = (lead.draft_pitch_text or "").strip()
        if not draft:
            continue
        rows.append(
            {
                "source": "pitch",
                "label": "rejected" if lead.status is models.LeadStatus.REJECTED else "approved",
                "input": _mask(
                    {
                        "company": lead.company_name,
                        "job_title": lead.job_title,
                        "signal": lead.signal_category,
                        "tech_stack": lead.tech_stack or [],
                        "pain_point": lead.pain_point_summary,
                    }
                ),
                "output": llm.mask_text(draft),
                "created_at": lead.created_at.isoformat() if lead.created_at else None,
            }
        )
        if limit is not None and len(rows) >= limit:
            break
    return rows


def _outreach_rows(
    session: Session, *, include_rejected: bool, limit: int | None
) -> list[dict[str, Any]]:
    wanted = list(APPROVED_OUTREACH) + (
        [models.OutreachStatus.CANCELLED] if include_rejected else []
    )
    stmt = (
        select(models.Outreach)
        .where(models.Outreach.outreach_status.in_(wanted))
        .order_by(models.Outreach.created_at)
    )
    rows: list[dict[str, Any]] = []
    for item in session.scalars(stmt):
        draft = (item.draft_text or "").strip()
        if not draft:
            continue
        lead = item.lead
        rejected = item.outreach_status is models.OutreachStatus.CANCELLED
        rows.append(
            {
                "source": "outreach",
                "label": "rejected" if rejected else "approved",
                "step": item.step,
                "input": _mask(
                    {
                        "company": lead.company_name if lead else None,
                        "job_title": lead.job_title if lead else None,
                        "pain_point": lead.pain_point_summary if lead else None,
                        "subject": item.subject,
                    }
                ),
                "output": llm.mask_text(draft),
                "created_at": item.created_at.isoformat() if item.created_at else None,
            }
        )
        if limit is not None and len(rows) >= limit:
            break
    return rows


def collect(
    session: Session,
    *,
    source: str = "pitch",
    include_rejected: bool = False,
    workspace_id: int | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Gather approved (and optionally rejected) draft examples, PII masked.

    Queries are scoped to one workspace by ``tenancy`` (the default, workspace 1, for a
    self-hosted deployment); ``workspace_id`` selects a different one.
    """
    scope = tenancy.use(workspace_id) if workspace_id is not None else contextlib.nullcontext()
    rows: list[dict[str, Any]] = []
    with scope:
        if source in ("pitch", "both"):
            rows += _lead_rows(session, include_rejected=include_rejected, limit=limit)
        if source in ("outreach", "both"):
            rows += _outreach_rows(session, include_rejected=include_rejected, limit=limit)
    return rows


def write_jsonl(rows: list[dict[str, Any]], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return len(rows)


def parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m cli.fewshots", description=__doc__.split("\n")[0]
    )
    parser.add_argument("--source", choices=["pitch", "outreach", "both"], default="pitch")
    parser.add_argument("--out", default=DEFAULT_OUT, help=f"output JSONL (default: {DEFAULT_OUT})")
    parser.add_argument("--limit", type=int, default=None, help="at most N examples per source")
    parser.add_argument("--workspace", type=int, default=None, help="only this workspace id")
    parser.add_argument(
        "--include-rejected",
        action="store_true",
        help="also emit rejected drafts as negative examples",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse(sys.argv[1:] if argv is None else argv)
    with db.SessionLocal() as session:
        rows = collect(
            session,
            source=args.source,
            include_rejected=args.include_rejected,
            workspace_id=args.workspace,
            limit=args.limit,
        )
    if not rows:
        print(
            "No approved drafts to export yet. Approve some pitches first, then re-run.",
            file=sys.stderr,
        )
        return 1
    count = write_jsonl(rows, Path(args.out))
    approved = sum(1 for r in rows if r["label"] == "approved")
    rejected = count - approved
    tail = f" ({rejected} rejected)" if rejected else ""
    print(f"Wrote {count} example(s){tail} to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
