"""File type and limit checks for uploads (REQUIREMENTS.md 4.1, 4.4 and NFR-06).

The type comes from the file's first bytes (magic bytes), never from the client's
Content-Type or the file name. The extension must then agree with the detected type.
Each file is also opened with a real parser (pdfium for PDF, Pillow for images), so a
file that only starts with the right bytes but is broken inside is rejected too.

PDFs also get two decompression guards (Phase 22, NFR-06, ASVS V5.2.3): all streams in the file together may
not expand to more than `max_decoded` bytes (200 MB by default; counted while decompressing, with a hard
stop, so a small file cannot fill memory), and no page may be larger than the pixel limit when rendered at
the OCR resolution (300 dpi). M4 review fix: the guard reads each stream's /Filter entry and measures Flate
with any valid zlib header (and raw deflate), ASCIIHex, ASCII85 and RunLength, also chained. A filter it
cannot measure (LZW, Crypt, an indirect /Filter, and so on) refuses the PDF with `unsupported_pdf_feature`;
only the image filters DCT, JPX, CCITT and JBIG2 are let through, because the pixel limits bound them.
The virus scan is in `scan.py`.
"""

from __future__ import annotations

import base64
import re
import threading
import zlib
from dataclasses import dataclass
from typing import BinaryIO

import pypdfium2 as pdfium
from PIL import Image, UnidentifiedImageError

PDF, PNG, JPEG, TIFF = "application/pdf", "image/png", "image/jpeg", "image/tiff"

# (media type, magic prefix). BigTIFF and other variants are not accepted.
MAGIC: tuple[tuple[str, bytes], ...] = (
    (PDF, b"%PDF-"),
    (PNG, b"\x89PNG\r\n\x1a\n"),
    (JPEG, b"\xff\xd8\xff"),
    (TIFF, b"II*\x00"),
    (TIFF, b"MM\x00*"),
)
EXTENSIONS: dict[str, tuple[str, ...]] = {
    PDF: (".pdf",), PNG: (".png",), JPEG: (".jpg", ".jpeg"), TIFF: (".tif", ".tiff"),
}
PIL_FORMAT = {PNG: "PNG", JPEG: "JPEG", TIFF: "TIFF"}

# pdfium is not thread-safe; FastAPI runs sync endpoints in a thread pool.
_PDFIUM_LOCK = threading.Lock()


@dataclass(frozen=True)
class Limits:
    max_bytes: int
    max_pages: int
    max_pixels: int
    max_decoded: int = 200 * 1024 * 1024  # all decompressed PDF streams together
    max_pdf_page_pixels: int = 40_000_000  # one PDF page rendered at 300 dpi


@dataclass(frozen=True)
class FileInfo:
    media_type: str
    page_count: int


class RejectedFile(Exception):
    """An upload broke a rule. `code` is stable for clients and logs; `message` is for people."""

    def __init__(self, code: str, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def sniff(head: bytes) -> str | None:
    for media_type, magic in MAGIC:
        if head.startswith(magic):
            return media_type
    return None


def check_extension(media_type: str, filename: str) -> None:
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in EXTENSIONS[media_type]:
        allowed = ", ".join(EXTENSIONS[media_type])
        raise RejectedFile("extension_mismatch",
                           f"The file content is {media_type} but the name does not end in {allowed}.")


PDF_RENDER_DPI = 300  # the OCR render resolution (app/legalhash/ocr.py PDF_DPI)
_STREAM = re.compile(rb"(?<!end)stream\r?\n")  # not the "stream" inside "endstream"
_OBJ = re.compile(rb"(?<![A-Za-z])obj")
_FILTER = re.compile(rb"/Filter\s*(\[[^\]]*\]|/[^\s/\[\]<>()%]+|\d+\s+\d+\s+R)")
_NAME = re.compile(rb"/([^\s/\[\]<>()%]+)")
_HEADER_WINDOW = 64 * 1024
_KEEP_CAP = 32 * 1024 * 1024  # a stage that feeds another stage may keep at most this much
# Short (inline image) names that some writers use in stream dictionaries too.
_ALIASES = {b"Fl": b"FlateDecode", b"AHx": b"ASCIIHexDecode", b"A85": b"ASCII85Decode", b"RL": b"RunLengthDecode",
            b"DCT": b"DCTDecode", b"CCF": b"CCITTFaxDecode", b"LZW": b"LZWDecode"}
# Image filters: their output is a page image, bounded by the pixel limits, so they are let through.
_IMAGE = (b"DCTDecode", b"JPXDecode", b"CCITTFaxDecode", b"JBIG2Decode")


class _Over(Exception):
    """The decoded total passed the cap."""


class Unmeasurable(Exception):
    """A stream filter the guard cannot measure (and that is not an image filter)."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name


def _filters(data: bytes, stream_at: int) -> list[bytes] | None:
    """The filter names of the stream whose keyword starts at `stream_at`; [] if it has none; None if they
    cannot be read (an indirect reference)."""
    window = data[max(0, stream_at - _HEADER_WINDOW):stream_at]
    objs = list(_OBJ.finditer(window))
    head = window[objs[-1].end():] if objs else window
    m = _FILTER.search(head)
    if m is None:
        return []
    value = m.group(1)
    if value[:1] not in (b"[", b"/"):
        return None
    return [_ALIASES.get(n, n) for n in _NAME.findall(value)]


def _inflate(chunk: bytes, budget: int, keep: bool) -> tuple[int, bytes]:
    """Inflate one zlib stream (any valid zlib header), or raw deflate if the header is not valid. Returns
    (output size, output if `keep`). Raises `_Over` once the output passes `budget`. A damaged stream returns
    what was read before the damage: pdfium refuses the file if it matters."""
    ok_header = len(chunk) >= 2 and (chunk[0] & 0x0F) == 8 and ((chunk[0] << 8) | chunk[1]) % 31 == 0
    wbits_options = (zlib.MAX_WBITS, -zlib.MAX_WBITS) if ok_header else (-zlib.MAX_WBITS,)
    best: tuple[int, bytes] = (0, b"")
    for wbits in wbits_options:
        d = zlib.decompressobj(wbits)
        size, kept, data = 0, [], chunk
        try:
            while data and not d.eof:
                out = d.decompress(data, 1024 * 1024)
                size += len(out)
                if size > budget:
                    raise _Over
                if keep:
                    kept.append(out)
                    if size > _KEEP_CAP:
                        raise Unmeasurable("FlateDecode followed by another filter, too large to pass on")
                data = d.unconsumed_tail
        except zlib.error:
            pass
        if size > best[0]:
            best = (size, b"".join(kept))
        if d.eof:
            break
    return best


def _ascii_hex(chunk: bytes) -> bytes:
    body = chunk.split(b">", 1)[0]
    digits = bytes(c for c in body if c in b"0123456789abcdefABCDEF")
    if len(digits) % 2:
        digits += b"0"
    return bytes.fromhex(digits.decode("ascii"))


def _ascii85(chunk: bytes) -> bytes:
    body = chunk.split(b"~>", 1)[0].removeprefix(b"<~")
    try:
        return base64.a85decode(body, ignorechars=b" \t\n\r\v\f\x00")
    except ValueError:
        return b""  # damaged: pdfium refuses it if it matters


def _run_length(chunk: bytes, budget: int) -> bytes:
    out, i, n, size = [], 0, len(chunk), 0
    while i < n:
        c = chunk[i]
        if c == 128:
            break
        if c < 128:
            piece = chunk[i + 1:i + 2 + c]
            i += 2 + c
        else:
            piece = chunk[i + 1:i + 2] * (257 - c)
            i += 2
        size += len(piece)
        if size > budget:
            raise _Over
        out.append(piece)
    return b"".join(out)


def _decode_stream(chunk: bytes, filters: list[bytes] | None, budget: int) -> int:
    """Size of one stream after all its filters. Raises `_Over` or `Unmeasurable`."""
    if filters is None:
        raise Unmeasurable("an indirect /Filter entry")
    if not filters:
        return len(chunk)  # raw bytes
    data, size = chunk, len(chunk)
    for i, name in enumerate(filters):
        if name in _IMAGE:
            return size  # what follows is an image bounded by the pixel limits
        if name == b"FlateDecode":
            nxt = filters[i + 1] if i + 1 < len(filters) else None
            size, data = _inflate(data, budget, keep=nxt is not None and nxt not in _IMAGE)
        elif name == b"ASCIIHexDecode":
            data = _ascii_hex(data)
            size = len(data)
        elif name == b"ASCII85Decode":
            data = _ascii85(data)
            size = len(data)
        elif name == b"RunLengthDecode":
            data = _run_length(data, budget)
            size = len(data)
        else:
            raise Unmeasurable(name.decode("latin-1")[:40])
        if size > budget:
            raise _Over
    return size


def decoded_size(data: bytes, cap: int) -> int:
    """Total size of all the streams in a PDF after their filters are applied, stopping once it passes `cap`
    (it then returns a number above `cap`). Measures Flate with any valid zlib header (and raw deflate),
    ASCIIHex, ASCII85 and RunLength, alone or chained, and counts unfiltered streams by their length. Image
    filters (DCT, JPX, CCITT, JBIG2) are let through: the pixel limits bound them. Any other filter raises
    `Unmeasurable`. Memory use stays small: Flate output is counted in pieces and thrown away."""
    total, pos = 0, 0
    while True:
        m = _STREAM.search(data, pos)
        if m is None:
            return total
        start = m.end()
        end = data.find(b"endstream", start)
        end = len(data) if end < 0 else end
        pos = end if end > start else start
        if end <= start:
            continue
        try:
            total += _decode_stream(data[start:end], _filters(data, m.start()), cap - total)
        except _Over:
            return cap + 1
        if total > cap:
            return total


def _pdf_pages(fp: BinaryIO, limits: Limits) -> int:
    fp.seek(0)
    try:
        too_big = decoded_size(fp.read(), limits.max_decoded) > limits.max_decoded
    except Unmeasurable as e:
        raise RejectedFile("unsupported_pdf_feature",
                           f"The PDF uses a compression method this system cannot check ({e.name}). "
                           "Save it again as a plain PDF and upload that.") from None
    if too_big:
        raise RejectedFile("decompressed_too_large",
                           f"The PDF expands to more than {limits.max_decoded // (1024 * 1024)} MB when opened.")
    fp.seek(0)
    with _PDFIUM_LOCK:
        try:
            pdf = pdfium.PdfDocument(fp, autoclose=False)
        except pdfium.PdfiumError as e:
            if "password" in str(e).lower():
                raise RejectedFile("encrypted", "Password-protected PDFs are not accepted.") from None
            raise RejectedFile("malformed", "The PDF could not be read.") from None
        try:
            n = len(pdf)
            if n <= limits.max_pages:
                scale = PDF_RENDER_DPI / 72
                for i in range(n):
                    try:
                        w, h = pdf.get_page_size(i)
                    except pdfium.PdfiumError:
                        raise RejectedFile("malformed", "The PDF could not be read.") from None
                    if w * scale * h * scale > limits.max_pdf_page_pixels:
                        raise RejectedFile("image_too_large", "A PDF page is larger than "
                                           f"{limits.max_pdf_page_pixels // 1_000_000} megapixels when read at {PDF_RENDER_DPI} dpi.")
            return n
        finally:
            pdf.close()


def _image_pages(fp: BinaryIO, media_type: str, limits: Limits) -> int:
    fp.seek(0)
    try:
        with Image.open(fp) as img:
            if img.format != PIL_FORMAT[media_type]:
                raise RejectedFile("malformed", "The image could not be read.")
            frames = int(getattr(img, "n_frames", 1))
            if media_type == PNG and frames > 1:
                raise RejectedFile("unsupported_type", "Animated PNG files are not accepted.", 415)
            if frames > limits.max_pages:
                raise RejectedFile("too_many_pages", f"The file has more than {limits.max_pages} pages.")
            for i in range(frames):
                img.seek(i)
                w, h = img.size
                # Checked before decoding, so a small file cannot expand into a huge image.
                if w * h > limits.max_pixels:
                    raise RejectedFile("image_too_large",
                                       f"A page image is larger than {limits.max_pixels // 1_000_000} megapixels.")
                img.load()  # full decode: truncated or corrupt data fails here
            return frames
    except RejectedFile:
        raise
    except Image.DecompressionBombError:
        raise RejectedFile("image_too_large",
                           f"A page image is larger than {limits.max_pixels // 1_000_000} megapixels.") from None
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, EOFError):
        raise RejectedFile("malformed", "The image could not be read.") from None


def inspect(fp: BinaryIO, size: int, filename: str, limits: Limits) -> FileInfo:
    """Check a fully received upload. `fp` must be seekable and hold exactly `size` bytes."""
    if size == 0:
        raise RejectedFile("empty", "The file is empty.")
    if size > limits.max_bytes:
        raise RejectedFile("too_large", f"The file is larger than {limits.max_bytes // (1024 * 1024)} MB.", 413)
    fp.seek(0)
    media_type = sniff(fp.read(16))
    if media_type is None:
        raise RejectedFile("unsupported_type", "Only PDF, PNG, JPEG and TIFF files are accepted.", 415)
    check_extension(media_type, filename)
    pages = _pdf_pages(fp, limits) if media_type == PDF else _image_pages(fp, media_type, limits)
    if pages < 1:
        raise RejectedFile("malformed", "The file has no pages.")
    if pages > limits.max_pages:
        raise RejectedFile("too_many_pages", f"The file has more than {limits.max_pages} pages.")
    fp.seek(0)
    return FileInfo(media_type=media_type, page_count=pages)
