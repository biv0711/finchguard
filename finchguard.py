#!/usr/bin/env python3
"""Session-scoped HTTPS CONNECT filter for Claude Code."""

import asyncio
import ipaddress
import os
import re
import socket
import sys
from collections import Counter

ALLOW = {
    "api.anthropic.com",
    "claude.ai",
    "platform.claude.com",
    "console.anthropic.com",
    "auth.anthropic.com",
    "auth.claude.com",
}
RESTRICT = (
    "anthropic.com",
    "claude.ai",
    "claude.com",
    "sift.com",
    "siftscience.com",
    "sentry.io",
    "statsig.com",
    "statsigapi.net",
    "segment.io",
    "segment.com",
    "datadoghq.com",
    "browser-intake-datadoghq.com",
)
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
COUNTS = Counter()


def permitted(host):
    labels = host.split(".")
    if len(labels) < 2 or len(host) > 253 or not all(map(LABEL.fullmatch, labels)):
        return False
    if not labels[-1].isalpha():
        return False
    return host in ALLOW or not any(
        host == d or host.endswith("." + d) for d in RESTRICT
    )


async def connect(host):
    # Resolve once. Dial the checked numeric address, never a second DNS lookup.
    records = await asyncio.get_running_loop().getaddrinfo(
        host, 443, type=socket.SOCK_STREAM
    )
    for family, _, _, _, address in records:
        ip = ipaddress.ip_address(address[0])
        if not ip.is_global or ip.is_multicast or getattr(ip, "ipv4_mapped", None):
            continue
        try:
            return await asyncio.wait_for(
                asyncio.open_connection(str(ip), 443, family=family), 5
            )
        except (TimeoutError, OSError):
            continue
    raise OSError("No reachable public address")


async def relay(reader, writer):
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()


async def handle(r, w):
    upstream = None
    try:
        header = await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 10)
        match = re.fullmatch(
            rb"CONNECT ([a-zA-Z0-9.-]+):443 HTTP/1\.[01]", header.split(b"\r\n", 1)[0]
        )
        host = match[1].decode().lower().removesuffix(".") if match else ""
        if not permitted(host):
            COUNTS["blocked"] += 1
            w.write(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n")
            return
        try:
            remote, upstream = await asyncio.wait_for(connect(host), 15)
        except (TimeoutError, OSError):
            COUNTS["failed"] += 1
            w.write(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
            return
        COUNTS["api" if host == "api.anthropic.com" else "other"] += 1
        w.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        tasks = [
            asyncio.create_task(relay(r, upstream)),
            asyncio.create_task(relay(remote, w)),
        ]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    except (
        TimeoutError,
        OSError,
        asyncio.IncompleteReadError,
        asyncio.LimitOverrunError,
    ):
        pass
    finally:
        if upstream:
            upstream.close()
        w.close()


def environment(port):
    env = os.environ.copy()
    if any(
        env.get(k)
        for k in (
            "HTTPS_PROXY",
            "HTTP_PROXY",
            "https_proxy",
            "http_proxy",
            "ALL_PROXY",
            "all_proxy",
        )
    ):
        raise SystemExit("Existing proxy detected. FinchGuard does not chain proxies.")
    url = f"http://127.0.0.1:{port}"
    env.update(
        https_proxy=url,
        HTTPS_PROXY=url,
        NO_PROXY="localhost,127.0.0.1,::1",
        no_proxy="localhost,127.0.0.1,::1",
        CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
        CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL="1",
    )
    return env


async def main(args):
    async with await asyncio.start_server(
        handle, "127.0.0.1", 0, limit=16384
    ) as server:
        port = server.sockets[0].getsockname()[1]
        proc = await asyncio.create_subprocess_exec(
            "claude", *args, env=environment(port)
        )
        try:
            return await proc.wait()
        finally:
            if proc.returncode is None:
                try:
                    proc.terminate()
                except ProcessLookupError:
                    pass
            if os.getenv("FINCHGUARD_STATS") == "1":
                print(
                    "FinchGuard tunnels: "
                    + " ".join(
                        f"{k}={COUNTS[k]}"
                        for k in ("api", "other", "blocked", "failed")
                    ),
                    file=sys.stderr,
                )


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main(sys.argv[1:])))
    except KeyboardInterrupt:
        sys.exit(130)
    except FileNotFoundError:
        sys.exit("Install Claude Code and ensure claude is on PATH.")
