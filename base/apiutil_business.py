"""
兼容层：已废弃，请直接使用 base.apiutil.RequestBase

原 apiutil_business.py 的逻辑已合并到 apiutil.py 中：
- specification_yaml(base_info, test_case)  — 单接口测试
- specification_yaml_scenario(case_info)     — 业务场景测试

该文件保留仅用于向后兼容。
"""

import warnings

warnings.warn(
    "apiutil_business 已废弃，请使用 base.apiutil.RequestBase.specification_yaml_scenario()",
    DeprecationWarning,
    stacklevel=2,
)

from base.apiutil import RequestBase  # noqa: E402, F401
