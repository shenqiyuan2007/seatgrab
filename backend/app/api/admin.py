"""管理员面板接口。"""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (AuditLog, Binding, CollectorState, Credential,
                      Reservation, Task, TaskRun, User)
from ..schemas import AdminUserUpdate
from ..security import hash_password
from ..services import credential_service as cs
from .deps import audit, get_admin

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/dashboard")
def dashboard(_: User = Depends(get_admin), db: Session = Depends(get_db)):
    now = datetime.now()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)

    creds = db.query(Credential).all()
    health = {"ok": 0, "expiring": 0, "expired": 0, "invalid": 0, "unknown": 0}
    for c in creds:
        health[cs.compute_health(c)] = health.get(cs.compute_health(c), 0) + 1

    collectors = db.query(CollectorState).all()
    coll = []
    for s in collectors:
        age = (now - s.last_heartbeat).total_seconds()
        coll.append({
            "name": s.name,
            "online": age < 300,
            "last_heartbeat": s.last_heartbeat,
            "seconds_ago": int(age),
            "last_success": s.last_success,
            "total_runs": s.total_runs,
            "total_success": s.total_success,
            "last_error": s.last_error,
            "version": s.version,
        })

    return {
        "users_total": db.query(func.count(User.id)).scalar(),
        "users_active": db.query(func.count(User.id)).filter(User.is_active.is_(True)).scalar(),
        "tasks_total": db.query(func.count(Task.id)).scalar(),
        "tasks_enabled": db.query(func.count(Task.id)).filter(Task.enabled.is_(True)).scalar(),
        "success_today": db.query(func.count(Reservation.id)).filter(
            Reservation.reserved_at >= today).scalar(),
        "runs_today": db.query(func.count(TaskRun.id)).filter(
            TaskRun.started_at >= today).scalar(),
        "credential_health": health,
        "collectors": coll,
        "engine": _engine_status(),
    }


def _engine_status() -> dict:
    try:
        from ..engine.scheduler import status
        return status()
    except Exception as e:
        return {"running": False, "error": str(e)}


@router.get("/users")
def users(_: User = Depends(get_admin), db: Session = Depends(get_db)):
    rows = db.query(User).order_by(User.id.desc()).all()
    out = []
    for u in rows:
        b = u.binding
        out.append({
            "id": u.id,
            "username": u.username,
            "email": u.email,
            "is_admin": u.is_admin,
            "is_active": u.is_active,
            "created_at": u.created_at,
            "task_count": len(u.tasks),
            "bound": bool(b and b.credential),
            "student_no": b.student_no if b else "",
            "student_name": b.student_name if b else "",
            "sch_name": b.sch_name if b else "",
            "credential_health": cs.compute_health(b.credential) if (b and b.credential) else "none",
            "credential_source": b.credential.source if (b and b.credential) else "",
            "remaining_minutes": cs.remaining_minutes(b.credential) if (b and b.credential) else None,
        })
    return out


@router.put("/users/{user_id}")
def update_user(user_id: int, req: AdminUserUpdate, request: Request,
                admin: User = Depends(get_admin), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "用户不存在")
    if u.id == admin.id and req.is_active is False:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "不能禁用自己")

    if req.is_active is not None:
        u.is_active = req.is_active
    if req.is_admin is not None:
        u.is_admin = req.is_admin
    if req.reset_password:
        u.password_hash = hash_password(req.reset_password)

    audit(db, admin.id, "admin_user_update",
          {"target": u.id, "is_active": u.is_active, "is_admin": u.is_admin}, request)
    db.commit()
    return {"ok": True}


@router.delete("/users/{user_id}")
def delete_user(user_id: int, request: Request,
                admin: User = Depends(get_admin), db: Session = Depends(get_db)):
    """删除用户及其所有关联数据（任务、凭证、预约、通知、记录）。"""
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "用户不存在")
    if u.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "不能删除自己")

    from ..engine.scheduler import unschedule
    for t in u.tasks:
        unschedule(t.id)

    username = u.username
    db.delete(u)  # cascade 会清理 tasks/binding/credential/notify
    db.query(Reservation).filter(Reservation.user_id == user_id).delete()
    audit(db, admin.id, "admin_user_delete", {"target": user_id, "username": username}, request)
    db.commit()
    return {"ok": True, "deleted": username}


@router.get("/tasks")
def all_tasks(_: User = Depends(get_admin), db: Session = Depends(get_db)):
    rows = db.query(Task).order_by(Task.id.desc()).all()
    out = []
    for t in rows:
        out.append({
            "id": t.id,
            "user_id": t.user_id,
            "username": t.user.username if t.user else "",
            "name": t.name,
            "enabled": t.enabled,
            "mode": t.mode,
            "start_time": t.start_time,
            "end_time": t.end_time,
            "repeat_rule": t.repeat_rule,
            "targets": t.targets,
            "last_run_at": t.last_run_at,
            "last_result": t.last_result,
            "next_run_at": t.next_run_at,
        })
    return out


@router.get("/runs")
def recent_runs(limit: int = 50, _: User = Depends(get_admin),
                db: Session = Depends(get_db)):
    rows = (db.query(TaskRun).order_by(TaskRun.id.desc())
            .limit(min(limit, 200)).all())
    return [{
        "id": r.id,
        "task_id": r.task_id,
        "task_name": r.task.name if r.task else "",
        "username": r.task.user.username if (r.task and r.task.user) else "",
        "started_at": r.started_at,
        "ended_at": r.ended_at,
        "result": r.result,
        "attempts": r.attempts,
        "lib_name": r.lib_name,
        "seat_name": r.seat_name,
        "message": r.message,
    } for r in rows]


@router.get("/audit")
def audit_logs(limit: int = 100, _: User = Depends(get_admin),
               db: Session = Depends(get_db)):
    rows = (db.query(AuditLog).order_by(AuditLog.id.desc())
            .limit(min(limit, 500)).all())
    return [{
        "id": r.id,
        "user_id": r.user_id,
        "action": r.action,
        "detail": r.detail,
        "ip": r.ip,
        "created_at": r.created_at,
    } for r in rows]


@router.get("/reservations")
def reservations(limit: int = 50, _: User = Depends(get_admin),
                 db: Session = Depends(get_db)):
    rows = (db.query(Reservation).order_by(Reservation.id.desc())
            .limit(min(limit, 200)).all())
    return [{
        "id": r.id,
        "user_id": r.user_id,
        "lib_name": r.lib_name,
        "seat_name": r.seat_name,
        "seat_key": r.seat_key,
        "reserved_at": r.reserved_at,
        "status": r.status,
    } for r in rows]
