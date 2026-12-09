"""路由依赖：当前用户、管理员校验、审计。"""
from typing import Optional

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AuditLog, User
from ..security import decode_token


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "未登录")
    payload = decode_token(authorization.split(" ", 1)[1])
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "登录已过期，请重新登录")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "账号不可用")
    return user


def get_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "需要管理员权限")
    return user


def audit(db: Session, user_id: Optional[int], action: str,
          detail: dict = None, request: Request = None) -> None:
    ip = ""
    if request is not None:
        ip = request.client.host if request.client else ""
    db.add(AuditLog(user_id=user_id, action=action, detail=detail or {}, ip=ip))
