"""仅将指定宿主网卡的两个管理端口透明转发到原有回环服务。"""
from __future__ import annotations

import argparse
import asyncio
import functools
import ipaddress
import logging
import os
import signal
import urllib.error
import urllib.request

PORTS: tuple[int, ...] = (19130, 19117)  # 用户明确授权的两个固定管理端口。
BIND_IP: str = os.environ['NAS_ADMIN_BIND_IP']  # 实际宿主网卡IPv4，不能使用通配或回环地址。
MAX_CONNECTIONS: int = int(os.environ.get('NAS_ADMIN_MAX_CONNECTIONS', '128'))  # 两个入口合计的并发连接上限。
IDLE_TIMEOUT: int = int(os.environ.get('NAS_ADMIN_IDLE_TIMEOUT', '300'))  # 单方向读取允许的最长空闲秒数。
ACTIVE: int = 0  # 当前事件循环中的活动转发连接数量。


async def pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """按固定缓冲转发原始字节，保留HTTP、WebSocket和TCP半关闭语义。"""
    while data := await asyncio.wait_for(reader.read(65536), IDLE_TIMEOUT):
        writer.write(data)
        await writer.drain()
    if writer.can_write_eof():
        writer.write_eof()


async def forward(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, port: int) -> None:
    """只连接同端口的宿主回环后端，不允许客户端选择其他地址。"""
    global ACTIVE
    if ACTIVE >= MAX_CONNECTIONS:
        writer.close()
        return
    ACTIVE += 1
    backend_writer: asyncio.StreamWriter | None = None
    tasks: list[asyncio.Task[None]] = []
    try:
        backend_reader, backend_writer = await asyncio.wait_for(asyncio.open_connection('127.0.0.1', port), 5)
        tasks = [asyncio.create_task(pipe(reader, backend_writer)), asyncio.create_task(pipe(backend_reader, writer))]
        await asyncio.gather(*tasks)
    except (OSError, asyncio.TimeoutError) as error:
        logging.info('管理入口连接结束，端口=%d，原因=%s', port, type(error).__name__)
    finally:
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        for stream in (writer, backend_writer):
            if stream is not None:
                stream.close()
        ACTIVE -= 1


async def serve() -> None:
    """绑定实际网卡地址并响应容器停止信号，不接触任何业务数据。"""
    servers: list[asyncio.Server] = []
    stopped: asyncio.Event = asyncio.Event()
    loop: asyncio.AbstractEventLoop = asyncio.get_running_loop()
    for number in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(number, stopped.set)
    try:
        for port in PORTS:
            servers.append(await asyncio.start_server(functools.partial(forward, port=port), BIND_IP, port, limit=65536, backlog=128))
            logging.info('管理公网入口已启动，端口=%d，后端为同端口宿主回环', port)
        await stopped.wait()
    finally:
        for server in servers:
            server.close()
        for server in servers:
            await server.wait_closed()


def health_check() -> None:
    """通过实际入口读取两个后端HTTP状态，认证响应也视为服务存活。"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for port in PORTS:
        try:
            with opener.open('http://' + BIND_IP + ':' + str(port) + '/', timeout=3) as response:
                assert response.status < 500
        except urllib.error.HTTPError as error:
            if error.code >= 500:
                raise


def main() -> None:
    """校验部署参数并启动固定转发或健康检查。"""
    address: ipaddress.IPv4Address = ipaddress.IPv4Address(BIND_IP)
    assert not address.is_unspecified and not address.is_loopback and not address.is_multicast
    assert 1 <= MAX_CONNECTIONS <= 1024 and 10 <= IDLE_TIMEOUT <= 3600
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--health', action='store_true', help='验证两个固定HTTP入口后退出')
    args: argparse.Namespace = parser.parse_args()
    if args.health:
        health_check()
    else:
        logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
        asyncio.run(serve())


if __name__ == '__main__':
    main()
