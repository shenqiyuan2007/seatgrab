"""抢座任务 CRUD 与执行记录。"""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Task, TaskRun, User
from ..schemas import TaskCreate, TaskUpdate
from ..services import traceint as ti
from .deps import audit, get_current_user

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


def _validate(db: Session, task: Task) -> None:
    if not task.targets:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "至少选择一个自习室")
    seen = set()
    for t in task.targets:
        lid = t.get("lib_id")
        if not lid or lid in seen:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "自习室重复或无效")
        seen.add(lid)
        for w in t.get("wishes", []):
            if not str(w.get("seat_name", "")).strip():
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "志愿座位号不能为空")

    if task.poll_interval_ms < settings.min_poll_interval_ms:
        task.poll_interval_ms = settings.min_poll_interval_ms

    if task.end_time <= task.start_time:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "结束时间必须晚于开始时间")


def _serialize(t: Task) -> dict:
    return {
        "id": t.id,
        "name": t.name,
        "enabled": t.enabled,
        "targets": t.targets,
        "start_time": t.start_time,
        "end_time": t.end_time,
        "lead_ms": t.lead_ms,
        "poll_interval_ms": t.poll_interval_ms,
        "repeat_rule": t.repeat_rule,
        "once_date": t.once_date,
        "mode": t.mode,
        "max_retry": t.max_retry,
        "stop_on_success": t.stop_on_success,
        "last_run_at": t.last_run_at,
        "last_result": t.last_result,
        "next_run_at": t.next_run_at,
        "created_at": t.created_at,
    }


@router.get("")
def list_tasks(user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    rows = db.query(Task).filter(Task.user_id == user.id).order_by(Task.id.desc()).all()
    return [_serialize(t) for t in rows]


@router.post("")
def create_task(req: TaskCreate, request: Request,
                user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    if not user.binding or not user.binding.credential:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "请先绑定图书馆凭证")

    t = Task(user_id=user.id, **req.model_dump(exclude={"targets"}))
    t.targets = [x.model_dump() for x in req.targets]
    _validate(db, t)
    db.add(t)
    db.flush()
    audit(db, user.id, "task_create", {"task_id": t.id, "name": t.name}, request)
    db.commit()
    db.refresh(t)

    from ..engine.scheduler import reschedule
    reschedule(t.id)
    return _serialize(t)


@router.get("/{task_id}")
def get_task(task_id: int, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    t = db.get(Task, task_id)
    if not t or t.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "任务不存在")
    return _serialize(t)


@router.put("/{task_id}")
def update_task(task_id: int, req: TaskUpdate, request: Request,
                user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    t = db.get(Task, task_id)
    if not t or t.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "任务不存在")

    data = req.model_dump(exclude_unset=True)
    if "targets" in data and data["targets"] is not None:
        data["targets"] = [x.model_dump() for x in req.targets]
    for k, v in data.items():
        setattr(t, k, v)
    _validate(db, t)
    audit(db, user.id, "task_update", {"task_id": t.id}, request)
    db.commit()

    from ..engine.scheduler import reschedule
    reschedule(t.id)
    db.refresh(t)
    return _serialize(t)


@router.delete("/{task_id}")
def delete_task(task_id: int, request: Request,
                user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    t = db.get(Task, task_id)
    if not t or t.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "任务不存在")

    from ..engine.scheduler import unschedule
    unschedule(t.id)
    audit(db, user.id, "task_delete", {"task_id": t.id}, request)
    db.delete(t)
    db.commit()
    return {"ok": True}


@router.post("/{task_id}/run")
def run_now(task_id: int, request: Request,
            user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    """立即执行一次（忽略时段限制）。"""
    t = db.get(Task, task_id)
    if not t or t.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "任务不存在")

    from ..engine.scheduler import trigger_now
    ok = trigger_now(t.id)
    audit(db, user.id, "task_run_now", {"task_id": t.id}, request)
    db.commit()
    if not ok:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "引擎未就绪，请稍后重试")
    return {"ok": True, "message": "已加入执行队列"}


@router.get("/{task_id}/runs")
def runs(task_id: int, limit: int = 20,
         user: User = Depends(get_current_user),
         db: Session = Depends(get_db)):
    t = db.get(Task, task_id)
    if not t or t.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "任务不存在")
    rows = (db.query(TaskRun).filter(TaskRun.task_id == task_id)
            .order_by(TaskRun.id.desc()).limit(min(limit, 100)).all())
    return [{
        "id": r.id,
        "started_at": r.started_at,
        "ended_at": r.ended_at,
        "result": r.result,
        "attempts": r.attempts,
        "lib_name": r.lib_name,
        "seat_name": r.seat_name,
        "seat_key": r.seat_key,
        "message": r.message,
        "log": r.log,
    } for r in rows]
