import time
import logging
import traceback
import re
from typing import Any, List, Optional, Tuple, Union
from fastapi import APIRouter, Depends, HTTPException, status, Query, Body, UploadFile, File, Form
from sqlalchemy.orm import Session
from sqlalchemy import and_
import math
import asyncio
import urllib.request
import urllib.parse
import os
import json
import oss2
import httpx
import io
import base64
import uuid
from PIL import Image, ImageOps
from backend.app.core.utils import get_china_time

from backend.app.config.database import get_db
from backend.app.config.settings import settings
from backend.app.core.auth import get_current_active_user
from backend.app.core.oss_client import oss_client
from backend.app.models.user import User
from backend.app.models.note_fission_info import NoteFissionInfo
from backend.app.models.note_publish_record import NotePublishRecord
from datetime import datetime, timedelta, timezone
from jose import jwt, JWTError
from backend.app.schemas.fission import (
    NoteOriginalInfoCreate,
    NoteOriginalInfoUpdate,
    NoteOriginalInfoItem,
    NoteOriginalInfoList,
    FissionUploadBatchRequest,
    FissionUploadResult,
    FissionUploadResponse,
    NoteGenerateItem,
    NoteGenerateList,
    NoteSummaryItem,
    NoteSummaryList,
    NoteOriginalUrlItem,
    NoteOriginalUrlList,
    NoteCollectPayload,
    UpdateNoteStatusPayload,
    GenerateUploadUrlsPayload,
    CreateVideoFissionNotePayload,
    VideoPublishPayload,
    FissionNoteItem,
    FissionNoteList,
    FissionNotePage,
    ReviewCreate,
    ReviewSubmit,
)
from backend.app.api.deps import get_pagination_params
from backend.app.services.fission_service import (
    create_note_original_info as svc_create_note,
    list_note_original_infos as svc_list_notes,
    get_note_original_info_by_id as svc_get_note,
    update_note_original_info_fields as svc_update_note,
    delete_note_original_info as svc_delete_note,
    batch_delete_note_original_infos as svc_batch_delete_notes,
    create_note_original_infos_batch as svc_create_notes_batch,
    find_original_by_note_and_xhs_url as svc_find_original,
    create_note_generate_infos_batch as svc_create_generate_batch,
    list_note_generate_by_original as svc_list_generate_by_original,
    list_note_generate_by_original_url as svc_list_generate_by_original_url,
    list_notes_summary as svc_list_notes_summary, upsert_note_collect_info,
    list_original_urls_with_counts as svc_list_original_urls_with_counts,
    update_note_status as svc_update_note_status,
    delete_note_generate_info as svc_delete_generate,
    list_video_fission_notes as svc_list_video_fission_notes,
)

router = APIRouter()


def _to_public_url(path: Optional[str]) -> Optional[str]:
    if not path:
        return None
    if path.startswith(settings.OSS_BASE_URL):
        return path
    return oss_client.get_file_url(path)


def _is_http_url(s: Optional[str]) -> bool:
    if not s:
        return False
    return s.startswith('http://') or s.startswith('https://')

def _normalize_url(u: Optional[str]) -> str:
    s = (u or "").strip()
    return re.sub(r"^[\s`\"']+|[\s`\"']+$", "", s)


def _to_url_list(raw: Optional[List[str]], limit: int = 3) -> List[str]:
    """仅接受字符串列表，去空、去重并截断数量。"""
    if not raw:
        return []

    urls: List[str] = []
    for item in raw:
        if not isinstance(item, str):
            continue
        u = _normalize_url(item)
        if not _is_http_url(u):
            continue
        if u in urls:
            continue
        urls.append(u)
        if len(urls) >= limit:
            break
    return urls


def _parse_image_list(images_json: Optional[str]) -> List[str]:
    """
    尝试从JSON字符串解析出图片/视频URL列表，失败时返回空列表。
    """
    try:
        data = json.loads(images_json or "[]")
        if isinstance(data, list):
            return data
    except Exception:
        pass
    return []


def _extract_cover_and_video(note: NoteFissionInfo) -> Tuple[Optional[str], List[str]]:
    """
    提取封面和视频：
    - 封面：cover_image 字段（纯字符串）
    - 视频：images_json 里只取第一项（约定仅存一个视频 URL）
    """
    cover = note.cover_image
    video_urls: List[str] = []
    try:
        parsed = json.loads(note.images_json or "[]")
        if isinstance(parsed, list) and parsed:
            first = parsed[0]
            if isinstance(first, str) and _is_http_url(first):
                video_urls.append(first)
    except Exception:
        pass

    return cover, video_urls


def _get_media_size(url: Optional[str]) -> Tuple[int, int]:
    """
    仅用于视频：调用 OSS video/info 获取宽高，失败返回 (0,0)。
    使用官方推荐的 get_object(process="video/info")，需已开通并绑定 IMM。
    """
    if not url or not _is_http_url(url):
        return 0, 0
    try:
        parsed = urllib.parse.urlparse(url)
        object_key = parsed.path.lstrip("/")

        # 从 endpoint 解析 region，形如 oss-cn-shenzhen.aliyuncs.com -> cn-shenzhen
        endpoint_host = settings.OSS_ENDPOINT.split("//")[-1]
        region = endpoint_host.split(".")[0].replace("oss-", "")

        # 使用 V4 Auth，调用 video/info
        auth = oss2.AuthV4(settings.OSS_ACCESS_KEY_ID, settings.OSS_ACCESS_KEY_SECRET)
        bucket = oss2.Bucket(auth, settings.OSS_ENDPOINT, settings.OSS_BUCKET_NAME, region=region)
        result = bucket.get_object(object_key, process="video/info")
        info = json.loads(result.read().decode("utf-8"))

        vw = int(str(info.get("VideoWidth", 0) or 0))
        vh = int(str(info.get("VideoHeight", 0) or 0))
        if vw and vh:
            return vw, vh

        streams = info.get("VideoStreams") or info.get("streams") or info.get("Streams") or []
        if streams:
            w = int(str((streams[0] or {}).get("Width", 0) or 0))
            h = int(str((streams[0] or {}).get("Height", 0) or 0))
            return w, h
        return 0, 0
    except Exception:
        return 0, 0



@router.get("/", response_model=NoteOriginalInfoList, summary="获取笔记原素材列表")
async def list_note_original_infos(
    search: Optional[str] = Query(None),
    pagination = Depends(get_pagination_params),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    items, total = svc_list_notes(
        db,
        user_id=current_user.id,
        page=pagination.page,
        size=pagination.size,
        search=search,
    )
    pages = math.ceil(total / pagination.size) if pagination.size > 0 else 0
    return NoteOriginalInfoList(
        items=[NoteOriginalInfoItem.model_validate(i) for i in items],
        total=total,
        page=pagination.page,
        size=pagination.size,
        pages=pages,
    )


@router.get("/original/item/{record_id}", response_model=NoteOriginalInfoItem, summary="获取笔记原素材详情")
async def get_note_original_info(
    record_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    record = svc_get_note(db, user_id=current_user.id, record_id=record_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="记录不存在")
    return NoteOriginalInfoItem.model_validate(record)


@router.post("/", response_model=NoteOriginalInfoItem, summary="创建笔记原素材记录")
async def create_note_original_info(
    payload: NoteOriginalInfoCreate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    record = svc_create_note(
        db,
        user_id=current_user.id,
        note_id=payload.note_id,
        xhs_url_img=payload.note_original_material_xhs_url_img,
        oss_url_img=payload.note_original_material_37oss_url_img,
    )
    return NoteOriginalInfoItem.model_validate(record)


@router.put("/{record_id}", response_model=NoteOriginalInfoItem, summary="更新笔记原素材记录")
async def update_note_original_info(
    record_id: int,
    payload: NoteOriginalInfoUpdate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    record = svc_update_note(
        db,
        user_id=current_user.id,
        record_id=record_id,
        update_data=payload.model_dump(exclude_unset=True),
    )
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="记录不存在")
    return NoteOriginalInfoItem.model_validate(record)


@router.delete("/{record_id}", summary="删除笔记原素材记录")
async def delete_note_original_info(
    record_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    deleted = svc_delete_note(db, user_id=current_user.id, record_id=record_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="记录不存在")
    return {"code": 200, "message": "删除成功"}


@router.delete("/batch", summary="批量删除笔记原素材记录")
async def batch_delete_note_original_infos(
    record_ids: List[int] = Body(...),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    if not record_ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请提供要删除的记录ID列表")
    deleted_count = svc_batch_delete_notes(db, user_id=current_user.id, record_ids=record_ids)
    if deleted_count == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到要删除的记录")
    return {"code": 200, "message": f"成功删除{deleted_count}条记录"}


@router.post("/notes/video", summary="保存视频笔记素材")
async def save_or_update_video_fission_note(
    payload: CreateVideoFissionNotePayload,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> Any:
    cover_urls = _to_url_list(payload.video_covers, limit=3)
    video_urls = _to_url_list(payload.video_files, limit=3)
    if not video_urls or not cover_urls:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="图片参数为空")

    # 编辑或新增
    record: Optional[NoteFissionInfo]
    if payload.id:
        record = (
            db.query(NoteFissionInfo)
            .filter(and_(NoteFissionInfo.id == payload.id, NoteFissionInfo.user_id == current_user.id))
            .first()
        )
        if not record:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="记录不存在或无权编辑")
        if record.upload_type != 2:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="该记录不是视频类型")
        record.title = payload.title
        record.content = payload.content
        record.images_json = json.dumps(video_urls)
        record.cover_image = cover_urls[0] if cover_urls else None
        record.updated_at = get_china_time()
        db.add(record)
    else:
        record = NoteFissionInfo(
            user_id=current_user.id,
            source_note_id=uuid.uuid4().hex[:24], # 必填, 先用随机值占位
            title=payload.title,
            content=payload.content,
            images_json=json.dumps(video_urls),
            cover_image=cover_urls[0] if cover_urls else None,
            upload_type=2, # 1图文 2视频
            status=0,      # 0草稿/待发布 1已发布
        )
        db.add(record)
    db.commit()
    db.refresh(record)

    return {"code": 200, "message": "ok", "id": record.id}


@router.post("/ad-material-note/video/publish", summary="发布单条视频笔记")
async def publish_video_note(
    payload: VideoPublishPayload,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> Any:
    # 校验笔记归属与类型，必须是当前用户的视频笔记
    note = (
        db.query(NoteFissionInfo)
        .filter(NoteFissionInfo.user_id == current_user.id)
        .filter(NoteFissionInfo.id == payload.fission_id)
        .first()
    )
    if not note:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="笔记不存在或不属于当前用户")
    if note.upload_type != 2:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="该笔记不是视频类型")

    # 取封面和视频 URL
    cover_url, video_urls = _extract_cover_and_video(note)
    video_url = video_urls[0] if video_urls else None
    if not video_url:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="没有视频URL")

    # 获取视频\封面的宽高
    video_w, video_h = _get_media_size(video_url)
    img_info = await get_oss_image_info(cover_url)
    cover_w = int(img_info.get("width") or 0)
    cover_h = int(img_info.get("height") or 0)

    # 构建发布请求体
    request_body = {
        "type": 2,  # 2表示视频类型
        "advertiserId": payload.advertiser_id,
        "userType": 1,
        "video": {"url": video_url, "width": video_w, "height": video_h},
        "coverImage": {"url": cover_url or video_url, "width": cover_w, "height": cover_h},
        "content": {"title": note.title or "", "desc": note.content or ""},
    }
    if payload.tag_list:
        request_body["tagList"] = payload.tag_list

    # 控制请求频率，避免超过API限制
    global _last_ad_material_request_time
    async with _ad_material_lock:
        now = time.time()
        elapsed = now - _last_ad_material_request_time
        if elapsed < 1.1:  # 确保请求间隔至少1.1秒
            await asyncio.sleep(1.1 - elapsed)
        _last_ad_material_request_time = time.time()

    # 发送发布请求到广告平台
    timeout = httpx.Timeout(20.0, connect=5.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(
            settings.AD_MATERIAL_URL_PROD,
            json=request_body,
            headers={
                "Content-Type": "application/json",
                "exposeBiddingVersion": "v1",
                "User-Agent": "Mozilla/5.0",
            },
        )
        data = resp.json()

    # 解析响应，获取临时ID
    temp_id = None
    if isinstance(data, dict):
        temp_info = (data.get("data") or {}).get("temporaryInfo")
        if isinstance(temp_info, dict):
            temp_id = temp_info.get("temporaryId")
    # 素材状态设为1：已发布
    if ok := bool(isinstance(data, dict) and data.get("success") and temp_id):
        note.status = 1
        note.updated_at = get_china_time()
        db.add(note)
    status_val = 1 if ok else 2  # 1表示成功，2表示失败

    # 更新或创建发布记录
    rec = (
        db.query(NotePublishRecord)
        .filter(NotePublishRecord.fission_id == payload.fission_id, NotePublishRecord.user_id == current_user.id)
        .first()
    )
    if not rec:
        rec = NotePublishRecord(user_id=current_user.id, fission_id=payload.fission_id)
        db.add(rec)
    rec.temporary_id = temp_id or rec.temporary_id
    rec.advertiser_id = payload.advertiser_id
    rec.status = status_val
    rec.updated_at = get_china_time()
    db.commit()

    return {
        "success": ok,
        "temporary_id": temp_id,
        "message": data.get("msg") if isinstance(data, dict) else "",
    }


async def _download_xhs_image(url: str) -> Tuple[bytes, str]:
    def _sync_download(u: str) -> Tuple[bytes, str]:
        req = urllib.request.Request(
            u,
            headers={
                "User-Agent": "Mozilla/5.0",
                "Referer": "https://www.xiaohongshu.com",
            },
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = resp.read()
            ct = resp.headers.get("Content-Type", "application/octet-stream")
            return data, ct
    return await asyncio.to_thread(_sync_download, url)


async def _download_image(url: str, attempts: int = 5, backoff: float = 0.5) -> Tuple[bytes, str]:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
        "Accept": "image/webp,image/*,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Connection": "keep-alive",
    }
    if "byteimg.com" in url or "doubao.com" in url:
        headers["Referer"] = "https://www.doubao.com/"
    elif "xhscdn.com" in url:
        headers["Referer"] = "https://www.xiaohongshu.com/"

    timeout = httpx.Timeout(30.0, connect=5.0, read=20.0, write=20.0, pool=5.0)
    async with httpx.AsyncClient(timeout=timeout, verify=False, follow_redirects=True) as client:
        last_error: Optional[Exception] = None
        for attempt in range(attempts):
            try:
                print(f"下载尝试 {attempt + 1}/{attempts}: {url}")
                resp = await client.get(url, headers=headers)
                resp.raise_for_status()
                content = resp.content
                if len(content) < 1024:
                    raise ValueError("响应内容过小")
                ct = resp.headers.get("Content-Type", "application/octet-stream")
                print(f"下载成功: {url} ({len(content)} bytes)")
                return content, ct
            except Exception as e:
                last_error = e
                msg = str(e)
                print(f"下载失败 {attempt + 1}/{attempts}: {type(e).__name__}: {msg[:200]} -> {url}")
                if attempt < attempts - 1:
                    wait_time = backoff * (2 ** attempt)
                    print(f"等待 {wait_time:.2f}s 后重试: {url}")
                    await asyncio.sleep(wait_time)
        print(f"最终失败: {url}")
        raise last_error or RuntimeError(f"下载失败: {url}")


def _filename_from_url(url: str) -> str:
    name = os.path.basename(urllib.parse.urlparse(url).path)
    if not name:
        return "image.jpg"
    return name



@router.post("/upload", response_model=FissionUploadResponse, summary="并发上传原素材到OSS并入库")
async def upload_original_materials(
    payload: FissionUploadBatchRequest = Body(...),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    if not payload.image_urls:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请提供图片链接列表")

    async def _process(image_url: str):
        data, ct = await _download_xhs_image(image_url)
        success, file_path, _ = await asyncio.to_thread(
            oss_client.upload_image_bytes_with_thumbnail,
            data,
            ct,
            settings.OSS_MATERIALS_DIR
        )
        if not success:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="上传失败")
        oss_url = _to_public_url(file_path)
        return payload.note_id, image_url, oss_url

    tasks = [asyncio.create_task(_process(u)) for u in payload.image_urls]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    pairs: List[Tuple[str, str]] = []
    for res in results:
        if isinstance(res, Exception):
            continue
        _, xhs_url, oss_url = res
        pairs.append((xhs_url, oss_url))

    records = svc_create_notes_batch(
        db,
        user_id=current_user.id,
        note_id=payload.note_id,
        pairs=pairs,
    )

    output = [
        FissionUploadResult(
            id=r.id,
            note_id=r.note_id or "",
            note_original_material_xhs_url_img=r.note_original_material_xhs_url_img or "",
            note_original_material_37oss_url_img=r.note_original_material_37oss_url_img or "",
            created_at=r.created_at,
        )
        for r in records
    ]
    return FissionUploadResponse(items=output)


@router.get("/original/lookup", summary="根据笔记ID与图片URL查询原素材记录")
async def lookup_original_record(
    note_id: str = Query(...),
    image_url: str = Query(...),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    record = svc_find_original(
        db,
        user_id=current_user.id,
        note_id=note_id,
        xhs_url=image_url,
    )
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="原素材未找到")
    return NoteOriginalInfoItem.model_validate(record)


@router.post("/generate/upload", response_model=NoteGenerateList, summary="批量上传仿图到OSS并入库")
async def upload_generated_images(
    original_url: str = Form(...),
    files: List[UploadFile] = File(...),
    original_id: Optional[int] = Form(None),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请提供要上传的文件")

    async def _process(file: UploadFile):
        data = await file.read()
        success, file_path, _ = await asyncio.to_thread(
            oss_client.upload_image_with_thumbnail,
            data,
            file.filename or "image.jpg",
            settings.OSS_MATERIALS_DIR,
        )
        if not success:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="上传失败")
        oss_url = _to_public_url(file_path)
        return oss_url

    tasks = [asyncio.create_task(_process(f)) for f in files]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    oss_urls: List[str] = []
    for r in results:
        if isinstance(r, Exception):
            continue
        oss_urls.append(r)

    records = svc_create_generate_batch(
        db,
        user_id=current_user.id,
        original_url=original_url,
        oss_urls=oss_urls,
        original_id=original_id,
    )
    items: List[NoteGenerateItem] = []
    for i in records:
        obj = NoteGenerateItem.model_validate(i)
        if obj.note_generate_37oss_img_url:
            obj.note_generate_37oss_img_url = _to_public_url(obj.note_generate_37oss_img_url) or obj.note_generate_37oss_img_url
        items.append(obj)
    return NoteGenerateList(items=items)


@router.delete("/generate/{record_id}", summary="删除仿图记录、生图展示")
async def delete_generated_image(
    record_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    deleted = svc_delete_generate(db, user_id=current_user.id, record_id=record_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="记录不存在")
    return {"code": 200, "message": "删除成功"}


@router.get("/generate/list", response_model=NoteGenerateList, summary="获取原素材对应的仿图列表")
async def list_generated_images(
    original_id: int = Query(...),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    records = svc_list_generate_by_original(
        db,
        user_id=current_user.id,
        original_id=original_id,
    )
    items: List[NoteGenerateItem] = []
    for i in records:
        obj = NoteGenerateItem.model_validate(i)
        if obj.note_generate_37oss_img_url and not _is_http_url(obj.note_generate_37oss_img_url):
            obj.note_generate_37oss_img_url = _to_public_url(obj.note_generate_37oss_img_url) or obj.note_generate_37oss_img_url
        items.append(obj)
    return NoteGenerateList(items=items)


@router.post("/generate/upload-urls", response_model=NoteGenerateList, summary="从URL批量入库仿图并保存提示词")
async def upload_generated_by_urls(
    payload: GenerateUploadUrlsPayload = Body(...),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    if not payload.urls:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请提供图片链接列表")
    try:
        print("upload-urls start", {
            "note_id": payload.note_id,
            "original_url": payload.original_url,
            "count": len(payload.urls),
        })
    except Exception:
        pass

    # 先下载远端图片再上传到本地OSS，避免外链过长写入数据库
    clean_urls = list({_normalize_url(u) for u in payload.urls if _normalize_url(u)})

    sem = asyncio.Semaphore(4)
    async def _process(u: str):
        async with sem:
            data, ct = await _download_image(u)
        success, file_path, _ = await asyncio.to_thread(
            oss_client.upload_image_bytes_with_thumbnail,
            data,
            ct,
            settings.OSS_MATERIALS_DIR
        )
        if not success:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="上传失败")

        oss_url = _to_public_url(file_path)
        return oss_url

    tasks = [asyncio.create_task(_process(u)) for u in clean_urls]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    oss_paths: List[str] = []
    failed: List[str] = []
    for idx, r in enumerate(results):
        if isinstance(r, Exception):
            failed.append(clean_urls[idx])
            try:
                print("下载失败:", clean_urls[idx], str(r))
            except Exception:
                pass
            continue
        oss_paths.append(r)
    try:
        print("upload-urls counts", len(clean_urls), len(oss_paths), len(failed))
        if failed:
            print("上传链接下载失败:", failed)
    except Exception:
        error_msg = f"程序发生异常:\n{traceback.format_exc()}"
        print(f"上传链接下载失败: {traceback.format_exc()}")
        pass

    records = svc_create_generate_batch(
        db,
        user_id=current_user.id,
        original_url=payload.original_url,
        oss_urls=oss_paths,
        original_id=payload.original_id,
        prompt=payload.prompt,
    )
    items: List[NoteGenerateItem] = []
    for i in records:
        obj = NoteGenerateItem.model_validate(i)
        if obj.note_generate_37oss_img_url and not _is_http_url(obj.note_generate_37oss_img_url):
            obj.note_generate_37oss_img_url = _to_public_url(obj.note_generate_37oss_img_url) or obj.note_generate_37oss_img_url
        items.append(obj)
    return NoteGenerateList(items=items)


@router.get("/generate/originals", response_model=NoteOriginalUrlList, summary="根据笔记ID获取原始图片URL与仿图计数")
async def list_original_urls(
    note_id: str = Query(...),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    triples = svc_list_original_urls_with_counts(db, user_id=current_user.id, note_id=note_id)
    items: List[NoteOriginalUrlItem] = [
        NoteOriginalUrlItem(original_id=i, original_url=u, generated_count=c)
        for i, u, c in triples
    ]
    return NoteOriginalUrlList(items=items)


@router.post("/notes/collect", summary="采集笔记元信息并入库")
async def collect_note_meta(
    payload: NoteCollectPayload = Body(...),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    upsert = upsert_note_collect_info(
        db,
        user_id=current_user.id,
        note_id=payload.note_id,
        title=payload.title,
        desc=payload.desc,
        author=payload.author,
        source_url=payload.source_url,
        publish_time=payload.publish_time,
        tags=payload.tags,
        stats=payload.stats,
        cover_image_url=payload.cover_image_url,
        latest_collect_time=payload.latest_collect_time,
        images=payload.images,
    )
    return {"id": upsert.id}


@router.get("/notes", response_model=NoteSummaryList, summary="获取当前用户的笔记概览")
async def list_notes(
    status: Optional[int] = Query(None, description="状态筛选: 0-未处理, 1-已处理"),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    rows = svc_list_notes_summary(db, user_id=current_user.id, status=status)
    items: List[NoteSummaryItem] = []
    for r in rows:
        items.append(
            NoteSummaryItem(
                id=r.get("id"),
                note_id=r.get("note_id"),
                title=r.get("title"),
                desc=r.get("desc"),
                cover_image_url=r.get("cover_image_url"),
                author=r.get("author"),
                images=r.get("images"),
                stats=r.get("stats"),
                source_url=r.get("source_url"),
                publish_time=r.get("publish_time"),
                original_count=r.get("original_count", 0),
                generated_count=r.get("generated_count", 0),
                latest_time=r.get("latest_time"),
                status=r.get("status", 0),
            )
    )
    return NoteSummaryList(items=items)


@router.get("/notes/videos", response_model=FissionNotePage, summary="分页获取视频裂变笔记")
async def list_video_fission_notes(
    pagination = Depends(get_pagination_params),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> Any:
    rows, total = svc_list_video_fission_notes(
        db,
        user_id=current_user.id,
        page=pagination.page,
        size=pagination.size,
    )
    pages = math.ceil(total / pagination.size) if pagination.size > 0 else 0

    items: List[FissionNoteItem] = [
        FissionNoteItem(
            id=r.id,
            title=r.title,
            content=r.content,
            images=_parse_image_list(r.images_json),
            cover_image=_to_public_url(r.cover_image) if r.cover_image else None,
            created_at=r.created_at,
            status=r.status or 0,
            source_note_id=r.source_note_id,
            source_note_title=r.source_note_title,
            task_id=r.task_id,
            approve_status=r.approve_status,
            approve_suggest=r.approve_suggest,
        )
        for r in rows
    ]

    return FissionNotePage(
        items=items,
        total=total,
        page=pagination.page,
        size=pagination.size,
        pages=pages,
    )


ALLOWED_SIZES = [
    (1024, 1024), (1280, 720), (720, 1280),(960, 1280), (1280, 960)
]

def _process_and_encode_image_bytes(image_data: bytes) -> str:
    try:
        img = Image.open(io.BytesIO(image_data))
        img = ImageOps.exif_transpose(img)
        img = img.convert("RGB")
        
        orig_w, orig_h = img.size
        
        best_size = ALLOWED_SIZES[0]
        min_diff = float("inf")
        orig_ratio = orig_w / orig_h

        for w, h in ALLOWED_SIZES:
            target_ratio = w / h
            diff = abs(orig_ratio - target_ratio)
            if diff < min_diff:
                min_diff = diff
                best_size = (w, h)
        
        target_w, target_h = best_size

        if (orig_w, orig_h) != (target_w, target_h):
            scale = max(target_w / orig_w, target_h / orig_h)
            new_w = int(orig_w * scale)
            new_h = int(orig_h * scale)
            
            img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
            
            left = (new_w - target_w) // 2
            top = (new_h - target_h) // 2
            right = left + target_w
            bottom = top + target_h
            
            img = img.crop((left, top, right, bottom))
        
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode('utf-8')

    except Exception as e:
        print(f"❌ 图片处理失败: {e}")
        raise RuntimeError(f"图片处理失败: {e}")


@router.post("/model-call", response_model=NoteGenerateList, summary="模型调用接口")
async def model_call_endpoint(
    image_url: str = Body(..., embed=True),
    prompt: str = Body(..., embed=True),
    original_id: int = Body(..., embed=True),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    # 1. 下载图片
    try:
        image_data, _ = await _download_image(image_url)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"图片下载失败: {e}")

    # 2. 处理图片 (在线程池中运行)
    try:
        b64_img = await asyncio.to_thread(_process_and_encode_image_bytes, image_data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    # 3. 调用模型 API
    api_url = "http://47.112.108.141:9000"
    payload = {
        "prompt": prompt,
        "image_base64": b64_img,
        "num_inference_steps": 8,
        "guidance_scale": 1.5,
        "seed": -1
    }

    # 使用 httpx 进行异步调用
    timeout = httpx.Timeout(60.0, connect=10.0, read=60.0, write=10.0) # 设置较长超时
    async with httpx.AsyncClient(timeout=timeout) as client:
        try:
            resp = await client.post(f"{api_url}/edit", json=payload)
            resp.raise_for_status()
            data = resp.json()
            task_id = data["task_id"]
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"模型服务调用失败: {e}")

        # 4. 轮询状态
        result_url = None
        for _ in range(120): # 最多等待120秒
            await asyncio.sleep(1)
            try:
                status_res = await client.get(f"{api_url}/status/{task_id}")
                status_data = status_res.json()
                status_val = status_data["status"]
                
                if status_val == "completed":
                    result_url = status_data["result"]["image_url"]
                    break
                elif status_val in ["failed", "canceled"]:
                    raise HTTPException(status_code=500, detail=f"模型生成失败: {status_val}")
            except HTTPException:
                raise
            except Exception as e:
                # 忽略临时网络错误
                print(f"轮询状态错误: {e}")
                continue
        
        if not result_url:
            raise HTTPException(status_code=504, detail="模型生成超时")

    # 入库
    records = svc_create_generate_batch(
        db,
        user_id=current_user.id,
        original_url=image_url, 
        oss_urls=[result_url],
        original_id=original_id,
        prompt=prompt,
    )
    
    items = []
    for i in records:
        obj = NoteGenerateItem.model_validate(i)
        if obj.note_generate_37oss_img_url:
            obj.note_generate_37oss_img_url = _to_public_url(obj.note_generate_37oss_img_url) or obj.note_generate_37oss_img_url
        items.append(obj)
        
    return NoteGenerateList(items=items)


@router.get("/notes/by-task/{task_id}", response_model=FissionNoteList, summary="按任务ID查询裂变笔记")
async def list_fission_notes_by_task(
    task_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    rows = (
        db.query(NoteFissionInfo)
        .filter(and_(NoteFissionInfo.user_id == current_user.id, NoteFissionInfo.task_id == task_id))
        .order_by(NoteFissionInfo.id)
        .all()
    )
    items: List[FissionNoteItem] = []
    for r in rows:
        imgs: List[str] = []
        try:
            imgs = json.loads(r.images_json or "[]")
        except Exception:
            imgs = []
        items.append(
            FissionNoteItem(
                id=r.id,
                title=r.title,
                content=r.content,
                images=imgs,
                created_at=r.created_at,
                status=r.status or 0,
                source_note_id=r.source_note_id,
                source_note_title=r.source_note_title,
                task_id=r.task_id,
                approve_status=r.approve_status,
                approve_suggest=r.approve_suggest,
            )
        )
    return FissionNoteList(items=items)


@router.delete("/fission-notes/{fission_id}", summary="删除素材笔记")
async def delete_fission_note(
    fission_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    # 查询记录，确保属于当前用户
    record = (
        db.query(NoteFissionInfo)
        .filter(and_(NoteFissionInfo.id == fission_id, NoteFissionInfo.user_id == current_user.id))
        .first()
    )
    
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="裂变笔记记录不存在或不属于当前用户")
    try:
        # 删除记录
        db.delete(record)
        db.commit()
        return {"code": 200, "message": "删除成功"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"删除失败: {str(e)}")


@router.delete("/fission-notes/batch", summary="批量删除素材笔记")
async def batch_delete_fission_notes(
    fission_id_list: List[int] = Body(...),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    if not fission_id_list:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请提供要删除的记录ID列表")

    try:
        # 查询并删除属于当前用户的记录
        deleted_count = (
            db.query(NoteFissionInfo)
            .filter(and_(NoteFissionInfo.id.in_(fission_id_list), NoteFissionInfo.user_id == current_user.id))
            .delete(synchronize_session=False)
        )
        db.commit()
        if deleted_count == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到要删除的记录")
        return {"code": 200, "message": f"成功删除{deleted_count}条记录"}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"批量删除失败: {str(e)}")


@router.put("/notes/{record_id}/status", summary="更新指定采集记录的状态")
async def update_note_status(
    record_id: int,
    payload: UpdateNoteStatusPayload = Body(...),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    try:
        rec = svc_update_note_status(db, user_id=current_user.id, record_id=record_id, status=payload.status)
        return {"id": rec.id, "status": rec.status}
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/oss-image-info")
async def get_oss_image_info(url: str) -> Any:
    try:
        parsed = urllib.parse.urlparse(url)
        qs = urllib.parse.parse_qs(parsed.query)
        has = any("x-oss-process" in k for k in qs.keys()) and any("image/info" in v for vals in qs.values() for v in vals)
        final = url if has else f"{url}?x-oss-process=image/info"
        req = urllib.request.Request(final, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = resp.read()
            info = json.loads(data.decode("utf-8"))
            w = int(str((info.get("ImageWidth", {}) or {}).get("value", 0) or 0))
            h = int(str((info.get("ImageHeight", {}) or {}).get("value", 0) or 0))
            return {"width": w, "height": h}
    except Exception:
        return {"width": 0, "height": 0}



# 全局变量：用于控制ad-material-note接口的并发频率
_ad_material_lock = asyncio.Lock()
_last_ad_material_request_time = 0.0

# 上传素材
@router.post("/ad-material-note/save")
async def proxy_ad_material_note_save(
    payload: dict = Body(...),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    global _last_ad_material_request_time
    
    try:
        # 移除 fission_id，避免发送给外部接口
        payload.pop("fissionId", None)

        # 1. 限制 QPS = 1
        # 使用锁确保同一时间只有一个请求在检查和更新时间
        async with _ad_material_lock:
            now = time.time()
            elapsed = now - _last_ad_material_request_time
            # 为了保险起见，设置间隔为 1.1 秒
            if elapsed < 1.1:
                wait_time = 1.1 - elapsed
                await asyncio.sleep(wait_time)
            
            # 更新最后请求时间
            _last_ad_material_request_time = time.time()

        timeout = httpx.Timeout(20.0, connect=5.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                settings.AD_MATERIAL_URL_PROD,
                json=payload,
                headers={
                    "Content-Type": "application/json",
                    "exposeBiddingVersion": "v1",
                    "User-Agent": "Mozilla/5.0",
                }
            )
            return response.json()
            
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))


# ----------------------------------------------------------------------------
# 客户审核相关接口
# ----------------------------------------------------------------------------

@router.post("/review/token", summary="创建审核链接Token")
async def create_review_token(
    payload: ReviewCreate,
    current_user: User = Depends(get_current_active_user),
) -> Any:
    # Token valid for 7 days
    expire = datetime.utcnow() + timedelta(days=7)
    to_encode = {"exp": expire, "sub": "review", "nids": payload.note_ids}
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm="HS256")
    return {"token": encoded_jwt}


@router.get("/review/items", response_model=FissionNoteList, summary="获取审核笔记列表")
async def get_review_items(
    token: str = Query(..., description="审核Token"),
    db: Session = Depends(get_db)
) -> Any:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        if payload.get("sub") != "review":
             raise HTTPException(status_code=403, detail="Invalid token type")
        nids = payload.get("nids", [])
    except JWTError:
        raise HTTPException(status_code=403, detail="Invalid or expired token")
    
    if not nids:
        return FissionNoteList(items=[])

    rows = db.query(NoteFissionInfo).filter(NoteFissionInfo.id.in_(nids)).all()
    items: List[FissionNoteItem] = []
    for r in rows:
        imgs: List[str] = []
        try:
            imgs = json.loads(r.images_json or "[]")
        except Exception:
            imgs = []
        items.append(
            FissionNoteItem(
                id=r.id,
                title=r.title,
                content=r.content,
                images=imgs,
                created_at=r.created_at,
                status=r.status or 0,
                source_note_id=r.source_note_id,
                source_note_title=r.source_note_title,
                task_id=r.task_id,
                approve_status=r.approve_status or 0,
                approve_suggest=r.approve_suggest
            )
        )
    return FissionNoteList(items=items)


@router.post("/review/submit", summary="提交审核意见")
async def submit_review(
    token: str = Body(...),
    note_id: int = Body(...),
    approve_status: int = Body(...),
    approve_suggest: Optional[str] = Body(None),
    db: Session = Depends(get_db)
) -> Any:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        if payload.get("sub") != "review":
             raise HTTPException(status_code=403, detail="Invalid token type")
        nids = payload.get("nids", [])
    except JWTError:
        raise HTTPException(status_code=403, detail="Invalid or expired token")

    if note_id not in nids:
        raise HTTPException(status_code=403, detail="Note not in review batch")

    # 使用事务
    try:
        note = db.query(NoteFissionInfo).filter(NoteFissionInfo.id == note_id).with_for_update().first()
        if not note:
            raise HTTPException(status_code=404, detail="Note not found")
        
        note.approve_status = approve_status
        note.approve_suggest = approve_suggest
        db.add(note)
        
        # 审核通过时，创建发布记录
        if approve_status == 1:
            # 检查是否已存在记录，避免重复创建（可选，取决于业务逻辑）
            existing_record = db.query(NotePublishRecord).filter(NotePublishRecord.fission_id == note_id).first()
            if not existing_record:
                publish_record = NotePublishRecord(
                    user_id=note.user_id,
                    fission_id=note_id,
                    # temporary_id 此时为空，等待上传后回填
                    temporary_id=None,
                    status=0  # 初始状态
                )
                db.add(publish_record)
        
        db.commit()
    except Exception as e:
        db.rollback()
        raise e
        
    return {"status": "ok"}
