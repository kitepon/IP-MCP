"""JpoClient through a local authentication-module socket (fake module, no network)."""

from __future__ import annotations

import asyncio
import base64
import json
import shutil
import tempfile
from pathlib import Path

import pytest

from ip_mcp.jpo.client import JpoClient, JpoConfig


def _run(answer: dict, coro_factory):
    """Serve one fixed answer on a short unix socket path; return (result, request seen)."""
    seen: list[dict] = []

    async def main():
        folder = Path(tempfile.mkdtemp(prefix="jb"))
        sock = str(folder / "m.sock")

        async def handle(reader, writer):
            seen.append(json.loads(await reader.readline()))
            writer.write((json.dumps(answer) + "\n").encode())
            await writer.drain()
            writer.close()

        server = await asyncio.start_unix_server(handle, path=sock)
        try:
            config = JpoConfig(broker_socket=sock, broker_item="jpo")
            client = JpoClient(config=config)
            try:
                return await coro_factory(client)
            finally:
                await client.aclose()
        finally:
            server.close()
            shutil.rmtree(folder, ignore_errors=True)

    return asyncio.run(main()), seen


def _granted(body: bytes, ctype: str, **extra) -> dict:
    return {"outcome": "granted", "status": 200, "headers": {"Content-Type": ctype},
            "body": base64.b64encode(body).decode(), "truncated": False, **extra}


def test_json_call_goes_through_the_module_without_a_credential() -> None:
    body = json.dumps({"result": {"statusCode": "100", "data": {"a": 1}}}).encode()
    env, seen = _run(
        _granted(body, "application/json"), lambda c: c.get_json("/api/patent/v1/x?y=1")
    )
    assert env.status_code == "100"
    assert seen[0] == {"op": "http", "name": "jpo", "method": "GET",
                       "path": "/api/patent/v1/x?y=1", "timeout_sec": 30}


def test_zip_body_comes_back_unchanged() -> None:
    zipped = b"PK\x03\x04" + bytes(range(256)) * 4
    raw, _ = _run(_granted(zipped, "application/zip"), lambda c: c.get_raw("/api/patent/v1/doc"))
    assert raw.is_binary and raw.content == zipped


def test_module_refusal_and_truncation_are_errors_not_fallbacks() -> None:
    with pytest.raises(RuntimeError, match="denied"):
        _run({"outcome": "denied", "error": "no grant"}, lambda c: c.get_raw("/api/patent/v1/doc"))
    with pytest.raises(RuntimeError, match="size limit"):
        _run(
            _granted(b"x", "application/zip", truncated=True),
            lambda c: c.get_raw("/api/patent/v1/doc"),
        )


def test_broker_config_counts_as_credentials() -> None:
    assert JpoConfig(broker_socket="/s", broker_item="jpo").has_credentials
    assert not JpoConfig(broker_socket="/s").has_credentials
