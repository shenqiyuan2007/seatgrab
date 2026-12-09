"""我去图书馆 (traceint.com) GraphQL 客户端。

已验证的事实：
- 端点 POST /index.php/graphql/，body {"query","variables"}
- 认证靠 Cookie（其中 Authorization 字段是 JWT）
- 必需头：Content-Type / Cookie / User-Agent / X-Requested-With
- 抢座 mutation 官方拼写是 reserueSeat（少一个 e）
- seatKey 格式 "y,x"（y 在前）
- 可抢座位：type==1 && status==true && seat_status==0
- 服务端返回 code==1000 表示需要验证码
"""
from __future__ import annotations

import email.utils
import time
from typing import Any, Dict, List, Optional

import httpx

from ..config import settings

# ---------------------------------------------------------------- GraphQL 语句

Q_CURRENT_USER = """query getCurrentUser {
  userAuth { currentUser {
    user_id user_nick user_mobile user_sex user_sch_id user_sch
    user_last_login user_adate user_student_no user_student_name area_name
    user_deny { deny_deadline deny_reason }
    sch { sch_id sch_name isShowCommon }
  } }
}"""

Q_RESERVE = """query reserve {
  userAuth { reserve { reserve { status } } }
}"""

Q_LIB_LIST = """query list {
  userAuth { reserve { libs(libType: -1) {
    lib_id lib_floor is_open lib_name lib_type lib_group_id
    lib_rt { seats_total seats_used seats_booking seats_has
             reserve_ttl open_time open_time_str close_time_str advance_booking }
  } } }
}"""

Q_LIB_LAYOUT = """query libLayout($libId: Int, $libType: Int) {
  userAuth { reserve { libs(libType: $libType, libId: $libId) {
    lib_id is_open lib_floor lib_name lib_type
    lib_layout {
      seats_total seats_booking seats_used max_x max_y
      seats { x y key type name seat_status status }
    }
  } } }
}"""

Q_SEAT_STATUS = """query seatStatus($libId: Int!, $seatName: String!) {
  userAuth { reserve { seatStatus(libId: $libId, seatName: $seatName) } }
}"""

M_RESERVE_SEAT = """mutation reserueSeat($libId: Int!, $seatKey: String!, $captchaCode: String, $captcha: String!) {
  userAuth { reserve {
    reserueSeat(libId: $libId, seatKey: $seatKey,
                captchaCode: $captchaCode, captcha: $captcha)
  } }
}"""

M_CANCEL = """mutation reserveCancle($sToken: String!) {
  userAuth { reserve { reserveCancle(sToken: $sToken) } }
}"""

M_SET_OFTEN_SEAT = """mutation recordSettingSeat($libId: String!, $seatKey: String!) {
  userAuth { record { recordSettingSeat(libId: $libId, seatKey: $seatKey) } }
}"""

# 验证码来源（prereserve 命名空间，实测可能受版本校验限制）
Q_CAPTCHA = """query getStep0 {
  userAuth { prereserve { getNum captcha { code data } } }
}"""

# ---------------------------------------------------------------- 异常


class TraceintError(Exception):
    """服务端业务错误。"""

    def __init__(self, code: Any, msg: str):
        super().__init__(f"{msg} (code={code})")
        self.code = code
        self.msg = msg

    @property
    def need_captcha(self) -> bool:
        return self.code == 1000

    @property
    def is_version_blocked(self) -> bool:
        return "版本太旧" in self.msg


class NetworkError(Exception):
    """网络层错误。"""


# ---------------------------------------------------------------- 客户端


class TraceintClient:
    """单个用户的 traceint 会话。"""

    def __init__(self, cookie: str, user_agent: str, endpoint: Optional[str] = None,
                 timeout: float = 15.0):
        self.endpoint = endpoint or settings.traceint_api
        self.cookie = cookie
        self.user_agent = user_agent
        self.timeout = timeout
        self.clock_offset = 0.0
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> "TraceintClient":
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
            follow_redirects=False,
        )
        return self

    async def __aexit__(self, *exc) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    # ---- 底层

    async def gql(self, query: str, variables: Optional[Dict] = None,
                  retries: int = 2) -> Dict:
        if self._client is None:
            raise RuntimeError("client 未初始化，请用 async with")

        body = {"query": query, "variables": variables or {}}
        headers = {
            "Content-Type": "application/json",
            "Cookie": self.cookie,
            "User-Agent": self.user_agent,
            "X-Requested-With": "com.tencent.mm",
            "Accept": "application/json",
        }

        last: Optional[Exception] = None
        for attempt in range(retries + 1):
            try:
                resp = await self._client.post(self.endpoint, json=body, headers=headers)
                self._sync_clock(resp.headers.get("date"))
                data = resp.json()
                if data.get("errors"):
                    e = data["errors"][0]
                    raise TraceintError(e.get("code"), e.get("msg", "未知错误"))
                return data.get("data") or {}
            except TraceintError:
                raise
            except (httpx.HTTPError, ValueError) as ex:
                last = ex
                if attempt < retries:
                    import asyncio
                    await asyncio.sleep(0.4 * (attempt + 1))
        raise NetworkError(f"请求失败: {last}")

    def _sync_clock(self, date_hdr: Optional[str]) -> None:
        if not date_hdr:
            return
        try:
            srv = email.utils.parsedate_to_datetime(date_hdr).timestamp()
            self.clock_offset = srv - time.time()
        except Exception:
            pass

    def now(self) -> float:
        """服务器时间（Unix 秒）。"""
        return time.time() + self.clock_offset

    # ---- 业务封装

    async def current_user(self) -> Dict:
        d = await self.gql(Q_CURRENT_USER)
        return d["userAuth"]["currentUser"]

    async def my_reserve(self) -> Optional[Dict]:
        d = await self.gql(Q_RESERVE)
        return d["userAuth"]["reserve"]["reserve"]

    async def lib_list(self) -> List[Dict]:
        d = await self.gql(Q_LIB_LIST)
        return d["userAuth"]["reserve"]["libs"]

    async def layout(self, lib_id: int) -> Optional[Dict]:
        d = await self.gql(Q_LIB_LAYOUT, {"libId": lib_id, "libType": 0})
        libs = d["userAuth"]["reserve"]["libs"]
        return libs[0] if libs else None

    async def seat_status(self, lib_id: int, seat_name: str) -> Any:
        d = await self.gql(Q_SEAT_STATUS, {"libId": lib_id, "seatName": seat_name})
        return d["userAuth"]["reserve"]["seatStatus"]

    async def reserve_seat(self, lib_id: int, seat_key: str,
                           captcha: str = "", captcha_code: str = "") -> Any:
        d = await self.gql(M_RESERVE_SEAT, {
            "libId": lib_id,
            "seatKey": seat_key,
            "captchaCode": captcha_code,
            "captcha": captcha,
        })
        return d["userAuth"]["reserve"]["reserueSeat"]

    async def cancel(self, s_token: str) -> Any:
        d = await self.gql(M_CANCEL, {"sToken": s_token})
        return d["userAuth"]["reserve"]["reserveCancle"]

    async def fetch_captcha(self) -> Optional[Dict]:
        """获取验证码 {code, data}。可能因版本校验失败。"""
        try:
            d = await self.gql(Q_CAPTCHA)
            return d["userAuth"]["prereserve"]["captcha"]
        except TraceintError as e:
            if e.is_version_blocked:
                return None
            raise


# ---------------------------------------------------------------- 工具函数


def free_seats(lib: Dict) -> List[Dict]:
    """可抢座位：type==1（真座位）且 status==true 且 seat_status==0（空闲）。"""
    lay = lib.get("lib_layout") or {}
    out = []
    for s in lay.get("seats", []):
        if s.get("type") == 1 and s.get("status") and s.get("seat_status") == 0:
            out.append(s)
    return out


def parse_cookie_expire(cookie: str) -> Dict[str, Optional[float]]:
    """从 Cookie 里解析 JWT 载荷中的 expireAt。"""
    import base64
    import json
    import re

    out: Dict[str, Optional[float]] = {"jwt_expire_at": None}
    m = re.search(r"Authorization=([^;]+)", cookie)
    if not m:
        return out
    try:
        payload = m.group(1).split(".")[1]
        payload += "=" * (-len(payload) % 4)
        d = json.loads(base64.urlsafe_b64decode(payload))
        if "expireAt" in d:
            out["jwt_expire_at"] = float(d["expireAt"])
    except Exception:
        pass
    return out
