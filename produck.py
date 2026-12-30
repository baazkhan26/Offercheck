"""Small async client for POST /call on the Produck router."""
import json
import os

import httpx

BASE_URL = "https://agentic.tryproduck.com/api/v1"
_cache: dict[str, dict] = {}  # saves credits while testing; cleared on restart


class ProduckError(Exception):
    pass


async def call(client: httpx.AsyncClient, route_id: str, **parts) -> dict:
    """Run a route and return the provider's response body."""
    payload = {"route_id": route_id, **parts}
    key = json.dumps(payload, sort_keys=True)
    if key in _cache:
        return _cache[key]
    try:
        response = await client.post(
            f"{BASE_URL}/call", json=payload,
            headers={"Authorization": f"Bearer {os.getenv('PRODUCK_API_KEY', '')}"})
        response.raise_for_status()
        data = response.json()
        body = data["body"]
        status = data.get("status")
    except httpx.HTTPStatusError as error:
        raise ProduckError(f"HTTP {error.response.status_code}") from None
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        raise ProduckError(type(error).__name__) from None
    if not isinstance(body, dict) or (isinstance(status, int) and status >= 400):
        raise ProduckError("the provider returned an error")
    if len(_cache) >= 200:
        _cache.clear()
    _cache[key] = body
    return body
