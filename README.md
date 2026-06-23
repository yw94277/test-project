# 基于 Pytest + Requests 的接口自动化测试框架

在原接口自动化测试框架基础上，围绕**安全性、可维护性、多环境、并发执行、CI/CD** 进行二次优化。

## 技术栈

- **Python 3.12** + **Pytest** 测试框架
- **YAML** 数据驱动测试
- **Requests** HTTP 请求
- **Allure** 测试报告
- **Flask** Mock 服务
- **GitHub Actions** CI/CD

## 项目结构

```
├── base/              基础层 — 请求执行、YAML 解析、白名单函数调用
├── common/            公共层 — HTTP 请求、断言、数据隔离、数据库连接
├── conf/              配置层 — 多环境配置、全局设置
├── testcase/          测试用例 — YAML 数据驱动的接口测试
├── mock_server/       Flask Mock API 服务
├── data/              测试数据 (YAML/CSV/JSON)
├── report/            测试报告 + extract 隔离文件
├── docs/              优化记录 + 面试 Q&A
├── run.py             测试入口
├── conftest.py        全局 Fixture
└── pytest.ini         Pytest 配置
```

## 原框架存在的问题

| # | 问题 | 影响 |
|---|------|------|
| 1 | 部分请求方法返回类型不一致 | get/post 返回 dict，run_main 返回 Response |
| 2 | 业务场景执行方法循环提前 return | 多步骤场景只执行第一步 |
| 3 | 动态参数解析使用 `eval()` | 任意代码执行风险 |
| 4 | `apiutil.py` 与 `apiutil_business.py` 重复代码 | 维护成本高 |
| 5 | `extract.yaml` 全局共享 | xdist 并发执行数据串扰 |
| 6 | 环境配置硬编码 | 不便于多环境切换 |

## 优化点总览

| 优化项 | 说明 |
|--------|------|
| **安全修复** | `eval()` → `ast.literal_eval()` + 函数白名单；裸 `except:` → 具体异常 |
| **代码去重** | 合并 apiutil，统一 `RequestBase`，新增 `specification_yaml_scenario()` |
| **多环境** | `config.ini` 分区 [dev]/[staging]/[prod] + `TEST_ENV` 环境变量 |
| **并发隔离** | Worker 级 `extract_{gw}.yaml` 文件，解决 xdist 数据串扰 |
| **pytest 配置** | `strict-markers`、`xfail_strict`、marker 体系 |
| **CI/CD** | GitHub Actions 自动启动 mock server + 执行测试 |

## 快速开始

### 1. 安装依赖

```bash
uv sync
cd mock_server/api_server && uv sync && cd ../..
```

### 2. 启动 Mock Server

```bash
cd mock_server/api_server
uv run flask --app base.flask_service:api run --host 127.0.0.1 --port 8787
```

### 3. 运行测试

```bash
# 全量测试
uv run pytest -s -v

# 并发执行（跳过有数据依赖的用例）
uv run pytest -n 2 -m "not serial" -s -v

# 按标记分组执行
uv run pytest -m "smoke" -s -v
```

### 4. 切换环境

```bash
# Windows PowerShell
$env:TEST_ENV="staging"
uv run pytest -s -v

# Linux/Mac
TEST_ENV=staging uv run pytest -s -v
```

### 5. 生成 Allure 报告

```bash
uv run python run.py
```

## 并发执行说明

框架通过 **worker 级 extract 文件隔离** 支持 pytest-xdist 并发执行：

- 每个 worker 生成独立的 `report/extract/extract_{gw}.yaml`
- 标记 `@pytest.mark.serial` 的测试类（存在跨用例数据依赖）在并发时跳过
- 使用 `-m "not serial"` 过滤后执行无依赖用例

## 项目亮点

1. **安全性**：去掉 `eval()`，改成安全解析和函数白名单
2. **可维护性**：合并重复工具类，统一 `RequestBase`
3. **数据驱动**：YAML 管理接口用例，测试数据和代码分离
4. **并发稳定性**：worker 级 extract 文件隔离
5. **工程化**：多环境、marker 分组、GitHub Actions 自动执行

## 后续优化方向

- 连接池化（MySQL/ClickHouse 连接复用）
- 结构化日志（Trace ID 贯穿请求生命周期）
- 失败重试机制（pytest-rerunfailures）
- 自定义异常体系

## 相关文档

- [优化记录](docs/OPTIMIZATION_NOTES.md)
- [面试 Q&A](docs/INTERVIEW_QA.md)
