import ast
import json
import re
import traceback
from json.decoder import JSONDecodeError

import allure
import jsonpath

from common.assertions import Assertions
from common.debugtalk import DebugTalk, ALLOWED_FUNCTIONS
from common.http_client import HttpClientError
from common.readyaml import get_testcase_yaml, ReadYamlData
from common.recordlog import logs
from common.sendrequest import SendRequest
from conf.environments import EnvironmentManager
from conf.operationConfig import OperationConfig
from conf.setting import FILE_PATH


class RequestBase:

    def __init__(self):
        self.run = SendRequest()
        self.conf = OperationConfig()
        self.read = ReadYamlData()
        self.asserts = Assertions()

    def replace_load(self, data):
        """yaml数据替换解析"""
        str_data = data
        if not isinstance(data, str):
            str_data = json.dumps(data, ensure_ascii=False)
            # print('从yaml文件获取的原始数据：', str_data)
        for i in range(str_data.count('${')):
            if '${' in str_data and '}' in str_data:
                start_index = str_data.index('$')
                end_index = str_data.index('}', start_index)
                ref_all_params = str_data[start_index:end_index + 1]
                # 取出yaml文件的函数名
                func_name = ref_all_params[2:ref_all_params.index("(")]
                # 取出函数里面的参数
                func_params = ref_all_params[ref_all_params.index("(") + 1:ref_all_params.index(")")]
                # 传入替换的参数获取对应的值,类的反射----getattr,setattr,del....
                # 安全检查：只允许调用白名单中的函数
                if func_name not in ALLOWED_FUNCTIONS:
                    logs.error(f'YAML 中调用了未授权的函数: {func_name}')
                    raise ValueError(f'函数 "{func_name}" 不在白名单中，禁止在 YAML 中调用')
                extract_data = getattr(DebugTalk(), func_name)(*func_params.split(',') if func_params else "")

                if extract_data and isinstance(extract_data, list):
                    extract_data = ','.join(e for e in extract_data)
                str_data = str_data.replace(ref_all_params, str(extract_data))
                # print('通过解析后替换的数据：', str_data)

        # 还原数据
        if data and isinstance(data, dict):
            data = json.loads(str_data)
        else:
            data = str_data
        return data

    @staticmethod
    def _handle_list_params(data_dict):
        """处理 yaml 测试用例请求参数为 list 的情况（修复：return 移到循环外）"""
        try:
            for key, value in data_dict.items():
                if isinstance(value, list):
                    data_dict[key] = ','.join(value).split(',')
            return data_dict
        except Exception:
            logs.error(str(traceback.format_exc()))
            return data_dict

    def specification_yaml_scenario(self, case_info):
        """
        业务场景测试入口：一次性获取 baseInfo，遍历 testCase 列表
        :param case_info: dict，包含 baseInfo 和 testCase 列表
        """
        from common.allure_helper import attach_json, attach_text, attach_response, attach_request

        params_type = ['params', 'data', 'json']
        cookie = None
        try:
            base_url = EnvironmentManager.get_current().api_host
            url = base_url + case_info["baseInfo"]["url"]
            api_name = case_info["baseInfo"]["api_name"]
            method = case_info["baseInfo"]["method"]
            header = self.replace_load(case_info["baseInfo"]["header"])
            try:
                cookie_str = self.replace_load(case_info["baseInfo"].get("cookies", ""))
                cookie = ast.literal_eval(cookie_str) if isinstance(cookie_str, str) else cookie_str
            except (KeyError, ValueError, SyntaxError):
                pass

            # [Step 1] 接口基础信息
            with allure.step("接口基础信息"):
                attach_json("base_info", case_info["baseInfo"])

            for tc in case_info["testCase"]:
                test_case_for_allure = dict(tc)  # 保存原始 testCase
                case_name = tc.pop("case_name")

                # [Step 2] 测试用例信息
                with allure.step("测试用例信息"):
                    attach_json("test_case", test_case_for_allure)

                val = self.replace_load(tc.get('validation'))
                tc['validation'] = val
                validation = ast.literal_eval(tc.pop('validation'))
                extract = tc.pop('extract', None)
                extract_lst = tc.pop('extract_list', None)
                for key, value in tc.items():
                    if key in params_type:
                        tc[key] = self.replace_load(value)
                self._handle_list_params(tc)
                file, files = tc.pop("files", None), None
                if file is not None:
                    for fk, fv in file.items():
                        files = {fk: open(fv, 'rb')}

                # [Step 3] 发送接口请求
                with allure.step("发送接口请求"):
                    attach_request(
                        "request_info", method, url,
                        headers=header, cookies=cookie,
                        data=tc.get('data'),
                        json_data=tc.get('json'),
                        params=tc.get('params'),
                    )
                    try:
                        res = self.run.run_main(name=api_name, url=url, case_name=case_name,
                                                header=header, cookies=cookie, method=method,
                                                file=files, **tc)
                    except HttpClientError as e:
                        attach_text("request_error", str(e))
                        raise

                # [Step 4] 响应结果
                with allure.step("响应结果"):
                    attach_response(res)
                    try:
                        res_json = json.loads(res.text)
                    except JSONDecodeError as js:
                        attach_text("json_decode_error", str(js))
                        attach_text("response_body_preview",
                                    res.text[:500] if res.text else "(空)")
                        raise js

                # [Step 5] 提取接口关联数据
                with allure.step("提取接口关联数据"):
                    extract_results = {}
                    if extract is not None:
                        results = self.extract_data(extract, res.text)
                        if results:
                            extract_results.update(results)
                    if extract_lst is not None:
                        results = self.extract_data_list(extract_lst, res.text)
                        if results:
                            extract_results.update(results)
                    if extract_results:
                        attach_json("extract_result", extract_results)
                    else:
                        attach_text("extract_result", "无提取变量")

                # [Step 6] 执行断言
                with allure.step("执行断言"):
                    attach_json("validation_rules", validation)
                    try:
                        self.asserts.assert_result(
                            validation, res_json, res.status_code,
                            response=res,
                            api_name=api_name,
                            case_name=case_name
                        )
                    except AssertionError as e:
                        attach_text("assertion_error", str(e))
                        raise

        except Exception as e:
            logs.error(e)
            raise e

    def specification_yaml(self, base_info, test_case):
        """
        接口请求处理基本方法
        :param base_info: yaml文件里面的baseInfo
        :param test_case: yaml文件里面的testCase
        :return:
        """
        from common.allure_helper import attach_json, attach_text, attach_response, attach_request

        test_case_for_allure = dict(test_case)  # 保存原始 test_case 用于 Allure

        try:
            params_type = ['data', 'json', 'params']
            url_host = EnvironmentManager.get_current().api_host
            api_name = base_info['api_name']
            url = url_host + base_info['url']
            method = base_info['method']
            header = self.replace_load(base_info['header'])
            # 处理cookie（使用 ast.literal_eval 替代 eval，安全解析 Python 字面量）
            cookie = None
            if base_info.get('cookies') is not None:
                cookie_str = self.replace_load(base_info['cookies'])
                try:
                    cookie = ast.literal_eval(cookie_str) if isinstance(cookie_str, str) else cookie_str
                except (ValueError, SyntaxError):
                    logs.error(f'Cookie 解析失败，格式不正确: {cookie_str}')
                    raise

            # [Step 1] 接口基础信息
            with allure.step("接口基础信息"):
                attach_json("base_info", base_info)

            case_name = test_case.pop('case_name')

            # [Step 2] 测试用例信息
            with allure.step("测试用例信息"):
                attach_json("test_case", test_case_for_allure)

            # 处理断言（使用 ast.literal_eval 替代 eval，安全解析 Python 字面量）
            val = self.replace_load(test_case.get('validation'))
            test_case['validation'] = val
            validation = ast.literal_eval(test_case.pop('validation'))
            # 处理参数提取
            extract = test_case.pop('extract', None)
            extract_list = test_case.pop('extract_list', None)
            # 处理接口的请求参数
            for key, value in test_case.items():
                if key in params_type:
                    test_case[key] = self.replace_load(value)

            # 处理文件上传接口
            file, files = test_case.pop('files', None), None
            if file is not None:
                for fk, fv in file.items():
                    files = {fk: open(fv, mode='rb')}

            # [Step 3] 发送接口请求
            with allure.step("发送接口请求"):
                attach_request(
                    "request_info", method, url,
                    headers=header, cookies=cookie,
                    data=test_case.get('data'),
                    json_data=test_case.get('json'),
                    params=test_case.get('params'),
                )
                try:
                    res = self.run.run_main(name=api_name, url=url, case_name=case_name, header=header, method=method,
                                            file=files, cookies=cookie, **test_case)
                except HttpClientError as e:
                    attach_text("request_error", str(e))
                    raise

            # [Step 4] 响应结果
            with allure.step("响应结果"):
                attach_response(res)
                try:
                    res_json = json.loads(res.text)  # 把json格式转换成字典字典
                except JSONDecodeError as js:
                    attach_text("json_decode_error", str(js))
                    attach_text("response_body_preview",
                                res.text[:500] if res.text else "(空)")
                    raise js

            # [Step 5] 提取接口关联数据
            with allure.step("提取接口关联数据"):
                extract_results = {}
                if extract is not None:
                    results = self.extract_data(extract, res.text)
                    if results:
                        extract_results.update(results)
                if extract_list is not None:
                    results = self.extract_data_list(extract_list, res.text)
                    if results:
                        extract_results.update(results)
                if extract_results:
                    attach_json("extract_result", extract_results)
                else:
                    attach_text("extract_result", "无提取变量")

            # [Step 6] 执行断言
            with allure.step("执行断言"):
                attach_json("validation_rules", validation)
                try:
                    self.asserts.assert_result(
                        validation, res_json, res.status_code,
                        response=res,
                        api_name=api_name,
                        case_name=case_name
                    )
                except AssertionError as e:
                    attach_text("assertion_error", str(e))
                    raise

        except Exception as e:
            raise e

    @classmethod
    def allure_attach_response(cls, response):
        if isinstance(response, dict):
            allure_response = json.dumps(response, ensure_ascii=False, indent=4)
        else:
            allure_response = response
        return allure_response

    def extract_data(self, testcase_extarct, response):
        """
        提取接口的返回值，支持正则表达式和json提取器
        :param testcase_extarct: testcase文件yaml中的extract值
        :param response: 接口的实际返回值
        :return: dict，本次提取到的所有 {key: value}
        """
        results = {}
        try:
            pattern_lst = ['(.*?)', '(.+?)', r'(\d)', r'(\d*)']
            for key, value in testcase_extarct.items():

                # 处理正则表达式提取
                for pat in pattern_lst:
                    if pat in value:
                        ext_lst = re.search(value, response)
                        if pat in [r'(\d+)', r'(\d*)']:
                            extract_data = {key: int(ext_lst.group(1))}
                        else:
                            extract_data = {key: ext_lst.group(1)}
                        self.read.write_yaml_data(extract_data)
                        results.update(extract_data)
                # 处理json提取参数
                if '$' in value:
                    ext_json = jsonpath.jsonpath(json.loads(response), value)[0]
                    if ext_json:
                        extarct_data = {key: ext_json}
                        logs.info('提取接口的返回值：', extarct_data)
                    else:
                        extarct_data = {key: '未提取到数据，请检查接口返回值是否为空！'}
                    self.read.write_yaml_data(extarct_data)
                    results.update(extarct_data)
        except Exception as e:
            logs.error(e)
        return results

    def extract_data_list(self, testcase_extract_list, response):
        """
        提取多个参数，支持正则表达式和json提取，提取结果以列表形式返回
        :param testcase_extract_list: yaml文件中的extract_list信息
        :param response: 接口的实际返回值,str类型
        :return: dict，本次提取到的所有 {key: value}
        """
        results = {}
        try:
            for key, value in testcase_extract_list.items():
                if "(.+?)" in value or "(.*?)" in value:
                    ext_list = re.findall(value, response, re.S)
                    if ext_list:
                        extract_date = {key: ext_list}
                        logs.info('正则提取到的参数：%s' % extract_date)
                        self.read.write_yaml_data(extract_date)
                        results.update(extract_date)
                if "$" in value:
                    # 增加提取判断，有些返回结果为空提取不到，给一个默认值
                    ext_json = jsonpath.jsonpath(json.loads(response), value)
                    if ext_json:
                        extract_date = {key: ext_json}
                    else:
                        extract_date = {key: "未提取到数据，该接口返回结果可能为空"}
                    logs.info('json提取到参数：%s' % extract_date)
                    self.read.write_yaml_data(extract_date)
                    results.update(extract_date)
        except (jsonpath.JSONPathError, JSONDecodeError, re.error, KeyError, TypeError, AttributeError) as e:
            logs.error(f'接口返回值提取异常: {e}，请检查yaml文件extract_list表达式是否正确！')
        return results


if __name__ == '__main__':
    case_info = get_testcase_yaml(FILE_PATH['YAML'] + '/LoginAPI/login.yaml')[0]
    # print(case_info)
    req = RequestBase()
    # res = req.specification_yaml(case_info)
    res = req.specification_yaml(case_info)
    print(res)
