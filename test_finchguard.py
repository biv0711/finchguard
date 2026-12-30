import asyncio
import os
import unittest
from unittest.mock import AsyncMock, patch

import finchguard as fg


class Policy(unittest.TestCase):
    def test_services(self):
        for h in [
            "api.anthropic.com",
            "claude.ai",
            "registry.npmjs.org",
            "github.com",
            "notsift.com",
        ]:
            self.assertTrue(fg.permitted(h), h)

    def test_boundaries(self):
        for h in [
            "s-cdn.anthropic.com",
            "a-api.anthropic.com",
            "a-cdn.anthropic.com",
            "o1158394.ingest.us.sentry.io",
            "new.claude.ai",
            "cdn.sift.com",
            "statsig.com",
            "127.0.0.1",
            "localhost",
            "0177.0.0.1",
            "bad..example.org",
        ]:
            self.assertFalse(fg.permitted(h), h)

    def test_environment_scoped(self):
        with patch.dict(os.environ, {}, clear=True):
            env = fg.environment(1234)
            self.assertEqual(env["https_proxy"], "http://127.0.0.1:1234")
            self.assertEqual(env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"], "1")
            self.assertNotIn("HTTPS_PROXY", os.environ)

    def test_existing_proxy(self):
        with (
            patch.dict(os.environ, {"HTTPS_PROXY": "http://example.org"}),
            self.assertRaises(SystemExit),
        ):
            fg.environment(1234)


class Tunnel(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.server = await asyncio.start_server(fg.handle, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()

    async def request(self, line):
        r, w = await asyncio.open_connection("127.0.0.1", self.port)
        w.write((line + " HTTP/1.1\r\n\r\n").encode())
        await w.drain()
        return r, w

    async def test_denied_before_resolution(self):
        with patch.object(fg, "connect", new_callable=AsyncMock) as dial:
            for line in [
                "CONNECT S-CDN.Anthropic.COM.:443",
                "CONNECT api.anthropic.com:80",
                "GET /",
                "CONNECT a@api.anthropic.com:443",
                "CONNECT statsig.com:443",
            ]:
                r, w = await self.request(line)
                self.assertIn(b"403", await r.readline())
                w.close()
                await w.wait_closed()
            dial.assert_not_awaited()

    async def test_private_resolution(self):
        with (
            patch.object(
                asyncio.get_running_loop(),
                "getaddrinfo",
                return_value=[(2, 1, 6, "", ("127.0.0.1", 443))],
            ),
            self.assertRaises(OSError),
        ):
            await fg.connect("example.org")

    async def test_relay(self):
        async def echo(r, w):
            try:
                w.write(await r.readexactly(4))
                await w.drain()
            finally:
                w.close()

        async with await asyncio.start_server(echo, "127.0.0.1", 0) as backend:

            async def dial(host):
                self.assertEqual(host, "api.anthropic.com")
                return await asyncio.open_connection(
                    "127.0.0.1", backend.sockets[0].getsockname()[1]
                )

            with patch.object(fg, "connect", dial):
                r, w = await self.request("CONNECT api.anthropic.com:443")
                self.assertIn(b"200", await r.readuntil(b"\r\n\r\n"))
                w.write(b"ping")
                self.assertEqual(await r.readexactly(4), b"ping")
                w.close()
                await w.wait_closed()
