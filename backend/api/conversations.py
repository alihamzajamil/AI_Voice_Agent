"""Manage local saved conversations."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from backend.api.local import require_local
from backend.memory.store import ConversationMissing


router = APIRouter(prefix="/api/conversations", dependencies=[Depends(require_local)])


@router.get("")
async def list_conversations(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return await request.app.state.conversations.summaries()


@router.post("", status_code=201)
async def create_conversation(request: Request):
    return {"id": await request.app.state.conversations.create()}


@router.get("/{identifier}")
async def list_turns(identifier: UUID, request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        return [turn.public() for turn in await request.app.state.conversations.turns(str(identifier))]
    except ConversationMissing as error:
        raise HTTPException(404, "Conversation was removed.") from error


@router.delete("/{identifier}", status_code=204)
async def delete_conversation(identifier: UUID, request: Request):
    try:
        await request.app.state.conversations.delete(str(identifier))
    except ConversationMissing as error:
        raise HTTPException(404, "Conversation was removed.") from error
