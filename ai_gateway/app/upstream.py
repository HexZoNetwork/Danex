import asyncio
import json
from typing import Any, Dict, List, Optional

import httpx

from . import config


class UpstreamError(Exception):
    pass


def _headers() -> Dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if config.UPSTREAM_KEY:
        headers["Authorization"] = f"Bearer {config.UPSTREAM_KEY}"
        headers["x-api-key"] = config.UPSTREAM_KEY
    return headers


async def _post(payload: Dict[str, Any], timeout: Optional[int] = None) -> Dict[str, Any]:
    last_error: Optional[Exception] = None
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=timeout or config.UPSTREAM_TIMEOUT) as client:
                response = await client.post(
                    f"{config.UPSTREAM_BASE}/chat/completions",
                    headers=_headers(),
                    json=payload,
                )
            if response.status_code >= 500 and attempt < 2:
                last_error = UpstreamError(f"upstream {response.status_code}")
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            if response.status_code >= 400:
                detail = response.text[:800]
                raise UpstreamError(f"upstream {response.status_code}: {detail}")
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            last_error = exc
            if attempt < 2:
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
    raise UpstreamError(f"upstream request failed: {last_error}")


async def chat(
    messages: List[Dict[str, Any]],
    tools: Optional[List[Dict[str, Any]]] = None,
    temperature: float = 0.3,
    max_tokens: int = 8192,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "model": config.UPSTREAM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    if config.REASONING_EFFORT:
        payload["reasoning_effort"] = config.REASONING_EFFORT
    data = await _post(payload)
    try:
        return data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise UpstreamError(f"unexpected upstream payload: {json.dumps(data)[:500]}") from exc


async def summarize(text: str) -> str:
    message = await chat(
        [
            {
                "role": "system",
                "content": "You compress agent transcripts into dense, factual memory. Output only the summary.",
            },
            {"role": "user", "content": text},
        ],
        tools=None,
        temperature=0.1,
        max_tokens=2048,
    )
    content = message.get("content")
    if isinstance(content, list):
        content = " ".join(str(part.get("text", "")) if isinstance(part, dict) else str(part) for part in content)
    return str(content or "").strip()


async def models() -> Any:
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(f"{config.UPSTREAM_BASE}/models", headers=_headers())
        response.raise_for_status()
        return response.json()
