"""Page previews for the web UI (frontend integration, before Phase 9).

One page of a stored version, rendered as a PNG for people to look at. The original is read
from write-once storage and checked against the SHA-256 recorded at upload first, so a preview
never shows bytes that differ from the evidence. Every preview is a custody event (threat T14).

Coordinates: OCR boxes (Phase 6) are in pixels of the page as OCR saw it (PDF pages rendered at
300 dpi, images as stored). The preview is smaller; the browser scales the boxes by
preview width / OCR page width. EXIF rotation is not applied, so boxes and preview stay in the
same pixel grid.
"""

from __future__ import annotations

import hashlib
import io
import uuid

import pypdfium2 as pdfium
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import READ_ROLES, Actor
from ..cases.service import require_member
from ..custody.events import record
from ..errors import ApiError
from .models import Document, DocumentVersion, StorageObject
from .storage import ObjectStore

PREVIEW_DPI = 100  # PDF pages: 100 dpi gives about 830 x 1170 px for A4
MAX_SIDE = 1400  # images are scaled down to this longest side


def render_page(sf: sessionmaker[Session], store: ObjectStore, actor: Actor, document_id: uuid.UUID,
                version_no: int, page_no: int, client_ip: str | None) -> bytes:
    with sf() as s, s.begin():
        doc = s.get(Document, document_id)
        if doc is None:
            raise ApiError(404, "document_not_found", "No such document.")
        require_member(s, actor, doc.case_id, READ_ROLES)
        v = s.scalar(select(DocumentVersion).where(DocumentVersion.document_id == document_id,
                                                   DocumentVersion.version_no == version_no))
        if v is None:
            raise ApiError(404, "version_not_found", "No such version.")
        if not 1 <= page_no <= v.page_count:
            raise ApiError(404, "page_not_found", f"This version has {v.page_count} page(s).")
        obj = s.get(StorageObject, v.storage_object_id)
        record(s, "document.page_viewed", actor, case_id=doc.case_id, document_id=doc.id, client_ip=client_ip,
               details={"version_no": version_no, "page": page_no})
        key, storage_version, sha, media = obj.object_key, obj.version_id, v.sha256, v.media_type  # type: ignore[union-attr]

    data = store.read(key, storage_version)
    if hashlib.sha256(data).hexdigest() != sha:
        raise ApiError(409, "original_changed", "The stored original does not match its recorded SHA-256.")
    if media == "application/pdf":
        pdf = pdfium.PdfDocument(data)
        try:
            img = pdf[page_no - 1].render(scale=PREVIEW_DPI / 72).to_pil().convert("RGB")
        finally:
            pdf.close()
    else:
        with Image.open(io.BytesIO(data)) as im:
            im.seek(0)  # TIFF: first frame, as OCR reads it
            img = im.convert("RGB")
        img.thumbnail((MAX_SIDE, MAX_SIDE))
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()
