"""The watch over the hall's window: what counts as a crash, what is written down, and that the hall is opened again only once. No Edge, no launcher and no nvidia-smi are touched."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from briefing import hall_window as hw


class Held:
    codes = {}

    def __init__(self, pid):
        self.pid = pid

    def code(self):
        return self.codes.get(self.pid)

    def close(self):
        pass


class Watching(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.log, self.opened, Held.codes = Path(d.name) / "x" / "crashes.jsonl", [], {}
        self.now = {"browser": 10, "parts": [(10, "browser", 200), (11, "renderer", 1500), (12, "renderer", 40), (13, "gpu-process", 600)]}
        self.w = hw.Window(Path("edge"), self.log, lambda: self.opened.append(1), lambda folder: self.now, lambda pid: self.now if self.now and pid == self.now["browser"] else {}, Held, lambda: 1.5, lambda: "4600 MiB, 8151 MiB")

    def rows(self):
        return [json.loads(x) for x in self.log.read_text(encoding="utf-8").splitlines()] if self.log.exists() else []

    def new_window(self, pid):
        self.now = {"browser": pid, "parts": [(pid, "browser", 200), (pid + 1, "renderer", 1500), (pid + 3, "gpu-process", 600)]}

    def test_a_crash_is_written_down_and_the_hall_opened_once(self):
        for _ in range(3):
            self.w.look()
        Held.codes = {11: 0xE0000008}
        self.w.look()
        self.assertEqual(len(self.opened), 1)
        r = self.rows()[0]
        self.assertIn("out of memory (0xE0000008)", r["error"])
        self.assertEqual((r["what"], r["lowest_free_gb"], r["most_page_mb"], r["card"], r["opened_again"]), ("page", 1.5, 1500, "4600 MiB, 8151 MiB", True))
        self.new_window(20)  # the one that was opened here
        self.w.look()
        Held.codes = {21: 0xC0000005}
        self.w.look()
        self.assertEqual((len(self.opened), len(self.rows()), self.rows()[1]["opened_again"]), (1, 2, False))

    def test_the_owner_opens_it_anew_and_it_counts_from_the_start(self):
        self.w.look()
        Held.codes = {11: 0xE0000008}
        self.w.look()
        self.new_window(20)
        self.w.look()
        self.now = {}
        self.w.look()  # closed
        self.new_window(30)
        self.w.look()
        Held.codes = {31: 0xE0000008}
        self.w.look()
        self.assertEqual(len(self.opened), 2)

    def test_closing_stopping_and_small_helpers_are_no_crash(self):
        for codes in ({11: 0}, {11: 1}, {10: 0xFFFFFFFF, 11: 0xFFFFFFFF}, {12: 0xE0000008}):
            with self.subTest(codes):
                Held.codes = {}
                self.w.look()
                Held.codes = codes
                self.w.look()
                self.assertEqual((self.opened, self.rows()), ([], []))
                self.w.leave()

    def test_an_error_of_the_page_counts_with_the_crashes(self):
        self.w.look()
        self.assertTrue(self.w.crash("error", "TypeError:\n  x is undefined", itself=True))
        self.assertFalse(self.w.crash("error", "again", itself=True))
        self.assertEqual((self.opened, self.rows()[0]["error"]), ([], "TypeError: x is undefined"))
        Held.codes = {11: 0xE0000008}
        self.w.look()
        self.assertEqual(self.opened, [])

    def test_nothing_is_open(self):
        self.now = {}
        self.w.look()
        self.assertEqual((self.w.browser, len(self.w.looks)), (0, 0))

    @unittest.skipUnless(sys.platform == "win32", "only Windows")
    def test_the_exit_code_can_be_read_after_the_end(self):
        p = subprocess.Popen([sys.executable, "-c", "import ctypes,sys; sys.stdin.read(); ctypes.windll.kernel32.ExitProcess(0xE0000008)"], stdin=subprocess.PIPE)
        w = hw.Watched(p.pid)
        self.assertIsNone(w.code())
        p.communicate(b"")
        self.assertEqual(w.code(), 0xE0000008)
        w.close()


if __name__ == "__main__":
    unittest.main()
