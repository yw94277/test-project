"""
=== 第二课：把"手动判断"变成"自动判断" ===
运行方法：
    .venv\Scripts\activate
    pytest demo\02_test.py -v
"""

import pytest
import requests


def test_index():
    """测试首页能不能正常访问"""
    res = requests.get("http://127.0.0.1:8787/index")
    # 如果状态码不是200，测试自动失败
    assert res.status_code == 200


def test_login():
    """测试登录能不能成功"""
    login_data = {"user_name": "test01", "passwd": "admin123"}
    res = requests.post("http://127.0.0.1:8787/dar/user/login", data=login_data)
    result = res.json()
    
    # 检查登录是否成功
    assert "登录成功" in str(result), f"登录失败了！结果是：{result}"
