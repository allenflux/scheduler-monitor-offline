import asyncio
import mimetypes
from concurrent.futures import ThreadPoolExecutor
from typing import Tuple

import boto3
from botocore.config import Config

from .config import (
    S3_ENDPOINT, S3_ACCESS_KEY_ID, S3_SECRET_ACCESS_KEY, S3_BUCKET,
    S3_REGION, S3_URL_SIGN, S3_PUBLIC_URL, S3_MAX_CONCURRENT
)

_executor = ThreadPoolExecutor(max_workers=S3_MAX_CONCURRENT)

def _get_s3_client():
    missing = []
    if not (S3_ENDPOINT or "").strip():
        missing.append("SCHEDULER_MONITOR_S3_ENDPOINT（对象存储 Endpoint，如 https://<account>.r2.cloudflarestorage.com）")
    if not (S3_ACCESS_KEY_ID or "").strip():
        missing.append("SCHEDULER_MONITOR_S3_ACCESS_KEY_ID")
    if not (S3_SECRET_ACCESS_KEY or "").strip():
        missing.append("SCHEDULER_MONITOR_S3_SECRET_ACCESS_KEY")
    if not (S3_BUCKET or "").strip():
        missing.append("SCHEDULER_MONITOR_S3_BUCKET")
    if not S3_URL_SIGN and not (S3_PUBLIC_URL or "").strip():
        missing.append("SCHEDULER_MONITOR_S3_PUBLIC_URL（未开启签名 URL 时必填公开访问域名，或设置 SCHEDULER_MONITOR_S3_URL_SIGN=true）")
    if missing:
        raise RuntimeError(
            "[scheduler-monitor] S3 上传已启用（SCHEDULER_MONITOR_S3_ENABLED=true），但缺少以下必填环境变量"
            "（原默认 R2 Endpoint 与业务域名已脱敏移除）：\n- " + "\n- ".join(missing)
        )
    session = boto3.session.Session()
    return session.client(
        's3',
        endpoint_url=S3_ENDPOINT,
        aws_access_key_id=S3_ACCESS_KEY_ID,
        aws_secret_access_key=S3_SECRET_ACCESS_KEY,
        region_name=S3_REGION,
        config=Config(signature_version='s3v4')
    )

def _upload_file_sync(local_path: str, s3_key: str) -> Tuple[str, str]:
    client = _get_s3_client()
    extra_args = {}
    content_type, _ = mimetypes.guess_type(local_path)
    if content_type:
        extra_args['ContentType'] = content_type

    client.upload_file(local_path, S3_BUCKET, s3_key, ExtraArgs=extra_args)

    object_url = f"s3://{S3_BUCKET}/{s3_key}"
    if S3_URL_SIGN:
        signed_url = client.generate_presigned_url(
            'get_object',
            Params={'Bucket': S3_BUCKET, 'Key': s3_key},
            ExpiresIn=3600
        )
    else:
        host = S3_PUBLIC_URL if S3_PUBLIC_URL else S3_ENDPOINT
        signed_url = f"{host}/{s3_key}"
    
    return object_url, signed_url

async def upload_file_async(local_path: str, s3_key: str) -> Tuple[str, str]:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_executor, _upload_file_sync, local_path, s3_key)
