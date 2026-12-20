"""S3 兼容对象存储（原文快照，仅内部使用，Q16：只存提取后的正文 + 必要元数据）。"""

from __future__ import annotations

import logging
from typing import Any

from app.core.config import Settings

logger = logging.getLogger(__name__)


def upload_snapshot(
    settings: Settings,
    key: str,
    body: str | bytes,
    *,
    content_type: str = "text/plain; charset=utf-8",
    client: Any = None,
) -> str | None:
    """上传快照到 S3/MinIO；未配置或失败时返回 None（调用方降级为仅存元数据摘要，见 S8）。"""
    if client is None:
        if not settings.s3_endpoint_url:
            return None
        try:
            import boto3

            client = boto3.client(
                "s3",
                endpoint_url=settings.s3_endpoint_url,
                aws_access_key_id=settings.s3_access_key,
                aws_secret_access_key=settings.s3_secret_key,
                region_name=settings.s3_region,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("对象存储客户端初始化失败，跳过快照: %s", exc)
            return None
    try:
        data = body.encode("utf-8") if isinstance(body, str) else body
        client.put_object(Bucket=settings.s3_bucket, Key=key, Body=data, ContentType=content_type)
        return f"s3://{settings.s3_bucket}/{key}"
    except Exception as exc:  # noqa: BLE001
        logger.warning("快照上传失败（降级为仅元数据）: %s", exc)
        return None


def delete_snapshot(settings: Settings, snapshot_path: str | None, *, client: Any = None) -> tuple[bool, str | None]:
    """删除内部快照对象（TD-D11）。

    返回 (ok, error)：
    - 对象不存在（NoSuchKey / 404）视为成功（幂等，已删除或本就不存在）；
    - 未配置对象存储、路径非法、客户端异常返回失败原因，由调用方保留原路径以便重试。
    """
    if not snapshot_path or not snapshot_path.startswith("s3://"):
        return False, "invalid snapshot path"
    if client is None:
        if not settings.s3_endpoint_url:
            return False, "S3 未配置"
        try:
            import boto3

            client = boto3.client(
                "s3",
                endpoint_url=settings.s3_endpoint_url,
                aws_access_key_id=settings.s3_access_key,
                aws_secret_access_key=settings.s3_secret_key,
                region_name=settings.s3_region,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("对象存储客户端初始化失败，无法删除快照 %s: %s", snapshot_path, exc)
            return False, f"client init failed: {type(exc).__name__}: {exc}"[:300]
    bucket, _, key = snapshot_path[len("s3://") :].partition("/")
    if not bucket or not key:
        return False, "invalid snapshot path"
    try:
        client.delete_object(Bucket=bucket, Key=key)
        return True, None
    except Exception as exc:  # noqa: BLE001
        code = str((getattr(exc, "response", None) or {}).get("Error", {}).get("Code", ""))
        if code in {"NoSuchKey", "404", "NotFound"}:
            return True, None
        if getattr(exc, "response", None) is None and "NoSuchKey" in str(exc):
            return True, None
        logger.warning("删除快照失败 %s: %s", snapshot_path, exc)
        return False, f"{type(exc).__name__}: {exc}"[:300]


def download_snapshot(settings: Settings, snapshot_path: str | None, *, client: Any = None) -> str | None:
    """读取内部快照文本（s3://bucket/key）；失败或未配置返回 None，由调用方降级为元数据摘要。"""
    if not snapshot_path or not snapshot_path.startswith("s3://"):
        return None
    if client is None:
        if not settings.s3_endpoint_url:
            return None
        try:
            import boto3

            client = boto3.client(
                "s3",
                endpoint_url=settings.s3_endpoint_url,
                aws_access_key_id=settings.s3_access_key,
                aws_secret_access_key=settings.s3_secret_key,
                region_name=settings.s3_region,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("对象存储客户端初始化失败，无法读取快照: %s", exc)
            return None
    try:
        bucket, _, key = snapshot_path[len("s3://") :].partition("/")
        obj = client.get_object(Bucket=bucket, Key=key)
        return obj["Body"].read().decode("utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        logger.warning("读取快照失败（降级为元数据摘要）%s: %s", snapshot_path, exc)
        return None
