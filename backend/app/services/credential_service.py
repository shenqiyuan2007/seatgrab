"""凭证业务逻辑：探活、健康度计算、同步用户信息。"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Dict, Optional, Tuple

from sqlalchemy.orm import Session

from ..config import settings
from ..models import Binding, Credential
from . import traceint as ti

logger = logging.getLogger(__name__)


def remaining_minutes(cred: Credential) -> Optional[float]:
    if not cred.jwt_expire_at:
        return None
    return (cred.jwt_expire_at - datetime.now()).total_seconds() / 60.0


def compute_health(cred: Credential) -> str:
    rem = remaining_minutes(cred)
    if cred.health == "invalid":
        return "invalid"
    if rem is None:
        return cred.health or "unknown"
    if rem <= 0:
        return "expired"
    if rem <= settings.cred_warn_minutes:
        return "expiring"
    return "ok"


async def verify_and_sync(db: Session, binding: Binding, cred: Credential) -> Tuple[bool, str]:
    """用 getCurrentUser 探活，并把用户信息同步到 binding。

    返回 (是否成功, 说明)。
    """
    cred.last_check_at = datetime.now()
    try:
        async with ti.TraceintClient(cred.cookie, cred.user_agent) as c:
            u = await c.current_user()
    except ti.TraceintError as e:
        cred.health = "invalid"
        cred.check_error = e.msg
        db.commit()
        return False, f"凭证无效：{e.msg}"
    except ti.NetworkError as e:
        cred.check_error = str(e)
        db.commit()
        return False, f"网络错误：{e}"

    # 同步身份信息
    binding.lib_user_id = int(u.get("user_id") or 0)
    binding.student_no = u.get("user_student_no") or ""
    binding.student_name = u.get("user_student_name") or ""
    binding.sch_id = int(u.get("user_sch_id") or 0)
    binding.sch_name = u.get("user_sch") or ""
    binding.mobile = u.get("user_mobile") or ""

    deny = u.get("user_deny") or {}
    deny_dl = deny.get("deny_deadline")
    if deny_dl:
        try:
            binding.deny_deadline = datetime.fromtimestamp(float(deny_dl))
        except Exception:
            binding.deny_deadline = None
    else:
        binding.deny_deadline = None
    binding.deny_reason = deny.get("deny_reason") or ""

    cred.check_error = ""
    cred.health = compute_health(cred)
    db.commit()

    msg = f"账号正常：{binding.student_name}（{binding.student_no}）"
    if binding.deny_deadline:
        msg += f"；⚠️ 处于禁止预约状态，截止 {binding.deny_deadline:%Y-%m-%d %H:%M}"
    return True, msg


def normalize_cookie(cookie: str) -> str:
    """把 Cookie 规范成分号分隔。

    PC 微信内置浏览器发的是逗号分隔（如 `a=1, b=2`），服务端解析不了会返回
    Access Denied；手机微信发的是分号。统一转成分号最稳妥。
    """
    import re as _re
    parts = [p.strip() for p in _re.split(r"[,;]", cookie or "") if "=" in p]
    return "; ".join(parts)


def upsert_credential(db: Session, binding: Binding, cookie: str,
                      user_agent: str, source: str = "manual") -> Credential:
    cookie = normalize_cookie(cookie)
    exp = ti.parse_cookie_expire(cookie)
    jwt_exp = exp.get("jwt_expire_at")
    sess_exp = None
    if jwt_exp:
        sess_exp = datetime.fromtimestamp(jwt_exp)

    cred = binding.credential
    if cred is None:
        # 注意：不能在赋值前 flush，否则 cookie/user_agent 还是 NULL 会触发 NOT NULL 约束
        cred = Credential(binding_id=binding.id)
        db.add(cred)

    cred.cookie = cookie
    cred.user_agent = user_agent
    cred.source = source
    cred.jwt_expire_at = datetime.fromtimestamp(jwt_exp) if jwt_exp else None
    cred.sess_expire_at = sess_exp
    cred.health = "unknown"
    cred.check_error = ""
    db.commit()
    return cred


def status_payload(binding: Optional[Binding]) -> Dict:
    if not binding or not binding.credential:
        return {"bound": False, "health": "none"}
    c = binding.credential
    return {
        "bound": True,
        "health": compute_health(c),
        "source": c.source,
        "jwt_expire_at": c.jwt_expire_at,
        "sess_expire_at": c.sess_expire_at,
        "remaining_minutes": remaining_minutes(c),
        "last_check_at": c.last_check_at,
        "check_error": c.check_error,
        "student_no": binding.student_no,
        "student_name": binding.student_name,
        "sch_name": binding.sch_name,
        "deny_deadline": binding.deny_deadline,
        "deny_reason": binding.deny_reason,
    }
