"""Server-Sent Events stream for live odds/scores.

EventSource cannot send Authorization headers, so the JWT is passed as a
query parameter and validated before the stream opens. In production this
would be a short-lived signed ticket or a cookie session.
"""
import asyncio

import jwt as pyjwt
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.core.security import decode_access_token
from app.infrastructure.live_sim import subscribers

router = APIRouter(prefix="/live", tags=["Live"])


@router.get("/stream")
async def stream(token: str = Query(...)):
    try:
        decode_access_token(token)
    except pyjwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    queue: asyncio.Queue = asyncio.Queue()
    subscribers.add(queue)

    async def generator():
        try:
            yield "event: connected\ndata: {}\n\n"
            while True:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=15)
                    yield f"data: {msg}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            subscribers.discard(queue)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
