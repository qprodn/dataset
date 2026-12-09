"""全流程测试用的 HTTP 客户端：请求都发到入口地址下，不跟随重定向。"""

from typing import Any

import httpx

DEFAULT_TIMEOUT = 30.0
_SLOWEST_BYTES_PER_SECOND = 256 * 1024
_MAX_BODY_SHOWN = 2000


class ApiError(AssertionError):
    """请求没拿到响应，或者状态码不是期望的。"""


def timeout_for(size_bytes: int) -> float:
    """导入和下载的超时：30 秒打底，再按每秒至少传 256 KiB 放宽。"""
    return DEFAULT_TIMEOUT + size_bytes / _SLOWEST_BYTES_PER_SECOND


def describe(response: httpx.Response) -> str:
    """一次请求的方法、地址、状态码和响应体，请求出错时输出。"""
    body = response.text
    if len(body) > _MAX_BODY_SHOWN:
        body = f"{body[:_MAX_BODY_SHOWN]}…（响应体共 {len(response.content)} 字节）"
    request = response.request
    return f"{request.method} {request.url} -> {response.status_code}\n{body}"


class Api:
    """入口地址下的 HTTP 客户端。路径都是入口之后的部分，例如 /projects。"""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(follow_redirects=False, timeout=DEFAULT_TIMEOUT)

    def close(self) -> None:
        self._client.close()

    def request(
        self,
        method: str,
        path: str,
        *,
        size_bytes: int = 0,
        timeout: float | None = None,
        **kwargs: Any,
    ) -> httpx.Response:
        """发一个请求。size_bytes 是请求或响应里文件的大小，超时按它放宽。

        `timeout` 给真正调模型的接口用：后端自己的模型超时是 120 秒，30 秒的
        普通请求超时撑不住。
        """
        url = self.base_url + path
        effective = timeout_for(size_bytes) if timeout is None else timeout
        try:
            return self._client.request(method, url, timeout=effective, **kwargs)
        except httpx.HTTPError as error:
            raise ApiError(
                f"{method} {url} 没有拿到响应：{type(error).__name__}: {error}"
            ) from error

    def get(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("POST", path, **kwargs)

    def put(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("PUT", path, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("PATCH", path, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("DELETE", path, **kwargs)

    @staticmethod
    def expect(response: httpx.Response, status: int) -> httpx.Response:
        """状态码不是期望的就失败，并输出方法、地址、状态码和响应体。"""
        if response.status_code != status:
            raise ApiError(f"期望 {status}，实际是：\n{describe(response)}")
        return response
