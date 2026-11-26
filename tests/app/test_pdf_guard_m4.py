"""M4 review fix 3: the PDF decompression guard must measure every stream pdfium can expand, not only the
ones whose first byte is 0x78 (the reviewer's probe_bomb.py), and must refuse filters it cannot measure."""

from __future__ import annotations

import base64
import io
import zlib

import pytest

from app.evidence.filetypes import Limits, RejectedFile, Unmeasurable, decoded_size, inspect

CAP = 8 * 1024 * 1024
LIM = Limits(25 * 1024 * 1024, 30, 40_000_000, CAP, 40_000_000)
BIG = b" " * (CAP * 3) + b"0 0 1 rg 10 10 50 50 re f\n"  # 24 MB of page content: three times the cap


def pdf(streams: list[tuple[bytes, bytes]]) -> bytes:
    """A one-page PDF. `streams` is [(dictionary entries, stream bytes)]; the first one is the page content."""
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Contents 4 0 R >>"]
    for entries, body in streams:
        objs.append(b"<< /Length %d %s >>\nstream\n" % (len(body), entries) + body + b"\nendstream")
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(out.tell())
        out.write(b"%d 0 obj\n" % i + o + b"\nendobj\n")
    x = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1))
    for o in offs:
        out.write(b"%010d 00000 n \n" % o)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x))
    return out.getvalue()


def flate(raw: bytes, wbits: int = 15) -> bytes:
    c = zlib.compressobj(9, zlib.DEFLATED, wbits)
    return c.compress(raw) + c.flush()


def refused(data: bytes) -> str:
    with pytest.raises(RejectedFile) as e:
        inspect(io.BytesIO(data), len(data), "x.pdf", LIM)
    return e.value.code


FLATE = b"/Filter /FlateDecode"


def test_a_flate_stream_with_the_usual_header_is_still_counted() -> None:
    assert refused(pdf([(FLATE, flate(BIG))])) == "decompressed_too_large"


@pytest.mark.parametrize("wbits", [9, 10, 12, 14])
def test_a_flate_stream_with_another_valid_zlib_header_is_counted(wbits: int) -> None:
    body = flate(BIG, wbits)
    assert body[0] != 0x78  # the case the old guard skipped
    assert refused(pdf([(FLATE, body)])) == "decompressed_too_large"


def test_raw_deflate_under_flatedecode_is_counted_too() -> None:
    assert refused(pdf([(FLATE, flate(BIG, -15))])) == "decompressed_too_large"


def test_asciihex_then_flate_is_counted() -> None:
    body = flate(BIG).hex().encode() + b">"
    assert refused(pdf([(b"/Filter [/ASCIIHexDecode /FlateDecode]", body)])) == "decompressed_too_large"


def test_ascii85_then_flate_is_counted() -> None:
    body = base64.a85encode(flate(BIG)) + b"~>"
    assert refused(pdf([(b"/Filter [/ASCII85Decode /FlateDecode]", body)])) == "decompressed_too_large"


def test_many_small_streams_are_added_up() -> None:
    piece = flate(b" " * (3 * 1024 * 1024))
    data = pdf([(FLATE, piece)] * 4)  # 12 MB together, 3 MB each
    assert decoded_size(data, CAP) > CAP
    assert refused(data) == "decompressed_too_large"


def test_unfiltered_streams_count_against_the_total() -> None:
    data = pdf([(b"", b" " * 5000)])
    assert decoded_size(data, 1000) > 1000
    assert decoded_size(data, 10_000) >= 5000


def test_runlength_expansion_is_measured() -> None:
    body = bytes([129, 0x20]) * 40_000 + bytes([128])  # 129 -> repeat 128 times: 5 MB
    data = pdf([(b"/Filter /RunLengthDecode", body)])
    assert decoded_size(data, 100_000_000) == 128 * 40_000
    assert decoded_size(data, 1_000_000) > 1_000_000


@pytest.mark.parametrize("entries", [b"/Filter /LZWDecode", b"/Filter [/ASCII85Decode /LZWDecode]", b"/Filter /Crypt",
                                     b"/Filter 9 0 R", b"/Filter /SomethingNew"])
def test_a_filter_that_cannot_be_measured_is_refused_with_a_clear_code(entries: bytes) -> None:
    data = pdf([(entries, b"abc")])
    with pytest.raises(Unmeasurable):
        decoded_size(data, CAP)
    with pytest.raises(RejectedFile) as e:
        inspect(io.BytesIO(data), len(data), "x.pdf", LIM)
    assert e.value.code == "unsupported_pdf_feature" and e.value.status == 422


@pytest.mark.parametrize("name", [b"DCTDecode", b"JPXDecode", b"CCITTFaxDecode", b"JBIG2Decode"])
def test_image_filters_are_let_through_because_the_pixel_limits_bound_them(name: bytes) -> None:
    data = pdf([(b"/Filter /" + name, b"\x00" * 1000)])
    assert 1000 <= decoded_size(data, CAP) <= 1002
    data = pdf([(b"/Filter [/FlateDecode /" + name + b"]", flate(b"\x00" * 1000))])
    assert 1000 <= decoded_size(data, CAP) <= 1002


def test_an_ordinary_pdf_still_passes() -> None:
    data = pdf([(FLATE, flate(b"0 0 1 rg 10 10 50 50 re f\n")), (b"", b"")])
    assert inspect(io.BytesIO(data), len(data), "ok.pdf", LIM).page_count == 1
    data = pdf([(b"/Filter [/ASCIIHexDecode /FlateDecode]", flate(b"0 0 1 rg 10 10 50 50 re f\n").hex().encode() + b">")])
    assert inspect(io.BytesIO(data), len(data), "ok2.pdf", LIM).page_count == 1
