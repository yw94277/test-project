# -*- coding: utf-8 -*-
"""验证断言引擎 — 新断言能力 + 旧格式兼容"""

import sys
import os

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _PROJECT_ROOT)

from unittest.mock import MagicMock

from common.assertions import (
    Assertions, AssertionEngine, AssertionContext,
    AssertionSummaryError, AssertionFailure,
    _convert_old_to_new,
)

pass_count = 0
fail_count = 0

# 默认 mock response
class FakeResponse:
    def __init__(self, json_body, status=200, text_body=None, elapsed_seconds=0.05):
        self.json_data = json_body
        self.status_code = status
        self.text_val = text_body or (json_body if isinstance(json_body, str) else "")
        self._elapsed = elapsed_seconds

    def json(self):
        if isinstance(self.json_data, str):
            import json
            return json.loads(self.json_data)
        return self.json_data

    def text(self):
        return self.text_val

    @property
    def elapsed(self):
        class T:
            def total_seconds(self): return self._s
        t = T()
        t._s = self._elapsed
        return t


def check(name, expect_pass, assert_fn):
    global pass_count, fail_count
    try:
        assert_fn()
        if expect_pass:
            print(f"  [PASS] {name}")
            pass_count += 1
        else:
            print(f"  [FAIL] {name} — 预期失败但通过了")
            fail_count += 1
    except AssertionSummaryError as e:
        if not expect_pass:
            print(f"  [PASS] {name} — 正确拦截")
            print(str(e))
            pass_count += 1
        else:
            print(f"  [FAIL] {name} — 预期不报错但失败了")
            print(str(e))
            fail_count += 1
    except Exception as e:
        print(f"  [FAIL] {name} — 异常: {type(e).__name__}: {e}")
        fail_count += 1


# ═══════════════════════════════════════════════
# 测试数据
# ═══════════════════════════════════════════════
SAMPLE_RESPONSE = {
    "msg_code": 200,
    "msg": "查询成功",
    "data": {
        "goodsList": [
            {"goodsId": 1, "goodsName": "商品A", "price": 99.0},
            {"goodsId": 2, "goodsName": "商品B", "price": 199.0},
        ],
        "total": 2
    }
}

SAMPLE_ORDER = {
    "code": 0,
    "orderId": "ORD12345",
    "status": "SUCCESS",
    "amount": 299.0
}

# ═══════════════════════════════════════════════
# 验证 1：旧格式兼容
# ═══════════════════════════════════════════════
print("=" * 60)
print("验证 1：旧格式兼容")
print("=" * 60)

def t1():
    """旧格式 contains: {msg: 查询成功}"""
    a = Assertions()
    a.assert_result(
        [{"contains": {"msg": "查询成功"}}],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE),
        api_name="用户查询", case_name="旧格式contains"
    )
check("旧格式 contains", True, t1)

def t2():
    """旧格式 contains: {status_code: 200}"""
    a = Assertions()
    a.assert_result(
        [{"contains": {"status_code": 200}}],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE),
        api_name="测试", case_name="旧格式status_code"
    )
check("旧格式 contains status_code", True, t2)

def t3():
    """旧格式 eq: {msg_code: 200}"""
    a = Assertions()
    a.assert_result(
        [{"eq": {"msg_code": 200}}],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE),
        api_name="测试", case_name="旧格式eq"
    )
check("旧格式 eq", True, t3)

def t4():
    """旧格式 ne: {msg_code: 500}"""
    a = Assertions()
    a.assert_result(
        [{"ne": {"msg_code": 500}}],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE),
    )
check("旧格式 ne → not_eq", True, t4)

# ═══════════════════════════════════════════════
# 验证 2：新断言类型（成功场景）
# ═══════════════════════════════════════════════
print()
print("=" * 60)
print("验证 2：新断言类型（成功场景）")
print("=" * 60)

def t5():
    """status_code"""
    a = Assertions()
    a.assert_result(
        [{"status_code": 200}],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE),
    )
check("status_code: 200", True, t5)

def t6():
    """eq 精确路径"""
    a = Assertions()
    a.assert_result(
        [{"eq": {"$.msg_code": 200}}],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE),
    )
check("eq: $.msg_code==200", True, t6)

def t7():
    """not_eq"""
    a = Assertions()
    a.assert_result(
        [{"not_eq": {"$.msg_code": 500}}],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE),
    )
check("not_eq: $.msg_code!=500", True, t7)

def t8():
    """not_eq 多值匹配全部不等应通过"""
    resp = {
        "data": [
            {"price": 99},
            {"price": 199}
        ]
    }
    a = Assertions()
    a.assert_result(
        [{"not_eq": {"$..price": 50}}],
        resp, 200,
        response=FakeResponse(resp),
    )
check("not_eq 多值全部不等通过", True, t8)

def t9():
    """contains"""
    a = Assertions()
    a.assert_result(
        [{"contains": {"$.msg": "成功"}}],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE),
    )
check("contains: $.msg 包含'成功'", True, t9)

def t10():
    """exists"""
    a = Assertions()
    a.assert_result(
        [{"exists": ["$.data.goodsList", "$.data.total"]}],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE),
    )
check("exists: goodsList+total", True, t10)

def t11():
    """type"""
    a = Assertions()
    a.assert_result(
        [{"type": {"$.data.goodsList": "list", "$.data.total": "int", "$.msg": "str"}}],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE),
    )
check("type: list/int/str", True, t11)

def t12():
    """length_gt"""
    a = Assertions()
    a.assert_result(
        [{"length_gt": {"$.data.goodsList": 0}}],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE),
    )
check("length_gt: goodsList > 0", True, t12)

def t13():
    """in"""
    a = Assertions()
    a.assert_result(
        [{"in": {"$.status": ["SUCCESS", "PROCESSING"]}}],
        SAMPLE_ORDER, 200,
        response=FakeResponse(SAMPLE_ORDER),
    )
check("in: status in [...]", True, t13)

def t14():
    """regex"""
    a = Assertions()
    a.assert_result(
        [{"regex": {"$.orderId": "^ORD\\d+$"}}],
        SAMPLE_ORDER, 200,
        response=FakeResponse(SAMPLE_ORDER),
    )
check("regex: orderId 匹配模式", True, t14)

def t15():
    """response_time_lt"""
    a = Assertions()
    a.assert_result(
        [{"response_time_lt": 1000}],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE, elapsed_seconds=0.05),
    )
check("response_time_lt: <1000ms", True, t15)

def t16():
    """json_schema"""
    a = Assertions()
    a.assert_result(
        [{"json_schema": "product_list_schema.json"}],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE),
    )
check("json_schema: product_list", True, t16)

# ═══════════════════════════════════════════════
# 验证 3：断言失败场景
# ═══════════════════════════════════════════════
print()
print("=" * 60)
print("验证 3：断言失败场景")
print("=" * 60)

def t17():
    """status_code 不匹配"""
    a = Assertions()
    a.assert_result(
        [{"status_code": 500}],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE),
        api_name="测试接口", case_name="失败用例"
    )
check("status_code 不匹配", False, t17)

def t18():
    """eq 不匹配"""
    a = Assertions()
    a.assert_result(
        [{"eq": {"$.msg_code": 500}}],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE),
    )
check("eq 不匹配", False, t18)

def t19():
    """not_eq 多值匹配应失败（存在等于预期的值）"""
    resp = {
        "data": [
            {"price": 99},
            {"price": 199},
            {"price": 50}
        ]
    }
    a = Assertions()
    a.assert_result(
        [{"not_eq": {"$..price": 50}}],
        resp, 200,
        response=FakeResponse(resp),
        api_name="多值not_eq", case_name="存在等于50的值"
    )
check("not_eq 多值匹配失败", False, t19)

def t20():
    """字段不存在"""
    a = Assertions()
    a.assert_result(
        [{"exists": ["$.data.nonExistent"]}],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE),
    )
check("exists 字段不存在", False, t20)

def t21():
    """多断言失败汇总"""
    a = Assertions()
    a.assert_result(
        [
            {"status_code": 500},
            {"eq": {"$.msg_code": 500}},
            {"exists": ["$.data.nonExistent"]},
        ],
        SAMPLE_RESPONSE, 200,
        response=FakeResponse(SAMPLE_RESPONSE),
        api_name="汇总测试", case_name="三个都失败"
    )
check("多断言失败汇总(3个)", False, t21)

# ═══════════════════════════════════════════════
# 验证 4：旧格式转换正确性
# ═══════════════════════════════════════════════
print()
print("=" * 60)
print("验证 4：旧格式转换")
print("=" * 60)

def t22():
    """转换逻辑验证"""
    old = [
        {"contains": {"msg": "成功", "status_code": 200}},
        {"eq": {"code": 0}},
        {"ne": {"error": 1}},
    ]
    new = _convert_old_to_new(old)
    # 应产出: contains(非status_code), status_code, eq, not_eq
    types = [next(iter(item)) for item in new]
    assert "contains" in types, f"缺少 contains: {types}"
    assert "status_code" in types, f"缺少 status_code: {types}"
    assert "eq" in types, f"缺少 eq: {types}"
    assert "not_eq" in types, f"缺少 not_eq: {types}"
    # 验证 $.. 前缀
    contains_item = next(i for i in new if next(iter(i)) == "contains")
    assert "$..msg" in contains_item["contains"], f"contains key 缺少 $..: {contains_item}"
    eq_item = next(i for i in new if next(iter(i)) == "eq")
    assert "$..code" in eq_item["eq"], f"eq key 缺少 $..: {eq_item}"
    print(f"  [PASS] 旧格式转换: {len(new)} 条断言")
    return True
pass_count += 1

try:
    t22()
except Exception as e:
    print(f"  [FAIL] 旧格式转换: {e}")
    fail_count += 1

# ═══════════════════════════════════════════════
print()
print("=" * 60)
total = pass_count + fail_count
print(f"验证完成: {pass_count}/{total} 通过, {fail_count}/{total} 失败")
print("=" * 60)
sys.exit(0 if fail_count == 0 else 1)
