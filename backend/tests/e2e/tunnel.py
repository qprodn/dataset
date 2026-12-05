"""SSH 隧道：把本机的同名端口转到服务器的 127.0.0.1，经它访问服务器上的数据库和对象存储。"""

import socket
import subprocess
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from urllib.parse import urlsplit

from .config import StorageConfig

_READY_TIMEOUT = 30.0


class TunnelError(Exception):
    pass


def storage_ports(config: StorageConfig) -> list[int]:
    """E2E_DATABASE_URL 和 E2E_S3_ENDPOINT_URL 里的端口：隧道把它们原样转过去。"""
    ports: list[int] = []
    for name, url in (
        ("E2E_DATABASE_URL", config.database_url),
        ("E2E_S3_ENDPOINT_URL", config.s3_endpoint_url),
    ):
        try:
            port = urlsplit(url).port
        except ValueError:
            port = None
        if port is None:
            raise TunnelError(
                f"{name} 里没有端口。隧道按它里面的端口转发，主机写成 127.0.0.1、端口和线上一致。"
            )
        if port not in ports:
            ports.append(port)
    return ports


def _require_free(port: int) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        # 和 ssh 自己绑端口的做法一致：上一次隧道刚关掉、残留的 TIME_WAIT 连接不算占用。
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError as error:
            raise TunnelError(
                f"本机端口 {port} 已被占用（{error}）。可能是上次没关掉的隧道，"
                f"用 lsof -nP -iTCP:{port} -sTCP:LISTEN 找到进程关掉；"
                "也可能是本机自己的服务占着它，先停掉再重跑。"
            ) from error


def _connects(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def _ssh_output(process: subprocess.Popen[bytes]) -> str:
    if process.stderr is None:
        return ""
    return process.stderr.read().decode(errors="replace").strip()


def _wait_until_ready(
    process: subprocess.Popen[bytes], ports: Sequence[int], ssh_host: str
) -> None:
    deadline = time.monotonic() + _READY_TIMEOUT
    pending = set(ports)
    while True:
        code = process.poll()
        if code is not None:
            raise TunnelError(
                f"ssh {ssh_host} 退出了（退出码 {code}）：{_ssh_output(process)}\n"
                f"检查 ~/.ssh/config 里有没有别名 {ssh_host}、密钥能不能免密登录（隧道用 BatchMode，不会问密码）。"
            )
        pending = {port for port in pending if not _connects(port)}
        if not pending:
            return
        if time.monotonic() > deadline:
            raise TunnelError(
                f"等了 {int(_READY_TIMEOUT)} 秒，本机端口 {sorted(pending)} 还是连不上。"
                f"手动 ssh {ssh_host} 能登录吗？"
            )
        time.sleep(0.3)


@contextmanager
def open_tunnel(config: StorageConfig) -> Iterator[None]:
    """开隧道，两个端口都能连上才放行；退出时关掉，不留进程。"""
    ports = storage_ports(config)
    for port in ports:
        _require_free(port)
    command = [
        "ssh",
        "-N",
        "-o",
        "ExitOnForwardFailure=yes",
        "-o",
        "BatchMode=yes",
        "-o",
        "ServerAliveInterval=30",
    ]
    for port in ports:
        command += ["-L", f"127.0.0.1:{port}:127.0.0.1:{port}"]
    command.append(config.ssh_host)
    process = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    try:
        _wait_until_ready(process, ports, config.ssh_host)
        yield
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        if process.stderr is not None:
            process.stderr.close()
