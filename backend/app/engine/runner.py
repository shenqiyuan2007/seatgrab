"""抢座任务执行器。

志愿选座规则：
- 空座充足（>= wish_min_free）→ 严格按志愿顺序挑，命中即抢
- 空座稀少（<  wish_min_free）→ 有哪个抢哪个，不再等志愿

两种模式：
- reserve  占座：直接提交预约
- notify   只提醒：发现空座就通知，不提交（合规模式）
"""
from __future__ import annotations

import asyncio
import logging
import random
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from ..config import settings
from ..database import SessionLocal
from ..models import Binding, Reservation, Task, TaskRun, User
from ..services import captcha as cap
from ..services import credential_service as cs
from ..services import mailer
from ..services import traceint as ti

logger = logging.getLogger("engine")

# 空座数达到该值时才严格按志愿挑
WISH_MIN_FREE = 3

# ---------------- 全局限流 ----------------

_rate_lock = asyncio.Lock()
_tokens = {"count": float(settings.global_qps), "ts": 0.0}


async def _acquire_rate() -> None:
    """全局令牌桶，限制打向 traceint 的 QPS。"""
    while True:
        async with _rate_lock:
            now = asyncio.get_event_loop().time()
            elapsed = now - _tokens["ts"]
            _tokens["ts"] = now
            _tokens["count"] = min(
                float(settings.global_qps),
                _tokens["count"] + elapsed * settings.global_qps,
            )
            if _tokens["count"] >= 1:
                _tokens["count"] -= 1
                return
            wait = (1 - _tokens["count"]) / settings.global_qps
        await asyncio.sleep(min(wait, 0.05))


# ---------------- 通知 ----------------

def _notify(db: Session, user: User, event: str, subject: str, body: str) -> None:
    ch = user.notify
    if not ch or not ch.enabled or not ch.email:
        return
    try:
        mailer.notify_user(ch.email, ch.events or mailer.ALL_EVENTS, event, subject, body)
    except Exception as e:
        logger.warning("通知发送失败 user=%s: %s", user.username, e)


# ---------------- 选座 ----------------

def pick_seat(free: List[Dict], wishes: List[str]) -> Tuple[Optional[Dict], str]:
    """按志愿规则挑一个座位。返回 (座位, 选择理由)。"""
    if not free:
        return None, "无空座"

    by_name = {str(s.get("name")): s for s in free}

    # 空座充足：严格按志愿
    if len(free) >= WISH_MIN_FREE and wishes:
        for name in wishes:
            if name in by_name:
                return by_name[name], f"命中志愿座位 {name}"
        # 志愿全被占，但空座还多 → 仍按志愿等，先随便抢一个保底
        return random.choice(free), "志愿均被占，空座充足先保底"

    # 空座稀少：有哪个抢哪个
    if wishes:
        for name in wishes:
            if name in by_name:
                return by_name[name], f"命中志愿座位 {name}"
        return random.choice(free), "空座稀少，随机抢一个"

    return random.choice(free), "随机空座"


# ---------------- 主执行流程 ----------------

async def run_task(task_id: int, ignore_window: bool = False) -> str:
    """执行一个任务，返回结果字符串。"""
    db = SessionLocal()
    run: Optional[TaskRun] = None
    try:
        task = db.get(Task, task_id)
        if not task:
            return "not_found"
        user = task.user
        binding = user.binding if user else None
        if not binding or not binding.credential:
            return "no_credential"

        run = TaskRun(task_id=task.id, started_at=datetime.now(), log=[])
        db.add(run)
        task.last_run_at = datetime.now()
        db.commit()
        db.refresh(run)

        def log(msg: str) -> None:
            logger.info("[task %s] %s", task.id, msg)
            run.log = (run.log or []) + [f"[{datetime.now():%H:%M:%S}] {msg}"]
            run.message = msg
            db.commit()

        # ---- 1. 凭证探活（按需，用时才查）----
        cred = binding.credential
        health = cs.compute_health(cred)
        if health in ("expired", "invalid", "unknown"):
            log(f"凭证状态 {health}，先探活…")
            ok, msg = await cs.verify_and_sync(db, binding, cred)
            if not ok:
                log(f"凭证不可用：{msg}")
                run.result = "failed"
                run.ended_at = datetime.now()
                _notify(db, user, "cred_expired", task.name,
                        f"任务「{task.name}」无法执行。\n\n原因：{msg}\n\n"
                        f"请重新绑定图书馆凭证。")
                db.commit()
                return "cred_invalid"
            health = cs.compute_health(cred)
        if health == "expiring":
            _notify(db, user, "cred_expiring", task.name,
                    f"任务「{task.name}」的图书馆凭证即将过期"
                    f"（剩余 {cs.remaining_minutes(cred):.0f} 分钟），请及时刷新。")

        # ---- 2. 账号状态 ----
        if binding.deny_deadline and binding.deny_deadline > datetime.now():
            log(f"账号处于禁止预约状态，截止 {binding.deny_deadline:%Y-%m-%d %H:%M}")
            run.result = "failed"
            run.ended_at = datetime.now()
            db.commit()
            return "denied"

        async with ti.TraceintClient(cred.cookie, cred.user_agent) as client:
            # ---- 3. 幂等：已有预约则跳过 ----
            try:
                cur = await client.my_reserve()
            except ti.TraceintError as e:
                log(f"查询预约状态失败：{e}")
                cur = None
            if cur:
                log("已有预约，跳过本次执行")
                run.result = "skipped"
                run.ended_at = datetime.now()
                db.commit()
                return "already_reserved"

            # ---- 4. 等待到开始时间 ----
            if not ignore_window:
                wait = _seconds_until(client, task.start_time) - task.lead_ms / 1000.0
                if wait > 0:
                    log(f"等待 {wait:.1f}s 到 {task.start_time}")
                    while wait > 1:
                        await asyncio.sleep(min(1.0, wait))
                        wait = _seconds_until(client, task.start_time) - task.lead_ms / 1000.0
                    if wait > 0:
                        await asyncio.sleep(wait)

            deadline = _next_time(client, task.end_time) if not ignore_window else None
            interval = max(task.poll_interval_ms, settings.min_poll_interval_ms) / 1000.0
            attempts = 0
            captcha_tries = 0

            while True:
                if deadline and client.now() > deadline:
                    log("已到结束时间，停止")
                    run.result = "failed"
                    break
                if task.max_retry and attempts >= task.max_retry:
                    log(f"达到最大尝试次数 {task.max_retry}，停止")
                    run.result = "failed"
                    break

                attempts += 1
                run.attempts = attempts
                db.commit()

                done = False
                for target in task.targets:
                    lib_id = target.get("lib_id")
                    wishes = [str(w.get("seat_name")) for w in target.get("wishes", [])]

                    try:
                        await _acquire_rate()
                        lib = await client.layout(lib_id)
                    except ti.TraceintError as e:
                        log(f"取座位图失败 lib={lib_id}: {e}")
                        continue
                    except ti.NetworkError as e:
                        log(f"网络异常：{e}")
                        continue

                    if not lib:
                        continue
                    if not lib.get("is_open"):
                        if attempts <= 2:
                            log(f"{lib.get('lib_name')} 未开放")
                        continue

                    free = ti.free_seats(lib)
                    if not free:
                        if attempts <= 3 or attempts % 30 == 0:
                            lay = lib.get("lib_layout") or {}
                            log(f"{lib.get('lib_name')} 无空座 "
                                f"({lay.get('seats_used')}/{lay.get('seats_total')})")
                        continue

                    seat, why = pick_seat(free, wishes)
                    if not seat:
                        continue

                    lib_name = lib.get("lib_name")
                    log(f"{lib_name} 空座 {len(free)} 个 → 选 {seat.get('name')} "
                        f"(key={seat['key']}, {why})")

                    # ---- 提醒模式：不提交 ----
                    if task.mode == "notify":
                        log(f"[提醒模式] {lib_name} 有空座 {seat.get('name')}，未提交")
                        run.result = "notify_only"
                        run.lib_id = lib_id
                        run.lib_name = lib_name
                        run.seat_key = seat["key"]
                        run.seat_name = str(seat.get("name") or "")
                        _notify(db, user, "reserve_success", task.name,
                                f"任务「{task.name}」发现空座（提醒模式，未自动占座）。\n\n"
                                f"自习室：{lib_name}\n座位号：{seat.get('name')}\n"
                                f"空座数：{len(free)}\n\n请尽快手动预约。")
                        done = True
                        break

                    # ---- 占座模式：提交 ----
                    try:
                        await _acquire_rate()
                        r = await client.reserve_seat(lib_id, seat["key"])
                        log(f">>> 预约成功 {lib_name} 座位 {seat.get('name')}")
                        run.result = "success"
                        run.lib_id = lib_id
                        run.lib_name = lib_name
                        run.seat_key = seat["key"]
                        run.seat_name = str(seat.get("name") or "")
                        db.add(Reservation(
                            user_id=user.id, task_id=task.id, lib_id=lib_id,
                            lib_name=lib_name, seat_key=seat["key"],
                            seat_name=str(seat.get("name") or ""),
                        ))
                        _notify(db, user, "reserve_success", task.name,
                                f"任务「{task.name}」抢座成功！\n\n"
                                f"自习室：{lib_name}\n座位号：{seat.get('name')}\n"
                                f"时间：{datetime.now():%Y-%m-%d %H:%M:%S}\n\n"
                                f"请在 30 分钟内到馆扫码签到，否则座位会被释放。")
                        done = True
                        break

                    except ti.TraceintError as e:
                        if e.need_captcha:
                            log("服务端要求验证码，尝试识别…")
                            captcha_tries += 1
                            if captcha_tries > settings.captcha_max_retry:
                                log("验证码重试超限，放弃")
                                run.result = "captcha"
                                _notify(db, user, "captcha_triggered", task.name,
                                        f"任务「{task.name}」触发了验证码风控，"
                                        f"自动识别失败，已停止。")
                                done = True
                                break
                            code, value = await _solve_captcha(client, log)
                            if not code:
                                log("无法获取验证码（可能服务端限制）")
                                run.result = "captcha"
                                _notify(db, user, "captcha_triggered", task.name,
                                        f"任务「{task.name}」触发验证码风控，"
                                        f"但无法获取验证码图片，已停止。")
                                done = True
                                break
                            try:
                                await _acquire_rate()
                                await client.reserve_seat(lib_id, seat["key"],
                                                          captcha=value, captcha_code=code)
                                log(f">>> 预约成功（验证码通过）{lib_name} {seat.get('name')}")
                                run.result = "success"
                                run.lib_id = lib_id
                                run.lib_name = lib_name
                                run.seat_key = seat["key"]
                                run.seat_name = str(seat.get("name") or "")
                                db.add(Reservation(
                                    user_id=user.id, task_id=task.id, lib_id=lib_id,
                                    lib_name=lib_name, seat_key=seat["key"],
                                    seat_name=str(seat.get("name") or ""),
                                ))
                                _notify(db, user, "reserve_success", task.name,
                                        f"任务「{task.name}」抢座成功！\n\n"
                                        f"自习室：{lib_name}\n座位号：{seat.get('name')}\n\n"
                                        f"请在 30 分钟内到馆扫码签到。")
                                done = True
                                break
                            except ti.TraceintError as e2:
                                log(f"带验证码提交失败：{e2}")
                                continue
                        else:
                            log(f"预约失败：{e}")
                            continue
                    except ti.NetworkError as e:
                        log(f"网络异常：{e}")
                        continue

                if done:
                    break
                if interval > 0:
                    await asyncio.sleep(interval)

            # ---- 5. 收尾 ----
            run.ended_at = datetime.now()
            task.last_result = run.result
            if run.result == "failed":
                _notify(db, user, "reserve_failed", task.name,
                        f"任务「{task.name}」在本时段内未抢到座位。\n\n"
                        f"尝试次数：{attempts}\n时段：{task.start_time} - {task.end_time}")
            db.commit()
            return run.result or "unknown"

    except Exception as e:
        logger.exception("任务执行异常 task=%s", task_id)
        if run is not None:
            run.result = "failed"
            run.message = f"异常：{e}"
            run.ended_at = datetime.now()
            try:
                db.commit()
            except Exception:
                pass
        return "error"
    finally:
        db.close()


async def _solve_captcha(client: ti.TraceintClient, log) -> Tuple[Optional[str], str]:
    """获取并识别验证码，返回 (captchaCode, 识别结果)。"""
    c = await client.fetch_captcha()
    if not c or not c.get("data"):
        return None, ""
    code = c.get("code") or ""
    value = cap.solve_text(c["data"])
    if not value:
        log("验证码识别失败")
        return None, ""
    log(f"验证码识别结果：{value}")
    return code, value


# ---------------- 时间工具 ----------------

def _next_time(client: ti.TraceintClient, hms: str) -> float:
    """今天或明天的指定时刻（服务器时间）。"""
    h, m, s = [int(x) for x in hms.split(":")]
    now = client.now()
    base = datetime.fromtimestamp(now)
    tgt = base.replace(hour=h, minute=m, second=s, microsecond=0)
    if tgt.timestamp() <= now:
        tgt += timedelta(days=1)
    return tgt.timestamp()


def _seconds_until(client: ti.TraceintClient, hms: str) -> float:
    return max(0.0, _next_time(client, hms) - client.now())
