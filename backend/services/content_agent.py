"""The content assistant (M44): a multi-turn chat with a tool-using agent (ReAct).

Each turn, the agent reasons in steps. In every step one LLM call returns a short thought and
either one tool call or the final reply; the tool's result goes back into the next step. The
chat's earlier messages and the post open in the editor are part of every step, so follow-ups
like "make this shorter" act on the right post.

The agent can only create and edit drafts, through the same services the Content page uses:
topic proposals, blog drafts and rewrites, calendar slots, social posts and narration scripts.
It has no tool that approves, publishes, posts or sends, so text in a post or a search result
that tries to steer it can't do any of that.

Every LLM call, the agent's and the tools', is capped and recorded under the turn's run scope.
A tool that fails with a domain error (a feature that's off, a post that isn't approved) comes
back as an observation the agent can explain; a budget trip stops the turn (INV-6).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

import models
from consultancy.loader import get_config
from services import content, content_plan, content_research, llm, media, prompts, social
from services.errors import IllegalTransition, ProviderError

logger = logging.getLogger(__name__)

MAX_STEPS = 6
STEP_MAX_TOKENS = 700
HISTORY_MESSAGES = 10
MESSAGE_CHARS = 4_000
READ_CHARS = 6_000
TITLE_CHARS = 60
MAX_PLAN = 8
REF_KINDS = ("posts", "topics", "slots", "social", "media")

# Domain errors a tool can hit; the agent sees them as an observation and explains.
TOOL_ERRORS: tuple[type[Exception], ...] = (
    content.ContentNotFound,
    content.ContentDisabled,
    content_research.ResearchDisabled,
    content_plan.SlotNotFound,
    social.SocialDisabled,
    media.MediaDisabled,
    IllegalTransition,
    ProviderError,
    ValueError,
)


class ChatNotFound(LookupError):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def empty_refs() -> dict[str, list[int]]:
    return {kind: [] for kind in REF_KINDS}


@dataclass
class ToolResult:
    observation: str
    refs: dict[str, list[int]] = field(default_factory=dict)


@dataclass
class Tool:
    name: str
    description: str
    arguments: str
    run: Callable[[Session, dict[str, Any]], ToolResult]


# ── Tools ────────────────────────────────────────────────────────────────────


def _post_id(args: dict[str, Any]) -> int:
    try:
        return int(args["post_id"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("post_id (a number) is required") from None


def _list_posts(db: Session, args: dict[str, Any]) -> ToolResult:
    rows = content.posts(db)[:15]
    if not rows:
        return ToolResult("There are no posts yet.")
    lines = [f'#{p.id} "{p.title}" ({p.status}), topic: {p.topic}' for p in rows]
    return ToolResult("\n".join(lines))


def _read_post(db: Session, args: dict[str, Any]) -> ToolResult:
    post = content.get(db, _post_id(args))
    body = post.body_markdown[:READ_CHARS]
    return ToolResult(
        f'#{post.id} "{post.title}" ({post.status})\nSUMMARY: {post.summary}\n---\n{body}',
        {"posts": [post.id]},
    )


def _draft_post(db: Session, args: dict[str, Any]) -> ToolResult:
    topic = str(args.get("topic") or "").strip()[:200] or None
    angle = str(args.get("angle") or "").strip()[:300]
    post = content.draft(db, topic, angle=angle)
    return ToolResult(
        f'Saved draft #{post.id} "{post.title}" on the topic "{post.topic}". '
        f"Summary: {post.summary}",
        {"posts": [post.id]},
    )


def _rewrite_post(db: Session, args: dict[str, Any]) -> ToolResult:
    post = content.get(db, _post_id(args))
    instructions = str(args.get("instructions") or "").strip()[:MESSAGE_CHARS]
    if not instructions:
        raise ValueError("instructions are required")
    if post.status == content.REJECTED:
        raise IllegalTransition("That post was rejected; draft a new one instead")
    prompt = prompts.render(
        "content_rewrite.j2",
        company=get_config().company,
        instructions=instructions,
        title=post.title,
        summary=post.summary,
        body=post.body_markdown,
    )
    db.commit()  # release any read transaction before the LLM call (SQLite single writer)
    max_tokens = content.settings().length_words * 3
    parsed = content.parse(llm.complete("content_rewrite", prompt, max_tokens=max_tokens))
    was = post.status
    content.update(db, post, parsed.title, parsed.summary, parsed.body)
    note = (
        " It was approved before; it's a draft again and needs another review."
        if was
        in (
            content.APPROVED,
            content.PUBLISHED,
        )
        else ""
    )
    return ToolResult(
        f'Saved the new version of #{post.id} "{post.title}".{note}', {"posts": [post.id]}
    )


def _research_topics(db: Session, args: dict[str, Any]) -> ToolResult:
    rows = content_research.propose(db)
    if not rows:
        return ToolResult("No new topics this time.")
    lines = [f"#{t.id} {t.topic}: {t.reason}" for t in rows]
    return ToolResult(
        "Proposed these topics for the person to accept or reject:\n" + "\n".join(lines),
        {"topics": [t.id for t in rows]},
    )


def _plan_calendar(db: Session, args: dict[str, Any]) -> ToolResult:
    try:
        count = int(args.get("count") or 4)
    except (TypeError, ValueError):
        count = 4
    rows = content_plan.propose(db, max(1, min(MAX_PLAN, count)))
    lines = [f"#{s.id} {s.due_on.isoformat()}: {s.headline}" for s in rows]
    return ToolResult(
        "Proposed these calendar slots for approval:\n" + "\n".join(lines),
        {"slots": [s.id for s in rows]},
    )


def _draft_social(db: Session, args: dict[str, Any]) -> ToolResult:
    post = content.get(db, _post_id(args))
    row = social.draft(db, post)
    return ToolResult(
        f"Drafted social post #{row.id} from #{post.id} for review:\n{row.text}",
        {"social": [row.id], "posts": [post.id]},
    )


def _draft_script(db: Session, args: dict[str, Any]) -> ToolResult:
    post = content.get(db, _post_id(args))
    row = media.draft_script(db, post)
    return ToolResult(
        f"Drafted narration script #{row.id} from #{post.id} for review.",
        {"media": [row.id], "posts": [post.id]},
    )


TOOLS: dict[str, Tool] = {
    t.name: t
    for t in (
        Tool("list_posts", "The latest posts with their ids and status.", "{}", _list_posts),
        Tool("read_post", "One post's full text.", '{"post_id": <id>}', _read_post),
        Tool(
            "draft_post",
            "Write a new blog draft. Without a topic it takes the next one in the calendar.",
            '{"topic": "<optional>", "angle": "<optional>"}',
            _draft_post,
        ),
        Tool(
            "rewrite_post",
            "Change an existing post as asked (shorter, a new intro, another tone...). "
            "It goes back to draft for review.",
            '{"post_id": <id>, "instructions": "<what to change>"}',
            _rewrite_post,
        ),
        Tool(
            "research_topics",
            "Search the web and propose new topics with sources, for the person to accept.",
            "{}",
            _research_topics,
        ),
        Tool(
            "plan_calendar",
            "Propose dated headlines for the next calendar slots, for the person to approve.",
            f'{{"count": <1-{MAX_PLAN}>}}',
            _plan_calendar,
        ),
        Tool(
            "draft_social",
            "Draft a social post from an approved blog post.",
            '{"post_id": <id>}',
            _draft_social,
        ),
        Tool(
            "draft_script",
            "Draft a narration script from an approved blog post.",
            '{"post_id": <id>}',
            _draft_script,
        ),
    )
}


# ── The loop ─────────────────────────────────────────────────────────────────


@dataclass
class Turn:
    reply: str
    steps: list[dict[str, Any]]
    refs: dict[str, list[int]]


def _parse(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object")
    data = json.loads(cleaned[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("not an object")
    return data


def _merge(refs: dict[str, list[int]], more: dict[str, list[int]]) -> None:
    for kind, ids in more.items():
        for item in ids:
            if item not in refs[kind]:
                refs[kind].append(item)


def run_turn(
    db: Session,
    message: str,
    history: list[dict[str, str]],
    open_post: models.ContentPost | None,
) -> Turn:
    """Answer one message. Needs a budget run scope (it makes LLM calls)."""
    if not content.settings().enabled:
        raise content.ContentDisabled("Content is off in this deployment's config")
    system = prompts.render(
        "content_agent_system.j2",
        company=get_config().company,
        content=content.settings(),
        topics=content_research.known_topics(db),
        tools=list(TOOLS.values()),
    )
    open_info = (
        {"id": open_post.id, "title": open_post.title, "status": open_post.status}
        if open_post
        else None
    )
    steps: list[dict[str, Any]] = []
    refs = empty_refs()
    for step in range(1, MAX_STEPS + 1):
        prompt = prompts.render(
            "content_agent_step.j2",
            history=history,
            open_post=open_info,
            message=message,
            step=step,
            max_steps=MAX_STEPS,
            steps=[{**s, "args_json": json.dumps(s["input"])} for s in steps],
        )
        db.commit()  # release any read transaction before the LLM call
        raw = llm.complete("content_agent", prompt, max_tokens=STEP_MAX_TOKENS, system=system)
        try:
            data = _parse(raw)
        except ValueError:
            # Not JSON: take the text as the reply rather than failing the turn.
            return Turn(
                reply=raw.strip() or "Sorry, I lost my train of thought.", steps=steps, refs=refs
            )
        thought = str(data.get("thought") or "").strip()[:500]
        if "reply" in data or step == MAX_STEPS:
            reply = str(data.get("reply") or "").strip()
            if not reply:
                reply = "I ran out of steps for this one. Here's where I got to: " + (
                    steps[-1]["observation"][:400] if steps else "nothing yet."
                )
            return Turn(reply=reply, steps=steps, refs=refs)
        name = str(data.get("tool") or "")
        raw_args = data.get("args")
        args: dict[str, Any] = raw_args if isinstance(raw_args, dict) else {}
        tool = TOOLS.get(name)
        if tool is None:
            observation = f"There's no tool called {name!r}. Use one from the list."
            steps.append(
                {"thought": thought, "tool": name, "input": args, "observation": observation}
            )
            continue
        try:
            result = tool.run(db, args)
            observation = result.observation
            _merge(refs, result.refs)
        except TOOL_ERRORS as exc:
            db.rollback()
            observation = f"Error: {exc}"
        steps.append(
            {"thought": thought, "tool": name, "input": args, "observation": observation[:2_000]}
        )
    raise AssertionError("unreachable")  # the last step always returns


# ── Chats ────────────────────────────────────────────────────────────────────


def chats(db: Session) -> list[models.ContentChat]:
    return list(
        db.scalars(select(models.ContentChat).order_by(models.ContentChat.updated_at.desc()))
    )


def get_chat(db: Session, chat_id: int) -> models.ContentChat:
    chat = db.get(models.ContentChat, chat_id)
    if chat is None:
        raise ChatNotFound(f"No chat {chat_id}")
    return chat


def messages(db: Session, chat: models.ContentChat) -> list[models.ContentChatMessage]:
    return list(
        db.scalars(
            select(models.ContentChatMessage)
            .where(models.ContentChatMessage.chat_id == chat.id)
            .order_by(models.ContentChatMessage.id)
        )
    )


def send(
    db: Session, chat_id: int | None, message: str, open_post_id: int | None
) -> models.ContentChat:
    """Add the person's message to a chat (a new one when ``chat_id`` is None), run the agent,
    and save its reply. Needs a budget run scope."""
    text = message.strip()[:MESSAGE_CHARS]
    if not text:
        raise ValueError("Write a message first")
    chat = get_chat(db, chat_id) if chat_id is not None else None
    history = (
        [{"role": m.role, "text": m.text} for m in messages(db, chat)[-HISTORY_MESSAGES:]]
        if chat
        else []
    )
    open_post = None
    if open_post_id is not None:
        try:
            open_post = content.get(db, open_post_id)
        except content.ContentNotFound:
            open_post = None
    turn = run_turn(db, text, history, open_post)

    now = utcnow()
    if chat is None:
        chat = models.ContentChat(
            title=" ".join(text.split())[:TITLE_CHARS], created_at=now, updated_at=now
        )
        db.add(chat)
        db.flush()
    db.add(
        models.ContentChatMessage(
            chat_id=chat.id, role="user", text=text, steps=[], refs=empty_refs(), created_at=now
        )
    )
    db.add(
        models.ContentChatMessage(
            chat_id=chat.id,
            role="assistant",
            text=turn.reply,
            steps=turn.steps,
            refs=turn.refs,
            created_at=utcnow(),
        )
    )
    chat.updated_at = utcnow()
    db.commit()
    db.refresh(chat)
    return chat


def delete(db: Session, chat_id: int) -> None:
    chat = get_chat(db, chat_id)
    db.query(models.ContentChatMessage).filter(
        models.ContentChatMessage.chat_id == chat.id
    ).delete()
    db.delete(chat)
    db.commit()


def as_dict(db: Session, chat: models.ContentChat) -> dict[str, object]:
    return {
        "id": chat.id,
        "title": chat.title,
        "updated_at": chat.updated_at.isoformat(),
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "text": m.text,
                "steps": m.steps or [],
                "refs": {**empty_refs(), **(m.refs or {})},
                "created_at": m.created_at.isoformat(),
            }
            for m in messages(db, chat)
        ],
    }
