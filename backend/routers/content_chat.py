"""The content assistant's chats (M44). Sending a message runs the agent, so it is capped and
recorded under one run scope; the agent only ever creates or edits drafts."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from db import get_db
from services import budget, content, content_agent

router = APIRouter(prefix="/content/chats", tags=["content"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=content_agent.MESSAGE_CHARS)
    post_id: int | None = None


class ChatSummary(BaseModel):
    id: int
    title: str
    updated_at: str


def _chat(db: Session, chat_id: int) -> Any:
    try:
        return content_agent.get_chat(db, chat_id)
    except content_agent.ChatNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _send(db: Session, chat_id: int | None, body: ChatRequest) -> dict[str, object]:
    try:
        chat = content_agent.send(db, chat_id, body.message, body.post_id)
    except content_agent.ChatNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except content.ContentDisabled as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return content_agent.as_dict(db, chat)


@router.get("/", response_model=list[ChatSummary])
def list_chats(db: Session = Depends(get_db)) -> list[ChatSummary]:
    return [
        ChatSummary(id=c.id, title=c.title, updated_at=c.updated_at.isoformat())
        for c in content_agent.chats(db)
    ]


@router.post("/")
@budget.run_scoped("api:content_chat")
def start_chat(body: ChatRequest, db: Session = Depends(get_db)) -> dict[str, object]:
    return _send(db, None, body)


@router.get("/{chat_id}")
def get_chat(chat_id: int, db: Session = Depends(get_db)) -> dict[str, object]:
    return content_agent.as_dict(db, _chat(db, chat_id))


@router.post("/{chat_id}/messages")
@budget.run_scoped("api:content_chat")
def send_message(
    chat_id: int, body: ChatRequest, db: Session = Depends(get_db)
) -> dict[str, object]:
    _chat(db, chat_id)
    return _send(db, chat_id, body)


@router.delete("/{chat_id}", status_code=204, response_class=Response)
def delete_chat(chat_id: int, db: Session = Depends(get_db)) -> Response:
    _chat(db, chat_id)
    content_agent.delete(db, chat_id)
    return Response(status_code=204)
