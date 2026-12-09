"""凭证绑定、探活、解绑。"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Binding, Credential, User
from ..schemas import CredentialCheckResp, CredentialStatus, CredentialSubmit
from ..services import credential_service as cs
from ..services import traceint as ti
from .deps import audit, get_current_user

router = APIRouter(prefix="/api/credentials", tags=["credentials"])


def _ensure_binding(db: Session, user: User) -> Binding:
    b = user.binding
    if b is None:
        b = Binding(user_id=user.id)
        db.add(b)
        db.commit()
        db.refresh(b)
    return b


@router.get("", response_model=CredentialStatus)
def get_status(user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    return cs.status_payload(user.binding)


@router.post("", response_model=CredentialCheckResp)
async def submit(req: CredentialSubmit, request: Request,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    binding = _ensure_binding(db, user)
    cred = cs.upsert_credential(db, binding, req.cookie, req.user_agent, source="manual")
    ok, msg = await cs.verify_and_sync(db, binding, cred)
    audit(db, user.id, "credential_submit",
          {"source": "manual", "ok": ok}, request)
    db.commit()
    return CredentialCheckResp(ok=ok, message=msg, detail=cs.status_payload(binding))


@router.post("/check", response_model=CredentialCheckResp)
async def force_check(user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    binding = user.binding
    if not binding or not binding.credential:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "尚未绑定凭证")
    ok, msg = await cs.verify_and_sync(db, binding, binding.credential)
    return CredentialCheckResp(ok=ok, message=msg, detail=cs.status_payload(binding))


@router.delete("")
def unbind(request: Request, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    binding = user.binding
    if not binding:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "尚未绑定")
    if binding.credential:
        db.delete(binding.credential)
    db.delete(binding)
    audit(db, user.id, "credential_unbind", {}, request)
    db.commit()
    return {"ok": True}


@router.get("/libs")
async def libs(user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    """拉取实时自习室列表（供任务配置页选择）。"""
    binding = user.binding
    if not binding or not binding.credential:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "请先绑定凭证")
    try:
        async with ti.TraceintClient(binding.credential.cookie,
                                     binding.credential.user_agent) as c:
            return {"libs": await c.lib_list()}
    except ti.TraceintError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, e.msg)
    except ti.NetworkError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e))


@router.get("/libs/{lib_id}/layout")
async def layout(lib_id: int, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """拉取座位图（供任务配置页挑选志愿座位）。"""
    binding = user.binding
    if not binding or not binding.credential:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "请先绑定凭证")
    try:
        async with ti.TraceintClient(binding.credential.cookie,
                                     binding.credential.user_agent) as c:
            lib = await c.layout(lib_id)
        if not lib:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "自习室不存在")
        return lib
    except ti.TraceintError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, e.msg)
    except ti.NetworkError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e))
