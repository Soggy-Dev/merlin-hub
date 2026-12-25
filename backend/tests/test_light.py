"""Light mode. Run with the other tests: docker compose exec backend python -m unittest discover -s tests -v"""
import asyncio
import os
import sys
import unittest
from unittest import mock

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import light  # noqa: E402


def unload(loaded, status=200):
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append((request.method, str(request.url), request.content))
        return httpx.Response(200, json={"models": [{"name": n} for n in loaded]}) if request.method == "GET" else httpx.Response(status, json={})

    real = httpx.AsyncClient
    with mock.patch.object(light.httpx, "AsyncClient", lambda **k: real(transport=httpx.MockTransport(answer), **k)):
        return asyncio.run(light.send_away("http://model:11434/v1", "gemma")), asked


class LightTests(unittest.TestCase):
    def tearDown(self):
        light.end()

    def test_it_ends_by_itself(self):
        self.assertFalse(light.on())
        light.keep()
        self.assertTrue(light.on())
        later = light.time.monotonic() + light.LASTS_SECONDS + 1
        with mock.patch.object(light.time, "monotonic", return_value=later):
            self.assertFalse(light.on())

    def test_a_loaded_model_is_sent_away(self):
        done, asked = unload(["gemma"])
        self.assertTrue(done)
        self.assertEqual(asked[1][:2], ("POST", "http://model:11434/api/generate"))
        self.assertIn(b'"keep_alive":0', asked[1][2].replace(b" ", b""))

    def test_the_bigger_one_of_the_same_family_goes_too(self):
        done, asked = unload(["gemma:big"])
        self.assertTrue(done)
        self.assertIn(b"gemma:big", asked[1][2])

    def test_a_model_that_is_not_loaded_is_left_alone(self):
        done, asked = unload(["another:x"])
        self.assertFalse(done)
        self.assertEqual(len(asked), 1)


if __name__ == "__main__":
    unittest.main()
