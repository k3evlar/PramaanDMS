"""Public check endpoints (Phase 23). No sign-in. nginx serves them under /api/public/ with their own rate limit.

POST /public/checks            send a photo or a PDF (one or more page images); returns a token
GET  /public/checks/{token}    working, or the one fixed answer

The answers are fixed texts (app/verify/public.py). Nothing else about the copy or the document is returned.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile
from sqlalchemy.orm import Session, sessionmaker

from ..deps import client_ip, session_factory
from . import public
from .service import CandidateFile

router = APIRouter(prefix="/public", tags=["public"])
SessionsDep = Annotated[sessionmaker[Session], Depends(session_factory)]


@router.post("/checks", status_code=202)
def send(request: Request, sf: SessionsDep, files: Annotated[list[UploadFile] | None, File()] = None) -> dict[str, Any]:
    st = request.app.state
    return public.start_check(sf, st.settings, st.quarantine, st.scratch, st.enqueue_public,
                              [CandidateFile(f.file, f.filename) for f in files or []], client_ip(request))


@router.get("/checks/{token}")
def status(token: str, request: Request, response: Response, sf: SessionsDep) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    return public.get_status(sf, request.app.state.settings, token)
