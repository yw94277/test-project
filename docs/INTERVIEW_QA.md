# 面试高频 Q&A

## 1. 为什么要去掉 eval？

**答**：`eval()` 会执行任意 Python 表达式。如果 YAML 测试用例被污染，可能导致任意代码执行。我按场景做了分类替换：
- YAML 解析：用 `yaml.safe_load()`
- JSON 字符串：用 `json.loads()`
- Python 字面量：用 `ast.literal_eval()`
- 动态函数调用：用白名单 dict 映射 `ALLOWED_FUNCTIONS`，只允许调用注册的函数，禁止开放式 `getattr`

---

## 2. 为什么要合并 apiutil.py 和 apiutil_business.py？

**答**：两个文件存在约 350 行重复代码，维护成本高。更关键的是，业务场景的 `handler_yaml_list` 方法中 `return` 写在 `for` 循环内，导致多步骤场景只执行第一步。我将公共逻辑抽到统一的 `RequestBase` 中，单接口用 `specification_yaml()`，业务场景用 `specification_yaml_scenario()`。

---

## 3. YAML 数据驱动的好处是什么？怎么做的？

**答**：测试数据和测试逻辑分离。新增或修改测试场景只需改 YAML，不需要改 Python。我的做法是：
- YAML 描述接口名、URL、方法、请求头、参数、预期结果
- Pytest `@parametrize` 加载 YAML 数据，一条数据 = 一个测试用例
- 通过 `${func(args)}` 占位符支持动态参数（如时间戳、加密、读取前置接口返回值）

---

## 4. 接口依赖（token 传递）怎么处理？

**答**：前置接口（如登录）执行后，通过 `extract` 提取 token 写入 extract 文件。后续接口通过 `${get_extract_data(token)}` 动态读取。关键改进：在 xdist 并发模式下，每 worker 生成独立 extract 文件，避免跨 worker 数据串扰。

---

## 5. xdist 并发为什么会出问题？你怎么解决的？

**答**：pytest-xdist 是多进程并发，每个 worker 是独立进程。原框架所有 worker 共用 `extract.yaml`，可能出现 worker A 写入的 token 被 worker B 读到，导致数据串扰。

我的方案：按 `PYTEST_XDIST_WORKER` 环境变量为每个 worker 生成独立 extract 文件（`extract_gw0.yaml`、`extract_gw1.yaml`），核心策略是避免多进程共用文件，而不是依赖跨进程锁。

---

## 6. 多环境怎么实现的？

**答**：`config.ini` 按 `[dev]`、`[staging]`、`[prod]` 分区，通过 `EnvironmentManager` 读取。`TEST_ENV` 环境变量选择当前环境。本地、测试环境和 CI 环境复用同一套测试代码，无需改配置文件。

---

## 7. CI/CD 集成做了什么？

**答**：用 GitHub Actions 配置了自动化流程：代码 push 或 PR 时自动安装依赖、启动 mock server、执行 pytest 用例，生成 junit 报告并上传为 artifact。支持手动触发（`workflow_dispatch`）。

---

## 8. 自动化测试不稳定怎么排查？

**答**：我会分步骤定位：
1. 确认是接口失败、测试数据问题、环境问题还是框架解析问题
2. 查看请求日志（URL、参数、Cookie）、响应体、断言失败详情
3. 检查 extract 文件确认前置数据是否正确传递
4. 查看 Allure 报告附件（请求参数和响应信息都通过 `allure.attach` 记录）
5. 对于环境波动可设超时和重试，但对于真实 bug 不应简单重跑掩盖

---

## 9. 这个框架和 HttpRunner 相比有什么不同？

**答**：HttpRunner 是成熟的商业级框架，功能更完善。但这个自研框架的优势在于：
- YAML 格式更简洁，学习成本低
- `DebugTalk` 热加载机制让动态参数处理更直观
- Mock Server 和测试框架深度绑定，适合中小团队快速搭建
- 作为面试项目，能展示我对框架设计原理的理解，而不是只会用工具
