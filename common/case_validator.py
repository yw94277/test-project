# -*- coding: utf-8 -*-
"""
YAML 用例格式校验器

在执行接口请求前，校验 YAML 用例的结构是否合法。
如果缺少 baseInfo、testCase、api_name、url、method、case_name、validation
等关键字段，提前报出清晰错误。
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from jsonschema import Draft7Validator, ValidationError

from common.case_schema import TESTCASE_FILE_SCHEMA
from common.recordlog import logs


# ── 校验错误信息中文映射 ──
_FIELD_LABELS: Dict[str, str] = {
    "baseInfo": "baseInfo（接口基础信息）",
    "api_name": "api_name（接口名称）",
    "url": "url（接口路径）",
    "method": "method（HTTP 请求方法）",
    "header": "header（请求头）",
    "testCase": "testCase（测试用例列表）",
    "case_name": "case_name（用例名称）",
    "validation": "validation（断言列表）",
}

# jsonschema 错误信息中文翻译
_ERROR_MSG_MAP: Dict[str, str] = {
    "is a required property": "是必填字段，但当前缺失",
    "is not of type": "类型不正确",
    "is too short": "值不能为空",
    "is not of type 'string'": "必须是字符串类型",
    "is not of type 'object'": "必须是对象类型（键值对）",
    "is not of type 'array'": "必须是数组类型（列表）",
    "should be non-empty": "不能为空",
}


def _translate_field(path_str: str) -> str:
    """将 jsonschema 的 JSON 路径转换为可读的中文路径，
    根据上下文区分「场景组」和「用例」。
    """
    parts = path_str.lstrip("$.").split(".")
    readable_parts = []
    prev_key = None
    for p in parts:
        if p.startswith("[") and p.endswith("]"):
            idx = p[1:-1]
            label = f"第 {int(idx) + 1} 个用例" if prev_key == "testCase" else f"第 {int(idx) + 1} 个场景组"
            readable_parts.append(label)
        else:
            readable_parts.append(_FIELD_LABELS.get(p, p))
            prev_key = p  # 更新上下文：记录字段名，用于判断后续索引的层级
    return " → ".join(readable_parts)


def _format_error(error: ValidationError, file_path: str) -> str:
    """将单个 jsonschema 校验错误格式化为可读的错误信息"""
    # 解析路径
    raw_path = ".".join([str(p) for p in error.absolute_path])
    if not raw_path:
        raw_path = "$"

    # 构建 JSON pointer 格式路径用于纯数字索引
    path_parts = []
    for p in error.absolute_path:
        if isinstance(p, int):
            path_parts.append(f"[{p}]")
        else:
            path_parts.append(p)
    readable_location = _translate_field("." + ".".join(path_parts) if path_parts else "")

    # 翻译错误原因
    message = error.message
    reason = message
    for eng, chn in _ERROR_MSG_MAP.items():
        if eng in message:
            reason = message.replace(eng, chn)
            break

    return (
        f"\n  文件: {file_path}\n"
        f"  位置: {readable_location}\n"
        f"  原因: {reason}"
    )


class CaseValidator:
    """YAML 测试用例格式校验器"""

    def __init__(self):
        self._validator = Draft7Validator(TESTCASE_FILE_SCHEMA)

    def validate(self, data: list, file_path: str = "") -> None:
        """
        校验 YAML 数据是否符合用例格式规范。

        :param data: 从 YAML 文件加载后的数据（list）
        :param file_path: YAML 文件路径（用于错误信息展示）
        :raises CaseValidationError: 当校验不通过时抛出
        """
        errors = sorted(self._validator.iter_errors(data), key=lambda e: e.path)

        if not errors:
            return

        error_messages = []
        for err in errors:
            formatted = _format_error(err, file_path)
            error_messages.append(formatted)
            logs.error(formatted)

        summary = (
            f"\n{'=' * 60}\n"
            f"YAML 用例格式校验失败 — 共 {len(errors)} 个错误\n"
            f"{'=' * 60}"
            + "".join(error_messages)
            + f"\n{'=' * 60}"
        )

        raise CaseValidationError(summary)

    def is_valid(self, data: list) -> bool:
        """仅检查是否合法，不抛出异常"""
        errors = list(self._validator.iter_errors(data))
        return len(errors) == 0

    def get_errors(self, data: list) -> List[str]:
        """获取所有校验错误的描述文本"""
        return [
            _format_error(err, "")
            for err in sorted(self._validator.iter_errors(data), key=lambda e: e.path)
        ]


class CaseValidationError(Exception):
    """YAML 用例格式校验失败异常"""
    pass
