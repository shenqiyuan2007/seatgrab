"""注册 / 登录 / 当前用户。"""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import NotifyChannel, User
from ..schemas import LoginReq, RegisterReq, TokenResp
from ..security import create_token, hash_password, verify_password
from .deps import audit, get_current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenResp)
def register(req: RegisterReq, request: Request, db: Session = Depends(get_db)):
    codes = settings.invite_code_list
    if codes and req.invite_code not in codes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "邀请码无效")

    if db.query(User).filter(User.username == req.username).first():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "用户名已被占用")

    user = User(
        username=req.username,
        email=req.email,
        password_hash=hash_password(req.password),
        invite_code=req.invite_code,
    )
    db.add(user)
    db.flush()
    db.add(NotifyChannel(user_id=user.id, enabled=True, email=req.email, events=[]))
    audit(db, user.id, "register", {"username": user.username}, request)
    db.commit()

    return TokenResp(
        token=create_token(user.id, user.username, user.is_admin),
        username=user.username,
        is_admin=user.is_admin,
    )


@router.post("/login", response_model=TokenResp)
def login(req: LoginReq, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == req.username).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "用户名或密码错误")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "账号已被禁用")

    audit(db, user.id, "login", {}, request)
    db.commit()
    return TokenResp(
        token=create_token(user.id, user.username, user.is_admin),
        username=user.username,
        is_admin=user.is_admin,
    )


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "is_admin": user.is_admin,
        "created_at": user.created_at,
    }
