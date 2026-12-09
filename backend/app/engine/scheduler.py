"""任务调度器：按任务时段定时触发执行。

- daily     每天
- weekdays  工作日
- once      指定日期跑一次，跑完自动禁用
- 也支持 API 手动触发（忽略时段限制）
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Dict, Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger

from ..config import settings
from ..database import SessionLocal
from ..models import Task

logger = logging.getLogger("scheduler")

_scheduler: Optional[AsyncIOScheduler] = None
_sem: Optional[asyncio.Semaphore] = None
_running: Dict[int, str] = {}


def _job_id(task_id: int) -> str:
    return f"task-{task_id}"


async def _run_job(task_id: int, ignore_window: bool = False) -> None:
    """带并发上限的任务执行入口。"""
    if task_id in _running:
        logger.warning("任务 %s 已在运行，跳过", task_id)
        return

    _running[task_id] = datetime.now().isoformat()
    try:
        async with _sem:
            from .runner import run_task
            result = await run_task(task_id, ignore_window=ignore_window)
            logger.info("任务 %s 执行完毕: %s", task_id, result)

            # once 模式跑完即禁用
            db = SessionLocal()
            try:
                t = db.get(Task, task_id)
                if t and t.repeat_rule == "once" and result in (
                        "success", "notify_only", "already_reserved"):
                    t.enabled = False
                    t.next_run_at = None
                    db.commit()
            finally:
                db.close()
    except Exception:
        logger.exception("任务 %s 调度执行异常", task_id)
    finally:
        _running.pop(task_id, None)


def _build_trigger(task: Task):
    h, m, s = [int(x) for x in task.start_time.split(":")]
    if task.repeat_rule == "weekdays":
        return CronTrigger(day_of_week="mon-fri", hour=h, minute=m, second=s)
    if task.repeat_rule == "once":
        date = task.once_date or datetime.now().strftime("%Y-%m-%d")
        try:
            dt = datetime.strptime(f"{date} {task.start_time}", "%Y-%m-%d %H:%M:%S")
        except ValueError:
            dt = datetime.now()
        if dt < datetime.now():
            dt = datetime.now()
        return DateTrigger(run_date=dt)
    return CronTrigger(hour=h, minute=m, second=s)


def _apply(task: Task) -> None:
    if _scheduler is None:
        return
    jid = _job_id(task.id)
    try:
        _scheduler.remove_job(jid)
    except Exception:
        pass

    if not task.enabled:
        task.next_run_at = None
        return

    trig = _build_trigger(task)
    _scheduler.add_job(
        _run_job, trigger=trig, args=[task.id, False], id=jid,
        replace_existing=True, misfire_grace_time=120, coalesce=True,
        max_instances=1,
    )
    job = _scheduler.get_job(jid)
    task.next_run_at = job.next_run_time if job else None


def reschedule(task_id: int) -> None:
    db = SessionLocal()
    try:
        t = db.get(Task, task_id)
        if not t:
            return
        _apply(t)
        db.commit()
    finally:
        db.close()


def unschedule(task_id: int) -> None:
    if _scheduler is None:
        return
    try:
        _scheduler.remove_job(_job_id(task_id))
    except Exception:
        pass


def trigger_now(task_id: int) -> bool:
    if _scheduler is None:
        return False
    _scheduler.add_job(
        _run_job, trigger="date", run_date=datetime.now(),
        args=[task_id, True], id=f"now-{task_id}-{int(datetime.now().timestamp()*1000)}",
        replace_existing=False, misfire_grace_time=60,
    )
    return True


def reload_all() -> int:
    db = SessionLocal()
    n = 0
    try:
        for t in db.query(Task).filter(Task.enabled.is_(True)).all():
            _apply(t)
            n += 1
        db.commit()
    finally:
        db.close()
    return n


def start() -> None:
    global _scheduler, _sem
    if _scheduler is not None:
        return
    _sem = asyncio.Semaphore(settings.max_concurrent_tasks)
    _scheduler = AsyncIOScheduler(timezone="Asia/Shanghai")
    _scheduler.start()
    n = reload_all()
    logger.info("调度器已启动，载入 %d 个任务", n)


def shutdown() -> None:
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=False)
        _scheduler = None


def status() -> dict:
    if _scheduler is None:
        return {"running": False}
    jobs = _scheduler.get_jobs()
    return {
        "running": True,
        "jobs": len(jobs),
        "running_tasks": list(_running.keys()),
        "max_concurrent": settings.max_concurrent_tasks,
        "global_qps": settings.global_qps,
        "next_runs": [
            {"task_id": int(j.id.split("-")[1]), "next": j.next_run_time}
            for j in jobs if j.id.startswith("task-") and j.next_run_time
        ],
    }
