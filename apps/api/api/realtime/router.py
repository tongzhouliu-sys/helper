"""GET /comm/stream — SSE realtime endpoint (V1.1 §2.3, P10). Cookie-
authenticated (the same web session as every comm route); a member streams
only their own channel. Nginx must not buffer this path (X-Accel-Buffering:
no), which the deploy config (E8-T12) mirrors with proxy_buffering off.
"""

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse

from api.auth.dependencies import get_current_web_member
from api.auth.session import SessionData
from api.realtime.stream import sse_event_stream

router = APIRouter(prefix="/comm", tags=["comm-realtime"])


@router.get("/stream")
async def comm_stream(
    request: Request,
    member: SessionData = Depends(get_current_web_member),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
) -> StreamingResponse:
    resume_from: int | None = None
    if last_event_id is not None:
        try:
            resume_from = int(last_event_id)
        except ValueError:
            resume_from = None

    stream = sse_event_stream(
        request.app.state.redis_main, member["member_id"], last_event_id=resume_from
    )
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
