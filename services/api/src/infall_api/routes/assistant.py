"""Reading assistant: one LLM call per question (ADR 0010).

Answers questions about the paper the reader has open (title, authors, abstract,
summary and any selected text), or general research questions otherwise. Each
call is rate-limited per user and drawn from the shared LLM_DAILY_CAP.
"""

import os
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, status
from shared_python.llm import ChatMessage, LLMAdapter, get_llm_daily_cap
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from infall_api.auth import AuthenticatedUser, get_current_user, require_csrf
from infall_api.database import get_db
from infall_api.models import Paper
from infall_api.queries import reserve_llm_call
from infall_api.redis_client import get_redis
from infall_api.schemas import (
    ASSISTANT_MESSAGE_MAX_LENGTH,
    AssistantChatRequest,
    AssistantChatResponse,
)

router = APIRouter(prefix="/assistant", tags=["assistant"])

DEFAULT_ASSISTANT_RATE_LIMIT = 20  # questions per user per 10 minutes
RATE_WINDOW_SECONDS = 600
ABSTRACT_CONTEXT_CHARS = 4000

SYSTEM_PROMPT = (
    "You are InFall's reading assistant. You help people understand research papers. "
    "Answer clearly and briefly (under 200 words unless asked for more), in plain language, "
    "and explain jargon. When a paper is provided, base your answer on it and say when the "
    "abstract does not contain the answer instead of guessing. You only see the abstract and "
    "metadata, not the full text. Never invent citations, numbers or results. "
    "Write plain text without Markdown: no asterisks, headings or tables."
)


def plain_text(reply: str) -> str:
    """Drop Markdown emphasis the model may still add; the web shows replies as text."""
    return reply.replace("**", "").replace("__", "").strip()


def get_assistant_rate_limit() -> int:
    try:
        return int(os.environ.get("ASSISTANT_RATE_LIMIT", str(DEFAULT_ASSISTANT_RATE_LIMIT)))
    except ValueError:
        return DEFAULT_ASSISTANT_RATE_LIMIT


def get_llm_adapter() -> LLMAdapter:
    """The shared provider-neutral adapter; overridden in tests."""
    return LLMAdapter(min_interval=0.0)


async def take_rate_slot(redis: aioredis.Redis, user_id: int) -> bool:
    """Count this question in the user's 10-minute window. False when over the limit."""
    key = f"rate:assistant:{user_id}"
    count = int(await redis.incr(key))
    if count == 1:
        await redis.expire(key, RATE_WINDOW_SECONDS)
    return count <= get_assistant_rate_limit()


def paper_context(paper: Paper) -> str:
    parts = [
        f"Title: {paper.title}",
        f"Authors: {', '.join(paper.authors[:12])}",
        f"arXiv id: {paper.arxiv_id}",
        f"Abstract: {paper.abstract[:ABSTRACT_CONTEXT_CHARS]}",
    ]
    if paper.summary:
        parts.append(f"InFall summary: {paper.summary}")
    return "\n".join(parts)


@router.post("/chat", response_model=AssistantChatResponse)
async def chat(
    body: AssistantChatRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    _csrf: Annotated[None, Depends(require_csrf)],
    adapter: Annotated[LLMAdapter, Depends(get_llm_adapter)],
) -> AssistantChatResponse:
    """Answer one question. Login and CSRF required."""
    message = body.message.strip()
    if not message:
        raise HTTPException(status_code=422, detail="Ask a question first")
    if len(message) > ASSISTANT_MESSAGE_MAX_LENGTH:
        raise HTTPException(
            status_code=422,
            detail=f"Questions can be at most {ASSISTANT_MESSAGE_MAX_LENGTH} characters",
        )
    if not adapter.is_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The reading assistant is not set up on this server yet.",
        )

    paper: Paper | None = None
    if body.arxiv_id:
        paper = (
            await db.execute(select(Paper).where(Paper.arxiv_id == body.arxiv_id))
        ).scalar_one_or_none()
        if paper is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found")

    if not await take_rate_slot(redis, user.id):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="You are asking very quickly. Please wait a few minutes.",
        )
    if not await reserve_llm_call(db, get_llm_daily_cap()):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="InFall's AI budget for today is used up. Please try again tomorrow.",
        )

    system = SYSTEM_PROMPT
    if paper is not None:
        system += "\n\nThe reader has this paper open:\n" + paper_context(paper)
    messages = [ChatMessage(role="system", content=system)]
    messages += [ChatMessage(role=t.role, content=t.content) for t in body.history]
    question = message
    if body.selection and body.selection.strip():
        passage = body.selection.strip()
        question = f'About this passage from the paper:\n"""{passage}"""\n\n{message}'
    messages.append(ChatMessage(role="user", content=question))

    result = await adapter.chat(messages)
    if not result.success or result.reply is None:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The assistant could not answer just now. Please try again.",
        )
    return AssistantChatResponse(reply=plain_text(result.reply), model=result.model)
