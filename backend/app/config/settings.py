"""
应用配置设置
"""

import os
from typing import List, Optional
from pydantic_settings import BaseSettings

# nohup env PYTHONPATH="$(pwd)/backend/app:$(pwd)" uvicorn main:app --host 127.0.0.1 --port 8000 --log-level info > ai-backend.log 2>&1 &
# nohup env PYTHONPATH="$(pwd)/backend/app:$(pwd)" celery -A backend.app.core.celery_app:celery_app worker  --concurrency=3 -l info > ai-celery.log 2>&1 &

class Settings(BaseSettings):
    """应用配置类"""
    # 应用基础配置
    APP_NAME: str = "AI Content Platform"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-secret-change-in-production")
    ENVIRONMENT: str = "development"

    # 数据库配置 - 从环境变量读取
    DATABASE_URL: str = os.getenv("DATABASE_URL", "mysql+pymysql://user:password@localhost:3306/dbname?charset=utf8mb4")

    # Redis配置 #TODO 上线切换
    # REDIS_URL: str = "redis://:MyAI@Platform2025#Strong!@localhost:6379/0"

    # REDIS_URL: str = "redis://:MyAI%40Platform2025%23Strong%21@127.0.0.1:6379/0"
    # REDIS_URL: str = "redis://localhost:6379/0"

    AD_MATERIAL_URL_DEV: str = "http://localhost:8101/expose/bidding/api/open/ad_material_note/save" #api_data上传广告素材接口测试环境
    AD_MATERIAL_URL_PROD: str = "http://jgapi.37wxwl.com/expose/bidding/api/open/ad_material_note/save" #api_data上传广告素材接口线上环境

    # JWT配置
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "your-jwt-secret-key-change-in-production")
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440 * 7  # 24小时

    # OSS配置 - 从环境变量读取
    OSS_ACCESS_KEY_ID: str = os.getenv("OSS_ACCESS_KEY_ID", "your-oss-access-key-id")
    OSS_ACCESS_KEY_SECRET: str = os.getenv("OSS_ACCESS_KEY_SECRET", "your-oss-access-key-secret")
    OSS_ENDPOINT: str = os.getenv("OSS_ENDPOINT", "http://oss-cn-shenzhen.aliyuncs.com")
    OSS_BUCKET_NAME: str = os.getenv("OSS_BUCKET_NAME", "your-bucket-name")
    OSS_BASE_URL: str = os.getenv("OSS_BASE_URL", "https://your-bucket-name.oss-cn-shenzhen.aliyuncs.com")

    # OSS目录配置
    OSS_MATERIALS_DIR: str = "materials/"
    OSS_THUMBNAILS_DIR: str = "thumbnails/"
    OSS_AVATARS_DIR: str = "avatars/"
    OSS_VIDEOS_DIR: str = "videos/"  # 视频文件在 OSS 的目录前缀

    # 文件上传配置
    MAX_FILE_SIZE: int = 40 * 1024 * 1024  # 20MB
    ALLOWED_IMAGE_TYPES: List[str] = ["image/jpeg", "image/png", "image/gif", "image/webp"]
    MAX_VIDEO_SIZE: int = 500 * 1024 * 1024  # 单个视频最大大小（500MB）
    # 允许上传的视频 MIME 类型（前端/浏览器一般会带这个值）
    ALLOWED_VIDEO_TYPES: List[str] = [
        "video/mp4",
        "video/quicktime",
        "video/webm",
        "video/x-matroska",
        "video/avi",
    ]
    MAX_VIDEO_UPLOAD_CONCURRENCY: int = 3  # 单次批量上传接口内部并发上限

    # CORS配置
    ALLOWED_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
        "http://192.168.10.101:*"
    ]

    # 分页配置
    DEFAULT_PAGE_SIZE: int = 20
    MAX_PAGE_SIZE: int = 100

    # 大模型API密钥 - 从环境变量读取
    TAVILY_KEY: str = os.getenv("TAVILY_KEY", "")
    DEEPSEEK_API_KEY: str = os.getenv("DEEPSEEK_API_KEY", "")
    BAI_LIAN_API_KEY: str = os.getenv("BAI_LIAN_API_KEY", "")  # 氧气科技 百炼
    HUO_SHAN_FANG_ZHOU_API_KEY: str = os.getenv("HUO_SHAN_FANG_ZHOU_API_KEY", "")  # 火山方舟 37
    BO_CHA_WEB_SEARCH_KEY: str = os.getenv("BO_CHA_WEB_SEARCH_KEY", "")
    KIMI_API_KEY: str = os.getenv("KIMI_API_KEY", "")  # KIMI zzb
    ZHIPU_API_KEY: str = os.getenv("ZHIPU_API_KEY", "")  # 智谱 zzb
    TENCENT_API_KEY: str = os.getenv("TENCENT_API_KEY", "")  # 氧气科技 腾讯混元

    class Config:
        env_file = ".env"
        case_sensitive = True

# 创建配置实例
settings = Settings()

# 日志配置
LOGGING_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "default": {
            "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        },
    },
    "handlers": {
        "default": {
            "formatter": "default",
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
        },
    },
    "root": {
        "level": "INFO",
        "handlers": ["default"],
    },
}
