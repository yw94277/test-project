"""
=== 第一课：发一个最简单的请求 ===
运行方法：先确保 mock_server 正在运行（终端1开着别关），然后：
    cd d:\项目\001\Test-Automation-Framework
    .venv\Scripts\activate
    python demo\01_hello.py
"""

import requests

# ====== 实验1：访问首页 ======
print("=" * 40)
print("实验1：问服务器要首页")

# 就像浏览器输入网址一样，这里用代码访问
res = requests.get("http://127.0.0.1:8787/index")

print("服务器返回的状态码：", res.status_code)   # 200 表示成功
print("服务器返回的内容：", res.text)
print()

# ====== 实验2：登录 ======
print("=" * 40)
print("实验2：用 test01 / admin123 登录")

# 准备账号密码
login_data = {
    "user_name": "test01",
    "passwd": "admin123"
}

# 发送登录请求（POST 方式）
res = requests.post("http://127.0.0.1:8787/dar/user/login", data=login_data)

# 把服务器返回的结果变成字典，方便看
result = res.json()
print("登录结果：", result)

# 拿到 token（就像登录后拿到通行证）
token = result.get("token", "没拿到")
print("拿到的 token：", token)
print()

# ====== 实验3：新增用户（用到上面的 token）======
print("=" * 40)
print("实验3：新增一个用户")

add_data = {
    "username": "张三",
    "password": "123456",
    "role_id": "123456789",
    "dates": "2023-12-31",
    "phone": "13800000000",
    "token": token            # 这里用上了刚才登录拿到的 token
}

res = requests.post("http://127.0.0.1:8787/dar/user/addUser", data=add_data)
print("新增用户结果：", res.json())
print()

print("搞定！三个实验都跑完了。")
print("这就是接口测试的本质：发请求 → 看结果。")
