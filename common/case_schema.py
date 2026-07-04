# -*- coding: utf-8 -*-
"""
YAML 用例格式 JSON Schema 定义

用于在读取 YAML 测试用例后校验结构是否合法。
覆盖两种用例格式：
  1. 单接口格式 — 顶层仅一个 {baseInfo, testCase} 对象
  2. 业务场景格式 — 顶层多个 {baseInfo, testCase} 对象（多步骤联动）
"""

# ── baseInfo 子结构 ──
BASE_INFO_SCHEMA = {
    "type": "object",
    "required": ["api_name", "url", "method", "header"],
    "properties": {
        "api_name": {
            "type": "string",
            "minLength": 1,
            "description": "接口名称"
        },
        "url": {
            "type": "string",
            "minLength": 1,
            "description": "接口路径"
        },
        "method": {
            "type": "string",
            "minLength": 1,
            "pattern": "(?i)^(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS)$",
            "description": "HTTP 请求方法（GET/POST/PUT/DELETE/PATCH/HEAD/OPTIONS，不区分大小写）"
        },
        "header": {
            "type": "object",
            "description": "请求头，键值对格式"
        },
        "cookies": {
            "type": "string",
            "description": "Cookie 字符串（可选）"
        },
        "description": {
            "type": "string",
            "description": "接口/场景描述（可选）"
        }
    },
    # 不限制 additionalProperties，允许老用例的额外字段
}

# ── testCase 列表中单个用例的子结构 ──
TEST_CASE_ITEM_SCHEMA = {
    "type": "object",
    "required": ["case_name", "validation"],
    "properties": {
        "case_name": {
            "type": "string",
            "minLength": 1,
            "description": "测试用例名称"
        },
        "validation": {
            "type": "array",
            "minItems": 1,
            "description": "断言列表，每项为一个包含断言类型的键值对"
        },
        "extract": {
            "type": "object",
            "description": "单值提取映射（可选）"
        },
        "extract_list": {
            "type": "object",
            "description": "多值提取映射（可选）"
        },
        "data": {
            "type": "object",
            "description": "请求参数（form-urlencoded，可选）"
        },
        "params": {
            "type": "object",
            "description": "请求参数（query string，可选）"
        },
        "json": {
            "type": "object",
            "description": "请求参数（JSON body，可选）"
        },
        "files": {
            "type": "object",
            "description": "文件上传参数（可选）"
        }
    },
    # 不限制 additionalProperties，允许额外的自定义字段
}

# ── 顶层结构：baseInfo + testCase 列表 ──
TEST_GROUP_SCHEMA = {
    "type": "object",
    "required": ["baseInfo", "testCase"],
    "properties": {
        "baseInfo": BASE_INFO_SCHEMA,
        "testCase": {
            "type": "array",
            "minItems": 1,
            "description": "测试用例列表，至少包含一个用例",
            "items": TEST_CASE_ITEM_SCHEMA
        }
    },
    # 不限制 additionalProperties，保持兼容
}

# ── 完整 YAML 测试文件 Schema：顶层必须是列表 ──
TESTCASE_FILE_SCHEMA = {
    "type": "array",
    "minItems": 1,
    "description": "YAML 测试用例文件顶层结构",
    "items": TEST_GROUP_SCHEMA
}
