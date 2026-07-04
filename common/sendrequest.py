import json
import warnings

import allure
import requests
import urllib3

from common.http_client import HttpClient, HttpClientError
from common.readyaml import ReadYamlData
from common.recordlog import logs
from conf import setting


class SendRequest:
    """发送接口请求，内部委托 HttpClient 统一处理"""

    def __init__(self, cookie=None):
        self.cookie = cookie
        self.read = ReadYamlData()
        self._client = HttpClient()

    # ── 兼容旧接口（内部委托 HttpClient）──

    def get(self, url, data, header):
        """[已废弃] 请使用 run_main()，该方法仅保留向后兼容"""
        warnings.warn("SendRequest.get() 已废弃，请使用 run_main()", DeprecationWarning, stacklevel=2)
        try:
            return self._client.request("GET", url, headers=header, data=data,
                                        cookies=self.cookie, timeout=setting.API_TIMEOUT)
        except HttpClientError:
            return None

    def post(self, url, data, header):
        """[已废弃] 请使用 run_main()，该方法仅保留向后兼容"""
        warnings.warn("SendRequest.post() 已废弃，请使用 run_main()", DeprecationWarning, stacklevel=2)
        try:
            return self._client.request("POST", url, headers=header, data=data,
                                        cookies=self.cookie, timeout=setting.API_TIMEOUT)
        except HttpClientError:
            return None

    # ── 核心入口（签名不变）──

    def run_main(self, name, url, case_name, header, method, cookies=None, file=None, **kwargs):
        """
        接口请求主入口。

        :param name:       接口名称（用于日志/Allure）
        :param url:        完整请求地址
        :param case_name:  测试用例名称
        :param header:     请求头
        :param method:     HTTP 方法
        :param cookies:    Cookie（可选）
        :param file:       上传文件（可选）
        :param kwargs:     请求参数（data/json/params 等）
        :return:           requests.Response 对象
        :raises HttpClientError: 请求失败时抛出
        """
        # ── 业务级请求日志 + Allure 附加（保留现有逻辑）──
        try:
            logs.info('接口名称：%s' % name)
            logs.info('请求地址：%s' % url)
            logs.info('请求方式：%s' % method)
            logs.info('测试用例名称：%s' % case_name)
            logs.info('请求头：%s' % header)
            logs.info('Cookie：%s' % cookies)
            req_params = json.dumps(kwargs, ensure_ascii=False)
            if "data" in kwargs:
                allure.attach(req_params, '请求参数', allure.attachment_type.TEXT)
                logs.info("请求参数：%s" % kwargs)
            elif "json" in kwargs:
                allure.attach(req_params, '请求参数', allure.attachment_type.TEXT)
                logs.info("请求参数：%s" % kwargs)
            elif "params" in kwargs:
                allure.attach(req_params, '请求参数', allure.attachment_type.TEXT)
                logs.info("请求参数：%s" % kwargs)
        except Exception as e:
            logs.error(e)

        # ── 委托 HttpClient 执行请求 ──
        try:
            # 清理 kwargs 中与显式参数冲突的 key，避免 "got multiple values" 错误
            for key in ("headers", "header", "cookies", "files", "file", "timeout", "verify"):
                kwargs.pop(key, None)

            response = self._client.request(
                method=method,
                url=url,
                headers=header,
                cookies=cookies,
                files=file,
                timeout=setting.API_TIMEOUT,
                verify=False,
                **kwargs,
            )
        except HttpClientError:
            raise  # 直接向上抛出，让 pytest 展示真实错误

        # ── Cookie 提取与持久化 ──
        set_cookie = requests.utils.dict_from_cookiejar(response.cookies)
        if set_cookie:
            cookie_dict = {'Cookie': set_cookie}
            self.read.write_yaml_data(cookie_dict)
            logs.info("cookie：%s" % cookie_dict)

        return response
