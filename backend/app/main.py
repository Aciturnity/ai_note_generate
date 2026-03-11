"""
FastAPI应用入口
"""
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import uvicorn
import time
import logging

from sqlmodel import SQLModel
from dotenv import load_dotenv
from backend.app.config.settings import settings
from backend.app.config.database import engine
from backend.app.api.v1 import auth, users, materials, categories, fission, generate, tasks, publish_note, videos, images

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

load_dotenv()
@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时执行
    logger.info("AI Content Platform Backend starting up...")
    create_tables()
    logger.info("Database tables created successfully")

    yield  # 应用运行期间

    # 关闭时执行
    logger.info("AI Content Platform Backend shutting down...")

# 创建数据库表
def create_tables():
    """创建数据库表"""
    # SQLModel.metadata.create_all(engine)
    SQLModel.metadata.create_all(engine)

# 创建FastAPI应用实例
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI内容生成平台API",
    docs_url="/docs",  # 强制启用文档
    redoc_url="/redoc",  # 强制启用文档
    lifespan=lifespan  # 使用lifespan替代on_event
)

# CORS中间件配置
app.add_middleware(
    CORSMiddleware,
    # allow_origins=settings.ALLOWED_ORIGINS,
    # allow_origins=["https://yourdomain.com", "https://www.yourdomain.com"],
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 请求处理时间中间件
@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    response.headers["X-Process-Time"] = str(process_time)
    return response

# 全局异常处理
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Global exception: {exc}", exc_info=True)

    error_msg = f"程序发生异常:\n{traceback.format_exc()}"
    logger.error(f"处理失败: {error_msg}")

    return JSONResponse(
        status_code=500,
        content={"code": 500, "message": "服务器内部错误", "detail": f"{exc}: {error_msg}"}
    )

# 注册路由
app.include_router(auth.router, prefix="/api/v1/auth", tags=["认证"])
app.include_router(users.router, prefix="/api/v1/users", tags=["用户"])
app.include_router(materials.router, prefix="/api/v1/materials", tags=["素材"])
app.include_router(categories.router, prefix="/api/v1/categories", tags=["分类"])
app.include_router(fission.router, prefix="/api/v1/fission", tags=["裂变"])
app.include_router(generate.router, prefix="/api/v1/generate", tags=["智能生成"])
app.include_router(tasks.router, prefix="/api/v1/tasks", tags=["任务"])
app.include_router(videos.router, prefix="/api/v1/videos", tags=["视频"])
app.include_router(images.router, prefix="/api/v1/images", tags=["图片"])
app.include_router(publish_note.router, prefix="/api/v1/publish-note", tags=["发布管理"])


# 根路径
@app.get("/")
async def root():
    """根路径健康检查"""
    return {
        "code": 200,
        "message": "AI内容生成平台API服务运行正常",
        "version": settings.APP_VERSION,
        "timestamp": int(time.time())
    }

# 应用启动事件

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level="info"
    )
