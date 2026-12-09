"""FastAPI 入口。"""
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import admin, auth, credentials, internal, notify, tasks
from .config import settings
from .database import Base, SessionLocal, engine
from .models import NotifyChannel, User
from .security import hash_password

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("/logs/seatgrab.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("main")


def bootstrap_admin() -> None:
    """首次启动创建管理员账号。"""
    db = SessionLocal()
    try:
        if db.query(User).filter(User.is_admin.is_(True)).first():
            return
        u = User(
            username=settings.admin_username,
            password_hash=hash_password(settings.admin_password),
            is_admin=True,
            email="",
        )
        db.add(u)
        db.flush()
        db.add(NotifyChannel(user_id=u.id, enabled=True, email="", events=[]))
        db.commit()
        logger.warning("已创建管理员账号: %s（请尽快修改默认密码）", settings.admin_username)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    os.makedirs("/data", exist_ok=True)
    os.makedirs("/logs", exist_ok=True)
    Base.metadata.create_all(bind=engine)
    bootstrap_admin()

    from .engine import scheduler
    scheduler.start()
    logger.info("服务启动完成")
    try:
        yield
    finally:
        scheduler.shutdown()
        logger.info("服务已停止")


app = FastAPI(
    title="图书馆抢座助手",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(credentials.router)
app.include_router(tasks.router)
app.include_router(notify.router)
app.include_router(admin.router)
app.include_router(internal.router)


@app.get("/api/health")
def health():
    from .engine import scheduler
    return {"status": "ok", "engine": scheduler.status()}


@app.exception_handler(Exception)
async def unhandled(_request, exc):
    logger.exception("未捕获异常")
    return JSONResponse(status_code=500, content={"detail": f"服务器内部错误：{exc}"})
