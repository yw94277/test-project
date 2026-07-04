# -*- coding: utf-8 -*-
"""
Allure 报告附件工具

封装 Allure 附件操作：JSON / Text / Response / Request，含脱敏和截断。
脱敏逻辑复用 common.http_client 中的私有函数，确保与请求日志保持一致。
"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

import allure
import requests

# 同包导入脱敏函数（私有函数，注释说明用途）
# _is_sensitive_key: 判断 key 是否包含敏感字段名
# _mask_value:      递归脱敏 dict/list 中的敏感值
from common.http_client import _is_sensitive_key, _mask_value
from common.recordlog import logs

# ── 常量 ──
_MAX_BODY_LENGTH = 3000  # 附件 body 截断长度


# ═══════════════════════════════════════════════════
#  内部工具
# ═══════════════════════════════════════════════════

def _mask_headers_dict(headers: Optional[Dict]) -> Dict:
    """脱敏 headers，返回 dict（供 JSON 附件使用，不转字符串）"""
    if not headers:
        return {}
    return {k: "***" if _is_sensitive_key(k) else v for k, v in headers.items()}


def _mask_cookies_dict(cookies: Optional[Any]) -> Any:
    """脱敏 cookies，返回 dict 或字符串"""
    if not cookies:
        return {}
    if isinstance(cookies, dict):
        return {k: "***" if _is_sensitive_key(k) else v for k, v in cookies.items()}
    return str(cookies)


def _truncate_text(text: str, max_length: int = _MAX_BODY_LENGTH) -> str:
    if len(text) > max_length:
        return text[:max_length] + f"\n... [截断，原长度 {len(text)} 字符]"
    return text


def _safe_serialize(data: Any) -> str:
    """安全序列化：优先 JSON，失败则降级为 str"""
    try:
        return json.dumps(data, ensure_ascii=False, indent=2)
    except (TypeError, ValueError):
        return str(data)


def _try_parse_json(text: str) -> Any:
    """尝试解析 JSON 字符串，失败返回 None"""
    try:
        return json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return None


# ═══════════════════════════════════════════════════
#  公开方法
# ═══════════════════════════════════════════════════

def attach_json(name: str, data: Any) -> None:
    """
    附加 JSON 数据到 Allure 报告。

    :param name: 附件名称
    :param data: 要附加的数据（dict/list 等），无法序列化时自动转 str
    """
    try:
        serialized = json.dumps(data, ensure_ascii=False, indent=2)
        allure.attach(serialized, name, allure.attachment_type.JSON)
    except (TypeError, ValueError):
        allure.attach(str(data), name, allure.attachment_type.TEXT)


def attach_text(name: str, text: str, max_length: int = None) -> None:
    """
    附加文本到 Allure 报告。超长自动截断。

    :param name: 附件名称
    :param text: 文本内容
    :param max_length: 最大长度，默认 3000
    """
    max_len = max_length if max_length is not None else _MAX_BODY_LENGTH
    truncated = _truncate_text(str(text), max_len)
    allure.attach(truncated, name, allure.attachment_type.TEXT)


def attach_response(response: requests.Response) -> None:
    """
    附加响应信息到 Allure 报告。

    生成两个附件：
      - response_summary：status_code / elapsed_ms / headers（脱敏）
      - response_body：JSON 响应用 JSON 附件，非 JSON 用 TEXT 附件

    :param response: requests.Response 对象
    """
    # ── response_summary ──
    elapsed_ms = int(response.elapsed.total_seconds() * 1000)
    summary = {
        "status_code": response.status_code,
        "elapsed_ms": elapsed_ms,
        "headers": _mask_headers_dict(dict(response.headers)),
    }
    allure.attach(
        _safe_serialize(summary), "response_summary",
        allure.attachment_type.JSON,
    )

    # ── response_body ──
    try:
        body_text = response.text or ""
    except Exception:
        allure.attach("(无法读取响应体)", "response_body", allure.attachment_type.TEXT)
        return

    truncated = _truncate_text(body_text)
    parsed = _try_parse_json(truncated)

    if parsed is not None:
        # JSON 响应 → 脱敏后作为 JSON 附件
        masked = _mask_value(parsed)
        serialized = json.dumps(masked, ensure_ascii=False, indent=2)
        allure.attach(serialized, "response_body", allure.attachment_type.JSON)
    else:
        # 非 JSON → TEXT 附件
        allure.attach(truncated, "response_body", allure.attachment_type.TEXT)


def attach_request(
    name: str,
    method: str,
    url: str,
    headers: Optional[Dict[str, str]] = None,
    params: Optional[Dict[str, Any]] = None,
    data: Optional[Any] = None,
    json_data: Optional[Dict[str, Any]] = None,
    cookies: Optional[Dict[str, str]] = None,
) -> None:
    """
    附加请求信息到 Allure 报告。

    :param name: 附件名称
    :param method: HTTP 方法
    :param url: 请求地址
    :param headers: 请求头（自动脱敏）
    :param params: URL 查询参数
    :param data: 表单/文本请求体
    :param json_data: JSON 请求体
    :param cookies: Cookie（自动脱敏）
    """
    request_info = {
        "method": method,
        "url": url,
        "headers": _mask_headers_dict(headers) if headers else None,
        "params": _mask_value(params) if params else None,
        "data": _mask_value(data) if data else None,
        "json": _mask_value(json_data) if json_data else None,
        "cookies": _mask_cookies_dict(cookies) if cookies else None,
    }
    # 移除 None 字段
    request_info = {k: v for k, v in request_info.items() if v is not None}
    serialized = _safe_serialize(request_info)
    allure.attach(serialized, name, allure.attachment_type.JSON)
