"""Large files in chunks: one link for one file, nothing half-finished stays, and only what matches its hash is attached.
The part with a database is skipped unless MERLIN_TEST_DATABASE_URL and DATABASE_URL both name the same throwaway Postgres; its tables are emptied."""
import asyncio
import hashlib
import io
import os
import sys
import tempfile
import unittest
import zipfile
from collections import namedtuple
from datetime import timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402
from starlette.requests import ClientDisconnect  # noqa: E402

import artifacts  # noqa: E402
import big_files  # noqa: E402
import main  # noqa: E402
import room  # noqa: E402
import unpacker  # noqa: E402

URL = os.getenv("MERLIN_TEST_DATABASE_URL", "")
SECRET = "test-secret-for-this-file-only"
HOST = "files.example"
Disk = namedtuple("Disk", "total used free")


class NameTests(unittest.TestCase):
    def test_a_name_never_leaves_its_folder(self):
        for given, kept in (("../../etc/wing.step", "wing.step"), ("..\\..\\run.py", "run.py"), ("/abs/a b.CSV", "a b.CSV"), ("Flügel (2).step", "Flügel (2).step"), ("C:\\x\\y.zip", "y.zip"), ("..report.pdf", "..report.pdf"), ("a.step. ", "a.step"), ("a\0b\n.txt", "a_b_.txt"), ("x" * 300 + ".md", "x" * 197 + ".md")):
            self.assertEqual(big_files.clean_name(given), kept)
            self.assertRegex(big_files.disk_name(kept), r"^[A-Za-z0-9_-][A-Za-z0-9._-]*$")

    def test_every_type_is_kept_but_a_file_needs_a_name(self):
        for name in ("a.blend", "a.svg", "a.7z", "a.sldasm", "a.exe", "a.html", "a.step.bat", "noending", ".env"):
            self.assertEqual(big_files.clean_name(name), name)
        for bad in ("..", ".", "a.py/", "", "  ", "x/.. "):
            with self.assertRaises(big_files.Refused, msg=bad):
                big_files.clean_name(bad)


class RoomTests(unittest.TestCase):
    """The files that come along with an entry, and what a ZIP unpacks to."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.free = folder.name, 10**12
        for patch in (mock.patch.object(artifacts, "UPLOAD_ROOT", self.root), mock.patch.object(artifacts, "HANDOFF_ROOT", self.root), mock.patch.object(unpacker, "UPLOAD_ROOT", self.root),
                      mock.patch.object(room.shutil, "disk_usage", lambda path: Disk(10**13, 0, self.free)), mock.patch.object(room, "TOTAL_BYTES", 5000)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_a_full_disk_or_a_full_store_saves_nothing(self):
        self.free = room.KEEP_FREE_BYTES + 99
        with self.assertRaisesRegex(room.NoRoom, "must stay free"):
            unpacker.unpack_submission_files("a", "GROK", [("a.txt", b"x" * 100)])
        self.free = 10**12
        unpacker.unpack_submission_files("a", "GROK", [("a.txt", b"x" * 3000)])
        with self.assertRaisesRegex(room.NoRoom, "storage is full"):
            unpacker.unpack_submission_files("b", "GROK", [("b.txt", b"x" * 1500), ("c.txt", b"x" * 1500)])
        self.assertEqual(os.listdir(self.root), ["a"])

    def test_a_zip_that_would_grow_too_big_stays_packed(self):
        held = io.BytesIO()
        with zipfile.ZipFile(held, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("big.txt", "x" * 1_000_000)
        out = unpacker.unpack_submission_files("a", "GROK", [("a.zip", held.getvalue())])
        self.assertEqual(out["files"], ["a.zip"])
        self.assertLess(room.used(), 5000)


@unittest.skipUnless(URL and URL == os.getenv("DATABASE_URL"), "needs a throwaway database")
class UploadTests(unittest.TestCase):
    def setUp(self):
        import db

        self.db, self.events = db, []
        db.init_db()
        with db.engine.begin() as conn:
            conn.execute(db.text("TRUNCATE submissions, handoffs, replies, uploads"))
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = os.path.abspath(folder.name)

        async def tell(event):
            self.events.append(event)

        for patch in (
            mock.patch.object(main, "INGEST_SECRET", SECRET),
            mock.patch.object(main, "broadcast_event", tell),
            mock.patch.object(main, "UPLOAD_ROOT", self.root),
            mock.patch.object(artifacts, "UPLOAD_ROOT", self.root),
            mock.patch.object(big_files, "UPLOAD_ROOT", self.root),
            mock.patch.object(big_files, "PARTS", os.path.join(self.root, ".incoming")),
            mock.patch.object(big_files, "CHUNK_BYTES", 1000),
            mock.patch.object(room.shutil, "disk_usage", lambda path: Disk(10**12, 0, self.free)),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.free = 10**11
        self.client = TestClient(main.app, base_url="http://localhost:8000")
        for sub_id, who in (("gpt1", "CHATGPT"), ("grok1", "GROK")):
            db.save_submission({"id": sub_id, "source_agent": who, "domain": "GENERAL", "title": f"Entry {sub_id}", "content_hash": sub_id})
        self.data = os.urandom(2500)

    def ask(self, who="CHATGPT", host=HOST, **change):
        args = {"submission_id": "gpt1", "file_name": "wing.step", "size_bytes": len(self.data), "sha256": hashlib.sha256(self.data).hexdigest(), **change}
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "request_upload", "arguments": args}}
        out = self.client.post("/mcp", headers={"X-Merlin-Secret": SECRET, "X-Merlin-Mcp-Agent": who, "X-Merlin-Public-Host": host}, json=body).json()
        return out.get("result", out)

    def link(self, **change):
        out = self.ask(**change)
        self.assertFalse(out["isError"], out)
        return out["structuredContent"]["upload_url"].rsplit("/", 1)[1]

    def refused(self, words, **change):
        out = self.ask(**change)
        self.assertTrue(out["isError"], out)
        self.assertIn(words, out["content"][0]["text"])

    def send(self, token, offset, data):
        return self.client.put(f"/upload?offset={offset}", content=data, headers={"X-Merlin-Secret": SECRET, "X-Merlin-Upload": token})

    def where(self, token):
        return self.client.get("/upload", headers={"X-Merlin-Secret": SECRET, "X-Merlin-Upload": token})

    def files(self):
        return sorted(n for _, _, names in os.walk(self.root) for n in names)

    def age(self, minutes):
        with self.db.engine.begin() as conn:
            conn.execute(self.db.text("UPDATE uploads SET last_at = last_at - :t"), {"t": timedelta(minutes=minutes)})

    def shown(self):
        return self.client.get("/api/submissions/gpt1").json()

    def test_from_link_to_download(self):
        out = self.ask()["structuredContent"]
        token = out["upload_url"].rsplit("/", 1)[1]
        self.assertEqual((out["upload_url"], out["max_chunk_bytes"], out["next_offset"]), (f"https://{HOST}/upload/{token}", 1000, 0))
        for at in (0, 1000):
            self.assertEqual(self.send(token, at, self.data[at : at + 1000]).json()["next_offset"], at + 1000)
        self.assertEqual((self.shown()["large_files"], self.where(token).json()["status"]), ([], "open"))
        self.assertEqual(self.send(token, 2000, self.data[2000:]).json()["status"], "done")
        entry = self.shown()
        found = entry["large_files"][0]
        self.assertEqual((found["name"], found["size_bytes"], found["sha256"]), ("wing.step", 2500, hashlib.sha256(self.data).hexdigest()))
        self.assertEqual((entry["files"], entry["artifacts"]), ([], []))  # so an audit does not get it
        got = self.client.get(f"/api/uploads/{found['id']}/file")
        self.assertEqual((got.content, got.headers["content-disposition"]), (self.data, 'attachment; filename="wing.step"'))
        self.assertEqual([(e["stage"], e["submission_id"]) for e in self.events], [("FILE_ATTACHED", "gpt1")])
        self.assertNotIn(token, str(self.events) + str(entry))
        again = self.send(token, 2500, b"x")
        self.assertEqual((again.status_code, again.json()["status"]), (410, "done"))  # one file, once
        self.refused("already attached")
        with self.db.engine.connect() as conn:
            self.assertNotIn(token, str(conn.execute(self.db.text("SELECT * FROM uploads")).all()))

    def test_a_dropped_chunk_does_not_count(self):
        token = self.link()
        self.send(token, 0, self.data[:1000])

        async def drops():
            yield self.data[1000:1400]
            raise ClientDisconnect()

        self.age(20)
        with self.assertRaises(ClientDisconnect):
            asyncio.run(big_files.receive(token, 1000, drops()))
        self.age(20)  # what arrived before the drop kept the link alive
        self.assertEqual((self.where(token).json()["status"], self.where(token).json()["next_offset"]), ("open", 1000))
        self.assertEqual(os.path.getsize(os.path.join(self.root, ".incoming", self.files()[0])), 1000)
        wrong = self.send(token, 1400, self.data[1400:2000])
        self.assertEqual((wrong.status_code, wrong.json()["next_offset"]), (409, 1000))
        self.send(token, 1000, self.data[1000:2000])
        self.assertEqual(self.send(token, 2000, self.data[2000:]).json()["status"], "done")

    def test_one_chunk_at_a_time(self):
        token = self.link()

        async def both():
            async def slow():
                yield self.data[:500]
                with self.assertRaises(big_files.Refused) as caught:
                    await big_files.receive(token, 0, slow())
                self.assertEqual(caught.exception.code, 409)
                yield self.data[500:1000]

            return await big_files.receive(token, 0, slow())

        self.assertEqual(asyncio.run(both())["next_offset"], 1000)

    def test_a_wrong_hash_is_deleted(self):
        token = self.link(sha256="0" * 64)
        self.send(token, 0, self.data[:1000]), self.send(token, 1000, self.data[1000:2000])
        out = self.send(token, 2000, self.data[2000:])
        self.assertEqual(out.status_code, 422)
        self.assertIn("does not match", out.json()["error"])
        self.assertEqual((self.files(), self.shown()["large_files"], self.events), ([], [], []))
        self.assertEqual((self.send(token, 0, b"x").status_code, self.where(token).json()["status"]), (410, "failed"))

    def test_silence_ends_the_link(self):
        first, second = self.link(), self.link(file_name="b.zip")
        self.send(first, 0, self.data[:1000]), self.send(second, 0, self.data[:1000])
        self.age(29)
        self.assertEqual(self.send(first, 1000, self.data[1000:2000]).status_code, 200)
        self.age(2)
        self.assertEqual(self.where(second).json()["status"], "expired")
        self.assertEqual(self.send(second, 1000, b"x").status_code, 410)
        self.assertEqual(len(self.files()), 1)
        self.age(31)
        open(os.path.join(self.root, ".incoming", "left-behind.part"), "w").close()
        self.assertEqual((big_files.sweep(), self.files()), (1, []))
        self.assertIn("expired", self.send(first, 2000, b"x").json()["error"])

    def test_too_much_is_refused(self):
        token = self.link()
        self.assertEqual(self.send(token, 0, self.data[:1001]).status_code, 413)
        self.assertEqual(self.send(token, 0, b"").status_code, 422)
        self.send(token, 0, self.data[:1000]), self.send(token, 1000, self.data[1000:2000])
        self.assertEqual(self.send(token, 2000, self.data[2000:] + b"x").status_code, 413)
        self.assertEqual(self.send(token, 2000, self.data[2000:]).json()["status"], "done")

    def test_what_a_link_is_refused_for(self):
        self.refused("needs a name", file_name="x/..")
        self.refused("too big", size_bytes=big_files.MAX_BYTES + 1)
        for change in ({"size_bytes": 0}, {"size_bytes": True}, {"size_bytes": "5"}, {"sha256": "zz"}, {"submission_id": 5}, {"file_name": " "}):
            self.assertTrue(self.ask(**change)["isError"], change)
        self.refused("No entry", submission_id="nope")
        self.refused("No entry", who="GROK")  # somebody else's entry
        self.assertIn("error", self.ask(who="GEMINI"))  # may only read
        self.refused("public address", host="evil.example/x?")
        self.db.change_many(["gpt1"], "trash")
        self.refused("No entry")

    def test_the_disk_keeps_its_room(self):
        self.free = room.KEEP_FREE_BYTES + 4000
        token = self.link()
        self.refused("must stay free", file_name="b.zip")  # the first one still has to fit too
        self.free = room.KEEP_FREE_BYTES + 100
        self.assertEqual(self.send(token, 0, self.data[:1000]).status_code, 507)
        self.free = 10**11
        self.assertEqual(self.send(token, 0, self.data[:1000]).status_code, 200)

    def test_all_files_together_have_a_limit(self):
        with mock.patch.object(room, "TOTAL_BYTES", 6000):
            first = self.link()
            self.refused("storage is full", file_name="b.zip", size_bytes=4000)  # the first one is still on its way
            for at in (0, 1000, 2000):
                self.assertEqual(self.send(first, at, self.data[at:at + 1000]).status_code, 200)
            self.refused("storage is full", file_name="b.zip", size_bytes=3600, sha256="1" * 64)
            self.link(file_name="b.zip", size_bytes=3000, sha256="2" * 64)

    def test_only_through_the_gateway_and_only_with_a_link(self):
        token = self.link()
        self.assertEqual(self.client.put("/upload", content=b"x", headers={"X-Merlin-Upload": token}).status_code, 401)
        for bad in ("", "x", "A" * 43, "../" + "A" * 40):
            self.assertEqual((self.send(bad, 0, b"x").status_code, self.where(bad).status_code), (404, 404))
        self.assertEqual(self.client.get("/api/uploads/nope/file").status_code, 404)

    def test_deleting_the_entry_deletes_its_files(self):
        done, going = self.link(), self.link(file_name="b.zip", sha256="1" * 64)
        for at in (0, 1000, 2000):
            self.send(done, at, self.data[at : at + 1000])
        self.send(going, 0, self.data[:1000])
        self.db.save_submission({"id": "gpt1", "source_agent": "CHATGPT", "domain": "GENERAL", "title": "Entry gpt1", "audit_status": "VERIFIED"})
        self.assertEqual(len(self.shown()["large_files"]), 1)  # an audit in between changes nothing
        main._remove_for_good("gpt1")
        self.assertEqual(self.send(going, 1000, b"x").status_code, 404)
        big_files.sweep()
        self.assertEqual(self.files(), [])


if __name__ == "__main__":
    unittest.main()
