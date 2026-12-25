"""The local MCP server passes on both names of the topic. The hub decides between them, see backend/tests/test_sent_topic.py."""
import importlib.util
import io
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("merlin_mcp", Path(__file__).resolve().parent.parent / "mcp_server" / "merlin_mcp.py")
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)


class Pipe(io.StringIO):
    def reconfigure(self, **_):
        pass


@pytest.fixture
def submit(monkeypatch):
    """What leaves for the hub when an app calls submit_to_merlin with these arguments."""
    def call(**args):
        sent, line = [], {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "submit_to_merlin", "arguments": {"title": "t", "summary": "s", **args}}}

        def urlopen(req, timeout):
            sent.append(req.data.decode("utf-8"))
            return io.BytesIO(b'{"submission_id": "abc12345", "file_count": 0}')
        monkeypatch.setenv("MERLIN_INGEST_SECRET", "made-up")
        monkeypatch.setattr(server.urllib.request, "urlopen", urlopen)
        monkeypatch.setattr(server.sys, "stdin", Pipe(json.dumps(line) + "\n"))
        monkeypatch.setattr(server.sys, "stdout", out := Pipe())
        server.main()
        assert "isError" not in json.loads(out.getvalue())["result"]
        return {name: next((p.split("\r\n\r\n")[1].rstrip("\r\n") for p in sent[0].split("--" + sent[0].split("\r\n")[0][2:]) if f'name="{name}"' in p), None) for name in ("domain", "division")}
    return call


@pytest.mark.parametrize("sent", [{"domain": "SOFTWARE"}, {"division": "SOFTWARE"}, {"division": "BUSINESS", "domain": "LIFE"}, {"domain": "MARS"}, {}])
def test_both_names_reach_the_hub_as_they_are(submit, sent):
    assert submit(**sent) == {"domain": sent.get("domain"), "division": sent.get("division")}


def test_the_tool_names_both():
    fields = server.TOOLS[0]["inputSchema"]["properties"]
    assert "ENGINEERING" in fields["domain"]["description"] and "domain" in fields["division"]["description"]
