"""Page previews for the web UI (frontend integration, before Phase 9).

One page of a stored version, rendered as a PNG for people to look at. The original is read
from write-once storage and checked against the SHA-256 recorded at upload first, so a preview
never shows bytes that differ from the evidence. Every preview is a custody event (threat T14).

Coordinates: OCR boxes (Phase 6) are in pixels of the page as OCR saw it (PDF pages rendered at
300 dpi, images as stored, before EXIF rotation). The preview is smaller and, for a photo with an
EXIF orientation, turned upright (Phase 9: phone photos). The preview says which EXIF
orientation it applied (`Preview.orientation`, 1 for none), and the browser turns and scales the
boxes the same way.
"""

from __future__ import annotations

import hashlib
import io
import uuid
from dataclasses import dataclass

import pypdfium2 as pdfium
from fastapi import Response
from PIL import Image, ImageOps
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
EXIF_ORIENTATION = 0x0112


@dataclass(frozen=True)
class Preview:
    png: bytes
    orientation: int  # the EXIF orientation applied (1 to 8; 1: as stored)


def render_page(sf: sessionmaker[Session], store: ObjectStore, actor: Actor, document_id: uuid.UUID,
                version_no: int, page_no: int, client_ip: str | None) -> Preview:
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

    from ..crypto.envelope import IntegrityError_

    try:
        data = store.read(key, storage_version)
    except IntegrityError_:
        raise ApiError(409, "original_changed", "The stored original failed its integrity check (changed or swapped in storage).") from None
    if hashlib.sha256(data).hexdigest() != sha:
        raise ApiError(409, "original_changed", "The stored original does not match its recorded SHA-256.")
    return to_png(data, media, page_no)


def to_png(data: bytes, media: str, page_no: int) -> Preview:
    """One page of a checked file as a preview PNG (PDF page `page_no`; images: the first frame,
    turned upright by its EXIF orientation)."""
    orientation = 1
    if media == "application/pdf":
        pdf = pdfium.PdfDocument(data)
        try:
            img = pdf[page_no - 1].render(scale=PREVIEW_DPI / 72).to_pil().convert("RGB")
        finally:
            pdf.close()
    else:
        with Image.open(io.BytesIO(data)) as im:
            im.seek(0)  # TIFF: first frame, as OCR reads it
            value = im.getexif().get(EXIF_ORIENTATION, 1)
            orientation = value if isinstance(value, int) and 1 <= value <= 8 else 1
            img = ImageOps.exif_transpose(im).convert("RGB")  # a no-op when orientation is 1
        img.thumbnail((MAX_SIDE, MAX_SIDE))
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return Preview(buf.getvalue(), orientation)


def preview_response(p: Preview) -> Response:
    # Evidence images are not cached anywhere (ASVS V14.2.2, V14.3.2), so every view reaches the server and its log.
    return Response(p.png, media_type="image/png",
                    headers={"Cache-Control": "no-store", "X-Pramaan-Orientation": str(p.orientation)})
