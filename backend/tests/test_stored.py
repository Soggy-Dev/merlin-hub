"""Every stored file can be found and handed out unchanged, whoever sent it, and nothing else can.
The part with a database is skipped unless MERLIN_TEST_DATABASE_URL and DATABASE_URL both name the same throwaway Postgres; its tables are emptied."""
import asyncio
import base64
import hashlib
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from starlette.applications import Starlette  # noqa: E402
from starlette.routing import Mount  # noqa: E402

import artifacts  # noqa: E402
import big_files  # noqa: E402
import chatgpt_files  # noqa: E402
import main  # noqa: E402
import stored  # noqa: E402
import unpacker  # noqa: E402

URL = os.getenv("MERLIN_TEST_DATABASE_URL", "")
SECRET, HOST, HALL = "test-secret-for-this-file-only", "files.example", {"Origin": "http://localhost:3100"}
STORE = "https://files.oaiusercontent.com/file-1/wing.step?sig=x"


class AddressTests(unittest.TestCase):
    def test_only_chatgpts_own_storage_is_fetched(self):
        for good in (STORE, "https://sdmntpr.oaiusercontent.com/a", "https://oaisdmntpreastus3.blob.core.windows.net/a?x=1"):
            self.assertEqual(len(chatgpt_files.check([{"download_url": good, "file_id": "f"}])), 1)
        for bad in ("http://files.oaiusercontent.com/a", "https://evil.example/a", "https://oaiusercontent.com.evil.example/a", "https://eviloaiusercontent.com/a", "https://files.oaiusercontent.com@evil.example/a",
                    "https://someone.blob.core.windows.net/a", "http://postgres:5432/", "https://127.0.0.1/", "https://files.oaiusercontent.com:8000/a", "file:///etc/passwd", "/mnt/data/a.step", None):
            with self.assertRaises(big_files.Refused, msg=bad):
                chatgpt_files.check([{"download_url": bad, "file_id": "f"}])

    def test_the_schema_is_the_one_chatgpt_asks_for(self):
        item = chatgpt_files.SCHEMA["items"]
        self.assertEqual((set(item["properties"]), item["required"]), ({"download_url", "file_id", "mime_type", "file_name"}, ["download_url", "file_id"]))
        for tool in (main._submit_tool_for("CHATGPT"), main.mcp_tools.ATTACH_TOOL):
            self.assertEqual(tool["_meta"], {"openai/fileParams": ["attachments"]})
            self.assertIn("attachments", tool["inputSchema"]["properties"])
        self.assertNotIn("attachments", main._submit_tool_for("CLAUDE")["inputSchema"]["properties"])


class LinkTests(unittest.TestCase):
    def test_a_link_can_t_be_made_up_changed_or_kept(self):
        f = {"file_id": "abc-0123456789", "name": "Flügel 2.step"}
        with mock.patch.object(stored, "one", lambda fid, agent: (fid, agent)):
            url = stored.link(f, "CLAUDE", HOST)
            note = url.split("/")[4]
            self.assertEqual((url.rsplit("/", 1)[1], stored.behind(note)), ("Fl%C3%BCgel%202.step", ("abc-0123456789", "CLAUDE")))
            self.assertRegex(note, r"^[A-Za-z0-9_.-]{40,160}$")  # what the gateway lets through
            for bad in ("", "x", note[:-1], note.replace("CLAUDE", "CODEX"), note.replace("abc-", "abd-"), note + "A", "a.b.c.d", "ü.1.x.y"):
                with self.assertRaises(stored.Missing, msg=bad):
                    stored.behind(bad)
            with mock.patch.object(stored.time, "time", lambda: time.time_ns() / 1e9 + stored.LINK_SECONDS + 5), self.assertRaisesRegex(stored.Missing, "expired"):
                stored.behind(note)


@unittest.skipUnless(URL and URL == os.getenv("DATABASE_URL"), "needs a throwaway database")
class StoredTests(unittest.TestCase):
    def setUp(self):
        import db

        self.db, self.events = db, []
        db.init_db()
        with db.engine.begin() as conn:
            conn.execute(db.text("TRUNCATE submissions, handoffs, replies, uploads, export_topics"))
        db.read_export_topics()
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = os.path.abspath(folder.name)

        async def tell(event):
            self.events.append(event)

        for patch in (*(mock.patch.object(m, "UPLOAD_ROOT", self.root) for m in (artifacts, big_files, unpacker, main)), mock.patch.object(big_files, "PARTS", os.path.join(self.root, ".incoming")),
                      mock.patch.object(main, "INGEST_SECRET", SECRET), mock.patch.object(main, "broadcast_event", tell), mock.patch("auditor.LOCAL_SORT", False)):
            patch.start()
            self.addCleanup(patch.stop)
        self.client = TestClient(main.app, base_url="http://localhost:8000")
        self.addCleanup(self.client.close)

    def entry(self, sub_id, title, files=(), who="CLAUDE", at=0, **more):
        folder = os.path.join(self.root, sub_id)
        os.makedirs(folder, exist_ok=True)
        kept = []
        for i, (name, data) in enumerate(files):
            path = os.path.join(folder, f"{i}_{big_files.disk_name(name)}")
            with open(path, "wb") as f:
                f.write(data)
            kept.append(artifacts.describe(name, path))
        self.db.save_submission({"id": sub_id, "source_agent": who, "domain": "ENGINEERING", "title": title, "artifacts": kept, "files": [n for n, _ in files], "content_hash": sub_id, **more})
        with self.db.engine.begin() as conn:
            conn.execute(self.db.text("UPDATE submissions SET created_at = now() + :m * interval '1 minute' WHERE id = :i"), {"m": at, "i": sub_id})

    def mcp(self, who, name, **args):
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
        out = self.client.post("/mcp", headers={"X-Merlin-Secret": SECRET, "X-Merlin-Mcp-Agent": who, "X-Merlin-Public-Host": HOST}, json=body).json()
        return out.get("result", out)

    def found(self, who="CLAUDE", **args):
        out = self.mcp(who, "find_files", **args)
        self.assertFalse(out["isError"], out)
        return out["structuredContent"]

    def names(self, **args):
        return [f["name"] for f in self.found(**args)["files"]]

    def get(self, who, fid, **args):
        out = self.mcp(who, "get_file", file_id=fid, **args)
        self.assertFalse(out["isError"], out)
        return out["content"]

    def fetch(self, url):
        return self.client.get("/download", headers={"X-Merlin-Secret": SECRET, "X-Merlin-Download": url.split("/")[4]})

    def test_the_latest_pitch_hub_step(self):
        self.entry("e1", "Vertex pitch hub draft 8", [("Vertex_build.step", b"8"), ("notes.md", b"n")], at=1)
        self.entry("e2", "Vertex tilt and pitch hub, draft 9", [("Vertex_build_draft9.STEP", b"9"), ("hub.png", b"p")], at=2)
        self.entry("e3", "Shop orders", [("orders.pdf", b"o"), ("Bracket.step", b"b")], who="CHATGPT", at=3)
        self.entry("t1", "[TEST] pitch hub", [("hub.step", b"t")], at=4)
        for words in ("the latest pitch hub STEP", "Get the newest pitch-hub STEP file, please", "pitch hub step"):
            self.assertEqual(self.names(query=words), ["Vertex_build_draft9.STEP", "Vertex_build.step"], words)
        self.assertEqual(self.found(query="pitch hub step")["tests_left_out"], 1)
        self.assertEqual(self.names(query="pitch hub", file_type=".step", include_test=True)[0], "hub.step")
        self.assertEqual(self.names(query="draft 9 images"), ["hub.png"])
        self.assertEqual(self.names(file_type="pdf"), ["orders.pdf"])
        self.assertEqual(self.names(query="chatgpt bracket"), ["Bracket.step"])
        self.assertEqual(self.names(query="gearbox"), [])
        self.assertIn("No file matches all", self.found(query="shop gearbox")["note"])
        self.assertEqual(len(self.names()), 6)
        self.assertIn(self.names(limit=1), (["Bracket.step"], ["orders.pdf"]))  # both came with the newest entry
        self.db.change_many(["e2"], "trash")
        self.assertEqual(self.names(query="pitch hub step"), ["Vertex_build.step"])

    def test_each_kind_comes_back_unchanged(self):
        step, blend, picture, words = b"made-up part;\r\n" * 9, os.urandom(9000), b"\x89PNG" + os.urandom(50), "Größe\r\n\ttab, 1.0\n".encode()
        self.entry("e1", "Files", [("Flügel 2.step", step), ("a.blend", blend), ("p.png", picture), ("t.csv", words), ("odd.xyz", blend), ("latin.txt", b"\xe4\xff"), ("in/side/x.py", b"print(1)")], who="CHATGPT")
        listed = self.mcp("CLAUDE", "list_files", submission_id="e1")["structuredContent"]
        by = {f["name"]: f for f in listed["files"]}
        self.assertEqual((listed["count"], by["x.py"]["path_in_entry"], by["Flügel 2.step"]["sent_by"]), (7, "in/side/x.py", "CHATGPT"))
        self.assertNotIn("_uri", str(listed))
        for name, data in (("Flügel 2.step", step), ("a.blend", blend), ("odd.xyz", blend), ("latin.txt", b"\xe4\xff"), ("t.csv", words), ("p.png", picture)):
            info = json.loads(self.get("CLAUDE", by[name]["file_id"], **{"as": "link"})[0]["text"])
            got = self.fetch(info["download_url"])
            self.assertEqual((got.content, info["sha256"], info["name"]), (data, hashlib.sha256(data).hexdigest(), name))
            self.assertIn("attachment", got.headers["content-disposition"])
            self.assertEqual((got.headers["content-type"], got.headers["x-content-type-options"]), ("application/octet-stream", "nosniff"))
            self.assertEqual(self.client.get(f"/api/files/{by[name]['file_id']}/file").content, data)
        self.assertEqual(self.get("CLAUDE", by["t.csv"]["file_id"])[1]["text"].encode(), words)
        self.assertEqual(base64.b64decode(self.get("CLAUDE", by["p.png"]["file_id"])[1]["data"]), picture)
        self.assertEqual(len(self.get("CLAUDE", by["a.blend"]["file_id"])), 1)  # the link alone
        blob = self.get("CHATGPT", by["a.blend"]["file_id"])[1]["resource"]
        self.assertEqual((base64.b64decode(blob["blob"]), blob["mimeType"]), (blend, "application/x-blender"))
        whole, at = b"", 0
        while at is not None:
            piece = json.loads(self.get("CLAUDE", by["a.blend"]["file_id"], **{"as": "piece", "offset": at, "max_bytes": 4000})[0]["text"])
            whole, at = whole + base64.b64decode(piece["data_base64"]), piece["next_offset"]
        self.assertEqual(whole, blend)
        part = self.client.get("/download", headers={"X-Merlin-Secret": SECRET, "X-Merlin-Download": info["download_url"].split("/")[4], "Range": "bytes=2-5"})
        self.assertEqual((part.status_code, part.content), (206, picture[2:6]))

    def test_what_is_not_handed_out(self):
        self.entry("e1", "Files", [("a.step", b"one"), ("gone.step", b"two")])
        a, gone = (next(f["file_id"] for f in self.found()["files"] if f["name"] == n) for n in ("a.step", "gone.step"))
        url = json.loads(self.get("CLAUDE", a, **{"as": "link"})[0]["text"])["download_url"]
        folder = os.path.join(self.root, "e1")
        os.remove(os.path.join(folder, "1_gone.step"))
        for fid in (gone, "e1-0000000000", "../../etc-0000000000", "", None):
            self.assertTrue(self.mcp("CLAUDE", "get_file", file_id=fid)["isError"], fid)
        self.assertTrue(self.mcp("CLAUDE", "list_files", submission_id="nope")["isError"])
        for who in ("GROK", "UNKNOWN"):  # may not read
            self.assertIn("error", self.mcp(who, "get_file", file_id=a))
        self.assertEqual(self.client.get("/download", headers={"X-Merlin-Download": url.split("/")[4]}).status_code, 401)  # only through the gateway
        with open(os.path.join(folder, "0_a.step"), "wb") as f:
            f.write(b"changed")
        self.assertIn("no longer what arrived", self.mcp("CLAUDE", "get_file", file_id=a)["content"][0]["text"])
        self.assertEqual(self.fetch(url).status_code, 404)

    def test_the_export_question_stops_no_file_but_the_owners_switch_does(self):
        self.db.set_export_hold(True)
        self.addCleanup(self.db.set_export_hold, False)
        self.entry("e1", "Wing for the army", [("wing.step", b"w")], who="CHATGPT")
        self.assertEqual(self.db.get_submission("e1")["export_state"], "held")
        fid = self.found()["files"][0]["file_id"]
        url = json.loads(self.get("CLAUDE", fid, **{"as": "link"})[0]["text"])["download_url"]
        self.assertEqual(self.fetch(url).content, b"w")
        self.assertEqual(self.found("GEMINI")["count"], 0)  # that was only decided for Claude and ChatGPT
        self.assertTrue(self.mcp("GEMINI", "get_file", file_id=fid)["isError"])
        self.db.set_export_topic("ENGINEERING", True)
        shut = self.found()
        self.assertEqual(shut["count"], 0)
        self.assertIn("Export controlled", shut["kept_back"])
        for name, args in (("get_file", {"file_id": fid}), ("list_files", {"submission_id": "e1"})):
            self.assertIn("Export controlled", self.mcp("CLAUDE", name, **args)["content"][0]["text"])
        self.assertEqual(self.fetch(url).status_code, 404)  # also a link from before
        self.assertEqual(self.client.get(f"/api/files/{fid}/file").content, b"w")  # the owner's own page

    def test_the_owner_drops_files(self):
        data = os.urandom(3 * big_files.MB + 7)
        send = lambda name, body=data, headers=HALL, **q: self.client.post("/api/files", params={"name": name, **q}, content=body, headers=headers)  # noqa: E731
        self.assertEqual(send("a.blend", headers={}).status_code, 403)
        self.assertEqual(send("a.blend", headers={"Origin": "https://evil.example"}).status_code, 403)
        first = send("Rotor kopf.blend", title="2 files").json()
        self.assertEqual((first["status"], first["file_name"], first["sha256"]), ("done", "Rotor kopf.blend", hashlib.sha256(data).hexdigest()))
        second = send("b.unknown", b"x", submission_id=first["submission_id"]).json()
        self.assertEqual(second["submission_id"], first["submission_id"])
        self.assertEqual(send("again.blend", submission_id=first["submission_id"]).json()["file_name"], "Rotor kopf.blend")  # the same bytes once
        shown = self.client.get(f"/api/submissions/{first['submission_id']}").json()
        self.assertEqual((shown["title"], shown["source_agent"], {f["name"] for f in shown["stored"]}), ("2 files", "USER", {"Rotor kopf.blend", "b.unknown"}))
        self.assertEqual(send("a.blend", b"").status_code, 422)
        self.assertEqual(send("a.blend", submission_id="nope").status_code, 404)
        self.assertEqual(len(self.db.list_submissions()), 1)  # an empty one leaves no entry behind
        self.assertEqual(os.listdir(os.path.join(self.root, ".incoming")), [])
        again = send("Rotor kopf.blend", title="2 files").json()  # dropped again: an entry of its own, not an archived copy
        self.assertFalse(self.db.get_submission(again["submission_id"])["archived"])
        fid = self.found(query="rotor", file_type="blend")["files"][0]["file_id"]
        self.assertEqual(self.fetch(json.loads(self.get("CHATGPT", fid, **{"as": "link"})[0]["text"])["download_url"]).content, data)

    def test_chatgpt_hands_over_files(self):
        data, asked = os.urandom(2 * big_files.MB), []

        def answer(request):
            asked.append(str(request.url))
            return httpx.Response(200, content=data) if "gone" not in str(request.url) else httpx.Response(403)

        real = httpx.AsyncClient
        with mock.patch.object(chatgpt_files.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(answer), **kw)):
            out = self.mcp("CHATGPT", "submit_to_merlin", title="Wing", summary="From ChatGPT", attachments=[{"download_url": STORE, "file_id": "f1", "file_name": "Wing v4.step"}, {"download_url": STORE.replace("wing", "gone"), "file_id": "f2"}])
            text = out["content"][0]["text"]
            self.assertIn(hashlib.sha256(data).hexdigest(), text)
            self.assertIn("answered 403", text)
            sub_id = text.split("ID: ")[1][:8]
            more = self.mcp("CHATGPT", "attach_files", submission_id=sub_id, attachments=[{"download_url": STORE, "file_id": "f3", "file_name": "same.step"}])
            self.assertFalse(more["isError"], more)
            self.assertTrue(self.mcp("CHATGPT", "submit_to_merlin", title="x", summary="y", attachments=[{"download_url": "http://postgres:5432/", "file_id": "f"}])["isError"])
            self.assertIn("error", self.mcp("CLAUDE", "attach_files", submission_id=sub_id, attachments=[{"download_url": STORE, "file_id": "f"}]))
            self.entry("c1", "Claude's")
            self.assertTrue(self.mcp("CHATGPT", "attach_files", submission_id="c1", attachments=[{"download_url": STORE, "file_id": "f"}])["isError"])
        self.assertEqual(len(asked), 3)
        found = self.found("CLAUDE", query="wing step")["files"]
        self.assertEqual([(f["name"], f["sent_by"]) for f in found], [("Wing v4.step", "CHATGPT")])
        self.assertEqual(self.fetch(json.loads(self.get("CLAUDE", found[0]["file_id"])[0]["text"])["download_url"]).content, data)

    def test_a_slow_file_goes_on_after_the_answer(self):
        async def run():
            self.entry("g1", "Slow", who="CHATGPT")

            async def slow(sub_id, agent, f):
                await asyncio.sleep(0.3)
                return {"status": "done", "file_name": f["file_name"]}

            told = []

            async def then(done):
                told.append(done["file_name"])

            with mock.patch.object(chatgpt_files, "WAIT", 0.05), mock.patch.object(chatgpt_files, "_fetch", slow):
                out = await chatgpt_files.attach("g1", "CHATGPT", [{"download_url": STORE, "file_name": "big.zip"}], then)
                self.assertEqual((out[0]["status"], told), ("still arriving", []))
                await asyncio.sleep(0.5)
            self.assertEqual(told, ["big.zip"])

        asyncio.run(run())

    def test_for_the_connector_on_this_computer(self):
        self.entry("e1", "Files", [("a.step", b"one")], who="CHATGPT")
        call = lambda name, headers={"X-Merlin-Secret": SECRET}, **args: self.client.post(f"/api/file-tools/{name}", headers=headers, json={"agent": "CLAUDE_CODE", "arguments": args})  # noqa: E731, B006
        fid = call("find_files", query="a step").json()["files"][0]["file_id"]
        got = call("get_file", file_id=fid).json()
        self.assertEqual(self.client.get("/download", headers={"X-Merlin-Secret": SECRET, "X-Merlin-Download": got["download"]}).content, b"one")
        self.assertEqual((call("get_file", file_id="x").status_code, call("rm").status_code, call("find_files", headers={}).status_code), (404, 404, 401))

    def page(self, sub_id):
        return self.client.get(f"/api/submissions/{sub_id}").json()["files_missing"]

    def test_an_entry_without_its_files_is_saved_and_says_so_until_they_are_there(self):
        text = self.mcp("CLAUDE", "submit_to_merlin", title="Hub", summary="Saved as Hub_v4.step and hub scene.blend.", files=[{"name": "hub.py", "content": "1"}])["content"][0]["text"]
        sub_id = text.split("ID: ")[1][:8]
        for part in ("FILES MISSING", "Hub_v4.step", "request_upload", sub_id, ".blend"):
            self.assertIn(part, text)
        self.assertEqual(self.page(sub_id), ["Hub_v4.step", "scene.blend"])
        self.assertEqual(self.mcp("CHATGPT", "get_submission", submission_id=sub_id)["structuredContent"]["files_missing"], ["Hub_v4.step", "scene.blend"])
        for name, left in (("hub_V4.STEP", ["scene.blend"]), ("hub scene.blend", [])):
            data = name.encode()
            link = self.mcp("CLAUDE", "request_upload", submission_id=sub_id, file_name=name, size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest())["structuredContent"]["upload_url"]
            done = self.client.put("/upload?offset=0", headers={"X-Merlin-Secret": SECRET, "X-Merlin-Upload": link.rsplit("/", 1)[1]}, content=data).json()
            self.assertEqual((done["files_still_missing"], self.page(sub_id)), (left, left))
        whole = self.mcp("CLAUDE", "submit_to_merlin", title="Notes", summary="All in notes.md", files=[{"name": "notes.md", "content": "x"}])["content"][0]["text"]
        self.assertNotIn("MISSING", whole)

    def test_a_file_of_another_entry_or_inside_a_zip_isn_t_missing(self):
        import io
        import zipfile

        box = io.BytesIO()
        with zipfile.ZipFile(box, "w") as z:
            z.writestr("cad/inner.step", "x")
        self.entry("e1", "Old", [("old wing.step", b"1")])
        self.entry("e2", "New", summary="Compared with old_wing.step.")
        self.entry("e3", "Kit", [("kit.zip", box.getvalue())], summary="inner.step and other.step are in kit.zip")
        self.entry("e4", "Kit", [("kit.7z", b"?")], summary="inner2.step is in kit.7z")
        self.entry("e5", "Push", who="GITHUB", summary="Modified: a_b.py")
        self.assertEqual([self.page(f"e{i}") for i in range(1, 6)], [[], [], ["other.step"], [], []])

    def test_what_did_not_arrive_is_kept_by_name(self):
        def refuse(request):
            return httpx.Response(403)

        real = httpx.AsyncClient
        with mock.patch.object(chatgpt_files.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(refuse), **kw)):
            text = self.mcp("CHATGPT", "submit_to_merlin", title="Wing", summary="Done.", attachments=[{"download_url": STORE, "file_id": "f", "file_name": "Wing v4.step"}])["content"][0]["text"]
        self.assertIn("attach_files", text.split("FILES MISSING")[1])
        self.assertEqual(self.page(text.split("ID: ")[1][:8]), ["Wing v4.step"])

    def test_the_connector_on_this_computer_adds_files_later(self):
        head = {"X-Merlin-Secret": SECRET}
        new = self.client.post("/api/ingest", headers=head, data={"source_agent": "CLAUDE_CODE", "title": "Part", "summary": "Done.", "never_came_json": json.dumps(["C:\\cad\\part.stl"])}).json()
        self.assertEqual(new["files_missing"], ["part.stl"])
        self.assertIn("file_paths", new["what_is_missing"])
        add = lambda who, headers=head: self.client.post("/api/entry-files", params={"name": "part.stl", "submission_id": new["submission_id"], "agent": who}, headers=headers, content=b"solid")  # noqa: E731, B006
        self.assertEqual((add("CODEX").status_code, add("CLAUDE_CODE", {}).status_code), (404, 401))
        done = add("CLAUDE_CODE")
        self.assertEqual((done.status_code, done.json()["files_still_missing"], self.page(new["submission_id"])), (201, [], []))

    def test_a_stored_page_runs_nothing(self):
        self.entry("e1", "Files", [("a.svg", b"<svg><script>1</script></svg>")])
        pages = TestClient(Starlette(routes=[Mount("/uploads", main.KeptFiles(directory=self.root))]))
        got = pages.get(self.db.get_submission("e1")["artifacts"][0]["uri"])
        self.assertIn("sandbox", got.headers["content-security-policy"])
        self.assertEqual(got.headers["x-content-type-options"], "nosniff")


if __name__ == "__main__":
    unittest.main()
