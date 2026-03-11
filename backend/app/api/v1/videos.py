"""
视频上传相关接口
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
    # 与项目其它上传接口保持一致：返回前端可直接访问的 OSS URL
    if not path:
        return None
    if path.startswith(settings.OSS_BASE_URL):
        return path
    return oss_client.get_file_url(path)


def _get_file_size(file: UploadFile) -> int:
    try:
        # UploadFile.file 是临时文件对象，可通过 seek/tell 读取实际大小
        file.file.seek(0, os.SEEK_END)
        size = file.file.tell()
        file.file.seek(0)
        return int(size)
    except Exception:
        return 0


def _is_allowed_video(file: UploadFile) -> bool:
    # 优先用 MIME 类型判断（浏览器提供），扩展名仅作兜底
    ct = (file.content_type or "").lower()
    if ct in [t.lower() for t in settings.ALLOWED_VIDEO_TYPES]:
        return True
    ext = os.path.splitext(file.filename or "")[1].lower()
    return ext in {".mp4", ".mov", ".webm", ".mkv", ".avi"}


async def _upload_one_video(file: UploadFile) -> Dict[str, Any]:
    # 1) 校验大小/类型；失败时返回原因，方便批量接口汇总
    size = _get_file_size(file)
    if size and size > settings.MAX_VIDEO_SIZE:
        return {
            "filename": file.filename,
            "success": False,
            "error": f"文件大小超过限制 ({settings.MAX_VIDEO_SIZE / 1024 / 1024:.1f}MB)",
        }
    if not _is_allowed_video(file):
        return {
            "filename": file.filename,
            "success": False,
            "error": f"不支持的视频类型，仅支持: {', '.join(settings.ALLOWED_VIDEO_TYPES)}",
        }

    # 2) 生成 OSS 唯一文件名，避免用户同名文件覆盖
    file_path = oss_client.generate_unique_filename(
        file.filename or "video.mp4",
        settings.OSS_VIDEOS_DIR,
    )
    # 3) oss2 SDK 是同步阻塞调用，用 to_thread 放到线程池里避免卡住事件循环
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

    # 4) 成功时返回可访问 URL + OSS 相对路径（便于后续入库/删除）
    return {
        "filename": file.filename,
        "success": True,
        "oss_path": file_path,
        "url": _to_public_url(file_path),
        "size": size,
        "content_type": file.content_type,
    }


@router.post("/upload", summary="上传单个视频")
async def upload_video(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_active_user),
) -> Any:
    if not file:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请提供视频文件")

    result = await _upload_one_video(file)
    if not result.get("success"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.get("error") or "上传失败",
        )
    # 保留 user_id 供前端关联
    result["user_id"] = current_user.id
    return result


@router.post("/upload/batch", summary="批量上传视频")
async def upload_videos_batch(
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_current_active_user),
) -> Any:
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请提供视频文件列表")

    # 只限制这一次批量请求内部的并发数，避免单个请求占满带宽/线程池
    sem = asyncio.Semaphore(settings.MAX_VIDEO_UPLOAD_CONCURRENCY)

    async def _process(f: UploadFile) -> Dict[str, Any]:
        async with sem:
            return await _upload_one_video(f)

    # 并发执行上传，单个文件失败不影响其他文件
    tasks = [asyncio.create_task(_process(f)) for f in files]
    results = await asyncio.gather(*tasks)

    # 返回每个文件的结果明细 + 汇总计数
    return {
        "user_id": current_user.id,
        "items": results,
        "total": len(results),
        "success_count": sum(1 for r in results if r.get("success")),
        "failed_count": sum(1 for r in results if not r.get("success")),
    }
