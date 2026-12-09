"""通知设置。"""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import NotifyChannel, User
from ..schemas import NotifyUpdate
from ..services import mailer
from .deps import audit, get_current_user

router = APIRouter(prefix="/api/notify", tags=["notify"])


def _channel(db: Session, user: User) -> NotifyChannel:
    ch = user.notify
    if ch is None:
        ch = NotifyChannel(user_id=user.id, email=user.email, events=[])
        db.add(ch)
        db.commit()
        db.refresh(ch)
    return ch


@router.get("")
def get_notify(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ch = _channel(db, user)
    return {
        "enabled": ch.enabled,
        "email": ch.email,
        "events": ch.events,
        "all_events": mailer.ALL_EVENTS,
        "event_titles": mailer.EVENT_TITLES,
        "smtp_configured": mailer.configured(),
    }


@router.put("")
def update_notify(req: NotifyUpdate, request: Request,
                  user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    ch = _channel(db, user)
    ch.enabled = req.enabled
    ch.email = req.email
    ch.events = [e for e in req.events if e in mailer.ALL_EVENTS]
    audit(db, user.id, "notify_update", {"email": ch.email, "events": ch.events}, request)
    db.commit()
    return {"ok": True, "enabled": ch.enabled, "email": ch.email, "events": ch.events}


@router.post("/test")
def send_test(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ch = _channel(db, user)
    if not ch.email:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "请先填写邮箱")
    if not mailer.configured():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "服务端 SMTP 未配置")
    ok = mailer.test_mail(ch.email)
    if not ok:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "发送失败，请检查 SMTP 配置")
    return {"ok": True, "message": f"测试邮件已发送到 {ch.email}"}
