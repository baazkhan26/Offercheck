"""Calls the Produck router through its MCP server (Code Mode `execute` tool)."""
import asyncio
import json
import os

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

MCP_URL = "https://agentic.tryproduck.com/mcp"
_cache: dict[str, dict] = {}  # saves credits while testing; cleared on restart


class ProduckError(Exception):
    pass


async def _execute(code: str) -> str:
    headers = {"Authorization": f"Bearer {os.getenv('PRODUCK_API_KEY', '')}"}
    url = os.getenv("PRODUCK_MCP_URL") or MCP_URL
    async with streamablehttp_client(url, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("execute", {"code": code})
    text = "\n".join(c.text for c in result.content if c.type == "text")
    if result.isError:
        raise ProduckError("execute failed")
    return text


async def call(client, route_id: str, **parts) -> dict:
    """Run a route and return the provider's response body. `client` is unused."""
    # JSON encoding keeps untrusted values (such as a company name) as data, not code
    payload = json.dumps({"route_id": route_id, **parts}, sort_keys=True)
    if payload in _cache:
        return _cache[payload]
    try:
        text = await asyncio.wait_for(
            _execute(f"async () => {{ return await produck.call({payload}); }}"), 45)
        data = json.loads(text)
        if "result" in data and "body" not in data:
            data = data["result"]
        body, status = data["body"], data.get("status")
    except ProduckError:
        raise
    except Exception as error:  # network, protocol or unexpected reply
        raise ProduckError(type(error).__name__) from None
    if not isinstance(body, dict) or (isinstance(status, int) and status >= 400):
        raise ProduckError("the provider returned an error")
    if len(_cache) >= 200:
        _cache.clear()
    _cache[payload] = body
    return body
