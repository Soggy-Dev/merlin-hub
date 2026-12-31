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


@pytest.fixture
def hub(monkeypatch, tmp_path):
    """A stand-in for the hub with one file. `sends` is what its download really answers with."""
    data = b"made-up part;\r\n\x00\xff" * 100
    box = {"sends": data, "fetched": 0, "home": tmp_path}

    def urlopen(req, timeout):
        if req.full_url.endswith("/download"):
            box["fetched"] += 1
            assert req.headers["X-merlin-download"] == "note"
            return io.BytesIO(box["sends"])
        asked = json.loads(req.data)
        assert "folder" not in asked["arguments"]
        return io.BytesIO(json.dumps({"name": "Flügel 2.step", "submission_id": "e1", "size_bytes": len(data), "sha256": server.hashlib.sha256(data).hexdigest(), "download": "note"}).encode())

    def call(name="get_file", **args):
        line = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
        monkeypatch.setattr(server.sys, "stdin", Pipe(json.dumps(line) + "\n"))
        monkeypatch.setattr(server.sys, "stdout", out := Pipe())
        server.main()
        return json.loads(out.getvalue())["result"]
    monkeypatch.setenv("MERLIN_INGEST_SECRET", "made-up")
    monkeypatch.setattr(server.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(server, "FOLDER", str(tmp_path / "Downloads"))
    return box | {"data": data, "call": call, "box": box}


def test_a_file_is_saved_unchanged_under_its_name(hub):
    said = json.loads(hub["call"](file_id="x")["content"][0]["text"])
    path = Path(said["saved_to"])
    assert (path.name, path.read_bytes(), "download" in said) == ("Flügel 2.step", hub["data"], False)
    assert json.loads(hub["call"](file_id="x")["content"][0]["text"])["saved_to"] == str(path) and hub["box"]["fetched"] == 1  # it is there already


def test_nothing_is_replaced_and_nothing_damaged_is_kept(hub):
    folder = hub["home"] / "mine"
    folder.mkdir()
    (folder / "Flügel 2.step").write_text("the owner's own")
    said = json.loads(hub["call"](file_id="x", folder=str(folder))["content"][0]["text"])
    assert Path(said["saved_to"]).name == "Flügel 2 (2).step" and (folder / "Flügel 2.step").read_text() == "the owner's own"
    hub["box"]["sends"] = hub["data"][:-1]
    out = hub["call"](file_id="x", folder=str(hub["home"] / "other"))
    assert out["isError"] and "unchanged" in out["content"][0]["text"] and list((hub["home"] / "other").iterdir()) == []


def test_both_connectors_say_to_look_here_first():
    tools = {t["name"]: t for t in server.TOOLS}
    for name in ("find_files", "get_file"):
        assert "before you ask the user" in tools[name]["description"]
    assert {"find_files", "list_files", "get_file"} <= set(tools)
