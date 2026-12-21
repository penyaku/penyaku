"""End-to-end: the real ``penyaku mcp`` server over stdio.

* the official MCP SDK client drives convert -> generate -> preview -> sign (the M1
  acceptance flow, one tool call per step);
* a scripted JSON-RPC client speaks raw newline-delimited JSON to the same server,
  proving the wire protocol without the SDK.
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from mcp import Client, StdioServerParameters

from tests.conftest import FIXTURES

pytestmark = pytest.mark.e2e

SERVER_ENVIRONMENT = {
    **os.environ,
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTHONUTF8": "1",
}
PROTOCOL_VERSION = "2025-11-25"


def server_parameters() -> StdioServerParameters:
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "penyaku", "mcp"],
        env=SERVER_ENVIRONMENT,
    )


@pytest.fixture(scope="module")
def soffice() -> str | None:
    return os.environ.get("PENYAKU_TEST_SOFFICE") or _find_soffice()


def _find_soffice() -> str | None:
    from shutil import which

    return which("soffice") or which("libreoffice")


def test_the_sdk_client_sees_the_four_tools_with_the_cli_argument_names() -> None:
    async def scenario() -> None:
        async with Client(server_parameters()) as client:
            listing = await client.list_tools()
            schemas = {tool.name: set(tool.input_schema["properties"]) for tool in listing.tools}
            assert set(schemas) == {"sign", "convert", "generate", "preview"}
            assert {"input", "output", "page", "x", "y", "width", "height", "image", "invisible",
                    "pkcs12", "cert", "key", "password_file", "password_env", "name", "location",
                    "reason", "contact_info", "pades", "confirm_token"} <= schemas["sign"]
            assert {"input", "output", "soffice", "timeout"} == schemas["convert"]
            preview_schema = {tool.name: tool.input_schema for tool in listing.tools}["preview"]
            assert {"input", "image", "page", "x", "y", "width", "height", "scale", "grid",
                    "output", "name", "max_ppi"} == set(preview_schema["properties"])
            # The composite mode demands the whole rectangle, exactly like 'penyaku preview' without --ui.
            assert set(preview_schema["required"]) == {"input", "image", "page", "x", "y", "width", "height"}
            assert listing.tools[0].name in schemas

    import asyncio

    asyncio.run(scenario())


def test_the_sdk_client_runs_convert_generate_preview_and_sign(tmp_path: Path, soffice: str | None) -> None:
    """The M1 acceptance flow, step by step, through the real server process."""
    if soffice is None:
        pytest.skip("LibreOffice (soffice) is not installed")

    async def scenario() -> None:
        converted = tmp_path / "converted.pdf"
        signed = tmp_path / "hello.signed.pdf"
        async with Client(server_parameters(), read_timeout_seconds=300) as client:
            result = await client.call_tool("convert", {
                "input": str(FIXTURES / "office" / "hello.docx"),
                "output": str(converted),
            })
            document = json.loads(result.content[0].text)
            assert document["ok"] is True and document["pages"] >= 1
            assert converted.is_file()

            result = await client.call_tool("generate", {"text": "Hello", "out_dir": str(tmp_path)})
            document = json.loads(result.content[0].text)
            artwork = document["images"][0]["path"]
            assert Path(artwork).is_file()

            result = await client.call_tool("preview", {
                "input": str(converted), "image": artwork, "page": 1,
                "x": 200.0, "y": 300.0, "width": 150.0, "height": 50.0,
            })
            blocks = [block.type for block in result.content]
            assert "image" in blocks, blocks
            document = json.loads(result.content[0].text)
            token = document["confirmation"]["confirmToken"]
            assert token and document["confirmation"]["binding"]["sourceSha256"]

            result = await client.call_tool("sign", {
                "input": str(converted), "image": artwork, "page": 1,
                "x": 200.0, "y": 300.0, "width": 150.0, "height": 50.0,
                "output": str(signed), "confirm_token": token,
            })
            document = json.loads(result.content[0].text)
            assert document["ok"] is True and document["visible"] is True
            assert signed.is_file()

    import asyncio

    asyncio.run(scenario())


def test_the_gate_refuses_a_sign_without_a_confirmation(tmp_path: Path) -> None:
    async def scenario() -> None:
        async with Client(server_parameters()) as client:
            result = await client.call_tool("sign", {
                "input": str(FIXTURES / "pdf" / "three-pages-a4.pdf"),
                "image": str(FIXTURES / "images" / "signature-transparent.png"),
                "page": 1, "x": 100.0, "y": 200.0, "width": 150.0, "height": 50.0,
                "output": str(tmp_path / "refused.pdf"),
            })
            assert result.is_error
            document = json.loads(result.content[0].text)
            assert document["error"]["code"] == "CONFIRMATION_REQUIRED"
            assert document["error"]["category"] == "confirmation"
            assert document["error"]["hint"]
            assert not (tmp_path / "refused.pdf").exists()

    import asyncio

    asyncio.run(scenario())


class ScriptedClient:
    """A raw MCP client: newline-delimited JSON-RPC over the server process's stdio."""

    def __init__(self) -> None:
        self.process = subprocess.Popen(
            [sys.executable, "-m", "penyaku", "mcp"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env=SERVER_ENVIRONMENT,
        )
        self.lines: queue.Queue[str] = queue.Queue()
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self) -> None:
        for line in self.process.stdout:
            self.lines.put(line)

    def send(self, payload: dict) -> None:
        self.process.stdin.write(json.dumps(payload) + "\n")
        self.process.stdin.flush()

    def receive(self, timeout: float = 60.0) -> dict:
        return json.loads(self.lines.get(timeout=timeout))

    def request(self, identifier: int, method: str, params: dict) -> dict:
        self.send({"jsonrpc": "2.0", "id": identifier, "method": method, "params": params})
        while True:
            message = self.receive()
            if message.get("id") == identifier:
                return message

    def close(self) -> int:
        if self.process.stdin is not None:
            self.process.stdin.close()
        return self.process.wait(timeout=30)


def test_the_raw_wire_protocol_handshakes_and_calls_a_tool(tmp_path: Path) -> None:
    client = ScriptedClient()
    try:
        hello = client.request(1, "initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "penyaku-smoke", "version": "0"},
        })
        assert hello["result"]["protocolVersion"] == PROTOCOL_VERSION
        assert hello["result"]["serverInfo"]["name"] == "penyaku"

        client.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

        tools = client.request(2, "tools/list", {})
        assert {tool["name"] for tool in tools["result"]["tools"]} == {
            "sign", "convert", "generate", "preview",
        }

        call = client.request(3, "tools/call", {
            "name": "generate",
            "arguments": {"text": "P", "out_dir": str(tmp_path)},
        })
        document = json.loads(call["result"]["content"][0]["text"])
        assert document["ok"] is True and document["tool"] == "generate"
        assert Path(document["images"][0]["path"]).is_file()
    finally:
        assert client.close() == 0
