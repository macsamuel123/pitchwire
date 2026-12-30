from datetime import datetime, timezone
from typing import Any, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

import models
import schemas
from consultancy.loader import get_config
from db import get_db
from services import (
    budget,
    buying_signals,  # noqa: E402
    dedupe,
    email_verifier,
    embedding_service,
    eval_labels,
    followups,
    lead_import,
    lead_status,
    matcher,
    noise_gate,
    pipeline,
    research_agent,
    scorer,
    signal_detector,
)
from services.dedupe import normalise_company  # noqa: E402

router = APIRouter(prefix="/leads", tags=["leads"])

MAX_PAGE_SIZE = 100


@router.get("/stats", response_model=schemas.PipelineStats)
def get_pipeline_stats(db: Session = Depends(get_db)):
    from services import overview

    return schemas.PipelineStats(**overview.stats(db))


@router.get("/", response_model=schemas.LeadPage)
def list_leads(
    status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """One page of leads, newest first, with the total for the filter (M14-C7)."""
    q = db.query(models.Lead)
    if status:
        try:
            q = q.filter(models.Lead.status == models.LeadStatus(status.upper()))
        except ValueError:
            raise HTTPException(status_code=422, detail=f"Invalid status: {status}")
    total = q.count()
    items = (
        q.order_by(models.Lead.created_at.desc(), models.Lead.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return schemas.LeadPage(
        items=_with_warmth(db, [schemas.LeadRead.model_validate(lead) for lead in items]),
        total=total,
        limit=limit,
        offset=offset,
    )


def _with_warmth(db: Session, reads: list[Any]) -> list[Any]:
    """Add each lead's company warmth from its buying signals (M49)."""
    keys = {normalise_company(r.company_name) for r in reads}
    warmths = buying_signals.warmth_for(db, keys)
    for r in reads:
        w = warmths.get(normalise_company(r.company_name))
        if w is not None:
            r.warmth, r.signal_kinds, r.signal_count = w.warmth, w.kinds, w.count
    return reads


def _detail(db: Session, lead: models.Lead) -> schemas.LeadDetail:
    detail = _with_warmth(db, [schemas.LeadDetail.model_validate(lead)])[0]
    detail.case_study_matches = [
        schemas.CaseStudyMatchRead(
            capability_id=m.capability_id,
            rank=m.rank,
            similarity_milli=m.similarity_milli,
            title=m.capability.asset_name,
            url=m.capability.url,
            outcome=m.capability.outcome,
        )
        for m in matcher.stored(db, lead.id)
    ]
    detail.stages = [schemas.LeadStageRead(**stage) for stage in pipeline.stages(db, lead.id)]
    detail.blacklisted_as = noise_gate.blacklist_match(
        db, lead.company_name, lead.company_domain or "", lead.job_url or ""
    )
    contact = db.query(models.ContactIntel).filter(models.ContactIntel.lead_id == lead.id).first()
    detail.contact_country = contact.country if contact else None
    if lead.contact_email:
        row = email_verifier.latest(db, lead.contact_email)
        detail.email_verification = (
            schemas.EmailVerificationRead.model_validate(row) if row else None
        )
    stored_score = scorer.latest(db, lead.id)
    detail.score = (
        schemas.LeadScoreRead.model_validate(scorer.describe(stored_score))
        if stored_score
        else None
    )
    label = eval_labels.get(db, lead.id)
    detail.eval_label = schemas.EvalLabelRead.model_validate(label) if label else None
    return detail


def _get_or_404(db: Session, lead_id: int) -> models.Lead:
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")
    return lead


@router.get("/{lead_id}", response_model=schemas.LeadDetail)
def get_lead(lead_id: int, db: Session = Depends(get_db)):
    """The lead plus its stored case-study matches and its score under the active pack."""
    return _detail(db, _get_or_404(db, lead_id))


@router.post("/import", response_model=schemas.LeadImportResult)
async def import_leads(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Create leads from a CSV (M20-C1). Their pipeline runs in the background as one run."""
    try:
        rows = lead_import.read_rows(await file.read(lead_import.MAX_BYTES + 1))
    except lead_import.LeadImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    result = lead_import.import_rows(db, rows)
    run_id = None
    if result.lead_ids:
        run_id = budget.create_run(lead_import.RUN_NAME)
        background.add_task(lead_import.run_pipelines, run_id, result.lead_ids)
    return schemas.LeadImportResult(
        created=result.created,
        skipped_duplicates=result.skipped_duplicates,
        rejected=result.rejected,
        run_id=run_id,
    )


@router.post("/{lead_id}/verify-email", response_model=schemas.LeadDetail)
@budget.run_scoped("api:verify_email")
async def verify_email(lead_id: int, db: Session = Depends(get_db)):
    """Check the contact's address now, even if a recent answer exists (M20-C3)."""
    lead = _get_or_404(db, lead_id)
    if not lead.contact_email:
        raise HTTPException(status_code=409, detail="This lead has no contact email")
    await email_verifier.verify(db, lead.contact_email, force=True)
    db.refresh(lead)
    return _detail(db, lead)


class ResearchApproval(BaseModel):
    removed_claims: List[int] = []
    angle: Optional[str] = None


def _research_target(db: Session, lead_id: int) -> models.Lead:
    lead = _get_or_404(db, lead_id)
    if lead.status in (models.LeadStatus.SENT, models.LeadStatus.REJECTED):
        raise HTTPException(
            status_code=409, detail=f"This lead is {lead.status.value}; its pitch is final"
        )
    return lead


def _brief_or_404(db: Session, lead_id: int) -> models.ResearchBrief:
    row = research_agent.latest(db, lead_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No research brief for this lead")
    return row


@router.get("/{lead_id}/research")
def get_research(lead_id: int, db: Session = Depends(get_db)):
    """The latest research brief, or null (M23-C8)."""
    _get_or_404(db, lead_id)
    row = research_agent.latest(db, lead_id)
    return {
        "brief": research_agent.as_dict(row) if row else None,
        "available": research_agent.enabled(),
        "auto_min_warmth": research_agent.settings().auto_min_warmth,
    }


@router.post("/{lead_id}/research/run")
@budget.run_scoped("api:research_run")
async def run_research(lead_id: int, db: Session = Depends(get_db)):
    """Research this company now, on tap. The brief waits for review before the pitch uses it."""
    lead = _research_target(db, lead_id)
    if not research_agent.enabled():
        raise HTTPException(status_code=409, detail="Research is off in this deployment's config")
    await pipeline.research_on_tap(db, lead)
    row = research_agent.latest(db, lead_id)
    return {
        "brief": research_agent.as_dict(row) if row else None,
        "available": True,
        "auto_min_warmth": research_agent.settings().auto_min_warmth,
    }


async def _review(db: Session, lead_id: int, status: str, edits: ResearchApproval | None):
    lead = _research_target(db, lead_id)
    row = _brief_or_404(db, lead_id)
    try:
        research_agent.review(
            db,
            row,
            status,
            removed_claims=edits.removed_claims if edits else None,
            angle=edits.angle if edits else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await pipeline.run_stage(db, lead, "pitch")
    return research_agent.as_dict(row)


@router.post("/{lead_id}/research/approve")
@budget.run_scoped("api:research_approve")
async def approve_research(lead_id: int, body: ResearchApproval, db: Session = Depends(get_db)):
    """Approve the brief (minus removed claims, with an edited angle) and write the pitch."""
    return await _review(db, lead_id, "approved", body)


@router.post("/{lead_id}/research/reject")
@budget.run_scoped("api:research_reject")
async def reject_research(lead_id: int, db: Session = Depends(get_db)):
    """Reject the brief and write the pitch without it (M23-C7)."""
    return await _review(db, lead_id, "rejected", None)


@router.post("/{lead_id}/research/rerun")
@budget.run_scoped("api:research_rerun")
async def rerun_research(lead_id: int, db: Session = Depends(get_db)):
    """Research the company again; the new brief waits for review."""
    lead = _research_target(db, lead_id)
    if not research_agent.enabled():
        raise HTTPException(status_code=409, detail="Research is off in this deployment's config")
    await pipeline.research_on_tap(db, lead)
    row = research_agent.latest(db, lead_id)
    return {"brief": research_agent.as_dict(row) if row else None}


@router.get("/{lead_id}/sequence")
def get_sequence(lead_id: int, db: Session = Depends(get_db)):
    """The first email and each follow-up, sent or to come (M21-C7)."""
    return followups.timeline(db, _get_or_404(db, lead_id))


@router.post("/{lead_id}/sequence/stop")
def stop_sequence(lead_id: int, db: Session = Depends(get_db)):
    """Stop the follow-ups for good and cancel open drafts (M21-C5)."""
    lead = _get_or_404(db, lead_id)
    followups.stop(db, lead, followups.STOPPED_BY_OPERATOR)
    return followups.timeline(db, lead)


@router.post("/{lead_id}/score", response_model=schemas.LeadDetail)
@budget.run_scoped("api:leads_score")
def score_lead(lead_id: int, db: Session = Depends(get_db)):
    """Score the lead with the active pack. A bad model reply leaves it unscored (stage failed)."""
    lead = _get_or_404(db, lead_id)
    scorer.score(db, lead)
    return _detail(db, lead)


@router.post("/{lead_id}/stages/{stage}/retry", response_model=schemas.LeadDetail)
@budget.run_scoped("api:stage_retry")
async def retry_stage(lead_id: int, stage: str, db: Session = Depends(get_db)):
    """Re-run one failed or skipped stage in a new run scope (M14-C6)."""
    lead = _get_or_404(db, lead_id)
    if stage not in pipeline.RETRYABLE:
        raise HTTPException(status_code=422, detail=f"Stage {stage!r} can't be retried")
    current = {s["stage"]: s["status"] for s in pipeline.stages(db, lead_id)}[stage]
    if current not in ("failed", "skipped"):
        raise HTTPException(
            status_code=409, detail=f"Stage {stage!r} is {current}; only failed or skipped retry"
        )
    await pipeline.run_stage(db, lead, stage)
    return _detail(db, lead)


def _reject_duplicate(db: Session, key: str | None, lead_id: int | None = None) -> None:
    """409 when another lead already has this company and job URL (M12-C9)."""
    if key is None:
        return
    query = db.query(models.Lead.id).filter(models.Lead.dedupe_key == key)
    if lead_id is not None:
        query = query.filter(models.Lead.id != lead_id)
    existing = query.first()
    if existing:
        raise HTTPException(
            status_code=409, detail=f"Lead {existing[0]} already has this company and job URL"
        )


@router.post("/", response_model=schemas.LeadRead, status_code=201)
@budget.run_scoped("api:leads_create")
def create_lead(body: schemas.LeadCreate, db: Session = Depends(get_db)):
    lead = models.Lead(**body.model_dump(exclude={"raw_jd"}), raw_jd=body.raw_jd)
    lead.dedupe_key = dedupe.lead_key(lead.company_name, lead.job_url)
    _reject_duplicate(db, lead.dedupe_key)
    if not lead.signal_category:
        lead.signal_category = signal_detector.classify(f"{lead.job_title} {body.raw_jd or ''}")
    lead.status = models.LeadStatus.DRAFT

    # Embed the job description when the embedding provider is allowed (else tags are used)
    if body.raw_jd and embedding_service.enabled():
        try:
            lead.jd_embedding = embedding_service.embed(body.raw_jd, "lead_embedding")
        except budget.BudgetExceeded:
            raise
        except Exception:
            pass

    db.add(lead)
    db.commit()
    db.refresh(lead)
    # A manual lead never went through the search or the noise gate.
    pipeline.init_stages(db, lead)
    for stage in ("search", "noise_gate"):
        pipeline.set_stage(db, lead.id, stage, "skipped", "Added by hand")
    matcher.match(db, lead)
    db.refresh(lead)
    return lead


@router.patch("/{lead_id}", response_model=schemas.LeadRead)
def update_lead(lead_id: int, body: schemas.LeadUpdate, db: Session = Depends(get_db)):
    """Edit a lead. Changing the pitch of an APPROVED lead puts it back to DRAFT (M14-C4)."""
    lead = _get_or_404(db, lead_id)
    changes = body.model_dump(exclude_unset=True)
    pitch_changed = (
        "draft_pitch_text" in changes and changes["draft_pitch_text"] != lead.draft_pitch_text
    )
    for field, value in changes.items():
        setattr(lead, field, value)
    key = dedupe.lead_key(lead.company_name, lead.job_url)
    if key != lead.dedupe_key:
        _reject_duplicate(db, key, lead.id)
        lead.dedupe_key = key
    if pitch_changed:
        lead_status.reset_to_draft(db, lead, "Pitch edited")
    lead.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(lead)
    return lead


@router.post("/{lead_id}/approve", response_model=schemas.LeadActionResponse)
def approve_lead(lead_id: int, db: Session = Depends(get_db)):
    lead = _get_or_404(db, lead_id)
    lead_status.transition(db, lead, models.LeadStatus.APPROVED, actor="operator")
    db.commit()
    return schemas.LeadActionResponse(
        id=lead_id,
        status=models.LeadStatus.APPROVED,
        message=f"Pitch for '{lead.company_name}' approved.",
    )


@router.post("/{lead_id}/reject", response_model=schemas.LeadActionResponse)
def reject_lead(
    lead_id: int,
    body: schemas.LeadRejectRequest = schemas.LeadRejectRequest(),
    db: Session = Depends(get_db),
):
    lead = _get_or_404(db, lead_id)
    lead_status.transition(
        db, lead, models.LeadStatus.REJECTED, actor="operator", detail=body.reason or None
    )
    lead.rejection_reason = body.reason
    db.commit()
    return schemas.LeadActionResponse(
        id=lead_id,
        status=models.LeadStatus.REJECTED,
        message=f"Lead '{lead.company_name}' rejected.",
    )


@router.post("/{lead_id}/eval-label", response_model=schemas.LeadDetail)
def set_eval_label(
    lead_id: int, body: schemas.EvalLabelIn, db: Session = Depends(get_db)
) -> schemas.LeadDetail:
    """Record the operator's correct answer for this lead (M65): the tier and signal it should
    get. These feed the eval harness alongside eval/leads.jsonl."""
    lead = _get_or_404(db, lead_id)
    try:
        eval_labels.set_label(db, lead.id, body.expected_tier, body.expected_signal, get_config())
    except eval_labels.EvalLabelInvalid as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _detail(db, lead)


@router.delete("/{lead_id}", status_code=204)
def delete_lead(lead_id: int, db: Session = Depends(get_db)):
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")
    db.delete(lead)
    db.commit()
