"""Imports every model so the metadata (and Alembic) sees all tables."""

from .access.models import ApprovalRequest
from .auth.models import AuthSession, BackupCode, User
from .cases.models import Case, CaseMember
from .crypto.models import KeyUsage, ObjectKey
from .custody.holds_models import ArchiveRecord, LegalHold, LegalHoldRelease
from .custody.models import CustodyEvent
from .db import Base
from .evidence.models import Document, DocumentVersion, Fingerprint, StorageObject, Verdict
from .investigate.models import IntegrityCheckpoint
from .legalhash.models import FieldMap, OcrResult, ProcessingJob
from .ledger.models import LedgerAlert, LedgerLeaf, LedgerState, TreeHead
from .reports.models import Report
from .seal.models import Seal, SealTimestamp
from .verify.copies_models import PublicCheck, PublicCheckResult, QrCopy, QrCopyDecision, QrCopyRequest
from .verify.models import Candidate, CandidateFieldMap

__all__ = ["ApprovalRequest", "ArchiveRecord", "LegalHold", "LegalHoldRelease", "AuthSession", "BackupCode", "Base", "Candidate", "CandidateFieldMap", "Case", "CaseMember", "CustodyEvent", "Document", "KeyUsage", "ObjectKey",
           "DocumentVersion", "FieldMap", "Fingerprint", "IntegrityCheckpoint", "LedgerAlert", "LedgerLeaf", "LedgerState", "OcrResult", "ProcessingJob", "PublicCheck", "PublicCheckResult", "QrCopy", "QrCopyDecision", "QrCopyRequest", "Report", "Seal", "SealTimestamp", "StorageObject", "TreeHead", "User", "Verdict"]
