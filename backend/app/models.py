"""数据模型。"""
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    String, Integer, Boolean, DateTime, Text, ForeignKey, JSON, Float, UniqueConstraint
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def now() -> datetime:
    return datetime.now()


class User(Base):
    """本系统账号（与图书馆账号无关）。"""
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(128), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    invite_code: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    binding: Mapped[Optional["Binding"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan")
    tasks: Mapped[list["Task"]] = relationship(
        back_populates="user", cascade="all, delete-orphan")
    notify: Mapped[Optional["NotifyChannel"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan")


class Binding(Base):
    """图书馆账号绑定关系（traceint 侧身份）。"""
    __tablename__ = "bindings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    sch_id: Mapped[int] = mapped_column(Integer, default=0)
    sch_name: Mapped[str] = mapped_column(String(128), default="")
    student_no: Mapped[str] = mapped_column(String(64), default="")
    student_name: Mapped[str] = mapped_column(String(64), default="")
    lib_user_id: Mapped[int] = mapped_column(Integer, default=0)
    mobile: Mapped[str] = mapped_column(String(32), default="")
    deny_deadline: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    deny_reason: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)

    user: Mapped["User"] = relationship(back_populates="binding")
    credential: Mapped[Optional["Credential"]] = relationship(
        back_populates="binding", uselist=False, cascade="all, delete-orphan")


class Credential(Base):
    """traceint 登录凭证（Cookie + UA）。约 1~1.85 小时有效。"""
    __tablename__ = "credentials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    binding_id: Mapped[int] = mapped_column(
        ForeignKey("bindings.id", ondelete="CASCADE"), unique=True)
    cookie: Mapped[str] = mapped_column(Text)
    user_agent: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16), default="manual")  # auto / manual
    jwt_expire_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    sess_expire_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_check_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    health: Mapped[str] = mapped_column(String(16), default="unknown")
    # ok / expiring / expired / invalid / unknown
    check_error: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)

    binding: Mapped["Binding"] = relationship(back_populates="credential")


class Task(Base):
    """抢座任务。"""
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    # 目标自习室，按优先级排序
    # [{"lib_id":126500,"name":"212自习室","wishes":[{"seat_name":"389"},{"seat_name":"390"}]}]
    targets: Mapped[list] = mapped_column(JSON, default=list)

    # 时段（本地时间 HH:MM:SS）
    start_time: Mapped[str] = mapped_column(String(8), default="05:59:30")
    end_time: Mapped[str] = mapped_column(String(8), default="06:10:00")
    lead_ms: Mapped[int] = mapped_column(Integer, default=500)
    poll_interval_ms: Mapped[int] = mapped_column(Integer, default=300)

    # 重复：daily / weekdays / once
    repeat_rule: Mapped[str] = mapped_column(String(16), default="daily")
    once_date: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)

    # 模式：reserve（占座）/ notify（只提醒不提交）
    mode: Mapped[str] = mapped_column(String(16), default="reserve")

    max_retry: Mapped[int] = mapped_column(Integer, default=0)  # 0 = 不限
    stop_on_success: Mapped[bool] = mapped_column(Boolean, default=True)

    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_result: Mapped[str] = mapped_column(String(32), default="")
    next_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    user: Mapped["User"] = relationship(back_populates="tasks")
    runs: Mapped[list["TaskRun"]] = relationship(
        back_populates="task", cascade="all, delete-orphan")


class TaskRun(Base):
    """单次执行记录。"""
    __tablename__ = "task_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    # success / failed / skipped / captcha / notify_only
    result: Mapped[str] = mapped_column(String(16), default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    lib_id: Mapped[int] = mapped_column(Integer, default=0)
    lib_name: Mapped[str] = mapped_column(String(64), default="")
    seat_key: Mapped[str] = mapped_column(String(32), default="")
    seat_name: Mapped[str] = mapped_column(String(32), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    log: Mapped[list] = mapped_column(JSON, default=list)

    task: Mapped["Task"] = relationship(back_populates="runs")


class Reservation(Base):
    """成功预约记录。"""
    __tablename__ = "reservations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    task_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    lib_id: Mapped[int] = mapped_column(Integer)
    lib_name: Mapped[str] = mapped_column(String(64), default="")
    seat_key: Mapped[str] = mapped_column(String(32), default="")
    seat_name: Mapped[str] = mapped_column(String(32), default="")
    reserved_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active")


class NotifyChannel(Base):
    """通知配置（当前仅邮件）。"""
    __tablename__ = "notify_channels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    email: Mapped[str] = mapped_column(String(128), default="")
    events: Mapped[list] = mapped_column(JSON, default=list)

    user: Mapped["User"] = relationship(back_populates="notify")


class AuditLog(Base):
    """审计日志。"""
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(64))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    ip: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)


class CollectorState(Base):
    """采集器心跳状态。"""
    __tablename__ = "collector_states"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    last_heartbeat: Mapped[datetime] = mapped_column(DateTime, default=now)
    last_success: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    total_runs: Mapped[int] = mapped_column(Integer, default=0)
    total_success: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str] = mapped_column(String(255), default="")
    version: Mapped[str] = mapped_column(String(32), default="")
