# -*- coding: utf-8 -*-
"""验证 kwargs 冲突 key 过滤是否生效"""

import sys
import os

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _PROJECT_ROOT)

from unittest.mock import MagicMock

from common.sendrequest import SendRequest


def test_kwargs_conflict_filter():
    """模拟 kwargs 中含冲突 key 时，不应抛出 TypeError"""
    sr = SendRequest()
    sr.read = MagicMock()  # 跳过 YAML 操作

    # 模拟 HttpClient.request 不真正发送请求
    mock_response = MagicMock()
    mock_response.cookies = {}
    sr._client.request = MagicMock(return_value=mock_response)

    # 这些 key 与 HttpClient.request() 的显式参数冲突，但不会与 run_main() 的命名参数冲突
    # 注意：排除 cookies（run_main 命名参数），只测 HttpClient.request 层面
    conflict_kwargs = {
        "headers": {"X-Conflict": "should-be-filtered"},
        "files": "conflict-file",
        "timeout": 999,
        "verify": True,
        "data": {"user_id": 123},           # 有效参数，不应被过滤
    }

    try:
        result = sr.run_main(
            name="测试",
            url="http://127.0.0.1/test",
            case_name="冲突测试",
            header={"Content-Type": "application/json"},
            method="POST",
            cookies="session=abc",
            file=None,
            **conflict_kwargs,
        )
        print("[PASS] 含冲突 key 的 kwargs 未触发 TypeError")
    except TypeError as e:
        if "got multiple values" in str(e):
            print(f"[FAIL] TypeError 仍发生: {e}")
            return False
        raise

    # 验证 HttpClient.request 收到的 headers/files 是显式传入的值，而非冲突 kwargs 中的值
    call_kwargs = sr._client.request.call_args.kwargs
    assert call_kwargs["headers"] == {"Content-Type": "application/json"}, \
        f"FAIL: headers 被冲突 kwarg 覆盖! 实际值: {call_kwargs.get('headers')}"
    assert call_kwargs["timeout"] == 60, \
        f"FAIL: timeout 被冲突 kwarg 覆盖! 实际值: {call_kwargs.get('timeout')}"
    assert call_kwargs["files"] is None, \
        f"FAIL: files 被冲突 kwarg 覆盖! 实际值: {call_kwargs.get('files')}"
    assert call_kwargs["verify"] is False, \
        f"FAIL: verify 被冲突 kwarg 覆盖! 实际值: {call_kwargs.get('verify')}"
    print("[PASS] 显式参数值未被 kwargs 中的冲突 key 覆盖")
    print("[PASS] 验证完成: kwargs 冲突过滤生效")

    return True


if __name__ == "__main__":
    success = test_kwargs_conflict_filter()
    sys.exit(0 if success else 1)
