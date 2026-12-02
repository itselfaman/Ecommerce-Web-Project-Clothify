"""Persist validated review photos locally or in an external Supabase bucket."""
import logging
from pathlib import Path
import re
from urllib.parse import quote
import httpx
from fastapi import HTTPException
from .config import settings

logger = logging.getLogger(__name__)


def cloud_settings():
    config = settings()
    if not config.supabase_url.startswith('https://') or not config.supabase_service_role_key:
        raise HTTPException(503, 'Photo storage is not configured.')
    base = config.supabase_url.rstrip('/')
    bucket = quote(config.supabase_storage_bucket, safe='')
    headers = {'Authorization': 'Bearer ' + config.supabase_service_role_key,
               'apikey': config.supabase_service_role_key}
    return base, bucket, headers


def save_photo(name, data):
    if not re.fullmatch(r'[0-9a-f]{32}\.jpg', name):
        raise ValueError('Invalid generated photo name')
    if settings().media_backend == 'local':
        directory = Path(settings().upload_dir)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / name).write_bytes(data)
        return '/api/media/' + name
    base, bucket, headers = cloud_settings()
    try:
        with httpx.Client(timeout=20) as client:
            result = client.post(f'{base}/storage/v1/object/{bucket}/{name}', content=data,
                                 headers={**headers, 'Content-Type': 'image/jpeg', 'x-upsert': 'false'})
            result.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(503, 'Photo storage is unavailable. Please retry.') from exc
    return f'{base}/storage/v1/object/public/{bucket}/{name}'


def delete_photo(url):
    name = url.rsplit('/', 1)[-1]
    if not re.fullmatch(r'[0-9a-f]{32}\.jpg', name):
        return
    # Retain cleanup support for existing local photos after switching storage.
    if url == '/api/media/' + name:
        (Path(settings().upload_dir) / name).unlink(missing_ok=True)
        return
    if settings().media_backend != 'supabase':
        return
    base, bucket, headers = cloud_settings()
    if url != f'{base}/storage/v1/object/public/{bucket}/{name}':
        return
    try:
        with httpx.Client(timeout=15) as client:
            result = client.delete(f'{base}/storage/v1/object/{bucket}/{name}', headers=headers)
            if result.status_code != 404:
                result.raise_for_status()
    except httpx.HTTPError:
        logger.warning('Photo cleanup failed for object %s; review changes are saved.', name)
