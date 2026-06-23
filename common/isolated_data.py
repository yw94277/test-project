"""
并发安全数据隔离层

问题：原框架使用全局 extract.yaml 保存接口依赖数据（token、user_id 等），
     pytest-xdist 多 worker 并发执行时，共用一个文件会导致数据串扰。

方案：按 PYTEST_XDIST_WORKER 为每个 worker 生成独立的 extract 文件，
     如 extract_gw0.yaml、extract_gw1.yaml。
     不使用跨进程锁（pytest-xdist 是多进程，threading.Lock 无效），
     核心策略是避免多 worker 共用同一个文件。
"""

import os
import threading
import traceback
from pathlib import Path

import yaml

from common.recordlog import logs
from conf.setting import FILE_PATH


def get_worker_id() -> str:
    """获取当前 pytest-xdist worker ID，非 xdist 模式返回 'master'"""
    return os.environ.get("PYTEST_XDIST_WORKER", "master")


class IsolatedExtractStore:
    """Worker 级隔离的 extract 数据存储

    单例模式：每个 worker 只创建一个实例。
    线程安全：单 worker 内的多线程（如果使用 pytest-parallel）通过 threading.Lock 保护。
    """

    _instances: dict = {}
    _lock = threading.Lock()

    def __new__(cls):
        worker_id = get_worker_id()
        with cls._lock:
            if worker_id not in cls._instances:
                instance = super().__new__(cls)
                instance._worker_id = worker_id
                instance._file_lock = threading.Lock()
                # 文件路径：report/extract/extract_{worker_id}.yaml
                extract_dir = Path(FILE_PATH['TEMP']).parent / "extract"
                extract_dir.mkdir(parents=True, exist_ok=True)
                instance._file = extract_dir / f"extract_{worker_id}.yaml"
                instance._ensure_file_exists()
                cls._instances[worker_id] = instance
            return cls._instances[worker_id]

    def _ensure_file_exists(self):
        """确保 extract 文件存在"""
        if not self._file.exists():
            self._file.touch()

    def write(self, data: dict):
        """线程安全地写入数据"""
        if not isinstance(data, dict):
            logs.warning(f"写入 extract 的数据必须为 dict 类型，收到: {type(data)}")
            return
        with self._file_lock:
            try:
                file_content = str(self._file)
                with open(file_content, 'a', encoding='utf-8') as f:
                    write_data = yaml.dump(data, allow_unicode=True, sort_keys=False)
                    f.write(write_data)
            except Exception:
                logs.error(f"写入 extract 文件失败: {traceback.format_exc()}")

    def read(self, node_name: str, second_node_name: str = None):
        """读取指定节点的数据"""
        with self._file_lock:
            try:
                file_content = str(self._file)
                with open(file_content, 'r', encoding='utf-8') as f:
                    data = yaml.safe_load(f)
                    if data is None:
                        return None
                    if second_node_name is None:
                        return data.get(node_name)
                    return data.get(node_name, {}).get(second_node_name)
            except Exception:
                logs.error(f"读取 extract 文件失败: {traceback.format_exc()}")
                return None

    def clear(self):
        """清空当前 worker 的 extract 文件"""
        with self._file_lock:
            try:
                file_content = str(self._file)
                with open(file_content, 'w') as f:
                    f.truncate()
            except Exception:
                pass

    @classmethod
    def clear_all(cls):
        """清空所有 worker 的 extract 文件（用于 session 级别清理）"""
        for instance in cls._instances.values():
            instance.clear()

    def get_file_path(self) -> Path:
        """获取当前 extract 文件路径（调试用）"""
        return self._file
