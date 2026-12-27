"""Upstash Redis (REST) when configured, otherwise in memory.

Memory is fine on your laptop. On Vercel it is NOT reliable: each server instance has its own
memory and loses it on restart, so add Redis before a demo."""
import json
import urllib.request

from . import config

_memory: dict = {}


def _redis():
    url = config.env("KV_REST_API_URL") or config.env("UPSTASH_REDIS_REST_URL")
    token = config.env("KV_REST_API_TOKEN") or config.env("UPSTASH_REDIS_REST_TOKEN")
    return (url, token) if url and token else None


def persistent() -> bool:
    return _redis() is not None


def _command(*parts):
    url, token = _redis()
    request = urllib.request.Request(url, data=json.dumps(parts).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=8) as response:
        return json.load(response)["result"]


def get(key: str):
    if persistent():
        raw = _command("GET", key)
        return json.loads(raw) if raw else None
    raw = _memory.get(key)
    return json.loads(raw) if raw else None


def put(key: str, value) -> None:
    if persistent():
        _command("SET", key, json.dumps(value))
    else:
        _memory[key] = json.dumps(value)


def add(name: str, value) -> None:
    """Put a value at the front of a list, keeping the latest 100."""
    if persistent():
        _command("LPUSH", name, json.dumps(value))
        _command("LTRIM", name, 0, 99)
    else:
        _memory[name] = [json.dumps(value), *_memory.get(name, [])][:100]


def items(name: str) -> list:
    raw = _command("LRANGE", name, 0, 99) if persistent() else _memory.get(name, [])
    return [json.loads(item) for item in raw]


def clear_memory() -> None:
    _memory.clear()
