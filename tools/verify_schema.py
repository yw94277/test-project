# -*- coding: utf-8 -*-
"""快速验证 YAML 用例格式校验功能"""

import sys
import os

# 添加项目根目录到 sys.path
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _PROJECT_ROOT)

from common.readyaml import get_testcase_yaml
from common.case_validator import CaseValidationError

pass_count = 0
fail_count = 0


def check(name, file_path, expect_fail, expected_error_type=None):
    """通用检查函数：expect_fail=True 表示预期该文件应该报错"""
    global pass_count, fail_count
    full_path = os.path.join(_PROJECT_ROOT, file_path)
    try:
        get_testcase_yaml(full_path)
        if expect_fail:
            print(f"  [FAIL] {name} — 应该校验失败但通过了！")
            fail_count += 1
        else:
            print(f"  [PASS] {name}")
            pass_count += 1
    except CaseValidationError as e:
        if expect_fail and expected_error_type in (None, CaseValidationError):
            print(f"  [PASS] {name} — 校验正确拦截")
            print(str(e))
            pass_count += 1
        else:
            print(f"  [FAIL] {name} — 预期 {expected_error_type}，实际 CaseValidationError: {e}")
            fail_count += 1
    except ValueError as e:
        if expect_fail and expected_error_type == ValueError:
            print(f"  [PASS] {name} — 正确拦截 ValueError")
            print(f"    {e}")
            pass_count += 1
        else:
            print(f"  [FAIL] {name} — 预期 {expected_error_type}，实际 ValueError: {e}")
            fail_count += 1
    except RuntimeError as e:
        if expect_fail and expected_error_type == RuntimeError:
            print(f"  [PASS] {name} — 正确拦截 RuntimeError")
            print(f"    {e}")
            pass_count += 1
        else:
            print(f"  [FAIL] {name} — 预期 {expected_error_type}，实际 RuntimeError: {e}")
            fail_count += 1
    except FileNotFoundError as e:
        if expect_fail and expected_error_type == FileNotFoundError:
            print(f"  [PASS] {name} — 正确拦截 FileNotFoundError")
            print(f"    {e}")
            pass_count += 1
        else:
            print(f"  [FAIL] {name} — 预期 {expected_error_type}，实际 FileNotFoundError: {e}")
            fail_count += 1
    except Exception as e:
        print(f"  [FAIL] {name} — 未预期的异常类型: {type(e).__name__}: {e}")
        fail_count += 1


# ═══════════════════════════════════════════════
# 验证 1：合法 YAML 文件应通过校验
# ═══════════════════════════════════════════════
print("=" * 60)
print("验证 1：合法 YAML 文件应通过校验")
print("=" * 60)

valid_files = [
    "testcase/ProductManager/getProductList.yaml",
    "testcase/Single interface/queryUser.yaml",
    "testcase/Single interface/addUser.yaml",
    "testcase/ProductManager/commitOrder.yaml",
    "testcase/Business interface/BusinessScenario.yml",
]
for f in valid_files:
    check(f, f, expect_fail=False)

# ═══════════════════════════════════════════════
# 验证 2：错误 YAML — Schema 校验拦截
# ═══════════════════════════════════════════════
print()
print("=" * 60)
print("验证 2：错误 YAML — Schema 校验拦截")
print("=" * 60)

error_files_schema = [
    ("1_缺少 baseInfo", "data/error_cases/error_missing_baseInfo.yaml"),
    ("2_缺少 case_name", "data/error_cases/error_missing_case_name.yaml"),
    ("5_method=PSOT", "data/error_cases/error_invalid_method.yaml"),
]
for name, f in error_files_schema:
    check(name, f, expect_fail=True, expected_error_type=CaseValidationError)

# ═══════════════════════════════════════════════
# 验证 3：错误 YAML — 顶层结构/语法拦截
# ═══════════════════════════════════════════════
print()
print("=" * 60)
print("验证 3：错误 YAML — 顶层结构/语法拦截")
print("=" * 60)

error_files_other = [
    ("3_顶层不是 list", "data/error_cases/error_top_level_not_list.yaml", ValueError),
    ("4_YAML 语法错误", "data/error_cases/error_yaml_syntax.yaml", RuntimeError),
]
for name, f, ex_type in error_files_other:
    check(name, f, expect_fail=True, expected_error_type=ex_type)

# ═══════════════════════════════════════════════
# 结果汇总
# ═══════════════════════════════════════════════
print()
print("=" * 60)
total = pass_count + fail_count
print(f"验证完成: {pass_count}/{total} 通过, {fail_count}/{total} 失败")
print("=" * 60)
sys.exit(0 if fail_count == 0 else 1)
