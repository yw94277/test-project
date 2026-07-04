# Test-Automation-Framework

基于 **Pytest + Requests + YAML 数据驱动 + Flask Mock Server** 的接口自动化测试框架。

## 技术栈

`Python 3.12` `Pytest 8.3` `Requests` `YAML` `Allure` `jsonschema` `Flask` `pytest-xdist` `jsonpath-ng`

## 核心能力

- **YAML 数据驱动** — 用例与代码分离，一个 YAML 文件定义接口和多个测试用例
- **Schema 前置校验** — 基于 jsonschema 在加载阶段拦截格式错误（必填字段/枚举/类型/语法）
- **统一请求层** — HttpClient 封装 Session 复用、超时配置、敏感字段脱敏、异常分类
- **11 种断言类型** — status_code / eq / not_eq / contains / exists / type / length_gt / in / regex / response_time_lt / json_schema，失败时汇总展示接口名、用例名、JSONPath、expected、actual
- **Allure 报告（6 step）** — 接口信息→用例信息→请求→响应→提取→断言，每步附加脱敏附件；代码层已接入 Allure step 与附件，报告效果可通过 `--alluredir` 生成后查看
- **Mock 异常场景** — 9 个 `/mock/*` 路由覆盖异常状态码、慢响应、空响应、非JSON，以及用于手动验证的超时场景
- **变量热加载** — YAML 中通过 `${func()}` 调用 29 个白名单函数（时间戳/加密/随机值/CSV）
- **多环境 + 并发** — TEST_ENV 环境切换，pytest-xdist 并发 + 数据隔离

## 架构

```
YAML 用例文件
  │
  ├─ readyaml.py: yaml.safe_load → CaseValidator(jsonschema) 校验 → 数据展平
  │
  └─ pytest parametrize → RequestBase.specification_yaml()
       │
       ├─ [Step 1] 接口基础信息 → Allure 附件
       ├─ [Step 2] 测试用例信息 → Allure 附件
       ├─ YAML 变量替换 → DebugTalk 白名单函数
       ├─ [Step 3] 发送请求 → HttpClient (Session/脱敏/超时/异常)
       ├─ [Step 4] 响应结果 → 解析 + Allure 附件
       ├─ [Step 5] 提取关联数据 → extract.yaml
       └─ [Step 6] 执行断言 → 11 种断言 → 失败汇总
```

> **超时说明：** HttpClient 自身默认 `REQUEST_TIMEOUT=10` 秒；当前 YAML 主链路通过 `SendRequest.run_main()` 显式传入 `API_TIMEOUT=60` 秒以保持向后兼容。

## YAML 用例示例

```yaml
- baseInfo:
    api_name: 用户登录
    url: /dar/user/login
    method: post
    header:
      Content-Type: application/x-www-form-urlencoded;charset=UTF-8
  testCase:
    - case_name: 登录成功
      data:
        user_name: test01
        passwd: admin123
      validation:
        - status_code: 200
        - eq: { "$.msg": "登录成功" }
        - response_time_lt: 2000
      extract:
        token: $.token
```

## 运行方式

```bash
# 安装依赖
uv sync

# 静态验收，不需要启动 Mock Server
uv run python tools/verify_schema.py      # 10/10
uv run python tools/verify_assertions.py  # 22/22
uv run pytest --collect-only -q           # 28 collected

# 启动 Mock Server（终端 1）
cd mock_server/api_server && uv run python base/flask_service.py

# 运行 Mock 异常场景（终端 2）
uv run pytest "testcase/MockException/" -v --tb=short  # 7 passed, 2 skipped

# 生成 Allure 报告
python run.py
```

## 验收结果

| 验收项 | 结果 |
|---|---|
| YAML Schema 校验 | **10/10** |
| 断言引擎 | **22/22** |
| 全项目用例收集 | **28 collected** |
| MockException 实测 | **7 passed, 2 skipped** |

## 项目亮点

1. **Schema 前置校验** — jsonschema 拦截格式错误，避免无效用例进入执行阶段
2. **统一请求层** — Session 复用、超时配置、敏感字段脱敏、异常分类
3. **11 种断言 + 失败汇总** — 失败时输出接口名/用例名/JSONPath/expected/actual
4. **Allure 6 step 报告** — 请求/响应/提取/断言结构化附件，脱敏保护敏感信息
5. **Mock 异常场景全覆盖** — 9 个路由覆盖常见 HTTP 异常和边界情况
6. **工程化能力** — 多环境切换、xdist 并发隔离、YAML 函数白名单、日志滚动清理

## 后续优化

- 非 JSON 字符串 body 的敏感信息正则脱敏
- `jsonpath` → `jsonpath-ng` 迁移
- 超时配置入口统一化，支持 YAML 单用例覆盖 timeout
- 补充 CI/CD 集成示例
