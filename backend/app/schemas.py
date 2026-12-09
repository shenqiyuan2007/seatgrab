"""Pydantic 请求/响应模型。"""
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ---------------- 认证 ----------------

class RegisterReq(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=6, max_length=64)
    email: str = Field(default="", max_length=128)
    invite_code: str = Field(default="", max_length=64)


class LoginReq(BaseModel):
    username: str
    password: str


class TokenResp(BaseModel):
    token: str
    username: str
    is_admin: bool


# ---------------- 凭证 ----------------

class CredentialSubmit(BaseModel):
    cookie: str = Field(min_length=20)
    user_agent: str = Field(default="")


class CredentialStatus(BaseModel):
    bound: bool
    health: str
    source: str = ""
    jwt_expire_at: Optional[datetime] = None
    sess_expire_at: Optional[datetime] = None
    remaining_minutes: Optional[float] = None
    last_check_at: Optional[datetime] = None
    check_error: str = ""
    student_no: str = ""
    student_name: str = ""
    sch_name: str = ""


class CredentialCheckResp(BaseModel):
    ok: bool
    message: str
    detail: Dict[str, Any] = {}


# ---------------- 任务 ----------------

class Wish(BaseModel):
    """单个志愿：按座位号指定。"""
    seat_name: str = Field(min_length=1, max_length=32)


class Target(BaseModel):
    lib_id: int
    name: str = ""
    wishes: List[Wish] = Field(default_factory=list)


class TaskCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    targets: List[Target] = Field(min_length=1)
    start_time: str = Field(default="05:59:30", pattern=r"^\d{2}:\d{2}:\d{2}$")
    end_time: str = Field(default="06:10:00", pattern=r"^\d{2}:\d{2}:\d{2}$")
    lead_ms: int = Field(default=500, ge=0, le=60000)
    poll_interval_ms: int = Field(default=300, ge=0, le=60000)
    repeat_rule: str = Field(default="daily", pattern=r"^(daily|weekdays|once)$")
    once_date: Optional[str] = None
    mode: str = Field(default="reserve", pattern=r"^(reserve|notify)$")
    max_retry: int = Field(default=0, ge=0, le=100000)
    stop_on_success: bool = True
    enabled: bool = True


class TaskUpdate(BaseModel):
    name: Optional[str] = None
    targets: Optional[List[Target]] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    lead_ms: Optional[int] = None
    poll_interval_ms: Optional[int] = None
    repeat_rule: Optional[str] = None
    once_date: Optional[str] = None
    mode: Optional[str] = None
    max_retry: Optional[int] = None
    stop_on_success: Optional[bool] = None
    enabled: Optional[bool] = None


# ---------------- 通知 ----------------

class NotifyUpdate(BaseModel):
    enabled: bool = True
    email: str = Field(default="", max_length=128)
    events: List[str] = Field(default_factory=list)


# ---------------- 管理员 ----------------

class AdminUserUpdate(BaseModel):
    is_active: Optional[bool] = None
    is_admin: Optional[bool] = None
    reset_password: Optional[str] = None


# ---------------- 采集器 ----------------

class CollectorHeartbeat(BaseModel):
    name: str = "default"
    version: str = ""
    last_error: str = ""


class CollectorCredential(BaseModel):
    name: str = "default"
    username: str = Field(min_length=1, description="本系统用户名，用于关联用户")
    cookie: str = Field(min_length=20)
    user_agent: str = Field(default="")
