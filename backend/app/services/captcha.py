"""验证码识别服务，基于 ddddocr。

支持两类：
1. 图形验证码 —— ocr.classification(image_bytes)
2. 滑动验证码 —— slide.slide_match / slide_comparison 返回缺口 x 坐标，
   配合 human_track() 生成拟人轨迹
"""
from __future__ import annotations

import base64
import logging
import random
from typing import List, Optional, Tuple

from ..config import settings

logger = logging.getLogger(__name__)

_ocr = None
_slide = None
_import_failed = False


def _lazy():
    """ddddocr 首次导入较慢且会打印广告，按需加载。"""
    global _ocr, _slide, _import_failed
    if _import_failed:
        return None, None
    if _ocr is None:
        try:
            import ddddocr
            _ocr = ddddocr.DdddOcr(show_ad=False)
            _slide = ddddocr.DdddOcr(det=False, ocr=False, show_ad=False)
        except Exception as e:  # 未安装或加载失败
            logger.warning("ddddocr 加载失败: %s", e)
            _import_failed = True
            return None, None
    return _ocr, _slide


def decode_image(data: str) -> Optional[bytes]:
    """把 captcha.data 解成图片字节。支持 data URI 与纯 base64。"""
    if not data:
        return None
    if data.startswith("data:"):
        _, _, b64 = data.partition(",")
    else:
        b64 = data
    try:
        return base64.b64decode(b64 + "=" * (-len(b64) % 4))
    except Exception:
        return None


def solve_text(data: str) -> Optional[str]:
    """识别图形验证码，返回文字。失败返回 None。"""
    img = decode_image(data)
    if not img:
        return None
    ocr, _ = _lazy()
    if ocr is None:
        return None
    try:
        res = ocr.classification(img)
        return (res or "").strip() or None
    except Exception as e:
        logger.warning("图形验证码识别失败: %s", e)
        return None


def solve_slide(target_data: str, background_data: str,
                mode: str = "match") -> Optional[int]:
    """识别滑块缺口 x 坐标。

    mode="match"        小滑块单独一张 + 带坑位背景图
    mode="comparison"   带坑位原图 + 完整原图
    """
    t = decode_image(target_data)
    b = decode_image(background_data)
    if not t or not b:
        return None
    _, slide = _lazy()
    if slide is None:
        return None
    try:
        if mode == "comparison":
            res = slide.slide_comparison(t, b)
        else:
            res = slide.slide_match(t, b)
        if isinstance(res, dict):
            return int(res.get("x") or res.get("target_x") or 0)
        return int(res)
    except Exception as e:
        logger.warning("滑块识别失败: %s", e)
        return None


def human_track(distance: int, steps: Optional[int] = None) -> List[Tuple[int, int]]:
    """生成拟人滑动轨迹：ease-out 先快后慢 + Y 轴随机抖动。

    行为风控会识别匀速直线运动，必须模拟加速-减速与抖动。
    """
    if steps is None:
        steps = random.randint(24, 38)
    track: List[Tuple[int, int]] = []
    for i in range(steps):
        t = (i + 1) / steps
        # ease-out cubic
        x = distance * (1 - (1 - t) ** 3)
        y = random.randint(-2, 2)
        track.append((int(round(x)), y))
    # 末尾微调回正
    track.append((distance, 0))
    return track


def track_delays(track_len: int) -> List[float]:
    """每一步之间的停顿（秒）：不规则，带随机停顿。"""
    out = []
    for i in range(track_len):
        base = random.uniform(0.008, 0.028)
        # 中途偶发停顿
        if random.random() < 0.08:
            base += random.uniform(0.05, 0.16)
        out.append(base)
    return out


def available() -> bool:
    ocr, slide = _lazy()
    return ocr is not None


def max_retry() -> int:
    return settings.captcha_max_retry
