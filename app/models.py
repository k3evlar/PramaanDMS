"""Imports every model so the metadata (and Alembic) sees all tables."""

from .access.models import ApprovalRequest
from .auth.models import AuthSession, BackupCode, User
from .cases.models import Case, CaseMember
from .crypto.models import KeyUsage, ObjectKey
from .custody.models import CustodyEvent
from .db import Base
from .evidence.models import Document, DocumentVersion, Fingerprint, StorageObject, Verdict
from .legalhash.models import FieldMap, OcrResult, ProcessingJob
from .verify.models import Candidate, CandidateFieldMap

__all__ = ["ApprovalRequest", "AuthSession", "BackupCode", "Base", "Candidate", "CandidateFieldMap", "Case", "CaseMember", "CustodyEvent", "Document", "KeyUsage", "ObjectKey",
           "DocumentVersion", "FieldMap", "Fingerprint", "OcrResult", "ProcessingJob", "StorageObject", "User", "Verdict"]
