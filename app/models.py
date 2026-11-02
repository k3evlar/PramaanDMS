"""Imports every model so the metadata (and Alembic) sees all tables."""

from .cases.models import Case, CaseMember
from .custody.models import CustodyEvent
from .db import Base
from .evidence.models import Document, DocumentVersion, Fingerprint, StorageObject, Verdict
from .legalhash.models import FieldMap, OcrResult, ProcessingJob
from .verify.models import Candidate, CandidateFieldMap

__all__ = ["Base", "Candidate", "CandidateFieldMap", "Case", "CaseMember", "CustodyEvent", "Document",
           "DocumentVersion", "FieldMap", "Fingerprint", "OcrResult", "ProcessingJob", "StorageObject", "Verdict"]
