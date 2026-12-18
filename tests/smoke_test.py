"""Lokaler Smoke-Test gegen den Spielzeug-Server (Referenzclient mit Elicitation).

Start:  python server.py &   dann   python tests/smoke_test.py [URL]
Prüft: Tools, list_changed nach select_server, Elicitation (accept und decline).
"""

import asyncio
import json
import sys

from mcp import ClientSession, types
from mcp.client.streamable_http import streamable_http_client

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/mcp"
changed = asyncio.Event()
decision = {"approve": True}


async def on_message(msg) -> None:
    if getattr(msg, "method", None) == "notifications/tools/list_changed":
        changed.set()


async def on_elicit(context, params: types.ElicitRequestParams):
    print("  [client] Elicitation:", params.message, "->", decision)
    return types.ElicitResult(action="accept", content=decision)


async def names(s: ClientSession) -> list[str]:
    return sorted(t.name for t in (await s.list_tools()).tools)


async def main() -> None:
    async with streamable_http_client(URL) as streams:
        read, write = streams[0], streams[1]
        async with ClientSession(
            read, write, elicitation_callback=on_elicit, message_handler=on_message
        ) as s:
            await s.initialize()
            print("Tools vorher:", await names(s))

            r = await s.call_tool("whoami", {})
            print("whoami:", json.loads(r.content[0].text)["client_capabilities"])

            await s.call_tool("select_server", {"name": "alpha"})
            await asyncio.wait_for(changed.wait(), 5)
            after = await names(s)
            print("list_changed erhalten. Tools nachher:", after)
            assert "alpha_hello" in after

            for approve in (True, False):
                decision["approve"] = approve
                r = await s.call_tool("risky_action", {"target": "agent-42"})
                print(f"risky_action approve={approve}:", r.content[0].text)
    print("OK")


asyncio.run(main())
