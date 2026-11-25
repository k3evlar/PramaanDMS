"""Phase 18, threat T15: document content kept in the database (OCR text, field values,
fingerprint records) is encrypted, so a database dump shows none of it."""

from __future__ import annotations

import pytest
from sqlalchemy import Column, Integer, MetaData, Table, create_engine, insert, select, text

from app.crypto import envelope
from app.crypto.dbfield import EncryptedJSON, set_key_service
from app.crypto.keys import LocalKeyService
from app.evidence.storage import StorageError

RECORD = {"fields": [{"field": "district", "raw": "Rajkhet", "value": "rajkhet"}], "text": "Ravi Kumar of Kotwali"}


@pytest.fixture
def db():  # type: ignore[no-untyped-def]
    eng = create_engine("sqlite://")
    md = MetaData()
    fm = Table("field_maps", md, Column("id", Integer, primary_key=True), Column("record", EncryptedJSON("field_maps")))
    ocr = Table("ocr_results", md, Column("id", Integer, primary_key=True), Column("record", EncryptedJSON("ocr_results")))
    md.create_all(eng)
    return eng, fm, ocr


def test_rows_are_stored_encrypted_and_read_back_whole(db) -> None:  # type: ignore[no-untyped-def]
    eng, fm, _ = db
    ks = LocalKeyService()
    set_key_service(ks)
    with eng.begin() as c:
        c.execute(insert(fm).values(id=1, record=RECORD))
    with eng.connect() as c:
        raw = c.execute(text("select record from field_maps")).scalar_one()
        assert "Rajkhet" not in raw and "Kotwali" not in raw and '"_enc": "PRMENC1"' in raw
        assert c.execute(select(fm.c.record)).scalar_one() == RECORD


def test_a_value_moved_to_another_table_does_not_open(db) -> None:  # type: ignore[no-untyped-def]
    eng, fm, ocr = db
    set_key_service(LocalKeyService())
    with eng.begin() as c:
        c.execute(insert(fm).values(id=1, record=RECORD))
        raw = c.execute(text("select record from field_maps")).scalar_one()
        c.execute(text("insert into ocr_results (id, record) values (1, :r)"), {"r": raw})
    with eng.connect() as c, pytest.raises(envelope.IntegrityError_):
        c.execute(select(ocr.c.record)).scalar_one()


def test_a_plain_row_is_refused_while_encryption_is_on_unless_allowed(db) -> None:  # type: ignore[no-untyped-def]
    """Review finding 2: a plain value written behind the app's back is not read as genuine."""
    eng, fm, _ = db
    with eng.begin() as c:  # encryption off: stored as plain JSON
        c.execute(insert(fm).values(id=1, record=RECORD))
    set_key_service(LocalKeyService())
    with eng.connect() as c:
        assert "Rajkhet" in c.execute(text("select record from field_maps")).scalar_one()
        with pytest.raises(envelope.IntegrityError_, match="plain row"):
            c.execute(select(fm.c.record)).scalar_one()
    set_key_service(LocalKeyService(), allow_plain_rows=True)  # a migrated deployment with old rows
    with eng.connect() as c:
        assert c.execute(select(fm.c.record)).scalar_one() == RECORD


def test_an_encrypted_row_without_a_key_service_is_an_error(db) -> None:  # type: ignore[no-untyped-def]
    eng, fm, _ = db
    set_key_service(LocalKeyService())
    with eng.begin() as c:
        c.execute(insert(fm).values(id=1, record=RECORD))
    set_key_service(None)
    with eng.connect() as c, pytest.raises(StorageError):
        c.execute(select(fm.c.record)).scalar_one()


def test_rows_keep_opening_after_a_rotation(db) -> None:  # type: ignore[no-untyped-def]
    eng, fm, _ = db
    ks = LocalKeyService()
    set_key_service(ks)
    with eng.begin() as c:
        c.execute(insert(fm).values(id=1, record=RECORD))
    ks.rotate()
    with eng.connect() as c:
        assert c.execute(select(fm.c.record)).scalar_one() == RECORD  # old KEK version kept for decryption
