# -*- coding: utf-8 -*-
"""
断言引擎 — 接口自动化断言层

支持 11 种断言类型，兼容旧 YAML 格式，失败时汇总展示。
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from json.decoder import JSONDecodeError
from typing import Any, Dict, List, Optional, Tuple, Union

import requests
from jsonpath_ng import parse as jsonpath_parse
from jsonpath_ng.exceptions import JsonPathParserError
from jsonschema import Draft7Validator, ValidationError as SchemaValidationError

from common.recordlog import logs
from conf.setting import DIR_BASE

# ── 新断言类型名集合 ──
_NEW_ASSERT_TYPES = frozenset({
    "status_code", "eq", "not_eq", "contains",
    "exists", "type", "length_gt", "in", "regex",
    "response_time_lt", "json_schema", "db",
})
# 旧断言类型名（需要转换为新格式）
_OLD_ASSERT_TYPES = frozenset({"contains", "eq", "ne", "rv"})


# ═══════════════════════════════════════════════════════
#  数据结构
# ═══════════════════════════════════════════════════════

@dataclass
class AssertionFailure:
    """单条断言失败详情"""
    assertion_type: str
    jsonpath: str = ""
    expected: Any = None
    actual: Any = None
    message: str = ""


@dataclass
class AssertionContext:
    """断言执行上下文"""
    api_name: str = ""
    case_name: str = ""
    elapsed_ms: Optional[float] = None
    response_preview: str = ""


class AssertionSummaryError(AssertionError):
    """汇总所有断言失败并统一抛出"""

    def __init__(self, failures: List[AssertionFailure], context: AssertionContext):
        self.failures = failures
        self.context = context
        super().__init__(self._format())

    def _format(self) -> str:
        lines = []
        lines.append(f"\n{'=' * 60}")
        lines.append(f"  断言失败汇总 — 共 {len(self.failures)} 个失败")
        lines.append(f"{'=' * 60}")
        if self.context.api_name:
            lines.append(f"  接口: {self.context.api_name}")
        if self.context.case_name:
            lines.append(f"  用例: {self.context.case_name}")
        if self.context.elapsed_ms is not None:
            lines.append(f"  耗时: {self.context.elapsed_ms:.0f}ms")
        lines.append("")

        for i, f in enumerate(self.failures, 1):
            lines.append(f"  [{i}] {f.assertion_type}")
            if f.jsonpath:
                lines.append(f"      JSONPath: {f.jsonpath}")
            lines.append(f"      Expected: {_fmt_val(f.expected)}")
            lines.append(f"      Actual:   {_fmt_val(f.actual)}")
            if f.message:
                lines.append(f"      {f.message}")
            lines.append("")

        if self.context.response_preview:
            lines.append(f"  响应预览: {self.context.response_preview}")
        lines.append(f"{'=' * 60}")
        return "\n".join(lines)


def _fmt_val(v: Any) -> str:
    if isinstance(v, str):
        return f"'{v}'"
    return json.dumps(v, ensure_ascii=False, default=str)


# ═══════════════════════════════════════════════════════
#  JSONPath 解析工具
# ═══════════════════════════════════════════════════════

def _resolve_jsonpath(expr: str, data: Any) -> List[Any]:
    """解析 JSONPath 表达式，返回匹配值列表。找不到返回空列表。"""
    try:
        parsed = jsonpath_parse(expr)
        matches = parsed.find(data)
        return [m.value for m in matches]
    except JsonPathParserError as e:
        raise ValueError(f"JSONPath 表达式非法: '{expr}' — {e}")
    except Exception as e:
        raise ValueError(f"JSONPath 执行错误: '{expr}' — {e}")


# ═══════════════════════════════════════════════════════
#  旧格式 → 新格式转换
# ═══════════════════════════════════════════════════════

def _is_new_format(item: Dict) -> bool:
    """判断一个断言项是否已经是新格式。
    对 contains/eq 等新旧共享类型，检查子 key 是否带 $ 前缀来区分。
    """
    key = next(iter(item))
    if key not in _NEW_ASSERT_TYPES:
        return False
    # 新旧共享类型：contains / eq（ne 转为 not_eq）
    if key in _OLD_ASSERT_TYPES and key in _NEW_ASSERT_TYPES:
        value = item[key]
        if isinstance(value, dict):
            # 旧格式 key 不带 $ 前缀（如 status_code, msg），新格式带 $.xxx
            return any(k.startswith("$") for k in value)
    return True


def _is_old_format(item: Dict) -> bool:
    """判断一个断言项是否是旧格式"""
    key = next(iter(item))
    return key in _OLD_ASSERT_TYPES


def _convert_old_to_new(validation: List[Dict]) -> List[Dict]:
    """将旧的 validation 列表转换为新格式"""
    result: List[Dict] = []
    for item in validation:
        if _is_new_format(item):
            result.append(item)
            continue
        if not _is_old_format(item):
            # 未知格式，保持原样
            result.append(item)
            continue

        for old_type, value in item.items():
            if old_type == "contains":
                for field, expected in value.items():
                    if field == "status_code":
                        result.append({"status_code": expected})
                    else:
                        result.append({"contains": {f"$..{field}": expected}})
            elif old_type == "eq":
                for field, expected in value.items():
                    result.append({"eq": {f"$..{field}": expected}})
            elif old_type == "ne":
                for field, expected in value.items():
                    result.append({"not_eq": {f"$..{field}": expected}})
            elif old_type == "rv":
                for field, expected in value.items():
                    result.append({"eq": {f"$..{field}": expected}})
    return result


# ═══════════════════════════════════════════════════════
#  AssertionEngine — 核心断言引擎
# ═══════════════════════════════════════════════════════

class AssertionEngine:
    """断言引擎，支持 11 种断言类型，收集所有失败后统一抛出"""

    # JSON Schema 文件存放目录
    _SCHEMA_DIR = os.path.join(DIR_BASE, "data", "schema")

    def __init__(self, context: Optional[AssertionContext] = None):
        self._ctx = context or AssertionContext()
        self._failures: List[AssertionFailure] = []

    # ── 主入口 ──

    def assert_all(
        self,
        assertions: List[Dict],
        response_json: Optional[Any],
        status_code: Optional[int],
        response: Optional[requests.Response] = None,
    ) -> None:
        """
        执行所有断言，任何失败统一抛出 AssertionSummaryError。

        :param assertions: 断言规则列表（已转换为新格式）
        :param response_json: 解析后的响应 JSON（dict/list 或 None）
        :param status_code: HTTP 状态码
        :param response: 原始 requests.Response 对象
        """
        self._failures.clear()

        # 从 Response 提取额外数据
        if self._ctx.elapsed_ms is None and response is not None:
            self._ctx.elapsed_ms = response.elapsed.total_seconds() * 1000
        if not self._ctx.response_preview and response is not None:
            self._ctx.response_preview = self._build_preview(response)

        for item in assertions:
            first_key = next(iter(item))
            handler = self._DISPATCH.get(first_key)
            if handler:
                handler(self, item, response_json, status_code, response)
            else:
                self._failures.append(AssertionFailure(
                    assertion_type=first_key,
                    message=f"未知的断言类型: '{first_key}'"
                ))

        if self._failures:
            raise AssertionSummaryError(self._failures, self._ctx)
        logs.info("✓ 所有断言通过")

    # ── 断言方法 ──

    def _assert_status_code(self, item: Dict, _json: Any, actual_sc: int, _resp):
        expected = item["status_code"]
        if actual_sc != expected:
            self._failures.append(AssertionFailure(
                assertion_type="status_code",
                expected=expected,
                actual=actual_sc,
                message=f"HTTP 状态码不匹配",
            ))

    def _assert_eq(self, item: Dict, data: Any, _sc, _resp):
        self._handle_map_assert("eq", item["eq"], data, lambda exp, act: act == exp)

    def _assert_not_eq(self, item: Dict, data: Any, _sc, _resp):
        """not_eq：所有匹配值都不等于预期才通过"""
        for expr, expected in item["not_eq"].items():
            try:
                values = _resolve_jsonpath(expr, data)
            except ValueError as e:
                self._failures.append(AssertionFailure(
                    assertion_type="not_eq",
                    jsonpath=expr,
                    expected=f"!= {_fmt_val(expected)}",
                    actual="JSONPath 表达式非法",
                    message=str(e)
                ))
                continue

            if not values:
                self._failures.append(AssertionFailure(
                    assertion_type="not_eq",
                    jsonpath=expr,
                    expected=f"!= {_fmt_val(expected)}",
                    actual="字段不存在",
                    message="JSONPath 未匹配到任何字段"
                ))
                continue

            # not_eq 要求所有匹配值都不等于预期
            failed_values = [v for v in values if v == expected]
            if failed_values:
                self._failures.append(AssertionFailure(
                    assertion_type="not_eq",
                    jsonpath=expr,
                    expected=f"!= {_fmt_val(expected)}",
                    actual=failed_values if len(failed_values) > 1 else failed_values[0],
                    message=f"存在 {len(failed_values)} 个匹配值等于预期值"
                ))

    def _assert_contains(self, item: Dict, data: Any, _sc, _resp):
        self._handle_map_assert("contains", item["contains"], data,
                                lambda exp, act: str(exp) in str(act))

    def _assert_exists(self, item: Dict, data: Any, _sc, _resp):
        expressions = item["exists"]  # list of JSONPath strings
        if not isinstance(expressions, list):
            expressions = [expressions]
        for expr in expressions:
            try:
                values = _resolve_jsonpath(expr, data)
            except ValueError as e:
                self._failures.append(AssertionFailure(
                    assertion_type="exists", jsonpath=expr, message=str(e)
                ))
                continue
            if not values:
                self._failures.append(AssertionFailure(
                    assertion_type="exists", jsonpath=expr,
                    expected="字段存在", actual="字段不存在",
                    message=f"字段不存在: {expr}"
                ))

    def _assert_type(self, item: Dict, data: Any, _sc, _resp):
        type_map = {
            "str": str, "int": int, "float": float,
            "bool": bool, "list": list, "dict": dict, "none": type(None),
        }
        for expr, expected_type in item["type"].items():
            try:
                values = _resolve_jsonpath(expr, data)
            except ValueError as e:
                self._failures.append(AssertionFailure(
                    assertion_type="type", jsonpath=expr, message=str(e)
                ))
                continue
            if not values:
                self._failures.append(AssertionFailure(
                    assertion_type="type", jsonpath=expr,
                    expected=f"类型为 {expected_type}", actual="字段不存在",
                ))
                continue
            py_type = type_map.get(expected_type)
            if py_type is None:
                self._failures.append(AssertionFailure(
                    assertion_type="type", jsonpath=expr,
                    message=f"未知类型名: '{expected_type}'，支持: {list(type_map)}"
                ))
                continue
            actual_value = values[0]
            if py_type is bool:
                ok = isinstance(actual_value, bool)
            else:
                ok = isinstance(actual_value, py_type) and not isinstance(actual_value, bool)
            if not ok:
                self._failures.append(AssertionFailure(
                    assertion_type="type", jsonpath=expr,
                    expected=expected_type,
                    actual=type(actual_value).__name__,
                    message=f"类型不匹配: 期望 {expected_type}，实际 {type(actual_value).__name__}"
                ))

    def _assert_length_gt(self, item: Dict, data: Any, _sc, _resp):
        for expr, threshold in item["length_gt"].items():
            try:
                values = _resolve_jsonpath(expr, data)
            except ValueError as e:
                self._failures.append(AssertionFailure(
                    assertion_type="length_gt", jsonpath=expr, message=str(e)
                ))
                continue
            if not values:
                self._failures.append(AssertionFailure(
                    assertion_type="length_gt", jsonpath=expr,
                    expected=f"长度 > {threshold}", actual="字段不存在",
                ))
                continue
            actual = values[0]
            try:
                actual_len = len(actual)
            except TypeError:
                self._failures.append(AssertionFailure(
                    assertion_type="length_gt", jsonpath=expr,
                    expected=f"长度 > {threshold}",
                    actual=f"值无长度属性 (type={type(actual).__name__})",
                ))
                continue
            if not actual_len > threshold:
                self._failures.append(AssertionFailure(
                    assertion_type="length_gt", jsonpath=expr,
                    expected=f"> {threshold}", actual=f"{actual_len}",
                    message=f"长度不满足: {actual_len} <= {threshold}"
                ))

    def _assert_in(self, item: Dict, data: Any, _sc, _resp):
        for expr, allowed in item["in"].items():
            try:
                values = _resolve_jsonpath(expr, data)
            except ValueError as e:
                self._failures.append(AssertionFailure(
                    assertion_type="in", jsonpath=expr, message=str(e)
                ))
                continue
            if not values:
                self._failures.append(AssertionFailure(
                    assertion_type="in", jsonpath=expr,
                    expected=f"在 {allowed} 中", actual="字段不存在",
                ))
                continue
            actual = values[0]
            if actual not in allowed:
                self._failures.append(AssertionFailure(
                    assertion_type="in", jsonpath=expr,
                    expected=allowed, actual=actual,
                    message=f"值不在允许范围内"
                ))

    def _assert_regex(self, item: Dict, data: Any, _sc, _resp):
        for expr, pattern in item["regex"].items():
            try:
                values = _resolve_jsonpath(expr, data)
            except ValueError as e:
                self._failures.append(AssertionFailure(
                    assertion_type="regex", jsonpath=expr, message=str(e)
                ))
                continue
            if not values:
                self._failures.append(AssertionFailure(
                    assertion_type="regex", jsonpath=expr,
                    expected=f"匹配 /{pattern}/", actual="字段不存在",
                ))
                continue
            actual = values[0]
            if not isinstance(actual, str):
                actual = str(actual)
            if not re.search(pattern, actual):
                self._failures.append(AssertionFailure(
                    assertion_type="regex", jsonpath=expr,
                    expected=f"匹配 /{pattern}/", actual=actual,
                    message=f"不匹配正则: /{pattern}/"
                ))

    def _assert_response_time_lt(self, item: Dict, _json, _sc, _resp):
        threshold = item["response_time_lt"]
        elapsed = self._ctx.elapsed_ms
        if elapsed is None:
            self._failures.append(AssertionFailure(
                assertion_type="response_time_lt",
                expected=f"< {threshold}ms",
                actual="未记录耗时",
                message="响应耗时数据不可用（elapsed_ms 未传入）"
            ))
        elif elapsed >= threshold:
            self._failures.append(AssertionFailure(
                assertion_type="response_time_lt",
                expected=f"< {threshold}ms",
                actual=f"{elapsed:.0f}ms",
                message=f"响应超时: {elapsed:.0f}ms >= {threshold}ms"
            ))

    def _assert_json_schema(self, item: Dict, data: Any, _sc, _resp):
        schema_file = item["json_schema"]
        schema_path = os.path.join(self._SCHEMA_DIR, schema_file)
        if not os.path.isfile(schema_path):
            self._failures.append(AssertionFailure(
                assertion_type="json_schema",
                expected=schema_file,
                actual=f"文件不存在: {schema_path}",
            ))
            return
        try:
            with open(schema_path, "r", encoding="utf-8") as f:
                schema = json.load(f)
        except Exception as e:
            self._failures.append(AssertionFailure(
                assertion_type="json_schema",
                expected=schema_file,
                actual=str(e),
                message=f"读取 Schema 文件失败: {e}"
            ))
            return
        try:
            validator = Draft7Validator(schema)
            errors = sorted(validator.iter_errors(data), key=lambda e: e.path)
            if errors:
                for err in errors:
                    path = " → ".join([str(p) for p in err.absolute_path]) or "$"
                    self._failures.append(AssertionFailure(
                        assertion_type="json_schema",
                        jsonpath=path,
                        expected=schema_file,
                        actual=err.message,
                        message=err.message,
                    ))
        except Exception as e:
            self._failures.append(AssertionFailure(
                assertion_type="json_schema",
                expected=schema_file,
                actual=str(e),
                message=f"Schema 校验异常: {e}"
            ))

    def _assert_db(self, item: Dict, _json, _sc, _resp):
        # 保留占位——数据库断言需 connection.py 配合
        self._failures.append(AssertionFailure(
            assertion_type="db",
            message="数据库断言暂未实现，请使用旧 Assertions.assert_mysql_data()"
        ))

    # ── 辅助 ──

    def _handle_map_assert(self, atype: str, mapping: Dict, data: Any, check):
        """处理 {jsonpath: expected} 格式的断言"""
        for expr, expected in mapping.items():
            try:
                values = _resolve_jsonpath(expr, data)
            except ValueError as e:
                self._failures.append(AssertionFailure(
                    assertion_type=atype, jsonpath=expr, message=str(e)
                ))
                continue
            if not values:
                self._failures.append(AssertionFailure(
                    assertion_type=atype, jsonpath=expr,
                    expected=expected, actual="字段不存在",
                ))
                continue
            # 多值匹配：任意一个通过即可（兼容 $.. 递归搜索）
            passed = any(check(expected, v) for v in values)
            if not passed:
                self._failures.append(AssertionFailure(
                    assertion_type=atype, jsonpath=expr,
                    expected=expected,
                    actual=values if len(values) > 1 else values[0],
                ))

    def _build_preview(self, response: requests.Response) -> str:
        try:
            text = response.text or ""
            if len(text) > 500:
                return text[:500] + "... [截断]"
            return text
        except Exception:
            return ""

    # ── dispatch 表 ──

    _DISPATCH = {
        "status_code": _assert_status_code,
        "eq": _assert_eq,
        "not_eq": _assert_not_eq,
        "contains": _assert_contains,
        "exists": _assert_exists,
        "type": _assert_type,
        "length_gt": _assert_length_gt,
        "in": _assert_in,
        "regex": _assert_regex,
        "response_time_lt": _assert_response_time_lt,
        "json_schema": _assert_json_schema,
        "db": _assert_db,
    }


# ═══════════════════════════════════════════════════════
#  Assertions — 旧兼容入口
# ═══════════════════════════════════════════════════════

class Assertions:
    """断言类 — 保持旧调用方式兼容，内部委托 AssertionEngine"""

    def assert_result(
        self,
        expected: List[Dict],
        response_json: Optional[Any],
        status_code: Optional[int],
        response: Optional[requests.Response] = None,
        elapsed_ms: Optional[float] = None,
        api_name: Optional[str] = None,
        case_name: Optional[str] = None,
    ) -> None:
        """
        执行断言。支持旧 3 参数调用和新的扩展调用。

        :param expected: 断言规则列表（支持新旧混合格式）
        :param response_json: 解析后的响应 JSON
        :param status_code: HTTP 状态码
        :param response: 原始 requests.Response 对象（新）
        :param elapsed_ms: 响应耗时毫秒（新）
        :param api_name: 接口名称（新）
        :param case_name: 用例名称（新）
        """
        # 旧格式转换
        assertions = _convert_old_to_new(expected)

        # 构建上下文
        ctx = AssertionContext(
            api_name=api_name or "",
            case_name=case_name or "",
            elapsed_ms=elapsed_ms,
        )

        engine = AssertionEngine(ctx)
        engine.assert_all(assertions, response_json, status_code, response)
