"""
图片上传相关接口
"""
import os
import asyncio
from typing import Any, List, Optional, Dict

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File

from backend.app.config.settings import settings
from backend.app.core.auth import get_current_active_user
from backend.app.core.oss_client import oss_client
from backend.app.models.user import User

router = APIRouter()


def _to_public_url(path: Optional[str]) -> Optional[str]:
    """返回前端可直接访问的 OSS URL"""
    if not path:
        return None
    if path.startswith(settings.OSS_BASE_URL):
        return path
    return oss_client.get_file_url(path)


def _get_file_size(file: UploadFile) -> int:
    try:
        file.file.seek(0, os.SEEK_END)
        size = file.file.tell()
        file.file.seek(0)
        return int(size)
    except Exception:
        return 0


def _is_allowed_image(file: UploadFile) -> bool:
    ct = (file.content_type or "").lower()
    if ct in [t.lower() for t in settings.ALLOWED_IMAGE_TYPES]:
        return True
    ext = os.path.splitext(file.filename or "")[1].lower()
    return ext in {".jpg", ".jpeg", ".png", ".gif", ".webp"}


async def _upload_one_image(file: UploadFile) -> Dict[str, Any]:
    size = _get_file_size(file)
    if size and size > settings.MAX_FILE_SIZE:
        return {
            "filename": file.filename,
            "success": False,
            "error": f"文件大小超过限制 ({settings.MAX_FILE_SIZE / 1024 / 1024:.1f}MB)",
        }
    if not _is_allowed_image(file):
        return {
            "filename": file.filename,
            "success": False,
            "error": f"不支持的图片类型，仅支持: {', '.join(settings.ALLOWED_IMAGE_TYPES)}",
        }

    file_path = oss_client.generate_unique_filename(
        file.filename or "image.jpg",
        settings.OSS_MATERIALS_DIR,
    )
    ok = await asyncio.to_thread(
        oss_client.upload_fileobj,
        file.file,
        file_path,
        file.content_type,
    )
    if not ok:
        return {
            "filename": file.filename,
            "success": False,
            "error": "上传到OSS失败",
        }

    return {
        "filename": file.filename,
        "success": True,
        "oss_path": file_path,
        "url": _to_public_url(file_path),
        "size": size,
        "content_type": file.content_type,
    }


@router.post("/upload", summary="上传单个图片")
async def upload_image(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_active_user),
) -> Any:
    if not file:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请提供图片文件")

    result = await _upload_one_image(file)
    if not result.get("success"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.get("error") or "上传失败",
        )
    result["user_id"] = current_user.id
    return result


@router.post("/upload/batch", summary="批量上传图片")
async def upload_images_batch(
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_current_active_user),
) -> Any:
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请提供图片文件列表")

    sem = asyncio.Semaphore(settings.MAX_VIDEO_UPLOAD_CONCURRENCY)

    async def _process(f: UploadFile) -> Dict[str, Any]:
        async with sem:
            return await _upload_one_image(f)

    tasks = [asyncio.create_task(_process(f)) for f in files]
    results = await asyncio.gather(*tasks)

    return {
        "user_id": current_user.id,
        "items": results,
        "total": len(results),
        "success_count": sum(1 for r in results if r.get("success")),
        "failed_count": sum(1 for r in results if not r.get("success")),
    }
