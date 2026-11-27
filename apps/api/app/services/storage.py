"""Tenant-scoped Object Storage service (S3/R2 via boto3 or local disk store in dev)."""

from __future__ import annotations

from pathlib import Path
import boto3
from app.core.config import get_settings


class ObjectStorageService:
    def __init__(self):
        self.settings = get_settings()
        self.local_root = Path(self.settings.local_storage_dir).resolve()
        if self.settings.storage_backend == "local":
            self.local_root.mkdir(parents=True, exist_ok=True)
            self._s3 = None
        else:
            self._s3 = boto3.client(
                "s3",
                endpoint_url=self.settings.s3_endpoint_url or None,
                aws_access_key_id=self.settings.s3_access_key,
                aws_secret_access_key=self.settings.s3_secret_key,
            )

    def put_bytes(self, tenant_id: str, rel_key: str, data: bytes, content_type: str = "application/pdf") -> str:
        safe_rel = rel_key.lstrip("/").replace("..", "")
        object_key = f"tenants/{tenant_id}/{safe_rel}"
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
        if self.settings.storage_backend == "local":
            target = (self.local_root / object_key).resolve()
            if not str(target).startswith(str(self.local_root)) or not target.exists():
                raise FileNotFoundError(object_key)
            return target.read_bytes()

        resp = self._s3.get_object(Bucket=self.settings.s3_bucket, Key=object_key)
        return resp["Body"].read()


storage_service = ObjectStorageService()
