"""Transcript storage: S3 in production, a local directory in development."""
import asyncio
import json
from pathlib import Path

from ..config import get_settings


def _s3():
    import boto3

    s = get_settings()
    kwargs = {"region_name": s.s3_region}
    if s.s3_endpoint_url:
        kwargs["endpoint_url"] = s.s3_endpoint_url
    return boto3.client("s3", **kwargs)


def transcript_key(user_id: str, conversation_id: str) -> str:
    return f"transcripts/{user_id}/{conversation_id}.json"


async def put_json(key: str, payload: dict) -> str:
    s = get_settings()
    body = json.dumps(payload, ensure_ascii=False).encode()
    if s.s3_bucket:
        await asyncio.to_thread(
            lambda: _s3().put_object(Bucket=s.s3_bucket, Key=key, Body=body, ContentType="application/json",
                                     ServerSideEncryption="AES256"))
    else:
        path = Path(s.local_storage_dir) / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    return key


async def get_json(key: str) -> dict | None:
    s = get_settings()
    try:
        if s.s3_bucket:
            obj = await asyncio.to_thread(lambda: _s3().get_object(Bucket=s.s3_bucket, Key=key))
            return json.loads(obj["Body"].read())
        return json.loads((Path(s.local_storage_dir) / key).read_bytes())
    except Exception:  # noqa: BLE001 - missing object / unreadable
        return None


async def presigned_url(key: str, expires: int = 300) -> str | None:
    s = get_settings()
    if not s.s3_bucket:
        return None
    return await asyncio.to_thread(
        lambda: _s3().generate_presigned_url("get_object", Params={"Bucket": s.s3_bucket, "Key": key}, ExpiresIn=expires))
