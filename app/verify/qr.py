"""The QR on a QR-sealed copy (Phase 23): payload, signature, stamp and reading.

Payload (upper-case letters, digits, "-" and "." only, so the QR uses the compact alphanumeric mode):

    PRM-QR1.<copy id>.<doc id>.<version no>.<record hash>.<key version>.<signature>

- copy id: QC-XXXX-XXXX, also printed next to the QR.
- doc id: the 16 bytes of the document UUID, base32.
- record hash: the first 16 bytes of the SHA-256 of the signed intake record of that version (the seal), base32.
- signature: Ed25519 by the Transit key `pramaan-seal`, base32. It signs the domain-separated message
  "pramaan-qr-copy-v1" + a new line + the four fields, one per line. A seal signature is never over that
  text and a QR signature is never over a seal record, so one can not be read as the other. The key
  version tells the checker which public key to use; a wrong version fails the signature.

The payload holds no document content. `parse` accepts only this exact shape. The server never follows
anything in a QR: it only looks the copy ID up in its own table (threat T34).

Writing and stamping use segno, pypdfium2 and Pillow (API image). Reading uses OpenCV (worker image only).
"""

from __future__ import annotations

import base64
import hashlib
import io
import re
import secrets
import uuid
from dataclasses import dataclass
from typing import Any

MAGIC = "PRM-QR1"
DOMAIN = b"pramaan-qr-copy-v1\n"
COPY_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"  # no 0, O, 1, I
COPY_ID_RE = re.compile(r"^QC-[23456789A-HJ-NP-Z]{4}-[23456789A-HJ-NP-Z]{4}$")
_B32 = "A-Z2-7"
PAYLOAD_RE = re.compile(
    rf"^{MAGIC}\.(QC-[{COPY_ALPHABET}]{{4}}-[{COPY_ALPHABET}]{{4}})\.([{_B32}]{{26}})\.([1-9][0-9]{{0,3}})"
    rf"\.([{_B32}]{{26}})\.([1-9][0-9]{{0,3}})\.([{_B32}]{{103}})$")
SHORT_HASH_BYTES = 16
# Size on the page, in points (1 pt = 1/72 inch): 32 mm square, in the bottom right margin, like the capture tag.
QR_PT = 91
MARGIN_PT = 16  # 5.6 mm from the page edge: inside what office printers print


def new_copy_id() -> str:
    def pick() -> str:
        return "".join(secrets.choice(COPY_ALPHABET) for _ in range(4))
    return f"QC-{pick()}-{pick()}"


def b32(raw: bytes) -> str:
    return base64.b32encode(raw).decode("ascii").rstrip("=")


def unb32(text: str) -> bytes:
    return base64.b32decode(text + "=" * (-len(text) % 8))


def short_hash(record_sha256_hex: str) -> str:
    """The first 16 bytes of the record's SHA-256, base32 (26 characters)."""
    return b32(bytes.fromhex(record_sha256_hex)[:SHORT_HASH_BYTES])


@dataclass(frozen=True)
class QrPayload:
    copy_id: str
    doc_b32: str
    version_no: int
    hash_b32: str
    key_version: int
    signature_b32: str

    @property
    def document_id(self) -> uuid.UUID:
        return uuid.UUID(bytes=unb32(self.doc_b32))

    def text(self) -> str:
        return ".".join((MAGIC, self.copy_id, self.doc_b32, str(self.version_no), self.hash_b32,
                         str(self.key_version), self.signature_b32))

    def signature(self) -> bytes:
        return unb32(self.signature_b32)


def signed_message(copy_id: str, doc_b32: str, version_no: int, hash_b32: str) -> bytes:
    return DOMAIN + "\n".join((copy_id, doc_b32, str(version_no), hash_b32)).encode("ascii")


def message_for(copy_id: str, document_id: uuid.UUID, version_no: int, record_sha256_hex: str) -> bytes:
    return signed_message(copy_id, b32(document_id.bytes), version_no, short_hash(record_sha256_hex))


def build_payload(copy_id: str, document_id: uuid.UUID, version_no: int, record_sha256_hex: str, key_version: int,
                  signature: bytes) -> QrPayload:
    return QrPayload(copy_id, b32(document_id.bytes), version_no, short_hash(record_sha256_hex), key_version,
                     b32(signature))


def parse(text: str) -> QrPayload | None:
    """The payload, or None for anything that is not exactly the format above."""
    if not isinstance(text, str) or len(text) > 400:
        return None
    m = PAYLOAD_RE.match(text.strip())
    if m is None:
        return None
    return QrPayload(m.group(1), m.group(2), int(m.group(3)), m.group(4), int(m.group(5)), m.group(6))


def check_signature(p: QrPayload, public_keys: dict[int, bytes]) -> bool:
    """True only if the key version is known and that key signed these fields."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    raw = public_keys.get(p.key_version)
    if raw is None:
        return False
    try:
        Ed25519PublicKey.from_public_bytes(raw).verify(
            p.signature(), signed_message(p.copy_id, p.doc_b32, p.version_no, p.hash_b32))
    except (InvalidSignature, ValueError):
        return False
    return True


def sign(ks: Any, key_name: str, copy_id: str, document_id: uuid.UUID, version_no: int,
         record_sha256_hex: str) -> tuple[QrPayload, str]:
    """Sign with the Transit key; returns the payload and the signature in base64 (as stored)."""
    sig_b64, version = ks.sign(key_name, message_for(copy_id, document_id, version_no, record_sha256_hex))
    payload = build_payload(copy_id, document_id, version_no, record_sha256_hex, version, base64.b64decode(sig_b64))
    return payload, sig_b64


def payload_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("ascii")).hexdigest()


# -- writing --------------------------------------------------------------------------------------------------

def _make(payload: str) -> Any:
    import segno

    return segno.make(payload, error="m", micro=False, boost_error=False)


def qr_png(payload: str, scale: int = 8) -> bytes:
    """The QR as a black and white PNG with a 4-module quiet zone, error correction level M."""
    buf = io.BytesIO()
    _make(payload).save(buf, kind="png", scale=scale, border=4, dark="black", light="white")
    return buf.getvalue()


def qr_version(payload: str) -> int:
    return int(_make(payload).version)


STRIP_MAX_PT = 62  # the printed text beside the QR is at most this wide (the font gets smaller for a wide copy ID)


def _text_strip(copy_id: str, issued_on: str, dpi: int = 300) -> Any:
    from PIL import Image, ImageDraw, ImageFont

    probe = ImageDraw.Draw(Image.new("RGB", (4, 4)))
    pt = 7.5
    while True:
        size = round(pt * dpi / 72)
        font = ImageFont.load_default(size=size)
        bold = ImageFont.load_default(size=round(size * 1.12))
        lines = [("QR-sealed copy", bold), (f"ID {copy_id}", font), (f"Issued {issued_on}", font)]
        widths = [probe.textlength(t, font=f) for t, f in lines]
        if max(widths) * 72 / dpi + 2 <= STRIP_MAX_PT or pt <= 5.0:
            break
        pt -= 0.25
    w, line_h = int(max(widths)) + 8, round(size * 1.45)
    img = Image.new("RGBA", (w, line_h * len(lines) + 6), (255, 255, 255, 0))  # transparent: nothing under it is hidden
    d = ImageDraw.Draw(img)
    for i, (t, f) in enumerate(lines):
        d.text((w - 4 - widths[i], 3 + i * line_h), t, font=f, fill=(0, 0, 0, 255))
    return img


def _as_pdf(data: bytes, media_type: str) -> bytes:
    """A PDF for an original that is an image or a TIFF: one page per frame, A4 wide."""
    if media_type == "application/pdf":
        return data
    from PIL import Image, ImageSequence

    im = Image.open(io.BytesIO(data))
    frames = [f.convert("RGB") for f in ImageSequence.Iterator(im)]
    dpi = max(72.0, frames[0].width / 8.27)  # 8.27 inches is A4 width
    buf = io.BytesIO()
    frames[0].save(buf, "PDF", resolution=dpi, save_all=True, append_images=frames[1:])
    return buf.getvalue()


def stamp_pdf(original: bytes, media_type: str, payload: str, copy_id: str, issued_on: str) -> bytes:
    """The sealed original's pages with the QR and the printed copy ID on every page, bottom right, in the
    margin. The page content is not changed: the QR is added on top, the text on a transparent strip."""
    import pypdfium2 as pdfium
    from PIL import Image

    qr = Image.open(io.BytesIO(qr_png(payload))).convert("RGB")
    strip = _text_strip(copy_id, issued_on)
    strip_pt = (strip.width * 72 / 300, strip.height * 72 / 300)
    pdf = pdfium.PdfDocument(_as_pdf(original, media_type))
    try:
        for i in range(len(pdf)):
            page = pdf[i]
            w, _ = page.get_size()
            x_qr = w - QR_PT - MARGIN_PT
            img = pdfium.PdfImage.new(pdf)
            img.set_bitmap(pdfium.PdfBitmap.from_pil(qr))
            img.set_matrix(pdfium.PdfMatrix().scale(QR_PT, QR_PT).translate(x_qr, MARGIN_PT))
            page.insert_obj(img)
            txt = pdfium.PdfImage.new(pdf)
            txt.set_bitmap(pdfium.PdfBitmap.from_pil(strip))
            txt.set_matrix(pdfium.PdfMatrix().scale(*strip_pt).translate(x_qr - strip_pt[0] - 2, MARGIN_PT + 4))
            page.insert_obj(txt)
            page.gen_content()
        out = io.BytesIO()
        pdf.save(out)
        return out.getvalue()
    finally:
        pdf.close()


# -- reading (worker image: OpenCV) ----------------------------------------------------------------------

def _detect(gray: Any) -> list[tuple[str, Any]]:
    """(text, quad) for each QR found in one grey image; the quad is a 4 x 2 array of corner points or None."""
    import cv2
    import numpy as np

    found: list[tuple[str, Any]] = []
    for det in (cv2.QRCodeDetectorAruco(), cv2.QRCodeDetector()):
        try:
            ok, texts, points, _ = det.detectAndDecodeMulti(gray)
        except cv2.error:
            ok, texts, points = False, [], None
        if ok and points is not None:
            found += [(t, np.asarray(pts, dtype=float).reshape(4, 2)) for t, pts in zip(texts, points) if t]
        if not found:
            try:
                text, pts, _ = det.detectAndDecode(gray)
            except cv2.error:
                text, pts = "", None
            if text:
                found.append((text, np.asarray(pts, dtype=float).reshape(4, 2) if pts is not None else None))
        if found:
            break
    return found


def read_qr(gray: Any) -> list[tuple[str, Any]]:
    """Every QR in a grey image (a phone photo or a page render), as (text, corner points in this image's pixels).
    Tries the whole image and smaller copies (a big photo can be too large for the detector), then the lower part and
    the lower right corner in more detail, where the QR sits."""
    import cv2
    import numpy as np

    h, w = gray.shape[:2]
    tries: list[tuple[Any, float, tuple[int, int]]] = [(gray, 1.0, (0, 0))]
    for side in (2400, 1600, 1000):
        if max(h, w) > side:
            s = side / max(h, w)
            tries.append((cv2.resize(gray, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA), s, (0, 0)))
    y0, x0 = int(h * 0.62), int(w * 0.40)
    tries.append((gray[y0:, :], 1.0, (0, y0)))
    tries.append((gray[y0:, x0:], 1.0, (x0, y0)))
    for g, scale, (ox, oy) in tries:
        found = _detect(g)
        if found:
            return [(t, None if q is None else q / scale + np.array([ox, oy])) for t, q in found]
    return []


def read_qr_texts(gray: Any) -> list[str]:
    return [t for t, _ in read_qr(gray)]


# The QR and the printed text beside it, in units of the QR's own side (the symbol without its quiet zone): the text
# strip reaches about 0.9 sides to the left of the symbol (at most 62 pt of text and a 2 pt gap, against a symbol 78.2 pt wide).
STAMP_BOX = (-0.95, 1.1, -0.1, 1.1)  # left, right, top, bottom, along the QR's own axes


def whiten_stamp(rgb: Any, quad: Any) -> Any:
    """The page with the QR block and its printed text painted over in the paper colour (the 85th percentile of a ring
    of pixels around it, so a photographed page keeps its light). Used on the copy being checked before it is read:
    the original has no QR, so the block would show up as a new stamp. Works for a turned or tilted photo because it
    follows the corners the detector found. The original's own margin there is empty (tested on the dataset)."""
    import cv2
    import numpy as np

    tl, tr, _, bl = (np.asarray(quad, dtype=float)[i] for i in range(4))
    u, v = tr - tl, bl - tl
    left, right, top, bottom = STAMP_BOX
    poly = np.array([tl + a * u + b * v for a, b in ((left, top), (right, top), (right, bottom), (left, bottom))])
    h, w = rgb.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    cv2.fillPoly(mask, [np.round(poly).astype(np.int32)], 255)
    side = float(np.hypot(*u))
    k = max(3, int(side * 0.35)) | 1
    ring = cv2.dilate(mask, np.ones((k, k), np.uint8)) & ~mask
    if ring.any():
        fill = np.percentile(rgb[ring > 0], 85, axis=0)
    else:
        fill = np.array([255, 255, 255])
    out = rgb.copy()
    out[mask > 0] = np.clip(fill, 0, 255).astype(rgb.dtype)
    return out


def rgb_pages(data: bytes, media_type: str, max_pages: int = 10, max_side: int = 3200) -> list[Any]:
    """RGB numpy images of an upload, one per page. A PDF is drawn at about 216 dpi; a photo is turned upright by its
    EXIF orientation and shrunk to at most `max_side` pixels on its long side."""
    import numpy as np
    from PIL import Image, ImageOps, ImageSequence

    if media_type == "application/pdf":
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(data)
        try:
            return [np.asarray(pdf[i].render(scale=3).to_pil().convert("RGB")).copy() for i in range(min(len(pdf), max_pages))]
        finally:
            pdf.close()
    im = Image.open(io.BytesIO(data))
    out = []
    for f in list(ImageSequence.Iterator(im))[:max_pages]:
        f = ImageOps.exif_transpose(f.convert("RGB"))
        if max(f.size) > max_side:
            k = max_side / max(f.size)
            f = f.resize((round(f.width * k), round(f.height * k)), Image.Resampling.LANCZOS)
        out.append(np.asarray(f).copy())
    return out


def to_gray(rgb: Any) -> Any:
    import cv2

    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)


def images_from_upload(data: bytes, media_type: str, max_pages: int = 10) -> list[Any]:
    """Grey numpy images of an upload, one per page."""
    return [to_gray(p) for p in rgb_pages(data, media_type, max_pages)]


def png_bytes(rgb: Any) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, "PNG", compress_level=3)
    return buf.getvalue()
