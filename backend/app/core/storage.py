from __future__ import annotations

import asyncio
from urllib.parse import urlparse

import boto3
from botocore.client import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings


def get_s3_client():
    """Return a boto3 S3 client pointed at MinIO or Railway S3-compatible Bucket."""
    endpoint = settings.MINIO_ENDPOINT.strip()
    if endpoint.startswith("http://") or endpoint.startswith("https://"):
        endpoint_url = endpoint
    else:
        scheme = "https" if settings.MINIO_USE_SSL else "http"
        endpoint_url = f"{scheme}://{endpoint}"
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=settings.MINIO_ROOT_USER,
        aws_secret_access_key=settings.MINIO_ROOT_PASSWORD,
        config=BotoConfig(signature_version="s3v4"),
        region_name=settings.MINIO_REGION,
    )


def ensure_bucket_exists(bucket_name: str | None = None) -> str:
    """Create the datalake bucket if it does not already exist."""
    target = bucket_name or settings.MINIO_BUCKET
    client = get_s3_client()
    try:
        client.head_bucket(Bucket=target)
    except ClientError:
        client.create_bucket(Bucket=target)
    return target


def parse_s3a_uri(uri: str) -> tuple[str, str]:
    parsed = urlparse(uri)
    if parsed.scheme not in ("s3", "s3a") or not parsed.netloc:
        raise ValueError(f"Invalid S3/S3A URI: {uri}")
    return parsed.netloc, parsed.path.lstrip("/")


def _upload_bytes_sync(key: str, data: bytes, content_type: str) -> str:
    bucket = ensure_bucket_exists()
    client = get_s3_client()
    client.put_object(
        Bucket=bucket,
        Key=key.lstrip("/"),
        Body=data,
        ContentType=content_type,
    )
    return f"s3a://{bucket}/{key.lstrip('/')}"


def _download_bytes_sync(uri: str) -> bytes:
    bucket, key = parse_s3a_uri(uri)
    client = get_s3_client()
    obj = client.get_object(Bucket=bucket, Key=key)
    return obj["Body"].read()


def _delete_object_sync(uri: str) -> None:
    bucket, key = parse_s3a_uri(uri)
    client = get_s3_client()
    client.delete_object(Bucket=bucket, Key=key)


async def upload_bytes(key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
    return await asyncio.to_thread(_upload_bytes_sync, key, data, content_type)


async def download_bytes(uri: str) -> bytes:
    return await asyncio.to_thread(_download_bytes_sync, uri)


async def delete_object(uri: str) -> None:
    await asyncio.to_thread(_delete_object_sync, uri)


def ping_minio() -> bool:
    """Verify MinIO reachability and datalake bucket existence."""
    try:
        client = get_s3_client()
        client.head_bucket(Bucket=settings.MINIO_BUCKET)
        return True
    except (BotoCoreError, ClientError):
        return False
