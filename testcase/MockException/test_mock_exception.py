# -*- coding: utf-8 -*-
"""
Mock 异常场景测试

- 默认运行 7 个用例，验证框架对异常 HTTP 状态码和慢响应的处理。
- 手动验证 2 个用例（超时/非JSON），默认 skip。
"""

import allure
import pytest

from common.readyaml import get_testcase_yaml
from base.apiutil import RequestBase


def _flatten_mock_cases(yaml_path: str):
    """
    展平多块 YAML 为 (baseInfo, testCase) 参数对。

    get_testcase_yaml 在 len(data) > 1 时返回原始 dict 列表，
    需要手动展平为 pytest parametrize 所需的 (base_info, testcase) 元组。
    """
    raw = get_testcase_yaml(yaml_path)
    for group in raw:
        base_info = group["baseInfo"]
        for tc in group["testCase"]:
            yield base_info, tc


@allure.feature("Mock异常场景")
@pytest.mark.serial
class TestMockException:
    """Mock Server 异常场景测试"""

    @allure.story("默认回归：异常状态码 + 慢响应")
    @pytest.mark.parametrize(
        "base_info,testcase",
        _flatten_mock_cases("./testcase/MockException/mockException.yaml"),
    )
    def test_mock_exception(self, base_info, testcase):
        """默认运行 7 个可通过的异常场景"""
        allure.dynamic.title(testcase["case_name"])
        RequestBase().specification_yaml(base_info, testcase)

    @allure.story("手动验证：超时 + 非JSON响应")
    @pytest.mark.skip(reason="手动验证：超时/非JSON场景默认跳过")
    @pytest.mark.parametrize(
        "base_info,testcase",
        _flatten_mock_cases("./testcase/MockException/mockException_manual.yaml"),
    )
    def test_mock_exception_manual(self, base_info, testcase):
        """
        手动验证场景：
          - 超时：验证 HttpClientTimeoutError 触发
          - 非JSON：验证 JSONDecodeError + Allure 附件记录
        使用方式：注释掉 @pytest.mark.skip 后单独运行
        """
        allure.dynamic.title(testcase["case_name"])
        RequestBase().specification_yaml(base_info, testcase)
