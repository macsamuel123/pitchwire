"""The content calendar (M24): list, draft, edit, approve and reject posts. HTTP only."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db import get_db
from services import budget, content, content_research, publisher

router = APIRouter(prefix="/content", tags=["content"])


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


class Topic(BaseModel):
    id: int
    topic: str
    reason: str
    source_url: Optional[str]
    status: str
    created_at: datetime


class Calendar(BaseModel):
    enabled: bool
    cadence_days: int
    topics: list[str]
    next_due_at: Optional[datetime]
    publish_enabled: bool
    research_enabled: bool
    proposals: list[Topic]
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
    return Post.model_validate(content.as_dict(post))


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
