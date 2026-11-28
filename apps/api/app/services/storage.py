"""Tenant-scoped Object Storage service (Vercel Blob, S3/R2 via boto3, or local disk)."""

from __future__ import annotations

import os
from pathlib import Path
import boto3
from app.core.config import get_settings


class ObjectStorageService:
    def __init__(self):
        self.settings = get_settings()
        self.local_root = Path(self.settings.local_storage_dir).resolve()
        self._s3 = None
        if self.settings.storage_backend == "s3":
            self._s3 = boto3.client(
                "s3",
                endpoint_url=self.settings.s3_endpoint_url or None,
                aws_access_key_id=self.settings.s3_access_key,
                aws_secret_access_key=self.settings.s3_secret_key,
            )
        elif self.settings.storage_backend == "local":
            self.local_root.mkdir(parents=True, exist_ok=True)

    def _use_vercel_blob(self) -> bool:
        return self.settings.storage_backend == "vercel_blob" or (
            self.settings.storage_backend == "local"
            and bool(self.settings.blob_read_write_token or os.environ.get("BLOB_READ_WRITE_TOKEN"))
        )

    def put_bytes(self, tenant_id: str, rel_key: str, data: bytes, content_type: str = "application/pdf") -> str:
        safe_rel = rel_key.lstrip("/").replace("..", "")
        object_key = f"tenants/{tenant_id}/{safe_rel}"

        if self._use_vercel_blob():
            from vercel.blob import sync as vercel_blob

            vercel_blob.put_blob(
                object_key,
                data,
                access="private",
                content_type=content_type,
                add_random_suffix=False,
                allow_overwrite=True,
            )
            return object_key

        if self.settings.storage_backend == "local":
            dest = self.local_root / object_key
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            return object_key

        self._s3.put_object(
            Bucket=self.settings.s3_bucket,
            Key=object_key,
            Body=data,
            ContentType=content_type,
        )
        return object_key

    def get_bytes(self, tenant_id: str, object_key: str) -> bytes:
        expected_prefix = f"tenants/{tenant_id}/"
        if not object_key.startswith(expected_prefix):
            raise PermissionError("Cross-tenant object access denied")

        if self._use_vercel_blob():
            from vercel.blob import sync as vercel_blob

            res = vercel_blob.get_blob(object_key, access="private")
            return res.body

        if self.settings.storage_backend == "local":
            target = (self.local_root / object_key).resolve()
            if not str(target).startswith(str(self.local_root)) or not target.exists():
                raise FileNotFoundError(object_key)
            return target.read_bytes()

        resp = self._s3.get_object(Bucket=self.settings.s3_bucket, Key=object_key)
        return resp["Body"].read()


storage_service = ObjectStorageService()
