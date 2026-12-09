"""邮件通知服务（163 SMTP）。

覆盖事件：
- reserve_success   抢座成功
- reserve_failed    抢座失败
- cred_expiring     凭证即将过期
- cred_expired      凭证已失效
- captcha_triggered 触发验证码风控
"""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.header import Header
from email.mime.text import MIMEText
from email.utils import formataddr
from typing import List, Optional

from ..config import settings

logger = logging.getLogger(__name__)

ALL_EVENTS = [
    "reserve_success",
    "reserve_failed",
    "cred_expiring",
    "cred_expired",
    "captcha_triggered",
]

EVENT_TITLES = {
    "reserve_success": "抢座成功",
    "reserve_failed": "抢座失败",
    "cred_expiring": "凭证即将过期",
    "cred_expired": "凭证已失效",
    "captcha_triggered": "触发验证码风控",
}


def configured() -> bool:
    return bool(settings.smtp_user and settings.smtp_password and settings.smtp_host)


def send_mail(to: str, subject: str, body: str) -> bool:
    """发送一封纯文本邮件。返回是否成功。"""
    if not configured():
        logger.warning("SMTP 未配置，跳过发送")
        return False
    if not to:
        return False

    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = Header(subject, "utf-8")
    msg["From"] = formataddr((settings.smtp_from_name, settings.smtp_from or settings.smtp_user))
    msg["To"] = to

    try:
        if settings.smtp_use_ssl:
            ctx = ssl.create_default_context()
            with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port,
                                  timeout=20, context=ctx) as s:
                s.login(settings.smtp_user, settings.smtp_password)
                s.sendmail(settings.smtp_from or settings.smtp_user, [to], msg.as_string())
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as s:
                s.starttls(context=ssl.create_default_context())
                s.login(settings.smtp_user, settings.smtp_password)
                s.sendmail(settings.smtp_from or settings.smtp_user, [to], msg.as_string())
        logger.info("邮件已发送 -> %s (%s)", to, subject)
        return True
    except Exception as e:
        logger.error("邮件发送失败 -> %s: %s", to, e)
        return False


def notify_user(email: str, events: List[str], event: str, subject: str, body: str) -> bool:
    """按用户订阅的事件列表决定是否发送。"""
    if event not in (events or ALL_EVENTS):
        return False
    title = EVENT_TITLES.get(event, event)
    return send_mail(email, f"[{settings.smtp_from_name}] {title} - {subject}", body)


def test_mail(to: str) -> bool:
    return send_mail(
        to,
        "通知测试",
        "这是一封测试邮件。\n\n如果你收到这封信，说明邮件通知配置正确。\n\n—— 图书馆抢座助手",
    )
