from typing import Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Body, status
from sqlmodel import Session, select, func, desc
from backend.app.config.database import get_db
from backend.app.core.auth import get_current_active_user
from backend.app.models.user import User
from backend.app.models.note_publish_record import NotePublishRecord
from backend.app.models.note_fission_info import NoteFissionInfo

router = APIRouter()

@router.post("/create", summary="创建发布记录")
async def create_publish_record(
    fission_id: int = Body(..., embed=True),
    advertiser_id: Optional[str] = Body(None, embed=True),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    创建一条发布记录（仅保存，不上传）
    """
    # 检查是否存在
    record = db.query(NotePublishRecord).filter(NotePublishRecord.fission_id == fission_id).first()
    if record:
        return {"id": record.id, "status": "existed"}
    
    # 创建新记录
    new_record = NotePublishRecord(
        user_id=current_user.id,
        fission_id=fission_id,
        advertiser_id=advertiser_id
    )
    db.add(new_record)
    db.commit()
    db.refresh(new_record)
    return {"id": new_record.id, "status": "created"}


@router.get("/list", summary="获取发布记录列表")
async def list_publish_records(
    page: int = 1,
    size: int = 20,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    获取当前用户的发布记录列表
    """
    # 联表查询，获取裂变笔记的标题、图片、正文、关键词等信息
    query = (
        select(
            NotePublishRecord, 
            NoteFissionInfo.title, 
            NoteFissionInfo.images_json,
            NoteFissionInfo.content
        )
        .join(NoteFissionInfo, NotePublishRecord.fission_id == NoteFissionInfo.id)
        .where(NotePublishRecord.user_id == current_user.id)
    )
    
    # 计算总数
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    
    # 分页查询
    results = db.execute(
        query.order_by(desc(NotePublishRecord.created_at))
        .offset((page - 1) * size)
        .limit(size)
    ).all()
    
    items = []
    for record, title, images_json, content in results:
        items.append({
            "id": record.id,
            "fission_id": record.fission_id,
            "temporary_id": record.temporary_id,
            "publish_note_id": record.publish_note_id,
            "advertiser_id": record.advertiser_id,
            "status": record.status,
            "created_at": record.created_at,
            "title": title,
            "images": images_json,
            "content": content
        })
    
    return {
        "total": total,
        "items": items,
        "page": page,
        "size": size
    }


@router.put("/update", summary="更新发布记录")
async def update_publish_record(
    fission_id: int = Body(..., embed=True),
    temporary_id: Optional[str] = Body(None, embed=True),
    advertiser_id: Optional[str] = Body(None, embed=True),
    publish_note_id: Optional[str] = Body(None, embed=True),
    status_val: Optional[int] = Body(None, alias="status", embed=True),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    更新发布记录（用于回填 temporary_id 等信息）
    """
    record = db.query(NotePublishRecord).filter(
        NotePublishRecord.fission_id == fission_id,
        NotePublishRecord.user_id == current_user.id
    ).first()
    
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在")
        
    if temporary_id is not None:
        record.temporary_id = temporary_id
    if advertiser_id is not None:
        record.advertiser_id = advertiser_id
    if publish_note_id is not None:
        record.publish_note_id = publish_note_id
    if status_val is not None:
        record.status = status_val
        
    db.add(record)
    db.commit()
    db.refresh(record)
    
    return {"id": record.id, "status": "updated"}
