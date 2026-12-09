"""内部凭证接口（用 COLLECTOR_TOKEN 鉴权）。

供可信的自动化客户端（例如你自己写的脚本、CI 任务）提交凭证，
避免每次都在网页上手动粘贴。

示例：
    curl -X POST http://127.0.0.1:8081/api/internal/credential \\
         -H "X-Collector-Token: <你的 token>" \\
         -H "Content-Type: application/json" \\
         -d '{"name":"cli","username":"你的用户名",
              "cookie":"FROM_TYPE=weixiao; v=5.5; wechatSESS_ID=...; Authorization=...",
              "user_agent":"Mozilla/5.0 ..."}'
"""
from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Binding, CollectorState, User
from ..schemas import CollectorCredential, CollectorHeartbeat
from ..services import credential_service as cs

router = APIRouter(prefix="/api/internal", tags=["internal"])


def _auth(x_collector_token: str = Header(default="")) -> None:
    if not x_collector_token or x_collector_token != settings.collector_token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "采集器令牌无效")


def _state(db: Session, name: str) -> CollectorState:
    s = db.query(CollectorState).filter(CollectorState.name == name).first()
    if s is None:
        s = CollectorState(name=name)
        db.add(s)
        db.commit()
        db.refresh(s)
    return s


@router.post("/heartbeat", dependencies=[Depends(_auth)])
def heartbeat(req: CollectorHeartbeat, db: Session = Depends(get_db)):
    s = _state(db, req.name)
    s.last_heartbeat = datetime.now()
    s.version = req.version
    if req.last_error:
        s.last_error = req.last_error[:255]
    db.commit()
    return {"ok": True}


@router.post("/credential", dependencies=[Depends(_auth)])
async def upload_credential(req: CollectorCredential, db: Session = Depends(get_db)):
    """采集器上传某用户的凭证。username 为本系统用户名。"""
    user = db.query(User).filter(User.username == req.username).first()
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"用户 {req.username} 不存在")

    binding = user.binding
    if binding is None:
        binding = Binding(user_id=user.id)
        db.add(binding)
        db.commit()
        db.refresh(binding)

    cred = cs.upsert_credential(db, binding, req.cookie, req.user_agent, source="auto")
    ok, msg = await cs.verify_and_sync(db, binding, cred)

    s = _state(db, req.name)
    s.last_heartbeat = datetime.now()
    s.total_runs += 1
    if ok:
        s.total_success += 1
        s.last_success = datetime.now()
        s.last_error = ""
    else:
        s.last_error = msg[:255]
    db.commit()

    if not ok:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, msg)
    return {"ok": True, "message": msg, "detail": cs.status_payload(binding)}
