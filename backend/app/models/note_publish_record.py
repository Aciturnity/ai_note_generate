from datetime import datetime
from typing import Optional

from sqlmodel import SQLModel, Field
from sqlalchemy import Column, String, Integer, DateTime

from backend.app.core.utils import get_china_time

class NotePublishRecord(SQLModel, table=True):
    __tablename__ = "note_publish_record"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(sa_column=Column(Integer, nullable=False, comment='用户ID'))
    fission_id: int = Field(sa_column=Column(Integer, nullable=False, comment='关联裂变笔记ID'))
    temporary_id: Optional[str] = Field(default=None, sa_column=Column(String(255), nullable=True, comment='上传素材返回的临时ID'))
    publish_note_id: Optional[str] = Field(default=None, sa_column=Column(String(255), nullable=True, comment='正式发布的笔记ID'))
    advertiser_id: Optional[str] = Field(default=None, sa_column=Column(String(255), nullable=True, comment='广告主ID'))
    status: Optional[int] = Field(default=0, sa_column=Column(Integer, comment='状态 0-默认'))
    
    created_at: datetime = Field(
        default_factory=get_china_time,
        sa_column=Column(DateTime(timezone=True), nullable=False),
        description="创建时间"
    )
    updated_at: datetime = Field(
        default_factory=get_china_time,
        sa_column=Column(DateTime(timezone=True), nullable=False),
        description="更新时间"
    )
