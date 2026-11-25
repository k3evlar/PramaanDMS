"""Store for derived files: cleaned page images made by OCR (Phase 6).

The bucket (`pramaan-derived` by default) holds ONLY files that can be rebuilt from the
originals: delete it and re-running the OCR jobs gives the same files (same input, same
settings, same bytes). It has versioning but no Object Lock, unlike the originals bucket.
It never holds evidence.

Phase 17 (access control) must cover this bucket: cleaned images show the same content as
the originals, so reading them needs the same case-level permission.
"""

from __future__ import annotations

import threading
from typing import Protocol

from ..evidence.storage import StorageError


class DerivedStore(Protocol):
    bucket: str

    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def read(self, key: str) -> bytes: ...


class S3DerivedStore:
    def __init__(self, *, endpoint: str, access_key: str, secret_key: str, bucket: str, client=None) -> None:  # type: ignore[no-untyped-def]
        self.bucket = bucket
        if client is None:
            import boto3
            from botocore.config import Config
            client = boto3.client(
                "s3", endpoint_url=endpoint, aws_access_key_id=access_key, aws_secret_access_key=secret_key,
                region_name="us-east-1",
                config=Config(signature_version="s3v4", s3={"addressing_style": "path"}, connect_timeout=3,
                              read_timeout=30, retries={"max_attempts": 2, "mode": "standard"},
                              request_checksum_calculation="when_required",
                              response_checksum_validation="when_required"))
        self._s3 = client

    @classmethod
    def from_settings(cls, s) -> "S3DerivedStore":  # type: ignore[no-untyped-def]
        return cls(endpoint=str(s.s3_endpoint).rstrip("/"), access_key=s.s3_access_key.get_secret_value(),
                   secret_key=s.s3_secret_key.get_secret_value(), bucket=s.derived_bucket)

    def put(self, key: str, data: bytes, content_type: str) -> None:
        import base64
        import hashlib

        from botocore.exceptions import BotoCoreError, ClientError
        md5 = base64.b64encode(hashlib.md5(data, usedforsecurity=False).digest()).decode()
        try:
            self._s3.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type, ContentMD5=md5,
                                Metadata={"sha256": hashlib.sha256(data).hexdigest()})
        except (ClientError, BotoCoreError) as e:
            raise StorageError("derived store put_object failed") from e

    def read(self, key: str) -> bytes:
        from botocore.exceptions import BotoCoreError, ClientError
        try:
            return self._s3.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        except (ClientError, BotoCoreError) as e:
            raise StorageError("derived store get_object failed") from e

    def keys(self) -> list[str]:
        """Every key in the bucket (Phase 18 migration)."""
        from botocore.exceptions import BotoCoreError, ClientError
        try:
            pages = self._s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket)
            return sorted(o["Key"] for page in pages for o in page.get("Contents", []))
        except (ClientError, BotoCoreError) as e:
            raise StorageError("derived store list failed") from e


class InMemoryDerivedStore:
    """Test stand-in."""

    def __init__(self, bucket: str = "pramaan-derived") -> None:
        self.bucket = bucket
        self.objects: dict[str, bytes] = {}
        self._lock = threading.Lock()
        self.fail_next_put = False

    def put(self, key: str, data: bytes, content_type: str) -> None:
        with self._lock:
            if self.fail_next_put:
                self.fail_next_put = False
                raise StorageError("simulated storage outage")
            self.objects[key] = data

    def read(self, key: str) -> bytes:
        if key not in self.objects:
            raise StorageError("no such derived object")
        return self.objects[key]

    def keys(self) -> list[str]:
        return sorted(self.objects)
