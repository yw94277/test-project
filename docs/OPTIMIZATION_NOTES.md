# 优化记录

## 优化 1：修复请求返回类型不一致

**问题**：`sendrequest.py` 中 `get()`/`post()` 返回 `dict`（code/text/body），但 `run_main()` 返回 `requests.Response`。调用方统一使用 `.status_code` 和 `.json()`，只有 `run_main()` 的返回是正确的。

**改法**：统一 `get()`/`post()` 返回 `requests.Response` 对象，移除冗余的响应字典封装。

**验证**：全量 19 条用例通过，响应解析逻辑不变。

---

## 优化 2：修复业务场景循环提前返回

**问题**：`apiutil_business.py` 中 `handler_yaml_list()` 的 `return` 写在 `for` 循环内部，导致只处理 list 参数的第一个 key。

**改法**：将 `return data_dict` 移到循环外部，确保所有 list 类型参数都被处理。

**验证**：业务场景测试（商品列表→下单→支付流程）全部通过。

---

## 优化 3：替换不安全的 `eval()`

**问题**：YAML 中的 cookie 和 validation 字段使用 `eval()` 解析，可执行任意 Python 代码。

**改法**：
- Cookie 解析：`eval()` → `ast.literal_eval()`，仅接受 Python 字面量
- Validation 解析：`eval()` → `ast.literal_eval()`
- 动态函数调用：新增 `ALLOWED_FUNCTIONS` 白名单，仅允许调用注册的函数

**验证**：原有 `${get_extract_data()}`, `${timestamp()}` 等功能正常，非法函数调用被拦截。

---

## 优化 4：修复裸 `except:`

**问题**：多处使用裸 `except:` 吞掉所有异常（包括 `KeyboardInterrupt`、`SystemExit`）。

**改法**：替换为具体异常类型：
- 数据提取：`jsonpath.JSONPathError, JSONDecodeError, re.error, KeyError, TypeError, AttributeError`
- Cookie 解析：`KeyError, ValueError, SyntaxError`

**验证**：异常场景日志输出更明确，排查效率提升。

---

## 优化 5：合并重复代码

**问题**：`apiutil.py` 和 `apiutil_business.py` 约 350 行重复逻辑。

**改法**：
- 统一 `RequestBase` 类在 `apiutil.py`
- 保留 `specification_yaml()` 处理单接口参数化用例
- 新增 `specification_yaml_scenario()` 处理业务场景
- `apiutil_business.py` 改为废弃导入兼容层

**验证**：单接口和业务场景测试均通过，代码行数减少约 200 行。

---

## 优化 6：多环境配置

**问题**：`config.ini` 硬编码一套环境，切环境需手动改文件。

**改法**：
- `config.ini` 分区 `[dev]` / `[staging]` / `[prod]`
- 新增 `conf/environments.py` — `EnvironmentManager` 读取当前环境
- 通过 `TEST_ENV` 环境变量切换

**验证**：`TEST_ENV=dev` 和 `TEST_ENV=staging` 均正常执行 19 条用例。

---

## 优化 7：pytest 配置完善

**问题**：`pytest.ini` 基本为空，无 marker 体系。

**改法**：
- 启用 `--strict-markers`、`xfail_strict = true`
- 新增 marker：`smoke`、`regression`、`p1/p2/p3`、`scenario`、`serial`
- 添加 `pytest-xdist`、`pytest-order` 依赖

**验证**：`-m "not serial"` 过滤正常，未注册 marker 使用时报错。

---

## 优化 8：并发执行数据隔离

**问题**：`extract.yaml` 全局共享，xdist 多 worker 并发时数据串扰。

**改法**：
- 新增 `common/isolated_data.py` — `IsolatedExtractStore`
- 按 `PYTEST_XDIST_WORKER` 创建独立 extract 文件
- `readyaml.py` 读写自动感知 xdist 模式
- 存在跨用例依赖的类标记 `@pytest.mark.serial`

**验证**：
- 单 worker：19 条全部通过
- 多 worker：`report/extract/extract_gw0.yaml` 和 `extract_gw1.yaml` 独立创建

---

## 优化 9：GitHub Actions CI/CD

**问题**：无持续集成配置。

**改法**：
- 新增 `.github/workflows/test.yml`
- 自动启动 mock server → 执行 pytest → 上传结果

**验证**：workflow 可在 push/PR 时自动触发。
