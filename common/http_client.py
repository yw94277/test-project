# -*- coding: utf-8 -*-
"""
统一 HTTP 请求客户端

特性：
  - requests.Session 复用（连接池）
  - 请求/响应日志（含方法、URL、headers、参数、耗时）
  - 敏感字段脱敏（token / password / cookie 等）
  - 响应 body 日志截断
  - 统一异常封装（Timeout / Connection / 通用）
"""

import copy
import json
import re
import time
from json.decoder import JSONDecodeError
from typing import Any, Dict, List, Optional, Union

import requests
import urllib3
from urllib3.exceptions import InsecureRequestWarning

from common.recordlog import logs
from conf.setting import MAX_BODY_LOG_LENGTH, REQUEST_TIMEOUT, SENSITIVE_KEYS


# ── 敏感字段脱敏 ──

def _is_sensitive_key(key: str) -> bool:
    """判断 key 是否包含敏感字段名（不区分大小写）"""
    key_lower = key.lower().replace("-", "").replace("_", "")
    return any(s in key_lower for s in SENSITIVE_KEYS)


def _mask_value(value: Any, is_sensitive: bool = False) -> Any:
    """递归脱敏：敏感 key 的 value 替换为 ***"""
    if is_sensitive:
        if isinstance(value, (dict, list)):
            return "***"  # 敏感字段整体脱敏，不展开
        return "***"

    if isinstance(value, dict):
        return {k: _mask_value(v, _is_sensitive_key(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [_mask_value(item) for item in value]
    return value


def _mask_headers(headers: Optional[Dict[str, str]]) -> str:
    """格式化 headers 并脱敏"""
    if not headers:
        return "-- (无)"
    masked = {}
    for k, v in headers.items():
        masked[k] = "***" if _is_sensitive_key(k) else v
    return json.dumps(masked, ensure_ascii=False)


def _mask_cookies(cookies: Any) -> str:
    """格式化 cookies 并脱敏"""
    if not cookies:
        return "-- (无)"
    if isinstance(cookies, dict):
        masked = {}
        for k, v in cookies.items():
            masked[k] = "***" if _is_sensitive_key(k) else v
        return json.dumps(masked, ensure_ascii=False)
    return str(cookies)


# ── 响应 body 截断 ──

def _truncate_body(body: Optional[str]) -> str:
    """截断过长的响应 body，仅影响日志输出"""
    if body is None:
        return "-- (无)"
    if len(body) > MAX_BODY_LOG_LENGTH:
        return body[:MAX_BODY_LOG_LENGTH] + f"\n... [截断，原长度 {len(body)} 字符]"
    return body


def _safe_parse_json(text: str) -> Any:
    """尝试将字符串解析为 JSON，失败返回原字符串"""
    try:
        return json.loads(text)
    except (JSONDecodeError, ValueError):
        return text


def _format_body_for_log(body: Optional[str]) -> str:
    """格式化并脱敏响应 body"""
    if body is None:
        return "-- (无)"
    truncated = _truncate_body(body)
    parsed = _safe_parse_json(truncated)
    if isinstance(parsed, (dict, list)):
        masked = _mask_value(parsed)
        return json.dumps(masked, ensure_ascii=False, indent=2)
    return truncated


# ── 自定义异常 ──

class HttpClientError(Exception):
    """HTTP 请求异常基类"""

    def __init__(self, message: str, method: str = "", url: str = "",
                 timeout: int = 0, original_exception: Optional[Exception] = None):
        self.method = method
        self.url = url
        self.timeout = timeout
        self.original_exception = original_exception
        super().__init__(message)


class HttpClientTimeoutError(HttpClientError):
    """请求超时异常"""
    pass


class HttpClientConnectionError(HttpClientError):
    """连接异常"""
    pass


def _build_error_message(method: str, url: str, timeout: int, exc: Exception) -> str:
    """构建统一异常消息"""
    return (
        f"HTTP 请求失败\n"
        f"  Method:  {method}\n"
        f"  URL:     {url}\n"
        f"  Timeout: {timeout}s\n"
        f"  原因:    {exc}"
    )


# ── HttpClient ──

class HttpClient:
    """统一 HTTP 客户端，基于 requests.Session"""

    def __init__(self, default_timeout: int = None):
        """
        :param default_timeout: 默认请求超时（秒），不传则使用 REQUEST_TIMEOUT
        """
        self._session: requests.Session = requests.Session()
        self._default_timeout: int = default_timeout if default_timeout is not None else REQUEST_TIMEOUT

    # ── 公开接口 ──

    def request(
        self,
        method: str,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Union[Dict[str, Any], str]] = None,
        json: Optional[Dict[str, Any]] = None,
        cookies: Optional[Dict[str, str]] = None,
        files: Optional[Dict[str, Any]] = None,
        timeout: Optional[int] = None,
        verify: bool = False,
        **kwargs: Any,
    ) -> requests.Response:
        """
        发送 HTTP 请求。

        :param method: HTTP 方法（GET/POST/PUT/DELETE/PATCH/HEAD/OPTIONS）
        :param url: 请求地址
        :param headers: 请求头
        :param params: URL 查询参数
        :param data: 表单/文本请求体
        :param json: JSON 请求体
        :param cookies: Cookie 字典
        :param files: 上传文件
        :param timeout: 超时时间（秒），默认使用实例 default_timeout
        :param verify: SSL 证书校验，默认 False
        :param kwargs: 其他 requests 支持的参数
        :return: requests.Response 对象
        :raises HttpClientTimeoutError: 请求超时
        :raises HttpClientConnectionError: 连接失败
        :raises HttpClientError: 其他请求异常
        """
        timeout = timeout if timeout is not None else self._default_timeout

        # ── 请求前日志 ──
        self._log_request(method, url, headers, params, data, json, cookies, timeout)

        # ── 执行请求 ──
        start_time = time.time()
        try:
            urllib3.disable_warnings(InsecureRequestWarning)
            response = self._session.request(
                method=method,
                url=url,
                headers=headers,
                params=params,
                data=data,
                json=json,
                cookies=cookies,
                files=files,
                timeout=timeout,
                verify=verify,
                **kwargs,
            )
            elapsed_ms = round((time.time() - start_time) * 1000)

        except requests.Timeout as e:
            msg = _build_error_message(method, url, timeout, e)
            logs.error(msg)
            raise HttpClientTimeoutError(msg, method=method, url=url,
                                         timeout=timeout, original_exception=e) from e
        except requests.ConnectionError as e:
            msg = _build_error_message(method, url, timeout, e)
            logs.error(msg)
            raise HttpClientConnectionError(msg, method=method, url=url,
                                            timeout=timeout, original_exception=e) from e
        except requests.RequestException as e:
            msg = _build_error_message(method, url, timeout, e)
            logs.error(msg)
            raise HttpClientError(msg, method=method, url=url,
                                  timeout=timeout, original_exception=e) from e

        # ── 响应后日志 ──
        self._log_response(method, url, response, elapsed_ms)

        return response

    # ── 便捷方法 ──

    def get(self, url: str, **kwargs) -> requests.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> requests.Response:
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs) -> requests.Response:
        return self.request("PUT", url, **kwargs)

    def delete(self, url: str, **kwargs) -> requests.Response:
        return self.request("DELETE", url, **kwargs)

    def patch(self, url: str, **kwargs) -> requests.Response:
        return self.request("PATCH", url, **kwargs)

    def head(self, url: str, **kwargs) -> requests.Response:
        return self.request("HEAD", url, **kwargs)

    def options(self, url: str, **kwargs) -> requests.Response:
        return self.request("OPTIONS", url, **kwargs)

    # ── 会话管理 ──

    def reset(self) -> None:
        """清除 Session 中的 cookies / headers / auth，避免跨用例数据串扰"""
        self._session.cookies.clear()
        self._session.headers.clear()
        # 重建 Session 确保彻底清理
        self._session.close()
        self._session = requests.Session()

    def close(self) -> None:
        """关闭 Session，释放连接资源"""
        self._session.close()

    # ── 内部日志方法 ──

    @staticmethod
    def _log_request(
        method: str,
        url: str,
        headers: Optional[Dict],
        params: Optional[Dict],
        data: Any,
        json_data: Optional[Dict],
        cookies: Any,
        timeout: int,
    ) -> None:
        """记录请求前日志（含脱敏）"""
        masked_params = json.dumps(_mask_value(params), ensure_ascii=False) if params else "-- (无)"
        masked_data = json.dumps(_mask_value(data), ensure_ascii=False) if data else "-- (无)"
        masked_json = json.dumps(_mask_value(json_data), ensure_ascii=False) if json_data else "-- (无)"

        log_msg = (
            f">>> {method} {url}\n"
            f"    Headers: {_mask_headers(headers)}\n"
            f"    Params:  {masked_params}\n"
            f"    Data:    {masked_data}\n"
            f"    JSON:    {masked_json}\n"
            f"    Cookies: {_mask_cookies(cookies)}\n"
            f"    Timeout: {timeout}s"
        )
        logs.info(log_msg)

    @staticmethod
    def _log_response(
        method: str,
        url: str,
        response: requests.Response,
        elapsed_ms: int,
    ) -> None:
        """记录响应后日志（含脱敏 + 截断）"""
        status = f"{response.status_code} {response.reason}" if response.reason else str(response.status_code)
        masked_resp_headers = _mask_headers(dict(response.headers))
        body_text = response.text if response.text else None
        masked_body = _format_body_for_log(body_text)

        log_msg = (
            f"<<< {method} {url}\n"
            f"    Status:  {status}\n"
            f"    Elapsed: {elapsed_ms}ms\n"
            f"    Headers: {masked_resp_headers}\n"
            f"    Body:    {masked_body}"
        )
        logs.info(log_msg)
