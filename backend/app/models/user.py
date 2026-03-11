"""
用户数据模型
"""

from datetime import datetime
from typing import Optional
from sqlmodel import SQLModel, Field, Relationship
from sqlalchemy import Column, String, Boolean, DateTime, Index
from backend.app.core.utils import get_china_time

class UserBase(SQLModel):
    """用户基础模型"""

    phone: str = Field(
        sa_column=Column(String(11), unique=True, index=True),
        description="手机号",
        min_length=11,
        max_length=11
    )
    nickname: Optional[str] = Field(
        default=None,
        sa_column=Column(String(50)),
        description="用户昵称",
        max_length=50
    )
    avatar_url: Optional[str] = Field(
        default=None,
        sa_column=Column(String(500)),
        description="头像URL",
        max_length=500
    )
    is_active: bool = Field(
        default=True,
        description="是否激活"
    )
    is_superuser: bool = Field(
        default=False,
        description="是否超级用户"
    )

class User(UserBase, table=True):
    """用户表模型"""

    __tablename__ = "users"

    id: Optional[int] = Field(default=None, primary_key=True, description="用户ID")
    password_hash: str = Field(
        sa_column=Column(String(255), nullable=False),
        description="密码哈希"
    )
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

    # 关联关系
    materials: list["Material"] = Relationship(back_populates="user")
    categories: list["Category"] = Relationship(back_populates="user")

    # 索引
    __table_args__ = (
        Index('idx_user_phone_active', 'phone', 'is_active'),
        Index('idx_user_created_at', 'created_at'),
    )

    def __repr__(self) -> str:
        return f"<User(id={self.id}, phone={self.phone}, nickname={self.nickname})>"