import os
import threading
import traceback

import yaml

from common.case_validator import CaseValidator, CaseValidationError
from common.recordlog import logs
from conf.operationConfig import OperationConfig
from conf.setting import FILE_PATH


def get_worker_id() -> str:
    """获取当前 pytest-xdist worker ID"""
    return os.environ.get("PYTEST_XDIST_WORKER", "master")


def _using_xdist():
    """检测是否在 pytest-xdist 并发模式下运行"""
    return os.environ.get("PYTEST_XDIST_WORKER") is not None


def get_testcase_yaml(file):
    """
    读取并校验 YAML 测试用例文件。

    流程：
      1. 使用 yaml.safe_load 加载文件
      2. 调用 CaseValidator 校验格式合法性
      3. 根据数据长度决定返回格式（单接口 / 业务场景）

    :param file: YAML 文件路径
    :return: list — 单接口格式返回 [[base_info, ts], ...]，业务场景格式返回原始 list
    """
    testcase_list = []
    try:
        with open(file, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)

        # ── 基本类型检查 ──
        if data is None or not isinstance(data, list):
            logs.error(
                f"\n{'=' * 60}\n"
                f"YAML 用例格式校验失败\n"
                f"{'=' * 60}\n"
                f"  文件: {file}\n"
                f"  原因: YAML 文件顶层必须是列表格式（以 '- ' 开头），请检查文件内容\n"
                f"{'=' * 60}"
            )
            raise ValueError(f"YAML 文件格式错误: 顶层必须是列表，请检查文件 {file}")

        # ── 结构化校验 ──
        CaseValidator().validate(data, file_path=file)

        # ── 数据转换 ──
        if len(data) <= 1:
            yam_data = data[0]
            base_info = yam_data.get('baseInfo')
            for ts in yam_data.get('testCase'):
                param = [base_info, ts]
                testcase_list.append(param)
            return testcase_list
        else:
            return data

    except CaseValidationError:
        raise
    except UnicodeDecodeError as e:
        logs.error(f"[{file}]文件编码格式错误，请确保 YAML 文件编码为 UTF-8")
        raise RuntimeError(
            f"YAML 文件编码错误 [{file}]: 请使用 UTF-8 编码保存文件"
        ) from e
    except FileNotFoundError as e:
        logs.error(f'[{file}]文件未找到，请检查路径是否正确')
        raise FileNotFoundError(f"测试用例文件不存在: {file}") from e
    except yaml.YAMLError as e:
        logs.error(f"[{file}] YAML 语法错误: {str(e)}")
        raise RuntimeError(
            f"YAML 语法错误 [{file}]: {e}"
        ) from e
    except ValueError:
        raise
    except Exception as e:
        logs.error(f'获取【{file}】文件数据时出现未知错误: {str(e)}')
        raise RuntimeError(
            f"读取 YAML 文件时发生未知错误 [{file}]: {e}"
        ) from e


class ReadYamlData:
    """读写接口的YAML格式测试数据"""

    def __init__(self, yaml_file=None):
        if yaml_file is not None:
            self.yaml_file = yaml_file
        else:
            pass
        self.conf = OperationConfig()
        self.yaml_data = None

    @property
    def get_yaml_data(self):
        """
        获取测试用例yaml数据
        :param file: YAML文件
        :return: 返回list
        """
        # Loader=yaml.FullLoader表示加载完整的YAML语言，避免任意代码执行，无此参数控制台报Warning
        try:
            with open(self.yaml_file, 'r', encoding='utf-8') as f:
                self.yaml_data = yaml.safe_load(f)
                return self.yaml_data
        except Exception:
            logs.error(str(traceback.format_exc()))

    def write_yaml_data(self, value):
        """
        写入数据需为dict，allow_unicode=True表示写入中文，sort_keys按顺序写入
        写入YAML文件数据,主要用于接口关联
        并发模式下写入 worker 隔离的 extract 文件，避免数据串扰
        :param value: 写入数据，必须用dict
        :return:
        """
        if _using_xdist():
            from common.isolated_data import IsolatedExtractStore
            store = IsolatedExtractStore()
            store.write(value)
            return

        file = None
        file_path = FILE_PATH['EXTRACT']
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        try:
            file = open(file_path, 'a', encoding='utf-8')
            if isinstance(value, dict):
                write_data = yaml.dump(value, allow_unicode=True, sort_keys=False)
                file.write(write_data)
            else:
                logs.info('写入[extract.yaml]的数据必须为dict格式')
        except Exception:
            logs.error(str(traceback.format_exc()))
        finally:
            if file:
                file.close()

    def clear_yaml_data(self):
        """
        清空extract.yaml文件数据
        :param filename: yaml文件名
        :return:
        """
        with open(FILE_PATH['EXTRACT'], 'w') as f:
            f.truncate()

    def get_extract_yaml(self, node_name, second_node_name=None):
        """
        用于读取接口提取的变量值
        并发模式下从 worker 隔离的 extract 文件读取
        :param node_name:
        :return:
        """
        # xdist 模式下使用隔离存储读取
        if _using_xdist():
            from common.isolated_data import IsolatedExtractStore
            store = IsolatedExtractStore()
            result = store.read(node_name, second_node_name)
            if result is not None:
                return result
            logs.error(f"【extract_{get_worker_id()}.yaml】没有找到：{node_name}")
            return None   # xdist 模式下不走旧路径

        if os.path.exists(FILE_PATH['EXTRACT']):
            pass
        else:
            logs.error('extract.yaml不存在')
            file = open(FILE_PATH['EXTRACT'], 'w')
            file.close()
            logs.info('extract.yaml创建成功！')
        try:
            with open(FILE_PATH['EXTRACT'], 'r', encoding='utf-8') as rf:
                ext_data = yaml.safe_load(rf)
                if ext_data is None:
                    logs.error(f"【extract.yaml】文件为空")
                    return None
                if second_node_name is None:
                    return ext_data[node_name]
                else:
                    return ext_data[node_name][second_node_name]
        except Exception as e:
            logs.error(f"【extract.yaml】没有找到：{node_name},--%s" % e)

    def get_testCase_baseInfo(self, case_info):
        """
        获取testcase yaml文件的baseInfo数据
        :param case_info: yaml数据，dict类型
        :return:
        """
        pass

    def get_method(self):
        """
        :param self:
        :return:
        """
        yal_data = self.get_yaml_data()
        metd = yal_data[0].get('method')
        return metd

    def get_request_parame(self):
        """
        获取yaml测试数据中的请求参数
        :return:
        """
        data_list = []
        yaml_data = self.get_yaml_data()
        del yaml_data[0]
        for da in yaml_data:
            data_list.append(da)
        return data_list
