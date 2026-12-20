"""The content calendar (M24): list, draft, edit, approve and reject posts. HTTP only."""

from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db import get_db
from services import (
    budget,
    content,
    content_plan,
    content_research,
    media,
    publisher,
    social,
)

router = APIRouter(prefix="/content", tags=["content"])


class Social(BaseModel):
    id: int
    content_post_id: int
    text: str
    platforms: list[str]
    status: str
    warnings: list[str]
    results: Optional[list[dict[str, Optional[str]]]]
    error: Optional[str]
    max_chars: int
    created_at: datetime
    posted_at: Optional[datetime]


class SocialEdit(BaseModel):
    text: str


class Media(BaseModel):
    id: int
    content_post_id: int
    script: str
    status: str
    has_audio: bool
    has_video: bool
    audio_bytes: int
    video_bytes: int
    error: Optional[str]
    created_at: datetime
    updated_at: datetime


class MediaEdit(BaseModel):
    script: str


class Post(BaseModel):
    id: int
    kind: str
    status: str
    topic: str
    title: str
    slug: str
    summary: str
    body_markdown: str
    warnings: list[str]
    created_at: datetime
    updated_at: datetime
    reviewed_at: Optional[datetime]
    live: bool
    published_at: Optional[datetime]
    published_url: Optional[str]
    checks: Optional[list[dict[str, str]]]
    social: list[Social] = []
    media: list[Media] = []


class Topic(BaseModel):
    id: int
    topic: str
    reason: str
    source_url: Optional[str]
    status: str
    created_at: datetime


class Slot(BaseModel):
    id: int
    due_on: date
    topic: str
    headline: str
    angle: str
    status: str
    post_id: Optional[int]


class PlanRequest(BaseModel):
    count: int = 4


class SlotEdit(BaseModel):
    headline: str
    angle: str
    due_on: date


class Calendar(BaseModel):
    enabled: bool
    cadence_days: int
    topics: list[str]
    next_due_at: Optional[datetime]
    publish_enabled: bool
    research_enabled: bool
    proposals: list[Topic]
    plan_approval: bool
    plan: list[Slot]
    social_enabled: bool
    social_platforms: list[str]
    media_enabled: bool
    posts: list[Post]


class DraftRequest(BaseModel):
    topic: Optional[str] = None


class EditRequest(BaseModel):
    title: str
    summary: str
    body_markdown: str


def _post(db: Session, post_id: int):  # type: ignore[no-untyped-def]
    try:
        return content.get(db, post_id)
    except content.ContentNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _out(post) -> Post:  # type: ignore[no-untyped-def]
    from sqlalchemy.orm import object_session

    session = object_session(post)
    rows = social.for_post(session, post.id) if session is not None else []
    clips = media.for_post(session, post.id) if session is not None else []
    return Post.model_validate(
        {
            **content.as_dict(post),
            "social": [social.as_dict(r) for r in rows],
            "media": [media.as_dict(m) for m in clips],
        }
    )


@router.get("/", response_model=Calendar)
def calendar(db: Session = Depends(get_db)) -> Calendar:
    cfg = content.settings()
    return Calendar(
        enabled=cfg.enabled,
        cadence_days=cfg.cadence_days,
        topics=content_research.known_topics(db),
        next_due_at=content.next_due_at(db),
        publish_enabled=content.publish_enabled(),
        research_enabled=cfg.enabled and cfg.research.enabled,
        plan_approval=cfg.require_plan_approval,
        social_enabled=cfg.enabled and cfg.social.enabled,
        social_platforms=list(cfg.social.platforms),
        media_enabled=cfg.enabled and cfg.media.enabled,
        plan=[Slot.model_validate(content_plan.as_dict(s)) for s in content_plan.slots(db)],
        proposals=[
            Topic.model_validate(content_research.topic_dict(t))
            for t in content_research.proposals(db)
        ],
        posts=[_out(p) for p in content.posts(db)],
    )


@router.post("/draft", response_model=Post)
@budget.run_scoped("api:content_draft")
def draft(body: DraftRequest, db: Session = Depends(get_db)) -> Post:
    try:
        return _out(content.draft(db, body.topic))
    except content.ContentDisabled as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.put("/{post_id}", response_model=Post)
def edit(post_id: int, body: EditRequest, db: Session = Depends(get_db)) -> Post:
    post = _post(db, post_id)
    try:
        content.update(db, post, body.title, body.summary, body.body_markdown)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _out(post)


@router.post("/{post_id}/approve", response_model=Post)
def approve(post_id: int, db: Session = Depends(get_db)) -> Post:
    post = _post(db, post_id)
    content.approve(db, post)
    return _out(post)


@router.post("/{post_id}/reject", response_model=Post)
def reject(post_id: int, db: Session = Depends(get_db)) -> Post:
    post = _post(db, post_id)
    content.reject(db, post)
    return _out(post)


@router.post("/{post_id}/publish", response_model=Post)
def publish(post_id: int, db: Session = Depends(get_db)) -> Post:
    post = _post(db, post_id)
    try:
        content.publish(db, post)
    except publisher.PublishNotConfigured as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _out(post)


@router.post("/{post_id}/unpublish", response_model=Post)
def unpublish(post_id: int, db: Session = Depends(get_db)) -> Post:
    post = _post(db, post_id)
    try:
        content.unpublish(db, post)
    except publisher.PublishNotConfigured as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _out(post)


@router.post("/topics/propose", response_model=list[Topic])
@budget.run_scoped("api:content_topics")
def propose_topics(db: Session = Depends(get_db)) -> list[Topic]:
    try:
        rows = content_research.propose(db)
    except content_research.ResearchDisabled as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return [Topic.model_validate(content_research.topic_dict(t)) for t in rows]


def _review_topic(db: Session, topic_id: int, accept: bool) -> Topic:
    try:
        row = content_research.review_topic(db, topic_id, accept)
    except content_research.TopicNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Topic.model_validate(content_research.topic_dict(row))


@router.post("/topics/{topic_id}/accept", response_model=Topic)
def accept_topic(topic_id: int, db: Session = Depends(get_db)) -> Topic:
    return _review_topic(db, topic_id, True)


@router.post("/topics/{topic_id}/reject", response_model=Topic)
def reject_topic(topic_id: int, db: Session = Depends(get_db)) -> Topic:
    return _review_topic(db, topic_id, False)


@router.post("/{post_id}/check", response_model=Post)
@budget.run_scoped("api:content_check")
def check(post_id: int, db: Session = Depends(get_db)) -> Post:
    post = _post(db, post_id)
    content.run_check(db, post)
    return _out(post)


def _slot(db: Session, slot_id: int):  # type: ignore[no-untyped-def]
    try:
        return content_plan.get(db, slot_id)
    except content_plan.SlotNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _slot_out(slot) -> Slot:  # type: ignore[no-untyped-def]
    return Slot.model_validate(content_plan.as_dict(slot))


@router.post("/plan", response_model=list[Slot])
@budget.run_scoped("api:content_plan")
def plan(body: PlanRequest, db: Session = Depends(get_db)) -> list[Slot]:
    try:
        return [_slot_out(s) for s in content_plan.propose(db, body.count)]
    except content.ContentDisabled as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.put("/plan/{slot_id}", response_model=Slot)
def edit_slot(slot_id: int, body: SlotEdit, db: Session = Depends(get_db)) -> Slot:
    slot = _slot(db, slot_id)
    try:
        content_plan.edit(db, slot, body.headline, body.angle, body.due_on)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _slot_out(slot)


@router.post("/plan/{slot_id}/approve", response_model=Slot)
def approve_slot(slot_id: int, db: Session = Depends(get_db)) -> Slot:
    slot = _slot(db, slot_id)
    content_plan.review(db, slot, True)
    return _slot_out(slot)


@router.post("/plan/{slot_id}/reject", response_model=Slot)
def reject_slot(slot_id: int, db: Session = Depends(get_db)) -> Slot:
    slot = _slot(db, slot_id)
    content_plan.review(db, slot, False)
    return _slot_out(slot)


@router.post("/plan/{slot_id}/write", response_model=Post)
@budget.run_scoped("api:content_write")
def write_slot(slot_id: int, db: Session = Depends(get_db)) -> Post:
    slot = _slot(db, slot_id)
    return _out(content_plan.write(db, slot))


def _social(db: Session, social_id: int):  # type: ignore[no-untyped-def]
    try:
        return social.get(db, social_id)
    except social.SocialNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _social_out(row) -> Social:  # type: ignore[no-untyped-def]
    return Social.model_validate(social.as_dict(row))


@router.post("/{post_id}/social", response_model=Social)
@budget.run_scoped("api:content_social")
def draft_social(post_id: int, db: Session = Depends(get_db)) -> Social:
    post = _post(db, post_id)
    try:
        return _social_out(social.draft(db, post))
    except social.SocialDisabled as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.put("/social/{social_id}", response_model=Social)
def edit_social(social_id: int, body: SocialEdit, db: Session = Depends(get_db)) -> Social:
    row = _social(db, social_id)
    try:
        social.edit(db, row, body.text)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _social_out(row)


@router.post("/social/{social_id}/approve", response_model=Social)
def approve_social(social_id: int, db: Session = Depends(get_db)) -> Social:
    row = _social(db, social_id)
    social.review(db, row, True)
    return _social_out(row)


@router.post("/social/{social_id}/reject", response_model=Social)
def reject_social(social_id: int, db: Session = Depends(get_db)) -> Social:
    row = _social(db, social_id)
    social.review(db, row, False)
    return _social_out(row)


@router.post("/social/{social_id}/post", response_model=Social)
@budget.run_scoped("api:content_social_post")
def post_social(social_id: int, db: Session = Depends(get_db)) -> Social:
    row = _social(db, social_id)
    try:
        social.post(db, row)
    except social.SocialDisabled as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _social_out(row)


def _media(db: Session, media_id: int):  # type: ignore[no-untyped-def]
    try:
        return media.get(db, media_id)
    except media.MediaNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _media_out(row) -> Media:  # type: ignore[no-untyped-def]
    return Media.model_validate(media.as_dict(row))


@router.post("/{post_id}/media", response_model=Media)
@budget.run_scoped("api:content_narration")
def draft_narration(post_id: int, db: Session = Depends(get_db)) -> Media:
    post = _post(db, post_id)
    try:
        return _media_out(media.draft_script(db, post))
    except media.MediaDisabled as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.put("/media/{media_id}", response_model=Media)
def edit_narration(media_id: int, body: MediaEdit, db: Session = Depends(get_db)) -> Media:
    row = _media(db, media_id)
    try:
        media.edit(db, row, body.script)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _media_out(row)


@router.post("/media/{media_id}/approve", response_model=Media)
def approve_narration(media_id: int, db: Session = Depends(get_db)) -> Media:
    row = _media(db, media_id)
    media.review_script(db, row, True)
    return _media_out(row)


@router.post("/media/{media_id}/reject", response_model=Media)
def reject_narration(media_id: int, db: Session = Depends(get_db)) -> Media:
    row = _media(db, media_id)
    media.review_script(db, row, False)
    return _media_out(row)


@router.post("/media/{media_id}/produce", response_model=Media)
@budget.run_scoped("api:content_media")
def produce_media(media_id: int, db: Session = Depends(get_db)) -> Media:
    row = _media(db, media_id)
    post = _post(db, row.content_post_id)
    try:
        media.produce(db, row, post)
    except media.MediaDisabled as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _media_out(row)


@router.post("/media/{media_id}/final", response_model=Media)
def approve_video(media_id: int, db: Session = Depends(get_db)) -> Media:
    row = _media(db, media_id)
    media.approve_final(db, row)
    return _media_out(row)


def _download(data: bytes | None, media_type: str, filename: str) -> Response:
    if data is None:
        raise HTTPException(status_code=404, detail="Not made yet")
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.get("/media/{media_id}/audio")
def download_audio(media_id: int, db: Session = Depends(get_db)) -> Response:
    row = _media(db, media_id)
    return _download(row.audio, "audio/mpeg", f"narration-{row.id}.mp3")


@router.get("/media/{media_id}/video")
def download_video(media_id: int, db: Session = Depends(get_db)) -> Response:
    row = _media(db, media_id)
    return _download(row.video, "video/mp4", f"video-{row.id}.mp4")
