"""The hub's way to the shared model. Run with the other tests: docker compose exec backend python -m unittest discover -s tests -v"""
import asyncio
import json
import os
import sys
import unittest
from unittest import mock

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import local_model  # noqa: E402


def ask(loaded, status=200, **more):
    sent = []

    def answer(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(status, json={"models": [{"name": n} for n in loaded]})
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "{}"}, "done_reason": "stop", "prompt_eval_count": 7, "eval_count": 2})

    client, real = local_model.Client("http://model:11434/v1"), httpx.AsyncClient
    client.other = mock.Mock()
    client.other.chat.completions.create = mock.AsyncMock(return_value="other")
    with mock.patch.object(local_model.httpx, "AsyncClient", lambda **k: real(transport=httpx.MockTransport(answer), **k)):
        said = asyncio.run(client.chat.completions.create(model="gemma:small", messages=more.pop("messages", [{"role": "user", "content": "x"}]), max_tokens=60, reasoning_effort="none", **more))
    return said, sent


class LocalModelTests(unittest.TestCase):
    def test_the_loaded_one_is_used_with_the_shared_context_and_stays(self):
        said, sent = ask(["gemma:big"])
        self.assertEqual((sent[0]["model"], sent[0]["options"]["num_ctx"], sent[0]["keep_alive"], sent[0]["think"]), ("gemma:big", 8192, "30m", False))
        self.assertEqual((said.choices[0].message.content, said.was_loaded, said.usage.total_tokens), ("{}", True, 9))

    def test_nothing_loaded_or_a_stranger_means_its_own(self):
        for there in ([], ["other:big"]):
            said, sent = ask(there)
            self.assertEqual((sent[0]["model"], "keep_alive" in sent[0], said.was_loaded), ("gemma:small", False, False))

    def test_pictures_and_json(self):
        said, sent = ask([], messages=[{"role": "user", "content": [{"type": "text", "text": "Look"}, {"type": "image_url", "image_url": {"url": "data:image/png;base64,QUJD"}}]}], response_format={"type": "json_object"})
        self.assertEqual((sent[0]["messages"][0], sent[0]["format"]), ({"role": "user", "content": "Look", "images": ["QUJD"]}, "json"))

    def test_a_server_that_is_not_ollama_gets_the_openai_way(self):
        self.assertEqual(ask([], status=404), ("other", []))


if __name__ == "__main__":
    unittest.main()
