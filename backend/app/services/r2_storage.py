import asyncio
import logging
from functools import lru_cache

import boto3
from botocore.client import Config

from app.config import get_settings

logger = logging.getLogger(__name__)


@lru_cache
def _s3_client():
    settings = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_url.rstrip("/"),
        aws_access_key_id=settings.s3_access_id,
        aws_secret_access_key=settings.s3_secret_access_key,
        config=Config(signature_version="s3v4"),
    )


def upload_audio_bytes(*, key: str, data: bytes) -> str:
    settings = get_settings()
    if not settings.s3_url or not settings.s3_access_id or not settings.s3_secret_access_key:
        raise ValueError("R2/S3 is not configured")
    client = _s3_client()
    client.put_object(
        Bucket=settings.s3_bucket,
        Key=key,
        Body=data,
        ContentType="audio/mpeg",
    )
    if settings.r2_public_base_url:
        base = settings.r2_public_base_url.rstrip("/")
        return f"{base}/{key}"

    return client.generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.s3_bucket, "Key": key},
        ExpiresIn=60 * 60 * 24 * 7,
    )


async def upload_audio(*, key: str, data: bytes) -> str:
    return await asyncio.to_thread(upload_audio_bytes, key=key, data=data)
