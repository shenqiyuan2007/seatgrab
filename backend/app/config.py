"""全局配置，从环境变量读取。"""
from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # 端口
    web_port: int = 8080
    backend_port: int = 8000

    # 安全
    jwt_secret: str = "change-me"
    jwt_expire_hours: int = 168
    admin_username: str = "admin"
    admin_password: str = "change-me-admin"
    invite_codes: str = ""

    # 数据库
    db_path: str = "/data/seatgrab.db"

    # traceint
    traceint_api: str = "https://wechat.v2.traceint.com/index.php/graphql/"

    # 引擎限流
    global_qps: int = 20
    max_concurrent_tasks: int = 10
    min_poll_interval_ms: int = 200

    # 凭证
    cred_warn_minutes: int = 15
    cred_check_interval: int = 900

    # 邮件
    smtp_host: str = "smtp.163.com"
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_from_name: str = "图书馆抢座助手"
    smtp_use_ssl: bool = True

    # 采集器
    collector_token: str = "change-me-collector-token"

    # 验证码
    captcha_max_retry: int = 3

    @property
    def invite_code_list(self) -> List[str]:
        return [c.strip() for c in self.invite_codes.split(",") if c.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
