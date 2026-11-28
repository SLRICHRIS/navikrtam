"""Loopback-only drill proxy. Set DRILL_VIEWER and DRILL_PASSWORD in the child environment."""
import argparse
import asyncio
import base64
import hmac
import os

from aiohttp import ClientSession, ClientTimeout, DummyCookieJar, WSMsgType, web
from multidict import CIMultiDict
from yarl import URL

HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te",
       "trailer", "transfer-encoding", "upgrade"}


def headers(source, extra=()):
    hidden = HOP | set(extra) | {v.strip().lower() for v in source.get("Connection", "").split(",")}
    return CIMultiDict((k, v) for k, v in source.items() if k.lower() not in hidden)


async def relay(source, target):
    async for msg in source:
        if msg.type == WSMsgType.TEXT:
            await target.send_str(msg.data)
        elif msg.type == WSMsgType.BINARY:
            await target.send_bytes(msg.data)
        elif msg.type == WSMsgType.ERROR:
            break


def create_app(upstream, viewer, password):
    upstream = URL(upstream)
    if upstream.scheme != "http" or upstream.host != "127.0.0.1" or upstream.path != "/" or upstream.user or upstream.query or upstream.fragment:
        raise ValueError("Upstream must be a loopback HTTP origin")
    if not viewer or not password or ":" in viewer:
        raise ValueError("Test viewer username and password are required")
    expected = b"Basic " + base64.b64encode(f"{viewer}:{password}".encode())
    session_key = web.AppKey("upstream", ClientSession)
    app = web.Application(client_max_size=8*1024*1024)

    async def session(app):
        async with ClientSession(cookie_jar=DummyCookieJar(), auto_decompress=False,
                                 timeout=ClientTimeout(total=60)) as client:
            app[session_key] = client
            yield
    app.cleanup_ctx.append(session)

    async def proxy(req):
        auth = req.headers.get("Authorization", "").encode("utf-8")
        if not hmac.compare_digest(auth, expected):
            return web.Response(status=401, headers={"WWW-Authenticate": 'Basic realm="staging drill"',
                                                     "Cache-Control": "no-store"})
        # Concatenation retains the fixed upstream authority even for a path starting with //.
        url = URL(str(upstream.origin()) + req.rel_url.raw_path_qs, encoded=True)
        forwarding = headers(req.headers, {"host", "authorization", "forwarded",
                                           "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto"})
        client = req.app[session_key]
        if req.headers.get("Upgrade", "").lower() == "websocket":
            protocol_header = req.headers.get("Sec-WebSocket-Protocol", "")
            protocols = [v.strip() for v in protocol_header.split(",") if v.strip()]
            ws_headers = CIMultiDict((k,v) for k,v in forwarding.items() if not k.lower().startswith("sec-websocket-"))
            if "Origin" in ws_headers:
                ws_headers["Origin"] = str(upstream.origin())
            async with client.ws_connect(url, headers=ws_headers, protocols=protocols,
                                         max_msg_size=64*1024*1024) as back:
                front = web.WebSocketResponse(protocols=[back.protocol] if back.protocol else [],
                                              max_msg_size=64*1024*1024)
                await front.prepare(req)
                tasks = [asyncio.create_task(relay(front, back)), asyncio.create_task(relay(back, front))]
                try:
                    await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                finally:
                    for task in tasks:
                        task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)
                    await front.close()
                return front
        async with client.request(req.method, url, data=await req.read(), headers=forwarding,
                                  allow_redirects=False) as resp:
            return web.Response(status=resp.status, headers=headers(resp.headers), body=await resp.read())

    app.router.add_route("*", "/{path:.*}", proxy)
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", required=True)
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    web.run_app(create_app(args.upstream, os.environ["DRILL_VIEWER"], os.environ["DRILL_PASSWORD"]),
                host="127.0.0.1", port=args.port, access_log=None, print=None)
