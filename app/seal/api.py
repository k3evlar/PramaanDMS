"""Seal endpoints (Phase 19).

GET /documents/{document_id}/versions/{version_no}/seal   the record, signature, live checks, time-stamp status
GET /seal/public-keys                                      public keys and the TSA certificate; no sign-in
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import READ_ROLES, Actor, current_actor
from ..cases.service import require_member
from ..crypto.keys import KeyError_
from ..custody.events import record
from ..deps import client_ip, session_factory
from ..errors import ApiError
from ..evidence.models import Document, DocumentVersion
from .service import describe_seal, public_keys_view

router = APIRouter(tags=["seal"])
ActorDep = Annotated[Actor, Depends(current_actor)]
SessionsDep = Annotated[sessionmaker[Session], Depends(session_factory)]


@router.get("/documents/{document_id}/versions/{version_no}/seal")
def get_seal(document_id: uuid.UUID, version_no: int, request: Request, actor: ActorDep,
             sf: SessionsDep) -> dict[str, Any]:
    with sf() as s, s.begin():
        doc = s.get(Document, document_id)
        if doc is None:
            raise ApiError(404, "document_not_found", "No such document.")
        require_member(s, actor, doc.case_id, READ_ROLES)
        v = s.scalar(select(DocumentVersion).where(DocumentVersion.document_id == document_id,
                                                   DocumentVersion.version_no == version_no))
        if v is None:
            raise ApiError(404, "version_not_found", "No such version.")
        out = describe_seal(s, request.app.state.key_service, request.app.state.settings, v)
        record(s, "seal.viewed", actor, case_id=doc.case_id, document_id=document_id, version_id=v.id,
               client_ip=client_ip(request), details={"sealed": out["sealed"]})
        return out


@router.get("/seal/public-keys")
def public_keys(request: Request) -> dict[str, Any]:
    ks = request.app.state.key_service
    if ks is None or not request.app.state.settings.seal_at_intake:
        raise ApiError(503, "sealing_not_configured", "Sealing is not turned on in this server.")
    try:
        return public_keys_view(ks, request.app.state.settings)
    except KeyError_:
        raise ApiError(503, "key_service_unavailable", "The key service could not be reached.") from None
