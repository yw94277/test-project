"""
多环境管理器

通过 TEST_ENV 环境变量切换测试环境（dev/staging/prod），
默认为 config.ini [DEFAULT] 中配置的 env 值。

使用方式：
    from conf.environments import EnvironmentManager
    env = EnvironmentManager.get_current()
    print(env.api_host)  # http://127.0.0.1:8787

命令行切换：
    # Windows PowerShell
    $env:TEST_ENV="staging"
    uv run pytest

    # Linux/Mac
    TEST_ENV=staging uv run pytest
"""

import os
from dataclasses import dataclass
from typing import Optional


@dataclass
class Environment:
    """单个环境的配置信息"""
    name: str
    api_host: str
    timeout: int = 60


class EnvironmentManager:
    _current: Optional[Environment] = None

    @classmethod
    def get_current(cls) -> Environment:
        """获取当前激活的环境配置（单例缓存）"""
        if cls._current is None:
            env_name = os.getenv("TEST_ENV", "dev")
            cls._current = cls._load(env_name)
        return cls._current

    @classmethod
    def _load(cls, env_name: str) -> Environment:
        """从 config.ini 加载指定环境的配置"""
        from conf.operationConfig import OperationConfig
        conf = OperationConfig()
        api_host = conf.get_section_for_data(env_name, "api_host")
        timeout_str = conf.get_section_for_data(env_name, "timeout")
        timeout = int(timeout_str) if timeout_str else 60

        if not api_host:
            # 向后兼容：如果找不到环境配置，回退到旧的 [api_envi] 格式
            api_host = conf.get_section_for_data("api_envi", "host")
            if not api_host:
                raise ValueError(
                    f"未找到环境 '{env_name}' 的配置。"
                    f"请在 config.ini 中添加 [{env_name}] 段落，或设置 TEST_ENV 为有效环境名。"
                )

        return Environment(
            name=env_name,
            api_host=api_host,
            timeout=timeout,
        )

    @classmethod
    def reset(cls):
        """重置缓存（主要用于测试）"""
        cls._current = None
